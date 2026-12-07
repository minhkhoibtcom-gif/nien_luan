"""Combo theo tuần: mỗi cụm khẩu vị có 2 combo random từ các món mang tag yêu thích của cụm, admin duyệt.

Quy trình mỗi tuần (khóa tuần ISO, vd "2026-W48", lưu ở cột month của bảng combos):
1. Đầu tuần, nếu chưa có combo nào của tuần thì hệ thống tự random đề xuất (status = proposed).
   Mỗi cụm 2 combo: 1 người và 2 người. Mỗi combo gồm món chính, món thêm / tráng miệng và thức uống đủ số người;
   món được chọn ngẫu nhiên với trọng số = tỷ lệ nhóm món của cụm (vd cụm Gà cay hay gọi gà cay) x (1 + 3 x số tag
   yêu thích của món), nên món hợp khẩu vị cụm dễ được chọn hơn; combo phải có ít nhất
   MIN_FAV_TAGS tag yêu thích (hoặc đủ mọi tag yêu thích nếu cụm có ít hơn). Không dùng phần nhóm (xô gà).
   Cùng tuần thì random ra cùng kết quả (hạt giống theo tuần + cụm); admin bấm "Random lại" để đổi.
2. Giá combo = giá lẻ giảm 10%, làm tròn xuống giá đuôi 5.000₫ / 9.000₫ (charm_price).
3. Admin duyệt (có thể sửa giá) -> active, áp dụng mọi ngày trong tuần. Chưa duyệt thì khách thấy combo đã duyệt
   của tuần gần nhất; chưa từng duyệt thì thấy combo mặc định (random với hạt giống cố định, không lưu database).
"""
import hashlib
import random
import time
from datetime import date, datetime, timedelta
from functools import lru_cache

from core import auth
from core.menu import Combo, combo_people, current_items, list_price, load_menu
from core.segmentation import GROUPS, SEGMENT_CODE, SEGMENT_ORDER, TAG_LABEL, item_groups, load_tags, trained

DISCOUNT = 0.10        # mọi combo giảm 10% so với giá lẻ, rồi làm tròn xuống giá đuôi 5k / 9k (charm_price)
PEOPLE = (1, 2)        # mỗi cụm 2 combo: 1 người và 2 người
MIN_FAV_TAGS = 2
FAV_WEIGHT = 3         # trọng số chọn món = 1 + FAV_WEIGHT x số tag yêu thích của món
MAX_TRIES = 200
DEFAULT_SEED = 2026
DAY_SHORT = {"weekday": "Mọi ngày", "weekend": "Thứ 7–CN", "all": "Mọi ngày"}
ICON = {"Hội Hảo Ngọt": "🍨", "Hội Gà Rán Chính Hiệu": "🍗", "Hội Khoai Giòn": "🍟", "Hội Mê Cay": "🌶️", "Hội Mì Ý": "🍝", "Hội Burger": "🍔",
        "Hội Ăn Thả Ga": "🍱"}


# ---------- Tuần ----------

def week_key(d=None):
    iso = (d or date.today()).isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def week_label(key):
    """'2026-W48' -> 'tuần 48/2026 (23/11–29/11)'."""
    year, week = int(key[:4]), int(key[6:])
    monday = date.fromisocalendar(year, week, 1)
    return f"tuần {week}/{year} ({monday:%d/%m}–{monday + timedelta(days=6):%d/%m})"


def day_type(d=None):
    return "weekend" if (d or date.today()).weekday() >= 5 else "weekday"


# ---------- Random combo từ tag yêu thích ----------

def charm_price(price):
    """Làm tròn xuống giá gần nhất có hàng nghìn là 5 hoặc 9 (…5.000₫ / …9.000₫), vd 102.600 → 99.000."""
    k = int(price) // 1000
    while k > 0 and k % 10 not in (5, 9):
        k -= 1
    return max(k, 1) * 1000


def _seed(week, segment):
    return int(hashlib.md5(f"{week}|{segment}".encode()).hexdigest()[:8], 16)


def _tags_label(tags):
    return ", ".join(TAG_LABEL.get(t, t) for t in tags)


