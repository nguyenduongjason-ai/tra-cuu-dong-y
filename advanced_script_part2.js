// Hàm tìm kiếm bệnh lý theo triệu chứng
function searchDiseaseBySymptoms(symptoms) {
    if (!diseaseData) return null;
    
    const lowerSymptoms = symptoms.map(s => s.toLowerCase());
    
    for (let disease of diseaseData.disease_database.records) {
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
    if (!herbData) return null;
    
    const lowerName = name.toLowerCase();
    
    for (let herb of herbData.herb_database.records) {
        if (herb.name.toLowerCase().includes(lowerName)) {
            return herb;
        }
    }
    
    return null;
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
    
    // Kiểm tra xem người dùng đang hỏi về cảm lạnh không
    if (lowerInput.includes('cảm lạnh') || lowerInput.includes('sốt') || lowerInput.includes('ho')) {
        return formatDiseaseResponse(searchDiseaseBySymptoms(['cảm lạnh']));
    }
    
    // Trả lời mặc định nếu không tìm thấy thông tin phù hợp
    return "Xin chào! Tôi là trợ lý Y học cổ truyền. Bạn đang gặp phải triệu chứng gì? Tôi sẽ giúp bạn tìm hiểu gốc rễ bệnh lý theo học thuyết Tạng Tượng, Âm Dương Ngũ Hành. Bạn có thể hỏi về các triệu chứng như mất ngủ, cảm lạnh, đau đầu, hoặc tên thảo dược như Bạc Hà, Đương Quy...";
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

2. NGUYÊN TẮC TRỊ LIỆU TẬN GỐC:
- Phép trị: ${disease.treatment_principle.phe_tri}
- Pháp phủ: ${disease.treatment_principle.phap_phu}

3. PHƯƠNG DỤC & THẢO DƯỢC ỨNG DỤNG:
- Bài thuốc: ${disease.formula.name}
- Thảo dược: ${disease.formula.herbs.map(h => h.name).join(', ')}
- Cách dùng: ${disease.formula.usage}

4. NGUỒN TRÍCH DẪN:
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

THÀNH PHẦN HOÁ HỌC:
- Các hợp chất hoạt tính: ${herb.composition.active_compounds.join(', ')}
- Hóa chất chính: ${herb.composition.primary_chemicals.join(', ')}

CÁCH DÙNG:
- Phương pháp: ${herb.usage.method}
- Liều lượng: ${herb.usage.dosage}
- Lưu ý: ${herb.usage.precautions}

LỢI ÍCH:
${herb.benefits.map(b => `- ${b}`).join('\n')}

TÁC DỤNG PHỤ:
${herb.side_effects.map(s => `- ${s}`).join('\n')}

NGUỒN TRÍCH DẪN:
${herb.source}
    `;
}