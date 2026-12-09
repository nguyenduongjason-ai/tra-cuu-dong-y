# Tra cứu Đông y / Thuốc nam — AI hỏi đáp giọng nói + chữ

Web/app tra cứu đông y và thuốc nam: người dùng hỏi bằng giọng nói hoặc gõ chữ, hệ thống tìm trong kho sách đã được thầy thuốc duyệt rồi trả lời bằng AI, chạy local trên máy RTX 3060 12GB.

Thiết kế đầy đủ và tiến độ xem `PLAN.md` (24 Task, 7 Phase).

## Cấu trúc thư mục

```
tra-cuu-dong-y/
├── PLAN.md                 # Thiết kế tổng thể, quy tắc, tiến độ, lộ trình 24 Task
├── README.md
├── .gitignore
├── backend/                # FastAPI + RAG
│   ├── app.py              # FastAPI: /health, /api/ask, /api/ask/{ma}, /api/stt, /api/auth/*, /api/me
│   ├── queue_cache.py      # Task 22: cache câu trả lời + hàng đợi gọi model
│   ├── admin.py            # /api/admin/*: danh sách chờ duyệt, duyệt / từ chối, sửa
│   ├── auth.py             # PIN bcrypt, JWT (JWT_SECRET), vai trò người dùng
│   ├── cap_quyen.py        # Lệnh cấp vai trò trên máy chủ (python -m backend.cap_quyen)
│   ├── database.py         # SQLite, mã hoá địa chỉ bằng Fernet (FERNET_KEY)
│   ├── models.py           # User, AuditLog, History, AnswerCache, ...
│   ├── schemas.py          # AskRequest, AskResponse
│   ├── du_lieu.py          # Đọc / ghi kho JSON, điều kiện duyệt, khoá thao tác
│   ├── ingest.py           # Dựng chunk + vector từ JSON (python -m backend.ingest)
│   ├── embed.py            # BGE-M3 (BAAI/bge-m3) qua sentence-transformers
│   ├── vector_store.py     # ChromaDB data/vector_db, collection "dong_y"
│   ├── rag.py              # Hỏi đáp RAG, chỉ dùng đoạn đã duyệt, gắn disclaimer
│   ├── prompts.py          # Prompt theo chế độ người dùng
│   ├── redflag.py          # Phát hiện triệu chứng cấp cứu (cảnh báo 115)
│   ├── ollama_client.py    # chat_ollama(prompt, model="qwen3:8b")
│   ├── stt.py              # Giọng nói thành chữ bằng faster-whisper
│   ├── requirements.txt
│   └── requirements-dev.txt  # pytest, httpx (chỉ để chạy test)
├── frontend/               # PWA
│   ├── index.html, app.js  # Trang hỏi đáp: chữ, giọng nói, đăng nhập, hồ sơ
│   ├── admin.html, admin.js  # Trang thầy thuốc duyệt / sửa dữ liệu
│   ├── style.css
│   └── manifest.json
├── data/
│   ├── benh_ly.json        # Bệnh (nguồn gốc dữ liệu)
│   ├── thao_duoc.json      # Thảo dược
│   ├── thuc_an.json        # Món ăn
│   ├── kien_thuc.json      # Kiến thức nền (Task 21A)
│   ├── app.db              # SQLite (tự tạo khi chạy, đã gitignore)
│   ├── vector_db/          # ChromaDB (tự tạo khi ingest, đã gitignore)
│   └── images/             # Hình cây thuốc (Task 21)
├── tests/                  # pytest, dùng dữ liệu / DB / vector tạm
└── uploads/                # File âm thanh tạm khi STT (đã gitignore)
```

## Nơi lưu dữ liệu

- `data/*.json` là **nguồn gốc duy nhất** của bệnh / thuốc / món ăn.
- `data/vector_db/` chỉ là bản dựng lại từ JSON, chạy lại `python -m backend.ingest` là có lại.
- `data/app.db` giữ người dùng, vai trò và nhật ký thao tác duyệt / sửa (`audit_log`).
- Bảng cache câu trả lời (`AnswerCache`) được dùng từ Task 22A: chỉ lưu câu trả lời đã có nguồn sách, không gắn với người hỏi, tự xoá khi dữ liệu đã duyệt thay đổi. Bảng lịch sử hỏi đáp (`History`) mới có model, **chưa được ghi hay đọc**; lịch sử làm ở một task riêng.

## Định dạng dữ liệu

Dữ liệu lồng một cấp, `records` nằm trong dict con. Mỗi bản ghi phải có `id` cố định, không trùng.

