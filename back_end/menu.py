"""Thực đơn, lớp Combo và combo mặc định.

Thực đơn (data/menu.csv): 37 món lẻ, mã món trùng với item_id trong newdata/item_vectors.csv (bộ tag dùng để
gợi ý theo khẩu vị). Combo của app tạo riêng (combos.py), không nằm trong menu.
Tên món là tên chung, giá là giá giả định khớp với tag giá (dưới 40.000₫ rẻ, dưới 100.000₫ trung bình).
FASTBITE là tên cửa hàng giả định của đồ án.

Combo được random mỗi tuần theo tag yêu thích của từng cụm khẩu vị (combos.py), admin duyệt rồi mới áp dụng.
Giá lẻ của combo tính tự động từ menu.csv.
Ảnh món: front_end/assets/products/<item_id>.(png|jpg|jpeg|webp), ảnh combo: front_end/assets/products/<combo_id>.*;
chưa có ảnh thì dùng biểu tượng của nhóm món.
"""
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from k_mean.model import read_table

ROOT = Path(__file__).resolve().parent.parent  # thư mục gốc của dự án
MENU_FILE = ROOT / "data" / "menu.csv"
IMAGE_DIR = ROOT / "front_end" / "assets" / "products"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
MENU_SOURCE = "Thực đơn giả định, mã món theo bộ tag item_vectors.csv; tên và giá do nhóm đặt."

CATEGORY_ICON = {
    "Gà giòn": "🍗", "Mì Ý": "🍝", "Cơm": "🍚", "Burger": "🍔",
    "Món thêm": "🍟", "Món phụ": "🍨", "Thức uống": "🥤",
}
# Nhóm lớn (cột group của menu.csv): món chính gồm gà giòn, mì Ý, cơm, burger;
# món thêm = khoai, gà viên, salad, súp; món phụ = tráng miệng
GROUP_ICON = {"Món chính": "🍗", "Món thêm": "🍟", "Món phụ": "🍨", "Thức uống": "🥤"}
NOT_IN_COMBO = set()  # món chỉ bán lẻ, không đưa vào combo (menu hiện tại không có)
# Mã món của menu cũ (57 món) -> món gần nhất của menu hiện tại. Đơn cũ trên database và combo đã lưu có mã cũ
# được tính vào mã mới; mã không có ở đây và không còn trong menu.csv thì bị bỏ qua khi tính combo.
MERGED_INTO = {
    **dict.fromkeys(["G01", "G02", "G03", "G04", "G06"], "ga_ran"),
    **dict.fromkeys(["G11", "G12", "G13"], "ga_ran_cay"),
    **dict.fromkeys(["G21", "G22", "G31"], "ga_xot_mam_toi"), "G32": "ga_popcorn",
    **dict.fromkeys(["M01", "M02", "M03", "M04", "M05"], "mi_y_xuc_xich"), "M06": "mi_y_ga_ran",
    "C01": "com_ga_ran", "C05": "com_ga_ran", "C02": "com_zinger_gravy", "C03": "com_ga_mam_toi", "C04": "com_ga_nanban",
    **dict.fromkeys(["B01", "B03", "B05", "B06"], "burger_ga_yo"), "B02": "burger_tom", "B04": "burger_zinger",
    **dict.fromkeys(["P01", "P02", "P04", "P12"], "khoai_tay_chien"), "P03": "khoai_lac_pho_mai",
    "P05": "sup_rong_bien", "P11": "sup_rong_bien", "P10": "bap_cai_tron",
    **dict.fromkeys(["T01", "T08", "T10"], "banh_trung"), **dict.fromkeys(["T02", "T03", "T04", "T06", "T09"], "kem"),
    **dict.fromkeys(["N01", "N02", "N03", "N10"], "pepsi"), "N04": "seven_up", "N11": "seven_up",
    "N09": "pepsi_khong_duong", **dict.fromkeys(["N05", "N06", "N07", "N08", "N12", "N13"], "lipton"),
}


# ---------- Tìm món theo tên ----------
# Cùng cách so khớp với gợi ý trong trình duyệt (hàm search ở front_end/search.py): sửa một bên thì sửa bên kia.

def plain(text):
    """Chữ thường, bỏ dấu tiếng Việt: tìm "ga gion" vẫn ra "Gà Giòn"."""
    text = unicodedata.normalize("NFD", str(text).lower()).replace("đ", "d")
    return re.sub("[\u0300-\u036f]", "", text)


# Cách gọi khác của loại món: tìm "nước ngọt", "tráng miệng" vẫn ra đúng loại
CATEGORY_WORDS = {"Thức uống": "nước ngọt đồ uống", "Món phụ": "tráng miệng", "Mì Ý": "spaghetti", "Gà giòn": "gà rán"}


