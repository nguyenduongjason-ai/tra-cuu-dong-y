import chromadb
from chromadb import Settings
import os
from typing import Dict, List, Any

# Tạo client ChromaDB
client = chromadb.PersistentClient(path="data/vector_db")

# Tạo collection
collection = client.get_or_create_collection(name="dong_y")

def add_chunk(id: str, text: str, metadata: Dict[str, Any]) -> None:
    """
    Thêm chunk văn bản vào vector store
    
    Args:
        id (str): ID của chunk
        text (str): Nội dung văn bản
        metadata (dict): Metadata của chunk, bắt buộc có verification_status và nguon_sach
    """
    # Thêm vào collection
    collection.add(
        ids=[id],
        documents=[text],
        metadatas=[metadata]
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
    # Tìm kiếm
    results = collection.query(
        query_texts=[query],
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