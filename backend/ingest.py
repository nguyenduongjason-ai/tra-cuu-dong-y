import json
import os
from typing import List, Dict, Any, Optional, Tuple
from backend import du_lieu
from backend.embed import embed
from backend.vector_store import add_chunk, xoa_chunk, tat_ca_id


def load_json(path: str) -> List[Dict[str, Any]]:
    """
    Đọc file JSON, trả về danh sách các bản ghi.

    Hỗ trợ cả 2 dạng cấu trúc:
    - Dạng phẳng: {"records": [...]}
    - Dạng lồng (thực tế trong data/): {"disease_database": {"records": [...]}},
      {"herb_database": {"records": [...]}}, {"food_database": {"records": [...]}}

    Args:
        path (str): Đường dẫn file JSON

    Returns:
        list[dict]: Danh sách các bản ghi
    """
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        # Dạng phẳng: {"records": [...]}
        records = data.get('records')
        if isinstance(records, list):
            return records
        # Dạng lồng: lấy "records" trong dict con đầu tiên có nó
        # (disease_database / herb_database / food_database)
        for value in data.values():
            if isinstance(value, dict):
                records = value.get('records')
                if isinstance(records, list):
                    return records

    return []


def da_duyet(record: Dict[str, Any]) -> bool:
    """Bản ghi đã được thầy thuốc duyệt chưa (thiếu trường thì coi như chưa)."""
    return (record or {}).get('verification_status', 'pending') == 'verified'


def chunk_benh(b: Dict[str, Any], thuoc_theo_id: Dict[str, Dict[str, Any]] = None,
               mon_an: List[Dict[str, Any]] = None) -> str:
    """
    Ghép thông tin một bệnh thành đoạn văn để nhúng vector.

    - bai_thuoc_id: nếu id có trong thao_duoc.json thì thay bằng nội dung thuốc
      (tên, tác dụng, cách dùng, liều lượng); không có thì BỎ QUA (không đưa mã
      nội bộ như BT001 cho model, tránh model đọc mã ra cho người dùng).
    - Món ăn: lấy từ thuc_an.json các món nên ăn / nên kiêng cho bệnh này.
    - AN TOÀN: chỉ ghép thuốc / món ăn có verification_status = "verified".
      Bệnh đã duyệt nhưng thuốc/món còn chờ duyệt thì KHÔNG đưa nội dung chưa
      duyệt vào đoạn văn. Món ăn chưa có verification_status coi như "pending".
    """
    thuoc_theo_id = thuoc_theo_id or {}
    mon_an = mon_an or []

    def noi(x):
        return ', '.join(str(i) for i in x) if isinstance(x, list) else str(x or '')

    phan = [
        f"Bệnh: {b.get('ten', '')}",
        f"Triệu chứng: {noi(b.get('trieu_chung', []))}",
        f"Mô tả: {b.get('mo_ta', '')}",
    ]

    bai_thuoc = []
    for ma in b.get('bai_thuoc_id', []) or []:
        t = thuoc_theo_id.get(ma)
        if t and not da_duyet(t):
            print(f"  Bỏ qua: bệnh {b.get('id')} trỏ tới {ma} chưa được duyệt")
            continue
        if t:
            bai_thuoc.append(
                f"{t.get('ten', ma)}: {t.get('tac_dung', '')}; cách dùng {t.get('cach_dung', '')}; "
                f"liều lượng {t.get('lieu_luong', '')}; lưu ý {t.get('luu_y', '')}"
            )
        else:
            print(f"  Cảnh báo: bệnh {b.get('id')} trỏ tới bài thuốc {ma} chưa có dữ liệu")
    if bai_thuoc:
        phan.append(f"Bài thuốc: {' | '.join(bai_thuoc)}")

    benh_id = b.get('id')
    nen_an = list(b.get('nen_an', []) or [])
    nen_kieng = list(b.get('nen_kieng', []) or [])
    for m in mon_an:
        if not da_duyet(m):
            continue
        if benh_id and benh_id in (m.get('nen_an_cho_benh_id') or []):
            nen_an.append(m.get('ten', ''))
        if benh_id and benh_id in (m.get('nen_kieng_cho_benh_id') or []):
            nen_kieng.append(m.get('ten', ''))
    if nen_an:
        phan.append(f"Nên ăn: {noi(nen_an)}")
    if nen_kieng:
        phan.append(f"Nên kiêng: {noi(nen_kieng)}")

    return '. '.join(p for p in phan if p)


TIEN_TO_VECTOR = {"benh": "disease", "thuoc": "herb", "mon_an": "food", "kien_thuc": "knowledge"}


def vector_id(loai: str, id_: str) -> str:
    return f"{TIEN_TO_VECTOR[loai]}_{id_}"


def _ngu_canh() -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    """Thuốc theo id + danh sách món ăn, để ghép vào đoạn văn của bệnh."""
    thuoc_theo_id = {t['id']: t for t in du_lieu.lay_danh_sach('thuoc')}
    return thuoc_theo_id, du_lieu.lay_danh_sach('mon_an')


