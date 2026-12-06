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

def search(query: str, k: int = 5) -> List[Dict[str, Any]]:
    """
    Tìm kiếm trong vector store
    
    Args:
        query (str): Câu hỏi tìm kiếm
        k (int): Số kết quả trả về, mặc định 5
        
    Returns:
        list[dict]: Danh sách kết quả tìm kiếm
    """
    # Tìm kiếm sử dụng embedding thay vì text
    results = collection.query(
        query_embeddings=[embed(query)],
        n_results=k,
        include=['metadatas', 'documents']
    )
    
    # Xử lý kết quả
    if results['ids'] and len(results['ids'][0]) > 0:
        return [
            {
                'id': results['ids'][0][i],
                'text': results['documents'][0][i],
                'metadata': results['metadatas'][0][i]
            }
            for i in range(len(results['ids'][0]))
        ]
    else:
        return []

# Import embed function
from backend.embed import embed