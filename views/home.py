"""Trang chủ (bố cục như trang chủ web La Che Fresca): banner, nhóm món, Dành cho bạn, combo khuyến mãi, thực đơn, cam kết."""
import streamlit as st

from core import combos
from core import shared
from core import ui
from core.menu import GROUP_ICON
from core.segmentation import SEGMENT_ORDER

PAGES = shared.PAGES
user = shared.current_user()
menu = shared.menu()
shown, combo_week = combos.displayed()

# ---------- Banner ----------
with st.container(key="hero"):
    left, right = st.columns([7, 5], vertical_alignment="center")
    with left:
        ui.html_block('<span class="lcf-badge">Gà giòn · Mì Ý · Burger · Giao nhanh</span>'
                      '<h1>Đồ ăn nhanh nóng hổi,<br>combo hợp túi tiền cho mọi nhà</h1>')
        b1, b2, _ = st.columns([1.3, 1.3, 2])
        if user is None:
            if b1.button("Đăng ký ngay", type="primary", width="stretch"):
                st.switch_page(PAGES["register"])
            b2.page_link(PAGES["login"], label="Đăng nhập", icon=":material/login:")
        else:
            if b1.button("Món bạn hay gọi", type="primary", width="stretch"):
                st.switch_page(PAGES["account"])
            if shared.is_admin(user):
                b2.page_link(PAGES["admin"], label="Vào trang quản trị", icon=":material/monitoring:")
    with right:
        ui.hero_art()

# ---------- Nhóm món ----------
ui.section_title("Thực đơn")
ui.categories(menu)

# ---------- Dành cho bạn ----------
if user is None or not shared.is_admin(user):
    ui.section_title("Dành cho bạn")
    segment = shared.user_segment(user)[0] if user else None
    if segment:
        combo, extra = shared.user_offer(user, segment)
        ui.combo_cards(combos.for_segment(segment), menu, highlight=combo.combo_id if combo else None,
                       extra_offer=extra, key_prefix="foryou", on_add=shared.add_to_cart)
    else:
        with st.container(key="card"):
            c1, c2 = st.columns([5, 1.4], vertical_alignment="center")
            if user is None:
                c1.markdown("**Nhận combo khuyến mãi dành riêng cho bạn**  \n"
                            "Đăng ký tài khoản rồi đặt món hoặc chọn món bạn hay gọi, "
                            "chúng tôi sẽ gợi ý combo hợp khẩu vị của bạn.")
                if c2.button("Đăng ký", key="cta_register", type="primary", width="stretch"):
                    st.switch_page(PAGES["register"])
            else:
                c1.markdown("**Nhận combo khuyến mãi dành riêng cho bạn**  \n"
                            "Chọn món bạn hay gọi trong trang Tài khoản (không bắt buộc); sau vài món đã đặt, "
                            "hệ thống tự gợi ý theo đơn hàng của bạn.")
                if c2.button("Chọn món", key="cta_profile", type="primary", width="stretch"):
                    st.switch_page(PAGES["account"])

# ---------- Combo khuyến mãi (combo tuần của các cụm) ----------
ui.section_title("Combo khuyến mãi" + (f" {combos.week_label(combo_week)}" if combo_week else ""))
segments = [s for s in SEGMENT_ORDER if any(c.segment == s for c in shown)]
if segments:
    for segment, tab in zip(segments, st.tabs([f"{combos.ICON.get(s, '')} {s}" for s in segments])):
        with tab:
            ui.combo_cards([c for c in shown if c.segment == segment], menu, key_prefix=f"combo_{segment}",
                           on_add=shared.add_to_cart)

# ---------- Thực đơn theo nhóm món ----------
ui.section_title("Món lẻ")
groups = list(GROUP_ICON)
for group, tab in zip(groups, st.tabs([f"{GROUP_ICON[g]} {g}" for g in groups])):
    with tab:
        ui.item_cards(menu[menu["group"] == group], key_prefix=f"item_{group}", on_add=shared.add_to_cart)

ui.features()
