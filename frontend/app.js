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

// Khởi tạo
document.addEventListener('DOMContentLoaded', function() {
    // Thiết lập chế độ mặc định
    setupModeButtons();
    
    // Gán sự kiện cho nút gửi
    sendBtn.addEventListener('click', handleSendQuestion);
    
    // Gán sự kiện cho mic
    micBtn.addEventListener('click', toggleRecording);
    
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
async function guiCauHoi(cauHoi, cheDo) {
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
        hienThiTraLoi(data);
        
        // Lưu chế độ vào localStorage
        localStorage.setItem('cheDo', cheDo);
        
    } catch (error) {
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
    if ('speechSynthesis' in window) {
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

// Các hàm tạm thời
function toggleRecording() { 
    alert("Chức năng nói bằng giọng sẽ có ở bản sau."); 
}

async function taiHoSo() {}