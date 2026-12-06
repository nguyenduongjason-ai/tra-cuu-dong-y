// Y Học Cổ Truyền - Hệ thống lõi

// Dữ liệu bệnh lý mẫu
const diseaseData = {
  "records": [
    {
      "id": "BL001",
      "name": "Mất ngủ",
      "symptoms": ["mất ngủ", "hồi hộp", "tim đập mạnh"],
      "root_cause": {
        "tang_tuong": "Rối loạn tâm can, tâm huyết hư",
        "am_duong_ngu_hanh": "Âm hư, can hỏa đốt tâm",
        "khi_huyet_chuyen_hoa": "Khí huyết không hòa hợp"
      },
      "formula": {
        "name": "An Thần Định Chí Hoàn",
        "herbs": [
          {"name": "Đương Quy", "function": "Bổ huyết, điều kinh", "dosage": "10g"},
          {"name": "Phục Linh", "function": "Kiện tỳ, hòa vị", "dosage": "15g"},
          {"name": "Thái Tử Sâm", "function": "Bổ khí, sinh tân", "dosage": "10g"},
          {"name": "Nhân Sâm", "function": "Bổ khí, tăng cường sức khỏe", "dosage": "5g"}
        ],
        "usage": "Sắc uống 2 lần/ngày"
      },
      "source": "Hoàng Đế Nội Kinh, Kim Quỹ Nguyên Thủy"
    }
  ]
};

// Dữ liệu thảo dược mẫu
const herbData = {
  "records": [
    {
      "id": "TD001",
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
    }
  ]
};

// Hàm tìm kiếm bệnh lý theo triệu chứng
function searchDiseaseBySymptoms(symptoms) {
    const lowerSymptoms = symptoms.map(s => s.toLowerCase());
    
    for (let disease of diseaseData.records) {
        const diseaseSymptoms = disease.symptoms || [];
        const matchCount = diseaseSymptoms.filter(symptom => 
            lowerSymptoms.includes(symptom.toLowerCase())
        ).length;
        
        if (matchCount > 0) {
            return disease;
        }
    }
    
    return null;
}

// Hàm tìm kiếm thảo dược theo tên
function searchHerbByName(name) {
    const lowerName = name.toLowerCase();
    
    for (let herb of herbData.records) {
        if (herb.name.toLowerCase().includes(lowerName)) {
            return herb;
        }
    }
    
    return null;
}

// Định dạng phản hồi bệnh lý
function formatDiseaseResponse(disease) {
    if (!disease) {
        return "Tôi không tìm thấy thông tin về bệnh lý này. Bạn có thể mô tả triệu chứng cụ thể hơn không?";
    }
    
    return `
=== ${disease.name} ===

1. GỐC RỄ BỆNH LÝ:
- Theo Tạng Tượng: ${disease.root_cause.tang_tuong}
- Theo Âm Dương Ngũ Hành: ${disease.root_cause.am_duong_ngu_hanh}
- Cơ chế chuyển hóa: ${disease.root_cause.khi_huyet_chuyen_hoa}

2. PHƯƠNG DỤC & THẢO DƯỢC ỨNG DỤNG:
- Bài thuốc: ${disease.formula.name}
- Thảo dược: ${disease.formula.herbs.map(h => h.name).join(', ')}
- Cách dùng: ${disease.formula.usage}

3. NGUỒN TRÍCH DẪN:
${disease.source}
    `;
}

// Định dạng phản hồi thảo dược
function formatHerbResponse(herb) {
    if (!herb) {
        return "Tôi không tìm thấy thông tin về thảo dược này. Bạn có thể nhập tên thảo dược khác không?";
    }
    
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

// Hàm xử lý tin nhắn người dùng
function processMessage(userInput) {
    const lowerInput = userInput.toLowerCase();
    
    // Kiểm tra xem người dùng đang hỏi về bệnh lý không
    if (lowerInput.includes('mất ngủ') || lowerInput.includes('ngủ không sâu')) {
        return formatDiseaseResponse(searchDiseaseBySymptoms(['mất ngủ']));
    }
    
    // Kiểm tra xem người dùng đang hỏi về thảo dược không
    if (lowerInput.includes('bạc hà') || lowerInput.includes('thảo dược')) {
        return formatHerbResponse(searchHerbByName('bạc hà'));
    }
    
    // Trả lời mặc định nếu không tìm thấy thông tin phù hợp
    return "Xin chào! Tôi là trợ lý Y học cổ truyền. Bạn đang gặp phải triệu chứng gì? Tôi sẽ giúp bạn tìm hiểu gốc rễ bệnh lý.";
}