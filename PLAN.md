# PLAN.md — Tra cứu Đông y / Thuốc nam — AI hỏi đáp giọng nói + chữ

> Repo: `nguyenduongjason-ai/tra-cuu-dong-y` — nhánh `master` (không phải `main`).
> Hiện trạng (cập nhật sau Task 20): xong Task 1–20. Backend FastAPI + RAG + đăng nhập + admin duyệt chạy được; frontend PWA ở `frontend/index.html` (hỏi đáp) và `frontend/admin.html` (thầy thuốc duyệt). Dữ liệu vẫn chỉ là MẪU: 2 bệnh (Mất ngủ, Cảm lạnh), 2 vị thuốc (Bạc Hà, Đương Quy), 5 món ăn, tất cả `pending`, chưa có nguồn sách/trang thật nên chưa được duyệt.
> Mục tiêu v1: web dùng như app trên điện thoại, hỏi bằng giọng nói + gõ chữ, AI trả lời từ kho sách đã kiểm tra, chạy local trên RTX 3060 12GB, máy mở liên tục.

## Quy tắc chung cho Cline (Qwen3-Coder 30B, ngữ cảnh 65.000 tokens)

- Làm đúng 1 Task rồi dừng, commit + push `master`, rồi mới làm Task tiếp theo.
- Mỗi Task chỉ sửa tối đa 1–3 file, không sửa file ngoài danh sách của Task đó.
- Trước mỗi Task: `git checkout master && git pull origin master`.
- Không force-push, không đổi tên model, không bỏ `verification_status`, không bỏ disclaimer.
- Mọi câu trả lời về sức khỏe phải có nguồn sách, nếu không có trong sách thì hỏi lại, không bịa.

## Tổng quan kiến trúc

1. Người dùng mở PWA trên điện thoại, tự chọn chế độ (người dân / người lớn tuổi / người học-làm đông y), hỏi bằng chữ hoặc giọng nói.
2. Frontend gửi chữ hoặc file âm thanh lên FastAPI trên máy RTX 3060, Whisper chuyển giọng nói thành chữ tiếng Việt.
3. Backend nhúng câu hỏi bằng BGE-M3, tìm đoạn sách liên quan trong vector store, chỉ lấy đoạn có `verification_status = verified`.
4. Qwen3:8b qua Ollama tổng hợp câu trả lời theo chế độ người dùng, kèm nguồn sách, tên khoa học, hình cây thuốc, món nên ăn/kiêng.
5. Câu trả lời + lịch sử lưu vào SQLite trên máy chủ, người dùng đăng nhập tùy chọn để xem lại hồ sơ và lịch sử của mình.

### Nơi lưu dữ liệu (đã chốt ở Task 19)

- **JSON trong `data/` là nguồn gốc duy nhất** của bệnh / thuốc / món ăn / kiến thức nền (`benh_ly.json`, `thao_duoc.json`, `thuc_an.json`, `kien_thuc.json`). Mọi thay đổi nội dung và trạng thái duyệt đều ghi vào JSON trước.
- **Vector (ChromaDB `data/vector_db/`) chỉ là bản dựng lại từ JSON**, không sửa tay. Sau mỗi thao tác duyệt/sửa, backend dựng lại chunk liên quan; lỗi thì gỡ chunk đó và báo, chạy lại `python -m backend.ingest` để dựng toàn bộ.
- **SQLite (`data/app.db`) chỉ giữ** người dùng, vai trò, nhật ký thao tác (`audit_log`) — KHÔNG giữ nội dung y học. Ngoại lệ: cache câu trả lời (`AnswerCache`, Task 22A) lưu câu trả lời đã có nguồn sách, không gắn người hỏi, tự xoá khi dữ liệu đã duyệt đổi. Bảng lịch sử hỏi đáp (`History`) mới có model, **chưa được ghi hay đọc**; lịch sử làm ở một task riêng.
- Mọi thao tác ghi JSON + vector chạy trong một khoá chung (`du_lieu.khoa_thao_tac()`, có khoá file), kể cả khi chạy `python -m backend.ingest` ở tiến trình khác.

### Quy tắc duyệt dữ liệu (đã làm ở Task 19C/19D)

- Chỉ vai trò `bac_si` được duyệt, từ chối và sửa. Vai trò `admin` chỉ xem danh sách chờ duyệt. Người dân gọi API admin bị 403.
- Vai trò không tự nâng được qua API; cấp quyền chỉ bằng lệnh `python -m backend.cap_quyen` trên máy chủ. Không hardcode tài khoản.
- Muốn `verified` phải có `ten`, `nguon_sach` không rỗng và `trang` là số nguyên > 0.
- Bệnh chỉ được duyệt khi mọi bài thuốc nó trỏ tới (`bai_thuoc_id`) đã tồn tại và đã `verified`.
- Sửa nội dung thì bản ghi quay về `pending`, phải duyệt lại. Từ chối bắt buộc ghi lý do.
- `bac_si` mở lại được bản `verified` hoặc `rejected` để sửa (Task 20B/20C); lưu xong quay về `pending`.
- Mỗi bản ghi có `phien_ban`; duyệt / từ chối / sửa phải gửi `phien_ban_du_kien` khớp phiên bản hiện tại, không khớp trả 409 và không ghi gì (kiểm tra nằm trong khoá). Thành công thì tăng 1, audit ghi `phien_ban_cu` / `phien_ban_moi`.
- Mỗi thao tác ghi `audit_log` trước khi đổi dữ liệu; không ghi được nhật ký thì không đổi gì.
- Thuốc đang `verified` bị sửa hoặc từ chối thì mọi bệnh đang `verified` có thuốc đó trong `benh.bai_thuoc_id` về `pending` trong cùng khoá, phiên bản bệnh tăng 1 (Task 20D/20E). JSON bệnh ghi trước JSON thuốc, rồi mới dựng vector. Audit của thao tác chính và kết quả API có `benh_bi_ha`. Duyệt lại thuốc KHÔNG tự duyệt lại bệnh; thầy thuốc duyệt bệnh riêng.
- Bệnh cần mọi thuốc liên kết đã `verified` mới duyệt được. Món ăn là phần bổ trợ: không phải điều kiện duyệt bệnh, và sửa / từ chối món ăn KHÔNG làm bệnh về `pending` (API vẫn trả `benh_bi_ha: []`). Đoạn văn của bệnh chỉ đưa vào món ăn đã `verified`, nên món ăn bị sửa / từ chối tự biến khỏi đoạn văn bệnh khi dựng lại vector (Task 20E).

