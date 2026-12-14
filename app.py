"""Web đặt đồ ăn FASTBITE. Chạy: python -m streamlit run app.py"""
import streamlit as st

from back_end import db
from front_end import search
from front_end import session
from front_end import ui

st.set_page_config(page_title=ui.SITE_NAME, page_icon=str(ui.LOGO), layout="wide")
ui.apply_theme()
try:
    session.init_admin()
except db.DatabaseUnavailable:
    st.error("Không kết nối được database. Kiểm tra URL PostgreSQL trong Secrets, kết nối mạng, "
             "hoặc database đang bị tạm dừng trên trang quản lý (Supabase / Neon), rồi tải lại trang.")
    st.stop()

home = st.Page("front_end/guest/home.py", title="Trang chủ", icon=":material/home:", default=True)
login = st.Page("front_end/guest/login.py", title="Đăng nhập", icon=":material/login:", url_path="dang-nhap")
register = st.Page("front_end/guest/register.py", title="Đăng ký", icon=":material/person_add:", url_path="dang-ky")
account = st.Page("front_end/guest/account.py", title="Tài khoản", icon=":material/person:", url_path="tai-khoan")
admin = st.Page("front_end/admin/dashboard.py", title="Quản trị", icon=":material/monitoring:", url_path="quan-tri")
products = st.Page("front_end/guest/products.py", title="Sản phẩm", icon=":material/restaurant_menu:", url_path="san-pham")
product = st.Page("front_end/guest/product.py", title="Chi tiết món", icon=":material/fastfood:", url_path="mon")
cart = st.Page("front_end/guest/cart.py", title="Giỏ hàng", icon=":material/shopping_cart:", url_path="gio-hang")
lookup = st.Page("front_end/guest/lookup.py", title="Tra cứu đơn hàng", icon=":material/receipt_long:",
                 url_path="tra-cuu-don")
session.PAGES.update(home=home, login=login, register=register, account=account, admin=admin, cart=cart,
                    products=products, product=product, lookup=lookup)

user = session.current_user()
session.sync_cookie()
# Đăng ký đủ các trang để st.switch_page tới được; quyền xem do từng trang kiểm tra.
page = st.navigation([home, products, product, login, register, account, admin, cart, lookup], position="hidden")

auth_page = page.url_path in (login.url_path, register.url_path)
navbar = (st.container(key="navbar", horizontal=True, horizontal_alignment="distribute",
                       vertical_alignment="center") if not auth_page else None)
session.show_flash()
search.go(products, product)

if st.session_state.get("_confirm"):
    session.confirm_dialog()
elif st.session_state.get("rate_order"):
    session.rating_dialog(st.session_state["rate_order"])
elif st.session_state.get("ask_taste"):
    if session.needs_taste_prompt(user):
        session.taste_dialog()
    else:
        st.session_state.pop("ask_taste", None)

page.run()

# Vẽ thanh trên cùng sau khi trang chạy để số món trong giỏ cập nhật ngay
if navbar is not None:
    with navbar:
        if ui.brand_button():
            st.switch_page(home)
        with st.container(key="nav_links_user", horizontal=True, width="content",
                          vertical_alignment="center", gap="small"):
            st.page_link(home, label="Trang chủ", icon=":material/home:")
            st.page_link(products, label="Sản phẩm", icon=":material/restaurant_menu:")
            st.page_link(cart, label=f"Giỏ hàng ({sum(session.cart().values())})", icon=":material/shopping_cart:")
            if user is None:
                st.page_link(lookup, label="Tra cứu đơn", icon=":material/receipt_long:")
            else:
                st.page_link(account, label="Tài khoản", icon=":material/person:")
                if session.is_admin(user):
                    st.page_link(admin, label="Quản trị", icon=":material/monitoring:")
        with st.container(key="nav_search_box", width=230):
            search.search_box(session.menu(), st.query_params.get("tim", "") if page.url_path == products.url_path else "")
        with st.container(horizontal=True, width="content", vertical_alignment="center", gap="small"):
            if user is None:
                st.page_link(login, label="Đăng nhập", icon=":material/login:")
                if st.button("Đăng ký", type="primary"):
                    st.switch_page(register)
            else:
                if st.button("Đăng xuất", help=f"Đang đăng nhập: {user['name']}"):
                    session.logout()
                    st.switch_page(home)

if not auth_page:
    ui.footer(about="Đồ án niên luận: phân khúc khách hàng đặt đồ ăn online bằng k-means (7 cụm khẩu vị), "
              "gợi ý combo khuyến mãi cho từng nhóm khách.")

session.save_cart()
