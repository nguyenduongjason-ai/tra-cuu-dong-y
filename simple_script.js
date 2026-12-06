// Y Học Cổ Truyền - Simple Chatbot

// Dữ liệu bệnh lý mẫu
const sampleDisease = {
    "name": "Mất ngủ",
    "root_cause": {
        "tang_tuong": "Rối loạn tâm can, tâm huyết hư",
        "am_duong_ngu_hanh": "Âm hư, can hỏa đốt tâm",
        "khi_huyet_chuyen_hoa": "Khí huyết không hòa hợp"
    },
    "treatment_principle": {
        "phe_tri": "Bổ huyết, an thần, thanh nhiệt",
        "phap_phu": "Hàn, hư, bổ",
        "symptoms": ["Mất ngủ", "Hồi hộp", "Tim đập mạnh"]
    },
    "formula": {
        "name": "An Thần Định Chí Hoàn",
        "usage": "Sắc uống 2 lần/ngày"
    },
    "source": "Hoàng Đế Nội Kinh, Kim Quỹ Nguyên Thủy"
};

// Dữ liệu thảo dược mẫu
const sampleHerb = {
    "name": "Bạc Hà",
    "properties": {
        "nature": "Tính hàn",
        "taste": "Vị cay",
        "meridians": ["Can", "Phế"],
        "function": "Giải cảm, thanh nhiệt, giảm đau đầu"
    },
    "usage": {
        "method": "Sắc thuốc, hãm trà, dùng tươi",
        "dosage": "3-10g mỗi ngày",
        "precautions": "Người bị huyết hư không nên dùng"
    },
    "source": "Bách Thảo Cương Mục"
};

// Hàm xử lý tin nhắn người dùng
function processMessage(userInput) {
    const lowerInput = userInput.toLowerCase();
    
    if (lowerInput.includes('mất ngủ') || lowerInput.includes('ngủ không sâu')) {
        return formatDiseaseResponse(sampleDisease);
    }
    
    if (lowerInput.includes('bạc hà') || lowerInput.includes('thảo dược')) {
        return formatHerbResponse(sampleHerb);
    }
    
    return "Xin chào! Tôi là trợ lý Y học cổ truyền. Bạn đang gặp phải triệu chứng gì? Tôi sẽ giúp bạn tìm hiểu gốc rễ bệnh lý.";
}

// Định dạng phản hồi bệnh lý
function formatDiseaseResponse(disease) {
    return `
=== ${disease.name} ===

1. GỐC RỄ BỆNH LÝ:
- Theo Tạng Tượng: ${disease.root_cause.tang_tuong}
- Theo Âm Dương Ngũ Hành: ${disease.root_cause.am_duong_ngu_hanh}
- Cơ chế chuyển hóa: ${disease.root_cause.khi_huyet_chuyen_hoa}

2. NGUYÊN TẮC TRỊ LIỆU TẬN GỐC:
- Phép trị: ${disease.treatment_principle.phe_tri}
- Pháp phủ: ${disease.treatment_principle.phap_phu}
- Triệu chứng: ${disease.treatment_principle.symptoms.join(', ')}

3. PHƯƠNG DỤC & THẢO DƯỢC ỨNG DỤNG:
- Bài thuốc: ${disease.formula.name}
- Cách dùng: ${disease.formula.usage}

4. NGUỒN TRÍCH DẪN:
${disease.source}
    `;
}

// Định dạng phản hồi thảo dược
function formatHerbResponse(herb) {
    return `
=== ${herb.name} ===

TÍNH CHẤT:
- Tính: ${herb.properties.nature}
- Vị: ${herb.properties.taste}
- Kinh mạch: ${herb.properties.meridians.join(', ')}

CÔNG DỤNG:
${herb.properties.function}

CÁCH DÙNG:
- Phương pháp: ${herb.usage.method}
- Liều lượng: ${herb.usage.dosage}
- Lưu ý: ${herb.usage.precautions}

NGUỒN TRÍCH DẪN:
${herb.source}
    `;
}

// Hàm gửi tin nhắn
function sendMessage() {
    const userInput = document.getElementById('userInput');
    const message = userInput.value.trim();
    
    if (message) {
        // Hiển thị tin nhắn người dùng
        const chatMessages = document.getElementById('chatMessages');
        const userMessageDiv = document.createElement('div');
        userMessageDiv.className = 'message user';
        userMessageDiv.textContent = message;
        chatMessages.appendChild(userMessageDiv);
        
        userInput.value = '';
        
        // Nhận phản hồi từ chatbot
        setTimeout(() => {
            const response = processMessage(message);
            const botMessageDiv = document.createElement('div');
            botMessageDiv.className = 'message bot';
            botMessageDiv.textContent = response;
            chatMessages.appendChild(botMessageDiv);
            chatMessages.scrollTop = chatMessages.scrollHeight;
        }, 1000);
    }
}

// Hàm chuyển hướng (giả lập)
function redirectTo(page) {
    alert(`Đang chuyển đến trang ${page.replace('-', ' ')}`);
}