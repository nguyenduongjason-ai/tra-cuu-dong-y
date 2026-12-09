"""Task 22A: cache câu trả lời.

Model và tìm sách được thay bằng hàm giả (không gọi Ollama thật); model giả ngủ
một chút để thấy lần hỏi thứ hai (lấy từ cache) nhanh hơn rõ rệt.
"""
import time
from datetime import datetime, timedelta

import pytest

from backend import ingest, queue_cache, rag
from backend.database import SessionLocal
from backend.models import AnswerCache
from tests.test_19c import client, kho_co_vector, tai_khoan  # noqa: F401
from tests.tro_giup import pb

DOAN_SACH = [{"id": "BL001", "text": "Mất ngủ: dùng lá vông.", "distance": 0.5,
              "metadata": {"nguon_sach": "Sách thử", "trang": 12}}]
MODEL_CHAM = 1.0  # giây


def so_dong_cache() -> int:
    db = SessionLocal()
    try:
        return db.query(AnswerCache).count()
    finally:
        db.close()


@pytest.fixture(autouse=True)
def cache_sach():
    queue_cache.xoa_cache()
    yield
    queue_cache.xoa_cache()


@pytest.fixture
def model_gia(monkeypatch):
    """Tìm sách giả + model giả đếm số lần gọi."""
    goi = []
    monkeypatch.setattr(rag, "search", lambda q, k=5, chi_verified=True: DOAN_SACH)

    def chat(prompt):
        goi.append(prompt)
        time.sleep(MODEL_CHAM)
        return "Theo sách, mất ngủ dùng lá vông."
    monkeypatch.setattr(rag, "chat_ollama", chat)
    return goi


def hoi(client, cau, che_do="nguoi_dan"):
    """Hỏi rồi chờ kết quả (câu chưa có trong cache phải qua hàng đợi, Task 22B)."""
    r = client.post("/api/ask", json={"cau_hoi": cau, "che_do": che_do})
    assert r.status_code == 200, r.text
    kq = r.json()
    het_gio = time.monotonic() + 15
    while kq["trang_thai"] in ("dang_cho", "dang_xu_ly"):
        assert time.monotonic() < het_gio, "chờ quá lâu"
        time.sleep(0.02)
        r = client.get(f"/api/ask/{kq['ma_yeu_cau']}")
        assert r.status_code == 200, r.text
        kq = r.json()
    return kq


# ---------- Khoá cache ----------

def test_chuan_hoa_giu_dau_tieng_viet():
    assert queue_cache.chuan_hoa_cau_hoi("  Mất   NGỦ?! ") == "mất ngủ"
    assert queue_cache.chuan_hoa_cau_hoi("mất ngủ") == queue_cache.chuan_hoa_cau_hoi("Mất ngủ.")
    # "bà" và "ba" là hai chữ khác nhau: không dùng chung câu trả lời
    assert queue_cache.tao_khoa("bà bị ho", "nguoi_dan") != queue_cache.tao_khoa("ba bị ho", "nguoi_dan")


def test_khoa_gom_che_do():
    assert queue_cache.tao_khoa("mất ngủ", "nguoi_dan") != queue_cache.tao_khoa("mất ngủ", "nguoi_lon_tuoi")
    # chế độ lạ được trả lời như người dân, nên dùng chung khoá (không phình cache)
    assert queue_cache.tao_khoa("mất ngủ", "che_do_la") == queue_cache.tao_khoa("mất ngủ", "nguoi_dan")


# ---------- Qua API ----------

def test_hoi_lai_lay_tu_cache_nhanh_hon(client, model_gia):
    t0 = time.perf_counter()
    lan1 = hoi(client, "Tôi bị mất ngủ")
    t1 = time.perf_counter() - t0
    t0 = time.perf_counter()
    lan2 = hoi(client, "tôi bị  mất ngủ?")
    t2 = time.perf_counter() - t0
    assert len(model_gia) == 1  # lần 2 không gọi model
    assert lan1["tu_cache"] is False and lan2["tu_cache"] is True
    assert lan2["cau_tra_loi"] == lan1["cau_tra_loi"] and lan2["nguon"] == lan1["nguon"]
    assert t1 >= MODEL_CHAM and t2 < 2 and t2 < t1 / 2


