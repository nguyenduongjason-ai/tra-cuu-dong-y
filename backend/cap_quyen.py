"""Cấp / đổi vai trò người dùng bằng lệnh LOCAL trên máy chủ.

Không có API nào tự nâng quyền. Chỉ người có quyền vào máy chủ mới chạy được:

    python -m backend.cap_quyen --phone 0912345678 --role bac_si

Lệnh hỏi xác nhận trước khi đổi và ghi vào bảng audit_log.
Người được cấp quyền phải tự đăng ký tài khoản trước (không tạo tài khoản ở đây,
không hardcode tài khoản nào).
"""
import argparse
import json
import sys

from backend.auth import VAI_TRO_HOP_LE, VAI_TRO_NGUOI_DAN
from backend.database import SessionLocal, init_db
from backend.models import AuditLog, User


def che_so_dien_thoai(phone: str) -> str:
    """0912345678 -> 091***678 (in ra màn hình không lộ cả số)."""
    phone = phone or ""
    if len(phone) <= 6:
        return "***"
    return f"{phone[:3]}***{phone[-3:]}"


def tim_user(db, phone: str):
    return db.query(User).filter(User.phone == (phone or "").strip()).first()


def cap_quyen(db, phone: str, role: str) -> dict:
    """Đổi vai trò của user theo số điện thoại và ghi audit log.

    Trả {"user_id", "cu", "moi", "doi": bool}. Lỗi -> ValueError.
    """
    if role not in VAI_TRO_HOP_LE:
        raise ValueError(f"Vai trò không hợp lệ: {role}. Chọn một trong: {', '.join(VAI_TRO_HOP_LE)}")
    user = tim_user(db, phone)
    if user is None:
        raise ValueError("Không tìm thấy tài khoản với số điện thoại này. Người dùng cần đăng ký trước.")

    cu = user.role or VAI_TRO_NGUOI_DAN
    if cu == role:
        return {"user_id": user.id, "cu": cu, "moi": role, "doi": False}

    user.role = role
    db.add(AuditLog(
        user_id=None,  # None = thao tác bằng lệnh local trên máy chủ
        hanh_dong="cap_quyen",
        doi_tuong_loai="user",
        doi_tuong_id=str(user.id),
        chi_tiet=json.dumps({"cu": cu, "moi": role, "nguon": "cli_local"}, ensure_ascii=False),
    ))
    db.commit()
    return {"user_id": user.id, "cu": cu, "moi": role, "doi": True}


def main(argv=None, nhap=input) -> int:
    parser = argparse.ArgumentParser(description="Cấp vai trò người dùng (chạy trên máy chủ).")
    parser.add_argument("--phone", required=True, help="Số điện thoại đã đăng ký")
    parser.add_argument("--role", required=True, choices=VAI_TRO_HOP_LE)
    args = parser.parse_args(argv)

    init_db()
    db = SessionLocal()
    try:
        user = tim_user(db, args.phone)
        if user is None:
            print("Không tìm thấy tài khoản. Người dùng cần đăng ký trước.")
            return 1
        cu = user.role or VAI_TRO_NGUOI_DAN
        if cu == args.role:
            print(f"Tài khoản {che_so_dien_thoai(user.phone)} đã có vai trò {cu}. Không đổi gì.")
            return 0
        tra_loi = nhap(
            f"Đổi vai trò tài khoản {che_so_dien_thoai(user.phone)} ({user.ten or 'chưa có tên'}) "
            f"từ {cu} sang {args.role}? Gõ 'co' để xác nhận: "
        )
        if (tra_loi or "").strip().lower() not in ("co", "có"):
            print("Đã huỷ, không đổi gì.")
            return 1
        kq = cap_quyen(db, args.phone, args.role)
        print(f"Đã đổi vai trò: {kq['cu']} -> {kq['moi']} (đã ghi audit_log).")
        return 0
    except ValueError as e:
        print(f"Lỗi: {e}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    from backend.ma_hoa_dau_ra import cau_hinh_utf8
    cau_hinh_utf8()
    sys.exit(main())
