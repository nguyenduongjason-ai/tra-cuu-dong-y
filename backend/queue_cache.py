"""Task 22A: cache câu trả lời (bảng answer_cache trong SQLite). Task 22B: hàng đợi (cuối file).
Task 22D: khoá cache gắn với dấu vân tay nội dung dữ liệu.

Quy tắc:
- Khoá cache = phiên bản cache + câu hỏi đã chuẩn hoá + chế độ + SHA-256 nội dung
  các file JSON dữ liệu (cùng câu, chế độ hoặc dữ liệu khác -> khoá khác). Khoá được
  tính trước khi bắt đầu trả lời và dùng đúng khoá đó khi ghi, nên câu trả lời tính
  từ dữ liệu cũ không đọc được sau khi dữ liệu đã đổi, kể cả khi tiến trình ingest
  riêng xoá cache trong lúc câu đang được trả lời. Không đọc được file JSON thì
  không dùng cache.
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
import os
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
PHIEN_BAN_CACHE = "22d"
FILE_DU_LIEU = ("benh_ly.json", "thao_duoc.json", "thuc_an.json", "kien_thuc.json")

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


def dau_van_tay_du_lieu() -> Optional[str]:
    """SHA-256 nội dung các file JSON trong DONG_Y_DATA_DIR; None nếu không đọc được."""
    thu_muc = os.environ.get("DONG_Y_DATA_DIR", "data")
    bam = hashlib.sha256()
    try:
        for ten in FILE_DU_LIEU:
            bam.update(ten.encode("utf-8") + b"\0")
            with open(os.path.join(thu_muc, ten), "rb") as f:
                for doan in iter(lambda: f.read(1024 * 1024), b""):
                    bam.update(doan)
            bam.update(b"\0")
    except OSError as e:
        print(f"[cache] Không đọc được dữ liệu để tính khoá cache: {e}")
        return None
    return bam.hexdigest()


def tao_khoa(cau_hoi: str, che_do: str) -> Optional[str]:
    """Khoá cache theo câu hỏi, chế độ và nội dung dữ liệu hiện tại.

    Trả None khi không đọc được dữ liệu: lúc đó không đọc/ghi cache, để không
    trả câu trả lời tính từ dữ liệu cũ.
    """
    van_tay = dau_van_tay_du_lieu()
    if van_tay is None:
        return None
    tho = "|".join((PHIEN_BAN_CACHE, chuan_hoa_cau_hoi(cau_hoi),
                    chuan_hoa_che_do(che_do), van_tay))
    return hashlib.sha256(tho.encode("utf-8")).hexdigest()


def the_he() -> int:
    """Thế hệ cache hiện tại; lấy TRƯỚC khi bắt đầu trả lời, đưa lại cho ghi_cache."""
    return _the_he


def nen_luu(kq: AskResponse) -> bool:
    return (bool(kq.nguon) and not kq.canh_bao_cap_cuu
            and not kq.can_hoi_them and bool(kq.cau_tra_loi))


def lay_cache(cau_hoi: str, che_do: str, khoa: Optional[str] = None) -> Optional[AskResponse]:
    """Câu trả lời đã lưu (còn hạn) hoặc None.

    Truyền khoa đã tính trước khi bắt đầu trả lời để đọc/ghi cùng một khoá.
    """
    if _tat:
        return None
    if khoa is None:
        khoa = tao_khoa(cau_hoi, che_do)
    if khoa is None:
        return None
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


def ghi_cache(cau_hoi: str, che_do: str, kq: AskResponse, the_he_luc_bat_dau: int,
              khoa: Optional[str] = None) -> bool:
    """Lưu câu trả lời. Bỏ qua nếu không nên lưu hoặc dữ liệu đã đổi từ lúc bắt đầu.

    Truyền khoa đã tính trước khi bắt đầu trả lời: nếu JSON đổi trong lúc model
    đang trả lời, câu trả lời chỉ ghi dưới khoá cũ nên lần hỏi sau không đọc được.
    """
    if not nen_luu(kq):
        return False
    if khoa is None:
        khoa = tao_khoa(cau_hoi, che_do)
    if khoa is None:
        return False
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


# ======================= Task 22B: hàng đợi gọi model =======================
#
# Model chạy trên 1 GPU, mỗi lúc chỉ trả lời được 1–2 câu. Câu chưa có trong cache
# được xếp hàng; người hỏi nhận mã yêu cầu + vị trí chờ, rồi hỏi lại kết quả bằng
# GET /api/ask/{ma}. Luồng xử lý là thread (không phụ thuộc vòng lặp asyncio).
# - Tối đa SUC_CHUA câu ĐANG CHỜ; đầy thì báo bận (503), không nhận thêm.
# - Cùng câu + cùng chế độ đang chờ / đang xử lý thì dùng chung một yêu cầu.
# - Trước khi gọi model, xem lại cache (yêu cầu khác có thể vừa trả lời xong).
# - Kết quả giữ GIU_KET_QUA rồi bỏ. Chỉ chạy 1 tiến trình máy chủ (uvicorn 1 worker).

import math  # noqa: E402
import secrets  # noqa: E402
import time  # noqa: E402
from collections import deque  # noqa: E402
from typing import Any, Dict  # noqa: E402

SUC_CHUA = 50
GIU_KET_QUA = 600  # giây
THOI_GIAN_TB_MAC_DINH = 20.0  # giây / câu, trước khi đo được thật
CAU_LOI = "Có lỗi khi trả lời câu này, vui lòng hỏi lại sau ít phút."


class HangDoiDay(Exception):
    """Đang có quá nhiều câu chờ."""


def so_luong_xu_ly_tu_env() -> int:
    try:
        n = int(os.environ.get("DONG_Y_SO_LUONG_XU_LY", "1"))
    except ValueError:
        n = 1
    return min(max(n, 1), 2)


class HangDoi:
    def __init__(self, so_luong_xu_ly: int = 1, suc_chua: int = SUC_CHUA):
        self.so_luong_xu_ly = so_luong_xu_ly
        self.suc_chua = suc_chua
        self._cv = threading.Condition()
        self._cho: deque = deque()            # mã đang chờ, theo thứ tự
        self._yc: Dict[str, Dict[str, Any]] = {}
        self._theo_khoa: Dict[str, str] = {}  # khoá cache -> mã (chưa xong)
        self._thoi_gian_tb = THOI_GIAN_TB_MAC_DINH
        self._luong: list = []
        self._dung = False

    # ---------- phía người hỏi ----------

    def gui(self, cau_hoi: str, che_do: str) -> Dict[str, Any]:
        # Không tính được khoá (dữ liệu không đọc được) thì không gộp câu trùng:
        # mỗi câu một yêu cầu riêng, và _tra_loi sẽ không dùng cache.
        khoa = tao_khoa(cau_hoi, che_do) or f"khong-cache:{secrets.token_urlsafe(16)}"
        with self._cv:
            if self._dung:
                raise HangDoiDay()
            self._don_ket_qua_cu()
            ma = self._theo_khoa.get(khoa)
            if ma is None:
                if len(self._cho) >= self.suc_chua:
                    raise HangDoiDay()
                ma = secrets.token_urlsafe(16)
                self._yc[ma] = {"cau_hoi": cau_hoi, "che_do": che_do, "khoa": khoa,
                                "trang_thai": "dang_cho", "ket_qua": None, "luc_xong": None}
                self._theo_khoa[khoa] = ma
                self._cho.append(ma)
                self._dam_bao_luong()
                self._cv.notify()
            return self._mo_ta(ma)

    def xem(self, ma: str) -> Optional[Dict[str, Any]]:
        with self._cv:
            self._don_ket_qua_cu()
            return self._mo_ta(ma) if ma in self._yc else None

    def _mo_ta(self, ma: str) -> Dict[str, Any]:
        yc = self._yc[ma]
        kq: Dict[str, Any] = {"ma_yeu_cau": ma, "trang_thai": yc["trang_thai"]}
        if yc["trang_thai"] == "dang_cho":
            vi_tri = self._cho.index(ma) + 1
            dang_chay = sum(1 for x in self._yc.values() if x["trang_thai"] == "dang_xu_ly")
            kq["vi_tri"] = vi_tri
            kq["thoi_gian_cho_uoc_tinh_giay"] = math.ceil(
                math.ceil((vi_tri + dang_chay) / self.so_luong_xu_ly) * self._thoi_gian_tb)
        elif yc["trang_thai"] == "dang_xu_ly":
            kq["vi_tri"] = 0
            kq["thoi_gian_cho_uoc_tinh_giay"] = math.ceil(self._thoi_gian_tb)
        else:
            kq["ket_qua"] = yc["ket_qua"]
        return kq

    def dung(self) -> None:
        """Bỏ các câu đang chờ và cho luồng xử lý thoát (câu đang chạy dở vẫn chạy xong)."""
        with self._cv:
            self._dung = True
            for ma in self._cho:
                self._yc[ma]["cau_hoi"] = ""  # không giữ câu hỏi gốc của câu bị bỏ
                self._theo_khoa.pop(self._yc[ma]["khoa"], None)
            self._cho.clear()
            self._cv.notify_all()

    def _don_ket_qua_cu(self) -> None:
        bay_gio = time.monotonic()
        for ma in [m for m, x in self._yc.items() if x["luc_xong"] and bay_gio - x["luc_xong"] > GIU_KET_QUA]:
            del self._yc[ma]

    # ---------- phía xử lý ----------

    def _dam_bao_luong(self) -> None:
        self._luong = [t for t in self._luong if t.is_alive()]
        while len(self._luong) < self.so_luong_xu_ly:
            t = threading.Thread(target=self._chay, name="hang-doi-model", daemon=True)
            t.start()
            self._luong.append(t)

    def _chay(self) -> None:
        while True:
            with self._cv:
                while not self._cho and not self._dung:
                    self._cv.wait()
                if self._dung:
                    return
                ma = self._cho.popleft()
                yc = self._yc[ma]
                yc["trang_thai"] = "dang_xu_ly"
            bat_dau = time.monotonic()
            trang_thai, ket_qua = self._tra_loi(yc["cau_hoi"], yc["che_do"])
            with self._cv:
                yc["trang_thai"], yc["ket_qua"], yc["luc_xong"] = trang_thai, ket_qua, time.monotonic()
                yc["cau_hoi"] = ""  # xong/lỗi thì không giữ câu hỏi gốc, chỉ giữ kết quả
                self._theo_khoa.pop(yc["khoa"], None)
                self._thoi_gian_tb = 0.7 * self._thoi_gian_tb + 0.3 * (time.monotonic() - bat_dau)

    @staticmethod
    def _tra_loi(cau_hoi: str, che_do: str):
        from backend import rag  # gọi qua module để dễ thay bằng hàm giả khi test
        try:
            khoa = tao_khoa(cau_hoi, che_do)  # tính TRƯỚC khi trả lời (Task 22D)
            da_luu = lay_cache(cau_hoi, che_do, khoa=khoa)
            if da_luu is not None:
                return "xong", da_luu.model_copy(update={"tu_cache": True})
            g = the_he()
            kq = rag.ask_rag(cau_hoi, che_do)
            ghi_cache(cau_hoi, che_do, kq, g, khoa=khoa)
            return "xong", kq
        except Exception as e:  # không để một câu lỗi làm chết luồng xử lý
            print(f"[hang_doi] Lỗi khi trả lời: {e!r}")
            return "loi", AskResponse(cau_tra_loi=CAU_LOI, nguon=[], can_hoi_them=False, canh_bao_cap_cuu=False)


hang_doi = HangDoi(so_luong_xu_ly_tu_env())
