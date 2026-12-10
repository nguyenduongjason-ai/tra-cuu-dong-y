"""Task 19D: khoá trọn thao tác admin, audit trước khi đổi, siết điều kiện duyệt."""
import itertools
import json
import os
import subprocess
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from tests.tro_giup import pb
from backend import admin, cap_quyen as cq, du_lieu, ingest, vector_store
from backend.app import app
from backend.database import SessionLocal, get_db
from backend.models import AuditLog

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_dem = itertools.count(1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def bac_si(client):
    phone = f"0977{next(_dem):06d}"
    r = client.post("/api/auth/register", json={"phone": phone, "pin": "123456", "ten": "bs"})
    db = SessionLocal()
    cq.cap_quyen(db, phone, "bac_si")
    db.close()
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def kho_thu(kho_duyet_duoc):
    """Thêm bệnh thử BL_THU (trỏ TD001) vào bản sao tạm rồi dựng vector."""
    p = kho_duyet_duoc / "benh_ly.json"
    goc = json.load(open(p, encoding="utf-8"))
    goc["disease_database"]["records"].append({
        "id": "BL_THU", "ten": "Bệnh thử", "trieu_chung": ["thử"], "mo_ta": "Chỉ để test",
        "bai_thuoc_id": ["TD001"], "nen_an": [], "nen_kieng": [],
        "nguon_sach": "Sách thử", "trang": 1, "verification_status": "pending",
    })
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    ingest.ingest_all()
    return kho_duyet_duoc


# ---------- Dữ liệu mẫu ----------

def test_du_lieu_mau_id_co_dinh_va_chua_duyet():
    def doc(ten, khoa):
        return json.load(open(os.path.join(ROOT, "data", ten), encoding="utf-8"))[khoa]["records"]
    tat_ca_mon = doc("thuc_an.json", "food_database")
    mon = [m for m in tat_ca_mon if not m["id"].startswith("TAR")]
    assert [m["id"] for m in mon] == ["TA001", "TA002", "TA003", "TA004", "TA005"]
    assert all(m["verification_status"] == "pending" and m["nguon_sach"] == "" and m["trang"] == 0 for m in mon)
    # Món lấy từ nguồn web (TAR...): có nguồn và link, chưa có trang, chờ bác sĩ duyệt
    assert all(m["nguon_sach"] and m["nguon_url"] and m["trang"] == 0 and m["verification_status"] == "pending"
               for m in tat_ca_mon if m["id"].startswith("TAR"))
    mon = tat_ca_mon
    thuoc = doc("thao_duoc.json", "herb_database")
    assert all(t["trang"] == 0 for t in thuoc if not t["id"].startswith("TDN"))
    # Vị chép từ sách: có nguồn và số trang in, chờ bác sĩ duyệt
    assert all(t["nguon_sach"] and t["trang"] > 0 and t["verification_status"] == "pending"
               for t in thuoc if t["id"].startswith("TDN"))
    tat_ca = mon + doc("thao_duoc.json", "herb_database") + doc("benh_ly.json", "disease_database")
    assert not any(r.get("verification_status") == "verified" for r in tat_ca)


def test_thieu_id_bao_loi_khong_tu_gan(kho):
    p = kho / "thuc_an.json"
    goc = json.load(open(p, encoding="utf-8"))
    del goc["food_database"]["records"][1]["id"]
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    with pytest.raises(du_lieu.LoiDuLieu):
        du_lieu.lay_danh_sach("mon_an")


# ---------- Điều kiện duyệt ----------

@pytest.mark.parametrize("record, can_co", [
    ({"ten": "A", "nguon_sach": "S", "trang": 0}, "số trang"),
    ({"ten": "A", "nguon_sach": "S", "trang": "5"}, "số trang"),
    ({"ten": "A", "nguon_sach": "S", "trang": True}, "số trang"),
    ({"ten": "A", "nguon_sach": "", "trang": 5}, "nguồn sách"),
    ({"ten": "A", "nguon_sach": None, "trang": 5}, "nguồn sách"),
    ({"ten": "A", "nguon_sach": ["S"], "trang": 5}, "nguồn sách"),
    ({"ten": 123, "nguon_sach": "S", "trang": 5}, "tên"),
    ({"ten": "  ", "nguon_sach": "S", "trang": 5}, "tên"),
])
def test_loi_khi_duyet_an_toan_kieu(kho, record, can_co):
    for loai in ("thuoc", "mon_an"):
        loi = du_lieu.loi_khi_duyet(loai, record)
        assert any(can_co in x.lower() for x in loi), (loai, loi)


def test_loi_khi_duyet_khong_sap(kho):
    assert du_lieu.loi_khi_duyet("thuoc", None) == ["Bản ghi sai cấu trúc"]
    loi = du_lieu.loi_khi_duyet("benh", {"ten": "A", "nguon_sach": "S", "trang": 1, "bai_thuoc_id": "TD001"})
    assert any("danh sách" in x for x in loi)
    loi = du_lieu.loi_khi_duyet("benh", {"ten": "A", "nguon_sach": "S", "trang": 1, "bai_thuoc_id": [1, 2]})
    assert any("danh sách" in x for x in loi)
    assert du_lieu.loi_khi_duyet("thuoc", {"ten": "A", "nguon_sach": "S", "trang": 3}) == []


def test_du_lieu_mau_khong_duyet_duoc(kho):
    # Thuốc / món mẫu chưa có số trang, món chưa có nguồn: không duyệt được
    for loai, id_ in (("thuoc", "TD001"), ("mon_an", "TA001"), ("benh", "BL002")):
        with pytest.raises(du_lieu.LoiDuLieu):
            du_lieu.cap_nhat_trang_thai(loai, id_, "verified")


def test_benh_chi_duyet_khi_thuoc_lien_ket_da_duyet(client, kho_thu):
    h = bac_si(client)
    r = client.post("/api/admin/duyet/benh/BL_THU", json={"phien_ban_du_kien": pb("benh", "BL_THU"), "trang_thai": "verified"}, headers=h)
    assert r.status_code == 400 and "TD001" in r.json()["detail"] and "chưa được duyệt" in r.json()["detail"]
    assert client.post("/api/admin/duyet/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": "verified"}, headers=h).status_code == 200
    assert client.post("/api/admin/duyet/benh/BL_THU", json={"phien_ban_du_kien": pb("benh", "BL_THU"), "trang_thai": "verified"}, headers=h).status_code == 200


