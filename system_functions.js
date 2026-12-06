// Y Học Cổ Truyền - Hệ thống chức năng
//
// Tìm kiếm chung trên toàn bộ dữ liệu đã tải (diseaseData / herbData là
// mảng bản ghi, xem system_loader.js). Không còn if cứng theo từng từ khóa.

// Cảnh báo y tế: gắn vào cuối mọi câu trả lời có bài thuốc / liều lượng.
const MEDICAL_DISCLAIMER = 'Lưu ý: Thông tin chỉ mang tính tham khảo, không thay thế chẩn đoán và điều trị. Vui lòng hỏi ý kiến thầy thuốc trước khi dùng.';

// Chuẩn hóa chuỗi để so khớp: chữ thường, bỏ dấu tiếng Việt, gọn khoảng trắng.
// Nhờ vậy "cam lanh", "Cảm Lạnh", "cảm lạnh" đều khớp nhau.
function normalizeText(value) {
    return String(value || '')
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .replace(/đ/g, 'd')
        .replace(/[^a-z0-9\s]/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
}

// Một cụm từ (đã chuẩn hóa) có xuất hiện trong văn bản hay không, theo
// ranh giới từ: "ho" chỉ khớp từ "ho", không khớp "hoi" trong "hồi hộp".
function phraseMatches(phrase, text) {
    const p = normalizeText(phrase);
    const t = normalizeText(text);
    if (!p || !t) return false;
    if (t === p) return true;
    return t.split(' ').some(function (word) { return word === p; })
        || (' ' + t + ' ').includes(' ' + p + ' ');
}

// Chấm điểm bệnh lý theo câu hỏi đã chuẩn hóa.
// Điểm cao nhất khi tên bệnh xuất hiện trong câu hỏi, rồi đến triệu chứng.
function scoreDisease(disease, normInput) {
    let score = 0;
    if (phraseMatches(disease.name, normInput)) score += 5;
    (disease.symptoms || []).forEach(function (symptom) {
        if (phraseMatches(symptom, normInput)) score += 3;
    });
    if (disease.description && phraseMatches(disease.description, normInput)) score += 1;
    (disease.related_diseases || []).forEach(function (related) {
        if (phraseMatches(related, normInput)) score += 1;
    });
    // Tên vị thuốc trong bài thuốc cũng là gợi ý (ví dụ hỏi "Đương Quy"
    // thì bệnh dùng Đương Quy có điểm, nhưng thấp hơn khớp tên thảo dược).
    if (disease.formula && Array.isArray(disease.formula.herbs)) {
        disease.formula.herbs.forEach(function (h) {
            if (phraseMatches(h.name, normInput)) score += 1;
        });
    }
    return score;
}

// Chấm điểm thảo dược theo câu hỏi đã chuẩn hóa.
function scoreHerb(herb, normInput) {
    let score = 0;
    if (phraseMatches(herb.name, normInput)) score += 5;
    if (herb.latin_name && phraseMatches(herb.latin_name, normInput)) score += 2;
    if (herb.properties && herb.properties.function
        && phraseMatches(herb.properties.function, normInput)) score += 2;
    (herb.benefits || []).forEach(function (benefit) {
        if (phraseMatches(benefit, normInput)) score += 1;
    });
    return score;
}

// Tìm tất cả bệnh lý khớp, xếp theo điểm giảm dần.
function searchDiseases(query) {
    const normInput = normalizeText(query);
    if (!normInput || !Array.isArray(diseaseData)) return [];
    return diseaseData
        .map(function (disease) { return { disease: disease, score: scoreDisease(disease, normInput) }; })
        .filter(function (item) { return item.score > 0; })
        .sort(function (a, b) { return b.score - a.score; })
        .map(function (item) { return item.disease; });
}

// Tìm tất cả thảo dược khớp, xếp theo điểm giảm dần.
function searchHerbs(query) {
    const normInput = normalizeText(query);
    if (!normInput || !Array.isArray(herbData)) return [];
    return herbData
        .map(function (herb) { return { herb: herb, score: scoreHerb(herb, normInput) }; })
        .filter(function (item) { return item.score > 0; })
        .sort(function (a, b) { return b.score - a.score; })
        .map(function (item) { return item.herb; });
}

// Giữ lại API cũ cho tương thích: tìm bệnh theo triệu chứng, trả về
// kết quả khớp nhất hoặc null.
function searchDiseaseBySymptoms(symptoms) {
    if (!Array.isArray(diseaseData)) return null;
    const query = (symptoms || []).join(' ');
    const results = searchDiseases(query);
    return results.length > 0 ? results[0] : null;
}

// Giữ lại API cũ cho tương thích: tìm thảo dược theo tên, trả về
// kết quả khớp nhất hoặc null.
function searchHerbByName(name) {
    const results = searchHerbs(name);
    return results.length > 0 ? results[0] : null;
}

// Định dạng phản hồi bệnh lý
function formatDiseaseResponse(disease) {
    if (!disease) {
        return 'Tôi không tìm thấy thông tin về bệnh lý này. Bạn có thể mô tả triệu chứng cụ thể hơn không?';
    }
    const herbs = (disease.formula && Array.isArray(disease.formula.herbs))
        ? disease.formula.herbs.map(function (h) {
            return '- ' + h.name + (h.function ? ' (' + h.function + ')' : '')
                + (h.dosage ? ': ' + h.dosage : '');
        }).join('\n')
        : '(chưa có danh sách thảo dược)';
    const sections = [];
    sections.push('1. GỐC RỄ BỆNH LÝ:\n'
        + '- Theo Tạng Tượng: ' + disease.root_cause.tang_tuong + '\n'
        + '- Theo Âm Dương Ngũ Hành: ' + disease.root_cause.am_duong_ngu_hanh + '\n'
        + '- Cơ chế chuyển hóa: ' + disease.root_cause.khi_huyet_chuyen_hoa);
    if (disease.treatment_principle) {
        sections.push('NGUYÊN TẮC TRỊ LIỆU:\n- Phép trị: ' + (disease.treatment_principle.phe_tri || '')
            + '\n- Pháp: ' + (disease.treatment_principle.phap_phu || ''));
    }
    sections.push('PHƯƠNG DƯỢC & THẢO DƯỢC ỨNG DỤNG:\n'
        + '- Bài thuốc: ' + disease.formula.name + '\n'
        + herbs + '\n'
        + '- Cách dùng: ' + disease.formula.usage);
    const numbered = sections.map(function (s, i) { return (i + 1) + '. ' + s; }).join('\n\n');
    return '\n=== ' + disease.name + ' ===\n'
        + (disease.description ? '\n' + disease.description + '\n' : '')
        + '\n' + numbered + '\n'
        + '\n' + (sections.length + 1) + '. NGUỒN TRÍCH DẪN:\n' + disease.source + '\n'
        + '\n' + MEDICAL_DISCLAIMER + '\n    ';
}

// Định dạng phản hồi thảo dược
function formatHerbResponse(herb) {
    if (!herb) {
        return 'Tôi không tìm thấy thông tin về thảo dược này. Bạn có thể nhập tên thảo dược khác không?';
    }
    const composition = herb.composition
        ? '\nTHÀNH PHẦN HOÁ HỌC:\n'
            + '- Hợp chất hoạt tính: ' + (herb.composition.active_compounds || []).join(', ') + '\n'
            + '- Hóa chất chính: ' + (herb.composition.primary_chemicals || []).join(', ') + '\n'
        : '';
    const benefits = (herb.benefits || []).length
        ? '\nLỢI ÍCH:\n' + herb.benefits.map(function (b) { return '- ' + b; }).join('\n') + '\n'
        : '';
    const sideEffects = (herb.side_effects || []).length
        ? '\nTÁC DỤNG PHỤ:\n' + herb.side_effects.map(function (s) { return '- ' + s; }).join('\n') + '\n'
        : '';
    return '\n=== ' + herb.name + ' ===\n'
        + (herb.latin_name ? '\nTên Latin: ' + herb.latin_name + '\n' : '')
        + '\nTÍNH CHẤT:\n'
        + '- Tính: ' + herb.properties.nature + '\n'
        + '- Vị: ' + herb.properties.taste + '\n'
        + '- Kinh mạch: ' + herb.properties.meridians.join(', ') + '\n'
        + '\nCÔNG DỤNG:\n' + herb.properties.function + '\n'
        + composition + benefits
        + '\nCÁCH DÙNG:\n'
        + '- Phương pháp: ' + herb.usage.method + '\n'
        + '- Liều lượng: ' + herb.usage.dosage + '\n'
        + '- Lưu ý: ' + herb.usage.precautions + '\n'
        + sideEffects
        + '\nNGUỒN TRÍCH DẪN:\n' + herb.source + '\n'
        + '\n' + MEDICAL_DISCLAIMER + '\n    ';
}

// Hàm xử lý tin nhắn người dùng: tìm chung trên cả hai kho dữ liệu,
// ưu tiên khớp tên chính xác, rồi đến triệu chứng / công dụng.
function processMessage(userInput) {
    const query = String(userInput || '').trim();
    if (!query) {
        return 'Bạn vui lòng nhập triệu chứng hoặc tên thảo dược, ví dụ: "mất ngủ", "cảm lạnh", "Bạc Hà".';
    }
    if (typeof isDataReady === 'function' && !isDataReady()) {
        return 'Dữ liệu tra cứu chưa tải xong (có thể do trang đang mở bằng file:// thay vì HTTP server, hoặc file benh_ly.json / thao_duoc.json bị lỗi). Vui lòng chạy bằng HTTP server theo hướng dẫn trong README.md rồi tải lại trang.';
    }
    const normInput = normalizeText(query);

    // 1. Khớp tên thảo dược chính xác (ví dụ "Đương Quy" -> TD002).
    const exactHerb = (herbData || []).find(function (herb) {
        return normalizeText(herb.name) === normInput;
    });
    if (exactHerb) return formatHerbResponse(exactHerb);

    // 2. Khớp tên bệnh chính xác (ví dụ "Cảm lạnh" -> BL002).
    const exactDisease = (diseaseData || []).find(function (disease) {
        return normalizeText(disease.name) === normInput;
    });
    if (exactDisease) return formatDiseaseResponse(exactDisease);

    // 3. Tìm bệnh theo triệu chứng / tên, xếp theo điểm.
    const diseases = searchDiseases(query);
    if (diseases.length > 0) {
        return diseases.map(formatDiseaseResponse).join('\n---\n');
    }

    // 4. Tìm thảo dược theo tên / công dụng / lợi ích.
    const herbs = searchHerbs(query);
    if (herbs.length > 0) {
        return herbs.map(formatHerbResponse).join('\n---\n');
    }

    return 'Tôi không tìm thấy thông tin phù hợp với "' + query + '". Bạn có thể hỏi về các triệu chứng như mất ngủ, cảm lạnh, sốt, ho, hoặc tên thảo dược như Bạc Hà, Đương Quy...';
}
