from backend.schemas import AskResponse
from backend.vector_store import search
from backend.ollama_client import chat_ollama
from backend.prompts import PROMPT_THEO_CHE_DO
from backend.redflag import kiem_tra_cap_cuu

CAU_CAP_CUU = "Đây có thể là dấu hiệu nguy hiểm. Hãy đi bệnh viện ngay hoặc gọi 115."
CAU_CHUA_TIM_THAY = (
    "Tôi chưa tìm thấy trong sách. "
    "Bạn có thể nói rõ hơn về triệu chứng / tên bệnh / tên thuốc không?"
)

DISCLAIMER = (
    "Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị. "
    "Vui lòng hỏi ý kiến thầy thuốc trước khi dùng."
)
# Chế độ bắt buộc có disclaimer do backend tự gắn (không tin hoàn toàn vào model)
CHE_DO_CAN_DISCLAIMER = {"nguoi_dan", "nguoi_lon_tuoi"}


def gan_disclaimer(cau_tra_loi: str, che_do: str) -> str:
    """Gắn disclaimer vào cuối câu trả lời nếu chế độ cần và model chưa tự thêm."""
    if che_do not in PROMPT_THEO_CHE_DO:
        che_do = "nguoi_dan"
    if che_do not in CHE_DO_CAN_DISCLAIMER:
        return cau_tra_loi
    if "không thay thế chẩn đoán" in cau_tra_loi.lower():
        return cau_tra_loi
    return cau_tra_loi.rstrip() + "\n\n" + DISCLAIMER


# Khoảng cách tối đa (L2 bình phương của BGE-M3, đã chuẩn hoá: 0 = giống hệt, 2 = không liên quan).
# Đoạn sách xa hơn ngưỡng này coi như KHÔNG liên quan -> hỏi lại, không trả lời.
# Đo 08/12/2026 với 9 chunk: câu liên quan 0.64-0.78 (mất ngủ, ho nghẹt mũi, bạc hà);
# câu không liên quan 1.21-1.29 (bệnh xyz, sửa xe máy, giá vàng); đoạn "hơi dính" 1.03-1.12.
# Chỉnh lại khi dữ liệu lớn lên, bằng BỘ CÂU HỎI THẬT (khẩu ngữ người lớn tuổi);
# KHÔNG nới ngưỡng chỉ để có câu trả lời.
NGUONG_KHOANG_CACH = 0.9


def chuoi_nguon(metadata: dict) -> str:
    """Tạo chuỗi nguồn dạng "Tên sách: X, trang Y" (bỏ trang nếu không có)."""
    nguon = f"Tên sách: {metadata.get('nguon_sach') or 'Không rõ'}"
    trang = metadata.get('trang') or 0
    if trang:
        nguon += f", trang {trang}"
    return nguon


def ask_rag(cau_hoi: str, che_do: str) -> AskResponse:
    """Trả lời câu hỏi bằng RAG: chỉ dùng đoạn sách đã duyệt và đủ liên quan."""
    # Kiểm tra cảnh báo cấp cứu trước, không trả lời bài thuốc
    if kiem_tra_cap_cuu(cau_hoi):
        return AskResponse(
            cau_tra_loi=f"{CAU_CAP_CUU} Bạn có thêm triệu chứng nào kèm theo không, và bắt đầu từ bao lâu rồi?",
            nguon=[],
            can_hoi_them=True,
            canh_bao_cap_cuu=True,
        )

    prompt_template = PROMPT_THEO_CHE_DO.get(che_do, PROMPT_THEO_CHE_DO["nguoi_dan"])

    # Tìm đoạn sách đã duyệt (lọc verified ngay trong search), rồi bỏ đoạn quá xa
    results = search(cau_hoi, k=5, chi_verified=True)
    lien_quan = [r for r in results if r.get('distance', 99) <= NGUONG_KHOANG_CACH]

    if not lien_quan:
        return AskResponse(
            cau_tra_loi=CAU_CHUA_TIM_THAY,
            nguon=[],
            can_hoi_them=True,
            canh_bao_cap_cuu=False,
        )

    context_parts = []
    sources = []
    for r in lien_quan:
        nguon = chuoi_nguon(r['metadata'])
        if nguon not in sources:
            sources.append(nguon)
        # Đặt nguồn ngay trên đoạn sách để model chép đúng, không tự bịa trang
        context_parts.append(f"Nguồn: {nguon}\n{r['text']}")

    context = "\n\n".join(context_parts)
    prompt = f"""Câu hỏi: {cau_hoi}

Đoạn sách liên quan:
{context}

Chỉ trả lời từ đoạn sách ở trên, kèm tên sách và trang đúng như dòng "Nguồn", không thêm kiến thức ngoài sách. Nếu đoạn sách không trả lời được câu hỏi thì nói rõ là chưa tìm thấy trong sách.
TUYỆT ĐỐI không tự thêm tên khoa học, liều lượng, bài thuốc hay bất kỳ chi tiết nào không có nguyên văn trong đoạn sách. Mã như BT001 là mã nội bộ, không đưa cho người đọc.

{prompt_template}
"""

    try:
        response_text = chat_ollama(prompt)
    except Exception as e:
        print(f"[ask_rag] Lỗi gọi Ollama: {e}")
        return AskResponse(
            cau_tra_loi="Máy chủ đang bận, vui lòng thử lại sau.",
            nguon=[],
            can_hoi_them=False,
            canh_bao_cap_cuu=False,
        )

    return AskResponse(
        cau_tra_loi=gan_disclaimer(response_text, che_do),
        nguon=sources,
        can_hoi_them=False,
        canh_bao_cap_cuu=False,
    )