- `data/benh_ly.json`: `{"disease_database": {"records": [...]}}`
  Mỗi bệnh: `{id, ten, ten_khoa_hoc, trieu_chung[], mo_ta, bai_thuoc_id[],
  nen_an[], nen_kieng[], nguon_sach, trang, verification_status, hinh}`
- `data/thao_duoc.json`: `{"herb_database": {"records": [...]}}`
  Mỗi thuốc: `{id, ten, ten_khac[], ten_khoa_hoc, ten_han_viet, nhom,
  bo_phan_dung, tinh, vi, quy_kinh[], tac_dung, chu_tri, cach_dung,
  lieu_luong, che_bien, luu_y, nguon_sach, trang, trang_den,
  verification_status, hinh}` (trường mới từ Task 21A; bản ghi cũ thiếu trường
  vẫn đọc được)
- `data/thuc_an.json`: `{"food_database": {"records": [...]}}`
  Mỗi món: `{id, ten, nen_an_cho_benh_id[], nen_kieng_cho_benh_id[], ghi_chu,
  nguon_sach, trang, verification_status}`
- `data/kien_thuc.json`: `{"knowledge_database": {"records": [...]}}` (Task 21A)
  Mỗi kiến thức nền: `{id (KT...), ten, chuong, noi_dung, tu_khoa[],
  lien_ket_thuoc_id[], nguon_sach, trang, trang_den, verification_status}`

`verification_status` là `pending` / `verified` / `rejected`. RAG chỉ trả lời từ bản ghi `verified`.

Mỗi bản ghi có `phien_ban` (số nguyên, bản ghi cũ thiếu trường coi là 1). Mỗi lần duyệt / từ chối / sửa thành công, phiên bản tăng 1. Trang admin gửi kèm phiên bản lúc mở form; nếu bản ghi đã bị người khác đổi trước đó, API trả 409 và không ghi gì. Không sửa tay `phien_ban`.

Điều kiện để được duyệt (`verified`): có `ten`, `nguon_sach` không rỗng, `trang` là số nguyên > 0; bệnh thì mọi bài thuốc trong `bai_thuoc_id` phải đã `verified`. Chỉ tài khoản vai trò `bac_si` được duyệt / từ chối / sửa; `admin` chỉ xem. `bac_si` mở lại được cả bản đã duyệt hoặc đã từ chối để sửa; sửa nội dung thì bản ghi quay về `pending`.

Thuốc đang `verified` bị sửa hoặc từ chối thì mọi bệnh đang `verified` có dùng thuốc đó (qua `bai_thuoc_id`) tự về `pending`, phiên bản bệnh tăng 1, bệnh có thêm `ly_do_ve_cho_duyet`. API trả danh sách `benh_bi_ha`, trang admin hiện rõ các bệnh này. Duyệt lại thuốc không tự duyệt lại bệnh: thầy thuốc phải duyệt bệnh riêng.

Bệnh cần thuốc liên kết đã `verified` mới duyệt được. Món ăn chỉ là phần bổ trợ: không phải điều kiện duyệt bệnh, và sửa / từ chối món ăn không làm bệnh về `pending` (`benh_bi_ha` luôn rỗng). Món ăn chưa duyệt tự bị bỏ khỏi đoạn văn của bệnh.

Dữ liệu mới luôn thêm ở trạng thái `pending`, chép đúng từ sách kèm tên sách và trang, rồi chạy lại ingest; thầy thuốc duyệt trên `frontend/admin.html`.

## Cách chạy

### 1. Backend FastAPI + RAG

Biến môi trường cần đặt trước (không commit, không hardcode):

| Biến | Bắt buộc | Ý nghĩa |
|---|---|---|
| `JWT_SECRET` | có | Khoá ký token đăng nhập |
| `FERNET_KEY` | có | Khoá mã hoá địa chỉ người dùng (mất khoá là mất địa chỉ đã lưu) |
| `DONG_Y_DATA_DIR` | không | Thư mục JSON, mặc định `data` |
| `DONG_Y_VECTOR_DIR` | không | Thư mục ChromaDB, mặc định `data/vector_db` |
| `DONG_Y_DATABASE_URL` | không | Mặc định `sqlite:///./data/app.db` |
| `DONG_Y_SO_LUONG_XU_LY` | không | Số câu model trả lời cùng lúc, `1` (mặc định) hoặc `2` (Task 22B) |

Tạo `FERNET_KEY`: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

