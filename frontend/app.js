// Biến toàn cục
let currentMode = 'nguoi_dan'; // Mặc định là người dân
let docThanhTieng = false; // Mặc định không đọc thành tiếng
// Cùng origin khi giao diện và API chung một địa chỉ (máy ảo, HTTPS).
// Chạy giao diện riêng bằng `python -m http.server 3000` thì gọi API ở cổng 8000 cùng máy.
const API_BASE = location.protocol === 'http:' && location.port === '3000' ? `${location.protocol}//${location.hostname}:8000` : '';
const CAC_CHE_DO = ['nguoi_dan', 'nguoi_lon_tuoi', 'hoc_lam_dong_y'];
const CAU_CAP_CUU = "Đây có thể là dấu hiệu nguy hiểm. Hãy đi bệnh viện ngay hoặc gọi 115.";
const CAU_HOI_THEM = "Bạn có thể nói rõ hơn về triệu chứng / tên bệnh / tên thuốc không?";
const THONG_BAO_KHO_CHUA_DUYET = "Hiện chưa có tài liệu đã được thầy thuốc duyệt phù hợp với câu hỏi này.";

// DOM Elements
const questionInput = document.getElementById('questionInput');
const chatComposer = document.getElementById('chatComposer');
const micBtn = document.getElementById('micBtn');
const micStatus = document.getElementById('micStatus');
const docBtn = document.getElementById('docBtn');
const answerContainer = document.getElementById('answerContainer');
const modeButtons = document.querySelectorAll('.mode-btn');
const bookSearchForm = document.getElementById('bookSearchForm');
const bookSearchInput = document.getElementById('bookSearchInput');
const bookSearchStatus = document.getElementById('bookSearchStatus');
const bookSearchResults = document.getElementById('bookSearchResults');

function taoLienKet(ten, loai) {
    const link = document.createElement('button');
    link.type = 'button';
    link.className = 'catalog-link';
    link.textContent = ten;
    link.title = 'Bấm để mở: ' + ten;
    link.addEventListener('click', () => moTheoTen(loai, ten));
    return link;
}

