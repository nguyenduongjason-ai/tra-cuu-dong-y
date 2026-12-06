// Y Học Cổ Truyền - Hệ thống chính

// Hiển thị một tin nhắn trong khung chat
function appendChatMessage(text, kind) {
    const chatMessages = document.getElementById('chatMessages');
    const div = document.createElement('div');
    div.className = 'message ' + (kind || 'bot');
    div.textContent = text;
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// Hàm gửi tin nhắn: chỉ xử lý khi dữ liệu đã tải xong
function sendMessage() {
    const userInput = document.getElementById('userInput');
    const message = userInput.value.trim();
    if (!message) return;

    appendChatMessage(message, 'user');
    userInput.value = '';

    setTimeout(function () {
        appendChatMessage(processMessage(message), 'bot');
    }, 300);
}

// Điền danh sách bệnh lý / thảo dược / bài thuốc vào các section tra cứu
function renderLists() {
    const diseaseList = document.getElementById('diseaseList');
    if (diseaseList) {
        diseaseList.innerHTML = '';
        diseaseData.forEach(function (disease) {
            const item = document.createElement('div');
            item.className = 'list-item';
            item.textContent = disease.name + ' — ' + (disease.symptoms || []).join(', ');
            item.onclick = function () {
                appendChatMessage(formatDiseaseResponse(disease), 'bot');
                document.getElementById('chatbotSection').scrollIntoView({ behavior: 'smooth' });
            };
            diseaseList.appendChild(item);
        });
    }
    const herbList = document.getElementById('herbList');
    if (herbList) {
        herbList.innerHTML = '';
        herbData.forEach(function (herb) {
            const item = document.createElement('div');
            item.className = 'list-item';
            item.textContent = herb.name + ' — ' + herb.properties.function;
            item.onclick = function () {
                appendChatMessage(formatHerbResponse(herb), 'bot');
                document.getElementById('chatbotSection').scrollIntoView({ behavior: 'smooth' });
            };
            herbList.appendChild(item);
        });
    }
    const formulaList = document.getElementById('formulaList');
    if (formulaList) {
        formulaList.innerHTML = '';
        diseaseData.forEach(function (disease) {
            if (!disease.formula) return;
            const item = document.createElement('div');
            item.className = 'list-item';
            item.textContent = disease.formula.name + ' (trị ' + disease.name + ') — ' + disease.formula.usage;
            item.onclick = function () {
                appendChatMessage(formatDiseaseResponse(disease), 'bot');
                document.getElementById('chatbotSection').scrollIntoView({ behavior: 'smooth' });
            };
            formulaList.appendChild(item);
        });
    }
}

// Chuyển đến một section tra cứu trong trang
function redirectTo(page) {
    const sectionIds = {
        'tra-cuu-benh': 'section-tra-cuu-benh',
        'tra-cuu-thao-duoc': 'section-tra-cuu-thao-duoc',
        'tra-cuu-bai-thuoc': 'section-tra-cuu-bai-thuoc',
        'gioi-thieu': 'section-gioi-thieu'
    };
    const section = document.getElementById(sectionIds[page] || '');
    if (!section) return;
    section.scrollIntoView({ behavior: 'smooth' });
    section.classList.add('section-highlight');
    setTimeout(function () { section.classList.remove('section-highlight'); }, 1500);
}

// Khởi tạo hệ thống: đợi tải xong dữ liệu JSON rồi mới cho chatbot hoạt động
window.onload = async function () {
    const userInput = document.getElementById('userInput');
    const sendButton = document.querySelector('.chat-input button');
    userInput.disabled = true;
    userInput.placeholder = 'Đang tải dữ liệu tra cứu...';
    if (sendButton) sendButton.disabled = true;

    try {
        await loadAllData();
        renderLists();
        userInput.disabled = false;
        userInput.placeholder = 'Nhập triệu chứng của bạn...';
        if (sendButton) sendButton.disabled = false;
    } catch (err) {
        appendChatMessage(
            'Không tải được dữ liệu tra cứu (' + err.message + '). '
            + 'Vui lòng chạy trang bằng HTTP server theo README.md (python -m http.server) rồi tải lại trang.',
            'bot'
        );
    }

    userInput.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') sendMessage();
    });
    const chatMessages = document.getElementById('chatMessages');
    chatMessages.scrollTop = chatMessages.scrollHeight;
};
