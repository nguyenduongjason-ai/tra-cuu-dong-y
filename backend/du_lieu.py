"""Kho dữ liệu Nam Y Trúc Lâm: file JSON trong data/ là NGUỒN GỐC (source of truth).

- Đọc / ghi benh_ly.json, thao_duoc.json, thuc_an.json, bai_thuoc.json, giữ nguyên cấu trúc
  bọc ngoài ({"disease_database": {"records": [...]}}...).
- Ghi nguyên tử: ghi ra file tạm cùng thư mục rồi os.replace, không bao giờ để
  file JSON dở dang khi mất điện / lỗi giữa chừng.
- khoa_thao_tac(): khoá dùng chung cho cả một thao tác (đọc, ghi JSON, dựng
  vector, ghi audit). Gồm khoá luồng (RLock) + khoá file .khoa_du_lieu trong thư
  mục dữ liệu, nên chặn được cả lệnh `python -m backend.ingest` chạy cùng lúc với
  máy chủ, và vẫn đúng nếu sau này chạy nhiều worker. Gọi lồng nhau trong cùng
  luồng được (đếm số lần vào).
- Đường dẫn thư mục cấu hình bằng DONG_Y_DATA_DIR (test dùng thư mục tạm).

Không có hàm nào ở đây ghi vector: đồng bộ vector nằm ở backend.ingest.
"""
import copy
from collections import Counter
import json
import os
import tempfile
import threading
from urllib.parse import urlparse
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# loai -> (tên file, khoá bọc ngoài)
LOAI = {
    "benh": ("benh_ly.json", "disease_database"),
    "thuoc": ("thao_duoc.json", "herb_database"),
    "mon_an": ("thuc_an.json", "food_database"),
    "bai_thuoc": ("bai_thuoc.json", "prescription_database"),
}

# Bài thuốc (phương thuốc chép từ sách, ví dụ Nam dược thần hiệu Quyển I-X).
# Mỗi bài thuốc là MỘT phương trong sách, đứng riêng:
#   benh_id      mã bệnh trong benh_ly.json mà sách xếp phương này vào (bắt buộc khi duyệt)
#   muc_benh     tên mục bệnh như sách in (ví dụ "Trúng phong")
#   chu_tri      câu chủ trị của sách ("Kinh trị trúng phong, cấm khẩu...")
#   thanh_phan   các vị kèm lượng, mỗi vị một chuỗi ("Trắc bá diệp (bỏ cành) 1 nắm")
#   vi_thuoc_id  mã vị trong thao_duoc.json tra được (có thể thiếu vị không có trong sách)
#   cach_dung    nguyên văn cách bào chế và cách dùng
#   luu_y        cảnh báo (vị độc, động vật được bảo vệ...)
# Đoạn văn nhúng vector chỉ lấy chữ của chính bài thuốc, không ghép nội dung vị thuốc,
# nên sửa / từ chối một vị thuốc không làm bài thuốc về chờ duyệt. Ngược lại với
# benh.bai_thuoc_id (tên cũ, thực chất là mã VỊ THUỐC): đoạn văn bệnh có ghép nội dung thuốc.

TRANG_THAI_HOP_LE = ("pending", "verified", "rejected")
LOC_TRANG_THAI = TRANG_THAI_HOP_LE + ("tat_ca",)

# Trường được sửa qua hàm sửa nội dung, kèm kiểu. KHÔNG có id, verification_status
# và các trường duyệt: những trường đó chỉ đổi qua cap_nhat_trang_thai().
TRUONG_DUOC_SUA = {
    "benh": {
        "ten": str, "ten_khoa_hoc": str, "trieu_chung": list, "mo_ta": str,
        "bai_thuoc_id": list, "nen_an": list, "nen_kieng": list,
        "nguon_sach": str, "trang": int,
    },
    "thuoc": {
        "ten": str, "ten_khoa_hoc": str, "ten_han_viet": str, "tac_dung": str,
        "cach_dung": str, "lieu_luong": str, "luu_y": str,
        "nguon_sach": str, "trang": int,
    },
    # Món ăn có thể lấy từ nguồn web (báo, bệnh viện): khi đó trang = 0 và
    # nguon_url là danh sách link http(s) của trang chứa thông tin.
    "mon_an": {
        "ten": str, "nen_an_cho_benh_id": list, "nen_kieng_cho_benh_id": list,
        "ghi_chu": str, "rau": str, "nguyen_lieu": list, "cach_lam": str,
        "ho_tro": list, "luu_y": str, "nguon_url": list,
        "nguon_sach": str, "trang": int,
    },
    "bai_thuoc": {
        "ten": str, "benh_id": str, "muc_benh": str, "chu_tri": str,
        "thanh_phan": list, "vi_thuoc_id": list, "cach_dung": str, "luu_y": str,
        "nguon_sach": str, "trang": int,
    },
}