function taoMucDanhMuc(record) {
    const entry = document.createElement('li');
    const details = document.createElement('details');
    details.className = 'catalog-entry';
    const title = document.createElement('summary');
    title.textContent = record.ten;
    if (record.vi_lien_ket && record.nguon_sach && record.trang) {
        const sourceTag = document.createElement('small');
        sourceTag.className = 'catalog-source-tag';
        sourceTag.textContent = 'Từ sách';
        title.append(' ', sourceTag);
    }
    const laNguonWeb = Array.isArray(record.nguon_url) && record.nguon_url.length > 0 && !record.trang;
    const fields = [
        ['Tên khác', record.ten_khac],
        ['Tên khoa học', record.ten_khoa_hoc],
        ['Rau chính', record.rau],
        ['Mục trong sách', record.muc_sach],
        [laNguonWeb ? 'Nguồn' : 'Nguồn sách', record.nguon_sach],
        ['Trang', record.trang],
        ['Link nguồn', laNguonWeb ? record.nguon_url : '', 'url'],
        ['Vị có tên trong danh mục', record.vi_lien_ket?.length ? record.vi_lien_ket : '', 'thuoc'],
        ['Bài thuốc liên quan', record.bai_lien_ket?.length ? record.bai_lien_ket : '', 'bai_thuoc'],
    ].filter(([, value]) => value);
    const body = document.createElement('div');
    body.className = 'catalog-entry-body';
    if (fields.length) {
        const list = document.createElement('dl');
        for (const [label, value, loaiLienKet] of fields) {
            const term = document.createElement('dt');
            term.textContent = label;
            const description = document.createElement('dd');
            if (loaiLienKet === 'url') {
                for (const url of value) {
                    let phan;
                    try { phan = new URL(url); } catch { continue; } // link lỗi: bỏ qua, không làm hỏng cả danh sách
                    if (phan.protocol !== 'http:' && phan.protocol !== 'https:') continue;
                    if (description.childNodes.length) description.append(document.createElement('br'));
                    const a = document.createElement('a');
                    a.href = phan.href;
                    a.target = '_blank';
                    a.rel = 'noopener noreferrer';
                    a.textContent = phan.hostname;
                    description.append(a);
                }
            } else if (loaiLienKet) {
                value.forEach((ten, i) => {
                    if (i) description.append(' · ');
                    description.append(taoLienKet(ten, loaiLienKet));
                });
            } else {
                description.textContent = value;
            }
            list.append(term, description);
        }
        body.append(list);
    } else {
        body.textContent = 'Kho hiện có tên mục. Thông tin nguồn sẽ được bổ sung khi có tài liệu.';
    }
    if (record.tong_bai_lien_ket > record.bai_lien_ket?.length) {
        const note = document.createElement('p');
        note.textContent = `Đang hiện ${record.bai_lien_ket.length} trong ${record.tong_bai_lien_ket} bài có liên kết.`;
        body.append(note);
    }
    const laMonAn = record.rau !== undefined;
    if ((record.muc_sach !== undefined && record.vi_lien_ket) || (record.bai_lien_ket && record.noi_dung_sach)
        || (laMonAn && (record.noi_dung_sach || laNguonWeb))) {
        const excerpt = document.createElement('section');
        excerpt.className = 'catalog-excerpt';
        const heading = document.createElement('h3');
        heading.textContent = laNguonWeb ? 'Nội dung từ nguồn' : 'Nội dung trong sách';
        excerpt.append(heading);
        const content = record.noi_dung_sach;
        if (content) {
            const list = document.createElement('dl');
            for (const [label, value] of [
                ['Chủ trị theo sách', content.chu_tri],
                ['Tác dụng theo sách', content.tac_dung],
                ['Thành phần theo sách', content.thanh_phan?.join('\n')],
                ['Cách dùng theo sách', content.cach_dung],
                ['Liều lượng theo sách', content.lieu_luong],
                ['Hỗ trợ', content.ho_tro?.join(', ')],
                ['Nguyên liệu', content.nguyen_lieu?.join('\n')],
                ['Cách làm', content.cach_lam],
                [laNguonWeb ? 'Lưu ý' : 'Lưu ý trong sách', content.luu_y],
            ]) {
                if (!value) continue;
                const term = document.createElement('dt');
                const description = document.createElement('dd');
                term.textContent = label;
                description.textContent = value;
                list.append(term, description);
            }
            excerpt.append(list);
        } else {
            const note = document.createElement('p');
            note.textContent = laNguonWeb
                ? 'Bấm link nguồn ở trên để đọc bài gốc. Nguyên liệu, cách làm và lưu ý sẽ hiện sau khi thầy thuốc duyệt.'
                : 'Tên mục và số trang ở trên giúp bạn đối chiếu sách gốc. Phần trích chi tiết sẽ hiện sau khi được duyệt.';
            excerpt.append(note);
        }
        body.append(excerpt);
    }
    details.append(title, body);
    entry.append(details);
    return entry;
}

const libraryButtons = document.querySelectorAll('.library-nav button');
const libraryForm = document.getElementById('libraryForm');
const libraryQuery = document.getElementById('libraryQuery');
const libraryResults = document.getElementById('libraryResults');
const libraryStatus = document.getElementById('libraryStatus');
const libraryPages = document.getElementById('libraryPages');
const libraryPrev = document.getElementById('libraryPrev');
const libraryNext = document.getElementById('libraryNext');
const libraryLabels = {
    bai_thuoc: ['Bài thuốc', 'Tìm theo tên bài thuốc'],
    mon_an: ['Bữa ăn hằng ngày', 'Tìm theo tên món ăn hoặc nguyên liệu'],
    thuoc: ['Nam dược', 'Tìm theo tên quen thuộc, tên Hán Việt hoặc tên khoa học'],
};
let librarySection = 'bai_thuoc';
let libraryOffset = 0;
let libraryRequest;
const libraryPageSize = 3000; // hiện tất cả mục trong một lượt (kho hiện ~1200 bài thuốc, ~600 vị)

