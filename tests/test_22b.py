"""Task 22B: hàng đợi gọi model.

Model giả có thể bị "giữ lại" (threading.Event) để kiểm tra vị trí chờ, hàng đợi
đầy, gộp câu trùng. Mỗi test dùng một hàng đợi mới.
"""
import threading
import time

import pytest

from backend import queue_cache, rag
from tests.test_19c import client  # noqa: F401
from tests.test_22a import DOAN_SACH, cache_sach, hoi  # noqa: F401


class ModelGia:
    def __init__(self, cham=0.0):
        self.cham = cham
        self.mo = threading.Event()
        self.mo.set()
        self.khoa = threading.Lock()
        self.dang_chay = 0
        self.cao_nhat = 0
        self.da_hoi = []

    def __call__(self, prompt):
        with self.khoa:
            self.dang_chay += 1
            self.cao_nhat = max(self.cao_nhat, self.dang_chay)
            self.da_hoi.append(prompt)
        try:
            assert self.mo.wait(15), "model giả bị giữ quá lâu"
            time.sleep(self.cham)
            return "Theo sách: " + prompt.split("\n")[0]
        finally:
            with self.khoa:
                self.dang_chay -= 1


@pytest.fixture
def model(monkeypatch):
    m = ModelGia()
    monkeypatch.setattr(rag, "search", lambda q, k=5, chi_verified=True: DOAN_SACH)
    monkeypatch.setattr(rag, "chat_ollama", m)
    yield m
    m.mo.set()


_da_tao = []


@pytest.fixture(autouse=True)
def dung_hang_doi_cu():
    """Dừng hàng đợi của test này, để luồng cũ không chạy nốt câu tồn sang test sau."""
    yield
    while _da_tao:
        _da_tao.pop().dung()


def dung_hang_doi(monkeypatch, so_luong=1, suc_chua=50):
    hd = queue_cache.HangDoi(so_luong_xu_ly=so_luong, suc_chua=suc_chua)
    _da_tao.append(hd)
    monkeypatch.setattr(queue_cache, "hang_doi", hd)
    return hd


@pytest.fixture
def hd(monkeypatch):
    return dung_hang_doi(monkeypatch)


def gui(client, cau, che_do="nguoi_dan"):
    return client.post("/api/ask", json={"cau_hoi": cau, "che_do": che_do})


def cho_trang_thai(client, ma, trang_thai, giay=5):
    het = time.monotonic() + giay
    while time.monotonic() < het:
        kq = client.get(f"/api/ask/{ma}").json()
        if kq["trang_thai"] == trang_thai:
            return kq
        time.sleep(0.01)
    raise AssertionError(f"{ma} không tới trạng thái {trang_thai}")


def test_nam_cau_cung_luc_deu_co_ket_qua(client, model, hd):
    model.cham = 0.1
    kq, loi = {}, []

    def mot_nguoi(i):
        try:
            kq[i] = hoi(client, f"câu hỏi số {i}")
        except Exception as e:  # noqa: BLE001
            loi.append(e)
    luong = [threading.Thread(target=mot_nguoi, args=(i,)) for i in range(5)]
    for t in luong:
        t.start()
    for t in luong:
        t.join(30)
    assert loi == [] and len(kq) == 5
    assert all(k["trang_thai"] == "xong" and k["nguon"] for k in kq.values())
    assert len({k["cau_tra_loi"] for k in kq.values()}) == 5  # mỗi người đúng câu của mình
    assert model.cao_nhat == 1  # 1 luồng xử lý: không gọi model chồng nhau


def test_hai_luong_xu_ly_chay_song_song_toi_da_hai(client, model, monkeypatch):
    dung_hang_doi(monkeypatch, so_luong=2)
    model.cham = 0.2
    luong = [threading.Thread(target=hoi, args=(client, f"câu {i}")) for i in range(5)]
    for t in luong:
        t.start()
    for t in luong:
        t.join(30)
    assert model.cao_nhat == 2 and len(model.da_hoi) == 5


def test_vi_tri_va_thoi_gian_cho(client, model, hd):
    model.mo.clear()  # giữ câu đầu ở trạng thái đang xử lý
    dau = gui(client, "câu một").json()
    assert dau["trang_thai"] in ("dang_cho", "dang_xu_ly") and dau["cau_tra_loi"] == ""
    cho_trang_thai(client, dau["ma_yeu_cau"], "dang_xu_ly")
    hai = gui(client, "câu hai").json()
    ba = gui(client, "câu ba").json()
    assert (hai["trang_thai"], hai["vi_tri"]) == ("dang_cho", 1)
    assert (ba["trang_thai"], ba["vi_tri"]) == ("dang_cho", 2)
    assert 0 < hai["thoi_gian_cho_uoc_tinh_giay"] < ba["thoi_gian_cho_uoc_tinh_giay"]
    assert client.get(f"/api/ask/{dau['ma_yeu_cau']}").json()["vi_tri"] == 0
    model.mo.set()
    kq = cho_trang_thai(client, ba["ma_yeu_cau"], "xong")
    assert "câu ba" in kq["cau_tra_loi"] and kq["vi_tri"] is None


