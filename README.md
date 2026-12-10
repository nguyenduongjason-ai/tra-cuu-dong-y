# Nam Y Trúc Lâm — Tra cứu Nam dược / Thuốc nam — AI hỏi đáp giọng nói + chữ

Web/app tra cứu đông y và thuốc nam: người dùng hỏi bằng giọng nói hoặc gõ chữ, hệ thống tìm trong kho sách đã được thầy thuốc duyệt rồi trả lời bằng AI, chạy local trên máy RTX 3060 12GB.

Thiết kế đầy đủ và tiến độ xem `PLAN.md` (24 Task, 7 Phase).

## Cấu trúc thư mục

```
tra-cuu-dong-y/
├── PLAN.md                 # Thiết kế tổng thể, quy tắc, tiến độ, lộ trình 24 Task
├── README.md
├── .gitignore
├── backend/                # FastAPI + RAG
│   ├── app.py              # FastAPI: /health, /api/ask, /api/stt, /api/auth/*, /api/me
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
│   ├── bai_thuoc.json      # Bài thuốc (phương thuốc chép từ sách)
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
- Bảng lịch sử hỏi đáp (`History`) và cache câu trả lời (`AnswerCache`) mới có model trong `backend/models.py`, **chưa được ghi hay đọc ở đâu**. Sẽ dùng từ Task 22 (cache) hoặc một task riêng (lịch sử); hiện câu hỏi / câu trả lời không được lưu.

## Định dạng dữ liệu

Dữ liệu lồng một cấp, `records` nằm trong dict con. Mỗi bản ghi phải có `id` cố định, không trùng.

- `data/benh_ly.json`: `{"disease_database": {"records": [...]}}`
  Mỗi bệnh: `{id, ten, ten_khoa_hoc, trieu_chung[], mo_ta, bai_thuoc_id[],
  nen_an[], nen_kieng[], nguon_sach, trang, verification_status, hinh}`
- `data/thao_duoc.json`: `{"herb_database": {"records": [...]}}`
  Mỗi thuốc: `{id, ten, ten_khoa_hoc, ten_han_viet, tac_dung, cach_dung,
  lieu_luong, luu_y, nguon_sach, trang, verification_status, hinh}`
- `data/thuc_an.json`: `{"food_database": {"records": [...]}}`
  Mỗi món: `{id, ten, nen_an_cho_benh_id[], nen_kieng_cho_benh_id[], ghi_chu,
  rau, nguyen_lieu[], cach_lam, ho_tro[], luu_y, nguon_sach, trang, nguon_url[], verification_status}`.
  Món lấy từ nguồn web (id `TAR...`) để `trang = 0` và ghi link trang chứa thông tin vào `nguon_url`.
  `luu_y` chứa mọi lưu ý của loại rau chính, để câu trả lời về món luôn kèm lưu ý.
- `data/duoc_lieu_doc.json`: Danh mục dược liệu độc làm thuốc (TT 42/2017/TT-BYT), chưa nối vào app.
- `data/bai_thuoc.json`: `{"prescription_database": {"records": [...]}}`
  Mỗi bài thuốc là một phương trong sách: `{id, ten, benh_id, muc_benh, chu_tri,
  thanh_phan[], vi_thuoc_id[], cach_dung, luu_y, nguon_sach, trang, verification_status}`.
  `thanh_phan` ghi vị kèm lượng như sách in; `vi_thuoc_id` là mã vị trong `thao_duoc.json`
  (nếu tra được). Đoạn văn tìm kiếm của bài thuốc chỉ lấy chữ của chính nó.

Lưu ý tên cũ: `bai_thuoc_id` trong bệnh thực chất là mã **vị thuốc** (`TD...`), không phải mã
bài thuốc. Bài thuốc trỏ về bệnh bằng `benh_id`.

`verification_status` là `pending` / `verified` / `rejected`. RAG chỉ trả lời từ bản ghi `verified`.

Mỗi bản ghi có `phien_ban` (số nguyên, bản ghi cũ thiếu trường coi là 1). Mỗi lần duyệt / từ chối / sửa thành công, phiên bản tăng 1. Trang admin gửi kèm phiên bản lúc mở form; nếu bản ghi đã bị người khác đổi trước đó, API trả 409 và không ghi gì. Không sửa tay `phien_ban`.

Điều kiện để được duyệt (`verified`): có `ten`, `nguon_sach` không rỗng, `trang` là số nguyên > 0. Riêng món ăn được thay số trang bằng `nguon_url`, là danh sách link `http`/`https` hợp lệ; câu trả lời và danh mục khi đó hiện link thay cho trang. Bệnh thì mọi bài thuốc trong `bai_thuoc_id` phải đã `verified`; bài thuốc thì phải có `chu_tri`, `cach_dung`, ít nhất một vị trong `thanh_phan`, `benh_id` trỏ tới bệnh có thật, và mọi mã trong `vi_thuoc_id` phải có trong `thao_duoc.json` (vị chưa duyệt vẫn được, vì đoạn văn bài thuốc không ghép nội dung vị). Chỉ tài khoản vai trò `bac_si` được duyệt / từ chối / sửa; `admin` chỉ xem. `bac_si` mở lại được cả bản đã duyệt hoặc đã từ chối để sửa; sửa nội dung thì bản ghi quay về `pending`.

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

### 2. Frontend

Mở bằng HTTP server (không mở file trực tiếp bằng `file://`):

