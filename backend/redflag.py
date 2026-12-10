import re
import unicodedata

# Danh sách tạm, CHỜ THẦY THUỐC DUYỆT và bổ sung.
# Báo nhầm cấp cứu an toàn hơn bỏ sót, nên danh sách thiên về bắt rộng.
RED_FLAGS = [
    "đau ngực", "khó thở", "chảy máu nhiều", "ngất", "liệt", "đau bụng dữ dội",
    "co giật", "nôn ra máu", "ho ra máu", "đi ngoài ra máu", "méo miệng",
    "yếu nửa người", "nói khó", "lơ mơ", "bất tỉnh", "đau đầu dữ dội",
    "ngộ độc", "uống nhầm thuốc",
    # Cách nói khẩu ngữ (thêm 10/12/2026, chờ thầy thuốc duyệt)
    "thở không nổi", "thở không được", "không thở được", "ngưng thở", "tức ngực",
    "hôn mê", "đột quỵ", "tai biến mạch máu não", "nhồi máu", "ngã quỵ",
    "nói ngọng", "nhìn đôi", "tê nửa người", "sốt cao co giật", "nôn máu", "ói ra máu",
]

# Cụm từ thường ngày có chữ trùng dấu hiệu nguy hiểm ("mãnh liệt" có "liệt"),
# bỏ khỏi câu trước khi so để không báo nhầm.
CUM_VO_HAI = [
    "mãnh liệt", "nhiệt liệt", "quyết liệt", "kịch liệt", "ác liệt", "khốc liệt",
    "oanh liệt", "thống liệt", "liệt kê", "liệt sĩ", "liệt sỹ", "ngất ngưởng", "ngất trời",
    "thơm ngát", "ngan ngát", "xanh ngắt",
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
    cau = f" {_chuan_hoa(cau_hoi)} "
    for cum in CUM_VO_HAI:
        cau = cau.replace(f" {_chuan_hoa(cum)} ", " | ")
    # So nguyên từ: "liệt" không khớp bên trong một từ khác.
    if any(f" {_chuan_hoa(flag)} " in cau for flag in RED_FLAGS):
        return True
    # "thở rất khó", "khó mà thở", "thở gấp": chữ "thở" đứng gần chữ báo khó thở.
    if any(re.search(m, cau) for m in _MAU_KHO_THO):
        return True
    # Cụm nhiều chữ viết liền ("khóthở"): so sau khi bỏ hết khoảng trắng.
    lien = re.sub(r"[^0-9a-z]", "", cau)
    return any(re.sub(r"[^0-9a-z]", "", _chuan_hoa(f)) in lien for f in RED_FLAGS if " " in f)


_MAU_KHO_THO = (
    r"\btho(?: [a-z]+){0,2} (kho|gap|doc|rit|khong noi|khong duoc|khong ra hoi|hut hoi)\b",
    r"\bkho(?: [a-z]+){0,2} tho\b",
)


def _chuan_hoa(s: str) -> str:
    """NFKC (chữ toàn độ -> thường), bỏ ký tự vô hình, bỏ dấu, chữ thường.

    Dấu câu thành " | " để cụm vô hại không nối qua ranh giới mệnh đề
    ("bị liệt, kê thêm" không thành "liệt kê"). Khoảng trắng thường thành một dấu cách.
    """
    s = "".join(c for c in unicodedata.normalize("NFKC", s) if unicodedata.category(c) != "Cf")
    s = bo_dau(s)
    s = re.sub(r"[^0-9a-z\s]+", " | ", s)
    return " ".join(re.sub(r"[^0-9a-z|]+", " ", s).split())
