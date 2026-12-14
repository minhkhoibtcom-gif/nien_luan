"""Phần dùng chung giữa các trang: mô hình, thực đơn, người đang đăng nhập, nhãn tiếng Việt, thông báo."""
import json
import urllib.parse

import streamlit as st

from back_end import auth
from back_end import combos
from back_end import orders
from back_end.menu import load_menu, retention_offer
from k_mean.model import GROUP_LABEL, SELECTABLE_GROUPS, predict_shares, trained

# Trang của app (app.py gán) cho st.page_link / st.switch_page
PAGES = {}

MIN_ORDER_ITEMS = 2  # từ 2 phần món đã đặt thì xếp cụm theo đơn hàng
SOURCE_ORDERS, SOURCE_SELF = "đơn hàng", "tự chọn"
IGNORED_ORDER_GROUPS = {"nuoc"}


@st.cache_resource(show_spinner=False)
def _train_model():
    return trained()


# Vòng xoay trong lúc huấn luyện mô hình lần đầu
_SPINNER = """
<style>
@keyframes fb-spin { to { transform: rotate(360deg); } }
.fb-loading { position: fixed; inset: 0; z-index: 999999; display: flex; align-items: center;
              justify-content: center; background: rgba(255, 243, 224, .65); }
.fb-loading div { width: 56px; height: 56px; border-radius: 50%; border: 6px solid #f6aa1c;
                  border-top-color: #d62828; animation: fb-spin .8s linear infinite; }
</style>
<div class="fb-loading" role="status" aria-label="Đang tải"><div></div></div>
"""
_model_ready = False


def load_model():
    global _model_ready
    if _model_ready:
        return _train_model()
    holder = st.empty()
    holder.html(_SPINNER)
    try:
        model = _train_model()
    finally:
        holder.empty()
    _model_ready = True
    return model


@st.cache_data(show_spinner=False)
def menu():
    return load_menu()


def init_admin():
    """Tạo tài khoản admin lần đầu. Đổi email/mật khẩu trong .streamlit/secrets.toml, mục [admin]."""
    try:
        cfg = dict(st.secrets.get("admin", {}))
    except Exception:
        cfg = {}
    auth.ensure_admin(cfg.get("email", "admin@.com"), cfg.get("password", "Admin@123"))


SESSION_COOKIE = "fb_session"
CART_COOKIE = "fb_cart"  # giỏ hàng của khách chưa đăng nhập


def login_user(user_id):
    """Đăng nhập và hẹn ghi cookie phiên."""
    st.session_state["user_id"] = user_id
    token = auth.create_session(user_id)
    st.session_state["_session_token"] = token
    st.session_state["_cookie"] = token


def sync_cookie():
    """Ghi hoặc xóa cookie phiên bằng JavaScript (Streamlit chỉ đọc được cookie)."""
    if "_cookie" not in st.session_state:
        return
    token = st.session_state.pop("_cookie")
    age = auth.SESSION_DAYS * 86400 if token else 0
    st.html(f"""<script>
document.cookie = "{SESSION_COOKIE}={token or ''}; path=/; max-age={age}; SameSite=Lax"
  + (location.protocol === "https:" ? "; Secure" : "");
</script>""", unsafe_allow_javascript=True)


# Streamlit Cloud lọc cookie của app khỏi request tới máy chủ (st.context.cookies rỗng),
# nên đọc cookie bằng JavaScript trên trình duyệt rồi gửi về Python.
_cookie_reader = st.components.v2.component("fb_cookie_reader", js="""
export default function({ data, setStateValue }) {
  const found = {};
  for (const name of data) {
    const m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    if (m) found[name] = decodeURIComponent(m[1]);
  }
  setStateValue("cookies", found);
}
""")


