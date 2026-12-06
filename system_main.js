// Y Học Cổ Truyền - Hệ thống chính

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
        }, 500);
    }
}

// Khởi tạo hệ thống
window.onload = function() {
    loadDiseaseData();
    loadHerbData();
    const chatMessages = document.getElementById('chatMessages');
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// Hàm chuyển hướng (giả lập)
function redirectTo(page) {
    alert(`Đang chuyển đến trang ${page.replace('-', ' ')}`);
}