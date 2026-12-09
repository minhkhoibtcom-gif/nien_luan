"""Đăng nhập: bên trái banner thương hiệu, bên phải thẻ form (như dangnhap.php của web)."""
import streamlit as st

from back_end import auth
from front_end import session
from front_end import ui

PAGES = session.PAGES
session.redirect_if_logged_in()

ui.breadcrumb([("Trang chủ", session.PAGES["home"], None), ("Đăng nhập", None, None)])
left, right = st.columns([7, 5], gap="large")
with left:
    ui.auth_hero()
with right:
    with st.container(key="auth_card"):
        st.markdown("## Đăng nhập")
        with st.form("login", border=False):
            email = st.text_input("Email", placeholder="Email")
            password = st.text_input("Mật khẩu", type="password", placeholder="Mật khẩu")
            submitted = st.form_submit_button("Đăng nhập", type="primary", width="stretch")
        if submitted:
            try:
                session.login_user(auth.login(email, password))
                user = auth.get_user(st.session_state["user_id"])
                if user["role"] == "admin":
                    st.switch_page(PAGES["admin"])  # trang quản trị không hiện lời chào
                session.flash("success", f"Xin chào {user['name']}!")
                st.switch_page(PAGES["home"])
            except auth.AuthError as e:
                st.error(str(e))
        st.markdown("<p style='text-align:center;margin:1rem 0 .3rem'>Chưa có tài khoản?</p>", unsafe_allow_html=True)
        st.page_link(PAGES["register"], label="Đăng ký", icon=":material/person_add:")
        st.page_link(PAGES["home"], label="Về trang chủ", icon=":material/arrow_back:")
