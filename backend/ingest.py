import json
import os
from typing import List, Dict, Any
from backend.embed import embed
from backend.vector_store import add_chunk, collection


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


def ingest_all() -> int:
    """
    Ingest tất cả dữ liệu từ các file JSON vào vector store

    Returns:
        int: Số lượng chunk đã được thêm
    """
    # Các file cần ingest
    files = [
        ('data/benh_ly.json', 'disease'),
        ('data/thao_duoc.json', 'herb'),
        ('data/thuc_an.json', 'food')
    ]

    total_chunks = 0

    # Tra cứu thuốc theo id và danh sách món ăn, để ghép vào đoạn văn của bệnh
    thuoc_theo_id = {}
    if os.path.exists('data/thao_duoc.json'):
        thuoc_theo_id = {t.get('id'): t for t in load_json('data/thao_duoc.json') if t.get('id')}
    mon_an = load_json('data/thuc_an.json') if os.path.exists('data/thuc_an.json') else []

    for file_path, type_name in files:
        if not os.path.exists(file_path):
            print(f"File không tồn tại: {file_path}")
            continue

        records = load_json(file_path)
        print(f"Đang xử lý {len(records)} bản ghi từ {file_path}")

        for i, record in enumerate(records):
            # Tạo ID
            if type_name == 'disease':
                id_ = f"disease_{record.get('id', i)}"
            elif type_name == 'herb':
                id_ = f"herb_{record.get('id', i)}"
            else:  # food
                id_ = f"food_{i}"

            # Tạo văn bản chunk
            if type_name == 'disease':
                text = chunk_benh(record, thuoc_theo_id, mon_an)
            elif type_name == 'herb':
                # Ghép các trường thông tin thảo dược
                chunks = [
                    record.get('ten', ''),
                    record.get('ten_khoa_hoc', ''),
                    record.get('ten_han_viet', ''),
                    record.get('tac_dung', ''),
                    record.get('cach_dung', ''),
                    record.get('lieu_luong', ''),
                    record.get('luu_y', '')
                ]
                text = ' '.join(chunks)
            else:  # food
                # Ghép các trường thông tin thực phẩm
                chunks = [
                    record.get('ten', ''),
                    record.get('ghi_chu', '')
                ]
                text = ' '.join(chunks)

            # Tạo metadata
            metadata = {
                'type': type_name,
                'verification_status': record.get('verification_status') or 'pending',
                'nguon_sach': record.get('nguon_sach') or '',
                'id': record.get('id') or '',
                'ten': record.get('ten') or '',
                # ChromaDB chỉ nhận str/int/float/bool, không nhận None
                'trang': int(record.get('trang') or 0),
            }

            # Thêm vào vector store
            try:
                # Xoá chunk cũ cùng id trước (nếu có) để chạy lại
                # lần 2 không bị lỗi trùng id và không nhân đôi số chunk.
                try:
                    collection.delete(ids=[id_])
                except Exception:
                    pass
                embedding = embed(text)
                add_chunk(id_, text, metadata, embeddings=embedding)
                total_chunks += 1
            except Exception as e:
                print(f"Lỗi khi thêm chunk {id_}: {e}")

    return total_chunks


if __name__ == "__main__":
    print("Bắt đầu ingest dữ liệu...")
    count = ingest_all()
    print(f"Đã hoàn thành, thêm {count} chunk vào vector store")
