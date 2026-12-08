"""Task 20D/20E: THUỐC mất verified thì bệnh đã duyệt liên quan về pending.
Món ăn (Task 20E) là phần bổ trợ: không làm bệnh về pending, chỉ tự rời đoạn văn bệnh.

Dữ liệu bản sao tạm (fixture kho_co_vector của test_19c): BL_THU trỏ tới TD001.
Món ăn được nối với BL_THU ngay trong bản sao tạm (không đụng data/ thật).
"""
import pytest

from backend import du_lieu, vector_store
from tests.test_19c import _sach_audit, audit, client, kho_co_vector, tai_khoan  # noqa: F401
from tests.tro_giup import pb


def duyet(client, h, loai, id_, tt="verified", ghi_chu="khớp sách"):
    return client.post(f"/api/admin/duyet/{loai}/{id_}",
                       json={"trang_thai": tt, "ghi_chu": ghi_chu, "phien_ban_du_kien": pb(loai, id_)},
                       headers=h)


def sua(client, h, loai, id_, thay_doi):
    return client.put(f"/api/admin/sua/{loai}/{id_}",
                      json={"thay_doi": thay_doi, "ghi_chu": "sửa thử", "phien_ban_du_kien": pb(loai, id_)},
                      headers=h)


def tt(loai, id_):
    return du_lieu.lay_ban_ghi(loai, id_)["verification_status"]


def tt_vector(vid):
    return vector_store.lay_chunk(vid)["metadata"]["verification_status"]


@pytest.fixture
def bs(client):
    return tai_khoan(client, "bac_si")[0]


@pytest.fixture
def benh_va_thuoc_da_duyet(client, kho_co_vector, bs):
    assert duyet(client, bs, "thuoc", "TD001").status_code == 200
    assert duyet(client, bs, "benh", "BL_THU").status_code == 200
    assert tt("benh", "BL_THU") == "verified" and tt_vector("disease_BL_THU") == "verified"
    return kho_co_vector


# ---------- Thuốc ----------

def test_sua_thuoc_da_duyet_ha_benh(client, benh_va_thuoc_da_duyet, bs):
    pb_thuoc, pb_benh = pb("thuoc", "TD001"), pb("benh", "BL_THU")
    r = sua(client, bs, "thuoc", "TD001", {"lieu_luong": "5g"})
    assert r.status_code == 200, r.text
    assert r.json()["benh_bi_ha"] == [{"id": "BL_THU", "trang_thai_cu": "verified", "trang_thai_moi": "pending",
                                       "phien_ban_cu": pb_benh, "phien_ban_moi": pb_benh + 1}]
    assert tt("thuoc", "TD001") == "pending" and tt("benh", "BL_THU") == "pending"
    assert pb("thuoc", "TD001") == pb_thuoc + 1 and pb("benh", "BL_THU") == pb_benh + 1
    benh = du_lieu.lay_ban_ghi("benh", "BL_THU")
    assert "TD001" in benh["ly_do_ve_cho_duyet"] and benh["thoi_diem_ve_cho_duyet"]
    # vector bệnh mang pending, không còn được tìm khi chỉ lấy verified
    assert tt_vector("disease_BL_THU") == "pending" and tt_vector("herb_TD001") == "pending"
    assert "disease_BL_THU" not in [x["id"] for x in vector_store.search("Bệnh thử", k=5, chi_verified=True)]
    # audit của thao tác chính (sửa thuốc) ghi bệnh bị hạ
    log = audit("TD001")[-1][3]
    assert log["ket_qua"] == "xong" and log["benh_bi_ha"] == r.json()["benh_bi_ha"]


def test_tu_choi_thuoc_da_duyet_ha_benh(client, benh_va_thuoc_da_duyet, bs):
    pb_benh = pb("benh", "BL_THU")
    r = duyet(client, bs, "thuoc", "TD001", "rejected", ghi_chu="sai trang")
    assert r.status_code == 200
    assert [x["id"] for x in r.json()["benh_bi_ha"]] == ["BL_THU"]
    assert tt("thuoc", "TD001") == "rejected" and tt("benh", "BL_THU") == "pending"
    assert pb("benh", "BL_THU") == pb_benh + 1
    assert tt_vector("disease_BL_THU") == "pending"
    assert audit("TD001")[-1][3]["benh_bi_ha"][0]["phien_ban_moi"] == pb_benh + 1


