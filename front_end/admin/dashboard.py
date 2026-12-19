"""Trang quản trị"""
import altair as alt
import pandas as pd
import streamlit as st

from back_end import auth
from back_end import combos
from back_end import orders
from front_end import session
from front_end import ui
from back_end.menu import list_price
from k_mean.model import (GROUP_LABEL, SEGMENT_ORDER, SELECTABLE_GROUPS, STRATEGIES, TAG_LABEL, predict_shares,
                          segment_distances, segment_profile)

session.require_admin()

PALETTE = ["#d62828", "#f6aa1c", "#2a9d8f", "#264653", "#e76f51", "#8e7dbe", "#a7c957", "#6c757d", "#bc6c25"]
YELLOW = "#f6aa1c"  # nền sáng: chữ màu tối
INK = "#2b2d42"
# Lựa chọn "Không thịt" ở mục Tạo thử khách mới: tính là gọi các nhóm có món không thịt (trừ nước uống)
MEATLESS = "khong_thit"
MEATLESS_GROUPS = ["an_kem", "trang_mieng"]


def sizes_chart(counts):
    """Biểu đồ tròn số khách theo cụm. counts: Series cụm -> số khách."""
    sizes = counts.reindex(SEGMENT_ORDER, fill_value=0).rename("Số khách").rename_axis("Segment").reset_index()
    sizes["Tỷ lệ"] = sizes["Số khách"] / max(int(sizes["Số khách"].sum()), 1)
    sizes["Thứ tự"] = range(len(sizes))
    base = alt.Chart(sizes).encode(
        theta=alt.Theta("Số khách:Q", stack=True),
        order=alt.Order("Thứ tự:Q"),
        color=alt.Color("Segment:N", title="Cụm", sort=SEGMENT_ORDER,
                        scale=alt.Scale(domain=SEGMENT_ORDER, range=PALETTE[:len(SEGMENT_ORDER)]),
                        legend=alt.Legend(orient="right", labelLimit=260)),
        tooltip=[alt.Tooltip("Segment:N", title="Cụm"), "Số khách:Q",
                 alt.Tooltip("Tỷ lệ:Q", format=".1%")],
    )
    sizes["Nhãn ngắn"] = [f"{p:.1%}\n{n} khách" for n, p in zip(sizes["Số khách"], sizes["Tỷ lệ"])]
    sizes["Màu chữ"] = [INK if color == YELLOW else "white" for color in PALETTE[:len(sizes)]]
    pie = base.mark_arc(outerRadius=140, stroke="white", strokeWidth=2)
    labels = alt.Chart(sizes).mark_text(radius=95, fontSize=12, fontWeight="bold", lineBreak="\n", lineHeight=15).encode(
        theta=alt.Theta("Số khách:Q", stack=True),
        order=alt.Order("Thứ tự:Q"),
        text="Nhãn ngắn:N",
        color=alt.Color("Màu chữ:N", scale=None),
    )
    return (pie + labels).properties(height=320)


def tags_text(tags):
    return ", ".join(TAG_LABEL.get(t, t) for t in tags) or "chưa có"


def show_strategy(segment):
    st.markdown("\n".join(f"- {text}" for text in STRATEGIES[segment])
                + f"\n- Tag yêu thích (dùng để random combo tuần): **{tags_text(model.favorites[segment])}**.")


def show_distances(distances, segment):
    """Bảng khoảng cách từ khách tới tâm 7 cụm kèm tag yêu thích của từng cụm; tô nền cụm khách thuộc về."""
    table = pd.DataFrame({"Cụm": distances.index, "Khoảng cách tới tâm": distances.to_numpy(),
                          "Tag yêu thích": [tags_text(model.favorites[s]) for s in distances.index]})
    styled = table.style.format({"Khoảng cách tới tâm": "{:.2f}"}).apply(
        lambda r: ["background-color: #fff3cd; font-weight: 700" if r["Cụm"] == segment else ""] * len(r), axis=1)
    st.dataframe(styled, width="stretch", hide_index=True)


def show_combos(segment, highlight=None, extra=None):
    """Combo khuyến mãi đang áp dụng của cụm; highlight = combo chọn cho khách (viền vàng)."""
    mine = combos.for_segment(segment)
    if mine:
        ui.soft_note("<br>".join(f"<b>{ui.esc(c.name)}</b>: <span style='font-size:.9rem'>{ui.esc(c.reason)}</span>"
                                 for c in mine))
    ui.combo_cards(mine, session.menu(), highlight=highlight, extra_offer=extra, columns=3, open_items=True)


