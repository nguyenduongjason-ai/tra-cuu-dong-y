"""Task 13 + Task 14: đăng nhập tùy chọn bằng số điện thoại + PIN, hồ sơ người dùng.

- PIN hash: dùng lại hash_pin / verify_pin (bcrypt) trong backend.database,
  không viết trùng.
- Token: JWT, secret lấy từ biến môi trường JWT_SECRET, hết hạn 7 ngày.
- Địa chỉ: lưu mã hoá bằng ma_hoa_dia_chi() / giai_ma_dia_chi() (Fernet,
  key từ biến môi trường FERNET_KEY), không lưu dạng plain text.
"""

import os
from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db, hash_pin, verify_pin, ma_hoa_dia_chi, giai_ma_dia_chi
from backend.models import User

# Re-export để các module khác dùng chung một chỗ
__all__ = [
    "hash_pin",
    "verify_pin",
    "tao_token",
    "doc_token",
    "get_current_user",
    "RegisterRequest",
    "LoginRequest",
    "ProfileUpdate",
]

# Vai trò hợp lệ. Thứ tự không mang nghĩa cấp bậc: quyền cụ thể do từng API quy định.
VAI_TRO_NGUOI_DAN = "nguoi_dan"
VAI_TRO_BAC_SI = "bac_si"
VAI_TRO_ADMIN = "admin"
VAI_TRO_HOP_LE = (VAI_TRO_NGUOI_DAN, VAI_TRO_ADMIN, VAI_TRO_BAC_SI)

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_DAYS = 7


def _jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise ValueError("JWT_SECRET không được thiết lập trong biến môi trường")
    return secret


def tao_token(user_id: int) -> str:
    """Tạo JWT cho user_id, hết hạn sau 7 ngày."""
    payload = {
        "user_id": user_id,
        "exp": datetime.utcnow() + timedelta(days=JWT_EXPIRE_DAYS),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=JWT_ALGORITHM)


def doc_token(token: str) -> Optional[int]:
    """Đọc JWT, trả user_id nếu hợp lệ, ngược lại trả None."""
    try:
        payload = jwt.decode(token, _jwt_secret(), algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        return int(user_id) if user_id is not None else None
    except Exception:
        return None


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Dependency: lấy user từ header Authorization: Bearer <token>.

    Chỉ chính chủ mới xem/sửa được hồ sơ của mình, vì token mang user_id
    của người đó.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Thiếu token đăng nhập")
    user_id = doc_token(authorization[len("Bearer "):].strip())
    if user_id is None:
        raise HTTPException(status_code=401, detail="Token không hợp lệ hoặc đã hết hạn")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=401, detail="Người dùng không tồn tại")
    return user


def yeu_cau_vai_tro(*vai_tro: str):
    """Tạo dependency chỉ cho các vai trò nêu tên.

    Chưa đăng nhập -> 401 (từ get_current_user); sai vai trò -> 403.
    Vai trò đọc lại từ DB mỗi request (không tin vai trò trong token),
    nên hạ quyền có hiệu lực ngay.
    """
    for v in vai_tro:
        if v not in VAI_TRO_HOP_LE:
            raise ValueError(f"Vai trò không hợp lệ: {v}")

    def kiem_tra(user: User = Depends(get_current_user)) -> User:
        if (user.role or VAI_TRO_NGUOI_DAN) not in vai_tro:
            raise HTTPException(status_code=403, detail="Bạn không có quyền thực hiện thao tác này")
        return user

    return kiem_tra


def lay_dia_chi(user: User) -> str:
    """Giải mã địa chỉ của user, chưa có thì trả chuỗi rỗng."""
    if not user.dia_chi_ma_hoa:
        return ""
    return giai_ma_dia_chi(user.dia_chi_ma_hoa)


def ho_so_dict(user: User) -> dict:
    return {
        "ten": user.ten,
        "tuoi": user.tuoi,
        "gioi_tinh": user.gioi_tinh,
        "phone": user.phone,
        "dia_chi": lay_dia_chi(user),
        "role": user.role or VAI_TRO_NGUOI_DAN,
    }


class RegisterRequest(BaseModel):
    phone: str
    pin: str
    ten: str


class LoginRequest(BaseModel):
    phone: str
    pin: str


class ProfileUpdate(BaseModel):
    ten: Optional[str] = None
    tuoi: Optional[int] = None
    gioi_tinh: Optional[str] = None
    dia_chi: Optional[str] = None


def kiem_tra_pin(pin: str) -> None:
    """PIN bắt buộc đúng 6 chữ số."""
    if not isinstance(pin, str) or len(pin) != 6 or not pin.isdigit():
        raise HTTPException(status_code=400, detail="PIN phải là 6 chữ số")


def kiem_tra_dia_chi(dia_chi: str) -> None:
    """Địa chỉ đầy đủ: số nhà + xã/phường + huyện + tỉnh.

    Kiểm tra có ít nhất 3 phần tách nhau (3 dấu phẩy trở lên là 4 phần,
    nhưng PLAN chấp nhận ít nhất 3 phần tách nhau).
    """
    parts = [p.strip() for p in dia_chi.split(",") if p.strip()]
    if len(parts) < 3:
        raise HTTPException(
            status_code=400,
            detail="Địa chỉ phải đầy đủ số nhà, xã/phường, huyện, tỉnh",
        )