# ---------- Audit trước khi đổi ----------

def test_audit_loi_thi_khong_doi_json_va_vector(client, kho_thu):
    h = bac_si(client)  # tạo tài khoản trước khi làm hỏng CSDL
    json_truoc = (kho_thu / "thao_duoc.json").read_bytes()
    vec_truoc = vector_store.lay_chunk("herb_TD001")

    def db_hong():
        db = SessionLocal()

        def commit_hong():
            raise RuntimeError("ổ đĩa CSDL đầy")
        db.commit = commit_hong
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = db_hong
    try:
        r1 = client.post("/api/admin/duyet/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": "verified"}, headers=h)
        r2 = client.put("/api/admin/sua/thuoc/TD001", json={"phien_ban_du_kien": pb("thuoc", "TD001"), "thay_doi": {"lieu_luong": "1g"}}, headers=h)
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r1.status_code == 503 and r2.status_code == 503
    assert (kho_thu / "thao_duoc.json").read_bytes() == json_truoc
    assert vector_store.lay_chunk("herb_TD001") == vec_truoc


def test_audit_ghi_dang_xu_ly_truoc_roi_cap_nhat(client, kho_thu, monkeypatch):
    h = bac_si(client)
    thay_trong_luc_sua = {}
    goc = du_lieu.sua_noi_dung

    def sua_va_nhin_audit(*a, **k):
        db = SessionLocal()
        log = db.query(AuditLog).filter(AuditLog.hanh_dong == "sua").order_by(AuditLog.id.desc()).first()
        thay_trong_luc_sua.update(json.loads(log.chi_tiet))
        db.close()
        return goc(*a, **k)
    monkeypatch.setattr(du_lieu, "sua_noi_dung", sua_va_nhin_audit)
    r = client.put("/api/admin/sua/thuoc/TD002", json={"phien_ban_du_kien": pb("thuoc", "TD002"), "thay_doi": {"luu_y": "mới"}, "ghi_chu": "x"}, headers=h)
    assert r.status_code == 200
    assert thay_trong_luc_sua["ket_qua"] == "dang_xu_ly"
    db = SessionLocal()
    log = db.query(AuditLog).filter(AuditLog.hanh_dong == "sua", AuditLog.doi_tuong_id == "TD002") \
        .order_by(AuditLog.id.desc()).first()
    cuoi = json.loads(log.chi_tiet)
    db.close()
    assert cuoi["ket_qua"] == "xong" and cuoi["vector_dong_bo"] is True
    assert cuoi["thay_doi"]["luu_y"]["moi"] == "mới"