DO_DAI_TOI_DA = 5000  # ký tự mỗi chuỗi
SO_PHAN_TU_TOI_DA = 100  # phần tử mỗi danh sách

_khoa_luong = threading.RLock()
_cuc_bo = threading.local()
THOI_GIAN_CHO_KHOA = 60  # giây


def _khoa_file(fd) -> None:
    het_han = time.monotonic() + THOI_GIAN_CHO_KHOA
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError:
            if time.monotonic() > het_han:
                raise TimeoutError("Dữ liệu đang được thao tác khác giữ quá lâu, thử lại sau")
            time.sleep(0.05)


def _mo_khoa_file(fd) -> None:
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def khoa_thao_tac():
    """Giữ khoá dữ liệu trong suốt một thao tác. Lồng nhau trong cùng luồng được."""
    with _khoa_luong:
        sau = getattr(_cuc_bo, "sau", 0)
        if sau:
            _cuc_bo.sau = sau + 1
            try:
                yield
            finally:
                _cuc_bo.sau -= 1
            return
        thu_muc = thu_muc_du_lieu()
        os.makedirs(thu_muc, exist_ok=True)
        fd = os.open(os.path.join(thu_muc, ".khoa_du_lieu"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _khoa_file(fd)
            _cuc_bo.sau = 1
            try:
                yield
            finally:
                _cuc_bo.sau = 0
                _mo_khoa_file(fd)
        finally:
            os.close(fd)


class KhongTimThay(LookupError):
    """Không có loại / bản ghi được yêu cầu."""


class LoiDuLieu(ValueError):
    """Dữ liệu gửi lên không hợp lệ hoặc vi phạm ràng buộc."""


class XungDotPhienBan(LoiDuLieu):
    """Bản ghi đã bị người khác đổi sau khi form được mở (phiên bản không khớp)."""


def thu_muc_du_lieu() -> str:
    return os.environ.get("DONG_Y_DATA_DIR", "data")


def _duong_dan(loai: str) -> str:
    if loai not in LOAI:
        raise KhongTimThay(f"Loại dữ liệu không hợp lệ: {loai}")
    return os.path.join(thu_muc_du_lieu(), LOAI[loai][0])


def _doc_tho(loai: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Đọc file, trả (dữ liệu gốc, danh sách bản ghi trỏ vào dữ liệu gốc).

    Mọi bản ghi phải có id cố định trong file (không tự gán theo vị trí, vì chèn /
    xoá / sắp xếp sẽ làm id trỏ sang bản ghi khác).
    """
    duong_dan = _duong_dan(loai)
    khoa_boc = LOAI[loai][1]
    if not os.path.exists(duong_dan):
        goc = {khoa_boc: {"records": []}}
    else:
        with open(duong_dan, "r", encoding="utf-8") as f:
            goc = json.load(f)
    if not isinstance(goc, dict) or not isinstance(goc.get(khoa_boc), dict) \
            or not isinstance(goc[khoa_boc].get("records"), list):
        raise LoiDuLieu(f"{LOAI[loai][0]} sai cấu trúc, cần {{\"{khoa_boc}\": {{\"records\": [...]}}}}")
    ds = goc[khoa_boc]["records"]

    ids = [r.get("id") if isinstance(r, dict) else None for r in ds]
    if not all(isinstance(x, str) and x for x in ids):
        raise LoiDuLieu(f"{LOAI[loai][0]} có id trống hoặc không phải chuỗi")
    trung = {x for x, n in Counter(ids).items() if n > 1}
    if trung:
        raise LoiDuLieu(f"{LOAI[loai][0]} có id trống hoặc trùng: {sorted(str(x) for x in trung)}")
    return goc, ds


def _ghi_nguyen_tu(loai: str, goc: Dict[str, Any]) -> None:
    duong_dan = _duong_dan(loai)
    thu_muc = os.path.dirname(os.path.abspath(duong_dan))
    os.makedirs(thu_muc, exist_ok=True)
    fd, tam = tempfile.mkstemp(prefix=".tam_", suffix=".json", dir=thu_muc)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(goc, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        # Windows không cho thay file đang được mở đọc (doc_chi_doc đọc không khoá):
        # thử lại vài lần trong khoảng nửa giây.
        for lan in range(10):
            try:
                os.replace(tam, duong_dan)
                break
            except PermissionError:
                if lan == 9:
                    raise LoiDuLieu("Dữ liệu đang được đọc, chưa ghi được. Vui lòng thử lại.")
                time.sleep(0.05)
    except BaseException:
        if os.path.exists(tam):
            os.remove(tam)
        raise


def lay_danh_sach(loai: str) -> List[Dict[str, Any]]:
    """Bản sao danh sách bản ghi của một loại (sửa bản sao không ảnh hưởng file)."""
    with khoa_thao_tac():
        return copy.deepcopy(_doc_tho(loai)[1])


_bo_nho_doc: Dict[str, Tuple[Tuple[int, int, int], List[Dict[str, Any]]]] = {}
_khoa_bo_nho = threading.Lock()


def doc_chi_doc(loai: str) -> List[Dict[str, Any]]:
    """Danh sách bản ghi để ĐỌC (trang danh mục, tra kho sách): KHÔNG được sửa.

    Không chờ khoá dữ liệu: file JSON luôn được thay nguyên tử (os.replace) nên đọc
    lúc nào cũng thấy một bản đầy đủ. Giữ bản đã đọc theo (mtime, kích thước) của
    file; file đổi thì đọc lại. Cần bản để sửa thì dùng lay_danh_sach().
    """
    duong_dan = _duong_dan(loai)
    try:
        st = os.stat(duong_dan)
        # os.replace tạo file mới nên st_ino đổi, kể cả khi mtime / kích thước trùng
        dau = (st.st_ino, st.st_mtime_ns, st.st_size)
    except FileNotFoundError:
        dau = (0, 0, 0)
    with _khoa_bo_nho:
        co = _bo_nho_doc.get(duong_dan)
        if co and co[0] == dau:
            return co[1]
    ds = _doc_tho(loai)[1]
    # Chỉ lưu khi file không đổi trong lúc đọc, để một lượt đọc chậm không ghi
    # bản cũ đè lên bản mới mà luồng khác vừa lưu.
    try:
        st = os.stat(duong_dan)
        sau = (st.st_ino, st.st_mtime_ns, st.st_size)
    except FileNotFoundError:
        sau = (0, 0, 0)
    if sau == dau:
        with _khoa_bo_nho:
            _bo_nho_doc[duong_dan] = (dau, ds)
    return ds


def lay_ban_ghi(loai: str, id_: str) -> Dict[str, Any]:
    with khoa_thao_tac():
        for r in _doc_tho(loai)[1]:
            if r.get("id") == id_:
                return copy.deepcopy(r)
    raise KhongTimThay(f"Không có {loai} id={id_}")


def trang_thai(record: Optional[Dict[str, Any]]) -> str:
    """Thiếu trường hoặc giá trị lạ thì coi như pending."""
    tt = (record or {}).get("verification_status")
    return tt if tt in TRANG_THAI_HOP_LE else "pending"


def phien_ban(record: Dict[str, Any]) -> int:
    """Số phiên bản của bản ghi. Thiếu trường = 1 (bản ghi cũ). Sai kiểu -> LoiDuLieu."""
    pb = (record or {}).get("phien_ban", 1)
    if isinstance(pb, bool) or not isinstance(pb, int) or pb < 1:
        raise LoiDuLieu(f"Bản ghi {(record or {}).get('id')} có phien_ban không hợp lệ: {pb!r}")
    return pb


def kiem_tra_phien_ban(record: Dict[str, Any], phien_ban_du_kien: Optional[int]) -> None:
    """Chặn form cũ ghi đè. Gọi TRONG khoa_thao_tac(), trước khi ghi bất cứ gì.

    phien_ban_du_kien=None: bỏ qua kiểm tra (chỉ dành cho lệnh nội bộ / test;
    API admin luôn bắt buộc gửi phiên bản).
    """
    hien_tai = phien_ban(record)
    if phien_ban_du_kien is None:
        return
    if isinstance(phien_ban_du_kien, bool) or not isinstance(phien_ban_du_kien, int)             or phien_ban_du_kien != hien_tai:
        raise XungDotPhienBan(
            f"Bản ghi {record.get('id')} đã bị thay đổi (phiên bản hiện tại {hien_tai}, "
            f"form đang mở phiên bản {phien_ban_du_kien}). Tải lại rồi làm lại.")


def ds_ban_ghi(loc: str = "pending") -> List[Dict[str, Any]]:
    """Bản ghi mọi loại theo trạng thái (pending / verified / rejected / tat_ca), đủ nội dung."""
    if loc not in LOC_TRANG_THAI:
        raise LoiDuLieu(f"Bộ lọc trạng thái không hợp lệ: {loc}")
    with khoa_thao_tac():
        kq = []
        for loai in LOAI:
            for r in _doc_tho(loai)[1]:
                tt = trang_thai(r)
                if loc == "tat_ca" or tt == loc:
                    kq.append({"loai": loai, "id": r["id"], "ten": r.get("ten", ""),
                               "verification_status": tt, "phien_ban": phien_ban(r),
                               "noi_dung": copy.deepcopy(r)})
        return kq


def ds_cho_duyet() -> List[Dict[str, Any]]:
    """Mọi bản ghi đang chờ duyệt (pending hoặc thiếu trạng thái), đủ nội dung."""
    return ds_ban_ghi("pending")


def _chuoi_co_noi_dung(x: Any) -> bool:
    return isinstance(x, str) and bool(x.strip())


def la_url_hop_le(x: Any) -> bool:
    """Link nguồn chỉ nhận http/https có tên miền, không khoảng trắng."""
    if not isinstance(x, str) or any(c.isspace() for c in x):
        return False
    try:
        phan = urlparse(x)
        phan.port  # cổng sai dạng (chữ, quá lớn) ném ValueError
    except ValueError:  # ví dụ "https://[::1" thiếu ngoặc đóng
        return False
    return phan.scheme in ("http", "https") and bool(phan.hostname)


def loi_khi_duyet(loai: str, record: Dict[str, Any]) -> List[str]:
    """Các lý do KHÔNG được duyệt bản ghi này (rỗng = được duyệt).

    Mọi loại: phải có tên, nguồn sách và số trang (số nguyên > 0).
    Bệnh: mọi bai_thuoc_id phải trỏ tới thuốc CÓ THẬT và ĐÃ DUYỆT (ví dụ BT001,
    BT002 chưa có -> không duyệt; thầy thuốc duyệt thuốc trước hoặc bỏ liên kết).
    Kiểm tra kiểu an toàn: dữ liệu sai kiểu thì báo lỗi, không làm sập.
    """
    loi = []
    if not isinstance(record, dict):
        return ["Bản ghi sai cấu trúc"]
    if not _chuoi_co_noi_dung(record.get("ten")):
        loi.append("Thiếu tên")
    if not _chuoi_co_noi_dung(record.get("nguon_sach")):
        loi.append("Thiếu nguồn sách")
    trang = record.get("trang")
    co_trang = not isinstance(trang, bool) and isinstance(trang, int) and trang > 0
    if loai == "mon_an" and not co_trang:
        # Món ăn từ nguồn web: thay số trang bằng link nguồn hợp lệ.
        url = record.get("nguon_url")
        if not (isinstance(url, list) and url and all(la_url_hop_le(u) for u in url)):
            loi.append("Thiếu số trang hoặc link nguồn (nguon_url là danh sách link http/https)")
    elif not co_trang:
        loi.append("Thiếu số trang (phải là số nguyên lớn hơn 0)")
    if loai == "benh":
        lien_ket = record.get("bai_thuoc_id") or []
        if not isinstance(lien_ket, list) or not all(isinstance(m, str) for m in lien_ket):
            loi.append("bai_thuoc_id phải là danh sách mã thuốc")
        else:
            thuoc = {t["id"]: t for t in _doc_tho("thuoc")[1]}
            thieu = [m for m in lien_ket if m not in thuoc]
            chua_duyet = [m for m in lien_ket if m in thuoc and trang_thai(thuoc[m]) != "verified"]
            if thieu:
                loi.append(f"Bài thuốc chưa có dữ liệu: {', '.join(thieu)}")
            if chua_duyet:
                loi.append(f"Thuốc liên kết chưa được duyệt: {', '.join(chua_duyet)}")
    if loai == "bai_thuoc":
        loi += _loi_bai_thuoc(record)
    return loi


def _loi_bai_thuoc(record: Dict[str, Any]) -> List[str]:
    """Điều kiện riêng để duyệt bài thuốc (ngoài tên, nguồn, trang).

    Phải có chủ trị, cách dùng, ít nhất một vị trong thanh_phan; benh_id trỏ tới
    bệnh có thật; mọi mã trong vi_thuoc_id phải có thật trong thao_duoc.json.
    Vị thuốc liên kết KHÔNG cần đã duyệt: đoạn văn bài thuốc không ghép nội dung vị.
    """
    loi = []
    if not _chuoi_co_noi_dung(record.get("chu_tri")):
        loi.append("Thiếu chủ trị")
    if not _chuoi_co_noi_dung(record.get("cach_dung")):
        loi.append("Thiếu cách dùng")
    tp = record.get("thanh_phan")
    if not isinstance(tp, list) or not tp or not all(_chuoi_co_noi_dung(x) for x in tp):
        loi.append("thanh_phan phải là danh sách vị thuốc, không rỗng")
    benh_id = record.get("benh_id")
    if not _chuoi_co_noi_dung(benh_id):
        loi.append("Thiếu mã bệnh (benh_id)")
    elif benh_id not in {b["id"] for b in _doc_tho("benh")[1]}:
        loi.append(f"Bệnh chưa có dữ liệu: {benh_id}")
    vi = record.get("vi_thuoc_id") or []
    if not isinstance(vi, list) or not all(isinstance(m, str) for m in vi):
        loi.append("vi_thuoc_id phải là danh sách mã thuốc")
    else:
        co = {t["id"] for t in _doc_tho("thuoc")[1]}
        thieu = [m for m in vi if m not in co]
        if thieu:
            loi.append(f"Vị thuốc chưa có dữ liệu: {', '.join(thieu)}")
    return loi


def _ma_benh_lien_ket(loai: str, id_: str) -> List[str]:
    """Mã bệnh có thuốc này trong bai_thuoc_id (chỉ thuốc mới làm bệnh về chờ duyệt)."""
    if loai == "thuoc":
        return [b["id"] for b in _doc_tho("benh")[1] if id_ in (b.get("bai_thuoc_id") or [])]
    return []


def benh_se_bi_ha(loai: str, id_: str, truoc: Dict[str, Any], trang_thai_moi: str,
                  thay_doi: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Bệnh ĐÃ DUYỆT sẽ bị đưa về pending nếu thao tác này làm THUỐC mất verified.

    Chỉ khi thuốc đang verified và trạng thái mới không phải verified (sửa -> pending,
    hoặc từ chối). Món ăn là phần bổ trợ, không phải điều kiện duyệt bệnh, nên luôn
    trả [] (Task 20E): đoạn văn bệnh vốn chỉ đưa vào món ăn đã verified.
    Bệnh pending / rejected không bị đụng tới. Không ghi gì; gọi trong khoa_thao_tac().
    thay_doi được giữ trong chữ ký để admin gọi như cũ.
    Trả [{id, trang_thai_cu, trang_thai_moi, phien_ban_cu, phien_ban_moi}].
    """
    if loai != "thuoc" or trang_thai(truoc) != "verified" or trang_thai_moi == "verified":
        return []
    benh = {b["id"]: b for b in _doc_tho("benh")[1]}
    kq = []
    for m in dict.fromkeys(_ma_benh_lien_ket(loai, id_)):
        b = benh.get(m)
        if b is not None and trang_thai(b) == "verified":
            pb = phien_ban(b)
            kq.append({"id": m, "trang_thai_cu": "verified", "trang_thai_moi": "pending",
                       "phien_ban_cu": pb, "phien_ban_moi": pb + 1})
    return kq


def _ha_benh(loai: str, id_: str, ds_ha: List[Dict[str, Any]]) -> None:
    """Ghi JSON bệnh: đưa các bệnh trong ds_ha về pending, tăng phiên bản."""
    if not ds_ha:
        return
    goc, ds = _doc_tho("benh")
    can_ha = {x["id"]: x for x in ds_ha}
    luc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for b in ds:
        x = can_ha.get(b.get("id"))
        if x is None:
            continue
        b["verification_status"] = "pending"
        b["phien_ban"] = x["phien_ban_moi"]
        b["ly_do_ve_cho_duyet"] = f"Thuốc {id_} đã bị sửa hoặc từ chối, cần duyệt lại bệnh này"
        b["thoi_diem_ve_cho_duyet"] = luc
    _ghi_nguyen_tu("benh", goc)


def cap_nhat_trang_thai(loai: str, id_: str, trang_thai_moi: str, nguoi_duyet_id: Optional[int] = None,
                        ghi_chu: Optional[str] = None,
                        phien_ban_du_kien: Optional[int] = None
                        ) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]]]:
    """Đổi verification_status. Trả (bản trước, bản sau, bệnh bị hạ).

    Duyệt (verified) phải qua loi_khi_duyet(). Ghi kèm người duyệt, thời điểm, ghi chú.
    Phiên bản phải khớp (nếu có gửi), thành công thì phiên bản tăng 1.
    Từ chối thuốc đang verified thì bệnh đã duyệt liên quan về pending (ghi JSON
    bệnh TRƯỚC); món ăn không làm bệnh về pending. Duyệt thuốc KHÔNG tự duyệt lại bệnh.
    """
    if trang_thai_moi not in TRANG_THAI_HOP_LE:
        raise LoiDuLieu(f"Trạng thái không hợp lệ: {trang_thai_moi}")
    if ghi_chu is not None and (not isinstance(ghi_chu, str) or len(ghi_chu) > DO_DAI_TOI_DA):
        raise LoiDuLieu("Ghi chú không hợp lệ")
    with khoa_thao_tac():
        goc, ds = _doc_tho(loai)
        r = next((x for x in ds if x.get("id") == id_), None)
        if r is None:
            raise KhongTimThay(f"Không có {loai} id={id_}")
        kiem_tra_phien_ban(r, phien_ban_du_kien)
        if trang_thai_moi == "verified":
            loi = loi_khi_duyet(loai, r)
            if loi:
                raise LoiDuLieu("Không duyệt được: " + "; ".join(loi))
        truoc = copy.deepcopy(r)
        ds_ha = benh_se_bi_ha(loai, id_, truoc, trang_thai_moi)
        r["verification_status"] = trang_thai_moi
        r["nguoi_duyet_id"] = nguoi_duyet_id
        r["thoi_diem_duyet"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        r["ghi_chu_duyet"] = ghi_chu or ""
        r["phien_ban"] = phien_ban(truoc) + 1
        if trang_thai_moi == "verified":  # đã duyệt lại: bỏ ghi chú "về chờ duyệt" cũ
            r.pop("ly_do_ve_cho_duyet", None)
            r.pop("thoi_diem_ve_cho_duyet", None)
        _ha_benh(loai, id_, ds_ha)  # bệnh về pending trước: lỗi giữa chừng thì chỉ thừa an toàn
        _ghi_nguyen_tu(loai, goc)
        return truoc, copy.deepcopy(r), ds_ha


def _kiem_tra_gia_tri(truong: str, kieu: type, gia_tri: Any) -> Any:
    if kieu is str:
        if not isinstance(gia_tri, str) or len(gia_tri) > DO_DAI_TOI_DA:
            raise LoiDuLieu(f"{truong} phải là chuỗi tối đa {DO_DAI_TOI_DA} ký tự")
        return gia_tri.strip()
    if kieu is int:
        if isinstance(gia_tri, bool) or not isinstance(gia_tri, int) or gia_tri < 0:
            raise LoiDuLieu(f"{truong} phải là số nguyên không âm")
        return gia_tri
    if kieu is list:
        if not isinstance(gia_tri, list) or len(gia_tri) > SO_PHAN_TU_TOI_DA \
                or not all(isinstance(x, str) and len(x) <= DO_DAI_TOI_DA for x in gia_tri):
            raise LoiDuLieu(f"{truong} phải là danh sách chuỗi (tối đa {SO_PHAN_TU_TOI_DA} phần tử)")
        return [x.strip() for x in gia_tri]
    raise LoiDuLieu(f"Không sửa được {truong}")


def kiem_tra_thay_doi(loai: str, thay_doi: Dict[str, Any]) -> Dict[str, Any]:
    """Kiểm tra (không ghi gì) và trả bản đã làm sạch của các trường muốn sửa."""
    if loai not in TRUONG_DUOC_SUA:
        raise KhongTimThay(f"Loại dữ liệu không hợp lệ: {loai}")
    if not isinstance(thay_doi, dict) or not thay_doi:
        raise LoiDuLieu("Không có gì để sửa")
    cho_phep = TRUONG_DUOC_SUA[loai]
    la = sorted(set(thay_doi) - set(cho_phep))
    if la:
        raise LoiDuLieu(f"Không được sửa các trường: {', '.join(la)}")
    sach = {k: _kiem_tra_gia_tri(k, cho_phep[k], v) for k, v in thay_doi.items()}
    url_sai = [u for u in sach.get("nguon_url", []) if not la_url_hop_le(u)]
    if url_sai:
        raise LoiDuLieu(f"nguon_url có link không hợp lệ (chỉ nhận http/https): {', '.join(url_sai[:3])}")
    if "ten" in sach and not sach["ten"]:
        raise LoiDuLieu("Tên không được để trống")
    return sach


def sua_noi_dung(loai: str, id_: str, thay_doi: Dict[str, Any], nguoi_sua_id: Optional[int] = None,
                 phien_ban_du_kien: Optional[int] = None
                 ) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]]]:
    """Sửa các trường nội dung được phép. Trả (bản trước, bản sau, bệnh bị hạ).

    - Trường lạ, id, verification_status... -> LoiDuLieu (không lặng lẽ bỏ qua).
    - Sửa nội dung thì bản ghi quay về pending: nội dung mới phải được duyệt lại,
      kể cả khi bản cũ đã verified hoặc rejected (mở lại để sửa).
    - Phiên bản phải khớp (nếu có gửi), thành công thì phiên bản tăng 1.
    - Thuốc đang verified bị sửa thì bệnh đã duyệt có thuốc đó về pending, phiên bản
      bệnh tăng 1. Sửa món ăn không đổi bệnh (Task 20E).
    """
    sach = kiem_tra_thay_doi(loai, thay_doi)
    with khoa_thao_tac():
        goc, ds = _doc_tho(loai)
        r = next((x for x in ds if x.get("id") == id_), None)
        if r is None:
            raise KhongTimThay(f"Không có {loai} id={id_}")
        kiem_tra_phien_ban(r, phien_ban_du_kien)
        truoc = copy.deepcopy(r)
        ds_ha = benh_se_bi_ha(loai, id_, truoc, "pending", sach)
        r.update(sach)
        r["verification_status"] = "pending"
        r["nguoi_sua_id"] = nguoi_sua_id
        r["thoi_diem_sua"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        r["phien_ban"] = phien_ban(truoc) + 1
        _ha_benh(loai, id_, ds_ha)
        _ghi_nguyen_tu(loai, goc)
        return truoc, copy.deepcopy(r), ds_ha


def benh_lien_quan(loai: str, id_: str) -> List[str]:
    """Id các bệnh có đoạn văn chứa nội dung của thuốc / món ăn này.

    Bài thuốc không nằm trong đoạn văn bệnh nào (có đoạn văn riêng) nên trả [].
    """
    if loai in ("benh", "bai_thuoc"):
        return []
    with khoa_thao_tac():
        if loai == "thuoc":
            return [b["id"] for b in _doc_tho("benh")[1] if id_ in (b.get("bai_thuoc_id") or [])]
        if loai == "mon_an":
            m = next((x for x in _doc_tho("mon_an")[1] if x["id"] == id_), None)
            if m is None:
                return []
            ids = list(m.get("nen_an_cho_benh_id") or []) + list(m.get("nen_kieng_cho_benh_id") or [])
            co = {b["id"] for b in _doc_tho("benh")[1]}
            return [b for b in dict.fromkeys(ids) if b in co]
    raise KhongTimThay(f"Loại dữ liệu không hợp lệ: {loai}")
