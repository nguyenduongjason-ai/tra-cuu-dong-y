"""Task 19C: API cho thầy thuốc / quản trị duyệt và sửa dữ liệu Nam Y Trúc Lâm.

Quyền:
- GET  /api/admin/cho-duyet          : admin, bac_si (admin CHỈ xem) — giữ để tương thích
- GET  /api/admin/ban-ghi?trang_thai=pending|verified|rejected|tat_ca : admin, bac_si
- POST /api/admin/duyet/{loai}/{id}  : CHỈ bac_si (verified | rejected)
- PUT  /api/admin/sua/{loai}/{id}    : CHỈ bac_si
Chưa đăng nhập -> 401, người dân / admin gọi duyệt-sửa -> 403.

Duyệt / từ chối / sửa BẮT BUỘC gửi phien_ban_du_kien (phiên bản lúc mở form).
Không khớp phiên bản hiện tại -> 409, không ghi JSON / vector / audit thao tác.
Thành công thì phiên bản tăng 1. bac_si sửa được cả bản verified / rejected
(mở lại để sửa); sửa xong bản ghi quay về pending.

Task 20D/20E: sửa / từ chối THUỐC đang verified thì mọi bệnh đã duyệt có thuốc đó
về pending trong cùng khoá (JSON bệnh ghi trước, rồi mới dựng vector). Audit của
thao tác chính ghi benh_bi_ha; API trả benh_bi_ha. Duyệt lại thuốc KHÔNG tự duyệt
lại bệnh. Món ăn là phần bổ trợ: không làm bệnh về pending, benh_bi_ha = [].

Mỗi thao tác duyệt / từ chối / sửa chạy TRỌN trong du_lieu.khoa_thao_tac():
  1. kiểm tra (bản ghi tồn tại, điều kiện duyệt, trường được sửa) — chưa ghi gì
  2. ghi audit_log "dang_xu_ly"; KHÔNG ghi được thì dừng, không đổi JSON / vector
  3. ghi JSON (nguồn gốc) -> dựng lại vector
  4. cập nhật audit_log kết quả cuối ("xong" / "that_bai", vector_dong_bo)
Nếu dựng vector lỗi thì XOÁ các chunk liên quan (an toàn: không còn nội dung cũ
được trả lời) và báo trong kết quả; chạy lại `python -m backend.ingest` để dựng lại.
"""
import json
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy.orm import Session

from backend import du_lieu, ingest
from backend.auth import VAI_TRO_ADMIN, VAI_TRO_BAC_SI, yeu_cau_vai_tro
from backend.database import get_db
from backend.models import AuditLog, User
from backend.vector_store import xoa_chunk

router = APIRouter(prefix="/api/admin", tags=["admin"])

chi_xem = yeu_cau_vai_tro(VAI_TRO_ADMIN, VAI_TRO_BAC_SI)
chi_bac_si = yeu_cau_vai_tro(VAI_TRO_BAC_SI)


class DuyetRequest(BaseModel):
    trang_thai: Literal["verified", "rejected"]
    phien_ban_du_kien: StrictInt = Field(ge=1)
    ghi_chu: Optional[str] = Field(default=None, max_length=2000)


class SuaRequest(BaseModel):
    thay_doi: Dict[str, Any]
    phien_ban_du_kien: StrictInt = Field(ge=1)
    ghi_chu: Optional[str] = Field(default=None, max_length=2000)


def _loi_http(e: Exception) -> HTTPException:
    if isinstance(e, du_lieu.XungDotPhienBan):
        return HTTPException(status_code=409, detail=str(e))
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


def _go_vector_truoc(loai: str, id_: str, hien_tai: Dict[str, Any], trang_thai_moi: str) -> None:
    """Bản ghi đang verified sắp mất duyệt: xoá chunk TRƯỚC khi ghi JSON.

    Tìm kiếm không giữ khoá dữ liệu, nên nếu ghi JSON trước rồi mới dựng vector thì
    một câu hỏi chen vào giữa vẫn nhận đoạn vừa bị thu hồi. Xoá trước thì khoảng hở
    đó không còn. Xoá cả chunk các bệnh có ghép nội dung thuốc / món ăn này (kể cả
    bệnh bị hạ); _dong_bo_vector dựng lại chúng theo JSON ngay sau khi ghi.
    Ghi JSON lỗi thì nhánh lỗi gọi _dong_bo_vector để dựng lại theo JSON hiện có.
    """
    if du_lieu.trang_thai(hien_tai) != "verified" or trang_thai_moi == "verified":
        return
    benh = list(du_lieu.benh_lien_quan(loai, id_))
    xoa_chunk([ingest.vector_id(loai, id_)] + [ingest.vector_id("benh", b) for b in dict.fromkeys(benh)])