# ---------- Đồng thời ----------

def test_duyet_va_sua_dong_thoi_vector_khop_json(client, kho_thu, monkeypatch):
    h = bac_si(client)
    goc_add = ingest.add_chunk

    def add_cham(vid, text, metadata, embeddings=None):
        # Lượt ghi "verified" của thao tác duyệt bị chậm: nếu không có khoá chung,
        # thao tác sửa chen vào giữa và vector cuối cùng sẽ còn "verified".
        if vid == "herb_TD001" and metadata["verification_status"] == "verified":
            time.sleep(0.6)
        return goc_add(vid, text, metadata, embeddings=embeddings)
    monkeypatch.setattr(ingest, "add_chunk", add_cham)

    kq = {}

    def duyet():
        kq["duyet"] = TestClient(app).post("/api/admin/duyet/thuoc/TD001",
                                           json={"phien_ban_du_kien": pb("thuoc", "TD001"), "trang_thai": "verified"}, headers=h).status_code

    def sua():
        time.sleep(0.2)
        kq["sua"] = TestClient(app).put("/api/admin/sua/thuoc/TD001",
                                        json={"phien_ban_du_kien": pb("thuoc", "TD001"), "thay_doi": {"lieu_luong": "7g"}}, headers=h).status_code

    ts = [threading.Thread(target=duyet), threading.Thread(target=sua)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert kq == {"duyet": 200, "sua": 200}
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["verification_status"] == "pending"
    assert vector_store.lay_chunk("herb_TD001")["metadata"]["verification_status"] == "pending"
    assert "7g" in vector_store.lay_chunk("herb_TD001")["text"]


def test_khoa_chan_ca_tien_trinh_khac(kho):
    ma = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "from backend import du_lieu; du_lieu.THOI_GIAN_CHO_KHOA = 0.3\n"
        "try:\n"
        "    with du_lieu.khoa_thao_tac(): print('VAO_DUOC')\n"
        "except TimeoutError: print('BI_CHAN')\n"
    )
    env = dict(os.environ)
    with du_lieu.khoa_thao_tac():
        bi_chan = subprocess.run([sys.executable, "-c", ma, ROOT], env=env, capture_output=True,
                                 text=True, timeout=60).stdout.strip()
    vao_duoc = subprocess.run([sys.executable, "-c", ma, ROOT], env=env, capture_output=True,
                              text=True, timeout=60).stdout.strip()
    assert bi_chan == "BI_CHAN"
    assert vao_duoc == "VAO_DUOC"


def test_khoa_long_nhau_cung_luong(kho):
    with du_lieu.khoa_thao_tac():
        with du_lieu.khoa_thao_tac():
            du_lieu.lay_danh_sach("thuoc")
        du_lieu.lay_danh_sach("benh")
