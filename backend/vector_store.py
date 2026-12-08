import chromadb
from chromadb import Settings
import os
from typing import Dict, List, Any

# Khởi tạo client ChromaDB
client = chromadb.PersistentClient(path="data/vector_db")

# Tạo collection
collection = client.get_or_create_collection(name="dong_y")

def add_chunk(id: str, text: str, metadata: Dict[str, Any], embeddings: List[float] = None) -> None:
    """
    Thêm chunk văn bản vào vector store
    
    Args:
        id (str): ID của chunk
        text (str): Nội dung văn bản
        metadata (dict): Metadata của chunk, bắt buộc có verification_status và nguon_sach
        embeddings (list[float]): Vector embedding (nếu có)
    """
    # Kiểm tra metadata bắt buộc
    if 'verification_status' not in metadata:
        raise ValueError("Metadata phải có verification_status")
    if 'nguon_sach' not in metadata:
        raise ValueError("Metadata phải có nguon_sach")
    
    # Thêm vào collection
    collection.add(
        ids=[id],
        documents=[text],
        metadatas=[metadata],
        embeddings=[embeddings] if embeddings else None
    )

def search(query: str, k: int = 5, chi_verified: bool = True) -> List[Dict[str, Any]]:
    """
    Tìm kiếm trong vector store.

    Khi chi_verified=True, lọc verification_status = "verified" NGAY lúc tìm,
    để các đoạn chưa duyệt không chiếm chỗ trong top-k.
    Mỗi kết quả có thêm 'distance' (càng nhỏ càng giống câu hỏi).
    """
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
from backend.embed import embed