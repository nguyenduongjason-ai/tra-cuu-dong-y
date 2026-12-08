"""Kho dữ liệu đông y: file JSON trong data/ là NGUỒN GỐC (source of truth).

- Đọc / ghi benh_ly.json, thao_duoc.json, thuc_an.json, giữ nguyên cấu trúc
  bọc ngoài ({"disease_database": {"records": [...]}}...).
- Ghi nguyên tử: ghi ra file tạm cùng thư mục rồi os.replace, không bao giờ để
  file JSON dở dang khi mất điện / lỗi giữa chừng.
- Một khoá (RLock) cho mọi thao tác đọc-sửa-ghi trong tiến trình. Máy chủ chạy
  MỘT tiến trình uvicorn; nếu sau này chạy nhiều worker phải đổi sang khoá file.
- Đường dẫn thư mục cấu hình bằng DONG_Y_DATA_DIR (test dùng thư mục tạm).

Không có hàm nào ở đây ghi vector: đồng bộ vector nằm ở backend.ingest.
"""
import copy
import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# loai -> (tên file, khoá bọc ngoài)
LOAI = {
    "benh": ("benh_ly.json", "disease_database"),
    "thuoc": ("thao_duoc.json", "herb_database"),
    "mon_an": ("thuc_an.json", "food_database"),
}

TRANG_THAI_HOP_LE = ("pending", "verified", "rejected")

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
    "mon_an": {
        "ten": str, "nen_an_cho_benh_id": list, "nen_kieng_cho_benh_id": list,
        "ghi_chu": str, "nguon_sach": str, "trang": int,
    },
}

DO_DAI_TOI_DA = 5000  # ký tự mỗi chuỗi
SO_PHAN_TU_TOI_DA = 100  # phần tử mỗi danh sách

_khoa = threading.RLock()


class KhongTimThay(LookupError):
    """Không có loại / bản ghi được yêu cầu."""


class LoiDuLieu(ValueError):
    """Dữ liệu gửi lên không hợp lệ hoặc vi phạm ràng buộc."""


def thu_muc_du_lieu() -> str:
    return os.environ.get("DONG_Y_DATA_DIR", "data")


def _duong_dan(loai: str) -> str:
    if loai not in LOAI:
        raise KhongTimThay(f"Loại dữ liệu không hợp lệ: {loai}")
    return os.path.join(thu_muc_du_lieu(), LOAI[loai][0])