def _mo_audit(db: Session, user: User, hanh_dong: str, loai: str, id_: str, chi_tiet: Dict[str, Any]) -> AuditLog:
    """Ghi audit "dang_xu_ly" TRƯỚC khi đổi dữ liệu. Lỗi -> 503, không đổi gì."""
    try:
        log = AuditLog(user_id=user.id, hanh_dong=hanh_dong, doi_tuong_loai=loai, doi_tuong_id=id_,
                       chi_tiet=json.dumps({**chi_tiet, "ket_qua": "dang_xu_ly"}, ensure_ascii=False))
        db.add(log)
        db.commit()
        return log
    except Exception as e:
        db.rollback()
        print(f"[admin] Không ghi được audit, huỷ thao tác {hanh_dong} {loai}/{id_}: {e}")
        raise HTTPException(status_code=503, detail="Không ghi được nhật ký thao tác, chưa thay đổi gì. Thử lại sau.")


def _dong_audit(db: Session, log: AuditLog, chi_tiet: Dict[str, Any]) -> bool:
    """Cập nhật kết quả cuối vào audit. Lỗi thì giữ nguyên dòng "dang_xu_ly" và báo."""
    try:
        cu = json.loads(log.chi_tiet or "{}")
        log.chi_tiet = json.dumps({**cu, **chi_tiet}, ensure_ascii=False)
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        print(f"[admin] Không cập nhật được audit id={log.id}: {e}")
        return False


@router.get("/cho-duyet")
def cho_duyet(user: User = Depends(chi_xem)) -> Dict[str, Any]:
    """Bệnh / thuốc / món ăn đang chờ duyệt, kèm nội dung đầy đủ để thầy thuốc đọc."""
    try:
        ds: List[Dict[str, Any]] = du_lieu.ds_cho_duyet()
    except (du_lieu.KhongTimThay, du_lieu.LoiDuLieu) as e:
        raise _loi_http(e)
    return {"so_luong": len(ds), "ban_ghi": ds}


@router.get("/ban-ghi")
def ban_ghi(trang_thai: Literal["pending", "verified", "rejected", "tat_ca"] = "pending",
            user: User = Depends(chi_xem)) -> Dict[str, Any]:
    """Bản ghi theo trạng thái, kèm phiên bản để form gửi lại khi duyệt / sửa."""
    try:
        ds: List[Dict[str, Any]] = du_lieu.ds_ban_ghi(trang_thai)
    except (du_lieu.KhongTimThay, du_lieu.LoiDuLieu) as e:
        raise _loi_http(e)
    return {"trang_thai": trang_thai, "so_luong": len(ds), "ban_ghi": ds}


