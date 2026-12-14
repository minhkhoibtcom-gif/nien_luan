"""Giỏ hàng: chọn món để đặt, sửa số lượng, xóa; bên phải là thông tin giao hàng và tổng tiền."""
import streamlit as st

from back_end import orders
from front_end import session
from front_end import ui

user = session.current_user()  # None: khách chưa đăng nhập vẫn đặt được hàng
profile = user or {}
cart = session.cart()
rows = orders.cart_rows(cart)

ui.breadcrumb([("Trang chủ", session.PAGES["home"], None), ("Giỏ hàng", None, None)])
st.markdown("<h2 style='text-align:center'>🛒 GIỎ HÀNG</h2>", unsafe_allow_html=True)


def show_empty():
    with st.container(key="card"):
        st.markdown("<div style='text-align:center;font-size:3rem'>🛒</div>"
                    "<h5 style='text-align:center'>Giỏ hàng đang trống</h5>", unsafe_allow_html=True)
        _, mid, _ = st.columns([2, 1, 2])
        if mid.button("Chọn món ngay", type="primary", width="stretch"):
            st.switch_page(session.PAGES["home"])


def set_qty(code):
    cart[code] = int(st.session_state[f"qty_{code}"])


def remove(code):
    cart.pop(code, None)
    for key in (f"qty_{code}", f"sel_{code}"):
        st.session_state.pop(key, None)


def ask_remove(code, name):
    session.ask_confirm(f"Xóa **{name}** khỏi giỏ hàng?", remove, code, label="Xóa", rerun=False)


def show_cart():
    left, right = st.columns([8, 4], gap="large")
    with left:
        with st.container(key="card"):
            widths = [0.6, 4, 1.6, 1.7, 1.7, 0.8]
            head = st.columns(widths, vertical_alignment="center")
            for col, text in zip(head, ["", "**Món**", "**Đơn giá**", "**Số lượng**", "**Thành tiền**", ""]):
                col.markdown(text)
            for r in rows:
                c = st.columns(widths, vertical_alignment="center")
                if r["available"]:
                    c[0].checkbox("Chọn", value=True, key=f"sel_{r['code']}", label_visibility="collapsed")
                else:  # combo hết hạn: khóa ô chọn
                    st.session_state[f"sel_{r['code']}"] = False
                    c[0].checkbox("Chọn", key=f"sel_{r['code']}", disabled=True, label_visibility="collapsed",
                                  help=r["note"])
                c[1].markdown(f"**{r['name']}**" + (f"  \n:red[{r['note']}]" if r["note"] else ""))
                c[2].markdown(ui.vnd(r["price"]))
                st.session_state[f"qty_{r['code']}"] = r["qty"]
                c[3].number_input("Số lượng", min_value=1, max_value=orders.MAX_QTY, step=1,
                                  key=f"qty_{r['code']}", on_change=set_qty, args=(r["code"],),
                                  label_visibility="collapsed")
                c[4].markdown(f"**{ui.vnd(r['price'] * r['qty'])}**")
                c[5].button("", key=f"del_{r['code']}", icon=":material/delete:", help="Xóa khỏi giỏ",
                            on_click=ask_remove, args=(r["code"], r["name"]))
        if st.button("Tiếp tục chọn món", icon=":material/arrow_back:"):
            st.switch_page(session.PAGES["home"])

    selected = [r for r in rows if r["available"] and st.session_state.get(f"sel_{r['code']}", True)]
    total = sum(r["price"] * r["qty"] for r in selected)
    if any(not r["available"] for r in rows):
        left.warning("Có combo không áp dụng hôm nay hoặc đã hết hạn nên chưa chọn được. "
                     "Bạn có thể xóa khỏi giỏ, hoặc đặt các món còn lại trước.")

    with right:
        if user is None:
            st.info("Bạn đang đặt hàng không cần tài khoản. Đăng nhập để lưu địa chỉ, xem đơn trong trang "
                    "Tài khoản và nhận combo hợp khẩu vị.")
        with st.form("checkout"):
            st.markdown("#### Thông tin giao hàng")
            name = st.text_input("Họ tên người nhận", value=profile.get("name") or "", max_chars=100)
            phone = st.text_input("Số điện thoại", value=profile.get("phone") or "", max_chars=10,
                                  help=None if user else "Dùng số này để tra cứu đơn hàng sau khi đặt.")
            line = st.text_input("Địa chỉ cụ thể (số nhà, đường)", value=profile.get("address_line") or "",
                                 max_chars=255)
            commune = st.text_input("Phường / Xã", value=profile.get("address_commune") or "", max_chars=100)
            province = st.text_input("Tỉnh / Thành phố", value=profile.get("address_province") or "", max_chars=100)
            note = st.text_area("Ghi chú", max_chars=500, height=80)
            payment = st.radio("Phương thức thanh toán", list(orders.PAYMENT_LABEL), format_func=orders.PAYMENT_LABEL.get)
            st.divider()
            st.markdown(
                "<div style='display:flex;justify-content:space-between;align-items:center;gap:.75rem'>"
                f"<div style='min-width:0'>Tổng thanh toán<br><small>Đã chọn {len(selected)}/{len(rows)} món</small></div>"
                f"<div class='lcf-price' style='font-size:1.5rem;white-space:nowrap'>{ui.vnd(total)}</div></div>",
                unsafe_allow_html=True)
            submitted = st.form_submit_button("Đặt hàng", type="primary", width="stretch", icon=":material/payments:")

        if submitted:
            try:
                order_id = orders.place_order(user["user_id"] if user else None, cart, [r["code"] for r in selected], {
                    "name": name, "phone": phone, "shipping_line": line, "shipping_commune": commune,
                    "shipping_province": province, "note": note, "payment_method": payment},
                    segment=session.user_segment(user)[0] if user else None)
                for r in selected:
                    for key in (f"qty_{r['code']}", f"sel_{r['code']}"):
                        st.session_state.pop(key, None)
                st.session_state["rate_order"] = order_id
                session.save_cart()
                code = orders.order_code(order_id)
                if user:
                    session.flash("success", f"Đặt hàng thành công! Mã đơn hàng của bạn: {code}")
                    st.switch_page(session.PAGES["account"])
                st.session_state["rate_phone"] = st.session_state["lookup_phone"] = phone.strip()
                session.flash("success", f"Đặt hàng thành công! Mã đơn hàng của bạn: {code}. "
                                         "Bạn xem lại hoặc hủy đơn ở trang này bằng số điện thoại đã nhập.")
                st.switch_page(session.PAGES["lookup"])
            except orders.OrderError as e:
                st.error(str(e))


# Không dùng st.stop(): app.py còn vẽ thanh menu và chân trang sau trang này
if rows:
    show_cart()
else:
    show_empty()
