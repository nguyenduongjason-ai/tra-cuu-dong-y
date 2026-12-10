# Nhập Danh mục dược liệu độc làm thuốc (TT 42/2017/TT-BYT)

Ngày 10/12/2026. Tài liệu số 1 trong danh sách lấy từ tiêu chí của Chi hội Nam Y Trúc Lâm ("phổ biến kiến thức sử dụng dược liệu an toàn").

## Kết quả

Đã chép 54 dược liệu vào `data/duoc_lieu_doc.json`: 41 dược liệu thực vật (Phụ lục I), 5 động vật (Phụ lục II) và 8 khoáng vật (Phụ lục III). Mọi bản ghi để `pending` chờ thầy thuốc duyệt.

- **Văn bản đang còn hiệu lực:** TT 42/2017 có hiệu lực từ 28/12/2017. Điều 5, trang 2 của văn bản ghi rõ TT 33/2012 hết hiệu lực từ ngày đó, nên mình không chép TT 33/2012.
- **Bản gốc:** tệp scan 10 trang, tải từ trang Cảnh giác dược tại [canhgiacduoc.org.vn](http://canhgiacduoc.org.vn/GioiThieuChung/Vanbanphapquy/vbpqview.aspx?documentid=288), lưu ở `reference-library/duoc-lieu-doc/tt-42-2017-byt-duoc-lieu-doc.pdf`. Thư mục này nằm ngoài git. Ảnh scan mang dấu nước của LuatVietnam.
- **Cách chép:** máy không có gói tiếng Việt cho Tesseract, nên Claude đọc thẳng ảnh từng trang và chép tay. Nội dung giữ nguyên văn, kể cả những chỗ bản gốc in sai.
- **Ghi số trang:** `trang` là số trang của tệp PDF (1–10), `trang_in_phu_luc` là số trang in ở đầu trang Phụ lục I (1–5). Phụ lục II và III không in số trang.
- **Chú thích:** `dau_chu_thich` giữ đúng dấu của văn bản gốc. `(*)` nghĩa là phải chế biến theo phương pháp Bộ Y tế quy định. `(**)` nghĩa là chỉ dùng ngoài. `(***)` nghĩa là chỉ bộ phận đã nêu là có độc. Toàn văn chú thích nằm ở trường `chu_thich`.

## Thầy thuốc cần soát lại

1. **Chỗ bản gốc in khác cách viết chuẩn.** Mình giữ nguyên văn và không tự sửa:
   - Cam toại: viết "sieblodianae", còn tên loài là *sieboldiana*.
   - Mã tiền: viết "Longaniaceae", đúng phải là Loganiaceae.
   - Quảng Mộc thông, Quảng Phòng kỷ: viết "Aristolochiaeae".
   - Đào nhân: viết "Prunus persicae", tên chuẩn là *P. persica*.
   - Belladon: viết "belladona".
   - Vòi voi: viết "Helitropii".
   - Thiên tiên tử: viết "nigeris".
   - Duyên phấn: viết "Ceru - situm".
2. **Cột bộ phận dùng.** Ở bản gốc, chữ Việt và chữ Latin nằm chung một ô. Mình chép liền thành một chuỗi, ví dụ "Hạt Semen Crotonis tiglii". Riêng mục Mã đậu linh có ba bộ phận, mình ngăn cách bằng dấu chấm phẩy.

## Dược liệu độc đang có trong kho thuốc Nam

Mình so tên và tên gọi khác với `data/thao_duoc.json`. Kết quả dưới đây chỉ là gợi ý, vì cùng tên chưa chắc đã cùng loài. Cột cuối là số bài thuốc Nam dược đang dùng vị đó.

| Dược liệu độc | Vị trong kho | Số bài thuốc dùng |
|---|---|---|
| Đào nhân (*) | TDN156 | 9 |
| Thạch xương bồ (*) | TDN080 (Xương bồ) | 9 |
| Duyên đơn (*) | TDN477 (Hoàng đơn) | 7 |
| Thầu dầu | TDN050 (Tỳ ma tử) | 4 |
| Thương lục (*) | TDNL35 | 2 |
| Bọ hung (*) | TDN260 (Khương lang) | 2 |
| Ngô công (*) | TDN270 | 2 |
| Lưu hoàng (*) | TDN493 | 2 |
| Hoàng nàn (*) | TDNL59 | 1 |
| Sâu ban miêu (*) | TDN253 (Ban miêu) | 1 |
| Bạch hoa xà, Thiềm tô, Toàn yết, Bàng sa, Mật đà tăng | TDN276, TDN266, TDNL76, TDN492, TDN478 | 0 |

Các vị sau cần thầy thuốc xác định loài trước khi gắn liên kết:
- **Ba đậu /nam/ (TDN223):** chưa rõ là Ba đậu (*Croton tiglium*) hay Ba đậu nam (*Jatropha curcas*).
- **Nam tinh (TDN052):** có thể là Thiên nam tinh.
- **Mộc thông (TDN079):** nếu là loài *Aristolochia* (Quảng Mộc thông) thì thuộc danh mục độc. Nếu là *Akebia* thì không.

## Việc tiếp theo (chưa làm)

1. Khai báo loại dữ liệu `duoc_lieu_doc` trong `backend/du_lieu.py`, `ingest.py` và `admin.py`, để thầy thuốc duyệt được trên trang quản trị.
2. Khi người hỏi hoặc bài thuốc nhắc tới một dược liệu độc, app hiện cảnh báo kèm nguồn "TT 42/2017/TT-BYT, trang …", chạy song song với kiểm tra cấp cứu.
3. Sau khi thầy thuốc xác nhận, gắn liên kết từ `thao_duoc` sang `duoc_lieu_doc`.