def test_hai_che_do_khong_dung_chung_cache(client, model_gia):
    a = hoi(client, "mất ngủ", "nguoi_dan")
    b = hoi(client, "mất ngủ", "hoc_lam_dong_y")
    assert len(model_gia) == 2 and a["tu_cache"] is False and b["tu_cache"] is False
    assert rag.DISCLAIMER in a["cau_tra_loi"]  # mỗi chế độ giữ đúng câu trả lời của nó


def test_cap_cuu_khong_doc_ghi_cache(client, model_gia):
    for _ in range(2):
        kq = hoi(client, "đau ngực khó thở")
        assert kq["canh_bao_cap_cuu"] is True and "115" in kq["cau_tra_loi"] and kq["tu_cache"] is False
    assert model_gia == [] and so_dong_cache() == 0


def test_khong_luu_cau_chua_tim_thay_hay_loi_model(client, monkeypatch):
    monkeypatch.setattr(rag, "search", lambda q, k=5, chi_verified=True: [])
    assert hoi(client, "giá vàng hôm nay")["can_hoi_them"] is True
    monkeypatch.setattr(rag, "search", lambda q, k=5, chi_verified=True: DOAN_SACH)

    def loi(prompt):
        raise ConnectionError("Ollama tắt")
    monkeypatch.setattr(rag, "chat_ollama", loi)
    assert "bận" in hoi(client, "mất ngủ")["cau_tra_loi"]
    assert so_dong_cache() == 0


def test_duyet_ban_ghi_thi_xoa_cache(client, kho_co_vector, model_gia):
    hoi(client, "mất ngủ")
    assert so_dong_cache() == 1
    bs = tai_khoan(client, "bac_si")[0]
    r = client.post("/api/admin/duyet/thuoc/TD001", headers=bs,
                    json={"trang_thai": "verified", "ghi_chu": "khớp sách", "phien_ban_du_kien": pb("thuoc", "TD001")})
    assert r.status_code == 200, r.text
    assert so_dong_cache() == 0
    assert hoi(client, "mất ngủ")["tu_cache"] is False and len(model_gia) == 2


def test_sua_ban_ghi_thi_xoa_cache(client, kho_co_vector, model_gia):
    hoi(client, "mất ngủ")
    bs = tai_khoan(client, "bac_si")[0]
    r = client.put("/api/admin/sua/thuoc/TD001", headers=bs,
                   json={"thay_doi": {"luu_y": "x"}, "ghi_chu": "sửa", "phien_ban_du_kien": pb("thuoc", "TD001")})
    assert r.status_code == 200, r.text
    assert so_dong_cache() == 0


def test_ingest_thi_xoa_cache(client, kho_co_vector, model_gia):
    hoi(client, "mất ngủ")
    ingest.ingest_all()
    assert so_dong_cache() == 0


# ---------- Chống giữ nội dung cũ ----------

def test_tra_loi_xong_sau_khi_du_lieu_doi_thi_khong_ghi():
    kq = rag.AskResponse(cau_tra_loi="cũ", nguon=["Tên sách: A"], can_hoi_them=False, canh_bao_cap_cuu=False)
    g = queue_cache.the_he()
    queue_cache.xoa_cache()  # dữ liệu đổi trong lúc đang trả lời
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", kq, g) is False
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is None


def test_xoa_cache_loi_thi_tat_cache(monkeypatch):
    kq = rag.AskResponse(cau_tra_loi="cũ", nguon=["Tên sách: A"], can_hoi_them=False, canh_bao_cap_cuu=False)
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", kq, queue_cache.the_he())

    class Hong:
        def query(self, *a):
            raise RuntimeError("CSDL bận")
        rollback = close = lambda self: None
    monkeypatch.setattr(queue_cache, "SessionLocal", Hong)
    queue_cache.xoa_cache()
    monkeypatch.undo()
    assert so_dong_cache() == 1  # dòng cũ còn đó...
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is None  # ...nhưng không được trả ra
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", kq, queue_cache.the_he()) is False
    queue_cache.xoa_cache()  # xoá được thì bật lại
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", kq, queue_cache.the_he())


