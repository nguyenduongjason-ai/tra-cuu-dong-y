// Y Học Cổ Truyền - Hệ thống tải dữ liệu
//
// Dữ liệu thật nằm trong benh_ly.json và thao_duoc.json và được tải bằng
// fetch(). Không còn dữ liệu hardcode trong file này.
// Vì fetch() cần HTTP, phải chạy qua HTTP server (xem README.md),
// không mở index.html trực tiếp bằng file://.

// Mảng bản ghi bệnh lý (benh_ly.json -> disease_database.records)
let diseaseData = [];
// Mảng bản ghi thảo dược (thao_duoc.json -> herb_database.records)
let herbData = [];
// Lỗi tải dữ liệu gần nhất (null nếu tải thành công)
let dataLoadError = null;

async function fetchJson(url) {
    const response = await fetch(url);
    if (!response.ok) {
        throw new Error('Không tải được ' + url + ': HTTP ' + response.status);
    }
    return response.json();
}

// Tải dữ liệu bệnh lý từ benh_ly.json
async function loadDiseaseData() {
    const data = await fetchJson('benh_ly.json');
    const records = data && data.disease_database && Array.isArray(data.disease_database.records)
        ? data.disease_database.records
        : null;
    if (!records) {
        throw new Error('benh_ly.json sai định dạng: thiếu disease_database.records');
    }
    diseaseData = records;
    return diseaseData;
}

// Tải dữ liệu thảo dược từ thao_duoc.json
async function loadHerbData() {
    const data = await fetchJson('thao_duoc.json');
    const records = data && data.herb_database && Array.isArray(data.herb_database.records)
        ? data.herb_database.records
        : null;
    if (!records) {
        throw new Error('thao_duoc.json sai định dạng: thiếu herb_database.records');
    }
    herbData = records;
    return herbData;
}

// Tải cả hai file dữ liệu. Ném lỗi ra ngoài để system_main.js hiển thị
// thông báo cho người dùng thay vì im lặng dùng dữ liệu rỗng.
async function loadAllData() {
    dataLoadError = null;
    try {
        await Promise.all([loadDiseaseData(), loadHerbData()]);
    } catch (err) {
        dataLoadError = err;
        diseaseData = [];
        herbData = [];
        console.error('Không tải được dữ liệu tra cứu:', err);
        throw err;
    }
    return { diseases: diseaseData, herbs: herbData };
}

// Dữ liệu đã tải xong và có bản ghi hay chưa
function isDataReady() {
    return !dataLoadError && diseaseData.length > 0 && herbData.length > 0;
}
