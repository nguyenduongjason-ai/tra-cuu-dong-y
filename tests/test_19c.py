"""Task 19C: API admin duyệt và sửa dữ liệu.

Dữ liệu là bản sao trong thư mục tạm (fixture kho), tài khoản tạo mới trong CSDL tạm.
Bệnh dùng để thử duyệt là bản ghi THỬ (BL_THU) thêm vào bản sao, không phải BL001.
"""
import itertools
import json

import pytest
from fastapi.testclient import TestClient

from tests.tro_giup import pb
from backend import cap_quyen as cq
from backend import du_lieu, ingest, vector_store
from backend.app import app
from backend.database import SessionLocal
from backend.models import AuditLog

_dem = itertools.count(1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def tai_khoan(client, role="nguoi_dan"):
    phone = f"0988{next(_dem):06d}"
    r = client.post("/api/auth/register", json={"phone": phone, "pin": "123456", "ten": role})
    assert r.status_code == 200, r.text
    if role != "nguoi_dan":
        db = SessionLocal()
        cq.cap_quyen(db, phone, role)
        db.close()
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["user_id"]


@pytest.fixture
def kho_co_vector(kho_duyet_duoc):
    kho = kho_duyet_duoc
    # Bệnh thử trỏ tới thuốc có thật TD001 (chỉ trong bản sao tạm)
    p = kho / "benh_ly.json"
    goc = json.load(open(p, encoding="utf-8"))
    goc["disease_database"]["records"].append({
        "id": "BL_THU", "ten": "Bệnh thử", "trieu_chung": ["thử"], "mo_ta": "Chỉ để test",
        "bai_thuoc_id": ["TD001"], "nen_an": [], "nen_kieng": [],
        "nguon_sach": "Sách thử", "trang": 1, "verification_status": "pending",
    })
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    ingest.ingest_all()
    return kho


def audit(id_):
    db = SessionLocal()
    try:
        return [(a.user_id, a.hanh_dong, a.doi_tuong_loai, json.loads(a.chi_tiet), a.created_at)
                for a in db.query(AuditLog).filter(AuditLog.doi_tuong_id == id_,
                                                   AuditLog.hanh_dong != "cap_quyen")
                .order_by(AuditLog.id)]
    finally:
        db.close()


def xoa_audit():
    db = SessionLocal()
    db.query(AuditLog).filter(AuditLog.hanh_dong != "cap_quyen").delete()
    db.commit()
    db.close()


@pytest.fixture(autouse=True)
def _sach_audit():
    xoa_audit()
    yield


# ---------- Quyền ----------

def test_cho_duyet_401_403_200(client, kho_co_vector):
    assert client.get("/api/admin/cho-duyet").status_code == 401
    h_dan, _ = tai_khoan(client)
    assert client.get("/api/admin/cho-duyet", headers=h_dan).status_code == 403
    for role in ("admin", "bac_si"):
        h, _ = tai_khoan(client, role)
        r = client.get("/api/admin/cho-duyet", headers=h)
        assert r.status_code == 200
        assert r.json()["so_luong"] == 22  # 3 bệnh + 14 thuốc + 5 món
        assert any(b["id"] == "TD001" and b["noi_dung"]["lieu_luong"] for b in r.json()["ban_ghi"])


def test_duyet_va_sua_401_403(client, kho_co_vector):
    body = {"trang_thai": "verified"}
    assert client.post("/api/admin/duyet/thuoc/TD001", json=body).status_code == 401
    h_dan, _ = tai_khoan(client)
    assert client.post("/api/admin/duyet/thuoc/TD001", json=body, headers=h_dan).status_code == 403
    sua = {"thay_doi": {"lieu_luong": "1g"}}
    assert client.put("/api/admin/sua/thuoc/TD001", json=sua).status_code == 401
    assert client.put("/api/admin/sua/thuoc/TD001", json=sua, headers=h_dan).status_code == 403
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["verification_status"] == "pending"
    assert audit("TD001") == []


# ---------- Admin chỉ xem; bác sĩ duyệt ----------

def test_admin_khong_duyet_khong_tu_choi(client, kho_co_vector):
    h, _ = tai_khoan(client, "admin")
    for tt in ("verified", "rejected"):
        r = client.post("/api/admin/duyet/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": tt}, headers=h)
        assert r.status_code == 403
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["verification_status"] == "pending"
    assert audit("TD001") == []


def test_bac_si_duyet_ghi_json_vector_audit(client, kho_co_vector):
    h, uid = tai_khoan(client, "bac_si")
    r = client.post("/api/admin/duyet/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": "verified", "ghi_chu": "khớp sách"},
                    headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["verification_status"] == "verified" and r.json()["vector_dong_bo"] is True
    assert set(r.json()["vector_ids"]) == {"herb_TD001", "disease_BL_THU"}

    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["verification_status"] == "verified"
    assert vector_store.lay_chunk("herb_TD001")["metadata"]["verification_status"] == "verified"
    assert "3-10g" in vector_store.lay_chunk("disease_BL_THU")["text"]

    [(user_id, hanh_dong, loai, chi_tiet, luc)] = audit("TD001")
    assert (user_id, hanh_dong, loai) == (uid, "duyet", "thuoc")
    assert chi_tiet["ghi_chu"] == "khớp sách" and chi_tiet["trang_thai_cu"] == "pending"
    assert chi_tiet["ket_qua"] == "xong" and chi_tiet["vector_dong_bo"] is True
    assert luc is not None


