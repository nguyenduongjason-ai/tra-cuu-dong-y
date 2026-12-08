"""Task 19B: kho dữ liệu JSON (nguồn gốc) và đồng bộ vector.

Mọi test chạy trên BẢN SAO dữ liệu trong thư mục tạm; data/ thật không bị đổi.
"""
import glob
import hashlib
import json
import os
import shutil
import threading

import pytest

from backend import du_lieu, ingest, vector_store
from backend.du_lieu import KhongTimThay, LoiDuLieu

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_THAT = os.path.join(ROOT, "data")


def _bam_data_that():
    return {f: hashlib.sha256(open(f, "rb").read()).hexdigest()
            for f in sorted(glob.glob(os.path.join(DATA_THAT, "*.json")))}


BAM_TRUOC = _bam_data_that()


@pytest.fixture
def kho(tmp_path, monkeypatch):
    thu_muc = tmp_path / "data"
    thu_muc.mkdir()
    for f in ("benh_ly.json", "thao_duoc.json", "thuc_an.json"):
        shutil.copy(os.path.join(DATA_THAT, f), thu_muc / f)
    monkeypatch.setenv("DONG_Y_DATA_DIR", str(thu_muc))
    monkeypatch.setenv("DONG_Y_VECTOR_DIR", str(tmp_path / "vec"))
    vector_store.dat_lai_ket_noi()
    yield thu_muc
    vector_store.dat_lai_ket_noi()


def doc(thu_muc, ten):
    return json.load(open(thu_muc / ten, encoding="utf-8"))


# ---------- Đọc ----------

def test_doc_du_lieu_va_id_mon_an(kho):
    assert [b["id"] for b in du_lieu.lay_danh_sach("benh")] == ["BL001", "BL002"]
    assert [t["id"] for t in du_lieu.lay_danh_sach("thuoc")] == ["TD001", "TD002"]
    assert [m["id"] for m in du_lieu.lay_danh_sach("mon_an")] == ["TA001", "TA002", "TA003", "TA004", "TA005"]
    assert du_lieu.lay_ban_ghi("mon_an", "TA003")["ten"] == "Lê"
    with pytest.raises(KhongTimThay):
        du_lieu.lay_ban_ghi("benh", "KHONG_CO")
    with pytest.raises(KhongTimThay):
        du_lieu.lay_danh_sach("loai_la")


def test_ban_sao_khong_anh_huong_file(kho):
    ds = du_lieu.lay_danh_sach("benh")
    ds[0]["ten"] = "đã đổi trong bộ nhớ"
    assert du_lieu.lay_ban_ghi("benh", "BL001")["ten"] == "Mất ngủ"


def test_ds_cho_duyet(kho):
    ds = du_lieu.ds_cho_duyet()
    assert len(ds) == 9  # 2 bệnh + 2 thuốc + 5 món (món thiếu trạng thái = pending)
    assert {d["loai"] for d in ds} == {"benh", "thuoc", "mon_an"}
    du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "verified")
    du_lieu.cap_nhat_trang_thai("thuoc", "TD002", "rejected")
    assert len(du_lieu.ds_cho_duyet()) == 7


def test_trung_id_bi_bao_loi(kho):
    goc = doc(kho, "thao_duoc.json")
    goc["herb_database"]["records"][1]["id"] = "TD001"
    json.dump(goc, open(kho / "thao_duoc.json", "w", encoding="utf-8"), ensure_ascii=False)
    with pytest.raises(LoiDuLieu):
        du_lieu.lay_danh_sach("thuoc")


# ---------- Đổi trạng thái ----------

def test_duyet_thuoc_ghi_file_giu_cau_truc(kho):
    truoc, sau = du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "verified", nguoi_duyet_id=7, ghi_chu="đúng sách")
    assert truoc["verification_status"] == "pending" and sau["verification_status"] == "verified"
    goc = doc(kho, "thao_duoc.json")
    assert list(goc) == ["herb_database"]
    r = goc["herb_database"]["records"]
    assert r[0]["verification_status"] == "verified"
    assert r[0]["nguoi_duyet_id"] == 7 and r[0]["ghi_chu_duyet"] == "đúng sách" and r[0]["thoi_diem_duyet"]
    assert r[1]["verification_status"] == "pending"  # bản ghi khác không đổi
    assert r[0]["lieu_luong"] == "3-10g mỗi ngày"


def test_khong_duyet_benh_tro_toi_bai_thuoc_chua_co(kho):
    with pytest.raises(LoiDuLieu) as e:
        du_lieu.cap_nhat_trang_thai("benh", "BL001", "verified")
    assert "BT001" in str(e.value)
    assert du_lieu.lay_ban_ghi("benh", "BL001")["verification_status"] == "pending"
    # Từ chối thì vẫn được
    du_lieu.cap_nhat_trang_thai("benh", "BL001", "rejected", ghi_chu="thiếu bài thuốc")
    assert du_lieu.lay_ban_ghi("benh", "BL001")["verification_status"] == "rejected"


def test_trang_thai_sai(kho):
    with pytest.raises(LoiDuLieu):
        du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "da_duyet")
    with pytest.raises(KhongTimThay):
        du_lieu.cap_nhat_trang_thai("thuoc", "TD999", "verified")


# ---------- Sửa nội dung ----------

def test_sua_khong_duoc_doi_id_va_trang_thai(kho):
    for cam in ({"id": "TD999"}, {"verification_status": "verified"}, {"nguoi_duyet_id": 1}, {"truong_la": "x"}):
        with pytest.raises(LoiDuLieu):
            du_lieu.sua_noi_dung("thuoc", "TD001", cam)
    assert du_lieu.lay_ban_ghi("thuoc", "TD001")["id"] == "TD001"


