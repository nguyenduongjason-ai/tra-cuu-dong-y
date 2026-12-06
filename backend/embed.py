from sentence_transformers import SentenceTransformer
import os

# Khởi tạo model BGE-M3
model = SentenceTransformer('BAAI/bge-m3')

def embed(text: str) -> list[float]:
    """
    Tạo vector embedding cho văn bản sử dụng model BAAI/bge-m3
    
    Args:
        text (str): Văn bản cần tạo vector
        
    Returns:
        list[float]: Vector 1024 chiều
    """
    # Tạo embedding
    embedding = model.encode(text)
    return embedding.tolist()