def random_combos(segment, week, seed=None, model=None, menu=None, tags=None):
    """2 combo (1 người, 2 người) cho cụm `segment` của tuần `week` (chưa lưu)."""
    model = model or trained()
    menu = load_menu() if menu is None else menu
    tags = load_tags() if tags is None else tags
    fav = model.favorites[segment]
    need = min(MIN_FAV_TAGS, len(fav))
    rng = random.Random(_seed(week, segment) if seed is None else seed)

    item_fav = {i: [t for t in fav if i in tags.index and tags.loc[i, t] > 0] for i in menu["item_id"]}
    group_ok = ~menu["item_id"].map(lambda i: i in tags.index and tags.loc[i, "hinh_thuc:combo_nhom"] > 0)
    pool = {g: list(menu[(menu["group"] == g) & group_ok]["item_id"]) for g in menu["group"].unique()}
    # Trọng số: tỷ lệ nhóm món của cụm (chia đều cho các món trong nhóm) x (1 + FAV_WEIGHT x số tag yêu thích)
    share = model.customers.groupby("Segment", observed=True)[GROUPS].mean().loc[segment]
    groups = item_groups(menu, tags)
    size = {g: sum(1 for v in groups.values() if v == g) for g in GROUPS}
    weight = {i: (share.get(groups.get(i), 0) + 0.02) / max(size.get(groups.get(i), 1), 1)
              * (1 + FAV_WEIGHT * len(item_fav[i])) for i in menu["item_id"]}
    side_weights = [share["an_kem"] + 0.05, share["trang_mieng"] + 0.05]

    def pick(group, k=1):
        items = pool.get(group, [])
        chosen = []
        for _ in range(min(k, len(items))):
            left = [i for i in items if i not in chosen]
            chosen.append(rng.choices(left, weights=[weight[i] for i in left])[0])
        return chosen

    combos, used = [], set()
    for people in PEOPLE:
        best = None
        for _ in range(MAX_TRIES):
            mains = pick("Món chính", people)
            extras = pick(rng.choices(["Món thêm", "Món phụ"], weights=side_weights)[0], 1) if people == 1 else \
                pick("Món thêm", 1) + pick("Món phụ", 1)
            drink = pick("Thức uống", 1)
            items = {}
            for i in mains * (2 if people == 2 and len(mains) == 1 else 1) + extras:
                items[i] = items.get(i, 0) + 1
            for i in drink:
                items[i] = items.get(i, 0) + people
            covered = sorted({t for i in items for t in item_fav[i]}, key=fav.index)
            key = tuple(sorted(items))
            if len(covered) >= need and key not in used:
                best = (items, covered, key)
                break
            if best is None:
                best = (items, covered, key)
        items, covered, key = best
        used.add(key)
        draft = Combo("", "", segment, f"{people} người", tuple(items.items()), 0, "", "", "")
        price = charm_price(list_price(draft, menu) * (1 - DISCOUNT))
        combos.append(Combo(
            combo_id=f"{week}-{SEGMENT_CODE[segment]}{people}", name=f"{segment} {people} người",
            segment=segment, people=f"{people} người", items=tuple(items.items()), price=price,
            offer=f"Giảm {DISCOUNT:.0%} so với giá lẻ, áp dụng mọi ngày trong tuần.",
            reason=(f"Tag yêu thích của cụm: {_tags_label(fav) or 'chưa có'}. "
                    f"Combo có: {_tags_label(covered) or 'không có tag yêu thích'}."),
            icon=ICON.get(segment, "🍽️"), day_type="weekday", month=week, status="proposed"))
    return combos


def suggest(week, seed=None):
    """Đề xuất của tuần cho mọi cụm (chưa lưu). seed=None: hạt giống cố định theo tuần."""
    model, menu, tags = trained(), load_menu(), load_tags()
    out = []
    for n, segment in enumerate(SEGMENT_ORDER):
        out += random_combos(segment, week, None if seed is None else seed + n, model, menu, tags)
    return out


@lru_cache(maxsize=1)
def default_combos():
    """Combo mặc định khi chưa từng duyệt combo tuần nào (random với hạt giống cố định, không lưu database)."""
    out = []
    for c in suggest("MD", DEFAULT_SEED):
        out.append(Combo(f"MD-{c.combo_id.split('-')[-1]}", c.name, c.segment, c.people, c.items, c.price,
                         c.offer, c.reason, c.icon, c.day_type, None, "active"))
    return tuple(out)


# ---------- Lưu / duyệt ----------

def _now():
    return datetime.now().replace(microsecond=0).isoformat(" ")


# combo đang hiển thị được nhớ tạm (đỡ truy vấn lặp lại khi database ở xa); ghi / duyệt combo thì xóa ngay
CACHE_SECONDS = 60
_displayed_cache = {}


def _invalidate():
    _displayed_cache.clear()


