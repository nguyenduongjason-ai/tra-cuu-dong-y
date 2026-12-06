# Hệ Thống Tra Cứu Y Học Cổ Truyền

Hệ thống tra cứu Y học cổ truyền giúp người dùng tìm hiểu gốc rễ bệnh lý và cách điều trị theo học thuyết Tạng Tượng, Âm Dương Ngũ Hành.

## Tính Năng

- Tra cứu bệnh lý theo triệu chứng (mất ngủ, cảm lạnh, v.v.)
- Tra cứu thảo dược theo tên và công dụng
- Phân tích gốc rễ bệnh lý theo học thuyết Y học cổ truyền
- Hiển thị bài thuốc và cách dùng chi tiết

## Cấu Trúc Dự Án

```
y-hoc-co-truyen-system/
├── index.html          # Giao diện chính
├── style.css           # CSS cho giao diện
├── system_loader.js    # Tải dữ liệu bệnh lý và thảo dược
├── system_functions.js # Các hàm xử lý chính
├── system_main.js      # Hàm main và xử lý chatbot
├── benh_ly.json        # Dữ liệu bệnh lý
└── thao_duoc.json      # Dữ liệu thảo dược
```

## Cách Sử Dụng

1. Mở file `index.html` trong trình duyệt web
2. Nhập các triệu chứng như: "Tôi bị mất ngủ", "Cảm lạnh nên dùng thuốc gì"
3. Hệ thống sẽ trả lời dựa trên dữ liệu Y học cổ truyền

## Dữ Liệu

Hệ thống đã bao gồm dữ liệu mẫu cho:
- Bệnh lý: Mất ngủ, Cảm lạnh
- Thảo dược: Bạc Hà, Đương Quy

## Công Nghệ Sử Dụng

- HTML5
- CSS3
- JavaScript ES6
- JSON data format

## Yêu Cầu Hệ Thống

- Trình duyệt web hỗ trợ JavaScript (Chrome, Firefox, Edge)
- Kết nối internet để tải dữ liệu (nếu có)

## Tác Giả

Nguyễn Dương Jason - Phát triển hệ thống tra cứu Y học cổ truyền