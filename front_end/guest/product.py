"""Trang chi tiết món (/mon?ma=<mã món>): ảnh lớn, giá, đặc điểm (tag món), cụm khách hợp khẩu vị, thêm vào giỏ,
đánh giá và bình luận của khách đã mua, món cùng loại.

Đánh giá: chỉ khách có đơn Hoàn tất chứa món mới viết được; mỗi khách 1 đánh giá / món (viết lại = cập nhật),
khách tự xóa được, admin xóa được mọi đánh giá (back_end/reviews.py).
"""
import streamlit as st

from back_end import orders
from back_end import reviews
from back_end.menu import CATEGORY_ICON
from front_end import session
from front_end import ui
from k_mean.model import SEGMENT_ORDER, TAG_LABEL, load_tags

PAGES = session.PAGES
REVIEWS_PER_PAGE = 5
RELATED = 4


@st.cache_data(show_spinner=False)
def item_tags():
    return load_tags()


menu = session.menu()
code = st.query_params.get("ma", "")
found = menu[menu["item_id"] == code]
if found.empty:
    ui.breadcrumb([("Trang chủ", PAGES["home"], None), ("Sản phẩm", PAGES["products"], None),
                   ("Không tìm thấy món", None, None)])
    st.warning("Không tìm thấy món này, có thể món đã ngừng bán.")
    st.page_link(PAGES["products"], label="Xem tất cả sản phẩm", icon=":material/arrow_back:")
    st.stop()

item = found.iloc[0]
user = session.current_user()
icon = CATEGORY_ICON.get(item["category"], "🍽️")
all_reviews = reviews.item_reviews(code)
avg, n_reviews, star_counts = reviews.summary(all_reviews)

ui.breadcrumb([("Trang chủ", PAGES["home"], None), ("Sản phẩm", PAGES["products"], None),
               (item["category"], PAGES["products"], {"danh-muc": item["category"]}), (item["name"], None, None)])

# ---------- Thông tin món ----------
left, right = st.columns([1, 1.25], gap="large")
with left:
    ui.detail_image(code, icon)
with right:
    tags = item_tags()
    features = ([TAG_LABEL[t] for t in tags.columns if t in TAG_LABEL and not t.startswith("hinh_thuc:")
                 and tags.loc[code, t] > 0] if code in tags.index else [])
    model = session.load_model()
    item_fav = {s: [t for t in model.favorites[s] if code in tags.index and tags.loc[code, t] > 0]
                for s in SEGMENT_ORDER}
    fits = sorted((s for s in SEGMENT_ORDER if item_fav[s]), key=lambda s: -len(item_fav[s]))[:3]
    rating_text = (f'{ui.stars_html(avg)} <b>{avg:.1f}</b> · {n_reviews} đánh giá' if n_reviews
                   else "Chưa có đánh giá")
    ui.html_block(
        f'<span class="lcf-badge">{ui.esc(item["category"])}</span>'
        f'<div class="lcf-detail-name">{ui.esc(item["name"])}</div>'
        f'<div class="lcf-detail-meta">{rating_text}</div>'
        f'<div class="lcf-detail-price">{ui.vnd(item["price"])}</div>'
        f'<div class="lcf-detail-meta">'
        f'🍽️ Nhóm món: <b>{ui.esc(item["group"])}</b><br>'
        + (f'🏷️ Đặc điểm: <b>{ui.esc(", ".join(features))}</b><br>' if features else "")
        + (f'👥 Hợp khẩu vị: <b>{ui.esc(", ".join(fits))}</b><br>' if fits else "")
        + '✅ Tình trạng: <b style="color:#2a9d8f">Còn hàng</b></div>')
    st.write("")
    q, add = st.columns([1, 2], vertical_alignment="bottom")
    qty = q.number_input("Số lượng", min_value=1, max_value=orders.MAX_QTY, value=1, step=1, key=f"qty_{code}")
    if add.button("Thêm vào giỏ hàng", type="primary", icon=":material/add_shopping_cart:", width="stretch"):
        if user is None:
            session.flash("warning", "Vui lòng đăng nhập để thêm món vào giỏ hàng.")
            st.switch_page(PAGES["login"])
        try:
            orders.cart_add(session.cart(), code, qty)
            st.toast(f"Đã thêm {qty} \"{item['name']}\" vào giỏ hàng.", icon=":material/shopping_cart:")
        except orders.OrderError as e:
            st.toast(str(e), icon=":material/error:")

