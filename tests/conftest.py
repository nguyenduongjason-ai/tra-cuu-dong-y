"""Cấu hình chung cho test.

- Thay backend.embed bằng hàm giả (không tải model BGE-M3 ~2GB khi test).
- Đặt khoá giả cho JWT/Fernet (không dùng khoá thật).
"""
import hashlib
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cryptography.fernet import Fernet  # noqa: E402

# Khoá sinh ngẫu nhiên mỗi lần chạy test, không bao giờ là khoá thật
os.environ["JWT_SECRET"] = "test-" + Fernet.generate_key().decode()
os.environ["FERNET_KEY"] = Fernet.generate_key().decode()

# CSDL test nằm trong thư mục tạm, không chạm data/app.db thật
import tempfile  # noqa: E402
_THU_MUC_TEST = tempfile.mkdtemp(prefix="dong_y_test_")
os.environ["DONG_Y_VECTOR_DIR"] = os.path.join(_THU_MUC_TEST, "vector_db")
os.environ["DONG_Y_DATABASE_URL"] = "sqlite:///" + os.path.join(_THU_MUC_TEST, "test.db").replace("\\", "/")

DIM = 16


def _embed_gia(text: str) -> list:
    """Vector giả, cố định theo nội dung (cùng chữ -> cùng vector)."""
    h = hashlib.sha256((text or "").encode("utf-8")).digest()
    return [b / 255.0 for b in h[:DIM]]


if "backend.embed" not in sys.modules:
    fake = types.ModuleType("backend.embed")
    fake.embed = _embed_gia
    sys.modules["backend.embed"] = fake


# ---------- Dữ liệu đông y bản sao trong thư mục tạm (Task 19B/19C) ----------
import shutil  # noqa: E402

import pytest  # noqa: E402

DATA_THAT = os.path.join(ROOT, "data")


@pytest.fixture
def kho(tmp_path, monkeypatch):
    """Chép 3 file JSON mẫu sang thư mục tạm, vector cũng ở thư mục tạm."""
    from backend import vector_store
    thu_muc = tmp_path / "data"
    thu_muc.mkdir()
    for f in ("benh_ly.json", "thao_duoc.json", "thuc_an.json"):
        shutil.copy(os.path.join(DATA_THAT, f), thu_muc / f)
    monkeypatch.setenv("DONG_Y_DATA_DIR", str(thu_muc))
    monkeypatch.setenv("DONG_Y_VECTOR_DIR", str(tmp_path / "vec"))
    vector_store.dat_lai_ket_noi()
    yield thu_muc
    vector_store.dat_lai_ket_noi()
