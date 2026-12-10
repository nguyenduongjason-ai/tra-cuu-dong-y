"""Giới hạn số lần thử đăng nhập / đăng ký, chống dò PIN 6 số.

Đếm trong bộ nhớ của tiến trình (một worker uvicorn). Chạy nhiều worker thì mỗi
worker đếm riêng, giới hạn thực tế nhân lên theo số worker; khởi động lại thì xoá đếm.

Đăng nhập, trong CUA_SO giây:
- một số điện thoại từ một địa chỉ: tối đa THU_TOI_DA_SO_IP lần sai;
- một số điện thoại từ mọi địa chỉ: tối đa THU_TOI_DA_MOI_SO lần sai. Ngưỡng này
  cao hơn nhiều, để người ngoài dò từ một máy không khoá được tài khoản thầy thuốc,
  nhưng dò rải từ nhiều máy vẫn bị chặn (10^6 khả năng PIN);
- một địa chỉ: tối đa THU_TOI_DA_MOI_IP lần thử (đúng hay sai).
Lượt thử được giữ chỗ cùng lúc với bước kiểm tra (một khoá), nên gửi song song
không vượt được ngưỡng. Đăng nhập đúng trả lại chỗ đã giữ cho số điện thoại.
Đăng ký: tối đa DANG_KY_TOI_DA_MOI_IP lần mỗi địa chỉ, để không dò hàng loạt số
điện thoại nào đã có tài khoản.
"""
import itertools
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

CUA_SO = 15 * 60
THU_TOI_DA_SO_IP = 10
THU_TOI_DA_MOI_SO = 50
THU_TOI_DA_MOI_IP = 30
DANG_KY_TOI_DA_MOI_IP = 20
DON_SAU_SO_LAN_GHI = 1000  # quét bỏ bộ đếm hết hạn sau chừng này lần ghi

# Chỉ tin header IP gốc khi yêu cầu đến từ proxy trên chính máy chủ (tunnel).
PROXY_TIN_CAY = {"127.0.0.1", "::1"}

_khoa = threading.Lock()
_dem: dict[str, deque] = defaultdict(deque)
_so_lan_ghi = 0
_ma_luot = itertools.count(1)


def chuan_hoa_so(phone: str) -> str:
    """Chỉ giữ chữ số, "+84"/"84" đầu thành "0", cắt 20 ký tự: các cách viết cùng
    một số dùng chung bộ đếm, và chuỗi dài bất thường không phình bộ nhớ."""
    so = "".join(c for c in phone if c.isdigit())
    if phone.strip().startswith("+84") or (so.startswith("84") and len(so) == 11):
        so = "0" + so[2:]
    return so[:20] or "trong"


def dia_chi(request: Request) -> str:
    """IP của người gọi; sau tunnel cục bộ thì lấy IP gốc từ header."""
    goc = request.client.host if request.client else "khong_ro"
    if goc in PROXY_TIN_CAY:
        h = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "")
        h = h.split(",")[0].strip()[:64]
        if h:
            return h
    return goc


def _lay(khoa: str, bay_gio: float) -> deque:
    """Bộ đếm của khoá (không tạo mới), đã bỏ lượt cũ hơn CUA_SO. Gọi khi giữ _khoa.

    Mỗi phần tử là (thời điểm, mã lượt) để hoàn đúng lượt của từng yêu cầu.
    """
    q = _dem.get(khoa)
    if q is None:
        return deque()
    while q and q[0][0] <= bay_gio - CUA_SO:
        q.popleft()
    if not q:
        del _dem[khoa]
    return q


def _don(bay_gio: float) -> None:
    """Bỏ mọi bộ đếm đã hết hạn. Gọi khi giữ _khoa."""
    for k in [k for k, q in _dem.items() if not q or q[-1][0] <= bay_gio - CUA_SO]:
        del _dem[k]


def _giu_cho(gioi_han: dict[str, int]) -> int:
    """Kiểm tra mọi ngưỡng và ghi một lượt thử trong CÙNG một khoá. Vượt thì 429.

    Bị từ chối thì không tạo bộ đếm mới. Trả mã lượt để hoàn lại khi cần.
    """
    global _so_lan_ghi
    with _khoa:
        bay_gio = time.monotonic()
        _so_lan_ghi += 1
        if _so_lan_ghi % DON_SAU_SO_LAN_GHI == 0:
            _don(bay_gio)
        if any(len(_lay(k, bay_gio)) >= n for k, n in gioi_han.items()):
            raise _qua_nhieu()
        ma = next(_ma_luot)
        for k in gioi_han:
            _dem[k].append((bay_gio, ma))
        return ma


def _qua_nhieu() -> HTTPException:
    return HTTPException(status_code=429, detail="Thử quá nhiều lần. Vui lòng đợi 15 phút rồi thử lại.")


def _khoa_dang_nhap(phone: str, ip: str) -> dict[str, int]:
    so = chuan_hoa_so(phone)
    return {f"so_ip:{so}|{ip}": THU_TOI_DA_SO_IP, f"so:{so}": THU_TOI_DA_MOI_SO,
            f"ip:{ip}": THU_TOI_DA_MOI_IP}


def giu_luot_dang_nhap(phone: str, ip: str) -> int:
    """Gọi TRƯỚC khi kiểm tra PIN: giữ một lượt thử, vượt ngưỡng thì 429. Trả mã lượt."""
    return _giu_cho(_khoa_dang_nhap(phone, ip))


def dang_nhap_dung(phone: str, ip: str, ma: int) -> None:
    """PIN đúng: hoàn đúng lượt `ma` cho số điện thoại (lượt theo địa chỉ vẫn tính)."""
    so = chuan_hoa_so(phone)
    with _khoa:
        for k in (f"so_ip:{so}|{ip}", f"so:{so}"):
            q = _dem.get(k)
            if q:
                for muc in q:
                    if muc[1] == ma:
                        q.remove(muc)
                        break
                if not q:
                    del _dem[k]


def giu_luot_dang_ky(ip: str) -> None:
    _giu_cho({f"dk:{ip}": DANG_KY_TOI_DA_MOI_IP})


def xoa_het() -> None:
    """Dùng trong test."""
    global _so_lan_ghi
    with _khoa:
        _dem.clear()
        _so_lan_ghi = 0
