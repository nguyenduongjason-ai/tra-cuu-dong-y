// Biến toàn cục
let currentMode = 'nguoi_dan'; // Mặc định là người dân
let docThanhTieng = false; // Mặc định không đọc thành tiếng
const API_BASE = "http://localhost:8000";
const CAC_CHE_DO = ['nguoi_dan', 'nguoi_lon_tuoi', 'hoc_lam_dong_y'];
const CAU_CAP_CUU = "Đây có thể là dấu hiệu nguy hiểm. Hãy đi bệnh viện ngay hoặc gọi 115.";
const CAU_HOI_THEM = "Bạn có thể nói rõ hơn về triệu chứng / tên bệnh / tên thuốc không?";

// DOM Elements
const questionInput = document.getElementById('questionInput');
const sendBtn = document.getElementById('sendBtn');
const micBtn = document.getElementById('micBtn');
const docBtn = document.getElementById('docBtn');
const answerContainer = document.getElementById('answerContainer');
const modeButtons = document.querySelectorAll('.mode-btn');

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
    sendBtn.addEventListener('click', handleSendQuestion);
    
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
let maCauHoiMoiNhat = 0; // chỉ hiện câu trả lời của câu hỏi gửi sau cùng

async function guiCauHoi(cauHoi, cheDo) {
    const maCauHoi = ++maCauHoiMoiNhat;
    answerContainer.innerHTML = '<p>Đang tìm trong sách...</p>';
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
        // Người dùng đã gửi câu khác sau câu này: bỏ câu trả lời cũ
        if (maCauHoi !== maCauHoiMoiNhat) return;
        hienThiTraLoi(data);
        
        // Lưu chế độ vào localStorage
        localStorage.setItem('cheDo', cheDo);
        
    } catch (error) {
        if (maCauHoi !== maCauHoiMoiNhat) return;
        console.error('Lỗi khi gửi câu hỏi:', error);
        answerContainer.innerHTML = '<p style="color: red;">Không thể kết nối đến máy chủ. Vui lòng thử lại sau.</p>';
    }
}

// Hiển thị câu trả lời
// canh_bao_cap_cuu và can_hoi_them là boolean (true/false), không phải chuỗi hay mảng.
function hienThiTraLoi(data) {
    let traLoi = String(data.cau_tra_loi || '');
    let html = '';

    // Cảnh báo cấp cứu luôn ở đầu, màu đỏ. Bỏ câu trùng trong câu trả lời để không hiện 2 lần.
    if (data.canh_bao_cap_cuu === true) {
        html += `<div class="emergency"><p><strong>${escapeHtml(CAU_CAP_CUU)}</strong></p></div>`;
        traLoi = traLoi.replace(CAU_CAP_CUU, '').trim();
    }

    // Câu hỏi lại: bỏ câu trùng trong câu trả lời, hiện riêng trong hộp follow-up
    if (data.can_hoi_them === true) {
        traLoi = traLoi.replace(CAU_HOI_THEM, '').trim();
    }

    if (traLoi) {
        html += `<p><strong>Câu trả lời:</strong></p><p>${escapeHtml(traLoi).replace(/\n/g, '<br>')}</p>`;
    }

    // Nguồn sách
    if (Array.isArray(data.nguon) && data.nguon.length > 0) {
        html += `<div class="source"><strong>Nguồn:</strong> ${data.nguon.map(escapeHtml).join('; ')}</div>`;
    }

    // Ca cấp cứu đã có câu hỏi thêm riêng, không hiện câu hỏi lại chung chung
    if (data.can_hoi_them === true && data.canh_bao_cap_cuu !== true) {
        html += `<div class="follow-up"><p>${escapeHtml(CAU_HOI_THEM)}</p></div>`;
    }

    answerContainer.innerHTML = html;

    // Đọc thành tiếng nếu bật
    if (docThanhTieng && data.cau_tra_loi) {
        docThanhTiengCauTraLoi(data.cau_tra_loi);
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
function handleSendQuestion() {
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
        alert("Trình duyệt này không hỗ trợ ghi âm.");
        return;
    }

    // Đang gửi bản ghi trước lên máy chủ thì bỏ qua cú bấm (tránh bấm liên tục)
    if (dangGuiGhiAm) return;

    // Kiểm tra trạng thái hiện tại của nút mic
    const isRecording = micBtn.classList.contains('recording');

    if (isRecording) {
        dangGuiGhiAm = true;
        // Dừng ghi âm. Dữ liệu cuối chỉ có SAU sự kiện "stop",
        // nên phải chờ sự kiện này rồi mới gom chunk (nếu không file sẽ rỗng).
        const daDung = new Promise(resolve => { recorder.onstop = resolve; });
        recorder.stop();
        await daDung;
        // Dừng tất cả các track audio (tắt đèn micro)
        audioTracks.forEach(track => track.stop());

        // Gom chunk thành Blob
        // Đúng định dạng trình duyệt đã ghi (Chrome: webm, Firefox: ogg, Safari: mp4)
        const mimeType = (recorder.mimeType || 'audio/webm').split(';')[0];
        const audioBlob = new Blob(audioChunks, { type: mimeType });

        // Tạo FormData và gửi đến backend
        const formData = new FormData();
        formData.append('file', audioBlob, 'ghi-am' + duoiFileAmThanh(mimeType));
        
        try {
            const response = await fetch(`${API_BASE}/api/stt`, {
                method: 'POST',
                body: formData
            });
            
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            
            const data = await response.json();
            
            // Kiểm tra nếu có text trả về
            if (data.text && data.text.trim() !== '') {
                questionInput.value = data.text;
                guiCauHoi(data.text, currentMode);
            } else {
                alert("Không nhận được giọng nói, vui lòng thử lại.");
            }
        } catch (error) {
            console.error('Lỗi khi gửi file ghi âm:', error);
            alert("Không nhận được giọng nói, vui lòng thử lại.");
        } finally {
            // Dù có lỗi hay không, cũng phải gỡ class recording và đặt lại trạng thái
            micBtn.classList.remove('recording');
            dangGuiGhiAm = false;
        }
    } else {
        // Bắt đầu ghi âm
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            recorder = new MediaRecorder(stream);
            audioChunks = [];
            
            recorder.ondataavailable = event => {
                if (event.data && event.data.size > 0) audioChunks.push(event.data);
            };

            recorder.start();
            micBtn.classList.add('recording');
            
            // Lưu lại các track để có thể dừng khi cần
            audioTracks = stream.getAudioTracks();
        } catch (error) {
            console.error('Lỗi khi truy cập microphone:', error);
            alert("Bạn chưa cho phép dùng micro.");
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