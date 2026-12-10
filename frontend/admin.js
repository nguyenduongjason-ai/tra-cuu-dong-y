// Task 20: trang duyệt dữ liệu cho thầy thuốc (bac_si) và quản trị (admin, chỉ xem).
// Task 20C: lọc theo trạng thái, mở lại bản đã duyệt / đã từ chối để sửa, gửi kèm
// phiên bản để backend chặn form cũ ghi đè (409).
// AN TOÀN: mọi dữ liệu lấy từ API đều hiển thị bằng textContent, không dùng innerHTML.

// Cùng origin khi giao diện và API chung một địa chỉ (máy ảo, HTTPS).
// Chạy giao diện riêng bằng `python -m http.server 3000` thì gọi API ở cổng 8000 cùng máy.
const API_BASE = location.protocol === 'http:' && location.port === '3000' ? `${location.protocol}//${location.hostname}:8000` : '';

const TEN_LOAI = { benh: "Bệnh", thuoc: "Thuốc", mon_an: "Món ăn", bai_thuoc: "Bài thuốc" };
const TEN_TRANG_THAI = { pending: "Chờ duyệt", verified: "Đã duyệt", rejected: "Đã từ chối", tat_ca: "Tất cả trạng thái" };

// Trường được sửa theo từng loại (khớp TRUONG_DUOC_SUA ở backend/du_lieu.py).
// kieu: "chuoi" (ô 1 dòng), "doan" (ô nhiều dòng), "ds" (mỗi mục một dòng), "so" (số trang)
const TRUONG_SUA = {
    benh: [
        ["ten", "Tên bệnh", "chuoi"], ["ten_khoa_hoc", "Tên khoa học", "chuoi"],
        ["trieu_chung", "Triệu chứng", "ds"], ["mo_ta", "Mô tả", "doan"],
        ["bai_thuoc_id", "Mã bài thuốc (TD...)", "ds"], ["nen_an", "Nên ăn", "ds"],
        ["nen_kieng", "Nên kiêng", "ds"], ["nguon_sach", "Nguồn sách", "chuoi"], ["trang", "Trang", "so"],
    ],
    thuoc: [
        ["ten", "Tên thuốc", "chuoi"], ["ten_khoa_hoc", "Tên khoa học", "chuoi"],
        ["ten_han_viet", "Tên Hán Việt", "chuoi"], ["tac_dung", "Tác dụng", "doan"],
        ["cach_dung", "Cách dùng", "doan"], ["lieu_luong", "Liều lượng", "chuoi"],
        ["luu_y", "Lưu ý", "doan"], ["nguon_sach", "Nguồn sách", "chuoi"], ["trang", "Trang", "so"],
    ],
    mon_an: [
        ["ten", "Tên món", "chuoi"], ["nen_an_cho_benh_id", "Nên ăn cho bệnh (mã BL...)", "ds"],
        ["nen_kieng_cho_benh_id", "Nên kiêng cho bệnh (mã BL...)", "ds"], ["ghi_chu", "Ghi chú", "doan"],
        ["rau", "Rau chính", "chuoi"], ["nguyen_lieu", "Nguyên liệu (mỗi thứ một dòng)", "ds"],
        ["cach_lam", "Cách làm", "doan"], ["ho_tro", "Hỗ trợ (mỗi chứng một dòng)", "ds"],
        ["luu_y", "Lưu ý", "doan"],
        ["nguon_sach", "Nguồn sách / trang web", "chuoi"], ["trang", "Trang (0 nếu là nguồn web)", "so"],
        ["nguon_url", "Link nguồn web (mỗi link một dòng)", "ds"],
    ],
    bai_thuoc: [
        ["ten", "Tên bài thuốc", "chuoi"], ["benh_id", "Mã bệnh (BL...)", "chuoi"],
        ["muc_benh", "Mục bệnh trong sách", "chuoi"], ["chu_tri", "Chủ trị", "doan"],
        ["thanh_phan", "Thành phần (mỗi vị một dòng)", "ds"], ["vi_thuoc_id", "Mã vị thuốc (TD...)", "ds"],
        ["cach_dung", "Cách làm và cách dùng", "doan"], ["luu_y", "Lưu ý", "doan"],
        ["nguon_sach", "Nguồn sách", "chuoi"], ["trang", "Trang", "so"],
    ],
};

