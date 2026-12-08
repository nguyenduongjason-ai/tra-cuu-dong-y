from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from cryptography.fernet import Fernet
from passlib.context import CryptContext

# Tạo engine và session.
# Đường dẫn cấu hình được bằng biến môi trường (test dùng file tạm, không chạm data/ thật).
DATABASE_URL = os.environ.get("DONG_Y_DATABASE_URL", "sqlite:///./data/app.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class cho các model
Base = declarative_base()

# Cột thêm sau khi bảng đã có dữ liệu thật: (bảng, cột, kiểu SQL kèm mặc định).
# create_all() không sửa bảng cũ nên phải ALTER TABLE.
COT_BO_SUNG = [
    ("users", "role", "VARCHAR NOT NULL DEFAULT 'nguoi_dan'"),
]


def nang_cap_schema(bind=None) -> list:
    """Thêm cột còn thiếu vào bảng cũ. Chạy nhiều lần vẫn an toàn (idempotent).

    Trả danh sách "bảng.cột" vừa thêm.
    """
    bind = bind or engine
    da_them = []
    with bind.begin() as conn:
        for bang, cot, kieu in COT_BO_SUNG:
            cot_hien_co = {r[1] for r in conn.execute(text(f"PRAGMA table_info({bang})"))}
            if not cot_hien_co:
                continue  # bảng chưa có, create_all sẽ tạo đủ cột
            if cot not in cot_hien_co:
                conn.execute(text(f"ALTER TABLE {bang} ADD COLUMN {cot} {kieu}"))
                da_them.append(f"{bang}.{cot}")
    return da_them


# Hàm khởi tạo database
def init_db(bind=None):
    import backend.models  # noqa: F401  (đăng ký bảng vào Base trước create_all)
    bind = bind or engine
    Base.metadata.create_all(bind=bind)
    da_them = nang_cap_schema(bind)
    if da_them:
        print(f"[init_db] Đã thêm cột: {', '.join(da_them)}")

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