def test_sua_kiem_tra_kieu(kho):
    for sai in ({"trang": "mười"}, {"trang": -1}, {"trang": True}, {"lieu_luong": 5},
                {"ten": ""}, {"ten": "x" * 6000}):
        with pytest.raises(LoiDuLieu):
            du_lieu.sua_noi_dung("thuoc", "TD001", sai)
    with pytest.raises(LoiDuLieu):
        du_lieu.sua_noi_dung("benh", "BL001", {"trieu_chung": "không phải danh sách"})
    with pytest.raises(LoiDuLieu):
        du_lieu.sua_noi_dung("benh", "BL001", {})


def test_sua_ban_da_duyet_quay_ve_pending(kho):
    du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "verified")
    truoc, sau = du_lieu.sua_noi_dung("thuoc", "TD001", {"lieu_luong": "5g mỗi ngày"}, nguoi_sua_id=3)
    assert truoc["verification_status"] == "verified"
    assert sau["verification_status"] == "pending"
    assert sau["lieu_luong"] == "5g mỗi ngày" and sau["nguoi_sua_id"] == 3


def test_ghi_mon_an_luu_id(kho):
    du_lieu.sua_noi_dung("mon_an", "TA002", {"ghi_chu": "Ấm bụng"})
    r = doc(kho, "thuc_an.json")["food_database"]["records"]
    assert [m["id"] for m in r] == ["TA001", "TA002", "TA003", "TA004", "TA005"]
    assert r[1]["ghi_chu"] == "Ấm bụng"


# ---------- Ghi nguyên tử + khoá ----------

def test_ghi_loi_giu_nguyen_file_cu(kho, monkeypatch):
    goc_bytes = (kho / "thao_duoc.json").read_bytes()

    def hong(*a, **k):
        raise OSError("ổ đĩa đầy")
    monkeypatch.setattr(du_lieu.json, "dump", hong)
    with pytest.raises(OSError):
        du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "verified")
    assert (kho / "thao_duoc.json").read_bytes() == goc_bytes
    assert not list(kho.glob(".tam_*"))


def test_ghi_dong_thoi_khong_mat_thay_doi(kho):
    def sua(i):
        du_lieu.sua_noi_dung("mon_an", f"TA00{i}", {"ghi_chu": f"ghi chú {i}"})
    ts = [threading.Thread(target=sua, args=(i,)) for i in range(1, 6) for _ in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    r = doc(kho, "thuc_an.json")["food_database"]["records"]
    assert [m["ghi_chu"] for m in r] == [f"ghi chú {i}" for i in range(1, 6)]


# ---------- Đồng bộ vector ----------

def test_ingest_all_chay_lai_khong_nhan_doi(kho):
    assert ingest.ingest_all() == 9
    vector_store.add_chunk("food_0", "chunk cũ", {"verification_status": "pending", "nguon_sach": ""},
                           embeddings=[0.0] * 16)
    assert ingest.ingest_all() == 9
    ids = vector_store.tat_ca_id()
    assert len(ids) == 9 and "food_0" not in ids
    assert "food_TA003" in ids


def test_dong_bo_thuoc_cap_nhat_benh_lien_quan(kho):
    du_lieu.sua_noi_dung("benh", "BL001", {"bai_thuoc_id": ["TD001"]})
    ingest.ingest_all()
    # Thuốc còn pending: đoạn văn bệnh không có liều lượng
    assert "3-10g" not in vector_store.lay_chunk("disease_BL001")["text"]

    du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "verified")
    da_ghi = ingest.dong_bo("thuoc", "TD001")
    assert da_ghi == ["herb_TD001", "disease_BL001"]
    assert vector_store.lay_chunk("herb_TD001")["metadata"]["verification_status"] == "verified"
    assert "3-10g" in vector_store.lay_chunk("disease_BL001")["text"]

    # Sửa thuốc -> quay về pending -> liều lượng rút khỏi đoạn văn bệnh
    truoc, _ = du_lieu.sua_noi_dung("thuoc", "TD001", {"lieu_luong": "99g"})
    ingest.dong_bo("thuoc", "TD001", ban_truoc=truoc)
    chunk_benh = vector_store.lay_chunk("disease_BL001")["text"]
    assert "3-10g" not in chunk_benh and "99g" not in chunk_benh
    assert vector_store.lay_chunk("herb_TD001")["metadata"]["verification_status"] == "pending"


def test_dong_bo_mon_an_ca_benh_cu_va_moi(kho):
    du_lieu.cap_nhat_trang_thai("mon_an", "TA003", "verified")  # Lê -> nên ăn cho BL001
    ingest.ingest_all()
    assert "Lê" in vector_store.lay_chunk("disease_BL001")["text"]

    truoc, _ = du_lieu.sua_noi_dung("mon_an", "TA003", {"nen_an_cho_benh_id": ["BL002"]})
    da_ghi = ingest.dong_bo("mon_an", "TA003", ban_truoc=truoc)
    assert set(da_ghi) == {"food_TA003", "disease_BL001", "disease_BL002"}
    assert "Lê" not in vector_store.lay_chunk("disease_BL001")["text"]


def test_search_chi_tra_ban_da_duyet(kho):
    ingest.ingest_all()
    assert vector_store.search("bạc hà", k=5) == []  # chưa có gì verified
    du_lieu.cap_nhat_trang_thai("thuoc", "TD001", "verified")
    ingest.dong_bo("thuoc", "TD001")
    kq = vector_store.search("bạc hà", k=5)
    assert [r["id"] for r in kq] == ["herb_TD001"]


def test_data_that_khong_bi_doi():
    assert _bam_data_that() == BAM_TRUOC
