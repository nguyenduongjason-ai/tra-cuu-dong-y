import os
from faster_whisper import WhisperModel
from fastapi import UploadFile

def speech_to_text(file_path: str, language="vi") -> str:
    """
    Chuyển đổi file âm thanh thành văn bản sử dụng Whisper
    
    Args:
        file_path (str): Đường dẫn file âm thanh
        language (str): Ngôn ngữ đầu vào, mặc định là "vi" (Tiếng Việt)
        
    Returns:
        str: Văn bản đã chuyển đổi
    """
    # Tải model Whisper (sử dụng model small mặc định)
    model = WhisperModel("small", device="cpu", compute_type="int8")
    
    # Chuyển đổi
    segments, info = model.transcribe(file_path, language=language)
    
    # Kết hợp tất cả các đoạn
    text = " ".join([segment.text for segment in segments])
    
    return text.strip()

# Tạo thư mục uploads nếu chưa tồn tại
os.makedirs("uploads", exist_ok=True)