"""Task 19C: API cho thầy thuốc / quản trị duyệt và sửa dữ liệu đông y.

Quyền:
- GET  /api/admin/cho-duyet          : admin, bac_si
- POST /api/admin/duyet/{loai}/{id}  : admin, bac_si (verified | rejected)
- PUT  /api/admin/sua/{loai}/{id}    : CHỈ bac_si (admin nhận 403)
Chưa đăng nhập -> 401, người dân -> 403.

Thứ tự mỗi thao tác: ghi JSON (nguồn gốc) -> dựng lại vector -> ghi audit_log.
Nếu dựng vector lỗi thì XOÁ các chunk liên quan (an toàn: không còn nội dung cũ
được trả lời) và báo trong kết quả; chạy lại `python -m backend.ingest` để dựng lại.
"""
import json
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend import du_lieu, ingest
from backend.auth import VAI_TRO_ADMIN, VAI_TRO_BAC_SI, yeu_cau_vai_tro
from backend.database import get_db
from backend.models import AuditLog, User
from backend.vector_store import xoa_chunk

router = APIRouter(prefix="/api/admin", tags=["admin"])

xem_va_duyet = yeu_cau_vai_tro(VAI_TRO_ADMIN, VAI_TRO_BAC_SI)
chi_bac_si = yeu_cau_vai_tro(VAI_TRO_BAC_SI)


class DuyetRequest(BaseModel):
    trang_thai: Literal["verified", "rejected"]
    ghi_chu: Optional[str] = Field(default=None, max_length=2000)


class SuaRequest(BaseModel):
    thay_doi: Dict[str, Any]
    ghi_chu: Optional[str] = Field(default=None, max_length=2000)


def _loi_http(e: Exception) -> HTTPException:
    if isinstance(e, du_lieu.KhongTimThay):
        return HTTPException(status_code=404, detail=str(e))
    return HTTPException(status_code=400, detail=str(e))


def _dong_bo_vector(loai: str, id_: str, ban_truoc: Dict[str, Any]) -> Dict[str, Any]:
    """Dựng lại vector; lỗi thì xoá chunk liên quan để không trả lời nội dung cũ."""
    try:
        return {"vector_dong_bo": True, "vector_ids": ingest.dong_bo(loai, id_, ban_truoc=ban_truoc)}
    except Exception as e:  # embed / ChromaDB lỗi
        print(f"[admin] Lỗi đồng bộ vector {loai}/{id_}: {e}")
        try:
            benh = set(du_lieu.benh_lien_quan(loai, id_))
        except Exception:
            benh = set()
        if loai == "mon_an":
            benh |= set(ban_truoc.get("nen_an_cho_benh_id") or []) | set(ban_truoc.get("nen_kieng_cho_benh_id") or [])
        ids = [ingest.vector_id(loai, id_)] + [ingest.vector_id("benh", b) for b in sorted(benh)]
        try:
            xoa_chunk(ids)
        except Exception as e2:
            print(f"[admin] Không xoá được chunk {ids}: {e2}")
        return {
            "vector_dong_bo": False,
            "vector_ids": [],
            "canh_bao": "Đã lưu dữ liệu nhưng chưa cập nhật được bộ tìm kiếm. "
                        "Đã tạm gỡ đoạn liên quan; chạy lại python -m backend.ingest.",
        }


def _ghi_audit(db: Session, user: User, hanh_dong: str, loai: str, id_: str, chi_tiet: Dict[str, Any]) -> None:
    db.add(AuditLog(
        user_id=user.id,
        hanh_dong=hanh_dong,
        doi_tuong_loai=loai,
        doi_tuong_id=id_,
        chi_tiet=json.dumps(chi_tiet, ensure_ascii=False),
    ))
    db.commit()


@router.get("/cho-duyet")
def cho_duyet(user: User = Depends(xem_va_duyet)) -> Dict[str, Any]:
    """Bệnh / thuốc / món ăn đang chờ duyệt, kèm nội dung đầy đủ để thầy thuốc đọc."""
    try:
        ds: List[Dict[str, Any]] = du_lieu.ds_cho_duyet()
    except (du_lieu.KhongTimThay, du_lieu.LoiDuLieu) as e:
        raise _loi_http(e)
    return {"so_luong": len(ds), "ban_ghi": ds}


@router.post("/duyet/{loai}/{id_}")
def duyet(loai: str, id_: str, body: DuyetRequest, user: User = Depends(xem_va_duyet),
          db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Duyệt (verified) hoặc từ chối (rejected) một bản ghi."""
    try:
        truoc, sau = du_lieu.cap_nhat_trang_thai(loai, id_, body.trang_thai,
                                                nguoi_duyet_id=user.id, ghi_chu=body.ghi_chu)
    except (du_lieu.KhongTimThay, du_lieu.LoiDuLieu) as e:
        raise _loi_http(e)

    kq_vector = _dong_bo_vector(loai, id_, truoc)
    _ghi_audit(db, user, "duyet" if body.trang_thai == "verified" else "tu_choi", loai, id_, {
        "trang_thai_cu": du_lieu.trang_thai(truoc),
        "trang_thai_moi": body.trang_thai,
        "ghi_chu": body.ghi_chu or "",
        "vector_dong_bo": kq_vector["vector_dong_bo"],
    })
    return {"loai": loai, "id": id_, "verification_status": sau["verification_status"], **kq_vector}


@router.put("/sua/{loai}/{id_}")
def sua(loai: str, id_: str, body: SuaRequest, user: User = Depends(chi_bac_si),
        db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Thầy thuốc sửa nội dung. Bản ghi quay về pending, phải duyệt lại."""
    try:
        truoc, sau = du_lieu.sua_noi_dung(loai, id_, body.thay_doi, nguoi_sua_id=user.id)
    except (du_lieu.KhongTimThay, du_lieu.LoiDuLieu) as e:
        raise _loi_http(e)

    kq_vector = _dong_bo_vector(loai, id_, truoc)
    _ghi_audit(db, user, "sua", loai, id_, {
        "trang_thai_cu": du_lieu.trang_thai(truoc),
        "trang_thai_moi": sau["verification_status"],
        "thay_doi": {k: {"cu": truoc.get(k), "moi": sau.get(k)} for k in body.thay_doi},
        "ghi_chu": body.ghi_chu or "",
        "vector_dong_bo": kq_vector["vector_dong_bo"],
    })
    return {"loai": loai, "id": id_, "verification_status": sau["verification_status"],
            "ban_ghi": sau, **kq_vector}
