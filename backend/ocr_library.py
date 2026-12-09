"""Tra trang PDF theo OCR. Kết quả công khai chỉ gồm thông tin thư mục."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile

from backend.redflag import bo_dau


SACH = {
    "duoc-hoc-co-truyen": ("Dược học cổ truyền", "trang-", 469),
    "nam-duoc-than-hieu": ("Nam dược thần hiệu", "trang-pdf-", 501),
}
TU_DEM = set(
    "anh ban minh em toi muon can tim tra giup cho ve cua o la co the gi nao "
    "sach trang viet nam duoc than hieu hoc co truyen tai lieu nam duoc biet hoi "
    "nhu nao the trong xem tu mot cach chu de thong tin vui long".split()
)


def xay_chi_muc(thu_muc: Path) -> int:
    """Dựng chỉ mục mới rồi thay thế nguyên tử sau khi đủ toàn bộ trang."""
    dich = thu_muc / "pages.sqlite3"
    with NamedTemporaryFile(dir=thu_muc, suffix=".sqlite3", delete=False) as f:
        tam = Path(f.name)
    dem = 0
    try:
        with closing(sqlite3.connect(tam)) as db, db:
            db.execute("CREATE VIRTUAL TABLE pages USING fts5(book UNINDEXED, page UNINDEXED, body)")
            for ma, (ten, tien_to, so_trang) in SACH.items():
                for trang in range(1, so_trang + 1):
                    tep = thu_muc / ma / "ocr" / f"{tien_to}{trang:03d}.txt"
                    chu = tep.read_text(encoding="utf-8-sig", errors="replace")
                    db.execute("INSERT INTO pages VALUES (?, ?, ?)", (ten, trang, bo_dau(chu)))
                    dem += 1
        os.replace(tam, dich)
    finally:
        tam.unlink(missing_ok=True)
    return dem


def tim_trang_tham_khao(cau_hoi: str) -> list[str]:
    index = Path(os.environ.get("DONG_Y_OCR_INDEX", "reference-library/pages.sqlite3"))
    tu = dict.fromkeys(re.findall(r"[a-z]+", bo_dau(cau_hoi[:1200])))
    tu_khoa = [x for x in tu if x not in TU_DEM and len(x) > 1][:8]
    if len(tu_khoa) < 2 or not index.is_file():
        return []

    query = (
        '"' + " ".join(tu_khoa) + '"' if len(tu_khoa) == 2
        else "NEAR(" + " ".join(f'"{x}"' for x in tu_khoa) + ", 8)"
    )
    try:
        with closing(sqlite3.connect(index.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute(
                "SELECT book, page FROM pages WHERE pages MATCH ? ORDER BY bm25(pages), page LIMIT 3",
                (query,),
            ).fetchall()
    except sqlite3.Error as exc:
        print(f"[ocr_library] Không đọc được chỉ mục: {type(exc).__name__}")
        return []
    return [f"{book}, trang PDF {page} (OCR chưa thẩm định)" for book, page in rows]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Dựng chỉ mục từ hai bộ OCR theo trang.")
    parser.add_argument("thu_muc", type=Path)
    args = parser.parse_args()
    print(f"Đã lập chỉ mục {xay_chi_muc(args.thu_muc)} trang PDF")
