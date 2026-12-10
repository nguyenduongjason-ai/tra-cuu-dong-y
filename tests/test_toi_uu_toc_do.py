"""Bước 4 tối ưu: tốc độ.

- Hỏi làm rõ chọn câu bằng từ khóa, không gọi model.
- Danh mục đọc JSON một lần, file đổi thì đọc lại.
- Gọi model xếp hàng một lượt; hàng đầy thì báo bận ngay.
"""
import json
import threading
import time

import pytest

from backend import du_lieu, ollama_client, rag


@pytest.mark.parametrize("cau, ma", [
    ("bài này ở trang nào", "1"),
    ("lá vông uống bao nhiêu", "2"),
    ("tôi bị đau lưng", "3"),
    ("tôi bị ho từ hôm qua", "4"),
    ("cây sả là gì", "5"),
    ("xin chào", "6"),
    ("bé bị sốt, bao lâu thì đỡ", "3"),
])
def test_hoi_lam_ro_theo_tu_khoa_khong_goi_model(monkeypatch, cau, ma):
    def khong_goi(*a, **k):
        raise AssertionError("không được gọi model để chọn câu làm rõ")
    monkeypatch.setattr(rag, "chat_ollama", khong_goi)
    assert rag.hoi_lam_ro(cau) == rag.CAU_HOI_LAM_RO[ma]


def test_doc_chi_doc_dung_lai_ban_da_doc(kho, monkeypatch):
    dem = {"n": 0}
    goc = du_lieu._doc_tho

    def dem_doc(loai):
        dem["n"] += 1
        return goc(loai)
    monkeypatch.setattr(du_lieu, "_doc_tho", dem_doc)
    a = du_lieu.doc_chi_doc("thuoc")
    b = du_lieu.doc_chi_doc("thuoc")
    assert a is b
    assert dem["n"] == 1


def test_doc_chi_doc_doc_lai_khi_file_doi(kho):
    truoc = du_lieu.doc_chi_doc("thuoc")
    id_ = truoc[0]["id"]
    du_lieu.cap_nhat_trang_thai("thuoc", id_, "rejected", nguoi_duyet_id=1, ghi_chu="thử",
                                phien_ban_du_kien=du_lieu.phien_ban(du_lieu.lay_ban_ghi("thuoc", id_)))
    sau = du_lieu.doc_chi_doc("thuoc")
    assert next(r for r in sau if r["id"] == id_)["verification_status"] == "rejected"


def test_id_trung_van_bi_bat(kho):
    p = kho / "thao_duoc.json"
    goc = json.load(open(p, encoding="utf-8"))
    ds = goc["herb_database"]["records"]
    ds.append(dict(ds[0]))
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    with pytest.raises(du_lieu.LoiDuLieu):
        du_lieu.lay_danh_sach("thuoc")


def test_goi_model_tung_luot_hang_day_bao_ban(monkeypatch):
    dang_chay, toi_da = [0], [0]
    khoa = threading.Lock()
    tha = threading.Event()

    def goi_cham(url, payload, timeout):
        with khoa:
            dang_chay[0] += 1
            toi_da[0] = max(toi_da[0], dang_chay[0])
        tha.wait(5)
        with khoa:
            dang_chay[0] -= 1
        return "ok"
    monkeypatch.setattr(ollama_client, "_goi", goi_cham)
    monkeypatch.setattr(ollama_client, "HANG_DOI_TOI_DA", 2)

    kq = []
    luong = [threading.Thread(target=lambda: kq.append(ollama_client.chat_ollama("x"))) for _ in range(3)]
    for t in luong:
        t.start()
    time.sleep(0.3)  # 1 người đang chạy, 2 người đang chờ: hàng đã đầy
    with pytest.raises(ollama_client.MayChuBan):
        ollama_client.chat_ollama("người thứ tư")
    tha.set()
    for t in luong:
        t.join(5)
    assert kq == ["ok", "ok", "ok"]
    assert toi_da[0] == 1


def test_cho_qua_lau_thi_bao_ban(monkeypatch):
    monkeypatch.setattr(ollama_client, "CHO_LUOT_TOI_DA", 0.1)
    assert ollama_client._luot.acquire(timeout=1)
    try:
        with pytest.raises(ollama_client.MayChuBan):
            ollama_client.chat_ollama("x")
    finally:
        ollama_client._luot.release()


@pytest.mark.parametrize("id_xau", [[], {}, None, ""])
def test_id_sai_kieu_bao_loi_du_lieu(kho, id_xau):
    p = kho / "thao_duoc.json"
    goc = json.load(open(p, encoding="utf-8"))
    goc["herb_database"]["records"][0]["id"] = id_xau
    json.dump(goc, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    with pytest.raises(du_lieu.LoiDuLieu):
        du_lieu.lay_danh_sach("thuoc")


def _embed_that():
    """Nạp backend/embed.py thật (conftest thay module này bằng hàm giả)."""
    import importlib.util
    from pathlib import Path
    duong = Path(__file__).resolve().parents[1] / "backend" / "embed.py"
    spec = importlib.util.spec_from_file_location("embed_that", duong)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_embed_dang_nap_thi_bao_chua_san_sang_ngay():
    m = _embed_that()
    assert m._khoa.acquire()  # giả như luồng nền đang nạp
    try:
        bat_dau = time.monotonic()
        with pytest.raises(m.ChuaSanSang):
            m.embed("mất ngủ")
        assert time.monotonic() - bat_dau < 1
    finally:
        m._khoa.release()


def test_embed_nap_loi_thi_gian_cach_lan_thu(monkeypatch):
    import sys
    import types
    m = _embed_that()
    dem = {"n": 0}

    def hong(*a, **k):
        dem["n"] += 1
        raise OSError("không tải được model")
    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=hong))
    with pytest.raises(OSError):
        m.embed("a")
    with pytest.raises(m.ChuaSanSang):
        m.embed("b")
    assert dem["n"] == 1