def test_admin_khong_sua_duoc(client, kho_co_vector):
    h, _ = tai_khoan(client, "admin")
    r = client.put("/api/admin/sua/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "thay_doi": {"lieu_luong": "1g"}}, headers=h)
    assert r.status_code == 403
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["lieu_luong"] == "3-10g mỗi ngày"


def test_tu_choi(client, kho_co_vector):
    h, uid = tai_khoan(client, "bac_si")
    r = client.post("/api/admin/duyet/mon_an/TA003", json={"phien_ban_du_kien": pb("mon_an", "TA003"), "trang_thai": "rejected", "ghi_chu": "sai sách"},
                    headers=h)
    assert r.status_code == 200
    assert vector_store.lay_chunk("food_TA003")["metadata"]["verification_status"] == "rejected"
    assert [(a[1], a[3]["ghi_chu"]) for a in audit("TA003")] == [("tu_choi", "sai sách")]


def test_trang_thai_khong_hop_le_422(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    for tt in ("pending", "da_duyet", ""):
        r = client.post("/api/admin/duyet/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": tt}, headers=h)
        assert r.status_code == 422


def test_khong_duyet_benh_thieu_bai_thuoc(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    r = client.post("/api/admin/duyet/benh/BL001", json={"phien_ban_du_kien": pb("benh", "BL001"), "trang_thai": "verified"}, headers=h)
    assert r.status_code == 400
    assert "BT001" in r.json()["detail"]
    assert du_lieu.lay_ban_ghi("benh", "BL001")["verification_status"] == "pending"
    assert audit("BL001") == []


def test_khong_tim_thay_404(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    assert client.post("/api/admin/duyet/thuoc/TD999", json={"phien_ban_du_kien": pb("thuoc", "TD999"), "trang_thai": "verified"}, headers=h).status_code == 404
    assert client.post("/api/admin/duyet/loai_la/X", json={"phien_ban_du_kien": pb("loai_la", "X"), "trang_thai": "verified"}, headers=h).status_code == 404
    assert client.put("/api/admin/sua/benh/KHONG", json={"phien_ban_du_kien": pb("benh", "KHONG"), "thay_doi": {"ten": "x"}}, headers=h).status_code == 404


# ---------- Bác sĩ sửa ----------

def test_bac_si_sua_ban_da_duyet_quay_ve_pending(client, kho_co_vector):
    h_bs, uid = tai_khoan(client, "bac_si")
    client.post("/api/admin/duyet/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": "verified"}, headers=h_bs)
    client.post("/api/admin/duyet/benh/BL_THU", json={"phien_ban_du_kien": pb("benh", "BL_THU"), "trang_thai": "verified"}, headers=h_bs)
    assert [r["id"] for r in vector_store.search("Bệnh thử", k=5)] != []

    r = client.put("/api/admin/sua/thuoc/TD001",
                   json={"phien_ban_du_kien": pb("thuoc", "TD001"), "thay_doi": {"lieu_luong": "5-8g mỗi ngày"}, "ghi_chu": "đối chiếu lại trang 40"},
                   headers=h_bs)
    assert r.status_code == 200, r.text
    assert r.json()["verification_status"] == "pending"
    assert r.json()["ban_ghi"]["lieu_luong"] == "5-8g mỗi ngày"

    # Vector đổi ngay: thuốc về pending, liều cũ/mới đều rút khỏi đoạn văn bệnh đã duyệt
    assert vector_store.lay_chunk("herb_TD001")["metadata"]["verification_status"] == "pending"
    chunk = vector_store.lay_chunk("disease_BL_THU")["text"]
    assert "3-10g" not in chunk and "5-8g" not in chunk
    assert "herb_TD001" not in [x["id"] for x in vector_store.search("Bạc Hà", k=5)]

    nhat_ky = audit("TD001")
    assert [a[1] for a in nhat_ky] == ["duyet", "sua"]
    sua_log = nhat_ky[1]
    assert sua_log[0] == uid
    assert sua_log[3]["thay_doi"] == {"lieu_luong": {"cu": "3-10g mỗi ngày", "moi": "5-8g mỗi ngày"}}
    assert sua_log[3]["trang_thai_cu"] == "verified" and sua_log[3]["trang_thai_moi"] == "pending"
    assert sua_log[3]["ghi_chu"] == "đối chiếu lại trang 40"


def test_sua_truong_cam_400(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    truoc = (kho_co_vector / "thao_duoc.json").read_bytes()
    for cam in ({"id": "TD999"}, {"verification_status": "verified"}, {"truong_la": 1}, {"trang": "abc"}):
        r = client.put("/api/admin/sua/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "thay_doi": cam}, headers=h)
        assert r.status_code == 400, cam
    assert (kho_co_vector / "thao_duoc.json").read_bytes() == truoc
    assert audit("TD001") == []


def test_vector_loi_thi_go_chunk_va_bao(client, kho_co_vector, monkeypatch):
    h, _ = tai_khoan(client, "bac_si")
    client.post("/api/admin/duyet/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": "verified"}, headers=h)

    def hong(*a, **k):
        raise RuntimeError("chroma lỗi")
    monkeypatch.setattr(ingest, "dong_bo", hong)
    r = client.put("/api/admin/sua/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "thay_doi": {"lieu_luong": "1g"}}, headers=h)
    assert r.status_code == 200
    assert r.json()["vector_dong_bo"] is False and r.json()["canh_bao"]
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["lieu_luong"] == "1g"
    assert vector_store.lay_chunk("herb_TD001") is None
    assert vector_store.lay_chunk("disease_BL_THU") is None
    assert audit("TD001")[-1][3]["vector_dong_bo"] is False
