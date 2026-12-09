# Khôi phục API hỏi đáp khi cache đang phát triển

Router quản trị import module cache có lỗi cú pháp tại dòng 18, khiến FastAPI không import được. Kiểm tra SQLite trên cơ sở dữ liệu tạm trong bộ nhớ cũng xác nhận lệnh thêm cột với `DEFAULT CURRENT_TIMESTAMP` lỗi khi bảng đang có dữ liệu.

Tạm rút phần gọi cache khỏi API, luồng duyệt, ingest và danh sách nâng cấp SQLite. [Bản vá tích hợp](../task-22-cache-integration.patch) lưu chính xác phần đã rút. Mã cache, hàng đợi, model và các bài test đang phát triển vẫn có trong workspace.

Import backend với BGE-M3 thật thành công. FastAPI TestClient gọi `POST /api/ask` và nhận HTTP 200 khi kho thử nghiệm chưa có nguồn. Pytest toàn bộ dừng khi thu thập `tests/test_22a.py` vì lỗi cú pháp của module cache.
