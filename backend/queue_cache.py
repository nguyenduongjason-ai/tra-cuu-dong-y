"""Task 22A: cache câu trả lời (bảng answer_cache trong SQLite).

Quy tắc:
- Khoá cache = câu hỏi đã chuẩn hoá + chế độ (cùng câu, chế độ khác -> khoá khác).
  Chuẩn hoá: Unicode NFC, chữ thường, bỏ dấu câu, gộp khoảng trắng. GIỮ dấu tiếng
  Việt: "ba" / "bà" / "bá" là các chữ khác nhau, bỏ dấu dễ trả nhầm câu trả lời
  của câu khác.
- Chỉ lưu câu trả lời có nguồn sách và không phải cảnh báo cấp cứu. Không lưu câu
  "chưa tìm thấy" hay "máy chủ đang bận".
- Câu cấp cứu không đọc / ghi cache (app.py kiểm tra trước khi gọi tới đây).
- Dữ liệu đã duyệt thay đổi (duyệt / từ chối / sửa / ingest) thì gọi xoa_cache():
  xoá hết bảng và tăng "thế hệ". Câu trả lời tính TRƯỚC lúc xoá mà xong SAU lúc xoá
  sẽ không được ghi (ghi_cache so thế hệ), nên không giữ lại nội dung cũ.
- Lỗi cache (CSDL bận, hỏng...) không bao giờ làm hỏng câu trả lời: chỉ in log.
  Nếu xoá cache bị lỗi thì TẮT cache (không đọc, không ghi) cho tới lần xoá thành công,
  để không trả nội dung cũ.
- Máy chủ khởi động thì xoá cache (dữ liệu có thể đã đổi lúc máy chủ tắt).
- Cache hết hạn sau THOI_HAN_CACHE; giữ tối đa SO_DONG_TOI_DA dòng (xoá dòng cũ nhất).
"""
import hashlib
import json
import re
import threading
import unicodedata
from datetime import datetime, timedelta
from typing import Optional

from backend.database import SessionLocal
from backend.models import AnswerCache
from backend.prompts import PROMPT_THEO_CHE_DO
from backend.schemas import AskResponse

THOI_HAN_CACHE = timedelta(days=7)
SO_DONG_TOI_DA = 2000

_khoa = threading.Lock()
_the_he = 0
_tat = False  # True khi lần xoá cache gần nhất bị lỗi


def chuan_hoa_cau_hoi(cau_hoi: str) -> str:
    """NFC, chữ thường, bỏ dấu câu, gộp khoảng trắng. Giữ dấu tiếng Việt."""
    s = unicodedata.normalize("NFC", cau_hoi or "").lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def chuan_hoa_che_do(che_do: str) -> str:
    """Chế độ lạ được trả lời như người dân (giống rag.ask_rag), nên dùng chung khoá."""
    return che_do if che_do in PROMPT_THEO_CHE_DO else "nguoi_dan"


def tao_khoa(cau_hoi: str, che_do: str) -> str:
    tho = chuan_hoa_cau_hoi(cau_hoi) + "|" + chuan_hoa_che_do(che_do)
    return hashlib.sha256(tho.encode("utf-8")).hexdigest()


def the_he() -> int:
    """Thế hệ cache hiện tại; lấy TRƯỚC khi bắt đầu trả lời, đưa lại cho ghi_cache."""
    return _the_he


def nen_luu(kq: AskResponse) -> bool:
    return bool(kq.nguon) and not kq.canh_bao_cap_cuu and bool(kq.cau_tra_loi)


def lay_cache(cau_hoi: str, che_do: str) -> Optional[AskResponse]:
    """Câu trả lời đã lưu (còn hạn) hoặc None."""
    if _tat:
        return None
    khoa = tao_khoa(cau_hoi, che_do)
    db = SessionLocal()
    try:
        dong = db.get(AnswerCache, khoa)
        if dong is None:
            return None
        if dong.created_at is None or datetime.utcnow() - dong.created_at > THOI_HAN_CACHE:
            db.delete(dong)
            db.commit()
            return None
        return AskResponse(**json.loads(dong.cau_tra_loi))
    except Exception as e:
        db.rollback()
        print(f"[cache] Không đọc được cache: {e}")
        return None
    finally:
        db.close()


def ghi_cache(cau_hoi: str, che_do: str, kq: AskResponse, the_he_luc_bat_dau: int) -> bool:
    """Lưu câu trả lời. Bỏ qua nếu không nên lưu hoặc dữ liệu đã đổi từ lúc bắt đầu."""
    if not nen_luu(kq):
        return False
    khoa = tao_khoa(cau_hoi, che_do)
    noi_dung = json.dumps(kq.model_dump(include={"cau_tra_loi", "nguon", "can_hoi_them", "canh_bao_cap_cuu"}),
                          ensure_ascii=False)
    with _khoa:  # so thế hệ và ghi liền một khối với xoa_cache
        if _tat or the_he_luc_bat_dau != _the_he:
            return False
        db = SessionLocal()
        try:
            db.merge(AnswerCache(cau_hoi_chuan_hoa=khoa, cau_tra_loi=noi_dung, created_at=datetime.utcnow()))
            db.commit()
            thua = db.query(AnswerCache).count() - SO_DONG_TOI_DA
            if thua > 0:
                cu = db.query(AnswerCache.cau_hoi_chuan_hoa).order_by(AnswerCache.created_at).limit(thua)
                db.query(AnswerCache).filter(AnswerCache.cau_hoi_chuan_hoa.in_([k for (k,) in cu])) \
                    .delete(synchronize_session=False)
                db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"[cache] Không ghi được cache: {e}")
            return False
        finally:
            db.close()


def xoa_cache() -> None:
    """Dữ liệu đã duyệt vừa đổi: xoá toàn bộ cache, tăng thế hệ. Không ném lỗi."""
    global _the_he, _tat
    with _khoa:
        _the_he += 1
        db = SessionLocal()
        try:
            db.query(AnswerCache).delete(synchronize_session=False)
            db.commit()
            _tat = False
        except Exception as e:
            db.rollback()
            _tat = True
            print(f"[cache] Không xoá được cache, tạm tắt cache: {e}")
        finally:
            db.close()
