"""Task 21A: mở rộng schema thuốc + loại kiến thức nền (kien_thuc).

Bản ghi thử chỉ thêm vào bản sao dữ liệu tạm (fixture kho), không đụng data/ thật.
"""
import json

import pytest

from backend import du_lieu, ingest, vector_store
from tests.tro_giup import pb

THUOC_DU_TRUONG = {
    "id": "TD_THU", "ten": "Vị thử", "ten_khac": ["Tên khác thử"],
    "ten_khoa_hoc": "Planta exemplaris", "ten_han_viet": "Vị Thử",
    "nhom": "Thuốc giải biểu", "bo_phan_dung": "Lá", "tinh": "Mát",
    "vi": "Cay", "quy_kinh": ["Phế", "Can"], "tac_dung": "Tác dụng thử",
    "chu_tri": "Chủ trị thử", "cach_dung": "Sắc uống", "lieu_luong": "4-8g",
    "che_bien": "Phơi khô", "luu_y": "Lưu ý thử",
    "nguon_sach": "Sách thử", "trang": 166, "trang_den": 167,
    "verification_status": "pending", "phien_ban": 1,
}

KIEN_THUC_THU = {
    "id": "KT_THU", "ten": "Bát cương thử", "chuong": "Chương IV",
    "noi_dung": "Nội dung kiến thức nền thử về bát cương.",
    "tu_khoa": ["bát cương"], "lien_ket_thuoc_id": ["TD_THU"],
    "nguon_sach": "Sách thử", "trang": 95, "trang_den": 96,
    "verification_status": "pending", "phien_ban": 1,
}


def _them(kho, ten_file, khoa_boc, ban_ghi):
    p = kho / ten_file
    goc = json.load(open(p, encoding="utf-8"))
    goc[khoa_boc]["records"].append(dict(ban_ghi))
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


@pytest.fixture
def kho_21a(kho):
    _them(kho, "thao_duoc.json", "herb_database", THUOC_DU_TRUONG)
    _them(kho, "kien_thuc.json", "knowledge_database", KIEN_THUC_THU)
    return kho


def test_thuoc_du_truong_moi_duyet_va_sua_duoc(kho_21a):
    # Đoạn vector chứa các trường mới
    vid, text, meta = ingest.tao_chunk("thuoc", du_lieu.lay_ban_ghi("thuoc", "TD_THU"))
    assert vid == "herb_TD_THU" and meta["type"] == "herb"
    for chu in ("Tên khác thử", "Thuốc giải biểu", "Bộ phận dùng: Lá", "Tính: Mát",
                "Vị: Cay", "Quy kinh: Phế, Can", "Chủ trị: Chủ trị thử", "Chế biến: Phơi khô"):
        assert chu in text

    # Duyệt được (đủ tên + nguồn + trang, trang_den >= trang)
    _, sau, _ = du_lieu.cap_nhat_trang_thai("thuoc", "TD_THU", "verified",
                                            phien_ban_du_kien=pb("thuoc", "TD_THU"))
    assert sau["verification_status"] == "verified"

    # Sửa trường mới được, sửa xong quay về pending
    _, sau, _ = du_lieu.sua_noi_dung("thuoc", "TD_THU",
                                     {"tinh": "Ấm", "quy_kinh": ["Tỳ"], "trang_den": 168},
                                     phien_ban_du_kien=pb("thuoc", "TD_THU"))
    assert sau["tinh"] == "Ấm" and sau["quy_kinh"] == ["Tỳ"] and sau["trang_den"] == 168
    assert sau["verification_status"] == "pending"


def test_trang_den_nho_hon_trang_thi_khong_duyet(kho_21a):
    du_lieu.sua_noi_dung("thuoc", "TD_THU", {"trang_den": 100},
                         phien_ban_du_kien=pb("thuoc", "TD_THU"))
    with pytest.raises(du_lieu.LoiDuLieu, match="Trang kết thúc"):
        du_lieu.cap_nhat_trang_thai("thuoc", "TD_THU", "verified",
                                    phien_ban_du_kien=pb("thuoc", "TD_THU"))


def test_kien_thuc_pending_khong_tra_loi_verified_thi_tra_duoc(kho_21a):
    ingest.ingest_all()
    # Chưa duyệt: tìm chỉ lấy verified thì không thấy kiến thức nền
    assert all(r["id"] != "knowledge_KT_THU"
               for r in vector_store.search("bát cương", k=10, chi_verified=True))
    chunk = vector_store.lay_chunk("knowledge_KT_THU")
    assert chunk["metadata"]["type"] == "knowledge"
    assert chunk["metadata"]["verification_status"] == "pending"
    assert "bát cương" in chunk["text"]

    # Bác sĩ duyệt -> đồng bộ vector -> tra được
    du_lieu.cap_nhat_trang_thai("kien_thuc", "KT_THU", "verified",
                                phien_ban_du_kien=pb("kien_thuc", "KT_THU"))
    ingest.dong_bo("kien_thuc", "KT_THU")
    ket_qua = vector_store.search("bát cương", k=10, chi_verified=True)
    assert any(r["id"] == "knowledge_KT_THU" for r in ket_qua)

    # Sửa nội dung kiến thức nền được, quay về pending
    _, sau, _ = du_lieu.sua_noi_dung("kien_thuc", "KT_THU", {"tu_khoa": ["bát cương", "âm dương"]},
                                     phien_ban_du_kien=pb("kien_thuc", "KT_THU"))
    assert sau["tu_khoa"] == ["bát cương", "âm dương"]
    assert sau["verification_status"] == "pending"


def test_du_lieu_mau_khong_doi_trang_thai(kho):
    # kien_thuc mẫu rỗng; ingest toàn bộ 21 chunk (2 bệnh + 14 thuốc + 5 món)
    assert du_lieu.lay_danh_sach("kien_thuc") == []
    assert ingest.ingest_all() == 21
    for loai in ("benh", "thuoc", "mon_an"):
        assert all(du_lieu.trang_thai(r) == "pending" for r in du_lieu.lay_danh_sach(loai))