async function taiDanhMuc() {
    libraryRequest?.abort();
    const request = new AbortController();
    libraryRequest = request;
    const params = new URLSearchParams({loai: librarySection, q: libraryQuery.value.trim(), offset: libraryOffset, limit: libraryPageSize});
    libraryStatus.textContent = 'Đang tải danh mục…';
    libraryResults.replaceChildren();
    libraryPages.hidden = true;
    try {
        const response = await fetch(`${API_BASE}/api/danh-muc?${params}`, {signal: request.signal});
        if (!response.ok) throw new Error('Không tải được danh mục');
        const {ket_qua, tong} = await response.json();
        if (request.signal.aborted) return;
        libraryResults.replaceChildren(...ket_qua.map(taoMucDanhMuc));
        libraryStatus.textContent = tong ? `${libraryOffset + 1}–${libraryOffset + ket_qua.length} / ${tong} mục` : 'Không tìm thấy mục phù hợp.';
        libraryPrev.disabled = libraryOffset === 0;
        libraryNext.disabled = libraryOffset + ket_qua.length >= tong;
        libraryPages.hidden = tong <= libraryPageSize;
    } catch (error) {
        if (!request.signal.aborted) libraryStatus.textContent = 'Không tải được danh mục. Vui lòng thử lại.';
    }
}

libraryButtons.forEach(button => button.addEventListener('click', () => {
    const section = button.dataset.section;
    libraryButtons.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
    document.getElementById('libraryPanel').hidden = !libraryLabels[section];
    document.getElementById('bookPanel').hidden = section !== 'kho-sach';
    document.getElementById('chatPanel').hidden = section !== 'hoi-dap';
    if (!libraryLabels[section]) {
        libraryRequest?.abort();
        return;
    }
    if (librarySection !== section) {
        libraryQuery.value = '';
        libraryOffset = 0;
    }
    librarySection = section;
    const [title, label] = libraryLabels[section];
    document.getElementById('libraryTitle').textContent = title;
    document.getElementById('libraryLabel').textContent = label;
    taiDanhMuc();
}));
async function moTheoTen(loai, ten) {
    const button = [...libraryButtons].find(item => item.dataset.section === loai);
    if (!button) return;
    button.click();
    libraryQuery.value = ten;
    libraryOffset = 0;
    await taiDanhMuc();
    const muc = [...libraryResults.querySelectorAll('details.catalog-entry')];
    const tenMuc = item => item.querySelector('summary')?.firstChild?.textContent.trim();
    const entry = muc.find(item => tenMuc(item) === ten.trim())
        || muc.find(item => tenMuc(item)?.toLowerCase() === ten.trim().toLowerCase())
        || muc[0];
    if (entry) {
        entry.open = true;
        entry.scrollIntoView({behavior: 'smooth', block: 'start'});
    }
}

libraryForm.addEventListener('submit', event => {
    event.preventDefault();
    libraryOffset = 0;
    taiDanhMuc();
});
libraryPrev.addEventListener('click', () => {
    libraryOffset = Math.max(0, libraryOffset - libraryPageSize);
    taiDanhMuc();
});
libraryNext.addEventListener('click', () => {
    libraryOffset += libraryPageSize;
    taiDanhMuc();
});
taiDanhMuc();

bookSearchForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const query = bookSearchInput.value.trim();
    if (!query) return;
    const button = bookSearchForm.querySelector('button');
    button.disabled = true;
    bookSearchStatus.textContent = 'Đang tìm trong kho sách…';
    bookSearchResults.replaceChildren();

    try {
        const params = new URLSearchParams({q: query});
        const response = await fetch(`${API_BASE}/api/kho-sach?${params}`);
        if (!response.ok) throw new Error('Không tải được kết quả');
        const records = await response.json();
        bookSearchStatus.textContent = records.length
            ? `${records.length} kết quả${records.length === 30 ? ' · Giới hạn mỗi lượt tìm' : ''}`
            : 'Không tìm thấy nguồn phù hợp.';
        bookSearchResults.replaceChildren(...records.map(taoMucDanhMuc));
    } catch {
        bookSearchStatus.textContent = 'Không tải được kết quả. Vui lòng thử lại.';
    } finally {
        button.disabled = false;
    }
});

