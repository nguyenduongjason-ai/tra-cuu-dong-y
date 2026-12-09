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