def _browser_cookies():
    """Cookie phiên và giỏ hàng của trình duyệt; None khi JavaScript chưa gửi về."""
    names = [SESSION_COOKIE, CART_COOKIE]
    found = {name: st.context.cookies.get(name) for name in names if st.context.cookies.get(name)}
    if found:  # chạy trên máy: máy chủ đọc được cookie
        return found
    value = _cookie_reader(key="fb_cookie_reader", data=names, on_cookies_change=lambda: None).cookies
    if value is None:  # app tự chạy lại khi JavaScript gửi kết quả về
        return None
    return value if isinstance(value, dict) else {}


def _parse_cart(raw):
    """Giỏ hàng lưu trong cookie (JSON {mã: số lượng}); dữ liệu hỏng thì bỏ qua."""
    try:
        data = json.loads(urllib.parse.unquote(raw)) if isinstance(raw, str) and raw else {}
        return {str(k): min(int(v), orders.MAX_QTY) for k, v in list(data.items())[:50] if int(v) > 0}
    except (ValueError, TypeError, AttributeError):
        return {}


def _restore_login():
    """Phiên Streamlit mới: đăng nhập lại từ cookie nếu mã phiên còn hạn, nạp giỏ hàng của khách chưa đăng nhập."""
    if st.session_state.get("_cookie_checked"):
        return
    found = _browser_cookies()
    if found is None:
        return
    st.session_state["_cookie_checked"] = True
    token = found.get(SESSION_COOKIE)
    user_id = auth.session_user(token)
    if user_id:
        st.session_state["user_id"] = user_id
        st.session_state["_session_token"] = token
    guest_cart = _parse_cart(found.get(CART_COOKIE))
    st.session_state["_cart_cookie_saved"] = dict(guest_cart)
    st.session_state.setdefault("cart", {}).update(guest_cart)


def current_user():
    if "user_id" not in st.session_state:
        _restore_login()
    user_id = st.session_state.get("user_id")
    user = auth.get_user(user_id) if user_id else None
    if user_id and user is None:
        st.session_state.pop("user_id", None)
    return user


def is_admin(user):
    return bool(user) and user["role"] == "admin"


def chosen_groups(user):
    """Nhóm món khách tự chọn "hay gọi" (lưu dạng chuỗi cách nhau dấu phẩy)."""
    return [g for g in (user.get("taste_groups") or "").split(",") if g in SELECTABLE_GROUPS]


def user_taste(user, counts=None):
    """(tỷ lệ nhóm món, nguồn): theo đơn hàng nếu đủ MIN_ORDER_ITEMS phần món, không thì chia đều các nhóm
    khách tự chọn; không có gì thì (None, None).
    Bỏ nước uống khi tính theo đơn: combo nào cũng có nước, còn review gần như không nhắc tới nước."""
    counts = orders.group_counts(user["user_id"]) if counts is None else counts
    groups = {g: q for g, q in counts["groups"].items() if g not in IGNORED_ORDER_GROUPS}
    n = sum(groups.values())
    if n >= MIN_ORDER_ITEMS:
        return {g: q / n for g, q in groups.items()}, SOURCE_ORDERS
    chosen = chosen_groups(user)
    if chosen:
        return {g: 1 / len(chosen) for g in chosen}, SOURCE_SELF
    return None, None


def user_segment(user, counts=None):
    """(tên cụm hoặc None, nguồn xếp cụm)."""
    shares, source = user_taste(user, counts)
    if shares is None:
        return None, None
    return predict_shares(load_model(), shares), source


def user_offer(user, segment, behavior=None):
    """(combo chính, ưu đãi giữ chân hoặc None) cho khách đã có nhóm."""
    b = behavior or orders.behavior(user["user_id"])
    return combos.pick_for(segment), retention_offer(b["output"], b["feedback"])


