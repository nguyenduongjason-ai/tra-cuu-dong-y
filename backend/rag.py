from backend.schemas import AskResponse
from backend.vector_store import search
from backend.ollama_client import chat_ollama
from backend.prompts import PROMPT_THEO_CHE_DO
from backend.redflag import kiem_tra_cap_cuu

def ask_rag(cau_hoi: str, che_do: str) -> AskResponse:
    """
    Hàm trả lời câu hỏi sử dụng RAG
    
    Args:
        cau_hoi (str): Câu hỏi
        che_do (str): Chế độ
        
    Returns:
        AskResponse: Kết quả trả lời
    """
    # Kiểm tra cảnh báo cấp cứu trước
    if kiem_tra_cap_cuu(cau_hoi):
        return AskResponse(
            cau_tra_loi="Đây có thể là dấu hiệu nguy hiểm. Hãy đi bệnh viện ngay hoặc gọi 115. Bạn có thêm triệu chứng nào kèm theo không, và bắt đầu từ bao lâu rồi?",
            nguon=[],
            can_hoi_them=True,
            canh_bao_cap_cuu=True
        )
    
    # Xác định prompt theo chế độ
    prompt_template = PROMPT_THEO_CHE_DO.get(che_do, PROMPT_THEO_CHE_DO["nguoi_dan"])
    
    # Bước 1: Tìm kiếm trong vector store
    results = search(cau_hoi, k=5)
    
    # Lọc các kết quả có verification_status == "verified"
    verified_results = [r for r in results if r['metadata'].get('verification_status') == 'verified']
    
    if not verified_results:
        # Nếu không có đoạn nào verified
        return AskResponse(
            cau_tra_loi="Tôi chưa tìm thấy trong sách. Bạn có thể nói rõ hơn về triệu chứng / tên bệnh / tên thuốc không?",
            nguon=[],
            can_hoi_them=True,
            canh_bao_cap_cuu=False
        )
    
    # Tạo prompt RAG từ các đoạn sách tìm được
    context_parts = []
    sources = []
    
    for result in verified_results:
        text = result['text']
        metadata = result['metadata']
        
        # Thêm thông tin nguồn
        source_info = f"Tên sách: {metadata.get('nguon_sach', 'Không rõ')}"
        if metadata.get('id'):
            source_info += f", ID: {metadata.get('id')}"
        sources.append(source_info)
        
        context_parts.append(text)
    
    # Tạo prompt
    context = "\n\n".join(context_parts)
    prompt = f"""
Câu hỏi: {cau_hoi}

Đoạn sách liên quan:
{context}

Chỉ trả lời từ đoạn sách dưới đây, kèm tên sách và trang, không thêm kiến thức ngoài sách

{prompt_template}
"""
    
    # Gọi Ollama để trả lời
    try:
        response_text = chat_ollama(prompt)
        
        return AskResponse(
            cau_tra_loi=response_text,
            nguon=sources,
            can_hoi_them=False,
            canh_bao_cap_cuu=False
        )
    except Exception as e:
        # Nếu có lỗi khi gọi Ollama, trả về thông báo lỗi
        return AskResponse(
            cau_tra_loi=f"Lỗi xử lý câu hỏi: {str(e)}",
            nguon=[],
            can_hoi_them=True,
            canh_bao_cap_cuu=False
        )