@router.post("/duyet/{loai}/{id_}")
def duyet(loai: str, id_: str, body: DuyetRequest, user: User = Depends(chi_bac_si),
          db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Thầy thuốc duyệt (verified) hoặc từ chối (rejected) một bản ghi."""
    hanh_dong = "duyet" if body.trang_thai == "verified" else "tu_choi"
    with du_lieu.khoa_thao_tac():
        try:
            hien_tai = du_lieu.lay_ban_ghi(loai, id_)
            du_lieu.kiem_tra_phien_ban(hien_tai, body.phien_ban_du_kien)
            if body.trang_thai == "verified":
                loi = du_lieu.loi_khi_duyet(loai, hien_tai)
                if loi:
                    raise du_lieu.LoiDuLieu("Không duyệt được: " + "; ".join(loi))
            du_kien_ha = du_lieu.benh_se_bi_ha(loai, id_, hien_tai, body.trang_thai)
        except (du_lieu.KhongTimThay, du_lieu.LoiDuLieu) as e:
            raise _loi_http(e)

        log = _mo_audit(db, user, hanh_dong, loai, id_, {
            "trang_thai_cu": du_lieu.trang_thai(hien_tai),
            "trang_thai_moi": body.trang_thai,
            "phien_ban_cu": body.phien_ban_du_kien,
            "phien_ban_moi": body.phien_ban_du_kien + 1,
            "benh_bi_ha": du_kien_ha,
            "ghi_chu": body.ghi_chu or "",
        })
        try:
            _go_vector_truoc(loai, id_, hien_tai, body.trang_thai)
            truoc, sau, benh_bi_ha = du_lieu.cap_nhat_trang_thai(loai, id_, body.trang_thai,
                                                    nguoi_duyet_id=user.id, ghi_chu=body.ghi_chu,
                                                    phien_ban_du_kien=body.phien_ban_du_kien)
        except Exception as e:
            _dong_bo_vector(loai, id_, hien_tai)  # dựng lại vector theo JSON hiện có
            _dong_audit(db, log, {"ket_qua": "that_bai", "loi": str(e)})
            if isinstance(e, (du_lieu.KhongTimThay, du_lieu.LoiDuLieu)):
                raise _loi_http(e)
            raise
        kq_vector = _dong_bo_vector(loai, id_, truoc)
        audit_ok = _dong_audit(db, log, {"ket_qua": "xong", "vector_dong_bo": kq_vector["vector_dong_bo"],
                                         "benh_bi_ha": benh_bi_ha})

    kq = {"loai": loai, "id": id_, "verification_status": sau["verification_status"],
          "phien_ban": sau["phien_ban"], "benh_bi_ha": benh_bi_ha, **kq_vector}
    if not audit_ok:
        kq["canh_bao_audit"] = "Đã lưu nhưng chưa cập nhật được kết quả vào nhật ký."
    return kq


@router.put("/sua/{loai}/{id_}")
def sua(loai: str, id_: str, body: SuaRequest, user: User = Depends(chi_bac_si),
        db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Thầy thuốc sửa nội dung. Bản ghi quay về pending, phải duyệt lại."""
    with du_lieu.khoa_thao_tac():
        try:
            sach = du_lieu.kiem_tra_thay_doi(loai, body.thay_doi)
            hien_tai = du_lieu.lay_ban_ghi(loai, id_)
            du_lieu.kiem_tra_phien_ban(hien_tai, body.phien_ban_du_kien)
            du_kien_ha = du_lieu.benh_se_bi_ha(loai, id_, hien_tai, "pending", sach)
        except (du_lieu.KhongTimThay, du_lieu.LoiDuLieu) as e:
            raise _loi_http(e)

        log = _mo_audit(db, user, "sua", loai, id_, {
            "trang_thai_cu": du_lieu.trang_thai(hien_tai),
            "trang_thai_moi": "pending",
            "phien_ban_cu": body.phien_ban_du_kien,
            "phien_ban_moi": body.phien_ban_du_kien + 1,
            "thay_doi": {k: {"cu": hien_tai.get(k), "moi": v} for k, v in sach.items()},
            "benh_bi_ha": du_kien_ha,
            "ghi_chu": body.ghi_chu or "",
        })
        try:
            _go_vector_truoc(loai, id_, hien_tai, "pending")
            truoc, sau, benh_bi_ha = du_lieu.sua_noi_dung(loai, id_, body.thay_doi, nguoi_sua_id=user.id,
                                               phien_ban_du_kien=body.phien_ban_du_kien)
        except Exception as e:
            _dong_bo_vector(loai, id_, hien_tai)  # dựng lại vector theo JSON hiện có
            _dong_audit(db, log, {"ket_qua": "that_bai", "loi": str(e)})
            if isinstance(e, (du_lieu.KhongTimThay, du_lieu.LoiDuLieu)):
                raise _loi_http(e)
            raise
        kq_vector = _dong_bo_vector(loai, id_, truoc)
        audit_ok = _dong_audit(db, log, {"ket_qua": "xong", "vector_dong_bo": kq_vector["vector_dong_bo"],
                                         "benh_bi_ha": benh_bi_ha})

    kq = {"loai": loai, "id": id_, "verification_status": sau["verification_status"],
          "phien_ban": sau["phien_ban"], "benh_bi_ha": benh_bi_ha, "ban_ghi": sau, **kq_vector}
    if not audit_ok:
        kq["canh_bao_audit"] = "Đã lưu nhưng chưa cập nhật được kết quả vào nhật ký."
    return kq