```bash
cd tra-cuu-dong-y/frontend
python -m http.server 3000
```

- Trang hỏi đáp: <http://localhost:3000/index.html>
- Trang thầy thuốc duyệt: <http://localhost:3000/admin.html> (đăng nhập ở trang hỏi đáp trước)

Khi giao diện chạy riêng ở cổng 3000, frontend gọi API ở cổng 8000 của cùng máy (`localhost` hoặc IP mạng nội bộ, để thử trên điện thoại cùng Wi-Fi). Ở mọi địa chỉ khác, như bản thử trên máy ảo, frontend gọi API cùng địa chỉ với giao diện, không cần sửa `app.js`.

Để thử trên điện thoại cùng Wi-Fi, chạy máy chủ với `--host 0.0.0.0`.

Đăng nhập bị chặn tạm 15 phút (HTTP 429) khi một số điện thoại sai PIN 10 lần từ cùng một địa chỉ, sai 50 lần từ mọi địa chỉ, hoặc khi một địa chỉ thử quá 30 lần. Người ngoài dò từ một máy vì vậy không khoá được tài khoản thầy thuốc. Mỗi địa chỉ đăng ký tối đa 20 tài khoản trong 15 phút. Bộ đếm nằm trong bộ nhớ của tiến trình máy chủ, nên chạy một worker uvicorn. Sau tunnel trên chính máy chủ, địa chỉ gốc lấy từ header `CF-Connecting-IP` hoặc `X-Forwarded-For`; tunnel phải ghi đè header này, không chuyển tiếp nguyên header từ trình duyệt.

### Bản thử trên máy ảo Linux

Bản thử nằm trong `~/apps/tra-cuu-dong-y` trên máy ảo `toa-nha-vm`, từ bản Git `7208514`. Hai tệp JavaScript trong bản triển khai gọi API cùng địa chỉ với trang web. Dịch vụ `tra-cuu-dong-y` phục vụ giao diện và API tại `127.0.0.1:18420`, còn Ollama dùng `127.0.0.1:11434` với model `qwen3:8b`. Kho dữ liệu ban đầu giữ trạng thái chờ duyệt.

Chạy `sudo systemctl start tra-cuu-dong-y-tunnel` để cấp URL HTTPS tạm thời. Xem URL mới nhất bằng `sudo journalctl -u tra-cuu-dong-y-tunnel -n 40 --no-pager`. URL có thể đổi khi dịch vụ tunnel khởi động lại. Để thu hồi quyền truy cập từ Internet, chạy `sudo systemctl stop tra-cuu-dong-y-tunnel` trên máy ảo.

