import os
from faster_whisper import WhisperModel
from fastapi import UploadFile

_model = None


def _lay_model() -> WhisperModel:
    """Nạp Whisper một lần (lần gọi đầu), các lần sau dùng lại."""
    global _model
    if _model is None:
        _model = WhisperModel("small", device="cpu", compute_type="int8")
    return _model


def speech_to_text(file_path: str, language="vi") -> str:
    """
    Chuyển đổi file âm thanh thành văn bản sử dụng Whisper
    
    Args:
        file_path (str): Đường dẫn file âm thanh
        language (str): Ngôn ngữ đầu vào, mặc định là "vi" (Tiếng Việt)
        
    Returns:
        str: Văn bản đã chuyển đổi
    """
    model = _lay_model()
    
    # Lọc đoạn không có lời nói và tránh mang lỗi chép của đoạn trước sang đoạn sau.
    segments, _ = model.transcribe(
        file_path,
        language=language,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    
    # Kết hợp tất cả các đoạn
    text = " ".join([segment.text for segment in segments])
    
    return text.strip()

# Tạo thư mục uploads nếu chưa tồn tại
os.makedirs("uploads", exist_ok=True)
