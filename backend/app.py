from fastapi import FastAPI, Depends, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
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
import os

app = FastAPI(title="tra-cuu-dong-y")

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

@app.get("/health")
async def health_check():
    return {"status": "ok"}

@app.post("/api/ask", response_model=AskResponse)
async def ask_endpoint(request: AskRequest):
    """
    Endpoint để hỏi câu hỏi
    """
    return ask_rag(request.cau_hoi, request.che_do)

@app.post("/api/stt")
async def speech_to_text_endpoint(file: UploadFile):
    """
    Endpoint để chuyển đổi giọng nói thành văn bản

    Args:
        file (UploadFile): File âm thanh

    Returns:
        dict: Văn bản đã chuyển đổi
    """
    # Tạo đường dẫn tạm thời
    upload_path = os.path.join("uploads", file.filename)

    # Lưu file tạm
    with open(upload_path, "wb") as buffer:
        content = await file.read()
        buffer.write(content)

    try:
        # Chuyển đổi thành văn bản
        text = speech_to_text(upload_path)

        return {"text": text}
    finally:
        # Xóa file tạm
        if os.path.exists(upload_path):
            os.remove(upload_path)

# --- Task 13: đăng nhập tùy chọn bằng số điện thoại + PIN ---

@app.post("/api/auth/register")
async def register_endpoint(request: RegisterRequest, db: Session = Depends(get_db)):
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
async def login_endpoint(request: LoginRequest, db: Session = Depends(get_db)):
    """Đăng nhập bằng số điện thoại + PIN. Sai PIN trả 401."""
    kiem_tra_pin(request.pin)
    user = db.query(User).filter(User.phone == request.phone.strip()).first()
    if user is None or not verify_pin(request.pin, user.pin_hash):
        raise HTTPException(status_code=401, detail="Số điện thoại hoặc PIN không đúng")
    return {"token": tao_token(user.id), "user_id": user.id}

# --- Task 14: hồ sơ người dùng ---

@app.get("/api/me")
async def get_me_endpoint(user: User = Depends(get_current_user)):
    """Trả hồ sơ của chính chủ (địa chỉ đã giải mã)."""
    return ho_so_dict(user)

@app.put("/api/me")
async def update_me_endpoint(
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
