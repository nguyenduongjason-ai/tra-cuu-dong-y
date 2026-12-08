"""Đợt 2: loại dữ liệu bài thuốc (data/bai_thuoc.json).

Mọi test chạy trên BẢN SAO dữ liệu trong thư mục tạm, bài thuốc thử BT_THU chỉ có
trong bản sao.
"""
import itertools
import json

import pytest
from fastapi.testclient import TestClient

from backend import cap_quyen as cq
from backend import du_lieu, ingest, vector_store
from backend.app import app
from backend.database import SessionLocal
from backend.du_lieu import LoiDuLieu
from tests.tro_giup import pb

BAI_THU = {
    "id": "BT_THU",
    "ten": "Trúng phong - phương thử",
    "benh_id": "BL001",
    "muc_benh": "Trúng phong",
    "chu_tri": "Trị trúng phong cấm khẩu, bất tỉnh",
    "thanh_phan": ["Trắc bá diệp (bỏ cành) 1 nắm", "Hành trắng cả rễ 1 nắm"],
    "vi_thuoc_id": ["TD001"],
    "cach_dung": "Giã nát, nấu với rượu ngon, sôi vài dạo thì uống",
    "luu_y": "",
    "nguon_sach": "Sách thử bài thuốc",
    "trang": 50,
    "verification_status": "pending",
    "phien_ban": 1,
}


@pytest.fixture
def kho_bt(kho_duyet_duoc):
    p = kho_duyet_duoc / "bai_thuoc.json"
    goc = json.load(open(p, encoding="utf-8"))
    goc["prescription_database"]["records"].append(dict(BAI_THU))
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return kho_duyet_duoc


def test_file_that_dung_cau_truc():
    goc = json.load(open("data/bai_thuoc.json", encoding="utf-8"))
    assert isinstance(goc["prescription_database"]["records"], list)


def test_doc_bai_thuoc(kho_bt):
    assert [b["id"] for b in du_lieu.lay_danh_sach("bai_thuoc")] == ["BT_THU"]
    assert any(x["loai"] == "bai_thuoc" for x in du_lieu.ds_cho_duyet())


def test_thieu_file_coi_nhu_rong(kho):
    (kho / "bai_thuoc.json").unlink()
    assert du_lieu.lay_danh_sach("bai_thuoc") == []


def test_duyet_duoc_khi_du_dieu_kien(kho_bt):
    # Vị TD001 còn pending vẫn duyệt được bài thuốc (đoạn văn không ghép nội dung vị)
    assert du_lieu.loi_khi_duyet("bai_thuoc", du_lieu.lay_ban_ghi("bai_thuoc", "BT_THU")) == []
    _, sau, ha = du_lieu.cap_nhat_trang_thai("bai_thuoc", "BT_THU", "verified", nguoi_duyet_id=1)
    assert sau["verification_status"] == "verified" and ha == []


@pytest.mark.parametrize("thay, loi", [
    ({"chu_tri": " "}, "Thiếu chủ trị"),
    ({"cach_dung": ""}, "Thiếu cách dùng"),
    ({"thanh_phan": []}, "thanh_phan"),
    ({"thanh_phan": ["Quế 1 lạng", ""]}, "thanh_phan"),
    ({"benh_id": ""}, "Thiếu mã bệnh"),
    ({"benh_id": "BL_KHONG_CO"}, "Bệnh chưa có dữ liệu: BL_KHONG_CO"),
    ({"vi_thuoc_id": ["TD_KHONG_CO"]}, "Vị thuốc chưa có dữ liệu: TD_KHONG_CO"),
    ({"vi_thuoc_id": "TD001"}, "vi_thuoc_id"),
    ({"trang": 0}, "Thiếu số trang"),
    ({"nguon_sach": ""}, "Thiếu nguồn sách"),
])
def test_khong_duyet_khi_thieu(kho_bt, thay, loi):
    r = dict(BAI_THU, **thay)
    assert any(loi in x for x in du_lieu.loi_khi_duyet("bai_thuoc", r))


def test_khong_duyet_ban_ghi_thieu_qua_api_du_lieu(kho_bt):
    du_lieu.sua_noi_dung("bai_thuoc", "BT_THU", {"benh_id": "BL_KHONG_CO"})
    with pytest.raises(LoiDuLieu):
        du_lieu.cap_nhat_trang_thai("bai_thuoc", "BT_THU", "verified")