def test_cache_het_han():
    kq = rag.AskResponse(cau_tra_loi="cũ", nguon=["Tên sách: A"], can_hoi_them=False, canh_bao_cap_cuu=False)
    queue_cache.ghi_cache("mất ngủ", "nguoi_dan", kq, queue_cache.the_he())
    db = SessionLocal()
    db.query(AnswerCache).update({"created_at": datetime.utcnow() - queue_cache.THOI_HAN_CACHE - timedelta(minutes=1)})
    db.commit()
    db.close()
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is None and so_dong_cache() == 0


def test_gioi_han_so_dong(monkeypatch):
    monkeypatch.setattr(queue_cache, "SO_DONG_TOI_DA", 3)
    kq = rag.AskResponse(cau_tra_loi="x", nguon=["Tên sách: A"], can_hoi_them=False, canh_bao_cap_cuu=False)
    for i in range(5):
        queue_cache.ghi_cache(f"câu {i}", "nguoi_dan", kq, queue_cache.the_he())
        time.sleep(0.01)
    assert so_dong_cache() == 3
    assert queue_cache.lay_cache("câu 4", "nguoi_dan") is not None
    assert queue_cache.lay_cache("câu 0", "nguoi_dan") is None


# ---------- Task 22D: khoá gắn với nội dung dữ liệu ----------

def _kq_co_nguon(can_hoi_them=False):
    return rag.AskResponse(cau_tra_loi="Theo sách.", nguon=["Tên sách: A"],
                           can_hoi_them=can_hoi_them, canh_bao_cap_cuu=False)


def _doi_du_lieu(kho):
    p = kho / "benh_ly.json"
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")


def test_doi_json_thi_khong_dung_cache_cu(kho):
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", _kq_co_nguon(), queue_cache.the_he())
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is not None
    _doi_du_lieu(kho)
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is None


def test_ghi_bang_khoa_cu_sau_khi_doi_json_thi_khong_doc_duoc(kho):
    khoa_cu = queue_cache.tao_khoa("mất ngủ", "nguoi_dan")  # tính trước khi trả lời
    _doi_du_lieu(kho)  # JSON đổi trong lúc model đang trả lời
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", _kq_co_nguon(),
                                 queue_cache.the_he(), khoa=khoa_cu)
    assert so_dong_cache() == 1  # ghi dưới khoá cũ...
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is None  # ...nên không đọc được


def test_ingest_tien_trinh_khac_xoa_cache_truc_tiep(kho):
    """Ingest ở tiến trình riêng xoá cache trong CSDL, thế hệ ở máy chủ không đổi.

    Câu trả lời tính từ dữ liệu cũ vẫn không được dùng lại nhờ dấu vân tay dữ liệu.
    """
    khoa_cu = queue_cache.tao_khoa("mất ngủ", "nguoi_dan")
    _doi_du_lieu(kho)
    db = SessionLocal()  # mô phỏng tiến trình khác: xoá thẳng, không qua xoa_cache()
    db.query(AnswerCache).delete(synchronize_session=False)
    db.commit()
    db.close()
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", _kq_co_nguon(),
                                 queue_cache.the_he(), khoa=khoa_cu)
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is None


def test_thieu_file_json_thi_khong_dung_cache(kho):
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", _kq_co_nguon(), queue_cache.the_he())
    (kho / "thuc_an.json").unlink()
    assert queue_cache.tao_khoa("mất ngủ", "nguoi_dan") is None
    assert queue_cache.lay_cache("mất ngủ", "nguoi_dan") is None
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", _kq_co_nguon(),
                                 queue_cache.the_he()) is False


def test_khong_luu_cau_can_hoi_them(kho):
    assert queue_cache.ghi_cache("mất ngủ", "nguoi_dan", _kq_co_nguon(can_hoi_them=True),
                                 queue_cache.the_he()) is False
    assert so_dong_cache() == 0
