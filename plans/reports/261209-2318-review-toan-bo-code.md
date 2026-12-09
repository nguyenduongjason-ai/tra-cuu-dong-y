# Rà soát toàn bộ mã nguồn tra-cuu-dong-y (09/12/2026)

Phạm vi gồm `backend/*.py`, `frontend/*.js`, các test, khoảng 800 dòng sửa chưa commit và các tệp chưa theo dõi trên nhánh `data/nam-duoc-vi-thuoc`. Lần rà này chỉ đọc mã, không sửa gì. Claude và Codex rà độc lập với nhau. Mọi mục dưới đây đều đã được Claude đối chiếu lại với mã thật. Mục ghi "(Codex)" là do Codex phát hiện, mục ghi "(cả hai)" là do hai bên cùng phát hiện.

## Kết luận nhanh

Các rào an toàn chính vẫn hoạt động. Kiểm tra cấp cứu chạy trước khi tra nguồn, tìm kiếm chỉ lấy đoạn `verified`, form cũ bị chặn bằng HTTP 409, frontend lọc HTML trước khi hiển thị.

Rủi ro lớn nhất nằm ở độ tin của câu trả lời. Model có thể trả lời ra ngoài sách mà vẫn kèm nguồn thật. Bộ nhận diện cấp cứu còn sót cách nói khẩu ngữ. Bản patch Task 22 nếu áp nguyên trạng sẽ cho câu hỏi đi qua cache trước khi kiểm tra cấp cứu.

Về hiệu năng, mỗi request danh mục phải đọc lại khoảng 1,5 MB JSON và chạy một bước kiểm tra tốn thời gian O(n²). Còn khi không có nguồn đã duyệt, mỗi câu hỏi tốn thêm một lượt gọi model.

## Ưu tiên cao: an toàn y tế và bảo mật

1. **Câu trả lời có thể chứa nội dung ngoài sách mà vẫn kèm nguồn thật** (cả hai: `backend/rag.py:110-129`, `backend/prompts.py:4`, `backend/ollama_client.py:26-34`). Câu hỏi được chèn thẳng vào prompt (`Câu hỏi: {cau_hoi}`), không bọc bằng `json.dumps` như ở `hoi_lam_ro`. Chỉ dẫn, đoạn sách và câu hỏi lại cùng nằm trong một tin nhắn vai `user`. Chế độ `hoc_lam_dong_y` còn yêu cầu "liều lượng, tên khoa học" ngay cả khi đoạn sách không có các trường đó. Backend sau đó gắn nguyên danh sách nguồn đã truy xuất vào câu trả lời. Đề xuất:
   - đưa chỉ dẫn sang vai `system`;
   - bọc câu hỏi như dữ liệu và giới hạn độ dài;
   - sửa prompt chế độ học thành "nếu đoạn sách có";
   - với liều lượng và cách dùng, hiển thị nguyên văn trường đã duyệt thay vì để model viết lại.
2. **Bộ nhận diện cấp cứu so khớp chuỗi con** (Codex: `backend/redflag.py:4-9`, `42-46`). Câu "thở không nổi" bị bỏ sót vì danh sách chỉ có "khó thở". Câu chép từ giọng nói có dấu câu chen giữa cụm từ cũng bị sót. Ngược lại, "mãnh liệt" lại bị báo nhầm vì chứa chữ "liệt". Đề xuất chuẩn hoá dấu câu và khoảng trắng, khớp theo ranh giới từ, xin thầy thuốc bổ sung cách nói khẩu ngữ, rồi viết test xác nhận các ca đó dừng lại trước bước truy xuất.
3. **Đăng nhập không giới hạn số lần thử** (cả hai: `backend/app.py:257-264`). PIN chỉ có 10⁶ khả năng, nên dò được tài khoản `bac_si`, là tài khoản có quyền ghi dữ liệu dùng cho RAG. Ngoài ra `register` làm lộ số điện thoại nào đã có tài khoản (`app.py:243-244`). Đề xuất khoá tạm theo số điện thoại và IP sau khoảng 5 lần sai, ghi `audit_log` cho tài khoản có vai trò, và cân nhắc xác thực mạnh hơn cho `bac_si`.
4. **Có một khoảng thời gian RAG vẫn dùng nội dung vừa bị thu hồi** (Codex: `backend/admin.py:166-170`, `rag.py:97`). Luồng duyệt ghi JSON trước rồi mới đồng bộ vector, còn `search` không lấy khoá. Trong khoảng giữa hai bước, một câu hỏi đến cùng lúc vẫn nhận đoạn cũ mang nhãn `verified`. Nếu cả đồng bộ lẫn xoá chunk đều lỗi (`admin.py:67-80`), đoạn cũ sẽ ở lại mãi. Đề xuất: trước khi đưa đoạn vào prompt, kiểm lại trạng thái và `phien_ban` hiện hành của bản ghi trong JSON; nếu không khớp thì loại đoạn đó.