def test_duyet_lai_thuoc_khong_tu_duyet_benh(client, benh_va_thuoc_da_duyet, bs):
    assert sua(client, bs, "thuoc", "TD001", {"lieu_luong": "5g"}).status_code == 200
    r = duyet(client, bs, "thuoc", "TD001")
    assert r.status_code == 200 and r.json()["benh_bi_ha"] == []
    assert tt("thuoc", "TD001") == "verified" and tt("benh", "BL_THU") == "pending"
    # thầy thuốc duyệt bệnh riêng; ghi chú "về chờ duyệt" cũ được bỏ
    assert duyet(client, bs, "benh", "BL_THU").status_code == 200
    benh = du_lieu.lay_ban_ghi("benh", "BL_THU")
    assert benh["verification_status"] == "verified" and "ly_do_ve_cho_duyet" not in benh


def test_benh_pending_hoac_rejected_khong_bi_tang_phien_ban(client, kho_co_vector, bs):
    assert duyet(client, bs, "thuoc", "TD001").status_code == 200
    # bệnh đang pending
    pb_benh = pb("benh", "BL_THU")
    r = sua(client, bs, "thuoc", "TD001", {"lieu_luong": "5g"})
    assert r.json()["benh_bi_ha"] == []
    assert tt("benh", "BL_THU") == "pending" and pb("benh", "BL_THU") == pb_benh
    # bệnh đã bị từ chối
    assert duyet(client, bs, "thuoc", "TD001").status_code == 200
    assert duyet(client, bs, "benh", "BL_THU", "rejected", ghi_chu="thiếu").status_code == 200
    pb_benh = pb("benh", "BL_THU")
    r = duyet(client, bs, "thuoc", "TD001", "rejected", ghi_chu="sai")
    assert r.json()["benh_bi_ha"] == []
    assert tt("benh", "BL_THU") == "rejected" and pb("benh", "BL_THU") == pb_benh


def test_xung_dot_phien_ban_khong_ha_benh(client, benh_va_thuoc_da_duyet, bs):
    pb_benh = pb("benh", "BL_THU")
    r = client.put("/api/admin/sua/thuoc/TD001",
                   json={"thay_doi": {"lieu_luong": "5g"}, "phien_ban_du_kien": 99}, headers=bs)
    assert r.status_code == 409
    assert tt("benh", "BL_THU") == "verified" and pb("benh", "BL_THU") == pb_benh


def test_ghi_benh_truoc_loi_giua_chung_thi_chi_thua_an_toan(benh_va_thuoc_da_duyet, monkeypatch):
    """JSON bệnh ghi trước JSON thuốc: lỗi khi ghi thuốc thì bệnh đã về pending (an toàn),
    không bao giờ có cảnh thuốc đã đổi mà bệnh vẫn verified."""
    goc = du_lieu._ghi_nguyen_tu

    def ghi(loai, du_lieu_goc):
        if loai == "thuoc":
            raise OSError("ổ đĩa đầy")
        return goc(loai, du_lieu_goc)
    monkeypatch.setattr(du_lieu, "_ghi_nguyen_tu", ghi)
    with pytest.raises(OSError):
        du_lieu.sua_noi_dung("thuoc", "TD001", {"lieu_luong": "5g"})
    assert tt("benh", "BL_THU") == "pending"
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["lieu_luong"] != "5g"


# ---------- Món ăn ----------

