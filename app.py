"""App phân khúc khách hàng cho cửa hàng đồ ăn nhanh FASTBITE (tên giả định), bố cục theo web bán sữa La Che Fresca.
Chạy: python -m streamlit run app.py

Các trang: front_end/guest/ (khách), front_end/admin/ (quản trị).
- Trang chủ: ai cũng xem được; khách đã điền thông tin thấy mục "Dành cho bạn" (combo theo nhóm khách).
- Đăng nhập, Đăng ký: chỉ hiện khi chưa đăng nhập (bố cục 2 cột như trang đăng nhập của web).
- Tài khoản: thông tin cá nhân + thông tin để xếp nhóm (đều không bắt buộc), nhóm và combo gợi ý.
- Quản trị: chỉ admin; các trang phân tích của niên luận và danh sách tài khoản khách hàng.
"""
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
session.PAGES.update(home=home, login=login, register=register, account=account, admin=admin, cart=cart,
                    products=products, product=product)

user = session.current_user()
session.sync_cookie()
# Luôn đăng ký đủ các trang (menu ẩn, thanh trên cùng tự vẽ) để st.switch_page tới được mọi trang;
# quyền xem do từng trang kiểm tra (session.require_login / require_admin).
page = st.navigation([home, products, product, login, register, account, admin, cart], position="hidden")

auth_page = page.url_path in (login.url_path, register.url_path)
navbar = (st.container(key="navbar", horizontal=True, horizontal_alignment="distribute",
                       vertical_alignment="center") if not auth_page else None)
session.show_flash()
search.go(products, product)  # khách vừa tìm món ở ô tìm trên thanh đầu trang

# Box đánh giá ngay sau khi đặt hàng (front_end/guest/cart.py đặt cờ rate_order)
if user is not None and st.session_state.get("rate_order"):
    session.rating_dialog(st.session_state["rate_order"])

page.run()

# Vẽ thanh trên cùng sau khi trang chạy xong để số món trong giỏ cập nhật ngay khi vừa thêm
if navbar is not None:
    with navbar:
        # 3 nhóm: logo | liên kết | lời chào + nút; mỗi nhóm rộng vừa nội dung nên chữ không bị cắt
        if ui.brand_button():
            st.switch_page(home)
        with st.container(key="nav_links_user" if user is not None else "nav_links", horizontal=True, width="content",
                          vertical_alignment="center", gap="small"):
            st.page_link(home, label="Trang chủ", icon=":material/home:")
            st.page_link(products, label="Sản phẩm", icon=":material/restaurant_menu:")
            if user is not None:
                st.page_link(cart, label=f"Giỏ hàng ({sum(session.cart().values())})", icon=":material/shopping_cart:")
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
                # Header có 5 liên kết nên không còn chỗ cho lời chào: tên khách hiện khi rê chuột vào nút
                if st.button("Đăng xuất", help=f"Đang đăng nhập: {user['name']}"):
                    session.logout()
                    st.switch_page(home)

if not auth_page:
    ui.footer(about="Đồ án niên luận: phân khúc khách hàng đặt đồ ăn online bằng K-Means (7 cụm khẩu vị), "
              "gợi ý combo khuyến mãi cho từng nhóm khách.")

session.save_cart()  # giỏ hàng thay đổi trong lần chạy này thì ghi vào database
