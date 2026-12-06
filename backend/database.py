from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from cryptography.fernet import Fernet
from passlib.context import CryptContext

# Tạo engine và session
DATABASE_URL = "sqlite:///./data/app.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class cho các model
Base = declarative_base()

# Hàm khởi tạo database
def init_db():
    Base.metadata.create_all(bind=engine)

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Hàm mã hóa địa chỉ
def ma_hoa_dia_chi(dia_chi: str) -> str:
    # Lấy key từ biến môi trường
    fernet_key = os.environ.get("FERNET_KEY")
    if not fernet_key:
        raise ValueError("FERNET_KEY không được thiết lập trong biến môi trường")
    
    f = Fernet(fernet_key.encode())
    return f.encrypt(dia_chi.encode()).decode()

# Hàm giải mã địa chỉ
def giai_ma_dia_chi(s: str) -> str:
    # Lấy key từ biến môi trường
    fernet_key = os.environ.get("FERNET_KEY")
    if not fernet_key:
        raise ValueError("FERNET_KEY không được thiết lập trong biến môi trường")
    
    f = Fernet(fernet_key.encode())
    return f.decrypt(s.encode()).decode()

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_pin(pin: str) -> str:
    return pwd_context.hash(pin)

def verify_pin(pin: str, hash: str) -> bool:
    return pwd_context.verify(pin, hash)