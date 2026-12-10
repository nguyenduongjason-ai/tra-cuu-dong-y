"""Task 19.0: chặn dữ liệu chưa duyệt, giới hạn STT, disclaimer."""
import io

import pytest
from fastapi.testclient import TestClient

from backend import app as app_module
from backend import rag
from backend.ingest import chunk_benh, da_duyet


# ---------- 1. Bệnh đã duyệt + thuốc chưa duyệt ----------

def test_da_duyet_mac_dinh_la_pending():
    assert da_duyet({"verification_status": "verified"})
    assert not da_duyet({"verification_status": "pending"})
    assert not da_duyet({})  # thiếu trường = chưa duyệt
    assert not da_duyet(None)


def test_chunk_benh_khong_chua_thuoc_chua_duyet():
    benh = {"id": "BL900", "ten": "Bệnh thử", "trieu_chung": ["a"], "mo_ta": "m",
            "bai_thuoc_id": ["TD_OK", "TD_CHO"], "verification_status": "verified"}
    thuoc = {
        "TD_OK": {"id": "TD_OK", "ten": "Thuốc đã duyệt", "lieu_luong": "LIEU-DUYET-5g",
                  "verification_status": "verified"},
        "TD_CHO": {"id": "TD_CHO", "ten": "Thuốc chờ duyệt", "lieu_luong": "LIEU-CHO-99g",
                   "verification_status": "pending"},
    }
    mon = [
        {"id": "TA1", "ten": "Món đã duyệt", "nen_an_cho_benh_id": ["BL900"],
         "verification_status": "verified"},
        {"id": "TA2", "ten": "Món chờ duyệt", "nen_an_cho_benh_id": ["BL900"],
         "verification_status": "pending"},
        {"id": "TA3", "ten": "Món thiếu trạng thái", "nen_kieng_cho_benh_id": ["BL900"]},
    ]
    chunk = chunk_benh(benh, thuoc, mon)
    assert "LIEU-DUYET-5g" in chunk
    assert "Món đã duyệt" in chunk
    assert "LIEU-CHO-99g" not in chunk
    assert "Thuốc chờ duyệt" not in chunk
    assert "Món chờ duyệt" not in chunk
    assert "Món thiếu trạng thái" not in chunk
    assert "TD_CHO" not in chunk


# ---------- 2. STT: file quá lớn bị 413 ----------

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # thư mục uploads/ tạo trong thư mục tạm
    monkeypatch.setattr(app_module, "STT_MAX_BYTES", 1024)  # giới hạn nhỏ để test nhanh
    monkeypatch.setattr(app_module, "speech_to_text", lambda path: "xin chào")
    return TestClient(app_module.app)


def test_stt_vuot_gioi_han_bi_413(client, tmp_path):
    du_lieu = b"x" * (1024 + 1)
    r = client.post("/api/stt", files={"file": ("a.webm", io.BytesIO(du_lieu), "audio/webm")})
    assert r.status_code == 413
    # Không để lại file tạm
    uploads = tmp_path / "uploads"
    assert not uploads.exists() or not any(uploads.iterdir())


def test_stt_content_length_qua_lon_bi_413_som(client):
    # Header khai báo quá lớn -> từ chối trước khi đọc file
    r = client.post("/api/stt", files={"file": ("a.webm", io.BytesIO(b"x" * 200_000), "audio/webm")})
    assert r.status_code == 413


def test_stt_file_rong_bi_400(client):
    r = client.post("/api/stt", files={"file": ("a.webm", io.BytesIO(b""), "audio/webm")})
    assert r.status_code == 400


def test_stt_sai_duoi_bi_400(client):
    r = client.post("/api/stt", files={"file": ("a.exe", io.BytesIO(b"abc"), "audio/webm")})
    assert r.status_code == 400


def test_stt_hop_le(client):
    r = client.post("/api/stt", files={"file": ("a.ogg", io.BytesIO(b"abc"), "audio/ogg")})
    assert r.status_code == 200
    assert r.json() == {"text": "xin chào"}


# ---------- 3. Người dân luôn có disclaimer ----------

DOAN_SACH = [{"id": "BL001", "text": "Mất ngủ: dùng lá vông.", "distance": 0.5,
              "metadata": {"nguon_sach": "Sách thử", "trang": 12}}]


@pytest.fixture
def rag_gia(monkeypatch):
    monkeypatch.setattr(rag, "search", lambda q, k=5, chi_verified=True: DOAN_SACH)
    monkeypatch.setattr(rag, "con_nguyen_ven", lambda chunks: True)

    def dat_tra_loi(text):
        monkeypatch.setattr(rag, "chat_ollama", lambda prompt, **k: text)
    return dat_tra_loi


@pytest.mark.parametrize("che_do", ["nguoi_dan", "nguoi_lon_tuoi", "che_do_la"])
def test_nguoi_dan_luon_co_disclaimer(rag_gia, che_do):
    rag_gia("Theo sách, mất ngủ dùng lá vông.")
    kq = rag.ask_rag("tôi mất ngủ", che_do)
    assert kq.cau_tra_loi.endswith(rag.DISCLAIMER)
    assert kq.nguon == ["Tên sách: Sách thử, trang 12"]


def test_khong_gan_trung_disclaimer(rag_gia):
    rag_gia("Trả lời. Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị.")
    kq = rag.ask_rag("tôi mất ngủ", "nguoi_dan")
    assert kq.cau_tra_loi.count("không thay thế chẩn đoán") == 1


def test_che_do_chuyen_mon_khong_bat_buoc_disclaimer(rag_gia):
    che_do_khac = [c for c in rag.PROMPT_THEO_CHE_DO if c not in rag.CHE_DO_CAN_DISCLAIMER]
    if not che_do_khac:
        pytest.skip("Chưa có chế độ chuyên môn")
    rag_gia("Trả lời chuyên môn.")
    kq = rag.ask_rag("mất ngủ", che_do_khac[0])
    assert kq.cau_tra_loi == "Trả lời chuyên môn."


def test_cap_cuu_khong_goi_model(monkeypatch):
    def khong_duoc_goi(*a, **k):
        raise AssertionError("Không được tìm sách / gọi model khi cấp cứu")
    monkeypatch.setattr(rag, "search", khong_duoc_goi)
    monkeypatch.setattr(rag, "chat_ollama", khong_duoc_goi)
    kq = rag.ask_rag("con tôi bị co giật", "nguoi_dan")
    assert kq.canh_bao_cap_cuu is True