def tao_chunk(loai: str, record: Dict[str, Any], thuoc_theo_id=None, mon_an=None) -> Tuple[str, str, Dict[str, Any]]:
    """Trả (vector id, đoạn văn, metadata) của một bản ghi."""
    if loai == 'benh':
        text = chunk_benh(record, thuoc_theo_id, mon_an)
    elif loai == 'thuoc':
        def noi(x):
            return ', '.join(str(i) for i in x) if isinstance(x, list) else str(x or '')
        phan = [
            f"Thuốc: {record.get('ten', '')}",
            f"Tên khác: {noi(record.get('ten_khac'))}",
            f"Tên khoa học: {record.get('ten_khoa_hoc', '')}",
            f"Tên Hán Việt: {record.get('ten_han_viet', '')}",
            f"Nhóm: {record.get('nhom', '')}",
            f"Bộ phận dùng: {record.get('bo_phan_dung', '')}",
            f"Tính: {record.get('tinh', '')}",
            f"Vị: {record.get('vi', '')}",
            f"Quy kinh: {noi(record.get('quy_kinh'))}",
            f"Tác dụng: {record.get('tac_dung', '')}",
            f"Chủ trị: {record.get('chu_tri', '')}",
            f"Cách dùng: {record.get('cach_dung', '')}",
            f"Liều lượng: {record.get('lieu_luong', '')}",
            f"Chế biến: {record.get('che_bien', '')}",
            f"Lưu ý: {record.get('luu_y', '')}",
        ]
        text = '. '.join(p for p in phan if not p.endswith(': '))
    elif loai == 'kien_thuc':
        tu_khoa = record.get('tu_khoa') or []
        text = '. '.join(p for p in (
            f"Kiến thức: {record.get('ten', '')}",
            f"Chương: {record.get('chuong', '')}",
            str(record.get('noi_dung') or ''),
            f"Từ khóa: {', '.join(str(x) for x in tu_khoa)}" if tu_khoa else '',
        ) if p and not p.endswith(': '))
    else:
        text = ' '.join(str(record.get(k) or '') for k in ('ten', 'ghi_chu'))

    metadata = {
        'type': TIEN_TO_VECTOR[loai],
        'verification_status': du_lieu.trang_thai(record),
        'nguon_sach': record.get('nguon_sach') or '',
        'id': record.get('id') or '',
        'ten': record.get('ten') or '',
        # ChromaDB chỉ nhận str/int/float/bool, không nhận None
        'trang': int(record.get('trang') or 0),
    }
    return vector_id(loai, record['id']), text, metadata


def _ghi_vector(loai: str, record: Dict[str, Any], thuoc_theo_id, mon_an) -> str:
    vid, text, metadata = tao_chunk(loai, record, thuoc_theo_id, mon_an)
    add_chunk(vid, text, metadata, embeddings=embed(text))  # upsert theo id
    return vid


def dong_bo(loai: str, id_: str, ban_truoc: Optional[Dict[str, Any]] = None) -> List[str]:
    """Cập nhật vector sau khi một bản ghi đổi (duyệt / từ chối / sửa).

    Thuốc hoặc món ăn đổi thì đoạn văn của các bệnh có chứa nó cũng phải dựng lại,
    kể cả bệnh mà bản ghi CŨ trỏ tới (ban_truoc), để không còn nội dung cũ.
    Trả danh sách vector id đã ghi.

    Chạy trong khoa_thao_tac(): JSON đọc ra và vector ghi vào thuộc cùng một thời
    điểm, thao tác khác không chen vào giữa để ghi đè bằng trạng thái cũ.
    """
    with du_lieu.khoa_thao_tac():
        return _dong_bo(loai, id_, ban_truoc)


def _dong_bo(loai: str, id_: str, ban_truoc: Optional[Dict[str, Any]]) -> List[str]:
    thuoc_theo_id, mon_an = _ngu_canh()
    record = du_lieu.lay_ban_ghi(loai, id_)
    da_ghi = [_ghi_vector(loai, record, thuoc_theo_id, mon_an)]

    benh_ids = list(du_lieu.benh_lien_quan(loai, id_))
    if loai == 'mon_an' and ban_truoc:
        benh_ids += list(ban_truoc.get('nen_an_cho_benh_id') or []) + list(ban_truoc.get('nen_kieng_cho_benh_id') or [])
    benh_theo_id = {b['id']: b for b in du_lieu.lay_danh_sach('benh')}
    for bid in dict.fromkeys(benh_ids):
        if bid in benh_theo_id:
            da_ghi.append(_ghi_vector('benh', benh_theo_id[bid], thuoc_theo_id, mon_an))
    return da_ghi


def ingest_all() -> int:
    """Dựng lại toàn bộ vector từ JSON (JSON là nguồn gốc).

    Chạy lại bao nhiêu lần cũng được: ghi đè theo id, xoá chunk không còn trong JSON.
    Trả số chunk đã ghi. Giữ khoá dữ liệu suốt quá trình (máy chủ đang duyệt/sửa
    thì lệnh này chờ, và ngược lại).
    """
    from backend.queue_cache import xoa_cache  # Task 22A: dựng lại vector thì xoá cache
    with du_lieu.khoa_thao_tac():
        try:
            return _ingest_all()
        finally:
            xoa_cache()


def _ingest_all() -> int:
    thuoc_theo_id, mon_an = _ngu_canh()
    con_lai = set()
    for loai in ('benh', 'thuoc', 'mon_an', 'kien_thuc'):
        ds = du_lieu.lay_danh_sach(loai)
        print(f"Đang xử lý {len(ds)} bản ghi loại {loai}")
        for record in ds:
            con_lai.add(_ghi_vector(loai, record, thuoc_theo_id, mon_an))

    cu = [i for i in tat_ca_id() if i not in con_lai]
    if cu:
        print(f"Xoá {len(cu)} chunk không còn trong JSON: {cu}")
        xoa_chunk(cu)
    return len(con_lai)


if __name__ == "__main__":
    from backend.ma_hoa_dau_ra import cau_hinh_utf8
    cau_hinh_utf8()
    print("Bắt đầu ingest dữ liệu...")
    count = ingest_all()
    print(f"Đã hoàn thành, ghi {count} chunk vào vector store")