def cart():
    """Giỏ hàng của phiên. Lần đầu sau khi đăng nhập: nạp giỏ đã lưu của tài khoản và gộp thêm
    các món khách đã chọn lúc chưa đăng nhập."""
    user_id = st.session_state.get("user_id")
    if user_id and st.session_state.get("_cart_owner") != user_id:
        saved = auth.load_cart(user_id)
        merged = dict(saved)
        if st.session_state.get("_cart_owner") is None:
            for code, qty in st.session_state.get("cart", {}).items():
                merged[code] = min(merged.get(code, 0) + qty, orders.MAX_QTY)
        st.session_state["cart"] = merged
        st.session_state["_cart_owner"] = user_id
        st.session_state["_cart_saved"] = dict(saved)
    return st.session_state.setdefault("cart", {})


def _write_cart_cookie(items):
    """Ghi (hoặc xóa khi giỏ trống) cookie giỏ hàng của khách chưa đăng nhập."""
    value = urllib.parse.quote(json.dumps(items, separators=(",", ":"))) if items else ""
    age = auth.SESSION_DAYS * 86400 if items else 0
    st.html(f"""<script>
document.cookie = "{CART_COOKIE}={value}; path=/; max-age={age}; SameSite=Lax"
  + (location.protocol === "https:" ? "; Secure" : "");
</script>""", unsafe_allow_javascript=True)
    st.session_state["_cart_cookie_saved"] = dict(items)


def save_cart():
    """Lưu giỏ hàng nếu đã đổi: đã đăng nhập thì vào database, chưa đăng nhập thì vào cookie trình duyệt."""
    user_id = st.session_state.get("user_id")
    current = dict(st.session_state.get("cart", {}))
    if user_id:
        if st.session_state.get("_cart_owner") == user_id and current != st.session_state.get("_cart_saved"):
            auth.save_cart(user_id, current)
            st.session_state["_cart_saved"] = current
        if st.session_state.get("_cart_cookie_saved"):  # giỏ lúc chưa đăng nhập đã gộp vào tài khoản
            _write_cart_cookie({})
        return
    if st.session_state.get("_cookie_checked") and current != st.session_state.get("_cart_cookie_saved", {}):
        _write_cart_cookie(current)


def add_to_cart(code, label):
    """Nút Thêm vào giỏ (không cần đăng nhập)."""
    try:
        orders.cart_add(cart(), code)
        st.toast(f"Đã thêm \"{label}\" vào giỏ hàng.", icon=":material/shopping_cart:")
    except orders.OrderError as e:
        st.toast(str(e), icon=":material/error:")


def ask_confirm(message, action, *args, label="Đồng ý", rerun=True):
    """Hỏi lại trước thao tác xóa / hủy / bỏ: action(*args) chỉ chạy khi người dùng bấm đồng ý.
    Trong hàm on_click thì truyền rerun=False (Streamlit tự chạy lại sau callback)."""
    st.session_state["_confirm"] = dict(message=message, label=label, action=action, args=args)
    if rerun:
        st.rerun()


def confirm_dialog():
    c = st.session_state["_confirm"]

    @st.dialog("Xác nhận", dismissible=False)
    def show():
        st.markdown(c["message"])
        b1, b2 = st.columns(2)
        if b1.button(c["label"], type="primary", width="stretch", key="confirm_yes"):
            st.session_state.pop("_confirm", None)
            c["action"](*c["args"])
            st.rerun()
        if b2.button("Không", width="stretch", key="confirm_no"):
            st.session_state.pop("_confirm", None)
            st.rerun()

    show()


def needs_taste_prompt(user):
    """Hỏi món yêu thích khi khách chưa chọn, chưa đủ đơn để xếp cụm và chưa tick "Không nhắc lại"."""
    if user is None or is_admin(user) or user.get("taste_prompt_off") or chosen_groups(user):
        return False
    return user_taste(user)[0] is None