def web_accounts():
    """Tài khoản khách kèm cụm hiện tại."""
    rows = []
    behaviors = orders.behavior_all()
    counts_all = orders.group_counts_all()
    for u in auth.all_customers():
        b, counts = behaviors[u["user_id"]], counts_all[u["user_id"]]
        segment, _ = session.user_segment(u, counts)
        address = ", ".join(x for x in (u["address_line"], u["address_commune"], u["address_province"]) if x)
        combo = session.user_offer(u, segment, b)[0] if segment else None
        rows.append({
            "Mã": u["user_id"], "Họ tên": u["name"], "Email": u["email"], "SĐT": u["phone"] or "",
            "Địa chỉ": address,
            "Món hay gọi (tự chọn)": ", ".join(GROUP_LABEL[g] for g in session.chosen_groups(u)),
            "Số đơn": b["orders"], "Số phần món đã đặt": sum(counts["groups"].values()),
            "Đơn gần nhất": (b["last_order"] or "")[:10],
            "Nhóm": segment or "Chưa xếp được", "Combo gợi ý": combo.name if combo else "",
            "Ngày đăng ký": u["created_at"][:10],
        })
    return pd.DataFrame(rows, columns=["Mã", "Họ tên", "Email", "SĐT", "Địa chỉ", "Món hay gọi (tự chọn)",
                                       "Số đơn", "Số phần món đã đặt", "Đơn gần nhất",
                                       "Nhóm", "Combo gợi ý", "Ngày đăng ký"])


model = session.load_model()
customers = model.customers
accounts = web_accounts()
# Số khách mỗi cụm = khách trong dataset huấn luyện + tài khoản web đã xếp được cụm
dataset_sizes = customers["Segment"].value_counts().reindex(SEGMENT_ORDER, fill_value=0)
web_sizes = accounts["Nhóm"].value_counts().reindex(SEGMENT_ORDER, fill_value=0)
total_sizes = dataset_sizes + web_sizes
profile = segment_profile(model)
profile.insert(0, "Khách web", web_sizes)
profile.insert(0, "Khách dataset", dataset_sizes)
profile["Số khách"] = total_sizes
profile["Tỷ lệ (%)"] = (total_sizes / max(int(total_sizes.sum()), 1) * 100).round(1)
profile = profile[["Số khách", "Tỷ lệ (%)", "Khách dataset", "Khách web"]
                  + [c for c in profile.columns if c not in ("Số khách", "Tỷ lệ (%)", "Khách dataset", "Khách web")]]

ui.breadcrumb([("Trang chủ", session.PAGES["home"], None), ("Quản trị", None, None)])
ui.hero("Trang quản trị", "")
st.write("")

# Menu dọc thay cho st.tabs: chỉ chạy mục đang chọn
SECTIONS = {"Đơn hàng": ":material/receipt_long:", "Combo theo tuần": ":material/lunch_dining:",
            "Tạo thử khách mới": ":material/person_search:", "Tổng quan các cụm": ":material/pie_chart:",
            "Tài khoản khách hàng": ":material/group:"}
if st.session_state.get("admin_section") not in SECTIONS:
    st.session_state["admin_section"] = "Đơn hàng"
section = st.session_state["admin_section"]


def choose(name):
    st.session_state["admin_section"] = name


# Báo đơn mới không cần F5: khung menu là fragment tự chạy lại mỗi WATCH_EVERY, phần còn lại của trang giữ nguyên
WATCH_EVERY = "10s"
if "admin_seen_order" not in st.session_state or section == "Đơn hàng":
    st.session_state["admin_seen_order"] = orders.latest_order_id()


@st.fragment(run_every=WATCH_EVERY)
def admin_nav():
    with st.container(key="admin_nav", horizontal=True, gap="small"):
        for name, icon in SECTIONS.items():
            if st.button(name, icon=icon, key=f"nav_{name}",
                         type="primary" if name == section else "secondary"):
                choose(name)
                st.rerun(scope="app")
    n_new = len(orders.orders_since(st.session_state["admin_seen_order"]))
    if n_new:
        with st.container(key="admin_new_orders", horizontal=True, vertical_alignment="center"):
            ui.html_block(f'<span class="lcf-new-orders">🔔 Có <b>{n_new}</b> đơn mới</span>')
            if st.button("Tải lại trang", icon=":material/refresh:", key="reload_orders", type="primary"):
                st.session_state["admin_seen_order"] = orders.latest_order_id()
                st.rerun(scope="app")


