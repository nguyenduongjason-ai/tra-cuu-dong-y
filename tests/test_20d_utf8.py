"""Task 20D: log tiếng Việt không làm sập khi đầu ra là cp1252 và bị chuyển hướng.

Chạy tiến trình con với PYTHONIOENCODING=cp1252, stdout/stderr chuyển vào pipe
(giống `python -m backend.ingest > log.txt` trên Windows).
"""
import io
import os
import subprocess
import sys

from tests.conftest import ROOT

CHU = "Đang xử lý dữ liệu: bệnh, thuốc, món ăn"


def chay(ma: str, *tham_so: str, env_them=None):
    env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
    env.update(env_them or {})
    return subprocess.run([sys.executable, *tham_so] if not ma else [sys.executable, "-c", ma],
                          cwd=ROOT, env=env, capture_output=True, timeout=120)


def test_khong_cau_hinh_thi_sap_dung_loi_can_sua():
    """Đối chứng: môi trường thử tái hiện đúng lỗi gốc."""
    r = chay(f"print({CHU!r})")
    assert r.returncode != 0 and b"UnicodeEncodeError" in r.stderr


def test_cau_hinh_utf8_in_tieng_viet_ca_stdout_va_stderr():
    r = chay("from backend.ma_hoa_dau_ra import cau_hinh_utf8; cau_hinh_utf8(); import sys;"
             f"print({CHU!r}); print({CHU!r}, file=sys.stderr)")
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert CHU in r.stdout.decode("utf-8") and CHU in r.stderr.decode("utf-8")


def test_nap_app_xong_la_in_duoc_tieng_viet():
    """Điểm vào máy chủ: chỉ cần import backend.app là đầu ra đã UTF-8."""
    # embed giả: không tải model BGE-M3 / không gọi mạng khi import app
    r = chay("import sys, types; m = types.ModuleType('backend.embed'); m.embed = lambda t: [0.0];"
             f"sys.modules['backend.embed'] = m; import backend.app; print({CHU!r})",
             env_them={"JWT_SECRET": "thu", "DONG_Y_DATABASE_URL": "sqlite://"})
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert CHU in r.stdout.decode("utf-8")


def test_cap_quyen_in_loi_tieng_viet_khong_sap(tmp_path):
    db = "sqlite:///" + str(tmp_path / "thu.db").replace("\\", "/")
    r = chay("", "-m", "backend.cap_quyen", "--phone", "0999999999", "--role", "bac_si",
             env_them={"DONG_Y_DATABASE_URL": db})
    assert r.returncode == 1, r.stderr.decode("utf-8", "replace")
    assert "Không tìm thấy tài khoản" in r.stdout.decode("utf-8")
    assert b"UnicodeEncodeError" not in r.stderr


def test_ingest_dat_utf8_o_diem_vao():
    """ingest chạy thật cần model nhúng, nên chỉ kiểm khối __main__ gọi cau_hinh_utf8 trước print."""
    ma = open(os.path.join(ROOT, "backend", "ingest.py"), encoding="utf-8").read()
    khoi = ma[ma.index('if __name__ == "__main__":'):]
    assert khoi.index("cau_hinh_utf8()") < khoi.index("print(")


def test_luong_khong_co_reconfigure_khong_loi(monkeypatch):
    from backend.ma_hoa_dau_ra import cau_hinh_utf8
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", None)
    cau_hinh_utf8()  # không ném lỗi
