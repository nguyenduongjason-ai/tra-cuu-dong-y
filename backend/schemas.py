from pydantic import BaseModel
from typing import List, Optional

class AskRequest(BaseModel):
    cau_hoi: str
    che_do: str
    user_id: Optional[int] = None

class AskResponse(BaseModel):
    cau_tra_loi: str
    nguon: List[str]
    can_hoi_them: bool
    canh_bao_cap_cuu: bool
    tu_cache: bool = False  # Task 22A: lấy từ cache, không gọi lại model
    # Task 22B: "xong" | "dang_cho" | "dang_xu_ly" | "loi". Chưa xong thì cau_tra_loi rỗng,
    # gọi GET /api/ask/{ma_yeu_cau} để lấy kết quả.
    trang_thai: str = "xong"
    ma_yeu_cau: Optional[str] = None
    vi_tri: Optional[int] = None  # 1 = người tiếp theo; 0 = đang được trả lời
    thoi_gian_cho_uoc_tinh_giay: Optional[int] = None