## Tiến độ

| Task | Nội dung | Trạng thái |
|---|---|---|
| 1–18 | Nền tảng, backend lõi, RAG, giọng nói, đăng nhập, hồ sơ, PWA | ✅ Xong |
| 19.0 | Disclaimer do backend tự gắn, sửa lỗi nhỏ trước khi làm admin | ✅ Xong |
| 19A | Vai trò người dùng (`role`) + bảng `audit_log` + lệnh cấp quyền | ✅ Xong |
| 19B | Kho dữ liệu JSON (`backend/du_lieu.py`) + đồng bộ vector theo bản ghi | ✅ Xong |
| 19C | API admin: danh sách chờ duyệt, duyệt / từ chối, sửa | ✅ Xong |
| 19D | Khoá thao tác, siết điều kiện duyệt, chỉ `bac_si` duyệt | ✅ Xong |
| 20 / 20A | Giao diện `frontend/admin.html`, nút 18px, hiện trường `hinh` | ✅ Xong |
| 20B | Số phiên bản chặn form cũ ghi đè (409), `GET /api/admin/ban-ghi` lọc theo trạng thái | ✅ Xong |
| 20C | Admin lọc trạng thái, mở lại bản đã duyệt / từ chối để sửa, chữ tối thiểu 18px | ✅ Xong |
| 20D | Log tiếng Việt UTF-8 trên Windows; thuốc / món ăn mất `verified` thì bệnh đã duyệt liên quan về chờ duyệt | ✅ Xong |
| 20E | Chỉ hạ bệnh khi thuốc mất `verified`; món ăn không làm bệnh về chờ duyệt | ✅ Xong |
| 21A | Mở rộng schema thuốc + loại kiến thức nền `kien_thuc` | ✅ Xong |
| 21 | Nhập dữ liệu thật từ sách | ⏳ Chờ trích xuất theo nhóm + thầy thuốc duyệt (xem Task 21) |
| 22A | Cache câu trả lời (khoá = câu hỏi chuẩn hoá giữ dấu + chế độ), xoá khi dữ liệu đổi | ✅ Xong |
| 22B | Hàng đợi gọi model: tối đa 50 câu chờ, 1–2 luồng, `GET /api/ask/{ma}` lấy kết quả | ✅ Xong |
| 22C | Trang hỏi đáp hiện vị trí / thời gian chờ, tự lấy kết quả; tài liệu | ✅ Xong |
| 22D | Khoá cache gắn dấu vân tay SHA-256 nội dung 3 file JSON; 503 kèm `Retry-After: 30`; job xong/lỗi xoá câu hỏi gốc; không cache câu `can_hoi_them` | ✅ Xong |
| 23–24 | Quyên góp, triển khai | ⏳ Chưa làm |

Kiểm thử: `python -m pytest tests` (dùng dữ liệu tạm, không đụng `data/` thật).

## Lộ trình thực thi

### Phase 0 — Nền tảng

#### Task 1 — Dọn cấu trúc thư mục, giữ bản tĩnh chạy được

- **Mục tiêu:** Tạo khung thư mục backend/frontend/data mà không làm hỏng web tĩnh hiện tại.
- **File cần tạo/sửa:** `README.md`, `.gitignore`, `backend/requirements.txt`
- **Chi tiết kỹ thuật:** Thư mục `backend/`, `frontend/`, `data/`, `data/images/`; `requirements.txt` gồm `fastapi, uvicorn, sqlalchemy, pydantic, python-multipart, passlib[bcrypt], cryptography, faster-whisper, chromadb, sentence-transformers`; `.gitignore` bỏ qua `*.db, __pycache__, .env, data/vector_db/, uploads/`; `README.md` ghi cách chạy bản tĩnh cũ `python -m http.server 8000`.
- **Tiêu chí nghiệm thu (Test):** `python -m http.server 8000` mở `http://localhost:8000` vẫn thấy 2 bệnh / 2 thuốc cũ; `ls backend frontend data` đủ 3 thư mục.

#### Task 2 — Chuẩn hoá dữ liệu mẫu 2 bệnh / 2 thuốc thành kho dữ liệu