def test_sua_bai_thuoc(kho_bt):
    du_lieu.cap_nhat_trang_thai("bai_thuoc", "BT_THU", "verified")
    _, sau, _ = du_lieu.sua_noi_dung("bai_thuoc", "BT_THU", {"thanh_phan": [" Quế 1 lạng "]}, nguoi_sua_id=2)
    assert sau["thanh_phan"] == ["Quế 1 lạng"]
    assert sau["verification_status"] == "pending"
    with pytest.raises(LoiDuLieu):
        du_lieu.sua_noi_dung("bai_thuoc", "BT_THU", {"thanh_phan": [{"vi": "Quế"}]})
    with pytest.raises(LoiDuLieu):
        du_lieu.sua_noi_dung("bai_thuoc", "BT_THU", {"verification_status": "verified"})


def test_sua_vi_thuoc_khong_ha_bai_thuoc(kho_bt):
    du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "verified")
    du_lieu.cap_nhat_trang_thai("bai_thuoc", "BT_THU", "verified")
    _, _, ha = du_lieu.sua_noi_dung("thuoc", "TD001", {"lieu_luong": "99g"})
    assert all(x["id"] != "BT_THU" for x in ha)
    assert du_lieu.lay_ban_ghi("bai_thuoc", "BT_THU")["verification_status"] == "verified"
    assert du_lieu.benh_lien_quan("bai_thuoc", "BT_THU") == []


def test_doan_van_bai_thuoc(kho_bt):
    vid, text, meta = ingest.tao_chunk("bai_thuoc", du_lieu.lay_ban_ghi("bai_thuoc", "BT_THU"))
    assert vid == "prescription_BT_THU"
    assert meta["type"] == "prescription" and meta["trang"] == 50
    assert "Trắc bá diệp (bỏ cành) 1 nắm" in text and "Chủ trị: Trị trúng phong" in text
    assert "Chữa bệnh: Trúng phong" in text and "rượu ngon" in text
    # Không đưa mã nội bộ, không ghép nội dung vị thuốc
    assert "BL001" not in text and "TD001" not in text and "Lưu ý" not in text


def test_ingest_va_dong_bo(kho_bt):
    assert ingest.ingest_all() == 10  # 9 bản ghi mẫu + 1 bài thuốc
    assert vector_store.search("trúng phong", k=5) == []  # chưa duyệt
    du_lieu.cap_nhat_trang_thai("bai_thuoc", "BT_THU", "verified")
    assert ingest.dong_bo("bai_thuoc", "BT_THU") == ["prescription_BT_THU"]
    assert [r["id"] for r in vector_store.search("trúng phong", k=5)] == ["prescription_BT_THU"]


# ---------- API admin ----------

_dem = itertools.count(1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def tai_khoan(client, role):
    phone = f"0966{next(_dem):06d}"
    r = client.post("/api/auth/register", json={"phone": phone, "pin": "123456", "ten": role})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    cq.cap_quyen(db, phone, role)
    db.close()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_api_bac_si_duyet_bai_thuoc(kho_bt, client):
    ingest.ingest_all()
    h_admin = tai_khoan(client, "admin")
    h_bs = tai_khoan(client, "bac_si")
    url = "/api/admin/duyet/bai_thuoc/BT_THU"
    assert client.post(url, json={"phien_ban_du_kien": pb("bai_thuoc", "BT_THU"), "trang_thai": "verified"},
                       headers=h_admin).status_code == 403
    r = client.post(url, json={"phien_ban_du_kien": pb("bai_thuoc", "BT_THU"), "trang_thai": "verified"},
                    headers=h_bs)
    assert r.status_code == 200, r.text
    assert r.json()["vector_dong_bo"] is True
    assert vector_store.lay_chunk("prescription_BT_THU")["metadata"]["verification_status"] == "verified"
    r = client.get("/api/admin/ban-ghi?trang_thai=verified", headers=h_bs)
    assert r.status_code == 200
    assert [b["id"] for b in r.json()["ban_ghi"] if b["loai"] == "bai_thuoc"] == ["BT_THU"]