@pytest.fixture
def mon_noi_benh(client, benh_va_thuoc_da_duyet, bs):
    """TA001 (Rau má) nối với BL_THU trong bản sao tạm; duyệt TA001 và TA002 (Gừng)."""
    du_lieu.sua_noi_dung("mon_an", "TA001", {"nen_an_cho_benh_id": ["BL_THU"]})
    du_lieu.sua_noi_dung("mon_an", "TA002", {"nen_an_cho_benh_id": []})
    assert duyet(client, bs, "mon_an", "TA001").status_code == 200
    assert duyet(client, bs, "mon_an", "TA002").status_code == 200
    assert tt("benh", "BL_THU") == "verified"
    assert "Rau má" in vector_store.lay_chunk("disease_BL_THU")["text"]
    return pb("benh", "BL_THU")


def benh_giu_nguyen(pb_benh):
    """Bệnh vẫn verified, cùng phiên bản, không có lý do về chờ duyệt; vector bệnh vẫn verified."""
    b = du_lieu.lay_ban_ghi("benh", "BL_THU")
    assert b["verification_status"] == "verified" and pb("benh", "BL_THU") == pb_benh
    assert "ly_do_ve_cho_duyet" not in b
    assert tt_vector("disease_BL_THU") == "verified"


def test_sua_mon_an_da_duyet_khong_ha_benh(client, mon_noi_benh, bs):
    r = sua(client, bs, "mon_an", "TA001", {"ghi_chu": "Ghi chú mới"})
    assert r.status_code == 200 and r.json()["benh_bi_ha"] == []
    assert audit("TA001")[-1][3]["benh_bi_ha"] == []
    assert tt("mon_an", "TA001") == "pending"
    benh_giu_nguyen(mon_noi_benh)
    # món vừa về pending tự rời đoạn văn bệnh (không rò nội dung chưa duyệt)
    assert "Rau má" not in vector_store.lay_chunk("disease_BL_THU")["text"]


def test_sua_mon_an_bo_lien_ket_cu_khong_ha_benh(client, mon_noi_benh, bs):
    r = sua(client, bs, "mon_an", "TA001", {"nen_an_cho_benh_id": ["BL002"]})
    assert r.status_code == 200 and r.json()["benh_bi_ha"] == []
    benh_giu_nguyen(mon_noi_benh)
    assert "Rau má" not in vector_store.lay_chunk("disease_BL_THU")["text"]


def test_sua_mon_an_them_lien_ket_moi_khong_ha_benh(client, mon_noi_benh, bs):
    """TA002 (đã duyệt, chưa nối bệnh) thêm BL_THU vào nên kiêng: bệnh không đổi,
    và món đang chờ duyệt chưa vào đoạn văn bệnh."""
    r = sua(client, bs, "mon_an", "TA002", {"nen_kieng_cho_benh_id": ["BL_THU"]})
    assert r.status_code == 200 and r.json()["benh_bi_ha"] == []
    benh_giu_nguyen(mon_noi_benh)
    assert "Gừng" not in vector_store.lay_chunk("disease_BL_THU")["text"]


def test_tu_choi_mon_an_da_duyet_khong_ha_benh(client, mon_noi_benh, bs):
    r = duyet(client, bs, "mon_an", "TA001", "rejected", ghi_chu="sai")
    assert r.status_code == 200 and r.json()["benh_bi_ha"] == []
    assert tt("mon_an", "TA001") == "rejected"
    benh_giu_nguyen(mon_noi_benh)
    assert "Rau má" not in vector_store.lay_chunk("disease_BL_THU")["text"]


def test_duyet_lai_mon_an_thi_tro_lai_doan_van_benh(client, mon_noi_benh, bs):
    assert sua(client, bs, "mon_an", "TA001", {"ghi_chu": "x"}).status_code == 200
    assert duyet(client, bs, "mon_an", "TA001").status_code == 200
    benh_giu_nguyen(mon_noi_benh)
    assert "Rau má" in vector_store.lay_chunk("disease_BL_THU")["text"]


def test_benh_se_bi_ha_mon_an_luon_rong(mon_noi_benh):
    truoc = du_lieu.lay_ban_ghi("mon_an", "TA001")
    assert du_lieu.benh_se_bi_ha("mon_an", "TA001", truoc, "pending") == []
    assert du_lieu.benh_se_bi_ha("mon_an", "TA001", truoc, "rejected") == []
