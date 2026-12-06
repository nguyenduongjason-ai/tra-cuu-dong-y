RED_FLAGS = ["đau ngực", "khó thở", "chảy máu nhiều", "ngất", "liệt", "đau bụng dữ dội"]

def kiem_tra_cap_cuu(cau_hoi: str) -> bool:
    """
    Kiểm tra xem câu hỏi có chứa từ khóa cảnh báo cấp cứu không
    
    Args:
        cau_hoi (str): Câu hỏi
        
    Returns:
        bool: True nếu có chứa từ khóa nguy hiểm
    """
    cau_hoi_lower = cau_hoi.lower()
    for flag in RED_FLAGS:
        if flag in cau_hoi_lower:
            return True
    return False