## Ưu tiên cao: Task 22 đang hỏng

5. **`backend/queue_cache.py` lỗi cú pháp ở dòng 18** (cả hai). Docstring không được đóng nên thân hàm bị nuốt mất, và `tests/test_22a.py` không được thu thập. Bản `plans/task-22-cache-integration.patch` cũng không áp được (`git apply --check` báo hunk ở `app.py` không khớp).
6. **Bản patch cho câu hỏi đi qua cache trước khi kiểm tra cấp cứu** (Codex: patch dòng 49-56). Patch dùng dấu `?` để quyết định có bỏ qua cache, nên câu có dấu hiệu cấp cứu nhưng không có `?` sẽ được tra cache trước. Dấu vân tay cache bỏ sót `bai_thuoc.json`, còn luồng sửa không xoá cache, nên câu trả lời cũ vẫn còn sau khi bài thuốc bị đưa về `pending`. Nhánh trả cache lại thiếu `canh_bao_cap_cuu`, nên lỗi validate ngay khi trúng cache.
7. **Schema cache đổi khoá chính nhưng không có migration** (Codex: `backend/models.py:94`). `create_all()` giữ nguyên bảng cũ, nên truy vấn theo `khoa` sẽ lỗi trên DB đang có. Muốn đổi thì phải sao lưu `data/app.db` trước, theo quy tắc của AGENTS.md.
8. **Hàng đợi và schema bản 22b không dùng được** (Codex: `backend/queue_cache22b.py:62-115`, `backend/schemas22b.py:12-25`). Hàm lấy việc xoá câu hỏi nhưng chỉ trả mã yêu cầu. Kết quả quá hạn không tự được dọn. Các thao tác không có khoá giữa các luồng. `schemas22b` coi `nguon` là danh sách object, thiếu `canh_bao_cap_cuu`, và bỏ `StrictInt`. `tests/test_22c.py` chỉ có `pass`, còn `test_22b` kiểm tra quá lỏng.

Với Task 22, đề xuất bỏ cả ba tệp `queue_cache*.py`/`schemas22b.py` cùng bản patch, rồi làm lại thành một module duy nhất. Module mới tuân thủ: kiểm tra cấp cứu luôn chạy trước cache, khoá cache gắn với phiên bản của cả bốn tệp JSON, mọi luồng ghi đều xoá cache, và mở rộng `schemas.py` thay vì tạo bản thứ hai.

## Ưu tiên trung bình: hiệu năng và triển khai

9. **Mỗi request đọc lại toàn bộ JSON** (cả hai: `backend/du_lieu.py:159-181`, `202-205`; `app.py:105`, `152`). Mỗi lần gọi `lay_danh_sach` đều parse file trong khoá rồi `deepcopy`. `/api/danh-muc?loai=thuoc` đọc cả `thao_duoc.json` (425 KB) lẫn `bai_thuoc.json` (1 MB). Bước kiểm tra trùng ID dùng `ids.count(x)` là O(n²), khoảng 1,4 triệu phép so sánh với 1.177 bài thuốc. Frontend lại xin `limit=3000` ngay khi mở trang (`frontend/app.js:134`). Đề xuất:
   - dùng `Counter` để kiểm tra trùng;
   - cache bản đã parse theo `(mtime, size)`;
   - chỉ `deepcopy` khi sắp sửa dữ liệu;
   - hạ `limit` tối đa và chia trang nhỏ ở frontend.
