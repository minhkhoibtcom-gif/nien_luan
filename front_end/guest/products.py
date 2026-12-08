"""Trang Sản phẩm: toàn bộ món lẻ (không có combo), lọc theo danh mục, tìm theo tên, sắp xếp theo giá.

Danh mục = các loại món trong menu.csv (Gà giòn, Mì Ý, Cơm, Burger, Món thêm, Món phụ, Thức uống).
Danh mục đang chọn được giữ trên URL (?danh-muc=...) nên tải lại trang (F5) vẫn giữ bộ lọc.
"""
import unicodedata

import streamlit as st

from front_end import session
from front_end import ui
from back_end import reviews
from back_end.menu import CATEGORY_ICON

ALL = "Tất cả"
SORTS = ["Mặc định", "Giá tăng dần", "Giá giảm dần", "Tên A–Z"]

menu = session.menu()
categories = list(dict.fromkeys(menu["category"]))  # giữ thứ tự trong menu.csv
counts = menu["category"].value_counts()
options = [ALL] + categories
icons = {ALL: "🍽️", **CATEGORY_ICON}
sizes = {ALL: len(menu), **counts.to_dict()}


def plain(text):
    """Chữ thường, bỏ dấu tiếng Việt: tìm "ga gion" vẫn ra "Gà giòn"."""
    text = unicodedata.normalize("NFD", str(text).lower()).replace("đ", "d")
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn")


current = st.query_params.get("danh-muc", ALL)
# URL đổi từ bên ngoài (vd bấm danh mục trên thanh điều hướng của trang chi tiết món) thì ô chọn theo URL;
# còn khi khách bấm ô chọn, URL được ghi lại ngay bên dưới nên hai bên luôn khớp.
if st.session_state.get("_category_url") != current or "product_category" not in st.session_state:
    st.session_state["product_category"] = current if current in options else ALL
crumbs = [("Trang chủ", session.PAGES["home"], None), ("Sản phẩm", session.PAGES["products"], None)]
if current in options and current != ALL:
    crumbs.append((current, None, None))
ui.breadcrumb(crumbs)
ui.hero("Sản phẩm")
st.write("")

category = st.pills("Danh mục", options,
                    format_func=lambda o: f"{icons.get(o, '🍽️')} {o} ({sizes.get(o, 0)})",
                    key="product_category") or ALL  # bấm lại mục đang chọn thì về Tất cả
if category == ALL:
    st.query_params.pop("danh-muc", None)
else:
    st.query_params["danh-muc"] = category
st.session_state["_category_url"] = category
ratings = reviews.all_summaries()

c1, c2 = st.columns([3, 1.3], vertical_alignment="bottom")
query = c1.text_input("Tìm món", placeholder="Ví dụ: gà sốt cay, burger, trà sữa...",
                      key="product_search", icon=":material/search:")
sort = c2.selectbox("Sắp xếp", SORTS, key="product_sort")
needle = plain(query.strip())


def matches(name):
    return not needle or needle in plain(name)


items = menu if category == ALL else menu[menu["category"] == category]
items = items[items["name"].map(matches)]
if sort == "Giá tăng dần":
    items = items.sort_values("price", kind="stable")
elif sort == "Giá giảm dần":
    items = items.sort_values("price", ascending=False, kind="stable")
elif sort == "Tên A–Z":
    items = items.iloc[items["name"].map(plain).argsort(kind="stable")]

st.caption(f"Tìm thấy {len(items)} sản phẩm")
if items.empty:
    st.info("Không có sản phẩm nào khớp. Thử bỏ bớt từ khóa hoặc chọn danh mục khác.")

# ---------- Món: Tất cả thì chia theo loại món, chọn một loại thì hiện thẳng ----------
if not items.empty:
    if category == ALL and sort == "Mặc định":
        for cat in categories:
            part = items[items["category"] == cat]
            if not part.empty:
                ui.section_title(f"{icons.get(cat, '🍽️')} {cat}")
                ui.item_cards(part, key_prefix=f"prod_{cat}", on_add=session.add_to_cart,
                              detail_page=session.PAGES["product"], ratings=ratings)
    else:
        ui.section_title("Tất cả món" if category == ALL else f"{icons.get(category, '🍽️')} {category}")
        ui.item_cards(items, key_prefix="prod_item", on_add=session.add_to_cart,
                      detail_page=session.PAGES["product"], ratings=ratings)