// Hàm escape HTML
function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, function(match) {
        switch (match) {
            case '&': return '&amp;';
            case '<': return '&lt;';
            case '>': return '&gt;';
            case '"': return '&quot;';
            case "'": return '&#39;';
            default: return match;
        }
    });
}

// Hàm toggle trạng thái đọc thành tiếng
function toggleDocThanhTieng() {
    docThanhTieng = !docThanhTieng;
    localStorage.setItem('docThanhTieng', docThanhTieng ? '1' : '0');
    
    // Cập nhật text cho nút
    docBtn.textContent = docThanhTieng ? '🔊 Đọc: Bật' : '🔇 Đọc: Tắt';
    
    // Nếu tắt đọc thành tiếng, hủy tất cả phát âm hiện tại
    if (!docThanhTieng) {
        if ('speechSynthesis' in window) speechSynthesis.cancel();
    }
}

// Khởi tạo
document.addEventListener('DOMContentLoaded', function() {
    // Thiết lập chế độ mặc định
    setupModeButtons();
    
    // Khôi phục cài đặt đọc thành tiếng từ localStorage
    const savedDocThanhTieng = localStorage.getItem('docThanhTieng');
    docThanhTieng = savedDocThanhTieng === '1';
    
    // Cập nhật text cho nút đọc thành tiếng
    docBtn.textContent = docThanhTieng ? '🔊 Đọc: Bật' : '🔇 Đọc: Tắt';
    
    // Gán sự kiện cho nút gửi
    chatComposer.addEventListener('submit', handleSendQuestion);
    questionInput.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
        event.preventDefault();
        if (questionInput.value.trim()) chatComposer.requestSubmit();
    });
    
    // Gán sự kiện cho mic
    micBtn.addEventListener('click', toggleRecording);
    
    // Gán sự kiện cho nút đọc thành tiếng
    docBtn.addEventListener('click', toggleDocThanhTieng);
    
    // Tải lại hồ sơ nếu đã đăng nhập
    if (localStorage.getItem('token')) {
        taiHoSo();
    }
});

// Thiết lập các nút chọn chế độ
function setupModeButtons() {
    modeButtons.forEach(button => {
        button.addEventListener('click', function() {
            // Xóa lớp active khỏi tất cả các nút
            modeButtons.forEach(btn => btn.classList.remove('active'));
            
            // Thêm lớp active cho nút được click
            this.classList.add('active');
            
            // Lưu chế độ vào biến toàn cục và localStorage
            currentMode = this.dataset.mode;
            localStorage.setItem('cheDo', currentMode);
        });
    });
    
    // Khôi phục chế độ đã lưu (key "cheDo"), không hợp lệ thì dùng người dân
    const savedMode = localStorage.getItem('cheDo');
    if (savedMode && CAC_CHE_DO.includes(savedMode)) {
        currentMode = savedMode;
    }
    modeButtons.forEach(btn => btn.classList.toggle('active', btn.dataset.mode === currentMode));
}

// Gửi câu hỏi đến backend
let maCauHoiMoiNhat = 0; // chỉ đọc thành tiếng câu trả lời mới nhất

async function guiCauHoi(cauHoi, cheDo) {
    const maCauHoi = ++maCauHoiMoiNhat;
    const luot = document.createElement('article');
    luot.className = 'chat-turn';
    const tinNhan = document.createElement('p');
    tinNhan.className = 'chat-question';
    tinNhan.textContent = cauHoi;
    const phanHoi = document.createElement('div');
    phanHoi.className = 'chat-reply';
    phanHoi.textContent = 'Đang tìm trong sách…';
    luot.append(tinNhan, phanHoi);
    answerContainer.append(luot);
    answerContainer.scrollTop = answerContainer.scrollHeight;
    try {
        const response = await fetch(`${API_BASE}/api/ask`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                cau_hoi: cauHoi,
                che_do: cheDo
            })
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        hienThiTraLoi(phanHoi, data, cauHoi, maCauHoi === maCauHoiMoiNhat);
        
    } catch (error) {
        console.error('Lỗi khi gửi câu hỏi:', error);
        phanHoi.classList.add('chat-error');
        phanHoi.textContent = 'Không thể kết nối đến máy chủ. Vui lòng thử lại sau.';
    }
}

