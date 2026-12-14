"""Tra cứu đơn hàng đặt khi chưa đăng nhập: nhập số điện thoại để xem trạng thái, hủy hoặc đánh giá đơn."""
import streamlit as st

from back_end import orders
from front_end import session
from front_end import ui

user = session.current_user()

ui.breadcrumb([("Trang chủ", session.PAGES["home"], None), ("Tra cứu đơn hàng", None, None)])
ui.hero("Tra cứu đơn hàng", "Nhập số điện thoại đã dùng khi đặt hàng (không đăng nhập) để xem đơn.")
st.write("")
if user is not None:
    st.info("Đơn đặt khi đã đăng nhập nằm ở mục Đơn hàng của tôi trong trang Tài khoản. "
            "Trang này chỉ tra cứu đơn đặt khi chưa đăng nhập.")


def cancel(order_id, phone):
    try:
        orders.cancel_order(None, order_id, phone=phone)
        session.flash("success", f"Đã hủy đơn hàng {orders.order_code(order_id)}.")
    except orders.OrderError as e:
        session.flash("error", str(e))


_, mid, _ = st.columns([1, 3, 1])
with mid:
    with st.form("lookup"):
        phone = st.text_input("Số điện thoại", value=st.session_state.get("lookup_phone", ""), max_chars=10,
                              placeholder="VD: 0901234567")
        if st.form_submit_button("Tra cứu", type="primary", icon=":material/search:"):
            st.session_state["lookup_phone"] = phone.strip()

    phone = st.session_state.get("lookup_phone", "")
    if phone:
        try:
            found = orders.guest_orders(phone)
        except orders.OrderError as e:
            st.error(str(e))
            found = None
        if found is not None:
            st.caption(f"Tìm thấy {len(found)} đơn đặt không đăng nhập với số {phone}"
                       + (" (hiện 20 đơn mới nhất)." if len(found) == 20 else "."))
            if not found:
                st.info("Không có đơn nào. Đơn đặt khi đã đăng nhập xem trong trang Tài khoản.")

            def rate(o):
                st.session_state["rate_order"] = o["order_id"]
                st.session_state["rate_phone"] = phone
                st.rerun()

            def ask_cancel(o):
                session.ask_confirm(f"Hủy đơn **{orders.order_code(o['order_id'])}** "
                                    f"({ui.vnd(o['total_amount'])})? Đơn đã hủy không đặt lại được.",
                                    cancel, o["order_id"], phone, label="Hủy đơn")

            for o in found:
                # Không hiện tên và địa chỉ người nhận: ai biết số điện thoại cũng tra cứu được
                ui.order_card(o, rate, ask_cancel, show_address=False)
