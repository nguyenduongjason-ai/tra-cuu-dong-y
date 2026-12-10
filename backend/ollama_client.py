import re
import requests
import json

# Thời gian chờ tối đa một câu trả lời (giây), tránh treo vô hạn
OLLAMA_TIMEOUT = 120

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
