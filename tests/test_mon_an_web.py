"""Món ăn lấy từ nguồn web: duyệt bằng link nguồn thay cho số trang.

Chạy trên BẢN SAO dữ liệu trong thư mục tạm; món thử TAR_THU chỉ có trong bản sao.
Bệnh, vị thuốc, bài thuốc vẫn bắt buộc số trang (không đổi).
"""
import itertools
import json

import pytest
from fastapi.testclient import TestClient

from backend import cap_quyen as cq
from backend import du_lieu, ingest, vector_store
from backend.app import app
from backend.database import SessionLocal
from backend.rag import chuoi_nguon
from tests.tro_giup import pb

URL = "https://suckhoedoisong.vn/bai-thu-rau-ma.htm"
MON_THU = {
    "id": "TAR_THU",
    "ten": "Canh rau má thử",
    "rau": "Rau má",
    "nguyen_lieu": ["rau má", "thịt nạc"],
    "cach_lam": "Nấu sôi nước với thịt, cho rau má vào.",
    "ho_tro": ["giải nhiệt"],
    "luu_y": "- Phụ nữ có thai không nên dùng.",
    "nen_an_cho_benh_id": [], "nen_kieng_cho_benh_id": [], "ghi_chu": "",
    "nguon_sach": "Báo Sức khỏe & Đời sống (Bộ Y tế)",
    "trang": 0,
    "nguon_url": [URL],
    "verification_status": "pending",
    "phien_ban": 1,
}


@pytest.fixture
def kho_mon(kho):
    p = kho / "thuc_an.json"
    goc = json.load(open(p, encoding="utf-8"))
    goc["food_database"]["records"].append(dict(MON_THU))
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return kho


def test_file_that_mon_an_web_hop_le():
    """Mọi món TAR... trong data thật có link hợp lệ, trang 0, đang chờ duyệt, đủ lưu ý."""
    ds = json.load(open("data/thuc_an.json", encoding="utf-8"))["food_database"]["records"]
    web = [m for m in ds if m["id"].startswith("TAR")]
    assert web
    for m in web:
        assert m["trang"] == 0 and m["verification_status"] == "pending"
        assert m["nguon_url"] and all(du_lieu.la_url_hop_le(u) for u in m["nguon_url"])
        assert m["luu_y"].strip() and m["rau"].strip()
        assert du_lieu.loi_khi_duyet("mon_an", m) == []


@pytest.mark.parametrize("url, hop_le", [
    ("https://vinmec.com/a", True), ("http://medlatec.vn/b", True),
    ("javascript:alert(1)", False), ("ftp://x.vn/a", False), ("https://", False),
    ("https://a.vn/có khoảng trắng", False), ("", False), (None, False),
    ("https://[::1", False), ("https://a.vn:abc/x", False), ("https://a.vn:99999/", False),
    ("https://a.vn:8443/x", True),
])
def test_la_url_hop_le(url, hop_le):
    assert du_lieu.la_url_hop_le(url) is hop_le


def test_mon_an_web_duyet_duoc_bang_link(kho_mon):
    assert du_lieu.loi_khi_duyet("mon_an", du_lieu.lay_ban_ghi("mon_an", "TAR_THU")) == []


@pytest.mark.parametrize("nguon_url", [[], ["javascript:alert(1)"], [URL, "khong-phai-link"], "https://x.vn"])
def test_mon_an_khong_trang_khong_link_thi_khong_duyet(kho_mon, nguon_url):
    m = dict(MON_THU, nguon_url=nguon_url)
    assert any("link nguồn" in x for x in du_lieu.loi_khi_duyet("mon_an", m))


def test_cac_loai_khac_van_bat_buoc_trang(kho_mon):
    """Link nguồn không thay được số trang cho thuốc, bệnh, bài thuốc."""
    for loai in ("thuoc", "benh", "bai_thuoc"):
        r = {"ten": "X", "nguon_sach": "Y", "trang": 0, "nguon_url": [URL]}
        assert "Thiếu số trang (phải là số nguyên lớn hơn 0)" in du_lieu.loi_khi_duyet(loai, r)


def test_doan_van_mon_an_co_luu_y_khong_co_link(kho_mon):
    _, text, meta = ingest.tao_chunk("mon_an", du_lieu.lay_ban_ghi("mon_an", "TAR_THU"))
    assert "Canh rau má thử" in text and "Phụ nữ có thai không nên dùng" in text
    assert "giải nhiệt" in text and "http" not in text
    assert meta["nguon_url"] == URL and meta["trang"] == 0