Khi cập nhật backend, chỉ khởi động lại `tra-cuu-dong-y.service`. Tunnel dùng `Wants=tra-cuu-dong-y.service` để giữ tiến trình và hostname hiện tại qua các lần khởi động lại app. Quick Tunnel vẫn có thể cấp hostname khác nếu chính tunnel hoặc VM khởi động lại.

Mục **Tra cứu kho sách** mở cho mọi người. Có thể tìm theo tên vị thuốc, bài thuốc, tên sách hoặc nhập số trang. Bấm tên kết quả để xem sách và trang. Khi tìm được nguồn đã duyệt phù hợp, Ollama trả lời dựa trên nguồn đó. Khi thiếu nguồn, Ollama chọn một câu hỏi làm rõ từ danh sách định sẵn. Cảnh báo cấp cứu vẫn được xử lý trước bước tìm nguồn và gọi model.

Khi thiếu đoạn đã duyệt phù hợp, Hỏi đáp cũng có thể gợi ý tối đa ba trang PDF khớp từ khóa từ hai bộ OCR, *Dược học cổ truyền* và *Nam dược thần hiệu*. Các gợi ý hiện nhãn **OCR chưa thẩm định**. PDF và văn bản OCR giữ trong `reference-library/` trên VM, ngoài thư mục web. Chạy `python -m backend.ocr_library reference-library` trong môi trường Python của app để dựng lại chỉ mục từ các tệp OCR theo trang.

Trang chính ưu tiên tra cứu trên điện thoại. Ô tìm sách nằm đầu trang, còn nút micro hiện nhãn theo trạng thái ghi âm. Whisper lọc đoạn không có lời nói. Bản chép lời được điền vào ô nhập để người dùng sửa trước khi bấm **Gửi câu hỏi**. Khi cập nhật riêng giao diện, dịch vụ đọc trực tiếp tệp trong `frontend/` trên VM. Sao lưu các tệp sắp thay, rồi kiểm tra HTML và tài nguyên mới qua link HTTPS hiện hành. Để quay lại giao diện trước bản `53fd964ede90`, dùng bản sao tại `~/apps/tra-cuu-dong-y/previous-frontend.XIxtvQ`.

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
- Task 21: nhập 50 bệnh / 50 thuốc từ sách — **bị chặn**, chờ sách nguồn, danh sách đã chốt và thầy thuốc duyệt
- Task 22–24: hàng đợi + cache, quyên góp, triển khai — chưa làm

## Dữ liệu hiện có

Chi tiết **Bài thuốc** có mục **Nội dung trong sách**. Bản ghi đã duyệt hiển thị phần chép trong kho theo từng trường có sẵn. Với bản ghi chờ duyệt, người đọc vẫn xem được thông tin thư mục và số trang để đối chiếu.

Menu trang chính gồm **Bài thuốc**, **Bữa ăn hằng ngày**, **Nam dược**, **Kho sách** và **Hỏi đáp**. Ba mục đầu đọc danh mục từ kho JSON, có tìm kiếm theo tên và phân trang. Bấm vào tên mỗi mục để xem thông tin thư mục có sẵn, như tên khác, mục trong sách, nguồn và trang. Chi tiết bài thuốc hiện tên các vị đã được liên kết trong kho. Chi tiết vị thuốc hiện tối đa tám tên bài có liên kết. Luồng tra cứu kho sách, hỏi đáp và micro nằm trong hai mục tương ứng.

- Bệnh lý: Mất ngủ (BL001), Cảm lạnh (BL002)
- Thảo dược: Bạc Hà (TD001), Đương Quy (TD002)
- Món ăn: TA001–TA005 (Rau má, Gừng, Lê, Đỗ Phụ, Cà chua)
- Món ăn từ nguồn web: TAR0101–TAR1503, 43 món từ 15 loại rau (báo Sức khỏe & Đời sống, Vinmec, Medlatec), chờ thầy thuốc duyệt. Xem `plans/reports/261210-0906-researcher-rau-mon-an-bai-thuoc.md`.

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