@st.dialog("Bạn thích món gì?", dismissible=False)
def taste_dialog():
    """Hộp chọn nhóm món yêu thích, hiện ngay sau khi đăng ký / đăng nhập."""
    user = current_user()
    st.markdown("Chọn vài nhóm món bạn hay gọi để FASTBITE gợi ý combo hợp khẩu vị. "
                "Bạn có thể đổi lại bất cứ lúc nào trong trang Tài khoản.")
    groups = st.pills("Nhóm món", SELECTABLE_GROUPS, selection_mode="multi", format_func=GROUP_LABEL.get,
                      key="taste_pick", label_visibility="collapsed")
    stop = st.checkbox("Không nhắc lại", key="taste_stop")
    c1, c2 = st.columns(2)
    if c1.button("Lưu", type="primary", width="stretch"):
        try:
            auth.save_taste_groups(user["user_id"], groups)
        except auth.AuthError as e:
            st.error(str(e))
            return
        st.session_state.pop("ask_taste", None)
        flash("success", "Đã lưu món yêu thích. Xem combo gợi ý ở mục Dành cho bạn.")
        st.rerun()
    if c2.button("Bỏ qua", width="stretch"):
        if stop:
            auth.turn_off_taste_prompt(user["user_id"])
        st.session_state.pop("ask_taste", None)
        st.rerun()


@st.dialog("Đánh giá đơn hàng", dismissible=False)
def rating_dialog(order_id):
    """Hộp đánh giá 1–5 sao cho cả đơn."""
    order = orders.get_order(order_id)
    st.markdown(f"Đơn **{orders.order_code(order_id)}** · {sum(i['quantity'] for i in order['items'])} món · "
                f"{order['total_amount']:,}₫".replace(",", "."))
    st.markdown("Bạn hài lòng với dịch vụ đặt món của FASTBITE như thế nào?")
    stars = st.feedback("stars", key=f"stars_{order_id}")
    comment = st.text_area("Góp ý (không bắt buộc)", max_chars=500, key=f"comment_{order_id}")
    c1, c2 = st.columns(2)
    if c1.button("Gửi đánh giá", type="primary", width="stretch"):
        if stars is None:
            st.error("Vui lòng chọn số sao.")
            return
        try:
            user = current_user()
            orders.rate_order(user["user_id"] if user else None, order_id, stars + 1, comment,
                              phone=st.session_state.get("rate_phone"))
            flash("success", "Cảm ơn bạn đã đánh giá!")
        except orders.OrderError as e:
            flash("error", str(e))
        st.session_state.pop("rate_order", None)
        st.rerun()
    if c2.button("Bỏ qua", width="stretch"):
        st.session_state.pop("rate_order", None)
        flash("info", "Bạn có thể đánh giá đơn này sau trong mục Đơn hàng của tôi (trang Tài khoản)."
              if current_user() else "Bạn có thể đánh giá đơn này sau ở trang Tra cứu đơn hàng.")
        st.rerun()


def require_login():
    """Chưa đăng nhập thì chuyển sang trang Đăng nhập."""
    user = current_user()
    if user is None:
        flash("warning", "Vui lòng đăng nhập để tiếp tục.")
        st.switch_page(PAGES["login"])
    return user


def require_admin():
    user = require_login()
    if not is_admin(user):
        flash("error", "Trang này chỉ dành cho quản trị viên.")
        st.switch_page(PAGES["home"])
    return user


def redirect_if_logged_in():
    """Trang đăng nhập / đăng ký: đã đăng nhập thì về trang chủ."""
    if current_user() is not None:
        st.switch_page(PAGES["home"])


def flash(kind, message):
    """Thông báo hiện ở lần chạy sau (dùng khi chuyển trang)."""
    st.session_state.setdefault("_flash", []).append((kind, message))


def show_flash():
    for kind, message in st.session_state.pop("_flash", []):
        getattr(st, kind)(message)


def logout():
    auth.delete_session(st.session_state.get("_session_token"))
    st.session_state.clear()
    st.session_state["_cookie_checked"] = True  # st.context.cookies vẫn còn cookie cũ
    st.session_state["_cookie"] = None
    flash("success", "Bạn đã đăng xuất.")
