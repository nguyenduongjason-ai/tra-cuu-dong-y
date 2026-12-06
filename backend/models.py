from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey
from backend.database import Base
from datetime import datetime

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String, unique=True, index=True)
    pin_hash = Column(String)
    ten = Column(String)
    tuoi = Column(Integer)
    gioi_tinh = Column(String)
    dia_chi_ma_hoa = Column(Text)
    che_do = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

class Disease(Base):
    __tablename__ = "diseases"

    id = Column(String, primary_key=True, index=True)
    ten = Column(String)
    ten_khoa_hoc = Column(String)
    trieu_chung = Column(Text)  # JSON string
    mo_ta = Column(Text)
    bai_thuoc_id = Column(Text)  # JSON string
    nen_an = Column(Text)  # JSON string
    nen_kieng = Column(Text)  # JSON string
    nguon_sach = Column(String)
    trang = Column(Integer)
    verification_status = Column(String)
    hinh = Column(String)

class Herb(Base):
    __tablename__ = "herbs"

    id = Column(String, primary_key=True, index=True)
    ten = Column(String)
    ten_khoa_hoc = Column(String)
    ten_han_viet = Column(String)
    tac_dung = Column(Text)
    cach_dung = Column(Text)
    lieu_luong = Column(String)
    luu_y = Column(Text)
    nguon_sach = Column(String)
    verification_status = Column(String)
    hinh = Column(String)

class Food(Base):
    __tablename__ = "foods"

    id = Column(Integer, primary_key=True, index=True)
    ten = Column(String)
    nen_an_cho_benh_id = Column(Text)  # JSON string
    nen_kieng_cho_benh_id = Column(Text)  # JSON string
    ghi_chu = Column(Text)

class Book(Base):
    __tablename__ = "books"

    id = Column(String, primary_key=True, index=True)
    ten_sach = Column(String)
    tac_gia = Column(String)
    verification_status = Column(String)
    nguoi_duyet = Column(String)

class History(Base):
    __tablename__ = "history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    cau_hoi = Column(Text)
    cau_tra_loi = Column(Text)
    nguon = Column(Text)  # JSON string
    che_do = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

class AnswerCache(Base):
    __tablename__ = "answer_cache"

    cau_hoi_chuan_hoa = Column(String, primary_key=True, index=True)
    cau_tra_loi = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)