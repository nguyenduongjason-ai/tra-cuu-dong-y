"""Đặt đầu ra (stdout, stderr) sang UTF-8 để in tiếng Việt không bị sập.

Trên Windows, khi đầu ra bị chuyển sang file (vd. python -m backend.ingest > log.txt)
Python dùng bảng mã cp1252 và print tiếng Việt gây UnicodeEncodeError.
"""
import sys


def cau_hinh_utf8() -> None:
    """Đặt sys.stdout và sys.stderr sang UTF-8 (errors="replace").

    Stream không có reconfigure (đã bị thay bằng đối tượng khác) thì bỏ qua, không lỗi.
    """
    for ten in ("stdout", "stderr"):
        luong = getattr(sys, ten, None)
        doi = getattr(luong, "reconfigure", None)
        if doi is None:
            continue
        try:
            doi(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass
