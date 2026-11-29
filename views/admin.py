"""Trang quản trị (chỉ admin): đơn hàng, combo theo tuần, phân tích 6 cụm khẩu vị và danh sách tài khoản khách hàng."""
import altair as alt
import pandas as pd
import streamlit as st

from core import auth
from core import combos
from core import db
from core import orders
from core import shared
from core import ui
from core.menu import combo_lines, list_price
from core.segmentation import (CHANNEL_LABEL, CHANNELS, GROUP_LABEL, GROUPS, SEGMENT_ORDER, SELECTABLE_GROUPS,
                               STRATEGIES, TAG_LABEL, predict_shares, segment_profile)

shared.require_admin()

# Tông màu FASTBITE: đỏ, vàng, xanh ngọc, xanh đậm, cam, tím
PALETTE = ["#d62828", "#f6aa1c", "#2a9d8f", "#264653", "#e76f51", "#8e7dbe", "#a7c957", "#6c757d", "#bc6c25"]
YELLOW = "#f6aa1c"  # nền sáng: chữ trên nền này dùng màu tối
INK = "#2b2d42"


def sizes_chart(customers):
    sizes = customers["Segment"].value_counts().reindex(SEGMENT_ORDER).rename("Số khách").reset_index()
    sizes["Tỷ lệ"] = sizes["Số khách"] / len(customers)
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


def stacked_chart(pct, order, title):
    """Thanh ngang 100% theo cụm. pct: DataFrame hàng = cụm, cột = giá trị (đã là %)."""
    pct = pct.reindex(index=SEGMENT_ORDER, columns=order, fill_value=0)
    rows = []
    for segment, row in pct.iterrows():
        start = 0.0
        for value in order:
            rows.append({"Segment": segment, "Giá trị": value, "Tỷ lệ": row[value],
                         "start": start, "end": start + row[value], "mid": start + row[value] / 2,
                         "Nhãn": f"{row[value]:.0f}%" if row[value] >= 10 else "",
                         "yellow": PALETTE[order.index(value)] == YELLOW})
            start += row[value]
    long = pd.DataFrame(rows)
    y = alt.Y("Segment:N", sort=SEGMENT_ORDER, title=None, axis=alt.Axis(labelLimit=260, ticks=False))
    bars = alt.Chart(long).mark_bar(height=26, stroke="white", strokeWidth=2).encode(
        x=alt.X("start:Q", title="% trong cụm", axis=alt.Axis(tickCount=5), scale=alt.Scale(domain=[0, 100])),
        x2="end:Q", y=y,
        color=alt.Color("Giá trị:N", title=title, scale=alt.Scale(domain=order, range=PALETTE[:len(order)]),
                        sort=order, legend=alt.Legend(orient="top", labelLimit=200, columns=3)),
        tooltip=["Segment:N", alt.Tooltip("Giá trị:N", title=title),
                 alt.Tooltip("Tỷ lệ:Q", title="Tỷ lệ (%)", format=".1f")],
    )
    labels = alt.Chart(long).mark_text(fontSize=12).encode(
        x="mid:Q", y=y, text="Nhãn:N", color=alt.condition("datum.yellow", alt.value(INK), alt.value("white")))
    return (bars + labels).properties(height=60 * len(SEGMENT_ORDER))


def tags_text(tags):
    return ", ".join(TAG_LABEL.get(t, t) for t in tags) or "chưa có"


def show_strategy(segment):
    st.markdown("\n".join(f"- {text}" for text in STRATEGIES[segment])
                + f"\n- Tag yêu thích (dùng để random combo tuần): **{tags_text(model.favorites[segment])}**.")


def show_combos(segment, highlight=None, extra=None):
    """Combo khuyến mãi đang áp dụng của cụm; highlight = combo chọn cho khách (viền vàng)."""
    mine = combos.for_segment(segment)
    if mine:
        ui.soft_note("<br>".join(f"<b>{ui.esc(c.name)}</b>: <span style='font-size:.9rem'>{ui.esc(c.reason)}</span>"
                                 for c in mine))
    ui.combo_cards(mine, shared.menu(), highlight=highlight, extra_offer=extra, columns=3)


model = shared.load_model()
customers = model.customers
profile = segment_profile(model)

ui.hero("Trang quản trị", "")
st.write("")

tab_orders, tab_combos, tab_new, tab_overview, tab_list, tab_accounts = st.tabs(
    ["Đơn hàng", "Combo theo tuần", "Tạo thử khách mới", "Tổng quan các cụm", "Danh sách khách hàng",
     "Tài khoản khách hàng"])