def test_sua_link_sai_bi_tu_choi_khong_ghi(kho_mon):
    truoc = (kho_mon / "thuc_an.json").read_bytes()
    with pytest.raises(du_lieu.LoiDuLieu):
        du_lieu.sua_noi_dung("mon_an", "TAR_THU", {"nguon_url": ["https://[::1"]},
                             phien_ban_du_kien=pb("mon_an", "TAR_THU"))
    assert (kho_mon / "thuc_an.json").read_bytes() == truoc


def test_link_sai_trong_du_lieu_cu_khong_lam_hong_danh_muc(kho_mon, client):
    """Bản ghi cũ lỡ chứa link sai: danh mục vẫn trả 200, bỏ link sai, các món khác vẫn hiện."""
    p = kho_mon / "thuc_an.json"
    goc = json.load(open(p, encoding="utf-8"))
    goc["food_database"]["records"].append(dict(MON_THU, id="TAR_LOI", ten="Món link lỗi",
                                                 nguon_url=["https://[::1", "https://a.vn:abc/", URL]))
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    r = client.get("/api/danh-muc", params={"loai": "mon_an", "q": "", "limit": 100})
    assert r.status_code == 200
    ten = {m["ten"]: m for m in r.json()["ket_qua"]}
    assert ten["Món link lỗi"]["nguon_url"] == [URL] and "Canh rau má thử" in ten
    assert ingest.tao_chunk("mon_an", du_lieu.lay_ban_ghi("mon_an", "TAR_LOI"))[2]["nguon_url"] == URL


def test_chuoi_nguon_web_va_sach():
    url2 = "https://vinmec.com/b"
    assert chuoi_nguon({"nguon_sach": "Báo SKĐS", "trang": 0, "nguon_url": f"{URL} {url2}"}) \
        == f"Nguồn: Báo SKĐS, link: {URL}, {url2}"
    assert chuoi_nguon({"nguon_sach": "Báo SKĐS", "trang": 0, "nguon_url": URL}) == f"Nguồn: Báo SKĐS, link: {URL}"
    assert chuoi_nguon({"nguon_sach": "Sách thử", "trang": 12, "nguon_url": ""}) == "Tên sách: Sách thử, trang 12"
    assert chuoi_nguon({"nguon_sach": "Sách thử", "trang": 0}) == "Tên sách: Sách thử"


def test_sua_link_nguon_qua_lop_du_lieu(kho_mon):
    du_lieu.sua_noi_dung("mon_an", "TAR_THU", {"nguon_url": [" https://vinmec.com/x "]},
                         phien_ban_du_kien=pb("mon_an", "TAR_THU"))
    assert du_lieu.lay_ban_ghi("mon_an", "TAR_THU")["nguon_url"] == ["https://vinmec.com/x"]


_dem = itertools.count(1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def tai_khoan(client, role):
    phone = f"0955{next(_dem):06d}"
    r = client.post("/api/auth/register", json={"phone": phone, "pin": "123456", "ten": role})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    cq.cap_quyen(db, phone, role)
    db.close()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_danh_muc_mon_an_chi_hien_noi_dung_khi_da_duyet(kho_mon, client):
    ingest.ingest_all()
    r = client.get("/api/danh-muc", params={"loai": "mon_an", "q": "rau ma", "limit": 50})
    assert r.status_code == 200
    mon = next(m for m in r.json()["ket_qua"] if m["ten"] == "Canh rau má thử")
    assert mon["rau"] == "Rau má" and mon["nguon_url"] == [URL] and mon["trang"] is None
    assert "noi_dung_sach" not in mon  # chưa duyệt: chỉ tên và nguồn

    h_bs = tai_khoan(client, "bac_si")
    r = client.post("/api/admin/duyet/mon_an/TAR_THU",
                    json={"phien_ban_du_kien": pb("mon_an", "TAR_THU"), "trang_thai": "verified",
                          "ghi_chu": "đã đối chiếu link"}, headers=h_bs)
    assert r.status_code == 200, r.text
    assert vector_store.lay_chunk("food_TAR_THU")["metadata"]["verification_status"] == "verified"

    r = client.get("/api/danh-muc", params={"loai": "mon_an", "q": "rau ma", "limit": 50})
    mon = next(m for m in r.json()["ket_qua"] if m["ten"] == "Canh rau má thử")
    assert mon["noi_dung_sach"]["luu_y"] == "- Phụ nữ có thai không nên dùng."
    assert mon["noi_dung_sach"]["nguyen_lieu"] == ["rau má", "thịt nạc"]
