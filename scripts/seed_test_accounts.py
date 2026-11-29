"""Tạo tài khoản khách để test (mặc định 100), xóa được bằng --delete.

Mỗi tài khoản lấy khẩu vị của một khách ngẫu nhiên trong dataset review (data/taste/, khách đã được xếp cụm):
- Món hay gọi (tự chọn) = các nhóm món khách đó đã nhắc; kênh mua = kênh của khách (nếu có).
- 1–3 đơn Hoàn tất gồm chính các món khách đó đã nhắc trong review (món có trong menu), đánh giá theo số sao
  trung bình các review của khách. Nhờ vậy app xếp cụm cho tài khoản theo đơn hàng.

Ghi vào database PostgreSQL (Supabase) cấu hình trong mục [postgres] của .streamlit/secrets.toml.
Email dạng khach001@test.local, cùng mật khẩu TEST_PASSWORD bên dưới.

    python scripts/seed_test_accounts.py            # tạo 100 tài khoản (bỏ qua email đã có)
    python scripts/seed_test_accounts.py 30         # tạo 30 tài khoản
    python scripts/seed_test_accounts.py --status-orders  # thêm 3–4 đơn Chờ xác nhận, Đang giao, Đã hủy cho tài khoản test
    python scripts/seed_test_accounts.py --delete   # xóa mọi tài khoản @test.local cùng đơn hàng của họ
"""
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # để import được core/ khi chạy file trực tiếp

from core import auth
from core import combos
from core import db
from core import orders
from core.menu import load_menu
from core.segmentation import CHANNELS, DATA_DIR, SELECTABLE_GROUPS, trained

DOMAIN = "test.local"
TEST_PASSWORD = "Test@12345"
SEED = 2026

LAST = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Võ", "Đặng", "Bùi", "Đỗ", "Ngô", "Dương", "Lý"]
MIDDLE = {"Nam": ["Văn", "Minh", "Quốc", "Hoàng", "Đức", "Gia"], "Nữ": ["Thị", "Ngọc", "Thu", "Bảo", "Khánh", "Mỹ"]}
FIRST = {"Nam": ["An", "Bình", "Khoa", "Huy", "Phúc", "Tuấn", "Long", "Nam", "Khôi", "Đạt", "Hiếu", "Tài"],
         "Nữ": ["Anh", "Linh", "Trang", "Vy", "Nhi", "Hân", "Thảo", "Uyên", "Mai", "Hương", "Ngân", "Yến"]}
ADDRESSES = [("Ninh Kiều", "Cần Thơ"), ("Cái Răng", "Cần Thơ"), ("Bình Thủy", "Cần Thơ"),
             ("Quận 1", "TP. Hồ Chí Minh"), ("Thủ Đức", "TP. Hồ Chí Minh"), ("Bình Thạnh", "TP. Hồ Chí Minh")]


