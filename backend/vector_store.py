import os
import threading
from typing import Any, Dict, List, Optional

import chromadb

# Thư mục ChromaDB cấu hình được bằng biến môi trường (test dùng thư mục tạm).
# Mở collection khi cần lần đầu, không mở lúc import (import không chạm data/).
TEN_COLLECTION = "dong_y"
_khoa = threading.Lock()
_collection = None


def thu_muc_vector() -> str:
    return os.environ.get("DONG_Y_VECTOR_DIR", os.path.join("data", "vector_db"))


def lay_collection():
    """Trả collection ChromaDB, tạo client lần đầu gọi."""
    global _collection
    with _khoa:
        if _collection is None:
            client = chromadb.PersistentClient(path=thu_muc_vector())
            _collection = client.get_or_create_collection(name=TEN_COLLECTION)
        return _collection


def dat_lai_ket_noi() -> None:
    """Quên collection đang mở (test đổi thư mục thì gọi hàm này)."""
    global _collection
    with _khoa:
        _collection = None


def add_chunk(id: str, text: str, metadata: Dict[str, Any], embeddings: List[float] = None) -> None:
    """
    Thêm hoặc thay chunk văn bản trong vector store (upsert: chạy lại không trùng id).

    Args:
        id (str): ID của chunk
        text (str): Nội dung văn bản
        metadata (dict): Metadata của chunk, bắt buộc có verification_status và nguon_sach
        embeddings (list[float]): Vector embedding (nếu có)
    """
    if 'verification_status' not in metadata:
        raise ValueError("Metadata phải có verification_status")
    if 'nguon_sach' not in metadata:
        raise ValueError("Metadata phải có nguon_sach")

    lay_collection().upsert(
        ids=[id],
        documents=[text],
        metadatas=[metadata],
        embeddings=[embeddings] if embeddings else None,
    )


def xoa_chunk(ids: List[str]) -> None:
    """Xoá các chunk theo id (id không tồn tại thì bỏ qua)."""
    if ids:
        lay_collection().delete(ids=list(ids))


def con_nguyen_ven(chunks: List[Dict[str, Any]]) -> bool:
    """Các chunk vừa tìm vẫn còn, vẫn verified và chữ không đổi (chưa bị thu hồi / sửa)."""
    if not chunks:
        return True
    kq = lay_collection().get(ids=[c['id'] for c in chunks], include=['metadatas', 'documents'])
    hien_tai = {i: (m.get('verification_status'), d)
                for i, m, d in zip(kq['ids'], kq['metadatas'], kq['documents'])}
    return all(hien_tai.get(c['id']) == ('verified', c['text']) for c in chunks)


def lay_chunk(id: str) -> Optional[Dict[str, Any]]:
    """Đọc một chunk theo id (dùng khi kiểm tra / test). Không có thì None."""
    kq = lay_collection().get(ids=[id], include=['metadatas', 'documents'])
    if not kq['ids']:
        return None
    return {'id': kq['ids'][0], 'text': kq['documents'][0], 'metadata': kq['metadatas'][0]}


def tat_ca_id() -> List[str]:
    return list(lay_collection().get(include=[])['ids'])


def search(query: str, k: int = 5, chi_verified: bool = True) -> List[Dict[str, Any]]:
    """
    Tìm kiếm trong vector store.

    Khi chi_verified=True, lọc verification_status = "verified" NGAY lúc tìm,
    để các đoạn chưa duyệt không chiếm chỗ trong top-k.
    Mỗi kết quả có thêm 'distance' (càng nhỏ càng giống câu hỏi).
    """
    collection = lay_collection()
    if collection.count() == 0:
        return []

    query_args = {
        "query_embeddings": [embed(query)],
        "n_results": k,
        "include": ['metadatas', 'documents', 'distances'],
    }
    if chi_verified:
        query_args["where"] = {"verification_status": "verified"}

    results = collection.query(**query_args)

    if results['ids'] and len(results['ids'][0]) > 0:
        return [
            {
                'id': results['ids'][0][i],
                'text': results['documents'][0][i],
                'metadata': results['metadatas'][0][i],
                'distance': results['distances'][0][i],
            }
            for i in range(len(results['ids'][0]))
        ]
    return []

# Import embed function
from backend.embed import embed  # noqa: E402
