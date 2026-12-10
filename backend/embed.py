"""Vector BGE-M3 cho tìm kiếm.

Model (~2 GB) nạp ở lần gọi đầu, không nạp lúc import: lệnh phụ và test import
module này không phải chờ. Máy chủ gọi nap_truoc() trong luồng nền lúc khởi động.
Trong lúc đang nạp, các câu hỏi khác nhận ChuaSanSang ngay (không giữ luồng chờ);
nạp lỗi thì CHO_NAP_LAI giây sau mới thử lại.
"""
import threading
import time

CHO_NAP_LAI = 60

_model = None
_khoa = threading.Lock()
_loi_luc = 0.0


class ChuaSanSang(RuntimeError):
    """Model tìm kiếm đang nạp hoặc vừa nạp lỗi."""


def _lay_model(cho: bool = False):
    global _model, _loi_luc
    if _model is not None:
        return _model
    if not _khoa.acquire(blocking=cho):
        raise ChuaSanSang("Model tìm kiếm đang được nạp")
    try:
        if _model is None:
            if not cho and time.monotonic() - _loi_luc < CHO_NAP_LAI:
                raise ChuaSanSang("Model tìm kiếm vừa nạp lỗi, chờ thử lại")
            try:
                from sentence_transformers import SentenceTransformer
                _model = SentenceTransformer('BAAI/bge-m3')
            except Exception:
                _loi_luc = time.monotonic()
                raise
        return _model
    finally:
        _khoa.release()


def nap_truoc() -> None:
    """Nạp model sẵn (gọi trong luồng nền lúc máy chủ khởi động)."""
    try:
        _lay_model(cho=True)
    except Exception as e:
        print(f"[embed] Chưa nạp được BGE-M3: {type(e).__name__}: {e}")


def embed(text: str) -> list[float]:
    """Vector 1024 chiều của văn bản (BAAI/bge-m3)."""
    return _lay_model().encode(text).tolist()