- **Mục tiêu:** Chuyển dữ liệu JSON hiện tại sang định dạng chuẩn có nguồn và trạng thái kiểm tra.
- **File cần tạo/sửa:** `data/benh_ly.json`, `data/thao_duoc.json`, `data/thuc_an.json`
- **Chi tiết kỹ thuật:** Mỗi bệnh: `{id: str, ten: str, ten_khoa_hoc: str, trieu_chung: str[], mo_ta: str, bai_thuoc_id: str[], nen_an: str[], nen_kieng: str[], nguon_sach: str, trang: int, verification_status: "verified"|"pending", hinh: str}`; mỗi thuốc: `{id, ten, ten_khoa_hoc, ten_han_viet, tac_dung, cach_dung, lieu_luong, luu_y, nguon_sach, verification_status, hinh}`; `thuc_an.json` mới, 5 món mẫu có `{ten, nen_an_cho_benh_id: str[], nen_kieng_cho_benh_id: str[], ghi_chu}`; giữ nguyên BL001, BL002, TD001, TD002, đặt `verification_status: "pending"` cho đến khi thầy thuốc duyệt.
- **Tiêu chí nghiệm thu (Test):** `python -c "import json; print(len(json.load(open('data/benh_ly.json'))['disease_database']['records'])); print(len(json.load(open('data/thao_duoc.json'))['herb_database']['records']))"` ra `2` và `2`; `python -m json.tool data/benh_ly.json > /dev/null` không lỗi.

### Phase 1 — Database / Backend lõi

#### Task 3 — Database SQLite và model người dùng

- **Mục tiêu:** Tạo database và bảng người dùng có lưu hồ sơ và địa chỉ mã hoá.
- **File cần tạo/sửa:** `backend/database.py`, `backend/models.py`
- **Chi tiết kỹ thuật:** Dùng SQLAlchemy + SQLite `data/app.db`; `get_db() -> Session`, `Base = declarative_base()`; model `User(id: int, phone: str unique, pin_hash: str, ten: str, tuoi: int, gioi_tinh: str, dia_chi_ma_hoa: str, che_do: str, created_at: datetime)`; hàm `ma_hoa_dia_chi(dia_chi: str) -> str` và `giai_ma_dia_chi(s: str) -> str` dùng `cryptography.fernet.Fernet`, key lấy từ biến môi trường `FERNET_KEY`, không hardcode key; PIN hash bằng `passlib bcrypt`.
- **Tiêu chí nghiệm thu (Test):** `python -c "from backend.database import init_db; init_db(); print('ok')"` tạo được `data/app.db`; mở bằng `sqlite3 data/app.db ".tables"` thấy bảng `users`.

#### Task 4 — Model dữ liệu y học, lịch sử và hàng đợi

- **Mục tiêu:** Tạo các bảng dữ liệu y học, lịch sử hỏi đáp và cache câu trả lời.
- **File cần tạo/sửa:** `backend/models.py`, `backend/schemas.py`
- **Chi tiết kỹ thuật:** Thêm vào `models.py`: `Disease, Herb, Food, Book, History, AnswerCache`; `History(id, user_id: int|None, cau_hoi: str, cau_tra_loi: str, nguon: str, che_do: str, created_at)`; `AnswerCache(cau_hoi_chuan_hoa: str unique, cau_tra_loi: str, created_at)`; `Book(id, ten_sach: str, tac_gia: str, verification_status: str, nguoi_duyet: str|None)`; `schemas.py` dùng Pydantic: `AskRequest(cau_hoi: str, che_do: str, user_id: int|None)`, `AskResponse(cau_tra_loi: str, nguon: list[str], can_hoi_them: bool, canh_bao_cap_cuu: bool)`.
- **Tiêu chí nghiệm thu (Test):** `python -c "from backend.models import Base; from backend.database import engine; Base.metadata.create_all(engine); print('ok')"`; `python -m py_compile backend/models.py backend/schemas.py`.

#### Task 5 — FastAPI skeleton, health check và CORS

- **Mục tiêu:** Chạy được server FastAPI với endpoint kiểm tra sức khoẻ.
- **File cần tạo/sửa:** `backend/app.py`, `backend/requirements.txt`
- **Chi tiết kỹ thuật:** `app = FastAPI(title="tra-cuu-dong-y")`; `GET /health -> {"status": "ok"}`; CORS cho `http://localhost:8000, http://localhost:3000`; `uvicorn` chạy port `8000`; hàm `startup()` gọi `init_db()`; chưa thêm endpoint hỏi đáp ở Task này.
- **Tiêu chí nghiệm thu (Test):** `uvicorn backend.app:app --port 8000` rồi `curl http://localhost:8000/health` trả `{"status":"ok"}`.

### Phase 2 — RAG và AI local

#### Task 6 — Kiểm tra Ollama và model Qwen3:8b

- **Mục tiêu:** Máy 3060 chạy được model trả lời Qwen3:8b qua Ollama.
- **File cần tạo/sửa:** `backend/ollama_client.py`
- **Chi tiết kỹ thuật:** Hàm `chat_ollama(prompt: str, model: str = "qwen3:8b") -> str` gọi `POST http://localhost:11434/api/chat` với `{"model": "qwen3:8b", "messages": [{"role": "user", "content": prompt}], "stream": False, "options": {"temperature": 0.2, "num_ctx": 8192}}`; KHÔNG dùng `qwen3-coder:30b` để trả lời vì quá lớn cho 12GB VRAM; ghi rõ trong file: Q4_K_M ~4,68GB, tổng với ngữ cảnh 8K ~5,81GB.
- **Tiêu chí nghiệm thu (Test):** `ollama pull qwen3:8b` rồi `ollama run qwen3:8b "Chào bạn"` trả lời được tiếng Việt; `python -c "from backend.ollama_client import chat_ollama; print(chat_ollama('Bạc Hà dùng để làm gì?')[:100])"` không lỗi.

#### Task 7 — Embedding BGE-M3 và vector store

