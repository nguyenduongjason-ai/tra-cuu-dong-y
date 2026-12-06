# Tra cứu Đông y / Thuốc nam — AI hỏi đáp giọng nói + chữ

Web/app tra cứu đông y và thuốc nam: người dùng hỏi bằng giọng nói hoặc gõ chữ, hệ thống tìm trong kho sách đã kiểm tra rồi trả lời bằng AI, chạy local trên máy RTX 3060 12GB.

Thiết kế đầy đủ xem `PLAN.md` (24 Task, 7 Phase).

## Cấu trúc thư mục

```
tra-cuu-dong-y/
├── PLAN.md                 # Thiết kế tổng thể + lộ trình 24 Task
├── README.md
├── .gitignore
├── index.html              # Web tĩnh cũ (bản prototype, vẫn chạy được)
├── style.css
├── system_loader.js        # Tải benh_ly.json / thao_duoc.json bằng fetch()
├── system_functions.js     # Tìm kiếm chung, định dạng câu trả lời
├── system_main.js          # Khởi tạo, chatbot, danh sách tra cứu
├── backend/                # FastAPI + RAG (đang xây theo PLAN.md)
│   ├── app.py              # FastAPI, GET /health, CORS, uvicorn port 8000
│   ├── requirements.txt    # fastapi, uvicorn, sqlalchemy, pydantic,
│   │                       #   python-multipart, passlib[bcrypt], cryptography,
│   │                       #   faster-whisper, chromadb, sentence-transformers
│   ├── database.py         # SQLite data/app.db, SessionLocal, get_db(),
│   │                       #   ma_hoa_dia_chi() / giai_ma_dia_chi() (Fernet,
│   │                       #   key từ biến môi trường FERNET_KEY)
│   ├── models.py           # User, Disease, Herb, Food, Book, History, AnswerCache
│   ├── schemas.py          # AskRequest, AskResponse
│   ├── ollama_client.py    # chat_ollama(prompt, model="qwen3:8b")
│   ├── embed.py            # embed(text) -> vector 1024 chiều, BGE-M3
│   ├── vector_store.py     # ChromaDB data/vector_db, collection "dong_y",
│   │                       #   add_chunk() / search() dùng BGE-M3
│   └── ingest.py           # load_json() + ingest_all(): nạp dữ liệu JSON
│                           #   thành chunk + vector (python -m backend.ingest)
├── frontend/               # PWA (Task 15 trở đi, chưa làm)
├── data/
│   ├── benh_ly.json        # 2 bệnh (BL001 Mất ngủ, BL002 Cảm lạnh)
│   ├── thao_duoc.json      # 2 thuốc (TD001 Bạc Hà, TD002 Đương Quy)
│   ├── thuc_an.json        # 5 món ăn (Rau má, Gừng, Lê, Đỗ Phụ, Cà chua)
│   ├── app.db              # SQLite (tự tạo khi chạy, đã gitignore)
│   ├── vector_db/          # ChromaDB (tự tạo khi ingest, đã gitignore)
│   └── images/             # Hình cây thuốc (Task 21)
└── uploads/                # File âm thanh tạm khi STT (đã gitignore)
```

## Định dạng dữ liệu (Task 2)

Dữ liệu lồng một cấp, `records` nằm trong dict con:

- `data/benh_ly.json`: `{"disease_database": {"records": [...]}}`
  Mỗi bệnh: `{id, ten, ten_khoa_hoc, trieu_chung[], mo_ta, bai_thuoc_id[],
  nen_an[], nen_kieng[], nguon_sach, trang, verification_status, hinh}`
- `data/thao_duoc.json`: `{"herb_database": {"records": [...]}}`
  Mỗi thuốc: `{id, ten, ten_khoa_hoc, ten_han_viet, tac_dung, cach_dung,
  lieu_luong, luu_y, nguon_sach, verification_status, hinh}`
- `data/thuc_an.json`: `{"food_database": {"records": [...]}}`
  Mỗi món: `{ten, nen_an_cho_benh_id[], nen_kieng_cho_benh_id[], ghi_chu}`

