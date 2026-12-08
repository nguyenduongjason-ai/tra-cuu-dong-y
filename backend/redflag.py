import unicodedata

# Danh sách tạm, CHỜ THẦY THUỐC DUYỆT và bổ sung.
RED_FLAGS = [
    "đau ngực", "khó thở", "chảy máu nhiều", "ngất", "liệt", "đau bụng dữ dội",
    "co giật", "nôn ra máu", "ho ra máu", "đi ngoài ra máu", "méo miệng",
    "yếu nửa người", "nói khó", "lơ mơ", "bất tỉnh", "đau đầu dữ dội",
    "ngộ độc", "uống nhầm thuốc",
]

def bo_dau(s: str) -> str:
    """
    Loại bỏ dấu từ chuỗi văn bản
    
    Args:
        s (str): Chuỗi đầu vào
        
    Returns:
        str: Chuỗi không dấu
    """
    # Normalize về dạng NFD để tách dấu ra khỏi ký tự
    normalized = unicodedata.normalize("NFD", s)
    
    # Loại bỏ các ký tự dấu (category Mn)
    without_diacritics = ''.join(char for char in normalized if unicodedata.category(char) != 'Mn')
    
    # Thay thế chữ đ thành d và Đ thành D
    without_diacritics = without_diacritics.replace('đ', 'd').replace('Đ', 'D')
    
    return without_diacritics.lower()

def kiem_tra_cap_cuu(cau_hoi: str) -> bool:
    """
    Kiểm tra xem câu hỏi có chứa từ khóa cảnh báo cấp cứu không
    
    Args:
        cau_hoi (str): Câu hỏi
        
    Returns:
        bool: True nếu có chứa từ khóa nguy hiểm
    """
    cau_hoi_clean = bo_dau(cau_hoi)
    for flag in RED_FLAGS:
        flag_clean = bo_dau(flag)
        if flag_clean in cau_hoi_clean:
            return True
    return False