// Biến toàn cục
let currentMode = 'nguoi_dan'; // Mặc định là người dân
let docThanhTieng = false; // Mặc định không đọc thành tiếng

// DOM Elements
const questionInput = document.getElementById('questionInput');
const sendBtn = document.getElementById('sendBtn');
const micBtn = document.getElementById('micBtn');
const answerContainer = document.getElementById('answerContainer');
const modeButtons = document.querySelectorAll('.mode-btn');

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
            
            // Lưu chế độ vào biến toàn cục
            currentMode = this.dataset.mode;
        });
    });
    
    // Đặt chế độ mặc định là người dân
    document.querySelector('[data-mode="nguoi_dan"]').classList.add('active');
}

// Gửi câu hỏi đến backend
async function guiCauHoi(cauHoi, cheDo) {
    try {
        const response = await fetch("http://localhost:8000/api/ask", {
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
        localStorage.setItem('currentMode', cheDo);
        
    } catch (error) {
        console.error('Lỗi khi gửi câu hỏi:', error);
        answerContainer.innerHTML = '<p style="color: red;">Không thể kết nối đến máy chủ. Vui lòng thử lại sau.</p>';
    }
}

// Hiển thị câu trả lời
function hienThiTraLoi(data) {
    let html = `<p><strong>Câu trả lời:</strong></p>
                <p>${data.cau_tra_loi}</p>`;

    // Hiển thị nguồn nếu có
    if (data.nguon && data.nguon.length > 0) {
        html += `<div class="source"><strong>Nguồn:</strong> ${data.nguon.join(', ')}</div>`;
    }

    // Hiển thị cảnh báo cấp cứu nếu có
    if (data.canh_bao_cap_cuu) {
        html += `<div class="emergency">
                    <p><strong>CẢNH BÁO CẤP CỨU:</strong> ${data.canh_bao_cap_cuu}</p>
                </div>`;
    }

    // Hiển thị câu hỏi thêm nếu có
    if (data.can_hoi_them && data.can_hoi_them.length > 0) {
        html += `<div class="follow-up">
                    <p><strong>Câu hỏi gợi ý:</strong></p>
                    ${data.can_hoi_them.map(q => `<p>${q}</p>`).join('')}
                </div>`;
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