`verification_status` hiện là `"pending"` cho cả 2 bệnh / 2 thuốc, chờ thầy thuốc duyệt mới được dùng để trả lời (RAG chỉ lấy `verified`).

Muốn thêm bệnh / thuốc mới, chỉ cần thêm một bản ghi vào file JSON tương ứng rồi chạy lại ingest.

## Cách chạy

### 1. Web tĩnh cũ (prototype)

Dữ liệu được tải bằng `fetch()`, nên **không mở `index.html` trực tiếp bằng `file://`** (trình duyệt sẽ chặn fetch). Chạy bằng HTTP server:

```bash
cd tra-cuu-dong-y
python -m http.server 8000
```

Rồi mở trình duyệt vào <http://localhost:8000>.

### 2. Backend FastAPI + RAG

```bash
cd tra-cuu-dong-y
pip install -r backend/requirements.txt
ollama serve
ollama pull qwen3:8b
ollama pull bge-m3
python -m backend.ingest   # phải in ra 9 chunk (2 bệnh + 2 thuốc + 5 món ăn)
uvicorn backend.app:app --port 8000
curl http://localhost:8000/health   # {"status": "ok"}
```

Lưu ý:

- Model trả lời là **Qwen3:8b** qua Ollama (`qwen3:8b`, Q4_K_M ~4,68 GB, tổng với ngữ cảnh 8K ~5,81 GB, vừa VRAM 12 GB). Không dùng `qwen3-coder:30b` để trả lời vì quá lớn cho 12 GB VRAM.
- Embedding **BGE-M3** (`BAAI/bge-m3`), vector 1024 chiều, lưu trong ChromaDB `data/vector_db`, collection `dong_y`.
- Chạy lại `python -m backend.ingest` lần 2 không nhân đôi số chunk (ingest xoá chunk cũ cùng id trước khi thêm mới).
- Biến môi trường `FERNET_KEY` bắt buộc phải đặt trước khi chạy backend (dùng để mã hoá địa chỉ người dùng), không hardcode key trong code.

## Tiến độ theo PLAN.md

- Task 1: khung thư mục backend/frontend/data — xong (README/.gitignore còn cập nhật dần)
- Task 2: chuẩn hoá dữ liệu 2 bệnh / 2 thuốc / 5 món ăn — xong
- Task 3: database SQLite + model User, địa chỉ mã hoá — xong
- Task 4: model dữ liệu y học, lịch sử, cache — xong
- Task 5: FastAPI skeleton, `/health`, CORS — xong
- Task 6: Ollama + Qwen3:8b — xong (chưa chạy thật trên máy 3060)
- Task 7: embedding BGE-M3 + vector store — xong
- Task 8: ingest JSON thành chunk + vector — xong (sửa `load_json()` đọc đúng cấu trúc lồng `disease_database` / `herb_database` / `food_database`)
- Task 9 trở đi: RAG hỏi đáp lõi, độ sâu theo chế độ, cảnh báo cấp cứu, Whisper STT, đăng nhập, PWA, admin duyệt sách, mở rộng 50 bệnh / 50 thuốc — chưa làm

## Dữ liệu hiện có

- Bệnh lý: Mất ngủ (BL001), Cảm lạnh (BL002)
- Thảo dược: Bạc Hà (TD001), Đương Quy (TD002)
- Món ăn: Rau má, Gừng, Lê, Đỗ Phụ, Cà chua

Tên bài thuốc / liều lượng trong dữ liệu mẫu chưa được kiểm chứng với nguồn uy tín — thầy thuốc cần duyệt trước khi dùng thật.

## Công nghệ sử dụng

- Python 3, FastAPI, Uvicorn, SQLAlchemy + SQLite
- Ollama: Qwen3:8b (trả lời), BGE-M3 (embedding), faster-whisper (STT, Task 12)
- ChromaDB (vector store)
- HTML5, CSS3, JavaScript ES6 (web tĩnh + PWA)

## Lưu ý y tế

Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị. Vui lòng hỏi ý kiến thầy thuốc trước khi dùng.

## Tác giả

Nguyễn Dương Jason — hệ thống tra cứu đông y / thuốc nam.
