"""Task 20B: số phiên bản chặn form cũ ghi đè, xem bản ghi theo mọi trạng thái.

Dùng lại fixture / hàm của test_19c (dữ liệu bản sao tạm, CSDL tạm).
BL_THU trong fixture không có trường phien_ban -> thử luôn trường hợp bản ghi cũ.
"""
import json
import threading
import time

from fastapi.testclient import TestClient

from backend import du_lieu, vector_store
from backend.app import app
from tests.test_19c import _sach_audit, audit, client, kho_co_vector, tai_khoan  # noqa: F401
from tests.tro_giup import pb


def duyet(client, h, loai, id_, tt, phien_ban, ghi_chu=None):
    body = {"trang_thai": tt, "phien_ban_du_kien": phien_ban}
    if ghi_chu is not None:
        body["ghi_chu"] = ghi_chu
    return client.post(f"/api/admin/duyet/{loai}/{id_}", json=body, headers=h)


def sua(client, h, loai, id_, thay_doi, phien_ban):
    return client.put(f"/api/admin/sua/{loai}/{id_}",
                      json={"thay_doi": thay_doi, "phien_ban_du_kien": phien_ban}, headers=h)


# ---------- Phiên bản ----------

def test_du_lieu_mau_co_phien_ban_1():
    import os
    from tests.conftest import DATA_THAT
    for f, k in (("benh_ly.json", "disease_database"), ("thao_duoc.json", "herb_database"),
                 ("thuc_an.json", "food_database")):
        ds = json.load(open(os.path.join(DATA_THAT, f), encoding="utf-8"))[k]["records"]
        assert ds and all(r["phien_ban"] == 1 for r in ds), f
        assert all(r["verification_status"] == "pending" for r in ds), f


def test_thieu_truong_coi_la_1_sai_kieu_bao_loi():
    assert du_lieu.phien_ban({"id": "X"}) == 1
    assert du_lieu.phien_ban({"id": "X", "phien_ban": 4}) == 4
    for sai in (0, -1, "2", True, 1.5, None):
        try:
            du_lieu.phien_ban({"id": "X", "phien_ban": sai})
        except du_lieu.LoiDuLieu:
            continue
        raise AssertionError(f"phải báo lỗi với {sai!r}")


