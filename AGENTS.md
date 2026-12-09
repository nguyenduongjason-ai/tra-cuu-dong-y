# Hướng dẫn làm việc trong tra-cuu-dong-y

- Dùng [coding level 2](docs/codex-coding-level.md) khi giải thích thay đổi. Tra [README](README.md) để chạy ứng dụng và đối chiếu dữ liệu. Dùng [PLAN.md](PLAN.md) để xem thiết kế và tiến độ, đối chiếu mã nguồn và test khi tài liệu mô tả khác hành vi hiện tại.

## Dữ liệu và hỏi đáp

- Sửa dữ liệu nguồn trong `data/*.json`. ChromaDB là chỉ mục dựng lại bằng [ingest](backend/ingest.py). Khi nhập bản ghi từ sách, giữ ID ổn định, đối chiếu các ID liên kết, ghi tên sách và trang, rồi để trạng thái `pending` cho thầy thuốc duyệt. Trường cũ `bai_thuoc_id` ở bản ghi bệnh chứa ID vị thuốc (`TD...`), còn bài thuốc liên kết về bệnh qua `benh_id`.
- Khi sửa [luồng hỏi đáp](backend/rag.py), giữ kiểm tra dấu hiệu cấp cứu trước khi tra nguồn và gọi model. Giữ nguồn đã duyệt và trích dẫn cho câu trả lời. Các trang OCR chưa thẩm định chỉ được dùng làm gợi ý tra cứu.
- Khi sửa luồng duyệt, đi qua [API quản trị](backend/admin.py) và [lớp ghi dữ liệu](backend/du_lieu.py). Giữ quyền ghi của `bac_si`, quyền xem của `admin` và kiểm tra `phien_ban_du_kien` để form cũ nhận HTTP 409 trước khi dữ liệu bị ghi đè.
- Sao lưu trước khi đổi schema hoặc dữ liệu trong cơ sở dữ liệu. Giữ khóa ứng dụng, dữ liệu người dùng, SQLite, chỉ mục vector và audio tải lên ngoài commit.

## Kiểm chứng thay đổi

- Chạy từ thư mục gốc. Với backend, chạy `python -m pytest tests/<tệp-test-liên-quan>.py` trước, rồi mở rộng sang `python -m pytest tests` khi đụng hợp đồng dùng chung. Dùng [fixture hiện có](tests/conftest.py) để cô lập kho JSON, SQLite và vector khỏi dữ liệu thật.
- Khi sửa JavaScript, chạy `node --check` riêng cho từng tệp đã sửa. Khi sửa cách gọi API, đối chiếu cả [trang hỏi đáp](frontend/app.js) và [trang quản trị](frontend/admin.js), rồi kiểm tra thiết lập local và cùng origin theo README.