- **Mục tiêu:** Nhúng được văn bản tiếng Việt và tìm đoạn liên quan bằng vector.
- **File cần tạo/sửa:** `backend/embed.py`, `backend/vector_store.py`
- **Chi tiết kỹ thuật:** Dùng `sentence-transformers`, model `BAAI/bge-m3`; `embed(text: str) -> list[float]` trả vector 1024 chiều; `vector_store.py` dùng ChromaDB, thư mục `data/vector_db/`, collection `dong_y`, hàm `add_chunk(id: str, text: str, metadata: dict) -> None` và `search(query: str, k: int = 5) -> list[dict]`; metadata bắt buộc có `verification_status`, `nguon_sach`.
- **Tiêu chí nghiệm thu (Test):** `python -c "from backend.embed import embed; print(len(embed('mất ngủ')))"` ra `1024`; tải model `BAAI/bge-m3` lần đầu (sentence-transformers tự tải, không dùng Ollama cho embedding) thành công, không lỗi VRAM.

#### Task 8 — Ingest JSON sách thành chunk và vector

- **Mục tiêu:** Đưa dữ liệu 2 bệnh / 2 thuốc / thức ăn vào vector store, chỉ lấy dữ liệu đã kiểm tra khi trả lời.
- **File cần tạo/sửa:** `backend/ingest.py`
- **Chi tiết kỹ thuật:** Hàm `load_json(path: str) -> list[dict]`, `chunk_benh(b: dict) -> str` ghép `ten + trieu_chung + mo_ta + bai_thuoc + nen_an + nen_kieng`, `ingest_all() -> int` đọc `data/benh_ly.json`, `data/thao_duoc.json`, `data/thuc_an.json`, gọi `embed()` và `add_chunk()`; chunk nào có `verification_status != "verified"` vẫn ingest nhưng gắn metadata để bước RAG lọc ra.
- **Tiêu chí nghiệm thu (Test):** `python -m backend.ingest` in ra số chunk > 0; chạy lại lần 2 không tạo trùng (kiểm tra bằng số chunk không tăng gấp đôi).

#### Task 9 — RAG hỏi đáp lõi, có nguồn và hỏi lại khi không có trong sách

- **Mục tiêu:** Trả lời được câu hỏi chữ từ kho sách, kèm nguồn, không bịa khi không tìm thấy.
- **File cần tạo/sửa:** `backend/rag.py`, `backend/app.py`
- **Chi tiết kỹ thuật:** Hàm `ask_rag(cau_hoi: str, che_do: str) -> AskResponse`; bước 1 `search(cau_hoi, k=5)` rồi lọc `verification_status == "verified"`; nếu không có đoạn nào: trả `cau_tra_loi = "Tôi chưa tìm thấy trong sách. Bạn có thể nói rõ hơn về triệu chứng / tên bệnh / tên thuốc không?"`, `can_hoi_them = True`; nếu có: tạo prompt RAG gồm đoạn sách + `che_do`, gọi `chat_ollama(prompt)`; prompt bắt buộc có câu: "Chỉ trả lời từ đoạn sách dưới đây, kèm tên sách và trang, không thêm kiến thức ngoài sách"; endpoint `POST /api/ask` nhận `AskRequest`, trả `AskResponse`.
- **Tiêu chí nghiệm thu (Test):** `curl -X POST http://localhost:8000/api/ask -H "Content-Type: application/json" -d '{"cau_hoi":"mất ngủ","che_do":"nguoi_dan"}'` trả JSON có `cau_tra_loi` và `nguon` không rỗng; hỏi `"bệnh xyz không có thật"` trả `can_hoi_them: true`.

#### Task 10 — Độ sâu trả lời theo nhóm người dùng

- **Mục tiêu:** Cùng một câu hỏi, người dân thường nhận câu ngắn gọn, người học-làm đông y nhận câu chi tiết có liều lượng.
- **File cần tạo/sửa:** `backend/rag.py`, `backend/prompts.py`
- **Chi tiết kỹ thuật:** `prompts.py` có dict `PROMPT_THEO_CHE_DO = {"nguoi_dan": str, "nguoi_lon_tuoi": str, "hoc_lam_dong_y": str}`; chế độ `nguoi_dan`: "Trả lời đơn giản, ngắn, kèm câu: Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị. Vui lòng hỏi ý kiến thầy thuốc."; chế độ `hoc_lam_dong_y`: "Trả lời chi tiết, có bài thuốc, liều lượng, tên khoa học, nguồn sách và trang"; `ask_rag()` chọn prompt theo `che_do`, mặc định `nguoi_dan` nếu sai giá trị.
- **Tiêu chí nghiệm thu (Test):** Gọi `/api/ask` 2 lần cùng câu `"mất ngủ"` với `che_do` khác nhau, câu trả lời cho `hoc_lam_dong_y` dài hơn và có chứa tên sách, câu cho `nguoi_dan` có chứa câu disclaimer.

#### Task 11 — Cảnh báo cấp cứu cho triệu chứng nguy hiểm

- **Mục tiêu:** Triệu chứng nguy hiểm luôn hiện cảnh báo đi viện ngay, rồi mới hỏi thêm.
- **File cần tạo/sửa:** `backend/redflag.py`, `backend/rag.py`
- **Chi tiết kỹ thuật:** `RED_FLAGS = ["đau ngực", "khó thở", "chảy máu nhiều", "ngất", "liệt", "đau bụng dữ dội"]`; hàm `kiem_tra_cap_cuu(cau_hoi: str) -> bool` kiểm tra chứa từ khóa, không phân biệt dấu và chữ hoa; nếu `True`: `AskResponse.canh_bao_cap_cuu = True`, đầu câu trả lời luôn có: "Đây có thể là dấu hiệu nguy hiểm. Hãy đi bệnh viện ngay hoặc gọi 115." rồi mới hỏi thêm triệu chứng; KHÔNG trả lời bài thuốc trước cảnh báo.
- **Tiêu chí nghiệm thu (Test):** `curl -X POST http://localhost:8000/api/ask -d '{"cau_hoi":"tôi đau ngực khó thở","che_do":"nguoi_dan"}'` trả `canh_bao_cap_cuu: true` và câu trả lời chứa `115`.