# ---------- Combo theo tuần: random từ món có tag yêu thích của cụm, admin duyệt ----------
with tab_combos:
    week = combos.week_key()
    combos.ensure_proposals(week)  # đầu tuần tự random đề xuất (chưa áp dụng cho tới khi duyệt)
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

    if st.button("Random lại đề xuất", icon=":material/casino:",
                 help="Thay các đề xuất chưa duyệt của tuần; combo đã duyệt giữ nguyên"):
        combos.regenerate(week)
        shared.flash("success", "Đã random lại đề xuất combo tuần này.")
        st.rerun()

    menu = shared.menu()
    all_week = combos.week_combos(week)
    proposed = [c for c in all_week if c.status == "proposed"]
    if proposed and st.button(f"Duyệt tất cả {len(proposed)} đề xuất", type="primary", icon=":material/done_all:"):
        for c in proposed:
            combos.approve(c.combo_id)
        shared.flash("success", f"Đã duyệt {len(proposed)} combo {combos.week_label(week)}.")
        st.rerun()
    for c in all_week:
        lp = list_price(c, menu)
        status = {"proposed": "Chờ duyệt", "active": "Đang áp dụng", "rejected": "Đã bỏ"}[c.status]
        with st.expander(f"{c.icon} {c.name} · {ui.vnd(c.price)} · {status}"):
            st.markdown("\n".join(f"- {x}" for x in combo_lines(c, menu)))
            st.caption(f"{c.reason}  \nGiá lẻ {ui.vnd(lp)} → giá combo {ui.vnd(c.price)} "
                       f"(giảm {1 - c.price / lp:.0%}). {c.offer}")
            if c.status != "active":
                p1, p2, p3 = st.columns([2, 1, 1], vertical_alignment="bottom")
                price = p1.number_input("Giá combo (₫)", min_value=1000, max_value=lp, step=1000, value=c.price,
                                        key=f"price_{c.combo_id}")
                if p2.button("Duyệt", key=f"ok_{c.combo_id}", type="primary", width="stretch"):
                    combos.approve(c.combo_id, price)
                    shared.flash("success", f"Đã duyệt {c.name}.")
                    st.rerun()
                if c.status == "proposed" and p3.button("Bỏ", key=f"no_{c.combo_id}", width="stretch"):
                    combos.reject(c.combo_id)
                    st.rerun()

# ---------- Đơn hàng (như tab Đơn hàng của web: lọc, tìm, chuyển trạng thái) ----------
ACTION_LABEL = {"shipping": "Xác nhận & giao", "completed": "Hoàn tất", "cancelled": "Hủy đơn"}
with tab_orders:
    counts, revenue = orders.order_stats()
    m = st.columns(4)
    m[0].metric("Chờ xác nhận", counts.get("pending", 0))
    m[1].metric("Đang giao", counts.get("shipping", 0))
    m[2].metric("Hoàn tất", counts.get("completed", 0))
    m[3].metric("Doanh thu (đơn hoàn tất)", ui.vnd(revenue))
    f1, f2 = st.columns([1, 2])
    status = f1.selectbox("Trạng thái", ["all"] + list(orders.STATUS_LABEL),
                          format_func=lambda s: "Tất cả" if s == "all" else orders.STATUS_LABEL[s])
    query = f2.text_input("Tìm theo mã đơn, tên hoặc SĐT người nhận", placeholder="VD: DH00000001")
    found = orders.all_orders(status, query)
    if not found:
        st.info("Không có đơn hàng phù hợp.")
    for o in found:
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
                        try:
                            orders.set_status(o["order_id"], nxt)
                            shared.flash("success", f"Đơn {orders.order_code(o['order_id'])}: "
                                                    f"{orders.STATUS_LABEL[nxt]}.")
                        except orders.OrderError as e:
                            shared.flash("error", str(e))
                        st.rerun()


# ---------- Tạo thử khách mới ----------
with tab_new:
    with st.form("new_customer"):
        picked = st.multiselect("Khách hay gọi những món gì?", SELECTABLE_GROUPS, default=["ga_truyen_thong"],
                                format_func=GROUP_LABEL.get)
        c1, c2 = st.columns(2)
        n_items = c1.number_input("Mỗi lần thường gọi mấy món", min_value=1, max_value=10, value=2, step=1)
        channel = c2.selectbox("Kênh mua", CHANNELS, format_func=CHANNEL_LABEL.get, index=None,
                               placeholder="Không rõ")
        submitted = st.form_submit_button("Xác định cụm", type="primary")

    if submitted and not picked:
        st.warning("Chọn ít nhất một nhóm món.")
    elif submitted:
        segment = predict_shares(model, {g: 1 / len(picked) for g in picked}, n_items, channel)
        p = profile.loc[segment]
        st.subheader(f"Khách hàng thuộc cụm: {segment}")
        m1, m2, m3 = st.columns(3)
        m1.metric("Quy mô cụm", f"{p['Số khách']} khách", f"{p['Tỷ lệ (%)']}% tổng số", delta_color="off")
        m2.metric("Số món TB mỗi khách", p["Số món TB"])
        m3.metric("Kênh phổ biến", p["Kênh phổ biến"])
        st.markdown("**Chiến lược đề xuất**")
        show_strategy(segment)
        st.caption("Các cụm có chồng lấn nên kết quả mang tính tham khảo.")
        combo = combos.pick_for(segment)
        if combo is not None:
            st.markdown(f"**Combo gợi ý chính: {combo.name}**")
        show_combos(segment, highlight=combo.combo_id if combo else None)

