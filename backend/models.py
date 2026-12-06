from sqlalchemy import Column, Integer, String, DateTime, Text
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