#### Task 12 — Chuyển giọng nói thành chữ bằng Whisper

- **Mục tiêu:** Người dùng nói tiếng Việt, hệ thống nhận được đúng chữ để hỏi.
- **File cần tạo/sửa:** `backend/stt.py`, `backend/app.py`
- **Chi tiết kỹ thuật:** Dùng `faster-whisper`, model `small` (mặc định, đổi sang `medium` sau nếu cần); hàm `speech_to_text(file_path: str) -> str` với `language="vi"`, trả `text: str`; endpoint `POST /api/stt` nhận `file: UploadFile` (wav/mp3/webm), lưu tạm vào `uploads/`, gọi `speech_to_text()`, xoá file tạm, trả `{"text": str}`.
- **Tiêu chí nghiệm thu (Test):** Ghi âm 5 giây nói "tôi bị mất ngủ", gửi bằng `curl -F "file=@test.wav" http://localhost:8000/api/stt`, kết quả chứa từ `mất ngủ` hoặc từ gần đúng; `python -m py_compile backend/stt.py`.

### Phase 3 — Đăng nhập và hồ sơ

#### Task 13 — Đăng nhập tùy chọn bằng số điện thoại + PIN

- **Mục tiêu:** Người dùng đăng nhập được bằng số điện thoại, không bắt buộc mới được hỏi.
- **File cần tạo/sửa:** `backend/auth.py`, `backend/app.py`
- **Chi tiết kỹ thuật:** Hàm `hash_pin(pin: str) -> str` (bcrypt), `verify_pin(pin: str, hash: str) -> bool`, `tao_token(user_id: int) -> str` (JWT, secret từ `.env`, hết hạn 7 ngày), `doc_token(token: str) -> int|None`; endpoint `POST /api/auth/register {phone, pin, ten}` và `POST /api/auth/login {phone, pin}` trả `{"token": str, "user_id": int}`; PIN bắt buộc 6 số; OTP SMS để giai đoạn sau, không làm ở Task này.
- **Tiêu chí nghiệm thu (Test):** `curl -X POST http://localhost:8000/api/auth/register -d '{"phone":"0900000001","pin":"123456","ten":"Test"}'` trả 200; đăng nhập lại bằng cùng số và PIN trả được token; nhập sai PIN trả 401.

#### Task 14 — Hồ sơ người dùng: tên, tuổi, giới tính, địa chỉ đầy đủ

- **Mục tiêu:** Người đăng nhập lưu và sửa được hồ sơ của mình, địa chỉ được mã hoá.
- **File cần tạo/sửa:** `backend/auth.py`, `backend/models.py`
- **Chi tiết kỹ thuật:** Endpoint `GET /api/me` (cần token) trả `{ten, tuoi, gioi_tinh, phone, dia_chi}` đã giải mã; `PUT /api/me {ten: str, tuoi: int, gioi_tinh: str, dia_chi: str}` kiểm tra `tuoi` 0–120, `gioi_tinh` trong `["nam", "nu", "khac"]`, `dia_chi` bắt buộc có số nhà + xã/phường + huyện + tỉnh (kiểm tra có ít nhất 3 dấu phẩy hoặc 3 phần tách nhau); địa chỉ lưu bằng `ma_hoa_dia_chi()`, không lưu dạng plain text; chỉ chính chủ xem được hồ sơ của mình.
- **Tiêu chí nghiệm thu (Test):** Đăng nhập, gọi `PUT /api/me` với địa chỉ đầy đủ số nhà, rồi `GET /api/me` trả đúng địa chỉ đó; mở `sqlite3 data/app.db "SELECT dia_chi_ma_hoa FROM users"` không thấy địa chỉ dạng chữ thường.

### Phase 4 — Frontend PWA hỏi đáp

#### Task 15 — Vỏ PWA: trang chính, CSS mobile, manifest

- **Mục tiêu:** Mở web trên điện thoại thấy giao diện lớn, rõ, dùng được như app.
- **File cần tạo/sửa:** `frontend/index.html`, `frontend/style.css`, `frontend/manifest.json`
- **Chi tiết kỹ thuật:** `index.html` có viewport, nút chọn chế độ 3 nút lớn, ô hỏi, nút mic, nút gửi, khung trả lời; `style.css` font tối thiểu 18px, nút tối thiểu 48px, màu nền sáng, tương phản cao cho người lớn tuổi; `manifest.json`: `{name: "Tra cứu Đông y", short_name: "Đông y", display: "standalone", start_url: "/", theme_color: "#2e7d32"}`.
- **Tiêu chí nghiệm thu (Test):** Mở `frontend/index.html` bằng trình duyệt điện thoại (hoặc DevTools mobile 390px), 3 nút chế độ và nút mic đều bấm được, không tràn màn hình; `python -m json.tool frontend/manifest.json` không lỗi.

#### Task 16 — Frontend hỏi đáp bằng chữ

