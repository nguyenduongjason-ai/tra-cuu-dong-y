# Task 20D: đặt đầu ra sang UTF-8 TRƯỚC mọi thứ khác, để log tiếng Việt (vd. lúc
# duyệt / sửa dựng lại vector) không làm sập máy chủ khi log được ghi ra file trên Windows.
from backend.ma_hoa_dau_ra import cau_hinh_utf8
cau_hinh_utf8()

from fastapi import FastAPI, Depends, UploadFile, HTTPException, Query, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import Literal
from backend import du_lieu, gioi_han
from backend.database import init_db, engine, get_db, hash_pin, verify_pin
from backend.models import Base, User
from backend.schemas import AskRequest, AskResponse
from backend.rag import ask_rag
from backend.stt import speech_to_text
from backend.auth import (
    tao_token,
    get_current_user,
    ho_so_dict,
    RegisterRequest,
    LoginRequest,
    ProfileUpdate,
    kiem_tra_pin,
    kiem_tra_dia_chi,
)
from backend.database import ma_hoa_dia_chi
from backend.admin import router as admin_router
import os
import unicodedata
from functools import lru_cache
import uuid
from starlette.concurrency import run_in_threadpool

# Giới hạn file ghi âm
DUOI_AM_THANH = {".webm", ".wav", ".mp3", ".ogg", ".m4a"}
STT_MAX_BYTES = 10 * 1024 * 1024  # 10MB

app = FastAPI(title="tra-cuu-dong-y")
app.include_router(admin_router)  # Task 19C: /api/admin/...

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://localhost:3000"],
    # Giao diện chạy riêng ở cổng 3000 trong mạng nội bộ (thử trên điện thoại cùng Wi-Fi)
    allow_origin_regex=r"http://(127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):3000",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_db()
    # Nạp BGE-M3 trong luồng nền: máy chủ nhận yêu cầu ngay, câu hỏi đầu không phải chờ lâu.
    import threading
    from backend import embed as _embed
    nap = getattr(_embed, "nap_truoc", None)
    if nap:
        threading.Thread(target=nap, daemon=True).start()

@app.get("/health")
async def health_check():
    return {"status": "ok"}