def _doc_tho(loai: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Đọc file, trả (dữ liệu gốc, danh sách bản ghi trỏ vào dữ liệu gốc).

    Món ăn chưa có id được gán id theo vị trí (TA001, TA002...) để API gọi được;
    id này được ghi hẳn vào file ở lần ghi kế tiếp.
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

    if loai == "mon_an":
        for i, r in enumerate(ds):
            if not r.get("id"):
                r["id"] = f"TA{i + 1:03d}"
    ids = [r.get("id") for r in ds]
    trung = {x for x in ids if ids.count(x) > 1}
    if trung or not all(ids):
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
        os.replace(tam, duong_dan)
    except BaseException:
        if os.path.exists(tam):
            os.remove(tam)
        raise


def lay_danh_sach(loai: str) -> List[Dict[str, Any]]:
    """Bản sao danh sách bản ghi của một loại (sửa bản sao không ảnh hưởng file)."""
    with _khoa:
        return copy.deepcopy(_doc_tho(loai)[1])


def lay_ban_ghi(loai: str, id_: str) -> Dict[str, Any]:
    with _khoa:
        for r in _doc_tho(loai)[1]:
            if r.get("id") == id_:
                return copy.deepcopy(r)
    raise KhongTimThay(f"Không có {loai} id={id_}")


def trang_thai(record: Optional[Dict[str, Any]]) -> str:
    """Thiếu trường hoặc giá trị lạ thì coi như pending."""
    tt = (record or {}).get("verification_status")
    return tt if tt in TRANG_THAI_HOP_LE else "pending"


def ds_cho_duyet() -> List[Dict[str, Any]]:
    """Mọi bản ghi đang chờ duyệt (pending hoặc thiếu trạng thái), đủ nội dung."""
    with _khoa:
        kq = []
        for loai in LOAI:
            for r in _doc_tho(loai)[1]:
                if trang_thai(r) == "pending":
                    kq.append({"loai": loai, "id": r["id"], "ten": r.get("ten", ""),
                               "verification_status": "pending", "noi_dung": copy.deepcopy(r)})
        return kq


def loi_khi_duyet(loai: str, record: Dict[str, Any]) -> List[str]:
    """Các lý do KHÔNG được duyệt bản ghi này (rỗng = được duyệt).

    Bệnh trỏ tới bài thuốc chưa có trong thao_duoc.json (ví dụ BT001, BT002)
    thì không cho duyệt, tránh duyệt một bệnh mà phần bài thuốc bị thiếu.
    """
    loi = []
    if not (record.get("ten") or "").strip():
        loi.append("Thiếu tên")
    if not (record.get("nguon_sach") or "").strip() and loai != "mon_an":
        loi.append("Thiếu nguồn sách")
    if loai == "benh":
        co_thuoc = {t["id"] for t in _doc_tho("thuoc")[1]}
        thieu = [m for m in record.get("bai_thuoc_id") or [] if m not in co_thuoc]
        if thieu:
            loi.append(f"Bài thuốc chưa có dữ liệu: {', '.join(thieu)}")
    return loi


def cap_nhat_trang_thai(loai: str, id_: str, trang_thai_moi: str, nguoi_duyet_id: Optional[int] = None,
                        ghi_chu: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Đổi verification_status. Trả (bản trước, bản sau).

    Duyệt (verified) phải qua loi_khi_duyet(). Ghi kèm người duyệt, thời điểm, ghi chú.
    """
    if trang_thai_moi not in TRANG_THAI_HOP_LE:
        raise LoiDuLieu(f"Trạng thái không hợp lệ: {trang_thai_moi}")
    if ghi_chu is not None and (not isinstance(ghi_chu, str) or len(ghi_chu) > DO_DAI_TOI_DA):
        raise LoiDuLieu("Ghi chú không hợp lệ")
    with _khoa:
        goc, ds = _doc_tho(loai)
        r = next((x for x in ds if x.get("id") == id_), None)
        if r is None:
            raise KhongTimThay(f"Không có {loai} id={id_}")
        if trang_thai_moi == "verified":
            loi = loi_khi_duyet(loai, r)
            if loi:
                raise LoiDuLieu("Không duyệt được: " + "; ".join(loi))
        truoc = copy.deepcopy(r)
        r["verification_status"] = trang_thai_moi
        r["nguoi_duyet_id"] = nguoi_duyet_id
        r["thoi_diem_duyet"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        r["ghi_chu_duyet"] = ghi_chu or ""
        _ghi_nguyen_tu(loai, goc)
        return truoc, copy.deepcopy(r)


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


def sua_noi_dung(loai: str, id_: str, thay_doi: Dict[str, Any],
                 nguoi_sua_id: Optional[int] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Sửa các trường nội dung được phép. Trả (bản trước, bản sau).

    - Trường lạ, id, verification_status... -> LoiDuLieu (không lặng lẽ bỏ qua).
    - Sửa nội dung thì bản ghi quay về pending: nội dung mới phải được duyệt lại,
      kể cả khi bản cũ đã verified.
    """
    if loai not in TRUONG_DUOC_SUA:
        raise KhongTimThay(f"Loại dữ liệu không hợp lệ: {loai}")
    if not isinstance(thay_doi, dict) or not thay_doi:
        raise LoiDuLieu("Không có gì để sửa")
    cho_phep = TRUONG_DUOC_SUA[loai]
    la = sorted(set(thay_doi) - set(cho_phep))
    if la:
        raise LoiDuLieu(f"Không được sửa các trường: {', '.join(la)}")
    sach = {k: _kiem_tra_gia_tri(k, cho_phep[k], v) for k, v in thay_doi.items()}
    if "ten" in sach and not sach["ten"]:
        raise LoiDuLieu("Tên không được để trống")

    with _khoa:
        goc, ds = _doc_tho(loai)
        r = next((x for x in ds if x.get("id") == id_), None)
        if r is None:
            raise KhongTimThay(f"Không có {loai} id={id_}")
        truoc = copy.deepcopy(r)
        r.update(sach)
        r["verification_status"] = "pending"
        r["nguoi_sua_id"] = nguoi_sua_id
        r["thoi_diem_sua"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _ghi_nguyen_tu(loai, goc)
        return truoc, copy.deepcopy(r)


def benh_lien_quan(loai: str, id_: str) -> List[str]:
    """Id các bệnh có đoạn văn chứa nội dung của thuốc / món ăn này."""
    if loai == "benh":
        return []
    with _khoa:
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
