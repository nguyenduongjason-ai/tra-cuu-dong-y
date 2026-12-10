"""Giới hạn số lần thử đăng nhập / đăng ký, chống dò PIN 6 số.

Đếm trong bộ nhớ của tiến trình (một worker uvicorn). Chạy nhiều worker thì mỗi
worker đếm riêng, giới hạn thực tế nhân lên theo số worker.

- Đăng nhập sai: tối đa SAI_TOI_DA_MOI_SO lần cho một số điện thoại và
  SAI_TOI_DA_MOI_IP lần cho một địa chỉ trong CUA_SO giây; vượt thì trả 429.
  Đăng nhập đúng xoá bộ đếm của số điện thoại đó.
- Đăng ký: tối đa DANG_KY_TOI_DA_MOI_IP lần mỗi địa chỉ trong CUA_SO giây,
  để không dò hàng loạt số điện thoại nào đã có tài khoản.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

CUA_SO = 15 * 60
SAI_TOI_DA_MOI_SO = 10
SAI_TOI_DA_MOI_IP = 30
DANG_KY_TOI_DA_MOI_IP = 20

# Chỉ tin header IP gốc khi yêu cầu đến từ proxy trên chính máy chủ (tunnel).
PROXY_TIN_CAY = {"127.0.0.1", "::1"}

_khoa = threading.Lock()
_dem: dict[str, deque] = defaultdict(deque)


def dia_chi(request: Request) -> str:
    """IP của người gọi; sau tunnel cục bộ thì lấy IP gốc từ header."""
    goc = request.client.host if request.client else "khong_ro"
    if goc in PROXY_TIN_CAY:
        h = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "")
        h = h.split(",")[0].strip()
        if h:
            return h
    return goc


def _lay(khoa: str, bay_gio: float) -> deque:
    """Bộ đếm của khoá, đã bỏ các lần thử cũ hơn CUA_SO. Gọi khi giữ _khoa."""
    q = _dem[khoa]
    while q and q[0] <= bay_gio - CUA_SO:
        q.popleft()
    return q


def _chan(khoa: str, toi_da: int) -> bool:
    with _khoa:
        q = _lay(khoa, time.monotonic())
        if not q:
            del _dem[khoa]  # không giữ khoá rỗng trong bộ nhớ
        return len(q) >= toi_da


def _ghi(khoa: str) -> None:
    with _khoa:
        bay_gio = time.monotonic()
        _lay(khoa, bay_gio).append(bay_gio)


def _qua_nhieu() -> HTTPException:
    return HTTPException(status_code=429, detail="Thử quá nhiều lần. Vui lòng đợi 15 phút rồi thử lại.")


def kiem_tra_dang_nhap(phone: str, ip: str) -> None:
    if _chan(f"so:{phone}", SAI_TOI_DA_MOI_SO) or _chan(f"ip:{ip}", SAI_TOI_DA_MOI_IP):
        raise _qua_nhieu()


def ghi_dang_nhap_sai(phone: str, ip: str) -> None:
    _ghi(f"so:{phone}")
    _ghi(f"ip:{ip}")


def dang_nhap_dung(phone: str) -> None:
    with _khoa:
        _dem.pop(f"so:{phone}", None)


def kiem_tra_dang_ky(ip: str) -> None:
    if _chan(f"dk:{ip}", DANG_KY_TOI_DA_MOI_IP):
        raise _qua_nhieu()
    _ghi(f"dk:{ip}")


def xoa_het() -> None:
    """Dùng trong test."""
    with _khoa:
        _dem.clear()