// Hiển thị câu trả lời
// canh_bao_cap_cuu và can_hoi_them là boolean (true/false), không phải chuỗi hay mảng.
function taoCauHoiTiep(cauHoi) {
    const text = cauHoi.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replaceAll('đ', 'd');
    if (/\b(trang|ten sach|nguon sach|cuon sach|quyen sach|tai lieu)\b/.test(text)) {
        return 'Bạn nhớ chi tiết nào về chủ đề muốn tra? Tên gọi quen thuộc hoặc vài từ bạn còn nhớ cũng được.';
    }
    if (/\b(lieu luong|lieu dung|cach dung|uong|gam|sac thuoc)\b/.test(text)) {
        return 'Bạn đang hỏi về vị thuốc hay bài thuốc nào? Tên gọi quen thuộc của nó cũng được.';
    }
    if (/\b(trieu chung|sot|ho|dau|mat ngu|chong mat|met moi)\b/.test(text)) {
        if (/\b(\d+\s*(gio|ngay|tuan|thang|nam)|hom qua|hom nay|sang nay|toi qua)\b/.test(text)) {
            return 'Bạn muốn tra tài liệu về triệu chứng nào trước?';
        }
        return 'Triệu chứng bạn nhắc tới bắt đầu từ khi nào?';
    }
    return 'Bạn muốn tìm hiểu điều gì cụ thể về chủ đề này?';
}

function hienThiTraLoi(phanHoi, data, cauHoi, docPhanHoi) {
    const dangGanCuoi = answerContainer.scrollHeight - answerContainer.scrollTop - answerContainer.clientHeight < 48;
    let traLoi = String(data.cau_tra_loi || '');
    let html = '';
    let cauHoiTiep = '';

    // Cảnh báo cấp cứu luôn ở đầu, màu đỏ. Bỏ câu trùng trong câu trả lời để không hiện 2 lần.
    if (data.canh_bao_cap_cuu === true) {
        html += `<div class="emergency"><p><strong>${escapeHtml(CAU_CAP_CUU)}</strong></p></div>`;
        traLoi = traLoi.replace(CAU_CAP_CUU, '').trim();
    }

    // Câu hỏi lại: bỏ câu trùng trong câu trả lời, hiện riêng trong hộp follow-up
    if (data.can_hoi_them === true) {
        traLoi = traLoi.replace(CAU_HOI_THEM, '').trim();
        if (!data.canh_bao_cap_cuu) {
            cauHoiTiep = traLoi.replace(THONG_BAO_KHO_CHUA_DUYET, '')
                .replace('Tôi chưa tìm thấy trong sách.', '').trim();
            traLoi = '';
        }
    }

    if (traLoi) {
        html += `<p>${escapeHtml(traLoi).replace(/\n/g, '<br>')}</p>`;
    }

    // Nguồn sách
    if (Array.isArray(data.nguon) && data.nguon.length > 0) {
        html += `<div class="source"><strong>Nguồn:</strong> ${data.nguon.map(escapeHtml).join('; ')}</div>`;
    }

    // Ca cấp cứu đã có câu hỏi thêm riêng, không hiện câu hỏi lại chung chung
    if (data.can_hoi_them === true && data.canh_bao_cap_cuu !== true) {
        cauHoiTiep ||= taoCauHoiTiep(cauHoi);
        html += `<div class="follow-up">
            <p>${escapeHtml(cauHoiTiep)}</p>
            <button type="button" class="send-btn" data-bo-sung>Bổ sung câu hỏi</button>
        </div>`;
    }

    phanHoi.innerHTML = html;
    if (dangGanCuoi) answerContainer.scrollTop = answerContainer.scrollHeight;
    if (cauHoiTiep) {
        phanHoi.querySelector('[data-bo-sung]').addEventListener('click', () => {
            if (!questionInput.value.trim() || questionInput.value.trim() === cauHoi.trim()) {
                questionInput.value = cauHoi.trim() + '\n';
            }
            questionInput.focus();
            questionInput.setSelectionRange(questionInput.value.length, questionInput.value.length);
        });
    }

    // Đọc thành tiếng nếu bật
    if (docPhanHoi && docThanhTieng && data.cau_tra_loi) {
        docThanhTiengCauTraLoi(cauHoiTiep ? [traLoi, cauHoiTiep].filter(Boolean).join(' ') : data.cau_tra_loi);
    }
}

