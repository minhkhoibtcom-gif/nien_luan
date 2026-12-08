"""Chép toàn bộ dữ liệu từ database Supabase cũ sang project Supabase mới (đổi vùng).

Chuẩn bị trong .streamlit/secrets.toml:
    [postgres]          # database CŨ (đang dùng)
    url = "..."
    [postgres_new]      # database MỚI: chuỗi kết nối "Session pooler" (cổng 5432) của project mới
    url = "..."

Chạy từ thư mục gốc:
    venv\\Scripts\\python scripts\\migrate_db.py            # chép (database mới phải đang trống)
    venv\\Scripts\\python scripts\\migrate_db.py --check    # chỉ so số dòng hai bên, không ghi gì

Script tạo bảng trên database mới (giống app), chép 7 bảng giữ nguyên mã (user_id, order_id...), đặt lại bộ đếm
mã tự tăng, bật RLS, rồi so số dòng. Database cũ chỉ được đọc. Không in chuỗi kết nối hay mật khẩu.
Chép xong: đổi [postgres] url sang chuỗi "Transaction pooler" (cổng 6543) của project mới, xóa mục [postgres_new],
và sửa Secrets trên Streamlit Cloud giống vậy.
"""
import re
import sys
import tomllib
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # để import được back_end/ khi chạy file trực tiếp

# Thứ tự chép: bảng cha trước bảng con (khóa ngoại)
TABLES = ["users", "orders", "order_items", "combos", "combo_items", "sessions", "reviews"]
IDENTITY = {"users": "user_id", "orders": "order_id", "order_items": "line_id", "reviews": "review_id"}


def load_urls():
    secrets = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text(encoding="utf-8"))
    old = secrets.get("postgres", {}).get("url")
    new = secrets.get("postgres_new", {}).get("url")
    if not old or not new:
        sys.exit("Thiếu url trong mục [postgres] (cũ) hoặc [postgres_new] (mới) của .streamlit/secrets.toml.")
    if old == new:
        sys.exit("[postgres] và [postgres_new] đang trỏ cùng một database.")
    return old, new


def where(url):
    """Chỉ lấy tên máy chủ (có mã vùng) để in ra, không lộ mật khẩu."""
    m = re.search(r"@([^:/?]+)", url)
    return m.group(1) if m else "?"


def connect(url):
    return psycopg.connect(url, prepare_threshold=None, connect_timeout=15)


def columns(conn, table):
    rows = conn.execute("SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
                        (table,)).fetchall()
    return [r[0] for r in rows]


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def compare(old, new):
    ok = True
    for t in TABLES:
        a, b = count(old, t), count(new, t)
        ok &= a == b
        print(f"  {t:12s} cũ {a:5d} | mới {b:5d} {'✓' if a == b else '✗ KHÁC'}")
    return ok


def main():
    from back_end.db import NEW_USER_COLUMNS, SCHEMA  # cấu trúc bảng giống hệt app

    old_url, new_url = load_urls()
    print(f"Cũ : {where(old_url)}\nMới: {where(new_url)}")
    with connect(old_url) as old, connect(new_url) as new:
        old.read_only = True
        if "--check" in sys.argv:
            sys.exit(0 if compare(old, new) else 1)

        new.autocommit = True
        new.execute(SCHEMA)
        for col, kind in NEW_USER_COLUMNS.items():
            new.execute(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col} {kind}")
        if any(count(new, t) for t in TABLES):
            sys.exit("Database mới đã có dữ liệu, dừng lại để tránh chép trùng. "
                     "Dùng --check để so số dòng.")

        new.autocommit = False
        with new.transaction():  # lỗi giữa chừng thì database mới quay về trống
            for t in TABLES:
                cols = [c for c in columns(old, t) if c in set(columns(new, t))]
                col_sql = ", ".join(cols)
                rows = old.execute(f"SELECT {col_sql} FROM {t}").fetchall()
                if rows:
                    with new.cursor() as cur:
                        with cur.copy(f"COPY {t} ({col_sql}) FROM STDIN") as cp:
                            for r in rows:
                                cp.write_row(r)
                print(f"  đã chép {t}: {len(rows)} dòng")
            # Đặt lại bộ đếm mã tự tăng để tài khoản / đơn tạo sau không trùng mã đã chép
            for t, col in IDENTITY.items():
                new.execute(f"SELECT setval(pg_get_serial_sequence('{t}', '{col}'), "
                            f"COALESCE((SELECT MAX({col}) FROM {t}), 0) + 1, false)")
            for t in TABLES:
                new.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        print("Đã đặt lại bộ đếm mã và bật RLS cho các bảng.\nSo số dòng:")
        if compare(old, new):
            print("Xong. Đổi [postgres] url sang project mới (Transaction pooler, cổng 6543), xóa [postgres_new], "
                  "rồi sửa Secrets trên Streamlit Cloud.")
        else:
            sys.exit("Số dòng hai bên khác nhau, kiểm tra lại trước khi đổi chuỗi kết nối.")


if __name__ == "__main__":
    main()
