"""Bước 3 tối ưu: chặn dò PIN và dò số điện thoại đã đăng ký."""
import itertools

import pytest
from fastapi.testclient import TestClient

from backend import gioi_han
from backend.app import app

_dem = itertools.count(1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def so_moi():
    return f"0933{next(_dem):06d}"


def dang_ky(client, phone, headers=None):
    return client.post("/api/auth/register", json={"phone": phone, "pin": "123456", "ten": "Thử"},
                       headers=headers or {})


def dang_nhap(client, phone, pin, headers=None):
    return client.post("/api/auth/login", json={"phone": phone, "pin": pin}, headers=headers or {})


def test_sai_pin_qua_nhieu_lan_bi_chan_ca_pin_dung(client):
    phone = so_moi()
    assert dang_ky(client, phone).status_code == 200
    for _ in range(gioi_han.SAI_TOI_DA_MOI_SO):
        assert dang_nhap(client, phone, "000000").status_code == 401
    assert dang_nhap(client, phone, "000000").status_code == 429
    # Đúng PIN cũng bị chặn trong lúc khoá, để không dò tiếp được
    assert dang_nhap(client, phone, "123456").status_code == 429


def test_dang_nhap_dung_xoa_bo_dem(client):
    phone = so_moi()
    dang_ky(client, phone)
    for _ in range(gioi_han.SAI_TOI_DA_MOI_SO - 1):
        dang_nhap(client, phone, "000000")
    assert dang_nhap(client, phone, "123456").status_code == 200
    for _ in range(gioi_han.SAI_TOI_DA_MOI_SO - 1):
        assert dang_nhap(client, phone, "000000").status_code == 401


def test_mot_dia_chi_do_nhieu_so_bi_chan(client):
    for _ in range(gioi_han.SAI_TOI_DA_MOI_IP):
        dang_nhap(client, so_moi(), "000000")
    assert dang_nhap(client, so_moi(), "000000").status_code == 429


def test_het_cua_so_thi_thu_lai_duoc(client, monkeypatch):
    phone = so_moi()
    dang_ky(client, phone)
    gio = [1000.0]
    monkeypatch.setattr(gioi_han.time, "monotonic", lambda: gio[0])
    for _ in range(gioi_han.SAI_TOI_DA_MOI_SO):
        dang_nhap(client, phone, "000000")
    assert dang_nhap(client, phone, "123456").status_code == 429
    gio[0] += gioi_han.CUA_SO + 1
    assert dang_nhap(client, phone, "123456").status_code == 200


def test_dang_ky_qua_nhieu_tu_mot_dia_chi(client):
    for _ in range(gioi_han.DANG_KY_TOI_DA_MOI_IP):
        assert dang_ky(client, so_moi()).status_code == 200
    assert dang_ky(client, so_moi()).status_code == 429


def test_sau_proxy_cuc_bo_dem_theo_ip_goc(client, monkeypatch):
    monkeypatch.setattr(gioi_han, "PROXY_TIN_CAY", {"testclient"})
    for _ in range(gioi_han.SAI_TOI_DA_MOI_IP):
        dang_nhap(client, so_moi(), "000000", {"cf-connecting-ip": "203.0.113.5"})
    assert dang_nhap(client, so_moi(), "000000", {"cf-connecting-ip": "203.0.113.5"}).status_code == 429
    # Người dùng khác qua cùng tunnel không bị chặn theo
    assert dang_nhap(client, so_moi(), "000000", {"cf-connecting-ip": "203.0.113.9"}).status_code == 401


def test_header_ip_gia_khong_duoc_tin_khi_khong_qua_proxy(client):
    for i in range(gioi_han.SAI_TOI_DA_MOI_IP):
        dang_nhap(client, so_moi(), "000000", {"x-forwarded-for": f"198.51.100.{i}"})
    assert dang_nhap(client, so_moi(), "000000", {"x-forwarded-for": "198.51.100.250"}).status_code == 429