```bash
cd tra-cuu-dong-y
pip install -r backend/requirements.txt
ollama serve
ollama pull qwen3:8b
python -m backend.ingest   # in ra số chunk (dữ liệu mẫu hiện tại: 9)
uvicorn backend.app:app --port 8000
curl http://localhost:8000/health   # {"status": "ok"}
```

Lưu ý:

- Model trả lời là **Qwen3:8b** qua Ollama (Q4_K_M ~4,68 GB, tổng với ngữ cảnh 8K ~5,81 GB, vừa VRAM 12 GB). Không dùng `qwen3-coder:30b` để trả lời vì quá lớn cho 12 GB VRAM.
- Embedding **BGE-M3** (`BAAI/bge-m3`) chạy bằng sentence-transformers, tự tải lần đầu khi ingest, không tải qua Ollama.
- Chạy lại ingest không nhân đôi chunk: chunk được ghi đè theo id, chunk không còn trong JSON thì bị gỡ.

#### Log tiếng Việt trên Windows

Khi đầu ra bị chuyển sang file (ghi log, chạy như dịch vụ), Windows mặc định dùng bảng mã cp1252 và lệnh `print` tiếng Việt có thể làm sập chương trình (`UnicodeEncodeError`). `backend.app`, `backend.ingest` và `backend.cap_quyen` đã tự đặt đầu ra sang UTF-8 (`backend/ma_hoa_dau_ra.py`), nhưng khi chạy dịch vụ / ghi log vẫn nên đặt thêm biến môi trường cho chắc:

```powershell
$env:PYTHONIOENCODING = "utf-8"
uvicorn backend.app:app --port 8000 *> log-may-chu.txt
```

Mở file log bằng trình soạn thảo đọc được UTF-8.

#### Cache và hàng đợi (Task 22)

Model chạy trên một GPU nên mỗi lúc chỉ trả lời được 1–2 câu. Luồng hỏi `POST /api/ask` (`{cau_hoi, che_do}`):

1. **Câu cấp cứu** (vd. "đau ngực khó thở"): trả cảnh báo 115 ngay, không qua cache, không xếp hàng, kể cả khi hàng đợi đầy.
2. **Câu đã có trong cache** (cùng câu hỏi + cùng chế độ): trả ngay, `tu_cache: true`, không gọi model.
3. **Câu còn lại** xếp hàng: trả ngay `trang_thai: "dang_cho"` (hoặc `"dang_xu_ly"`), `ma_yeu_cau`, `vi_tri` (1 = người tiếp theo, 0 = đang được trả lời) và `thoi_gian_cho_uoc_tinh_giay`. Gọi `GET /api/ask/{ma_yeu_cau}` (trang hỏi đáp tự gọi mỗi 2 giây) tới khi `trang_thai` là `"xong"` (có câu trả lời) hoặc `"loi"`. Kết quả giữ 10 phút; quá hạn hoặc mã lạ trả 404.

Câu hỏi rỗng hoặc dài quá 1000 ký tự trả 400. Có quá 50 câu đang chờ thì trả 503 "Đang có quá nhiều người hỏi cùng lúc" kèm header `Retry-After: 30`. Cùng câu + cùng chế độ đang chờ thì dùng chung một yêu cầu (model chỉ trả lời một lần).

Quy tắc cache:

- Khoá = phiên bản cache + câu hỏi đã chuẩn hoá (chữ thường, bỏ dấu câu, gộp khoảng trắng, **giữ dấu tiếng Việt**) + chế độ + dấu vân tay SHA-256 nội dung các file JSON dữ liệu (`benh_ly.json`, `thao_duoc.json`, `thuc_an.json`, `kien_thuc.json` trong `DONG_Y_DATA_DIR`). Không bỏ dấu tiếng Việt vì "ba" / "bà" / "bá" là các chữ khác nhau. Khoá được tính trước khi bắt đầu trả lời và dùng đúng khoá đó khi ghi, nên dữ liệu đổi trong lúc model đang trả lời (kể cả ingest chạy ở tiến trình riêng) thì câu trả lời cũ không được dùng lại. Không đọc được file JSON thì không dùng cache.
- Chỉ lưu câu trả lời có nguồn sách và không cần hỏi thêm. Không lưu cảnh báo cấp cứu, câu "chưa tìm thấy trong sách" hay "máy chủ đang bận".
- Duyệt / từ chối / sửa (trang admin), chạy `python -m backend.ingest` và khởi động lại máy chủ đều xoá toàn bộ cache. Câu trả lời bắt đầu tính trước lúc xoá mà xong sau lúc xoá sẽ không được lưu. Xoá cache lỗi thì cache tạm tắt cho tới lần xoá thành công.
- Cache hết hạn sau 7 ngày, giữ tối đa 2000 câu.

