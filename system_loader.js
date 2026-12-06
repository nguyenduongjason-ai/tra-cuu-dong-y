// Y Học Cổ Truyền - Hệ thống tải dữ liệu

// Khởi tạo dữ liệu bệnh lý và thảo dược
let diseaseData = null;
let herbData = null;

// Hàm tải dữ liệu bệnh lý từ JSON (dữ liệu mẫu nếu không có file)
function loadDiseaseData() {
    // Dữ liệu mẫu nếu không có file
    diseaseData = {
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
            },
            {
                "id": "BL002",
                "name": "Cảm lạnh",
                "symptoms": ["sốt", "đau họng", "ho", "nghẹt mũi"],
                "root_cause": {
                    "tang_tuong": "Phong hàn, phong nhiệt xâm nhập cơ thể",
                    "am_duong_ngu_hanh": "Âm dương mất cân bằng",
                    "khi_huyet_chuyen_hoa": "Khí huyết bị rối loạn"
                },
                "formula": {
                    "name": "Bán Hạ Sinh Táo Thang",
                    "herbs": [
                        {"name": "Bán Hạ", "function": "Hòa vị, trừ ẩm", "dosage": "10g"},
                        {"name": "Sinh Địa", "function": "Thanh nhiệt, bổ âm", "dosage": "15g"},
                        {"name": "Bạch Truật", "function": "Kiện tỳ, hòa vị", "dosage": "10g"}
                    ],
                    "usage": "Sắc uống 1 ngày 2 lần"
                },
                "source": "Bách Thảo Cương Mục, Hoàng Đế Nội Kinh"
            }
        ]
    };
}

// Hàm tải dữ liệu thảo dược từ JSON (dữ liệu mẫu nếu không có file)
function loadHerbData() {
    // Dữ liệu mẫu nếu không có file
    herbData = {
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
            },
            {
                "id": "TD002",
                "name": "Đương Quy",
                "properties": {
                    "nature": "Tính ôn",
                    "taste": "Vị ngọt, đắng",
                    "meridians": ["Tâm", "Can", "Tỳ"],
                    "function": "Bổ huyết, điều kinh, hoạt huyết"
                },
                "usage": {
                    "method": "Sắc thuốc, nấu canh, sắc trà",
                    "dosage": "10-15g mỗi ngày",
                    "precautions": "Người bị huyết nhiệt không nên dùng"
                },
                "source": "Hoàng Đế Nội Kinh"
            }
        ]
    };
}