admin_nav()

content = st.container()
with content:
    # ---------- Combo theo tuần ----------
    if section == "Combo theo tuần":
        week = combos.week_key()
        combos.ensure_proposals(week)
        shown, shown_week = combos.displayed()
        st.markdown(f"#### Combo {combos.week_label(week)}")
        if shown_week == week:
            st.success(f"Khách đang thấy {len(shown)} combo đã duyệt của tuần này.")
        elif shown_week:
            st.warning(f"Chưa duyệt combo nào của tuần này, khách đang thấy combo {combos.week_label(shown_week)}.")
        else:
            st.warning(f"Chưa từng duyệt combo theo tuần, khách đang thấy {len(combos.default_combos())} combo mặc định.")

        st.markdown("**Tag yêu thích của từng cụm** (điểm trung bình trong cụm cao hơn hẳn mức chung)")
        fav = pd.DataFrame([{"Cụm": s, "Tag yêu thích": tags_text(model.favorites[s]),
                             **{TAG_LABEL.get(t, t): round(model.tag_profile.loc[s, t], 2) for t in model.favorites[s]}}
                            for s in SEGMENT_ORDER]).fillna("")
        st.dataframe(fav[["Cụm", "Tag yêu thích"]], width="stretch", hide_index=True)
        st.caption("Mỗi cụm có 2 combo (1 người và 2 người) chọn ngẫu nhiên từ món hợp khẩu vị cụm; combo phải có ít nhất "
                   f"{combos.MIN_FAV_TAGS} tag yêu thích. Giá = giá lẻ giảm {combos.DISCOUNT:.0%}, làm tròn xuống đuôi 5k/9k.")

        def regenerate(week):
            combos.regenerate(week)
            session.flash("success", "Đã random lại đề xuất combo tuần này.")

        if st.button("Random lại đề xuất", icon=":material/casino:",
                     help="Thay các đề xuất chưa duyệt của tuần; combo đã duyệt giữ nguyên"):
            session.ask_confirm("Thay toàn bộ đề xuất **chưa duyệt** của tuần này bằng bộ mới? "
                                "Giá đã sửa ở các đề xuất này sẽ mất; combo đã duyệt giữ nguyên.",
                                regenerate, week, label="Random lại")

        menu = session.menu()
        all_week = combos.week_combos(week)
        proposed = [c for c in all_week if c.status == "proposed"]
        if proposed and st.button(f"Duyệt tất cả {len(proposed)} đề xuất", type="primary", icon=":material/done_all:"):
            for c in proposed:
                combos.approve(c.combo_id)
            session.flash("success", f"Đã duyệt {len(proposed)} combo {combos.week_label(week)}.")
            st.rerun()
        STATUS_TEXT = {"proposed": "🕒 Chờ duyệt", "active": "✅ Đang áp dụng", "rejected": "❌ Đã bỏ"}
        by_id = {c.combo_id: c for c in all_week}

        def reject(combo_id, name):
            combos.reject(combo_id)
            session.flash("success", f"Đã bỏ {name}.")

        def combo_controls(combo_id):
            c = by_id[combo_id]
            lp = list_price(c, menu)
            st.caption(f"**{STATUS_TEXT[c.status]}** · {c.segment}  \n{c.reason}")
            if c.status == "active":
                return
            price = st.number_input("Giá combo (₫)", min_value=1000, max_value=lp, step=1000, value=c.price,
                                    key=f"price_{combo_id}")
            b1, b2 = st.columns(2)
            if b1.button("Duyệt", key=f"ok_{combo_id}", type="primary", width="stretch"):
                combos.approve(combo_id, price)
                session.flash("success", f"Đã duyệt {c.name}.")
                st.rerun()
            if c.status == "proposed" and b2.button("Bỏ", key=f"no_{combo_id}", width="stretch"):
                session.ask_confirm(f"Bỏ combo **{c.name}**? Combo sẽ không hiện cho khách "
                                    "(vẫn có thể bấm Duyệt lại sau).", reject, combo_id, c.name, label="Bỏ combo")

        if all_week:
            ui.combo_cards(all_week, menu, columns=3, key_prefix="admin_combo", controls=combo_controls,
                           open_items=True)
        else:
            st.info("Tuần này chưa có combo nào.")

    # ---------- Đơn hàng ----------
    ORDERS_PER_PAGE = 10
    ACTION_LABEL = {"shipping": "Xác nhận & giao", "completed": "Hoàn tất", "cancelled": "Hủy đơn"}

    def set_status(order_id, nxt):
        try:
            orders.set_status(order_id, nxt)
            session.flash("success", f"Đơn {orders.order_code(order_id)}: {orders.STATUS_LABEL[nxt]}.")
        except orders.OrderError as e:
            session.flash("error", str(e))
    if section == "Đơn hàng":
        counts, revenue = orders.order_stats()
        if st.session_state.get("order_status") not in ["all"] + list(orders.STATUS_LABEL):
            st.session_state["order_status"] = "all"

        def filter_status(target):
            """Bấm ô thống kê: lọc theo trạng thái đó; bấm lại ô đang lọc thì bỏ lọc."""
            st.session_state["order_status"] = "all" if st.session_state["order_status"] == target else target

        # (nhãn, giá trị, trạng thái lọc khi bấm)
        stats = [("Chờ xác nhận", counts.get("pending", 0), "pending"),
                 ("Đang giao", counts.get("shipping", 0), "shipping"),
                 ("Hoàn tất", counts.get("completed", 0), "completed"),
                 ("Doanh thu (đơn hoàn tất)", ui.vnd(revenue), "completed")]
        for i, (col, (label, value, target)) in enumerate(zip(st.columns(4), stats)):
            on = "on_" if st.session_state["order_status"] == target else ""
            with col.container(key=f"stat_{on}{i}"):
                st.metric(label, value)
                st.button(f"Lọc: {label}", key=f"stat_btn_{i}", on_click=filter_status, args=(target,),
                          help=f"Lọc đơn {orders.STATUS_LABEL[target].lower()}")
        st.markdown("**Bộ lọc đơn hàng**")
        f1, f2, f3, f4 = st.columns([1, 1.6, 1, 1])
        status = f1.selectbox("Trạng thái", ["all"] + list(orders.STATUS_LABEL), key="order_status",
                              format_func=lambda s: "Tất cả" if s == "all" else orders.STATUS_LABEL[s])
        query = f2.text_input("Tên khách hàng", placeholder="Tên người nhận / tài khoản, SĐT hoặc mã đơn")
        date_from = f3.date_input("Từ ngày", value=None, format="DD/MM/YYYY", key="order_from")
        date_to = f4.date_input("Đến ngày", value=None, format="DD/MM/YYYY", key="order_to")
        if date_from and date_to and date_from > date_to:
            st.warning("Ngày bắt đầu sau ngày kết thúc, không có đơn nào trong khoảng này.")
        found = orders.all_orders(status, query, date_from, date_to)
        st.caption(f"Tìm thấy {len(found)} đơn"
                   + (f", tổng tiền {ui.vnd(sum(o['total_amount'] for o in found))}" if found else "") + ".")
        if not found:
            st.info("Không có đơn hàng phù hợp.")
        page, pages = ui.pager(len(found), ORDERS_PER_PAGE, "orders", reset_on=(status, query, date_from, date_to))
        for o in found[(page - 1) * ORDERS_PER_PAGE: page * ORDERS_PER_PAGE]:
            title = (f"{orders.order_code(o['order_id'])} · {o['name']} · {o['created_at'][:16]} · "
                     f"{ui.vnd(o['total_amount'])} · {orders.STATUS_LABEL[o['status']]}")
            with st.expander(title):
                st.markdown("\n".join(f"- {title} = {ui.vnd(total)}" + (f"  \n  <small>{detail}</small>" if detail else "")
                                      for title, detail, total in orders.display_lines(o)), unsafe_allow_html=True)
                if o.get("segment"):
                    st.caption(f"Cụm lúc đặt: {o['segment']}")
                st.caption(f"Tài khoản: {o['email']} · Người nhận: {o['name']} · {o['phone']}  \n"
                           f"Địa chỉ: {o['shipping_line']}, {o['shipping_commune']}, {o['shipping_province']}  \n"
                           f"{orders.PAYMENT_LABEL[o['payment_method']]}"
                           + (f"  \nGhi chú: {o['note']}" if o["note"] else "")
                           + (f"  \nĐánh giá: {'★' * o['rating']}{'☆' * (5 - o['rating'])}"
                              + (f" — {o['rating_comment']}" if o["rating_comment"] else "") if o["rating"]
                              else "  \nChưa đánh giá"))
                nexts = orders.NEXT_STATUS.get(o["status"], [])
                if nexts:
                    bcols = st.columns(len(nexts) + 2)
                    for col, nxt in zip(bcols, nexts):
                        if col.button(ACTION_LABEL[nxt], key=f"st_{o['order_id']}_{nxt}", width="stretch",
                                      type="secondary" if nxt == "cancelled" else "primary"):
                            if nxt == "cancelled":
                                session.ask_confirm(f"Hủy đơn **{orders.order_code(o['order_id'])}** của "
                                                    f"{o['name']} ({ui.vnd(o['total_amount'])})? Đơn đã hủy không "
                                                    "chuyển lại trạng thái khác được.",
                                                    set_status, o["order_id"], nxt, label="Hủy đơn")
                            set_status(o["order_id"], nxt)
                            st.rerun()

        ui.pager_bar(page, pages, "orders", align="left")


    # ---------- Tạo thử khách mới ----------
    if section == "Tạo thử khách mới":
        with st.form("new_customer"):
            picked = st.multiselect("Khách hay gọi những món gì?", SELECTABLE_GROUPS + [MEATLESS],
                                    default=["ga_truyen_thong"],
                                    format_func=lambda g: ("Không thịt (món ăn kèm, tráng miệng)" if g == MEATLESS
                                                           else GROUP_LABEL[g]))
            n_items = st.number_input("Mỗi lần thường gọi mấy món", min_value=1, max_value=10, value=2, step=1)
            submitted = st.form_submit_button("Xác định cụm", type="primary")

        if submitted and not picked:
            st.warning("Chọn ít nhất một nhóm món.")
        elif submitted:
            chosen = {g for g in picked if g != MEATLESS} | set(MEATLESS_GROUPS if MEATLESS in picked else [])
            shares = {g: 1 / len(chosen) for g in chosen}
            segment = predict_shares(model, shares, n_items)
            p = profile.loc[segment]
            st.subheader(f"Khách hàng thuộc cụm: {segment}")
            m1, m2 = st.columns(2)
            m1.metric("Quy mô cụm", f"{p['Số khách']} khách", f"{p['Tỷ lệ (%)']}% tổng số", delta_color="off")
            m2.metric("Số món TB mỗi khách", p["Số món TB"])
            st.markdown("**Khoảng cách tới tâm 7 cụm và tag yêu thích của từng cụm**")
            show_distances(segment_distances(model, shares, n_items), segment)
            st.markdown("**Chiến lược đề xuất**")
            show_strategy(segment)
            combo = combos.pick_for(segment)
            if combo is not None:
                st.markdown(f"**Combo gợi ý chính: {combo.name}**")
            show_combos(segment, highlight=combo.combo_id if combo else None)

    # ---------- Tổng quan các cụm ----------
    if section == "Tổng quan các cụm":
        st.subheader("Số khách hàng theo cụm")
        st.altair_chart(sizes_chart(total_sizes), width="stretch")

        st.subheader("Đặc điểm từng cụm")
        st.dataframe(profile.astype(str).T, width="stretch")

    # ---------- Tài khoản khách hàng ----------
    if section == "Tài khoản khách hàng":
        if accounts.empty:
            st.info("Chưa có khách hàng nào đăng ký.")
        else:
            counts = accounts["Nhóm"].value_counts()
            names = SEGMENT_ORDER + ["Chưa xếp được"]
            for chunk in (names[:4], names[4:]):
                for col, name in zip(st.columns(4), chunk):
                    col.metric(name, int(counts.get(name, 0)))
            group = st.selectbox("Lọc theo nhóm", ["Tất cả"] + names)
            shown = accounts if group == "Tất cả" else accounts[accounts["Nhóm"] == group]
            st.dataframe(shown, width="stretch", hide_index=True)
            st.download_button("Tải danh sách tài khoản (CSV)", shown.to_csv(index=False).encode("utf-8-sig"),
                               file_name="tai_khoan_khach_hang.csv", mime="text/csv")