# ---------- Đánh giá từ khách hàng ----------
ui.section_title("Đánh giá từ khách hàng")
summary_col, form_col = st.columns([1, 1.6], gap="large")
with summary_col:
    if n_reviews:
        bars = "".join(
            f'<div class="lcf-bar"><span>{s} ★</span><div class="lcf-bar-track">'
            f'<div class="lcf-bar-fill" style="width:{c / n_reviews * 100:.0f}%"></div></div><span>{c}</span></div>'
            for s, c in star_counts.items())
        ui.html_block(f'<div class="lcf-rating-big">{avg:.1f}<span style="font-size:1rem;color:#8a8f98"> / 5</span>'
                      f'</div><div>{ui.stars_html(avg)}</div>'
                      f'<div class="lcf-review-date">{n_reviews} đánh giá</div>{bars}')
    else:
        st.markdown("Chưa có đánh giá nào cho món này.")

with form_col:
    if user is None:
        st.page_link(PAGES["login"], label="Đăng nhập để viết đánh giá", icon=":material/login:")
    else:
        mine = reviews.user_review(user["user_id"], code)
        bought = mine is not None or reviews.has_bought(user["user_id"], code)
        if bought:  # chưa mua thì không hiện form (chỉ khách có đơn Hoàn tất chứa món mới đánh giá được)
            st.markdown("**Đánh giá của bạn**" if mine else "**Viết đánh giá**")
            with st.form(f"review_{code}", clear_on_submit=False, border=True):
                stars = st.feedback("stars", key=f"rv_stars_{code}",
                                    default=mine["rating"] - 1 if mine else None)
                comment = st.text_area("Bình luận (không bắt buộc)", value=(mine or {}).get("comment") or "",
                                       max_chars=reviews.MAX_COMMENT, key=f"rv_text_{code}",
                                       placeholder="Món ăn thế nào? Vị, độ nóng, phần ăn...")
                sent = st.form_submit_button("Cập nhật đánh giá" if mine else "Gửi đánh giá", type="primary")
            if sent:
                try:
                    reviews.save_review(user["user_id"], code, None if stars is None else stars + 1, comment)
                    session.flash("success", "Đã lưu đánh giá của bạn. Cảm ơn bạn!")
                    st.rerun()
                except reviews.ReviewError as e:
                    st.error(str(e))
            if mine and st.button("Xóa đánh giá của tôi", icon=":material/delete:", key=f"rv_del_{code}"):
                reviews.delete_review(mine["review_id"], user["user_id"])
                session.flash("success", "Đã xóa đánh giá của bạn.")
                st.rerun()

if all_reviews:
    st.write("")
    page, pages = ui.pager(len(all_reviews), REVIEWS_PER_PAGE, f"reviews_{code}")
    admin = session.is_admin(user)
    for r in all_reviews[(page - 1) * REVIEWS_PER_PAGE: page * REVIEWS_PER_PAGE]:
        date = r["updated_at"][:10]
        edited = " · đã sửa" if r["updated_at"] != r["created_at"] else ""
        ui.html_block(
            f'<div class="lcf-review"><div class="lcf-review-head">'
            f'<span class="lcf-review-name">{ui.esc(r["name"])}</span>{ui.stars_html(r["rating"])}'
            f'<span class="lcf-bought">✓ Đã mua hàng</span>'
            f'<span class="lcf-review-date">{date[8:10]}/{date[5:7]}/{date[:4]}{edited}</span></div>'
            + (f'<div class="lcf-review-text">{ui.esc(r["comment"])}</div>' if r["comment"] else "")
            + '</div>')
        if admin and st.button("Xóa đánh giá này", key=f"rv_admin_del_{r['review_id']}", icon=":material/delete:",
                               type="tertiary"):
            reviews.delete_review(r["review_id"])
            session.flash("success", f"Đã xóa đánh giá của {r['name']}.")
            st.rerun()
    ui.pager_bar(page, pages, f"reviews_{code}")

# ---------- Món cùng loại ----------
related = menu[(menu["category"] == item["category"]) & (menu["item_id"] != code)].head(RELATED)
if not related.empty:
    ui.section_title("Món cùng loại")
    ui.item_cards(related, key_prefix="related", on_add=session.add_to_cart, detail_page=PAGES["product"],
                  ratings=reviews.all_summaries())
