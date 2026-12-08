"""Task 19A: role người dùng, audit log, cấp quyền local."""
import itertools
import json

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend import cap_quyen as cq
from backend.app import app
from backend.auth import tao_token, yeu_cau_vai_tro
from backend.database import DATABASE_URL, SessionLocal, init_db
from backend.models import AuditLog, User

_dem = itertools.count(1)


def so_moi() -> str:
    return f"0900{next(_dem):06d}"


def test_csdl_test_khong_phai_data_that():
    assert "data/app.db" not in DATABASE_URL
    assert "dong_y_test_" in DATABASE_URL


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:  # chạy startup -> init_db trên CSDL tạm
        yield c


def dang_ky(client, phone=None, ten="Thử"):
    phone = phone or so_moi()
    r = client.post("/api/auth/register", json={"phone": phone, "pin": "123456", "ten": ten})
    assert r.status_code == 200, r.text
    return phone, r.json()["token"]


# ---------- Migration ----------

def test_migration_them_cot_role_vao_bang_cu(tmp_path):
    eng = create_engine(f"sqlite:///{(tmp_path / 'cu.db').as_posix()}")
    with eng.begin() as conn:  # bảng users kiểu cũ, chưa có role, đã có dữ liệu
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, phone VARCHAR, pin_hash VARCHAR, "
                          "ten VARCHAR, tuoi INTEGER, gioi_tinh VARCHAR, dia_chi_ma_hoa TEXT, "
                          "che_do VARCHAR, created_at DATETIME)"))
        conn.execute(text("INSERT INTO users (phone, ten) VALUES ('0911000111', 'Cũ')"))

    init_db(bind=eng)
    init_db(bind=eng)  # chạy lần 2 không lỗi

    with eng.connect() as conn:
        cot = {r[1] for r in conn.execute(text("PRAGMA table_info(users)"))}
        assert "role" in cot
        assert conn.execute(text("SELECT role FROM users")).scalar() == "nguoi_dan"
        bang = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "audit_log" in bang
    eng.dispose()


# ---------- /api/me ----------

def test_dang_ky_mac_dinh_nguoi_dan_va_me_tra_role(client):
    _, token = dang_ky(client)
    r = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["role"] == "nguoi_dan"


def test_khong_tu_nang_quyen_qua_api(client):
    _, token = dang_ky(client)
    h = {"Authorization": f"Bearer {token}"}
    r = client.put("/api/me", json={"ten": "Mới", "role": "admin"}, headers=h)
    assert r.status_code == 200
    assert client.get("/api/me", headers=h).json()["role"] == "nguoi_dan"
    # Đăng ký kèm role cũng bị bỏ qua
    phone = so_moi()
    r = client.post("/api/auth/register", json={"phone": phone, "pin": "123456", "ten": "x", "role": "admin"})
    h2 = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/me", headers=h2).json()["role"] == "nguoi_dan"


def test_khong_co_endpoint_cap_quyen(client):
    duong_dan = {getattr(r, "path", "") for r in app.routes}
    assert not any("quyen" in p or "role" in p for p in duong_dan)


# ---------- cap_quyen ----------

def test_cap_quyen_doi_role_va_ghi_audit(client):
    phone, _ = dang_ky(client)
    db = SessionLocal()
    try:
        kq = cq.cap_quyen(db, phone, "bac_si")
        assert kq["doi"] and kq["cu"] == "nguoi_dan" and kq["moi"] == "bac_si"
        user = db.query(User).filter(User.phone == phone).one()
        assert user.role == "bac_si"
        log = db.query(AuditLog).filter(AuditLog.doi_tuong_id == str(user.id),
                                        AuditLog.hanh_dong == "cap_quyen").all()
        assert len(log) == 1
        assert log[0].user_id is None and log[0].doi_tuong_loai == "user"
        assert json.loads(log[0].chi_tiet) == {"cu": "nguoi_dan", "moi": "bac_si", "nguon": "cli_local"}

        # Cấp lại cùng vai trò: không đổi, không ghi thêm log
        assert cq.cap_quyen(db, phone, "bac_si")["doi"] is False
        assert db.query(AuditLog).filter(AuditLog.doi_tuong_id == str(user.id)).count() == 1
    finally:
        db.close()


def test_cap_quyen_loi(client):
    phone, _ = dang_ky(client)
    db = SessionLocal()
    try:
        with pytest.raises(ValueError):
            cq.cap_quyen(db, phone, "sieu_admin")
        with pytest.raises(ValueError):
            cq.cap_quyen(db, "0000000000", "admin")
    finally:
        db.close()


def test_cli_phai_xac_nhan(client, capsys):
    phone, _ = dang_ky(client)
    assert cq.main(["--phone", phone, "--role", "admin"], nhap=lambda _: "khong") == 1
    db = SessionLocal()
    assert db.query(User).filter(User.phone == phone).one().role == "nguoi_dan"
    db.close()

    assert cq.main(["--phone", phone, "--role", "admin"], nhap=lambda _: "co") == 0
    db = SessionLocal()
    assert db.query(User).filter(User.phone == phone).one().role == "admin"
    db.close()
    ra = capsys.readouterr().out
    assert phone not in ra  # không in cả số điện thoại


def test_che_so_dien_thoai():
    assert cq.che_so_dien_thoai("0912345678") == "091***678"
    assert cq.che_so_dien_thoai("123") == "***"


# ---------- yeu_cau_vai_tro ----------

def test_yeu_cau_vai_tro_401_403_200(client):
    app_thu = FastAPI()

    @app_thu.get("/chi-bac-si")
    def chi_bac_si(user=Depends(yeu_cau_vai_tro("bac_si", "admin"))):
        return {"ok": user.role}

    c = TestClient(app_thu)
    assert c.get("/chi-bac-si").status_code == 401

    phone, token = dang_ky(client)
    h = {"Authorization": f"Bearer {token}"}
    assert c.get("/chi-bac-si", headers=h).status_code == 403

    db = SessionLocal()
    cq.cap_quyen(db, phone, "bac_si")
    db.close()
    r = c.get("/chi-bac-si", headers=h)  # token cũ, quyền đọc lại từ DB
    assert r.status_code == 200 and r.json() == {"ok": "bac_si"}


def test_yeu_cau_vai_tro_sai_ten():
    with pytest.raises(ValueError):
        yeu_cau_vai_tro("vua")