10. **Gọi model thừa khi không có nguồn** (cả hai: `rag.py:26-43`). Hiện cả 1.817 bản ghi đều `pending`, nên *mọi* câu hỏi đều tốn một lượt gọi qwen3:8b (tối đa 35 giây) chỉ để chọn một trong sáu câu làm rõ soạn sẵn. Luật "trang nào / sách nào" chạy *sau* lượt gọi model, nên khi Ollama lỗi thì luật này cũng không chạy. Model trả "3." thì `.get()` rơi về câu mặc định. Frontend còn một bản phân loại khác bằng regex (`frontend/app.js:365`, dùng làm dự phòng ở dòng 415). Đề xuất: phân loại bằng luật ở backend trước, chỉ gọi model khi luật không quyết được, và tách chữ số bằng `re.search(r"[1-6]", ma)`.
11. **Không giới hạn tải cho hỏi đáp** (cả hai: `app.py:167-175`, `backend/schemas.py:4-7`). `cau_hoi` không có giới hạn độ dài, lượt sinh câu trả lời chính không có `num_predict`, và không có gì chặn số lượt gọi Ollama cùng lúc. Trong khi đó GPU chỉ chạy được một model. Đề xuất: `Field(max_length=...)`, đặt `num_predict`, bọc `chat_ollama` bằng `BoundedSemaphore`, và để kiểm tra cấp cứu chạy trước khi chờ lượt.
12. **Frontend gọi API cố định ở `http://localhost:8000`** (Codex: `frontend/app.js:4`, `frontend/admin.js:6`). Khi mở trên điện thoại qua địa chỉ thật, trình duyệt gọi `localhost` của chính điện thoại, nên hỏi đáp, danh mục, micro và trang duyệt đều hỏng. Đề xuất mặc định dùng URL tương đối (cùng origin), chỉ dùng cổng riêng khi chạy phát triển.
13. **Giới hạn upload âm thanh có tác dụng muộn** (Codex: `app.py:177-229`, `backend/stt.py:27`). Multipart đã được Starlette đọc xong trước khi handler kiểm tra `Content-Length`. Tệp không phải âm thanh nhưng mang đuôi hợp lệ sẽ gây lỗi 500. Không có giới hạn thời lượng giải mã hay số lượt STT chạy cùng lúc.
14. **Model nặng được nạp không đúng lúc.** BGE-M3 được nạp ngay khi import (`backend/embed.py:5`). `stt._lay_model` không có khoá, nên hai lượt đầu có thể nạp Whisper hai lần (`stt.py:8-13`). Đề xuất nạp lười và có khoá, giống `vector_store.lay_collection`.

## Ưu tiên thấp

15. Liên kết trong danh mục tra theo tên chứ không theo ID, nên có thể mở nhầm bài trùng tên (Codex: `app.py:146-163`, `frontend/app.js:179`).
16. Còn mã cũ chưa dọn: `ingest.load_json()` không có chỗ nào gọi, các ORM `Disease`, `Herb`, `Food`, `Book`, `History` không được dùng (Codex: `backend/ingest.py:9`, `models.py:34`). `stt.py` còn `import UploadFile` thừa và chạy `makedirs` ngay lúc import.
17. Một số cách viết đã lỗi thời: `datetime.utcnow()` (`auth.py:55`), `@app.on_event` (`app.py:50`). Thiếu `JWT_SECRET` thì lỗi 500 lúc chạy thay vì báo ngay khi khởi động (`auth.py:44-48`).
18. Khoảng 800 dòng sửa trên 10 tệp và nhiều tệp mới vẫn chưa commit. Nên tách thành các đợt riêng: hỏi đáp và OCR, giao diện, rồi Task 22 làm lại. Như vậy Muse duyệt được và có điểm quay lại khi cần.

## Thứ tự đề xuất

1. Mục 18 (commit theo đợt) để có điểm quay lại. Gỡ Task 22 hỏng (mục 5-8) khỏi đợt commit.
2. Mục 1, 2, 4: an toàn câu trả lời. Đây là phần lõi của sản phẩm y tế.
3. Mục 3 và 12: làm trước khi mở máy chủ ra ngoài mạng.
4. Mục 9, 10, 11: hiệu năng. Mục 10 giảm độ trễ ngay vì toàn bộ dữ liệu đang chờ duyệt.
5. Làm lại Task 22 theo các ràng buộc ghi ở cuối phần Task 22.
6. Các mục còn lại.

## Câu hỏi còn mở

- Chưa chạy được `pytest` vì hook của plugin chặn đường dẫn `.venv`. Cần chạy `.venv\Scripts\python -m pytest tests` để biết test nào đang đỏ ngoài `test_22a`.
- Máy chủ đã mở ra ngoài mạng chưa? Nếu rồi thì mục 3 và 12 là việc gấp.
- Danh sách dấu hiệu cấp cứu cần thầy thuốc bổ sung cách nói khẩu ngữ (mục 2). Claude không tự thêm vào.