// Đọc thành tiếng câu trả lời
function docThanhTiengCauTraLoi(text) {
    if (!docThanhTieng) return;
    
    if ('speechSynthesis' in window) {
        speechSynthesis.cancel(); // Hủy phát âm hiện tại
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = 'vi-VN';
        speechSynthesis.speak(utterance);
    }
}

// Xử lý khi nhấn gửi câu hỏi
function handleSendQuestion(event) {
    event.preventDefault();
    const cauHoi = questionInput.value.trim();
    
    if (cauHoi) {
        guiCauHoi(cauHoi, currentMode);
        questionInput.value = '';
    }
}

// Hàm ghi âm và chuyển đổi thành văn bản
async function toggleRecording() {
    // Nếu trình duyệt không hỗ trợ ghi âm thì thông báo lỗi
    if (!navigator.mediaDevices || !window.MediaRecorder) {
        micStatus.textContent = 'Không thể mở micro trong trình duyệt này. Hãy mở link bằng Chrome, Edge hoặc Safari.';
        return;
    }

    // Đang gửi bản ghi trước lên máy chủ thì bỏ qua cú bấm (tránh bấm liên tục)
    if (dangGuiGhiAm) return;

    // Kiểm tra trạng thái hiện tại của nút mic
    const isRecording = micBtn.classList.contains('recording');

    if (isRecording) {
        dangGuiGhiAm = true;
        micBtn.disabled = true;
        micBtn.textContent = 'Đang chuyển giọng nói…';
        micStatus.textContent = 'Đang gửi bản ghi để chuyển thành văn bản…';
        try {
            // Chờ MediaRecorder phát đoạn âm thanh cuối trước khi tải lên.
            await new Promise((resolve, reject) => {
                if (recorder.state === 'inactive') {
                    resolve();
                    return;
                }
                recorder.onstop = resolve;
                recorder.onerror = reject;
                recorder.stop();
            });
            audioTracks.forEach(track => track.stop());
            const mimeType = (recorder.mimeType || audioChunks[0]?.type || 'audio/webm').split(';')[0];
            const audioBlob = new Blob(audioChunks, { type: mimeType });
            if (!audioBlob.size) {
                micStatus.textContent = 'Bản ghi đang trống. Hãy bật micro, nói vài giây rồi bấm Dừng ghi âm.';
                return;
            }
            const formData = new FormData();
            formData.append('file', audioBlob, 'ghi-am' + duoiFileAmThanh(mimeType));
            const response = await fetch(`${API_BASE}/api/stt`, {
                method: 'POST',
                body: formData
            });
            
            if (!response.ok) {
                const error = await response.json().catch(() => null);
                micStatus.textContent = typeof error?.detail === 'string'
                    ? error.detail
                    : 'Máy chủ chưa chuyển được bản ghi. Anh hãy thử một đoạn ngắn hơn.';
                return;
            }
            
            const data = await response.json();
            
            // Kiểm tra nếu có text trả về
            if (data.text && data.text.trim() !== '') {
                questionInput.value = [questionInput.value.trim(), data.text.trim()].filter(Boolean).join('\n');
                micStatus.textContent = 'Đã chuyển thành chữ. Anh có thể sửa rồi bấm Gửi câu hỏi.';
                questionInput.focus();
            } else {
                micStatus.textContent = 'Chưa nghe rõ lời nói. Hãy nói gần micro hơn rồi thử lại.';
            }
        } catch (error) {
            console.error('Lỗi khi gửi file ghi âm:', error);
            micStatus.textContent = 'Kết nối hoặc bản ghi bị gián đoạn. Hãy bật micro và thử lại.';
        } finally {
            // Dù có lỗi hay không, cũng phải gỡ class recording và đặt lại trạng thái
            micBtn.classList.remove('recording');
            audioTracks.forEach(track => track.stop());
            audioTracks = [];
            audioChunks = [];
            micBtn.textContent = '🎤 Bật micro';
            micBtn.disabled = false;
            dangGuiGhiAm = false;
        }
    } else {
        micBtn.disabled = true;
        micStatus.textContent = 'Hãy cho phép trang web sử dụng micro.';
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            audioTracks = stream.getAudioTracks();
            recorder = new MediaRecorder(stream);
            audioChunks = [];
            
            recorder.ondataavailable = event => {
                if (event.data && event.data.size > 0) audioChunks.push(event.data);
            };

            recorder.start();
            micBtn.classList.add('recording');
            micBtn.textContent = '⏹ Dừng ghi âm';
            micStatus.textContent = 'Đang ghi âm. Nói xong, bấm Dừng ghi âm để gửi.';
        } catch (error) {
            console.error('Lỗi khi truy cập microphone:', error);
            audioTracks.forEach(track => track.stop());
            audioTracks = [];
            micStatus.textContent = error.name === 'NotAllowedError'
                ? 'Micro đang bị chặn. Hãy bật quyền micro cho trang web rồi thử lại.'
                : 'Không mở được micro. Hãy kiểm tra micro đã kết nối và thử lại.';
        } finally {
            micBtn.disabled = false;
        }
    }
}

