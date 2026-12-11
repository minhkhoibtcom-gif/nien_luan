"""Trang Sản phẩm: toàn bộ món lẻ (không có combo). Cột trái: danh mục; cột phải: số món, sắp xếp, lưới thẻ món.

Danh mục = các loại món trong menu.csv (Gà giòn, Mì Ý, Cơm, Burger, Món thêm, Món phụ, Thức uống).
Danh mục và từ khóa nằm trên URL (?danh-muc=...&tim=...) nên tải lại trang (F5) vẫn giữ; từ khóa đến từ
ô tìm trên thanh đầu trang (front_end/search.py).
"""
import streamlit as st

from front_end import session
from front_end import ui
from back_end import reviews
from back_end.menu import plain, search

ALL = "Tất cả"
SORTS = ["Mặc định", "Giá tăng dần", "Giá giảm dần", "Tên A–Z"]

menu = session.menu()
categories = list(dict.fromkeys(menu["category"]))  # giữ thứ tự trong menu.csv
query = st.query_params.get("tim", "").strip()[:60]
found = search(query, menu) if query else menu
category = st.query_params.get("danh-muc", ALL)
if category not in categories:
    category = ALL


def choose(name):
    if name == ALL:
        st.query_params.pop("danh-muc", None)
    else:
        st.query_params["danh-muc"] = name


def clear_search():
    st.query_params.pop("tim", None)


crumbs = [("Trang chủ", session.PAGES["home"], None), ("Sản phẩm", session.PAGES["products"], None)]
ui.breadcrumb(crumbs + ([(category, None, None)] if category != ALL else []))
ui.hero("Sản phẩm")
st.write("")

left, right = st.columns([1, 3.3], gap="medium")
with left:
    st.markdown("**Danh mục**")
    with st.container(key="catlist", gap=None):
        counts = found["category"].value_counts()
        for name in [ALL] + categories:
            n = len(found) if name == ALL else counts.get(name, 0)
            st.button(f"{name} ({n})", key=f"cat_{name}", type="primary" if name == category else "secondary",
                      width="stretch", on_click=choose, args=(name,))

with right:
    items = found if category == ALL else found[found["category"] == category]
    c1, c2 = st.columns([2, 1], vertical_alignment="center")
    sort = c2.selectbox("Sắp xếp", SORTS, key="product_sort", label_visibility="collapsed",
                        format_func=lambda s: f"Sắp xếp: {s}")
    c1.markdown(f"Tìm thấy **{len(items)}** sản phẩm" + (f" cho “{ui.md(query)}”" if query else ""))
    if query:
        c1.button("Xóa từ khóa", icon=":material/close:", type="tertiary", key="clear_search", on_click=clear_search)
    if sort == "Giá tăng dần":
        items = items.sort_values("price", kind="stable")
    elif sort == "Giá giảm dần":
        items = items.sort_values("price", ascending=False, kind="stable")
    elif sort == "Tên A–Z":
        items = items.iloc[items["name"].map(plain).argsort(kind="stable")]

    if items.empty:
        st.info("Không có sản phẩm nào khớp. Thử từ khóa khác hoặc chọn danh mục khác.")
    else:
        ui.item_cards(items, key_prefix="prod", on_add=session.add_to_cart, columns=3,
                      detail_page=session.PAGES["product"], ratings=reviews.all_summaries())