def test_hang_doi_day_tra_503(client, model, monkeypatch):
    dung_hang_doi(monkeypatch, suc_chua=2)
    model.mo.clear()
    ma = gui(client, "câu 0").json()["ma_yeu_cau"]
    cho_trang_thai(client, ma, "dang_xu_ly")  # câu 0 đang chạy, không tính là chờ
    assert gui(client, "câu 1").status_code == 200
    assert gui(client, "câu 2").status_code == 200
    r = gui(client, "câu 3")
    assert r.status_code == 503 and "quá nhiều người" in r.json()["detail"]
    assert r.headers.get("retry-after") == "30"  # Task 22D
    # cấp cứu vẫn trả ngay dù hàng đợi đầy
    cc = gui(client, "đau ngực khó thở")
    assert cc.status_code == 200 and cc.json()["canh_bao_cap_cuu"] is True and "115" in cc.json()["cau_tra_loi"]
    model.mo.set()


def test_cau_trung_dung_chung_mot_yeu_cau(client, model, hd):
    model.mo.clear()
    a = gui(client, "Mất ngủ?").json()
    b = gui(client, "mất  ngủ").json()
    c = gui(client, "mất ngủ", "nguoi_lon_tuoi").json()  # khác chế độ: yêu cầu riêng
    assert a["ma_yeu_cau"] == b["ma_yeu_cau"] != c["ma_yeu_cau"]
    model.mo.set()
    cho_trang_thai(client, c["ma_yeu_cau"], "xong")
    assert len(model.da_hoi) == 2


def test_cap_cuu_khong_vao_hang_doi(client, model, hd):
    kq = gui(client, "con tôi bị co giật").json()
    assert kq["trang_thai"] == "xong" and kq["canh_bao_cap_cuu"] is True and kq["ma_yeu_cau"] is None
    assert model.da_hoi == []


def test_cau_loi_khong_lam_chet_luong_xu_ly(client, model, hd, monkeypatch):
    """Lỗi ngoài model (vd. kho vector hỏng) -> trạng thái "loi", luồng vẫn chạy tiếp.
    (Lỗi gọi Ollama thì ask_rag đã tự trả "Máy chủ đang bận".)"""
    def tim(q, k=5, chi_verified=True):
        if "gây lỗi" in q:
            raise RuntimeError("kho vector hỏng")
        return DOAN_SACH
    monkeypatch.setattr(rag, "search", tim)
    loi = hoi(client, "gây lỗi giúp tôi")
    assert loi["trang_thai"] == "loi" and "hỏi lại" in loi["cau_tra_loi"]
    ok = hoi(client, "mất ngủ")
    assert ok["trang_thai"] == "xong" and ok["nguon"]


def test_ma_la_hoac_het_han_tra_404(client, model, hd, monkeypatch):
    assert client.get("/api/ask/khong-co-ma-nay").status_code == 404
    kq = hoi(client, "mất ngủ")
    monkeypatch.setattr(queue_cache, "GIU_KET_QUA", 0)
    time.sleep(0.01)
    assert client.get(f"/api/ask/{kq['ma_yeu_cau']}").status_code == 404


@pytest.mark.parametrize("cau", ["", "   ", "a" * 1001])
def test_cau_hoi_rong_hoac_qua_dai_400(client, hd, cau):
    assert gui(client, cau).status_code == 400


def test_tra_loi_xong_duoc_luu_cache(client, model, hd):
    hoi(client, "mất ngủ")
    lan2 = gui(client, "mất ngủ").json()
    assert lan2["trang_thai"] == "xong" and lan2["tu_cache"] is True and len(model.da_hoi) == 1


def test_job_xong_hoac_loi_khong_giu_cau_hoi_goc(client, model, hd, monkeypatch):
    kq = hoi(client, "mất ngủ")
    assert hd._yc[kq["ma_yeu_cau"]]["cau_hoi"] == ""

    def tim(q, k=5, chi_verified=True):
        raise RuntimeError("kho vector hỏng")
    monkeypatch.setattr(rag, "search", tim)
    loi = hoi(client, "câu gây lỗi")
    assert loi["trang_thai"] == "loi"
    assert hd._yc[loi["ma_yeu_cau"]]["cau_hoi"] == ""