// Đuôi file theo định dạng ghi âm (backend nhận .webm .wav .mp3 .ogg .m4a)
function duoiFileAmThanh(mimeType) {
    const bang = {
        'audio/webm': '.webm',
        'audio/ogg': '.ogg',
        'audio/mp4': '.m4a',
        'audio/x-m4a': '.m4a',
        'audio/aac': '.m4a',
        'audio/mpeg': '.mp3',
        'audio/wav': '.wav',
        'audio/x-wav': '.wav'
    };
    return bang[mimeType] || '.webm';
}

// Biến toàn cục cho ghi âm
let recorder;
let audioChunks = [];
let audioTracks = [];
let dangGuiGhiAm = false;

// ===== Task 18: đăng nhập, đăng ký, hồ sơ =====
// Người chưa đăng nhập vẫn hỏi đáp bình thường; chỉ phần hồ sơ cần đăng nhập.

const PIN_HOP_LE = /^[0-9]{6}$/;

function $(id) { return document.getElementById(id); }

function hienThongBao(noiDung, laLoi = false) {
    const el = $('authMessage');
    if (!el) return;
    el.textContent = noiDung || '';
    el.style.color = laLoi ? '#c62828' : '#2e7d32';
}

function hienPhan(phan) {
    // phan: 'login' | 'register' | 'profile'
    $('loginSection').style.display = phan === 'login' ? '' : 'none';
    $('registerSection').style.display = phan === 'register' ? '' : 'none';
    $('profileSection').style.display = phan === 'profile' ? '' : 'none';
}

// Lấy câu lỗi từ phản hồi backend ({detail: "..."} hoặc danh sách lỗi của FastAPI)
async function docLoi(response, macDinh) {
    try {
        const data = await response.json();
        if (typeof data.detail === 'string') return data.detail;
        if (Array.isArray(data.detail) && data.detail[0] && data.detail[0].msg) return data.detail[0].msg;
    } catch (e) { /* bỏ qua */ }
    return macDinh;
}

function luuToken(token) {
    localStorage.setItem('token', token);
}

function layToken() {
    return localStorage.getItem('token');
}