# ---------- Tổng quan các cụm ----------
with tab_overview:
    st.subheader("Số khách hàng theo cụm")
    st.altair_chart(sizes_chart(customers), width="stretch")
    st.caption(f"{len(customers)} khách có ít nhất 2 lượt nhắc món trong review không chê (dữ liệu data/taste/).")

    st.subheader("Đặc điểm từng cụm")
    st.dataframe(profile.astype(str).T, width="stretch")

    st.subheader("Cơ cấu trong từng cụm")
    view = st.selectbox("Xem theo", ["Nhóm món", "Kênh mua"])
    if view == "Nhóm món":
        pct = customers.groupby("Segment", observed=True)[GROUPS].mean() * 100
        pct.columns = [GROUP_LABEL[g] for g in GROUPS]
        st.altair_chart(stacked_chart(pct, [GROUP_LABEL[g] for g in GROUPS], "Nhóm món"), width="stretch")
    else:
        pct = pd.crosstab(customers["Segment"], customers["kenh"].map(CHANNEL_LABEL), normalize="index") * 100
        order = [CHANNEL_LABEL[c] for c in CHANNELS + ["khong_ro"]]
        st.altair_chart(stacked_chart(pct, order, "Kênh mua"), width="stretch")

    st.subheader("Điểm tag theo cụm")
    st.dataframe(model.tag_profile.rename(columns=TAG_LABEL).round(2).T, width="stretch")

    st.subheader("Chiến lược tiếp thị")
    for segment in SEGMENT_ORDER:
        with st.expander(f"{segment} ({profile.loc[segment, 'Số khách']} khách)"):
            show_strategy(segment)

    st.subheader("Combo khuyến mãi đang áp dụng theo cụm")
    menu = shared.menu()
    st.dataframe(pd.DataFrame([{
        "Cụm": c.segment, "Combo": c.name, "Phục vụ": c.people, "Giá lẻ": list_price(c, menu), "Giá combo": c.price,
        "Giảm (%)": round((1 - c.price / list_price(c, menu)) * 100), "Món": ", ".join(combo_lines(c, menu))}
        for c in combos.displayed()[0]]), width="stretch", hide_index=True)
    for segment, tab in zip(SEGMENT_ORDER, st.tabs(SEGMENT_ORDER)):
        with tab:
            show_combos(segment)

# ---------- Danh sách khách hàng (bộ dữ liệu review) ----------
with tab_list:
    chosen = st.multiselect("Lọc theo cụm", SEGMENT_ORDER, default=SEGMENT_ORDER)
    shown = customers[customers["Segment"].isin(chosen)]
    st.write(f"Đang hiển thị {len(shown)} / {len(customers)} khách hàng")
    table = shown.assign(
        **{GROUP_LABEL[g] + " (%)": (shown[g] * 100).round(0) for g in GROUPS},
        **{"Món đi kèm chính": shown["mon_kem"].map(lambda v: GROUP_LABEL.get(v, "Chỉ gà rán")),
           "Kênh": shown["kenh"].map(CHANNEL_LABEL)})
    table = table.rename(columns={"Segment": "Cụm", "reviewer_hash": "Mã khách", "n_mon": "Số món"})
    table = table[["Cụm", "Mã khách", "Số món", "Món đi kèm chính", "Kênh"] + [GROUP_LABEL[g] + " (%)" for g in GROUPS]]
    st.dataframe(table, width="stretch", hide_index=True)
    st.download_button("Tải danh sách đang hiển thị (CSV)", table.to_csv(index=False).encode("utf-8-sig"),
                       file_name="khach_hang_theo_cum.csv", mime="text/csv")

# ---------- Tài khoản khách hàng đã đăng ký trong app ----------
with tab_accounts:
    rows = []
    behaviors = orders.behavior_all()  # 1 truy vấn cho mọi khách
    counts_all = orders.group_counts_all()
    for u in auth.all_customers():
        b, counts = behaviors[u["user_id"]], counts_all[u["user_id"]]
        segment, source = shared.user_segment(u, counts)
        address = ", ".join(x for x in (u["address_line"], u["address_commune"], u["address_province"]) if x)
        offer = shared.user_offer(u, segment, b) if segment else (None, None)
        rows.append({
            "Mã": u["user_id"], "Họ tên": u["name"], "Email": u["email"], "SĐT": u["phone"] or "",
            "Địa chỉ": address,
            "Món hay gọi (tự chọn)": ", ".join(GROUP_LABEL[g] for g in shared.chosen_groups(u)),
            "Kênh (tự chọn)": CHANNEL_LABEL.get(u.get("channel"), ""),
            "Số đơn": b["orders"], "Số phần món đã đặt": sum(counts["groups"].values()),
            "Đơn gần nhất": (b["last_order"] or "")[:10], "Sao TB": b["avg_rating"],
            "Nhóm": segment or "Chưa xếp được", "Xếp theo": source or "",
            "Combo gợi ý": offer[0].name if offer[0] else "", "Ưu đãi riêng": offer[1] or "",
            "Ngày đăng ký": u["created_at"][:10],
        })
    accounts = pd.DataFrame(rows)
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
    st.caption(f"Dữ liệu tài khoản, đơn hàng và combo lưu trong: {db.describe()}")