- **Mục tiêu:** Gõ chữ hỏi, nhận được câu trả lời kèm nguồn sách trên giao diện.
- **File cần tạo/sửa:** `frontend/app.js`, `frontend/index.html`
- **Chi tiết kỹ thuật:** Hàm `guiCauHoi(cauHoi: string, cheDo: string) -> Promise<void>` gọi `fetch("/api/ask", {method: "POST", body: JSON.stringify({cau_hoi, che_do})})`; hàm `hienThiTraLoi(data: AskResponse) -> void` hiện `cau_tra_loi`, danh sách `nguon`, cảnh báo cấp cứu màu đỏ nếu `canh_bao_cap_cuu`, và câu hỏi lại nếu `can_hoi_them`; lưu `cheDo` vào `localStorage`.
- **Tiêu chí nghiệm thu (Test):** Mở web, chọn chế độ người dân, gõ `mất ngủ`, bấm gửi, thấy câu trả lời và dòng nguồn sách trong 30 giây; tắt server thì hiện thông báo lỗi, không treo trang.

#### Task 17 — Frontend giọng nói: mic, đọc lại câu trả lời

- **Mục tiêu:** Bấm mic để nói, nghe lại câu trả lời nếu người dùng bật đọc thành tiếng.
- **File cần tạo/sửa:** `frontend/app.js`, `frontend/index.html`
- **Chi tiết kỹ thuật:** Dùng `MediaRecorder` ghi âm webm, gửi lên `POST /api/stt` bằng `FormData`, lấy `text` rồi gọi `guiCauHoi()`; nút bật/tắt đọc: biến `docThanhTieng: boolean` lưu `localStorage`, nếu bật thì gọi `speechSynthesis.speak(new SpeechSynthesisUtterance(cau_tra_loi))` với `lang = "vi-VN"`; nút mic đổi màu khi đang ghi.
- **Tiêu chí nghiệm thu (Test):** Bấm mic, nói 5 giây, ô hỏi tự điền chữ đúng ý; bật đọc thành tiếng, sau khi có câu trả lời thì nghe được giọng đọc; tắt đọc thì không tự đọc.

#### Task 18 — Frontend đăng nhập và hồ sơ

- **Mục tiêu:** Người dùng đăng nhập tùy chọn, xem và sửa hồ sơ của mình trên điện thoại.
- **File cần tạo/sửa:** `frontend/app.js`, `frontend/index.html`
- **Chi tiết kỹ thuật:** Form đăng nhập `{phone, pin}` gọi `POST /api/auth/login`, lưu `token` vào `localStorage`; hàm `taiHoSo() -> Promise<void>` gọi `GET /api/me` kèm header `Authorization: Bearer <token>`; form hồ sơ `{ten, tuoi, gioi_tinh, dia_chi}` gọi `PUT /api/me`; nút đăng xuất xoá token; người chưa đăng nhập vẫn hỏi được, chỉ không thấy nút hồ sơ.
- **Tiêu chí nghiệm thu (Test):** Đăng ký số mới, đăng nhập, sửa tên và địa chỉ đầy đủ số nhà, tải lại trang vẫn thấy hồ sơ đã lưu; đăng xuất rồi vào lại thì không thấy hồ sơ.

### Phase 5 — Admin duyệt sách

#### Task 19 — API admin: danh sách chờ duyệt, duyệt, sửa ✅ (đã tách thành 19.0 / 19A / 19B / 19C / 19D)

> Bản làm thật khác mô tả gốc dưới đây: chỉ `bac_si` được duyệt (admin chỉ xem), đường dẫn là `POST /api/admin/duyet/{loai}/{id}`, `PUT /api/admin/sua/{loai}/{id}`. Xem mục "Quy tắc duyệt dữ liệu" ở trên.

- **Mục tiêu:** Thầy thuốc xem được sách/bệnh/thuốc chờ duyệt và duyệt hoặc sửa được.
- **File cần tạo/sửa:** `backend/admin.py`, `backend/app.py`
- **Chi tiết kỹ thuật:** Hàm `kiem_tra_quyen_admin(token: str) -> bool` kiểm tra `user.role` trong `["admin", "bac_si"]`; endpoint `GET /api/admin/cho-duyet` trả danh sách có `verification_status = "pending"`; `POST /api/admin/duyet/{id} {trang_thai: "verified"|"rejected", ghi_chu: str}`; `PUT /api/admin/sua/{loai}/{id}` chỉ cho role `bac_si` có quyền sửa, role chỉ duyệt thì trả 403; mọi thao tác ghi vào bảng `AuditLog {user_id, hanh_dong, doi_tuong_id, thoi_gian}`.
- **Tiêu chí nghiệm thu (Test):** Tài khoản thường gọi `GET /api/admin/cho-duyet` trả 403; tài khoản admin gọi được và thấy BL001/BL002 đang chờ duyệt; duyệt BL001 rồi gọi lại `/api/ask` với câu về mất ngủ thì câu trả lời có nguồn.

#### Task 20 — Giao diện admin duyệt sách ✅ (kèm 20A: chữ nút 18px, hiện trường `hinh` dạng chữ)

- **Mục tiêu:** Thầy thuốc duyệt sách được trên điện thoại mà không cần dùng terminal.
- **File cần tạo/sửa:** `frontend/admin.html`, `frontend/admin.js`
- **Chi tiết kỹ thuật:** `admin.html` có bảng chờ duyệt, nút Duyệt / Từ chối / Sửa; `admin.js` có hàm `taiChoDuyet() -> Promise<void>` gọi `GET /api/admin/cho-duyet`, `duyet(id: string, trang_thai: string) -> Promise<void>` gọi `POST /api/admin/duyet/{id}`; form sửa chỉ hiện khi role cho phép, nếu không thì nút Sửa bị ẩn; sau khi duyệt xong, danh sách tự tải lại.
- **Tiêu chí nghiệm thu (Test):** Đăng nhập admin, mở `frontend/admin.html`, thấy danh sách chờ duyệt, bấm Duyệt 1 mục, tải lại trang thì mục đó biến mất khỏi danh sách chờ.

