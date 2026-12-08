"""Hàm dùng chung cho test."""
from backend import du_lieu


def pb(loai: str, id_: str) -> int:
    """Phiên bản hiện tại của bản ghi (như form vừa mở). Không có bản ghi thì 1."""
    try:
        return du_lieu.phien_ban(du_lieu.lay_ban_ghi(loai, id_))
    except du_lieu.KhongTimThay:
        return 1