@lru_cache(maxsize=16384)
def _chuan_hoa_tim_sach(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(char for char in text if not unicodedata.combining(char))


@app.get("/api/kho-sach")
def tra_cuu_kho_sach(q: str = Query(min_length=1, max_length=160)):
    """Tra cứu tên và thông tin thư mục. Nội dung bài thuốc chỉ dùng qua luồng đã duyệt."""
    query = _chuan_hoa_tim_sach(q.strip())
    ket_qua = []
    if not query:
        return ket_qua
    tim_theo_trang = query.isdecimal()

    for loai in ("thuoc", "bai_thuoc"):
        for record in du_lieu.doc_chi_doc(loai):
            ten = record.get("ten")
            sach = record.get("nguon_sach")
            trang = record.get("trang")
            trang_thai = du_lieu.trang_thai(record)
            if not ten or not sach or type(trang) is not int or trang <= 0 or trang_thai == "rejected":
                continue
            khop = query == str(trang) if tim_theo_trang else query in _chuan_hoa_tim_sach(f"{ten} {sach}")
            if not khop:
                continue
            ket_qua.append({
                "ten": ten,
                "nguon_sach": sach,
                "trang": trang,
                "verification_status": trang_thai,
            })
            if len(ket_qua) == 30:
                return ket_qua
    return ket_qua


@app.get("/api/danh-muc")
def danh_muc_nam_duoc(
    loai: Literal["bai_thuoc", "mon_an", "thuoc"],
    q: str = Query("", max_length=160),
    offset: int = Query(0, ge=0),
    limit: int = Query(12, ge=1, le=3000),
):
    """Duyệt tên và nguồn công khai, kể cả mục đang chờ thẩm định."""
    query = _chuan_hoa_tim_sach(q.strip())
    ket_qua = []
    for record in du_lieu.doc_chi_doc(loai):
        ten = record.get("ten")
        trang_thai = du_lieu.trang_thai(record)
        if not ten or trang_thai == "rejected":
            continue
        ten_khoa_hoc = record.get("ten_khoa_hoc") or "" if loai == "thuoc" else ""
        ten_khac = record.get("ten_han_viet") or "" if loai == "thuoc" else ""
        rau = record.get("rau") or "" if loai == "mon_an" else ""
        if query not in _chuan_hoa_tim_sach(f"{ten} {ten_khoa_hoc} {ten_khac} {rau}"):
            continue
        trang = record.get("trang")
        ket_qua.append({
            "_id": record["id"],
            "_vi_thuoc_id": record.get("vi_thuoc_id") or [],
            "ten": ten,
            "ten_khoa_hoc": ten_khoa_hoc,
            "ten_khac": ten_khac,
            "muc_sach": record.get("muc_benh") or "" if loai == "bai_thuoc" else "",
            "nguon_sach": record.get("nguon_sach") or "",
            "trang": trang if type(trang) is int and trang > 0 else None,
            "verification_status": trang_thai,
        })
        if loai == "bai_thuoc" and trang_thai == "verified":
            ket_qua[-1]["noi_dung_sach"] = {
                "chu_tri": record.get("chu_tri") or "",
                "thanh_phan": record.get("thanh_phan") or [],
                "cach_dung": record.get("cach_dung") or "",
                "luu_y": record.get("luu_y") or "",
            }
        if loai == "mon_an":
            ket_qua[-1]["rau"] = rau
            ket_qua[-1]["nguon_url"] = [u for u in record.get("nguon_url") or [] if du_lieu.la_url_hop_le(u)]
            if trang_thai == "verified":
                ket_qua[-1]["noi_dung_sach"] = {
                    "nguyen_lieu": record.get("nguyen_lieu") or [],
                    "cach_lam": record.get("cach_lam") or "",
                    "ho_tro": record.get("ho_tro") or [],
                    "luu_y": record.get("luu_y") or "",
                }
        if loai == "thuoc" and trang_thai == "verified":
            ket_qua[-1]["noi_dung_sach"] = {
                "tac_dung": record.get("tac_dung") or "",
                "cach_dung": record.get("cach_dung") or "",
                "lieu_luong": record.get("lieu_luong") or "",
                "luu_y": record.get("luu_y") or "",
            }
    trang_ket_qua = ket_qua[offset:offset + limit]
    if trang_ket_qua and loai == "bai_thuoc":
        ten_vi = {
            x["id"]: x["ten"] for x in du_lieu.doc_chi_doc("thuoc")
            if x.get("ten") and du_lieu.trang_thai(x) != "rejected"
        }
        for muc in trang_ket_qua:
            muc["vi_lien_ket"] = list(dict.fromkeys(
                ten_vi[ma] for ma in muc["_vi_thuoc_id"] if ma in ten_vi
            ))
    if trang_ket_qua and loai == "thuoc":
        theo_vi = {muc["_id"]: [] for muc in trang_ket_qua}
        for bai in du_lieu.doc_chi_doc("bai_thuoc"):
            if not bai.get("ten") or du_lieu.trang_thai(bai) == "rejected":
                continue
            for ma in set(bai.get("vi_thuoc_id") or []):
                if ma in theo_vi:
                    theo_vi[ma].append(bai["ten"])
        for muc in trang_ket_qua:
            bai_lien_ket = theo_vi[muc["_id"]]
            muc["bai_lien_ket"] = bai_lien_ket[:8]
            muc["tong_bai_lien_ket"] = len(bai_lien_ket)
    for muc in trang_ket_qua:
        del muc["_id"], muc["_vi_thuoc_id"]
    return {"ket_qua": trang_ket_qua, "tong": len(ket_qua)}


@app.post("/api/ask", response_model=AskResponse)
def ask_endpoint(request: AskRequest):
    """
    Endpoint để hỏi câu hỏi.

    Khai báo "def" (không async) để FastAPI chạy trong threadpool:
    trong lúc Ollama đang trả lời, người khác vẫn dùng được server.
    """
    return ask_rag(request.cau_hoi, request.che_do)

@app.post("/api/stt")
async def speech_to_text_endpoint(request: Request, file: UploadFile):
    """
    Endpoint để chuyển đổi giọng nói thành văn bản

    Args:
        file (UploadFile): File âm thanh

    Returns:
        dict: Văn bản đã chuyển đổi
    """
    # Chặn sớm theo Content-Length (Starlette đã đọc body vào file tạm trước khi
    # tới đây, nên kiểm tra header là cách từ chối sớm nhất ở tầng ứng dụng).
    try:
        do_dai = int(request.headers.get("content-length") or 0)
    except ValueError:
        do_dai = 0
    if do_dai > STT_MAX_BYTES + 64 * 1024:
        raise HTTPException(status_code=413, detail="File âm thanh quá lớn (tối đa 10MB)")

    # Không dùng tên file người dùng gửi (tránh ghi đè file khác bằng "../")
    duoi = os.path.splitext(file.filename or "")[1].lower() or ".webm"
    if duoi not in DUOI_AM_THANH:
        raise HTTPException(status_code=400, detail="Định dạng âm thanh không hỗ trợ")

    # Đọc từng đoạn 1MB, vượt 10MB thì dừng ngay (không đọc cả file lớn vào RAM)
    os.makedirs("uploads", exist_ok=True)
    upload_path = os.path.join("uploads", f"{uuid.uuid4().hex}{duoi}")
    tong = 0
    try:
        with open(upload_path, "wb") as buffer:
            while True:
                doan = await file.read(1024 * 1024)
                if not doan:
                    break
                tong += len(doan)
                if tong > STT_MAX_BYTES:
                    raise HTTPException(status_code=413, detail="File âm thanh quá lớn (tối đa 10MB)")
                buffer.write(doan)
        if tong == 0:
            raise HTTPException(status_code=400, detail="File âm thanh rỗng")
    except HTTPException:
        if os.path.exists(upload_path):
            os.remove(upload_path)
        raise

    try:
        # Whisper chạy lâu: đưa sang threadpool để không chặn người khác
        text = await run_in_threadpool(speech_to_text, upload_path)
        return {"text": text}
    finally:
        if os.path.exists(upload_path):
            os.remove(upload_path)

# --- Task 13: đăng nhập tùy chọn bằng số điện thoại + PIN ---

@app.post("/api/auth/register")
def register_endpoint(request: RegisterRequest, http: Request, db: Session = Depends(get_db)):
    """Đăng ký bằng số điện thoại + PIN 6 số. Trả token + user_id."""
    gioi_han.giu_luot_dang_ky(gioi_han.dia_chi(http))
    if not request.phone or not request.phone.strip():
        raise HTTPException(status_code=400, detail="Số điện thoại không được để trống")
    kiem_tra_pin(request.pin)
    if not request.ten or not request.ten.strip():
        raise HTTPException(status_code=400, detail="Tên không được để trống")

    da_co = db.query(User).filter(User.phone == request.phone.strip()).first()
    if da_co:
        raise HTTPException(status_code=400, detail="Số điện thoại này đã đăng ký")

    user = User(
        phone=request.phone.strip(),
        pin_hash=hash_pin(request.pin),
        ten=request.ten.strip(),
        che_do="nguoi_dan",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": tao_token(user.id), "user_id": user.id}

@app.post("/api/auth/login")
def login_endpoint(request: LoginRequest, http: Request, db: Session = Depends(get_db)):
    """Đăng nhập bằng số điện thoại + PIN. Sai PIN trả 401; sai quá nhiều lần trả 429."""
    phone, ip = request.phone.strip(), gioi_han.dia_chi(http)
    ma_luot = gioi_han.giu_luot_dang_nhap(phone, ip)
    kiem_tra_pin(request.pin)
    user = db.query(User).filter(User.phone == phone).first()
    if user is None or not verify_pin(request.pin, user.pin_hash):
        raise HTTPException(status_code=401, detail="Số điện thoại hoặc PIN không đúng")
    gioi_han.dang_nhap_dung(phone, ip, ma_luot)
    return {"token": tao_token(user.id), "user_id": user.id}

# --- Task 14: hồ sơ người dùng ---

@app.get("/api/me")
def get_me_endpoint(user: User = Depends(get_current_user)):
    """Trả hồ sơ của chính chủ (địa chỉ đã giải mã)."""
    return ho_so_dict(user)

@app.put("/api/me")
def update_me_endpoint(
    request: ProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Sửa hồ sơ của chính chủ. Địa chỉ lưu mã hoá, không lưu plain text."""
    if request.tuoi is not None and not (0 <= request.tuoi <= 120):
        raise HTTPException(status_code=400, detail="Tuổi phải từ 0 đến 120")
    if request.gioi_tinh is not None and request.gioi_tinh not in ["nam", "nu", "khac"]:
        raise HTTPException(status_code=400, detail="Giới tính phải là nam, nu hoặc khac")
    if request.dia_chi is not None:
        kiem_tra_dia_chi(request.dia_chi)

    if request.ten is not None:
        user.ten = request.ten
    if request.tuoi is not None:
        user.tuoi = request.tuoi
    if request.gioi_tinh is not None:
        user.gioi_tinh = request.gioi_tinh
    if request.dia_chi is not None:
        user.dia_chi_ma_hoa = ma_hoa_dia_chi(request.dia_chi)

    db.add(user)
    db.commit()
    db.refresh(user)
    return ho_so_dict(user)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