def create(n):
    rng = random.Random(SEED)
    model = trained()
    menu_ids = set(load_menu()["item_id"])
    reviews = pd.read_csv(DATA_DIR / "review_items.csv", encoding="utf-8-sig")
    stars = reviews.groupby("reviewer_hash")["stars"].mean()
    liked = reviews[(reviews["weight"] >= 0) & reviews["item_id"].isin(menu_ids)]
    items_of = liked.groupby("reviewer_hash")["item_id"].apply(list)
    pool = model.customers[model.customers["reviewer_hash"].isin(items_of.index)].reset_index(drop=True)
    now = datetime.now().replace(microsecond=0)
    made, skipped = 0, 0
    for i, idx in enumerate(rng.sample(range(len(pool)), min(n, len(pool))), start=1):
        row = pool.loc[idx]
        email = f"khach{i:03d}@{DOMAIN}"
        gender = rng.choice(["Nam", "Nữ"])
        name = f"{rng.choice(LAST)} {rng.choice(MIDDLE[gender])} {rng.choice(FIRST[gender])}"
        phone = "09" + "".join(rng.choice("0123456789") for _ in range(8))
        commune, province = rng.choice(ADDRESSES)
        line = f"{rng.randint(1, 300)} đường số {rng.randint(1, 30)}"
        try:
            user_id = auth.register(name, email, TEST_PASSWORD, TEST_PASSWORD, phone)
        except auth.AuthError:
            skipped += 1
            continue
        groups = [g for g in SELECTABLE_GROUPS if row[g] > 0]
        auth.update_profile(user_id, {
            "name": name, "phone": phone, "address_line": line, "address_commune": commune,
            "address_province": province, "taste_groups": groups,
            "channel": row["kenh"] if row["kenh"] in CHANNELS else None})

        items = items_of[row["reviewer_hash"]]
        rating = min(5, max(1, round(stars[row["reviewer_hash"]])))
        form = {"name": name, "phone": phone, "shipping_line": line, "shipping_commune": commune,
                "shipping_province": province, "payment_method": "cod"}
        for _ in range(rng.randint(1, 3)):
            cart = {}
            for item in items:
                cart[item] = cart.get(item, 0) + 1
            order_id = orders.place_order(user_id, cart, list(cart), form, segment=str(row["Segment"]))
            stamp = (now - timedelta(days=rng.randint(1, 60), hours=rng.randint(0, 10))).isoformat(" ")
            with db.connect() as conn:
                conn.execute("UPDATE orders SET status = 'completed', created_at = ?, updated_at = ?,"
                             " rating = ?, rated_at = ? WHERE order_id = ?", (stamp, stamp, rating, stamp, order_id))
        made += 1
        print(f"{email}: {row['Segment']} ({', '.join(items)}; {rating} sao)")
    print(f"\nĐã tạo {made} tài khoản, bỏ qua {skipped} email đã có. Database: {db.describe()}")


def status_orders():
    """Thêm 3–4 đơn cho mỗi trạng thái Chờ xác nhận, Đang giao, Đã hủy (đơn Hoàn tất đã có từ lúc tạo tài khoản),
    đặt bởi các tài khoản test ngẫu nhiên. Đơn chờ / đang giao là đơn hôm nay; đơn hủy trong 1–20 ngày trước."""
    from core import shared  # user_segment dùng được ngoài Streamlit
    rng = random.Random()
    users = [u for u in auth.all_customers() if u["email"].endswith(f"@{DOMAIN}")]
    if not users:
        sys.exit("Chưa có tài khoản test, chạy python scripts/seed_test_accounts.py trước.")
    extras = list(load_menu().query("group != 'Món chính'")["item_id"])
    now = datetime.now().replace(microsecond=0)
    for status in ("pending", "shipping", "cancelled"):
        for u in rng.sample(users, rng.randint(3, 4)):
            segment, _ = shared.user_segment(u)
            combo = combos.pick_for(segment) if segment else None
            cart = {combo.combo_id if combo else "ga_ran": 1}
            if rng.random() < 0.5:
                cart[rng.choice(extras)] = rng.randint(1, 2)
            form = {"name": u["name"], "phone": u["phone"], "shipping_line": u["address_line"],
                    "shipping_commune": u["address_commune"], "shipping_province": u["address_province"],
                    "payment_method": rng.choice(["cod", "bank_transfer"])}
            order_id = orders.place_order(u["user_id"], cart, list(cart), form, segment=segment)
            when = now - (timedelta(days=rng.randint(1, 20)) if status == "cancelled"
                          else timedelta(minutes=rng.randint(5, 240)))
            stamp = when.isoformat(" ")
            with db.connect() as conn:
                conn.execute("UPDATE orders SET status = ?, created_at = ?, updated_at = ? WHERE order_id = ?",
                             (status, stamp, stamp, order_id))
            print(f"{orders.order_code(order_id)} {orders.STATUS_LABEL[status]}: {u['email']} ({segment})")
    print(f"Database: {db.describe()}")


def delete():
    with db.connect() as conn:
        n = conn.execute("DELETE FROM users WHERE role = 'user' AND email LIKE ?", (f"%@{DOMAIN}",)).rowcount
    print(f"Đã xóa {n} tài khoản @{DOMAIN} (đơn hàng của họ bị xóa theo). Database: {db.describe()}")


if __name__ == "__main__":
    if "--delete" in sys.argv:
        delete()
    elif "--status-orders" in sys.argv:
        status_orders()
    else:
        nums = [a for a in sys.argv[1:] if a.isdigit()]
        create(int(nums[0]) if nums else 100)
