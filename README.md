# Hệ Thống Tra Cứu Y Học Cổ Truyền

Hệ thống tra cứu Y học cổ truyền giúp người dùng tìm hiểu gốc rễ bệnh lý và cách điều trị theo học thuyết Tạng Tượng, Âm Dương Ngũ Hành.

## Tính Năng

- Tra cứu bệnh lý theo triệu chứng (mất ngủ, cảm lạnh, sốt, ho, ...)
- Tra cứu thảo dược theo tên và công dụng
- Tra cứu bài thuốc
- Chatbot tư vấn: gõ triệu chứng hoặc tên thảo dược, hệ thống trả về gốc rễ bệnh lý, phương dược, cách dùng và nguồn trích dẫn

## Cách Chạy

Dữ liệu được tải bằng `fetch()`, nên **không mở `index.html` trực tiếp bằng `file://`** (trình duyệt sẽ chặn fetch). Chạy bằng HTTP server:

```bash
cd tra-cuu-dong-y
python -m http.server 8000
```

Rồi mở trình duyệt vào <http://localhost:8000>.

## Cấu Trúc Dự Án

```
tra-cuu-dong-y/
├── index.html          # Giao diện chính (chỉ load 3 file JS dưới đây)
├── style.css           # CSS cho giao diện
├── system_loader.js    # Tải benh_ly.json và thao_duoc.json bằng fetch()
├── system_functions.js # Tìm kiếm chung, định dạng câu trả lời
├── system_main.js      # Khởi tạo, chatbot, danh sách tra cứu, điều hướng
├── benh_ly.json        # Dữ liệu bệnh lý
├── thao_duoc.json      # Dữ liệu thảo dược
└── README.md
```

## Định Dạng Dữ Liệu

- `benh_ly.json`: `{ "disease_database": { "version": "1.0", "records": [...] } }`.
  Mỗi bệnh lý có: `id`, `name`, `description`, `symptoms[]`, `root_cause` (tạng tượng, âm dương ngũ hành, khí huyết chuyển hóa), `treatment_principle`, `formula` (tên bài thuốc, danh sách thảo dược kèm liều lượng, cách dùng), `source`, `related_diseases`.
- `thao_duoc.json`: `{ "herb_database": { "version": "1.0", "records": [...] } }`.
  Mỗi thảo dược có: `id`, `name`, `latin_name`, `category`, `properties` (tính, vị, kinh mạch, công dụng), `composition`, `usage` (cách dùng, liều lượng, lưu ý), `benefits[]`, `side_effects[]`, `source`, `related_herbs`.

Muốn thêm bệnh lý hay thảo dược mới, chỉ cần thêm một bản ghi vào file JSON tương ứng, không cần sửa code JS.

## Cách Tìm Kiếm Hoạt Động

- Câu hỏi được chuẩn hóa về chữ thường và bỏ dấu tiếng Việt, nên "cam lanh", "Cảm Lạnh", "cảm lạnh" đều khớp nhau.
- Hệ thống chấm điểm mọi bản ghi: khớp tên bệnh / tên thảo dược được điểm cao nhất, rồi đến triệu chứng, công dụng, lợi ích. Trả về tất cả kết quả khớp, xếp theo điểm giảm dần.
- Ví dụ: "mất ngủ" → Mất ngủ (BL001); "cảm lạnh", "sốt", "ho" → Cảm lạnh (BL002); "Bạc Hà" → Bạc Hà (TD001); "Đương Quy" → Đương Quy (TD002).

## Dữ Liệu Hiện Có

- Bệnh lý: Mất ngủ, Cảm lạnh
- Thảo dược: Bạc Hà, Đương Quy

## Công Nghệ Sử Dụng

- HTML5
- CSS3
- JavaScript ES6 (fetch, async/await)
- JSON data format

## Yêu Cầu Hệ Thống

- Trình duyệt web hỗ trợ JavaScript (Chrome, Firefox, Edge)
- Python 3 (để chạy `python -m http.server`) hoặc bất kỳ HTTP server tĩnh nào

## Lưu Ý Y Tế

Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị. Vui lòng hỏi ý kiến thầy thuốc trước khi dùng.

## Tác Giả

Nguyễn Dương Jason - Phát triển hệ thống tra cứu Y học cổ truyền