### Phase 6 — Dữ liệu, chịu tải, triển khai

#### Task 21 — Mở rộng dữ liệu lên 50 bệnh / 50 thuốc, có hình và tên khoa học

- **Mục tiêu:** Kho dữ liệu bản đầu có 50 bệnh và 50 thuốc thường gặp, đã kiểm tra, có hình đúng cây.
- **File cần tạo/sửa:** `data/benh_ly.json`, `data/thao_duoc.json`, `data/thuc_an.json`
- **Chi tiết kỹ thuật:** Mỗi bản ghi mới phải đủ trường như Task 2, có `ten_khoa_hoc`, `hinh` trỏ tới `data/images/<id>.jpg`, `nguon_sach` + `trang`, `verification_status` ban đầu là `pending`; hình chỉ dùng ảnh có nguồn rõ ràng, không dùng ảnh không rõ nguồn; sau khi thêm, chạy lại `backend/ingest.py` để nạp vector.
- **Tiêu chí nghiệm thu (Test):** `python -c "import json; print(len(json.load(open('data/benh_ly.json'))['disease_database']['records']))"` ra `50`; tương tự cho thuốc ra `50`; `ls data/images | wc -l` >= 50; hỏi thử 5 bệnh mới đều trả được nguồn.
- **⛔ Đang bị chặn.** Chỉ bắt đầu khi có đủ 3 thứ: (1) sách nguồn do chủ dự án cung cấp (bản giấy chụp/scan hoặc file), (2) danh sách 50 bệnh / 50 thuốc đã được chủ dự án chốt, (3) một thầy thuốc thật nhận làm người duyệt (tài khoản `bac_si`).
- **Cách làm khi được mở:** chia thành nhiều đợt nhỏ, mỗi đợt khoảng 5 bản ghi, mỗi đợt 1 commit. Nội dung chép từ sách người dùng đưa, ghi đúng `nguon_sach` + `trang`; KHÔNG tự bịa tên khoa học, liều lượng, bài thuốc, tên sách hay số trang. Bản ghi mới luôn `pending`; chỉ thầy thuốc duyệt trên `admin.html` mới thành `verified`. Thuốc phải được nhập và duyệt trước bệnh dùng nó. Việc chép lặp lại này hợp giao cho Cline, người kiểm tra đối chiếu lại với trang sách trước khi commit.

#### Task 22 — Hàng đợi và cache cho trên 50 người cùng lúc ✅ (đã tách thành 22A cache / 22B hàng đợi / 22C giao diện + tài liệu / 22D khoá cache gắn dấu vân tay dữ liệu)

> Đã làm khác bản thiết kế ở 3 điểm: (1) chuẩn hoá câu hỏi GIỮ dấu tiếng Việt ("ba" / "bà" khác nhau); (2) hàng đợi dùng thread thay cho `asyncio.Queue` vì `ask_rag` là hàm chặn; (3) câu chưa có trong cache trả mã yêu cầu ngay, kết quả lấy bằng `GET /api/ask/{ma}`. Chi tiết ở README, mục "Cache và hàng đợi".

- **Mục tiêu:** 50 người hỏi cùng lúc không làm sập server, người sau thấy thời gian chờ.
- **File cần tạo/sửa:** `backend/queue_cache.py`, `backend/app.py`
- **Chi tiết kỹ thuật:** Hàm `chuan_hoa_cau_hoi(s: str) -> str` (chữ thường, bỏ dấu, bỏ khoảng trắng thừa); `lay_cache(cau_hoi_chuan_hoa: str) -> str|None` tra bảng `AnswerCache`; nếu có cache thì trả ngay không gọi Ollama; nếu không, đưa vào hàng đợi `asyncio.Queue(maxsize=50)`, worker xử lý tuần tự 1–2 câu cùng lúc, trả về vị trí chờ `{vi_tri: int, thoi_gian_cho_uoc_tinh_giay: int}`; ghi cache sau khi trả lời xong.
- **Bắt buộc thêm (rút ra từ Task 19):**
  - Khoá cache phải gồm cả `che_do` (cùng câu hỏi, chế độ khác nhau trả lời khác nhau), ví dụ `chuan_hoa_cau_hoi(cau_hoi) + "|" + che_do`.
  - Câu có dấu hiệu cấp cứu (`kiem_tra_cap_cuu`) đi thẳng, KHÔNG vào hàng đợi và KHÔNG đọc/ghi cache.
  - Khi dữ liệu đã duyệt thay đổi (duyệt / từ chối / sửa / chạy lại ingest) thì xoá cache, để không trả lời nội dung cũ hoặc nội dung đã bị gỡ.
- **Tiêu chí nghiệm thu (Test):** Gửi cùng câu hỏi 2 lần, lần 2 trả nhanh hơn lần 1 rõ rệt (dưới 2 giây); gửi 5 câu khác nhau cùng lúc, tất cả đều trả được kết quả, không lỗi 500; cùng câu với 2 chế độ khác nhau không dùng chung cache; câu "đau ngực khó thở" luôn trả cảnh báo 115 ngay; duyệt 1 bản ghi xong thì cache cũ bị xoá.

