"""Tài khoản của tôi (như hoso.php của web): thông tin cá nhân, món hay gọi, đơn hàng, nhóm và combo gợi ý.

Mọi ô đều không bắt buộc (trừ họ tên đã có từ lúc đăng ký). Nhóm khẩu vị tính theo đơn hàng khi khách đã đặt
từ session.MIN_ORDER_ITEMS phần món; chưa đủ thì theo các nhóm món khách tự chọn; bỏ trống thì chưa xếp nhóm.
"""
import streamlit as st

from back_end import auth
from back_end import orders
from front_end import session
from front_end import ui
from back_end import combos
from k_mean.model import CHANNEL_LABEL, CHANNELS, GROUP_LABEL, SELECTABLE_GROUPS

user = session.require_login()

ui.breadcrumb([("Trang chủ", session.PAGES["home"], None), ("Tài khoản", None, None)])
ui.hero(f"Xin chào, {user['name']}",
        f"{user['email']} · Thành viên từ {user['created_at'][8:10]}/{user['created_at'][5:7]}/{user['created_at'][:4]}",
        ["Quản trị viên"] if session.is_admin(user) else [])
st.write("")


left, right = st.columns([7, 5], gap="large")
with left:
    with st.form("profile"):
        st.markdown("#### Thông tin cá nhân")
        name = st.text_input("Họ tên", value=user["name"], max_chars=100)
        st.text_input("Email", value=user["email"], disabled=True, help="Email hiện không thể thay đổi.")
        phone = st.text_input("Số điện thoại", value=user["phone"] or "", max_chars=10)
        address_line = st.text_input("Địa chỉ (số nhà, đường)", value=user["address_line"] or "", max_chars=255)
        c1, c2 = st.columns(2)
        address_commune = c1.text_input("Phường/Xã", value=user["address_commune"] or "", max_chars=100)
        address_province = c2.text_input("Tỉnh/Thành phố", value=user["address_province"] or "", max_chars=100)
        st.markdown("#### Món bạn hay gọi")
        groups = st.multiselect("Bạn hay gọi những món gì?", SELECTABLE_GROUPS, default=session.chosen_groups(user),
                                format_func=GROUP_LABEL.get, placeholder="Chọn một hoặc vài nhóm món...")
        channel = st.selectbox("Bạn thường mua thế nào?", CHANNELS, format_func=CHANNEL_LABEL.get,
                               index=CHANNELS.index(user["channel"]) if user.get("channel") in CHANNELS else None,
                               placeholder="Chọn...")
        st.caption("Không bắt buộc. Khi bạn đã đặt từ vài món, hệ thống tự xếp nhóm khẩu vị theo đơn hàng; "
                   "chưa có đơn thì dùng các món bạn chọn ở đây. Bỏ trống thì chưa có combo gợi ý riêng.")
        saved = st.form_submit_button("Lưu thông tin", type="primary")

    if saved:
        try:
            auth.update_profile(user["user_id"], {
                "name": name, "phone": phone, "address_line": address_line,
                "address_commune": address_commune, "address_province": address_province,
                "taste_groups": groups, "channel": channel,
            })
            session.flash("success", "Đã lưu thông tin.")
            st.rerun()
        except auth.AuthError as e:
            st.error(str(e))

    with st.expander("Đổi mật khẩu"):
        with st.form("password", border=False):
            old = st.text_input("Mật khẩu hiện tại", type="password")
            new = st.text_input("Mật khẩu mới", type="password", placeholder=f"Từ {auth.PASSWORD_MIN} ký tự")
            new2 = st.text_input("Nhập lại mật khẩu mới", type="password")
            if st.form_submit_button("Đổi mật khẩu"):
                try:
                    auth.change_password(user["user_id"], old, new, new2)
                    st.success("Đã đổi mật khẩu.")
                except auth.AuthError as e:
                    st.error(str(e))

segment, source = session.user_segment(user)
combo, extra = session.user_offer(user, segment) if segment else (None, None)
with right:
    # ---------- Đơn hàng của tôi ----------
    st.markdown("#### Đơn hàng của tôi")
    my_orders = orders.user_orders(user["user_id"])
    if not my_orders:
        st.caption("Bạn chưa có đơn hàng nào.")
    for o in my_orders:
        with st.container(border=True):
            h1, h2 = st.columns([3, 2], vertical_alignment="center")
            h1.markdown(f"**{orders.order_code(o['order_id'])}** <small>{o['created_at'][:16]}</small>",
                        unsafe_allow_html=True)
            h2.badge(orders.STATUS_LABEL[o["status"]], color=orders.STATUS_COLOR[o["status"]])
            st.markdown("\n".join(f"- {title} — {ui.vnd(total)}" + (f"  \n  <small>{detail}</small>" if detail else "")
                                  for title, detail, total in orders.display_lines(o)), unsafe_allow_html=True)
            st.caption(f"Giao tới: {o['name']} · {o['phone']} · {o['shipping_line']}, {o['shipping_commune']}, "
                       f"{o['shipping_province']}  \n{orders.PAYMENT_LABEL[o['payment_method']]}"
                       + (f"  \nGhi chú: {o['note']}" if o["note"] else ""))
            b1, b2, b3 = st.columns([2, 1.3, 1.3], vertical_alignment="center")
            b1.markdown(f"<span class='lcf-price'>{ui.vnd(o['total_amount'])}</span>", unsafe_allow_html=True)
            if o["rating"]:
                b2.markdown(f"<span style='color:#f6aa1c'>{'★' * o['rating']}{'☆' * (5 - o['rating'])}</span>",
                            unsafe_allow_html=True, help=o["rating_comment"] or None)
            elif o["status"] != "cancelled" and b2.button("Đánh giá", key=f"rate_{o['order_id']}", width="stretch"):
                st.session_state["rate_order"] = o["order_id"]
                st.rerun()
            if o["status"] == "pending" and b3.button("Hủy đơn", key=f"cancel_{o['order_id']}", width="stretch"):
                try:
                    orders.cancel_order(user["user_id"], o["order_id"])
                    session.flash("success", f"Đã hủy đơn hàng {orders.order_code(o['order_id'])}.")
                except orders.OrderError as e:
                    session.flash("error", str(e))
                st.rerun()

if segment is not None:
    ui.section_title("Combo khuyến mãi cho bạn")
    st.caption(f"Nhóm khẩu vị của bạn: **{segment}** (theo {source}).")
    ui.combo_cards(combos.for_segment(segment), session.menu(), highlight=combo.combo_id if combo else None,
                   extra_offer=extra, key_prefix="acc", on_add=session.add_to_cart)