def test_moi_thao_tac_thanh_cong_tang_phien_ban(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    assert pb("thuoc", "TD001") == 1
    r = duyet(client, h, "thuoc", "TD001", "verified", 1)
    assert r.status_code == 200 and r.json()["phien_ban"] == 2
    r = sua(client, h, "thuoc", "TD001", {"luu_y": "mới"}, 2)
    assert r.status_code == 200 and r.json()["phien_ban"] == 3
    r = duyet(client, h, "thuoc", "TD001", "rejected", 3, ghi_chu="sai trang")
    assert r.status_code == 200 and r.json()["phien_ban"] == 4
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["phien_ban"] == 4

    nk = audit("TD001")
    assert [a[1] for a in nk] == ["duyet", "sua", "tu_choi"]
    assert [(a[3]["phien_ban_cu"], a[3]["phien_ban_moi"]) for a in nk] == [(1, 2), (2, 3), (3, 4)]


def test_ban_ghi_cu_thieu_phien_ban(client, kho_co_vector):
    assert "phien_ban" not in du_lieu.lay_ban_ghi("benh", "BL_THU")
    h, _ = tai_khoan(client, "bac_si")
    assert duyet(client, h, "thuoc", "TD001", "verified", 1).status_code == 200
    r = duyet(client, h, "benh", "BL_THU", "verified", 1)
    assert r.status_code == 200, r.text
    assert du_lieu.lay_ban_ghi("benh", "BL_THU")["phien_ban"] == 2


def test_hai_form_cung_phien_ban_form_sau_409(client, kho_co_vector):
    h1, _ = tai_khoan(client, "bac_si")
    h2, _ = tai_khoan(client, "bac_si")
    mo_form = pb("thuoc", "TD001")  # hai thầy thuốc cùng mở form ở phiên bản 1

    r1 = sua(client, h1, "thuoc", "TD001", {"lieu_luong": "5g"}, mo_form)
    assert r1.status_code == 200

    json_truoc = (kho_co_vector / "thao_duoc.json").read_bytes()
    vec_truoc = vector_store.lay_chunk("herb_TD001")
    so_audit = len(audit("TD001"))

    r2 = sua(client, h2, "thuoc", "TD001", {"lieu_luong": "9g"}, mo_form)
    assert r2.status_code == 409
    assert "đã bị thay đổi" in r2.json()["detail"]
    r3 = duyet(client, h2, "thuoc", "TD001", "verified", mo_form)
    assert r3.status_code == 409

    # Không ghi đè: JSON, vector, audit giữ nguyên như sau lượt thứ nhất
    assert (kho_co_vector / "thao_duoc.json").read_bytes() == json_truoc
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["lieu_luong"] == "5g"
    assert vector_store.lay_chunk("herb_TD001") == vec_truoc
    assert len(audit("TD001")) == so_audit


def test_phien_ban_moi_hon_hien_tai_cung_409(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    assert duyet(client, h, "thuoc", "TD001", "verified", 7).status_code == 409
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["verification_status"] == "pending"
    assert audit("TD001") == []


def test_thieu_hoac_sai_kieu_phien_ban_422(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    truoc = (kho_co_vector / "thao_duoc.json").read_bytes()
    for body in ({"trang_thai": "verified"},
                 {"trang_thai": "verified", "phien_ban_du_kien": "1"},
                 {"trang_thai": "verified", "phien_ban_du_kien": True},
                 {"trang_thai": "verified", "phien_ban_du_kien": 0},
                 {"trang_thai": "verified", "phien_ban_du_kien": None}):
        assert client.post("/api/admin/duyet/thuoc/TD001", json=body, headers=h).status_code == 422, body
    assert client.put("/api/admin/sua/thuoc/TD001", json={"thay_doi": {"luu_y": "x"}},
                      headers=h).status_code == 422
    assert (kho_co_vector / "thao_duoc.json").read_bytes() == truoc
    assert audit("TD001") == []


def test_khong_sua_tay_phien_ban(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    r = sua(client, h, "thuoc", "TD001", {"phien_ban": 99}, 1)
    assert r.status_code == 400
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["phien_ban"] == 1


def test_phien_ban_hong_trong_file_400_khong_ghi(client, kho_co_vector):
    p = kho_co_vector / "thao_duoc.json"
    goc = json.load(open(p, encoding="utf-8"))
    goc["herb_database"]["records"][0]["phien_ban"] = "abc"
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    truoc = p.read_bytes()
    h, _ = tai_khoan(client, "bac_si")
    r = duyet(client, h, "thuoc", "TD001", "verified", 1)
    assert r.status_code == 400
    assert p.read_bytes() == truoc
    assert audit("TD001") == []


def test_kiem_tra_phien_ban_nam_trong_khoa(client, kho_co_vector, monkeypatch):
    """Hai form cùng phiên bản gửi CÙNG LÚC: đúng một lượt thành công, lượt kia 409.

    Lượt thứ nhất bị làm chậm NGAY TRƯỚC khi ghi JSON, lúc đang giữ khoá; nếu kiểm
    tra phiên bản nằm ngoài khoá thì lượt sau vẫn đọc được phiên bản 1 và cũng ghi đè.
    """
    h, _ = tai_khoan(client, "bac_si")
    goc_ghi = du_lieu._ghi_nguyen_tu

    def ghi_cham(loai, goc):
        time.sleep(0.5)
        return goc_ghi(loai, goc)
    monkeypatch.setattr(du_lieu, "_ghi_nguyen_tu", ghi_cham)

    kq = []

    def gui(lieu, cho):
        time.sleep(cho)
        r = TestClient(app, raise_server_exceptions=False).put(
            "/api/admin/sua/thuoc/TD001",
            json={"thay_doi": {"lieu_luong": lieu}, "phien_ban_du_kien": 1}, headers=h)
        kq.append((lieu, r.status_code))

    ts = [threading.Thread(target=gui, args=("5g", 0)), threading.Thread(target=gui, args=("9g", 0.15))]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(kq) == [("5g", 200), ("9g", 409)]
    ban_ghi = du_lieu.lay_ban_ghi("thuoc", "TD001")
    assert ban_ghi["lieu_luong"] == "5g" and ban_ghi["phien_ban"] == 2
    assert [a[1] for a in audit("TD001")] == ["sua"]


# ---------- Mở lại bản đã duyệt / đã từ chối ----------

def test_bac_si_mo_lai_ban_tu_choi_de_sua(client, kho_co_vector):
    h, _ = tai_khoan(client, "bac_si")
    assert duyet(client, h, "mon_an", "TA003", "rejected", 1, ghi_chu="sai trang").status_code == 200
    r = sua(client, h, "mon_an", "TA003", {"ghi_chu": "đã chép lại đúng trang"}, 2)
    assert r.status_code == 200
    assert r.json()["verification_status"] == "pending" and r.json()["phien_ban"] == 3
    nk = audit("TA003")
    assert nk[-1][3]["trang_thai_cu"] == "rejected" and nk[-1][3]["trang_thai_moi"] == "pending"


def test_admin_khong_sua_ban_da_duyet(client, kho_co_vector):
    h_bs, _ = tai_khoan(client, "bac_si")
    h_ad, _ = tai_khoan(client, "admin")
    assert duyet(client, h_bs, "thuoc", "TD001", "verified", 1).status_code == 200
    assert sua(client, h_ad, "thuoc", "TD001", {"luu_y": "x"}, 2).status_code == 403
    assert duyet(client, h_ad, "thuoc", "TD001", "rejected", 2).status_code == 403
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["verification_status"] == "verified"


# ---------- Xem theo trạng thái ----------

def test_loc_ban_ghi_theo_trang_thai(client, kho_co_vector):
    h_bs, _ = tai_khoan(client, "bac_si")
    assert duyet(client, h_bs, "thuoc", "TD001", "verified", 1).status_code == 200
    assert duyet(client, h_bs, "mon_an", "TA003", "rejected", 1, ghi_chu="sai").status_code == 200

    h_ad, _ = tai_khoan(client, "admin")
    for h in (h_ad, h_bs):
        def lay(tt):
            r = client.get(f"/api/admin/ban-ghi?trang_thai={tt}", headers=h)
            assert r.status_code == 200, r.text
            assert r.json()["so_luong"] == len(r.json()["ban_ghi"])
            return {(b["loai"], b["id"]): b for b in r.json()["ban_ghi"]}

        tat_ca, cho, da_duyet, tu_choi = lay("tat_ca"), lay("pending"), lay("verified"), lay("rejected")
        assert len(tat_ca) == 22  # 3 bệnh + 14 thuốc + 5 món
        assert set(da_duyet) == {("thuoc", "TD001")}
        assert set(tu_choi) == {("mon_an", "TA003")}
        assert set(cho) == set(tat_ca) - set(da_duyet) - set(tu_choi)
        assert all(b["verification_status"] == "pending" for b in cho.values())
        assert da_duyet[("thuoc", "TD001")]["phien_ban"] == 2
        assert da_duyet[("thuoc", "TD001")]["noi_dung"]["lieu_luong"]
        # mặc định là pending
        assert client.get("/api/admin/ban-ghi", headers=h).json()["so_luong"] == len(cho)

    # cho-duyet giữ nguyên để tương thích, nay kèm phiên bản
    r = client.get("/api/admin/cho-duyet", headers=h_ad)
    assert r.status_code == 200 and r.json()["so_luong"] == 20
    assert all("phien_ban" in b for b in r.json()["ban_ghi"])


def test_loc_ban_ghi_quyen_va_gia_tri_sai(client, kho_co_vector):
    assert client.get("/api/admin/ban-ghi?trang_thai=tat_ca").status_code == 401
    h_dan, _ = tai_khoan(client)
    for tt in ("pending", "verified", "rejected", "tat_ca"):
        assert client.get(f"/api/admin/ban-ghi?trang_thai={tt}", headers=h_dan).status_code == 403
    h_ad, _ = tai_khoan(client, "admin")
    assert client.get("/api/admin/ban-ghi?trang_thai=da_duyet", headers=h_ad).status_code == 422