def save_proposals(week, combos):
    """Ghi đề xuất mới của tuần (thay đề xuất chưa duyệt cũ; combo đã duyệt giữ nguyên)."""
    _invalidate()
    with auth.connect() as conn:
        conn.execute("DELETE FROM combos WHERE month = ? AND status <> 'active'", (week,))
        active = {r[0] for r in conn.execute("SELECT combo_id FROM combos WHERE month = ?", (week,))}
        for c in combos:
            if c.combo_id in active:
                continue
            conn.execute("INSERT INTO combos (combo_id, month, day_type, segment, name, people, price, offer, reason,"
                         " icon, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?)",
                         (c.combo_id, week, c.day_type, c.segment, c.name, c.people, c.price, c.offer, c.reason,
                          c.icon, _now()))
            conn.executemany("INSERT INTO combo_items (combo_id, item_id, quantity, line_no) VALUES (?, ?, ?, ?)",
                             [(c.combo_id, i, q, n) for n, (i, q) in enumerate(c.items)])


def regenerate(week=None):
    """Random lại đề xuất chưa duyệt của tuần với hạt giống mới."""
    week = week or week_key()
    save_proposals(week, suggest(week, seed=random.randrange(1, 10 ** 9)))


def _load(where, params):
    with auth.connect() as conn:
        rows = conn.execute(f"SELECT * FROM combos WHERE {where} ORDER BY combo_id", params).fetchall()
        items = {}
        for r in conn.execute("SELECT combo_id, item_id, quantity FROM combo_items WHERE combo_id IN "
                              f"(SELECT combo_id FROM combos WHERE {where}) ORDER BY combo_id, line_no", params):
            items.setdefault(r["combo_id"], []).append((r["item_id"], r["quantity"]))
    order = {s: i for i, s in enumerate(SEGMENT_ORDER)}
    menu = load_menu()
    combos = [Combo(r["combo_id"], r["name"], r["segment"], r["people"],
                    current_items(items.get(r["combo_id"], []), menu),
                    r["price"], r["offer"] or "", r["reason"] or "", r["icon"] or "🍽️",
                    r["day_type"], r["month"], r["status"]) for r in rows]
    return sorted(combos, key=lambda c: (c.month or "", order.get(c.segment, 9), combo_people(c)))


def week_combos(week, status=None):
    if status:
        return _load("month = ? AND status = ?", (week, status))
    return _load("month = ?", (week,))


def approve(combo_id, price=None):
    _invalidate()
    with auth.connect() as conn:
        if price is not None:
            conn.execute("UPDATE combos SET price = ? WHERE combo_id = ?", (int(price), combo_id))
        conn.execute("UPDATE combos SET status = 'active', approved_at = ? WHERE combo_id = ?", (_now(), combo_id))


def reject(combo_id):
    _invalidate()
    with auth.connect() as conn:
        conn.execute("UPDATE combos SET status = 'rejected' WHERE combo_id = ?", (combo_id,))


def ensure_proposals(week=None):
    """Đầu tuần: chưa có combo nào của tuần thì tự random đề xuất (admin vẫn phải duyệt)."""
    week = week or week_key()
    if not week_combos(week):
        save_proposals(week, suggest(week))


# ---------- Combo đang áp dụng cho khách ----------

def displayed(today=None):
    """(combo đang hiển thị, tuần của bộ combo hoặc None nếu dùng combo mặc định).
    Ưu tiên combo đã duyệt của tuần này; chưa có thì combo đã duyệt của tuần gần nhất; chưa từng duyệt thì mặc định.
    Chỉ xét combo theo tuần (khóa dạng 2026-W48); combo theo tháng của phiên bản cũ bị bỏ qua."""
    week = week_key(today)
    hit = _displayed_cache.get(week)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return list(hit[1]), hit[2]
    shown, shown_week = week_combos(week, "active"), week
    if not shown:
        with auth.connect() as conn:
            row = conn.execute("SELECT MAX(month) FROM combos WHERE status = 'active' AND month LIKE '____-W__' "
                               "AND month < ?", (week,)).fetchone()
        if row and row[0]:
            shown, shown_week = week_combos(row[0], "active"), row[0]
        else:
            shown, shown_week = list(default_combos()), None
    _displayed_cache[week] = (time.monotonic(), shown, shown_week)
    return list(shown), shown_week


def get(combo_id, today=None):
    """Combo đang hiển thị theo mã (None nếu đã hết hạn / không còn áp dụng)."""
    return next((c for c in displayed(today)[0] if c.combo_id == combo_id), None)


def is_available(combo, today=None):
    """Combo tuần và combo mặc định đặt được mọi ngày (giữ kiểm tra cuối tuần cho dữ liệu cũ)."""
    return combo is not None and (combo.day_type != "weekend" or day_type(today) == "weekend")


def for_segment(segment, today=None):
    return [c for c in displayed(today)[0] if c.segment == segment]


def pick_for(segment, today=None):
    """Combo gợi ý chính cho khách: combo nhỏ nhất (1 người) của cụm đang áp dụng."""
    mine = [c for c in for_segment(segment, today) if is_available(c, today)]
    return min(mine, key=combo_people) if mine else None