def search_category(category):
    return f"{category} {CATEGORY_WORDS.get(category, '')}".strip()


def _words(text):
    return re.findall("[a-z0-9]+", plain(text))


def _distance(a, b):
    """Số lỗi gõ để a thành b: thừa, thiếu, sai một chữ hoặc gõ đảo hai chữ liền nhau."""
    before, prev = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (x != y)))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                row[j] = min(row[j], before[j - 2] + 1)
        before, prev = prev, row
    return prev[-1]


def _token_score(token, word):
    """Càng nhỏ càng giống; None = không giống."""
    if word == token:
        return 0
    if word.startswith(token):
        return 1
    if len(token) >= 2 and token in word:
        return 2
    allow = 2 if len(token) >= 6 else 1 if len(token) >= 4 else 0
    if not allow:
        return None
    d = min(_distance(token, word), _distance(token, word[:len(token)]))
    return 10 + d if d <= allow else None  # gõ sai chính tả


def search(query, menu):
    """Các món khớp từ khóa, giống nhất đứng trước: mọi từ phải khớp tên món hoặc loại món, không phân biệt dấu.
    Không có món nào khớp đúng chữ thì lấy các món gần giống (sai 1–2 ký tự)."""
    tokens = _words(query)
    if not tokens:
        return menu
    phrase, found = " ".join(tokens), []
    for n, r in enumerate(menu.itertuples()):
        name, total = _words(r.name), 0
        for t in tokens:
            scores = [_token_score(t, w) for w in name]
            scores += [None if s is None else s + 3 for s in (_token_score(t, w) for w in _words(search_category(r.category)))]
            scores = [s for s in scores if s is not None]
            if not scores:
                break
            total += min(scores)
        else:
            full = " ".join(name)
            total -= 2 if full.startswith(phrase) else 1 if phrase in full else 0
            found.append((total, n))
    found = [f for f in found if f[0] < 10] or found
    return menu.iloc[[n for _, n in sorted(found)]]


@dataclass(frozen=True)
class Combo:
    combo_id: str
    name: str
    segment: str
    people: str            # cỡ phục vụ, hiển thị trên thẻ
    items: tuple           # ((item_id, số lượng), ...)
    price: int             # giá combo
    offer: str             # kiểu ưu đãi
    reason: str            # căn cứ từ đặc điểm cụm / dữ liệu đơn hàng
    icon: str
    day_type: str = "weekday"  # combo tuần áp dụng mọi ngày (weekend chỉ còn ở dữ liệu cũ)
    month: str | None = None  # khóa tuần, vd 2026-W48
    status: str = "active"


# Ưu đãi kèm theo trạng thái của từng khách (Output, Feedback)
RETENTION_OFFERS = {
    ("Yes", "Negative"): "Khảo sát góp ý kèm voucher xin lỗi 20.000₫.",
    ("No", "Positive"): "Voucher \"Nhớ bạn\" 30.000₫ cho đơn kế tiếp.",
    ("No", "Negative"): "Voucher 50.000₫ kèm cam kết hoàn tiền nếu giao trễ hoặc món không đạt.",
}


def load_menu(path=MENU_FILE):
    return read_table(path)  # nhận cả CSV dùng dấu ; (lưu lại bằng Excel)


def current_items(items, menu):
    """((mã, số lượng), ...) theo thực đơn hiện tại: đổi mã đã gộp sang mã còn lại (cộng dồn số lượng),
    bỏ món không còn trong thực đơn."""
    valid, out = set(menu["item_id"]), {}
    for item, qty in items:
        item = MERGED_INTO.get(item, item)
        if item in valid:
            out[item] = out.get(item, 0) + qty
    return tuple(out.items())


def list_price(combo, menu):
    prices = menu.set_index("item_id")["price"]
    return int(sum(prices[item] * qty for item, qty in combo.items))


def combo_lines(combo, menu):
    names = menu.set_index("item_id")["name"]
    return [f"{qty} {names[item]}" for item, qty in combo.items]


def combo_people(combo):
    """Số người của combo từ chuỗi "2 người" (không có số thì coi là 1)."""
    return int(combo.people.split()[0]) if combo.people[:1].isdigit() else 1


def retention_offer(output=None, feedback=None):
    """Ưu đãi kèm theo trạng thái của khách; thiếu một trong hai thông tin thì không có."""
    return RETENTION_OFFERS.get((output, feedback))


def image_path(code):
    for ext in IMAGE_EXTS:
        path = IMAGE_DIR / f"{code}{ext}"
        if path.is_file():
            return path
    return None
