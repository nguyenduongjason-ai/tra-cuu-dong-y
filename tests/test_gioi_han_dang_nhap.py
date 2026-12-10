"""Bước 3 tối ưu: chặn dò PIN và dò số điện thoại đã đăng ký."""
import itertools
import threading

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
    for _ in range(gioi_han.THU_TOI_DA_SO_IP):
        assert dang_nhap(client, phone, "000000").status_code == 401
    assert dang_nhap(client, phone, "000000").status_code == 429
    # Đúng PIN cũng bị chặn trong lúc khoá, để không dò tiếp được
    assert dang_nhap(client, phone, "123456").status_code == 429


def test_dang_nhap_dung_khong_ton_luot(client):
    phone = so_moi()
    dang_ky(client, phone)
    for _ in range(gioi_han.THU_TOI_DA_SO_IP - 1):
        dang_nhap(client, phone, "000000")
    for _ in range(3):
        assert dang_nhap(client, phone, "123456").status_code == 200
    assert dang_nhap(client, phone, "000000").status_code == 401
    assert dang_nhap(client, phone, "000000").status_code == 429


def test_hoan_dung_luot_khi_dang_nhap_xen_ke():
    ma_dung = gioi_han.giu_luot_dang_nhap("0933000004", "1.2.3.6")
    for _ in range(gioi_han.THU_TOI_DA_SO_IP - 1):
        gioi_han.giu_luot_dang_nhap("0933000004", "1.2.3.6")  # lượt sai đến sau
    gioi_han.dang_nhap_dung("0933000004", "1.2.3.6", ma_dung)  # chỉ hoàn lượt đúng
    gioi_han.giu_luot_dang_nhap("0933000004", "1.2.3.6")
    with pytest.raises(Exception) as e:
        gioi_han.giu_luot_dang_nhap("0933000004", "1.2.3.6")
    assert e.value.status_code == 429


def test_bi_chan_khong_tao_bo_dem_moi():
    for i in range(gioi_han.THU_TOI_DA_MOI_IP):
        gioi_han.giu_luot_dang_nhap(f"0922{i:06d}", "1.2.3.7")
    truoc = len(gioi_han._dem)
    for i in range(50):
        with pytest.raises(Exception):
            gioi_han.giu_luot_dang_nhap(f"0911{i:06d}", "1.2.3.7")
    assert len(gioi_han._dem) == truoc


def test_mot_dia_chi_do_nhieu_so_bi_chan(client):
    for _ in range(gioi_han.THU_TOI_DA_MOI_IP):
        dang_nhap(client, so_moi(), "000000")
    assert dang_nhap(client, so_moi(), "000000").status_code == 429


def test_het_cua_so_thi_thu_lai_duoc(client, monkeypatch):
    phone = so_moi()
    dang_ky(client, phone)
    gio = [1000.0]
    monkeypatch.setattr(gioi_han.time, "monotonic", lambda: gio[0])
    for _ in range(gioi_han.THU_TOI_DA_SO_IP):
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
    for _ in range(gioi_han.THU_TOI_DA_MOI_IP):
        dang_nhap(client, so_moi(), "000000", {"cf-connecting-ip": "203.0.113.5"})
    assert dang_nhap(client, so_moi(), "000000", {"cf-connecting-ip": "203.0.113.5"}).status_code == 429
    # Người dùng khác qua cùng tunnel không bị chặn theo
    assert dang_nhap(client, so_moi(), "000000", {"cf-connecting-ip": "203.0.113.9"}).status_code == 401


def test_header_ip_gia_khong_duoc_tin_khi_khong_qua_proxy(client):
    for i in range(gioi_han.THU_TOI_DA_MOI_IP):
        dang_nhap(client, so_moi(), "000000", {"x-forwarded-for": f"198.51.100.{i}"})
    assert dang_nhap(client, so_moi(), "000000", {"x-forwarded-for": "198.51.100.250"}).status_code == 429


def qua_proxy(monkeypatch):
    monkeypatch.setattr(gioi_han, "PROXY_TIN_CAY", {"testclient"})


def test_nguoi_ngoai_khong_khoa_duoc_tai_khoan_tu_mot_may(client, monkeypatch):
    qua_proxy(monkeypatch)
    phone = so_moi()
    dang_ky(client, phone)
    ke_do = {"cf-connecting-ip": "203.0.113.7"}
    for _ in range(gioi_han.THU_TOI_DA_SO_IP):
        dang_nhap(client, phone, "000000", ke_do)
    assert dang_nhap(client, phone, "000000", ke_do).status_code == 429
    # Thầy thuốc ở máy khác vẫn đăng nhập được
    assert dang_nhap(client, phone, "123456", {"cf-connecting-ip": "198.51.100.20"}).status_code == 200


def test_do_rai_tu_nhieu_may_van_bi_chan_theo_so(client, monkeypatch):
    qua_proxy(monkeypatch)
    phone = so_moi()
    dang_ky(client, phone)
    for i in range(gioi_han.THU_TOI_DA_MOI_SO):
        dang_nhap(client, phone, "000000", {"cf-connecting-ip": f"10.9.{i // 200}.{i % 200}"})
    assert dang_nhap(client, phone, "123456", {"cf-connecting-ip": "10.99.0.1"}).status_code == 429


def test_cach_viet_so_khac_nhau_dung_chung_bo_dem():
    assert gioi_han.chuan_hoa_so("0933 000 001") == gioi_han.chuan_hoa_so("+84933000001") \
        == gioi_han.chuan_hoa_so("0933.000.001") == "0933000001"
    for _ in range(gioi_han.THU_TOI_DA_SO_IP):
        gioi_han.giu_luot_dang_nhap("0933 000 002", "1.2.3.4")
    with pytest.raises(Exception) as e:
        gioi_han.giu_luot_dang_nhap("+84933000002", "1.2.3.4")
    assert e.value.status_code == 429


def test_gui_song_song_khong_vuot_nguong():
    duoc, bi_chan = [], []

    def thu():
        try:
            gioi_han.giu_luot_dang_nhap("0933000003", "1.2.3.5")
            duoc.append(1)
        except Exception:
            bi_chan.append(1)
    luong = [threading.Thread(target=thu) for _ in range(40)]
    for t in luong:
        t.start()
    for t in luong:
        t.join()
    assert len(duoc) == gioi_han.THU_TOI_DA_SO_IP
    assert len(bi_chan) == 40 - gioi_han.THU_TOI_DA_SO_IP


def test_bo_dem_het_han_duoc_don_khoi_bo_nho(monkeypatch):
    gio = [5000.0]
    monkeypatch.setattr(gioi_han.time, "monotonic", lambda: gio[0])
    monkeypatch.setattr(gioi_han, "DON_SAU_SO_LAN_GHI", 5)
    for i in range(4):
        gioi_han.giu_luot_dang_ky(f"192.0.2.{i}")
    assert len(gioi_han._dem) == 4
    gio[0] += gioi_han.CUA_SO + 1
    gioi_han.giu_luot_dang_ky("192.0.2.99")  # lần ghi thứ 5: quét bộ đếm cũ
    assert list(gioi_han._dem) == ["dk:192.0.2.99"]