#### Task 23 — Quyên góp, disclaimer và trang giới thiệu

- **Mục tiêu:** Người dùng dùng miễn phí, thấy rõ nút quyên góp tùy tâm và cảnh báo y tế.
- **File cần tạo/sửa:** `frontend/index.html`, `frontend/style.css`
- **Chi tiết kỹ thuật:** Thêm footer có disclaimer: "Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị. Vui lòng hỏi ý kiến thầy thuốc trước khi dùng."; thêm mục quyên góp chỉ hiện số tài khoản / mã QR (không tích hợp thanh toán ở v1), ghi rõ "Miễn phí, quyên góp tùy tâm để duy trì máy và sách"; không thu phí mới được hỏi.
- **Tiêu chí nghiệm thu (Test):** Mở trang chính, thấy disclaimer ở footer và nút quyên góp; bấm nút quyên góp không chặn việc hỏi đáp.

#### Task 24 — Triển khai local, Cloudflare Tunnel và test nhóm nhỏ

- **Mục tiêu:** Chạy được toàn bộ hệ thống trên máy RTX 3060 và cho nhóm nhỏ người quen thử qua tên miền.
- **File cần tạo/sửa:** `README.md`, `backend/app.py`
- **Chi tiết kỹ thuật:** Chạy theo thứ tự: `ollama serve`, `ollama pull qwen3:8b`, `python -m backend.ingest` (lần đầu tự tải model nhúng `BAAI/bge-m3` qua sentence-transformers, không tải qua Ollama), `uvicorn backend.app:app --port 8000`; mở công khai bằng Cloudflare Tunnel, cấu hình quan trọng:
  ```bash
  cloudflared tunnel --url http://localhost:8000
  ```
  Ghi rõ trong `README.md`: máy phải mở liên tục, mạng ổn định, nếu máy tắt thì web tắt theo; test nhóm nhỏ: 5–10 người quen, mỗi người hỏi ít nhất 5 câu (chữ + giọng nói, cả 3 chế độ), ghi lại câu nào sai / không có trong sách để bổ sung.
- **Bắt buộc trước khi mở Tunnel:**
  - Frontend và API phải chạy CÙNG một địa chỉ (cùng origin), ví dụ FastAPI phục vụ luôn thư mục `frontend/`, hoặc một reverse proxy gom cả hai. Hiện `API_BASE = http://localhost:8000` chỉ chạy trên máy chủ, điện thoại khác sẽ không gọi được.
  - Mic (`MediaRecorder`) chỉ chạy trên HTTPS (hoặc localhost); Tunnel cung cấp HTTPS, không mở bằng http thường.
  - Đặt `JWT_SECRET`, `FERNET_KEY` thật trong biến môi trường, không commit.
  - Sao lưu định kỳ cả ba: `data/*.json` (nguồn gốc), `data/app.db` (người dùng, nhật ký), `data/vector_db/` (có thể dựng lại từ JSON nhưng lâu). Giữ khoá `FERNET_KEY` ở chỗ riêng: mất khoá là mất địa chỉ đã mã hoá.
  - Quy trình khi đang chạy: thầy thuốc duyệt/sửa trên web sẽ đổi `data/*.json` trên máy chủ. Định kỳ (ví dụ cuối ngày) xem `git diff data/`, commit với nội dung "Du lieu: duyet ..." để có lịch sử; không sửa tay JSON trên máy chủ khi server đang chạy.
- **Tiêu chí nghiệm thu (Test):** Chạy đủ 4 lệnh trên, mở web qua Tunnel trên điện thoại khác, hỏi `mất ngủ` bằng giọng nói và nhận được câu trả lời; nhóm thử gửi lại ít nhất 10 lỗi / câu hỏi chưa có để đưa vào danh sách bổ sung sách.

## Quyết định còn mở (không tự quyết, hỏi chủ dự án)

- [ ] Tên miền dùng cho Cloudflare Tunnel là gì?
- [ ] Danh sách cụ thể 50 bệnh / 50 thuốc đầu tiên là những bệnh/thuốc nào?
- [ ] Ai là thầy thuốc duyệt đầu tiên, tài khoản admin của họ là gì?
- [ ] Nhà cung cấp SMS OTP sau này dùng bên nào, hay giữ PIN 6 số lâu dài?
- [ ] Gợi ý thầy thuốc / nhà thuốc gần địa chỉ: làm ở giai đoạn sau, chưa làm ở v1.
- [x] Hai thầy thuốc cùng sửa một bản ghi → đã quyết: thêm `phien_ban`, form cũ nhận 409 (Task 20B/20C).
- [x] Mở lại bản `verified` / `rejected` để sửa → đã quyết: `bac_si` được mở lại, lưu xong về `pending` (Task 20B/20C).

## Định nghĩa hoàn thành v1

- [ ] Hỏi bằng chữ và giọng nói đều chạy, cả 3 chế độ đều trả lời đúng độ sâu.
- [ ] 50 bệnh / 50 thuốc đều có `verification_status = verified`, có hình và tên khoa học.
- [ ] Đăng nhập tùy chọn chạy, hồ sơ lưu được tên/tuổi/giới tính/địa chỉ đầy đủ, địa chỉ không lộ dạng plain text trong DB.
- [ ] Admin thầy thuốc duyệt/sửa được, có nhật ký ai làm lúc nào.
- [ ] Câu không có trong sách thì hỏi lại, không bịa; triệu chứng nguy hiểm luôn có cảnh báo 115.
- [ ] Nhóm nhỏ 5–10 người quen test xong, không còn lỗi chặn việc hỏi đáp.
