"""Đánh giá món ăn (sao + bình luận) trên trang chi tiết món.

Quy tắc:
- Chỉ khách đã đăng nhập và có ít nhất một đơn Hoàn tất chứa món đó (mua lẻ hoặc trong combo) mới đánh giá được.
- Mỗi khách 1 đánh giá cho mỗi món: viết lại thì cập nhật đánh giá cũ; khách tự xóa được, admin xóa được mọi đánh giá.
"""
from back_end import auth
from back_end import db
from back_end.menu import MERGED_INTO

MAX_COMMENT = 1000


class ReviewError(Exception):
    """Lỗi hiển thị được cho người dùng."""


def _codes(item_id):
    """Mã món và các mã cũ đã gộp vào món đó (đơn cũ có thể còn ghi mã cũ)."""
    return [item_id] + [old for old, new in MERGED_INTO.items() if new == item_id]


def has_bought(user_id, item_id):
    """Khách có đơn Hoàn tất chứa món này không (order_items tách combo ra từng món nên tính cả món trong combo)."""
    codes = _codes(item_id)
    with auth.connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM orders o JOIN order_items i ON i.order_id = o.order_id "
            f"WHERE o.user_id = ? AND o.status = 'completed' AND i.code IN ({', '.join('?' * len(codes))}) LIMIT 1",
            (user_id, *codes)).fetchone()
    return row is not None


def item_reviews(item_id):
    """Các đánh giá của món, mới nhất trước, kèm tên khách."""
    with auth.connect() as conn:
        rows = conn.execute(
            "SELECT r.review_id, r.user_id, r.rating, r.comment, r.created_at, r.updated_at, u.name "
            "FROM reviews r JOIN users u ON u.user_id = r.user_id WHERE r.item_id = ? "
            "ORDER BY r.updated_at DESC, r.review_id DESC", (item_id,)).fetchall()
    return [dict(r) for r in rows]


def summary(reviews):
    """(điểm trung bình, số đánh giá, {số sao: số lượt}) từ danh sách đánh giá."""
    counts = {s: 0 for s in range(5, 0, -1)}
    for r in reviews:
        counts[r["rating"]] += 1
    n = len(reviews)
    return (round(sum(s * c for s, c in counts.items()) / n, 1) if n else None), n, counts


def all_summaries():
    """{mã món: (điểm trung bình, số đánh giá)} cho mọi món có đánh giá (1 truy vấn, dùng cho thẻ món)."""
    with auth.connect() as conn:
        rows = conn.execute("SELECT item_id, AVG(rating) AS avg, COUNT(*) AS n FROM reviews GROUP BY item_id").fetchall()
    return {r["item_id"]: (round(float(r["avg"]), 1), int(r["n"])) for r in rows}


def user_review(user_id, item_id):
    with auth.connect() as conn:
        row = conn.execute("SELECT * FROM reviews WHERE user_id = ? AND item_id = ?", (user_id, item_id)).fetchone()
    return dict(row) if row else None


def save_review(user_id, item_id, rating, comment=""):
    """Thêm hoặc cập nhật đánh giá của khách cho món."""
    if rating not in range(1, 6):
        raise ReviewError("Vui lòng chọn số sao (1–5).")
    comment = (comment or "").strip()
    if len(comment) > MAX_COMMENT:
        raise ReviewError(f"Bình luận tối đa {MAX_COMMENT} ký tự.")
    if not has_bought(user_id, item_id):
        raise ReviewError("Chỉ khách đã mua món này (đơn đã hoàn tất) mới đánh giá được.")
    now = db.now().isoformat(" ")
    with auth.connect() as conn:
        conn.execute(
            "INSERT INTO reviews (item_id, user_id, rating, comment, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (item_id, user_id) DO UPDATE SET rating = EXCLUDED.rating, comment = EXCLUDED.comment, "
            "updated_at = EXCLUDED.updated_at",
            (item_id, user_id, rating, comment or None, now, now))


def delete_review(review_id, user_id=None):
    """Xóa đánh giá: user_id = None (admin) xóa được mọi đánh giá, còn khách chỉ xóa đánh giá của mình."""
    with auth.connect() as conn:
        if user_id is None:
            conn.execute("DELETE FROM reviews WHERE review_id = ?", (review_id,))
        else:
            conn.execute("DELETE FROM reviews WHERE review_id = ? AND user_id = ?", (review_id, user_id))