// Trường không hiện trong phần nội dung thẻ (đã hiện ở đầu thẻ hoặc là thông tin kỹ thuật)
const TRUONG_AN = new Set(["id", "ten", "nguon_sach", "trang", "verification_status", "hinh", "phien_ban"]);
const NHAN_TRUONG = {};
Object.values(TRUONG_SUA).forEach(ds => ds.forEach(([k, nhan]) => { NHAN_TRUONG[k] = nhan; }));
Object.assign(NHAN_TRUONG, {
    nguoi_sua_id: "Người sửa (mã)", thoi_diem_sua: "Lúc sửa",
    nguoi_duyet_id: "Người duyệt (mã)", thoi_diem_duyet: "Lúc duyệt", ghi_chu_duyet: "Ghi chú duyệt",
    ly_do_ve_cho_duyet: "Lý do về chờ duyệt", thoi_diem_ve_cho_duyet: "Lúc về chờ duyệt",
});

// Task 20E: chỉ THUỐC đang "Đã duyệt" bị sửa hoặc từ chối thì bệnh đã duyệt liên quan
// cũng về "Chờ duyệt" (backend tự làm). Món ăn là phần bổ trợ, không làm bệnh về chờ duyệt.
const CANH_BAO_BENH_LIEN_QUAN = "Các bệnh đã duyệt có dùng thuốc này cũng sẽ về \"Chờ duyệt\" "
    + "và phải được duyệt lại riêng (duyệt lại thuốc này không tự duyệt lại bệnh).";

function anhHuongBenh(loai, trangThai) {
    return loai === "thuoc" && trangThai === "verified";
}

let vaiTro = null;
let danhSach = [];
let loaiDangLoc = "";
let trangThaiDangLoc = "pending";
let dangSua = null; // { loai, id, ban_ghi, phien_ban, trang_thai }

const $ = id => document.getElementById(id);

function taoPhanTu(tag, lop, chu) {
    const el = document.createElement(tag);
    if (lop) el.className = lop;
    if (chu !== undefined && chu !== null) el.textContent = String(chu);
    return el;
}

function hienThongBao(chu, laLoi = false) {
    const el = $("adminMessage");
    el.textContent = chu || "";
    el.style.color = laLoi ? "#c62828" : "#2e7d32";
}

function hienCanhBao(chu) {
    let hop = $("canhBaoVector");
    if (!hop) {
        hop = taoPhanTu("div", "warning-box");
        hop.id = "canhBaoVector";
        $("adminMessage").after(hop);
    }
    hop.textContent = chu;
    hop.style.display = chu ? "block" : "none";
}

function layToken() {
    return localStorage.getItem("token");
}

function yeuCauDangNhap(chu) {
    localStorage.removeItem("token");
    $("adminPanel").style.display = "none";
    $("editSection").style.display = "none";
    $("loginLink").style.display = "block";
    hienThongBao(chu, true);
}

// Đọc thông báo lỗi "detail" của FastAPI (chuỗi, hoặc mảng lỗi 422)
async function docLoi(res) {
    try {
        const data = await res.json();
        if (typeof data.detail === "string") return data.detail;
        if (Array.isArray(data.detail)) return data.detail.map(d => d.msg || JSON.stringify(d)).join("; ");
    } catch (e) { /* không phải JSON */ }
    return `Lỗi máy chủ (mã ${res.status})`;
}

