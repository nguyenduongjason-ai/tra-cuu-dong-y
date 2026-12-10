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


TIEN_TO_VECTOR = {"benh": "disease", "thuoc": "herb", "mon_an": "food", "bai_thuoc": "prescription"}


def chunk_bai_thuoc(bt: Dict[str, Any]) -> str:
    """Đoạn văn của một bài thuốc, CHỈ từ chữ của chính bài thuốc (không ghép nội
    dung vị thuốc hay bệnh), nên chỉ cần dựng lại khi chính bài thuốc đổi.
    Không đưa mã nội bộ (benh_id, vi_thuoc_id) vào đoạn văn."""
    def noi(x):
        return ', '.join(str(i) for i in x) if isinstance(x, list) else str(x or '')

    phan = [
        f"Bài thuốc: {bt.get('ten', '')}",
        f"Chữa bệnh: {bt.get('muc_benh', '')}" if bt.get('muc_benh') else '',
        f"Chủ trị: {bt.get('chu_tri', '')}" if bt.get('chu_tri') else '',
        f"Vị thuốc: {noi(bt.get('thanh_phan', []))}" if bt.get('thanh_phan') else '',
        f"Cách làm và cách dùng: {bt.get('cach_dung', '')}" if bt.get('cach_dung') else '',
        f"Lưu ý: {bt.get('luu_y', '')}" if bt.get('luu_y') else '',
    ]
    return '. '.join(p for p in phan if p)


def chunk_mon_an(m: Dict[str, Any]) -> str:
    """Đoạn văn của một món ăn. Lưu ý luôn đi cùng món để câu trả lời không bỏ sót.
    Không đưa mã nội bộ (nen_an_cho_benh_id...) hay link vào đoạn văn."""
    def noi(x, sep=', '):
        return sep.join(str(i) for i in x) if isinstance(x, list) else str(x or '')

    phan = [
        f"Món ăn: {m.get('ten', '')}",
        f"Rau chính: {m.get('rau', '')}" if m.get('rau') else '',
        f"Hỗ trợ: {noi(m.get('ho_tro'))}" if m.get('ho_tro') else '',
        f"Nguyên liệu: {noi(m.get('nguyen_lieu'))}" if m.get('nguyen_lieu') else '',
        f"Cách làm: {m.get('cach_lam', '')}" if m.get('cach_lam') else '',
        f"Lưu ý: {m.get('luu_y', '')}" if m.get('luu_y') else '',
        str(m.get('ghi_chu') or ''),
    ]
    return '. '.join(p for p in phan if p)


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
    elif loai == 'bai_thuoc':
        text = chunk_bai_thuoc(record)
    elif loai == 'thuoc':
        text = ' '.join(str(record.get(k) or '') for k in
                        ('ten', 'ten_khoa_hoc', 'ten_han_viet', 'tac_dung', 'cach_dung', 'lieu_luong', 'luu_y'))
    else:
        text = chunk_mon_an(record)

    metadata = {
        'type': TIEN_TO_VECTOR[loai],
        'verification_status': du_lieu.trang_thai(record),
        'nguon_sach': record.get('nguon_sach') or '',
        'id': record.get('id') or '',
        'ten': record.get('ten') or '',
        # ChromaDB chỉ nhận str/int/float/bool, không nhận None
        'trang': int(record.get('trang') or 0),
        # Nguồn web (món ăn): ChromaDB không nhận list nên nối bằng khoảng trắng
        'nguon_url': ' '.join(u for u in (record.get('nguon_url') or []) if du_lieu.la_url_hop_le(u)),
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
    with du_lieu.khoa_thao_tac():
        return _ingest_all()


def _ingest_all() -> int:
    thuoc_theo_id, mon_an = _ngu_canh()
    con_lai = set()
    for loai in ('benh', 'thuoc', 'mon_an', 'bai_thuoc'):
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