Chỉ chạy **một** tiến trình máy chủ (`uvicorn` mặc định 1 worker). Hàng đợi nằm trong bộ nhớ của tiến trình đó; chạy nhiều worker thì mỗi worker có hàng đợi riêng và có thể gọi model chồng nhau.

### 2. Frontend

Mở bằng HTTP server (không mở file trực tiếp bằng `file://`):

```bash
cd tra-cuu-dong-y/frontend
python -m http.server 3000
```

- Trang hỏi đáp: <http://localhost:3000/index.html>
- Trang thầy thuốc duyệt: <http://localhost:3000/admin.html> (đăng nhập ở trang hỏi đáp trước)

Frontend gọi API ở `http://localhost:8000`, nên hiện chỉ dùng được trên chính máy chủ. Muốn cho điện thoại khác dùng phải làm Task 24 (frontend và API cùng một địa chỉ, chạy HTTPS để mic hoạt động).

### 3. Cấp vai trò thầy thuốc

Người dùng tự đăng ký trên trang hỏi đáp, sau đó người quản trị máy chủ chạy:

```bash
python -m backend.cap_quyen --phone <số điện thoại> --role bac_si
```

Không có API nào tự nâng quyền.

### 4. Kiểm thử

```bash
pip install -r backend/requirements-dev.txt
python -m pytest tests
node --check frontend/app.js
node --check frontend/admin.js
```

`node --check` phải chạy riêng từng file: viết `node --check a.js b.js` thì chỉ `a.js` được kiểm tra.

Test dùng thư mục dữ liệu, DB và vector tạm, không đụng `data/` thật, không cần Ollama hay tải model.

## Tiến độ theo PLAN.md

- Task 1–18: nền tảng, backend lõi, RAG có nguồn, độ sâu theo chế độ, cảnh báo cấp cứu, giọng nói, đăng nhập, hồ sơ, PWA — xong
- Task 19 (19.0 / 19A / 19B / 19C / 19D): vai trò, nhật ký, kho JSON, API duyệt / sửa, khoá thao tác — xong
- Task 20 / 20A: giao diện admin duyệt — xong
- Task 20B / 20C: số phiên bản chặn form cũ ghi đè, xem theo trạng thái, mở lại bản đã duyệt / từ chối để sửa, chữ tối thiểu 18px — xong
- Task 20D: log tiếng Việt UTF-8 trên Windows; thuốc / món ăn mất `verified` thì bệnh đã duyệt liên quan về chờ duyệt — xong
- Task 20E: chỉ hạ bệnh khi thuốc mất `verified`; món ăn không làm bệnh về chờ duyệt — xong
- Task 21A: mở rộng schema thuốc (tính, vị, quy kinh, nhóm, bộ phận dùng, chủ trị, chế biến) và loại kiến thức nền — xong
- Task 21: nhập dữ liệu thật từ sách — chờ trích xuất theo nhóm và thầy thuốc duyệt
- Task 22A / 22B / 22C / 22D: cache câu trả lời (khoá gắn với dấu vân tay dữ liệu), hàng đợi gọi model, giao diện chờ — xong
- Task 23–24: quyên góp, triển khai — chưa làm

## Dữ liệu hiện có

- Bệnh lý: Mất ngủ (BL001), Cảm lạnh (BL002)
- Thảo dược: Bạc Hà (TD001), Đương Quy (TD002)
- Món ăn: TA001–TA005 (Rau má, Gừng, Lê, Đỗ Phụ, Cà chua)

Đây chỉ là dữ liệu MẪU, tất cả đang `pending`, chưa có nguồn sách và trang thật — chưa được dùng để trả lời. Tên bài thuốc / liều lượng trong dữ liệu mẫu chưa được kiểm chứng.

## Công nghệ sử dụng

- Python 3, FastAPI, Uvicorn, SQLAlchemy + SQLite, JWT, bcrypt, Fernet
- Ollama: Qwen3:8b (trả lời); sentence-transformers: BGE-M3 (embedding); faster-whisper (giọng nói)
- ChromaDB (vector store)
- HTML5, CSS3, JavaScript ES6 (PWA)

## Lưu ý y tế

Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị. Vui lòng hỏi ý kiến thầy thuốc trước khi dùng.

## Tác giả

Nguyễn Dương Jason — hệ thống tra cứu đông y / thuốc nam.