async function goiApi(duongDan, tuyChon = {}) {
    const res = await fetch(`${API_BASE}${duongDan}`, {
        ...tuyChon,
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${layToken()}`,
            ...(tuyChon.headers || {}),
        },
    });
    if (res.status === 401) {
        yeuCauDangNhap("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
        throw new Error("401");
    }
    return res;
}

async function khoiDong() {
    if (!layToken()) {
        $("loginLink").style.display = "block";
        hienThongBao("Bạn chưa đăng nhập. Vui lòng đăng nhập ở trang tra cứu.", true);
        return;
    }
    let me;
    try {
        const res = await goiApi("/api/me");
        if (!res.ok) {
            hienThongBao(await docLoi(res), true);
            return;
        }
        me = await res.json();
    } catch (e) {
        if (e.message !== "401") hienThongBao("Không kết nối được máy chủ.", true);
        return;
    }

    vaiTro = me.role;
    if (vaiTro !== "bac_si" && vaiTro !== "admin") {
        hienThongBao("Tài khoản của bạn không có quyền xem trang duyệt dữ liệu.", true);
        return;
    }
    $("roleInfo").textContent = vaiTro === "bac_si"
        ? `Thầy thuốc: ${me.ten || ""} (được duyệt, từ chối, sửa)`
        : `Quản trị: ${me.ten || ""} (chỉ xem, không duyệt / sửa)`;
    $("adminPanel").style.display = "block";
    await taiDanhSach();
}

async function taiDanhSach() {
    try {
        const res = await goiApi(`/api/admin/ban-ghi?trang_thai=${encodeURIComponent(trangThaiDangLoc)}`);
        if (!res.ok) {
            hienThongBao(await docLoi(res), true);
            return;
        }
        const data = await res.json();
        danhSach = Array.isArray(data.ban_ghi) ? data.ban_ghi : [];
        veDanhSach();
    } catch (e) {
        if (e.message !== "401") hienThongBao("Không kết nối được máy chủ.", true);
    }
}

function giaTriHienThi(v) {
    if (Array.isArray(v)) return v.length ? v.join(", ") : "(trống)";
    if (v === null || v === undefined || v === "") return "(trống)";
    return String(v);
}

function veDanhSach() {
    const hop = $("pendingList");
    hop.replaceChildren();
    const loc = danhSach.filter(b => !loaiDangLoc || b.loai === loaiDangLoc);
    const tenLoc = TEN_TRANG_THAI[trangThaiDangLoc] || trangThaiDangLoc;
    $("pendingCount").textContent = `${tenLoc}: ${loc.length} mục`;
    if (!loc.length) {
        hop.appendChild(taoPhanTu("p", "", `Không có mục nào (${tenLoc.toLowerCase()}).`));
        return;
    }
    loc.forEach(b => hop.appendChild(taoThe(b)));
}

function taoThe(b) {
    const nd = b.noi_dung || {};
    const the = taoPhanTu("div", "admin-card");
    the.appendChild(taoPhanTu("h3", "", nd.ten || b.ten || "(chưa có tên)"));
    the.appendChild(taoPhanTu("div", "card-meta",
        `${TEN_LOAI[b.loai] || b.loai} · Mã: ${b.id} · Nguồn: ${giaTriHienThi(nd.nguon_sach)} · Trang: ${giaTriHienThi(nd.trang)}`));
    const tt = b.verification_status || "pending";
    the.appendChild(taoPhanTu("div", `card-status status-${tt}`,
        `Trạng thái: ${TEN_TRANG_THAI[tt] || tt} · Phiên bản: ${b.phien_ban ?? 1}`));

    // Tên file hình chỉ hiện dạng chữ (không tải ảnh từ đường dẫn trong dữ liệu)
    const dongHinh = taoPhanTu("div", "card-field");
    dongHinh.appendChild(taoPhanTu("span", "nhan", "Hình: "));
    const hinh = typeof nd.hinh === "string" ? nd.hinh.trim() : "";
    dongHinh.appendChild(taoPhanTu("span", "", hinh || "(chưa có hình)"));
    the.appendChild(dongHinh);

    Object.keys(nd).filter(k => !TRUONG_AN.has(k)).forEach(k => {
        const dong = taoPhanTu("div", "card-field");
        dong.appendChild(taoPhanTu("span", "nhan", `${NHAN_TRUONG[k] || k}: `));
        dong.appendChild(taoPhanTu("span", "", giaTriHienThi(nd[k])));
        the.appendChild(dong);
    });

    // Chỉ thầy thuốc có nút thao tác; quản trị chỉ xem ở mọi trạng thái.
    if (vaiTro === "bac_si") {
        const nhom = taoPhanTu("div", "card-actions");
        let cacNut;
        if (tt === "pending") {
            const nutDuyet = taoPhanTu("button", "btn-approve", "Duyệt");
            const nutTuChoi = taoPhanTu("button", "btn-reject", "Từ chối");
            const nutSua = taoPhanTu("button", "btn-edit", "Sửa");
            cacNut = [nutDuyet, nutTuChoi, nutSua];
            nutDuyet.addEventListener("click", () => doiTrangThai(b, "verified", cacNut));
            nutTuChoi.addEventListener("click", () => doiTrangThai(b, "rejected", cacNut));
            nutSua.addEventListener("click", () => moFormSua(b));
        } else {
            // Bản đã duyệt / đã từ chối: chỉ mở lại để sửa (lưu xong quay về chờ duyệt)
            const nutMoLai = taoPhanTu("button", "btn-edit", "Mở lại để sửa");
            cacNut = [nutMoLai];
            nutMoLai.addEventListener("click", () => moFormSua(b));
        }
        cacNut.forEach(n => nhom.appendChild(n));
        the.appendChild(nhom);
    }
    return the;
}

function baoKetQua(data, viec) {
    const ha = Array.isArray(data.benh_bi_ha) ? data.benh_bi_ha : [];
    const hopHa = $("benhBiHa");
    if (ha.length) {
        hopHa.textContent = `Các bệnh đã được đưa về "Chờ duyệt" (cần duyệt lại riêng): `
            + ha.map(x => `${x.id} (phiên bản ${x.phien_ban_cu} → ${x.phien_ban_moi})`).join(", ");
        hopHa.style.display = "block";
    } else {
        hopHa.textContent = "";
        hopHa.style.display = "none";
    }
    if (data.vector_dong_bo === false) {
        hienCanhBao(`${viec} đã lưu, NHƯNG bộ tìm kiếm chưa cập nhật được. ${data.canh_bao || ""} `
            + "Hãy báo người quản trị chạy lệnh: python -m backend.ingest");
    } else {
        hienCanhBao("");
    }
    if (data.canh_bao_audit) hienThongBao(`${viec} xong. ${data.canh_bao_audit}`, true);
    else hienThongBao(`${viec} xong.`);
}

// 409: người khác đã đổi bản ghi sau khi trang này tải -> không ghi, tải lại danh sách
async function xuLyXungDot(res, maBanGhi) {
    const chiTiet = await docLoi(res);
    dongFormSua();
    await taiDanhSach();
    hienThongBao(`Không lưu: bản ghi ${maBanGhi} đã bị người khác thay đổi trong lúc bạn đang xem. `
        + `Danh sách đã được tải lại, vui lòng xem lại nội dung mới rồi làm lại. (${chiTiet})`, true);
}

async function doiTrangThai(b, trangThai, cacNut) {
    const viec = trangThai === "verified" ? "Duyệt" : "Từ chối";
    const ghiChu = window.prompt(`${viec} "${b.ten || b.id}" (${b.id}).\nGhi chú (ví dụ: đã đối chiếu sách trang ...):`, "");
    if (ghiChu === null) return;
    if (trangThai === "rejected" && !ghiChu.trim()) {
        hienThongBao("Từ chối cần ghi lý do.", true);
        return;
    }
    let xacNhan = `Xác nhận ${viec.toLowerCase()} ${TEN_LOAI[b.loai] || b.loai} ${b.id}?`;
    if (trangThai === "rejected" && anhHuongBenh(b.loai, b.verification_status)) xacNhan += "\n" + CANH_BAO_BENH_LIEN_QUAN;
    if (!window.confirm(xacNhan)) return;

    cacNut.forEach(n => { n.disabled = true; });
    try {
        const res = await goiApi(`/api/admin/duyet/${encodeURIComponent(b.loai)}/${encodeURIComponent(b.id)}`, {
            method: "POST",
            body: JSON.stringify({ trang_thai: trangThai, ghi_chu: ghiChu.trim(), phien_ban_du_kien: b.phien_ban ?? 1 }),
        });
        if (res.status === 409) {
            await xuLyXungDot(res, b.id);
            return;
        }
        if (!res.ok) {
            hienThongBao(await docLoi(res), true);  // detail đã nói rõ lý do
            cacNut.forEach(n => { n.disabled = false; });
            return;
        }
        const kq = await res.json();
        await taiDanhSach();
        baoKetQua(kq, viec);
    } catch (e) {
        if (e.message !== "401") {
            hienThongBao("Không kết nối được máy chủ.", true);
            cacNut.forEach(n => { n.disabled = false; });
        }
    }
}

function moFormSua(b) {
    const nd = b.noi_dung || {};
    const tt = b.verification_status || "pending";
    dangSua = { loai: b.loai, id: b.id, ban_ghi: nd, phien_ban: b.phien_ban ?? 1, trang_thai: tt };
    $("editTitle").textContent = `Sửa ${TEN_LOAI[b.loai] || b.loai} ${b.id}`;
    const canhBao = $("editWarning");
    if (tt === "pending") {
        canhBao.textContent = "";
        canhBao.style.display = "none";
    } else {
        canhBao.textContent = `Mục này đang ở trạng thái "${TEN_TRANG_THAI[tt] || tt}". `
            + "Sau khi lưu sửa, mục sẽ quay về \"Chờ duyệt\" và KHÔNG được dùng để trả lời "
            + "cho đến khi thầy thuốc duyệt lại."
            + (anhHuongBenh(b.loai, tt) ? " " + CANH_BAO_BENH_LIEN_QUAN : "");
        canhBao.style.display = "block";
    }
    const form = $("editForm");
    form.replaceChildren();
    (TRUONG_SUA[b.loai] || []).forEach(([k, nhan, kieu]) => {
        const id = `sua_${k}`;
        const label = taoPhanTu("label", "", kieu === "ds" ? `${nhan} (mỗi mục một dòng)` : nhan);
        label.htmlFor = id;
        let o;
        if (kieu === "ds" || kieu === "doan") {
            o = document.createElement("textarea");
            o.rows = 3;
            o.value = kieu === "ds" ? (Array.isArray(nd[k]) ? nd[k].join("\n") : "") : (nd[k] ?? "");
        } else {
            o = document.createElement("input");
            o.type = kieu === "so" ? "number" : "text";
            if (kieu === "so") { o.min = "0"; o.step = "1"; o.inputMode = "numeric"; }
            o.value = nd[k] ?? (kieu === "so" ? 0 : "");
        }
        o.id = id;
        o.dataset.truong = k;
        o.dataset.kieu = kieu;
        form.appendChild(label);
        form.appendChild(o);
    });
    $("editNote").value = "";
    $("editSection").style.display = "block";
    $("editSection").scrollIntoView({ behavior: "smooth" });
}

function dongFormSua() {
    dangSua = null;
    $("editSection").style.display = "none";
    $("editForm").replaceChildren();
}

function giongNhau(a, b) {
    return JSON.stringify(a) === JSON.stringify(b);
}

async function luuSua() {
    if (!dangSua) return;
    const ghiChu = $("editNote").value.trim();
    if (!ghiChu) {
        hienThongBao("Vui lòng ghi lý do sửa.", true);
        return;
    }
    const thayDoi = {};
    for (const o of $("editForm").querySelectorAll("[data-truong]")) {
        const k = o.dataset.truong;
        let v;
        if (o.dataset.kieu === "ds") {
            v = o.value.split("\n").map(x => x.trim()).filter(Boolean);
        } else if (o.dataset.kieu === "so") {
            if (!/^\d+$/.test(o.value.trim())) {
                hienThongBao("Trang phải là số nguyên không âm.", true);
                return;
            }
            v = parseInt(o.value, 10);
        } else {
            v = o.value.trim();
        }
        const cu = dangSua.ban_ghi[k] ?? (o.dataset.kieu === "ds" ? [] : (o.dataset.kieu === "so" ? 0 : ""));
        if (!giongNhau(v, cu)) thayDoi[k] = v;
    }
    if (!Object.keys(thayDoi).length) {
        hienThongBao("Chưa có thay đổi nào.", true);
        return;
    }
    const loiNhac = dangSua.trang_thai === "pending"
        ? `Lưu sửa ${dangSua.id}? Sau khi sửa, mục này phải được duyệt lại.`
        : `Lưu sửa ${dangSua.id}? Mục đang "${TEN_TRANG_THAI[dangSua.trang_thai] || dangSua.trang_thai}" `
          + "sẽ quay về \"Chờ duyệt\" và không được dùng để trả lời cho đến khi duyệt lại."
          + (anhHuongBenh(dangSua.loai, dangSua.trang_thai) ? "\n" + CANH_BAO_BENH_LIEN_QUAN : "");
    if (!window.confirm(loiNhac)) return;

    const nut = $("saveEditBtn");
    nut.disabled = true;
    try {
        const res = await goiApi(`/api/admin/sua/${encodeURIComponent(dangSua.loai)}/${encodeURIComponent(dangSua.id)}`, {
            method: "PUT",
            body: JSON.stringify({ thay_doi: thayDoi, ghi_chu: ghiChu, phien_ban_du_kien: dangSua.phien_ban }),
        });
        if (res.status === 409) {
            await xuLyXungDot(res, dangSua.id);
            return;
        }
        if (!res.ok) {
            hienThongBao(`Sửa không được: ${await docLoi(res)}`, true);
            return;
        }
        const kq = await res.json();
        dongFormSua();
        await taiDanhSach();
        baoKetQua(kq, "Sửa");
    } catch (e) {
        if (e.message !== "401") hienThongBao("Không kết nối được máy chủ.", true);
    } finally {
        nut.disabled = false;
    }
}

document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".filter-btn[data-loai]").forEach(nut => {
        nut.addEventListener("click", () => {
            document.querySelectorAll(".filter-btn[data-loai]").forEach(n => n.classList.remove("active"));
            nut.classList.add("active");
            loaiDangLoc = nut.dataset.loai || "";
            veDanhSach();
        });
    });
    document.querySelectorAll(".filter-btn[data-trang-thai]").forEach(nut => {
        nut.addEventListener("click", async () => {
            document.querySelectorAll(".filter-btn[data-trang-thai]").forEach(n => n.classList.remove("active"));
            nut.classList.add("active");
            trangThaiDangLoc = nut.dataset.trangThai || "pending";
            dongFormSua();
            await taiDanhSach();
        });
    });
    $("reloadBtn").addEventListener("click", async () => {
        const nut = $("reloadBtn");
        nut.disabled = true;
        try { await taiDanhSach(); } finally { nut.disabled = false; }
    });
    $("saveEditBtn").addEventListener("click", luuSua);
    $("cancelEditBtn").addEventListener("click", dongFormSua);
    khoiDong();
});
