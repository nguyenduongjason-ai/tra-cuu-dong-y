# Task 20D: đặt đầu ra sang UTF-8 TRƯỚC mọi thứ khác, để log tiếng Việt (vd. lúc
# duyệt / sửa dựng lại vector) không làm sập máy chủ khi log được ghi ra file trên Windows.
from backend.ma_hoa_dau_ra import cau_hinh_utf8
cau_hinh_utf8()

from fastapi import FastAPI, Depends, UploadFile, HTTPException, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from backend.database import init_db, engine, get_db, hash_pin, verify_pin
from backend.models import Base, User
from backend.schemas import AskRequest, AskResponse
from backend.rag import ask_rag
from backend.redflag import kiem_tra_cap_cuu
from backend import queue_cache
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
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_db()
    queue_cache.xoa_cache()  # Task 22A: dữ liệu có thể đã đổi lúc máy chủ tắt

@app.get("/health")
async def health_check():
    return {"status": "ok"}

@app.post("/api/ask", response_model=AskResponse)
def ask_endpoint(request: AskRequest):
    """
    Endpoint để hỏi câu hỏi.

    Khai báo "def" (không async) để FastAPI chạy trong threadpool:
    trong lúc Ollama đang trả lời, người khác vẫn dùng được server.
    """
    # Task 22A: câu cấp cứu đi thẳng, không đọc / ghi cache
    if kiem_tra_cap_cuu(request.cau_hoi):
        return ask_rag(request.cau_hoi, request.che_do)
    da_luu = queue_cache.lay_cache(request.cau_hoi, request.che_do)
    if da_luu is not None:
        return da_luu.model_copy(update={"tu_cache": True})
    the_he = queue_cache.the_he()  # lấy TRƯỚC khi trả lời
    kq = ask_rag(request.cau_hoi, request.che_do)
    queue_cache.ghi_cache(request.cau_hoi, request.che_do, kq, the_he)
    return kq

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
def register_endpoint(request: RegisterRequest, db: Session = Depends(get_db)):
    """Đăng ký bằng số điện thoại + PIN 6 số. Trả token + user_id."""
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
def login_endpoint(request: LoginRequest, db: Session = Depends(get_db)):
    """Đăng nhập bằng số điện thoại + PIN. Sai PIN trả 401."""
    kiem_tra_pin(request.pin)
    user = db.query(User).filter(User.phone == request.phone.strip()).first()
    if user is None or not verify_pin(request.pin, user.pin_hash):
        raise HTTPException(status_code=401, detail="Số điện thoại hoặc PIN không đúng")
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
