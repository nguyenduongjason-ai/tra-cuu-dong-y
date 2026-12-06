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


def chunk_benh(b: Dict[str, Any]) -> str:
    """
    Ghép các trường thông tin bệnh thành một chuỗi văn bản

    Args:
        b (dict): Bản ghi bệnh

    Returns:
        str: Văn bản đã ghép
    """
    # Ghép các trường thông tin bệnh
    chunks = [
        b.get('ten', ''),
        b.get('trieu_chung', []),
        b.get('mo_ta', ''),
        b.get('bai_thuoc_id', []),
        b.get('nen_an', []),
        b.get('nen_kieng', [])
    ]

    # Chuyển các phần tử list thành chuỗi
    text_parts = []
    for part in chunks:
        if isinstance(part, list):
            text_parts.append(', '.join(part))
        else:
            text_parts.append(str(part))

    return ' '.join(text_parts)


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
                text = chunk_benh(record)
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
                'verification_status': record.get('verification_status', 'unknown'),
                'nguon_sach': record.get('nguon_sach', ''),
                'id': record.get('id', '')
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
