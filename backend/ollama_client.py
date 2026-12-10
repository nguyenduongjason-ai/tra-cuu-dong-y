import re
import requests
import json

import threading

# Thời gian chờ tối đa một câu trả lời (giây), tránh treo vô hạn
OLLAMA_TIMEOUT = 120

# Card đồ họa chỉ chạy tốt một câu trả lời mỗi lúc. Câu hỏi đến sau xếp hàng chờ
# tối đa CHO_LUOT_TOI_DA giây; hàng đã có HANG_DOI_TOI_DA người chờ thì báo bận ngay,
# thay vì để mọi người cùng chờ rồi cùng quá thời gian.
SO_LUOT_CUNG_LUC = 1
CHO_LUOT_TOI_DA = 90
HANG_DOI_TOI_DA = 4
_luot = threading.BoundedSemaphore(SO_LUOT_CUNG_LUC)
_khoa_dem = threading.Lock()
_dang_cho = 0


class MayChuBan(Exception):
    """Hàng đợi gọi model đã đầy hoặc chờ quá lâu."""

def chat_ollama(prompt: str, model: str = "qwen3:8b", *, system: str | None = None,
                num_predict: int | None = None, timeout: int = OLLAMA_TIMEOUT) -> str:
    """
    Gọi Ollama API để trả lời câu hỏi
    
    Args:
        prompt (str): Câu hỏi cần hỏi
        model (str): Model để sử dụng, mặc định là qwen3:8b
        
    Returns:
        str: Trả lời từ model
        
    Note:
        KHÔNG dùng qwen3-coder:30b để trả lời vì quá lớn cho 12GB VRAM.
        Q4_K_M ~4,68GB, tổng với ngữ cảnh 8K ~5,81GB.
    """
    
    url = "http://localhost:11434/api/chat"
    
    payload = {
        "model": model,
        # Chỉ dẫn nằm ở vai system; dữ liệu người dùng nằm ở vai user.
        "messages": ([{"role": "system", "content": system}] if system else [])
                    + [{"role": "user", "content": prompt}],
        "stream": False,
        # Tắt chế độ "suy nghĩ" của qwen3 để trả lời nhanh hơn nhiều
        "think": False,
        "options": {
            "temperature": 0.2,
            "num_ctx": 8192
        }
    }
    if num_predict is not None:
        payload["options"]["num_predict"] = num_predict
    
    global _dang_cho
    with _khoa_dem:
        if _dang_cho >= HANG_DOI_TOI_DA:
            raise MayChuBan("Hàng đợi model đã đầy")
        _dang_cho += 1
    try:
        co_luot = _luot.acquire(timeout=CHO_LUOT_TOI_DA)
    finally:
        with _khoa_dem:
            _dang_cho -= 1
    if not co_luot:
        raise MayChuBan("Chờ lượt gọi model quá lâu")
    try:
        return _goi(url, payload, timeout)
    finally:
        _luot.release()


def _goi(url: str, payload: dict, timeout: int) -> str:
    try:
        response = requests.post(url, json=payload, timeout=timeout)
        response.raise_for_status()
        
        # Parse response JSON
        result = response.json()
        content = result.get("message", {}).get("content", "")
        # Phòng khi bản Ollama cũ vẫn trả kèm đoạn suy nghĩ
        content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)
        return content.strip()
        
    except requests.exceptions.RequestException as e:
        raise Exception(f"Lỗi khi gọi Ollama API: {str(e)}")
    except json.JSONDecodeError as e:
        raise Exception(f"Lỗi parse JSON từ Ollama: {str(e)}")

# Test function
if __name__ == "__main__":
    # Test với một câu hỏi đơn giản
    test_prompt = "Chào bạn"
    try:
        result = chat_ollama(test_prompt)
        print("Kết quả test:")
        print(result)
    except Exception as e:
        print(f"Lỗi test: {e}")