async function dangNhap() {
    const phone = $('loginPhone').value.trim();
    const pin = $('loginPin').value.trim();
    if (!phone) return hienThongBao('Vui lòng nhập số điện thoại.', true);
    if (!PIN_HOP_LE.test(pin)) return hienThongBao('PIN phải đúng 6 chữ số.', true);

    try {
        const response = await fetch(`${API_BASE}/api/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ phone, pin })
        });
        if (!response.ok) {
            // 401 ở đây là sai số điện thoại/PIN: chỉ báo lỗi, không đăng xuất
            return hienThongBao(await docLoi(response, 'Đăng nhập không thành công.'), true);
        }
        const data = await response.json();
        luuToken(data.token);
        $('loginPin').value = '';
        hienThongBao('Đăng nhập thành công.');
        await taiHoSo();
    } catch (error) {
        hienThongBao('Không thể kết nối đến máy chủ. Vui lòng thử lại sau.', true);
    }
}

async function dangKy() {
    const ten = $('registerName').value.trim();
    const phone = $('registerPhone').value.trim();
    const pin = $('registerPin').value.trim();
    if (!ten) return hienThongBao('Vui lòng nhập tên.', true);
    if (!phone) return hienThongBao('Vui lòng nhập số điện thoại.', true);
    if (!PIN_HOP_LE.test(pin)) return hienThongBao('PIN phải đúng 6 chữ số.', true);

    try {
        const response = await fetch(`${API_BASE}/api/auth/register`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ phone, pin, ten })
        });
        if (!response.ok) {
            return hienThongBao(await docLoi(response, 'Đăng ký không thành công.'), true);
        }
        const data = await response.json();
        luuToken(data.token);
        $('registerPin').value = '';
        hienThongBao('Đăng ký thành công.');
        await taiHoSo();
    } catch (error) {
        hienThongBao('Không thể kết nối đến máy chủ. Vui lòng thử lại sau.', true);
    }
}

async function taiHoSo() {
    const token = layToken();
    if (!token) return dangXuat();

    try {
        const response = await fetch(`${API_BASE}/api/me`, {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        if (response.status === 401) {
            dangXuat();
            return hienThongBao('Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.', true);
        }
        if (!response.ok) {
            return hienThongBao(await docLoi(response, 'Không tải được hồ sơ.'), true);
        }
        const hoSo = await response.json();
        $('profileName').value = hoSo.ten || '';
        $('profileAge').value = hoSo.tuoi ?? '';
        $('profileGender').value = hoSo.gioi_tinh || '';
        $('profilePhone').value = hoSo.phone || '';
        $('profileAddress').value = hoSo.dia_chi || '';
        hienPhan('profile');
    } catch (error) {
        // Mất mạng: giữ token, chỉ báo lỗi
        hienThongBao('Không thể kết nối đến máy chủ để tải hồ sơ.', true);
    }
}

async function luuHoSo() {
    const token = layToken();
    if (!token) return dangXuat();

    const tuoiText = $('profileAge').value.trim();
    const body = {
        ten: $('profileName').value.trim() || null,
        tuoi: tuoiText === '' ? null : Number(tuoiText),
        gioi_tinh: $('profileGender').value || null,
        dia_chi: $('profileAddress').value.trim() || null
    };
    if (body.tuoi !== null && (!Number.isInteger(body.tuoi) || body.tuoi < 0 || body.tuoi > 120)) {
        return hienThongBao('Tuổi phải là số từ 0 đến 120.', true);
    }

    try {
        const response = await fetch(`${API_BASE}/api/me`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
            body: JSON.stringify(body)
        });
        if (response.status === 401) {
            dangXuat();
            return hienThongBao('Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.', true);
        }
        if (!response.ok) {
            return hienThongBao(await docLoi(response, 'Không lưu được hồ sơ.'), true);
        }
        hienThongBao('Đã lưu hồ sơ.');
    } catch (error) {
        hienThongBao('Không thể kết nối đến máy chủ. Vui lòng thử lại sau.', true);
    }
}

function dangXuat() {
    localStorage.removeItem('token');
    ['profileName', 'profileAge', 'profileGender', 'profilePhone', 'profileAddress'].forEach(id => {
        if ($(id)) $(id).value = '';
    });
    hienPhan('login');
    hienThongBao('');
}

// Gắn sự kiện cho phần đăng nhập / hồ sơ
document.addEventListener('DOMContentLoaded', function() {
    $('loginBtn').addEventListener('click', dangNhap);
    $('registerBtn').addEventListener('click', () => { hienThongBao(''); hienPhan('register'); });
    $('backToLoginBtn').addEventListener('click', () => { hienThongBao(''); hienPhan('login'); });
    $('confirmRegisterBtn').addEventListener('click', dangKy);
    $('updateProfileBtn').addEventListener('click', luuHoSo);
    $('logoutBtn').addEventListener('click', () => { dangXuat(); hienThongBao('Đã đăng xuất.'); });
});
