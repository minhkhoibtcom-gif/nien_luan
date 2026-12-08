"""Phần dùng chung giữa các trang: mô hình, thực đơn, người đang đăng nhập, nhãn tiếng Việt, thông báo."""
import streamlit as st

from back_end import auth
from back_end import combos
from back_end import orders
from back_end.menu import load_menu, retention_offer
from k_mean.model import SELECTABLE_GROUPS, predict_shares, trained

# Trang của app (app.py gán khi khởi tạo st.navigation) để các trang gọi st.page_link / st.switch_page
PAGES = {}

MIN_ORDER_ITEMS = 2  # từ 2 phần món đã đặt thì xếp cụm theo đơn hàng, ít hơn thì theo nhóm món khách tự chọn
SOURCE_ORDERS, SOURCE_SELF = "đơn hàng", "tự chọn"
IGNORED_ORDER_GROUPS = {"nuoc"}


@st.cache_resource(show_spinner=False)
def _train_model():
    return trained()


# Vòng tròn xoay giữa màn hình (không kèm chữ) trong lúc huấn luyện mô hình lần đầu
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
    except Exception:  # chưa có file secrets.toml
        cfg = {}
    auth.ensure_admin(cfg.get("email", "admin@.com"), cfg.get("password", "Admin@123"))


SESSION_COOKIE = "fb_session"


def login_user(user_id):
    """Đăng nhập trong phiên Streamlit hiện tại và hẹn ghi cookie để F5 / mở lại trình duyệt vẫn đăng nhập."""
    st.session_state["user_id"] = user_id
    token = auth.create_session(user_id)
    st.session_state["_session_token"] = token
    st.session_state["_cookie"] = token


def sync_cookie():
    """Ghi hoặc xóa cookie phiên trong trình duyệt (Streamlit chỉ đọc được cookie nên ghi bằng JavaScript).
    Gọi ở mỗi lần chạy app; chỉ vẽ khi có việc cần làm (sau đăng nhập / đăng xuất)."""
    if "_cookie" not in st.session_state:
        return
    token = st.session_state.pop("_cookie")
    age = auth.SESSION_DAYS * 86400 if token else 0
    st.html(f"""<script>
document.cookie = "{SESSION_COOKIE}={token or ''}; path=/; max-age={age}; SameSite=Lax"
  + (location.protocol === "https:" ? "; Secure" : "");
</script>""", unsafe_allow_javascript=True)


def _restore_login():
    """Phiên Streamlit mới (F5, mở tab mới): đăng nhập lại từ cookie nếu mã phiên còn hạn. Chỉ thử một lần mỗi phiên."""
    if st.session_state.get("_cookie_checked"):
        return
    st.session_state["_cookie_checked"] = True
    token = st.context.cookies.get(SESSION_COOKIE)
    user_id = auth.session_user(token)
    if user_id:
        st.session_state["user_id"] = user_id
        st.session_state["_session_token"] = token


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
    """(tỷ lệ nhóm món, nguồn) của khách: từ MIN_ORDER_ITEMS phần món đã đặt thì tính theo đơn hàng, không thì
    chia đều các nhóm khách tự chọn; không có gì thì (None, None).
    Khi tính theo đơn hàng, bỏ nhóm nước uống: đơn nào cũng có nước cho từng người (nhất là combo), trong khi khách
    trong dữ liệu review gần như không nhắc tới nước, nên giữ lại sẽ làm lệch tỷ lệ.
    counts: kết quả orders.group_counts đã tính sẵn (trang quản trị), để khỏi truy vấn lại."""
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
    """(tên cụm hoặc None, nguồn xếp cụm: "đơn hàng" / "tự chọn" / None).
    Số món mỗi lần gọi lấy trung vị của dữ liệu (combo tách thành nhiều món nên số món trong đơn không so được
    với số món khách nhắc trong review)."""
    shares, source = user_taste(user, counts)
    if shares is None:
        return None, None
    return predict_shares(load_model(), shares, None, user.get("channel")), source


def user_offer(user, segment, behavior=None):
    """(combo chính, ưu đãi riêng hoặc None) cho khách đã có nhóm; ưu đãi theo việc còn đặt món trong 30 ngày
    và mức hài lòng."""
    b = behavior or orders.behavior(user["user_id"])
    return combos.pick_for(segment), retention_offer(b["output"], b["feedback"])


def cart():
    """Giỏ hàng của phiên. Khách đã đăng nhập: lần đầu trong phiên nạp giỏ đã lưu trong database (nên tải lại trang
    hay đăng nhập máy khác vẫn còn); mọi thay đổi được ghi lại bởi save_cart() ở cuối mỗi lần chạy (app.py)."""
    user_id = st.session_state.get("user_id")
    if user_id and st.session_state.get("_cart_owner") != user_id:
        saved = auth.load_cart(user_id)
        st.session_state["cart"] = saved
        st.session_state["_cart_owner"] = user_id
        st.session_state["_cart_saved"] = dict(saved)
    return st.session_state.setdefault("cart", {})


def save_cart():
    """Ghi giỏ hàng vào database nếu khác lần lưu trước (chỉ khi đã đăng nhập)."""
    user_id = st.session_state.get("user_id")
    if not user_id or st.session_state.get("_cart_owner") != user_id:
        return
    current = dict(st.session_state.get("cart", {}))
    if current != st.session_state.get("_cart_saved"):
        auth.save_cart(user_id, current)
        st.session_state["_cart_saved"] = current


def add_to_cart(code, label):
    """Nút Thêm vào giỏ: chưa đăng nhập thì chuyển sang trang đăng nhập (như web)."""
    if current_user() is None:
        flash("warning", "Vui lòng đăng nhập để thêm món vào giỏ hàng.")
        st.switch_page(PAGES["login"])
    try:
        orders.cart_add(cart(), code)
        st.toast(f"Đã thêm \"{label}\" vào giỏ hàng.", icon=":material/shopping_cart:")
    except orders.OrderError as e:
        st.toast(str(e), icon=":material/error:")


@st.dialog("Đánh giá đơn hàng", dismissible=False)
def rating_dialog(order_id):
    """Box đánh giá 1-5 sao cho cả đơn; hiện ngay sau khi đặt hàng hoặc khi bấm Đánh giá trong Đơn hàng của tôi."""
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
            orders.rate_order(current_user()["user_id"], order_id, stars + 1, comment)  # chỉ đánh giá đơn của mình
            flash("success", "Cảm ơn bạn đã đánh giá!")
        except orders.OrderError as e:
            flash("error", str(e))
        st.session_state.pop("rate_order", None)
        st.rerun()
    if c2.button("Bỏ qua", width="stretch"):
        st.session_state.pop("rate_order", None)
        flash("info", "Bạn có thể đánh giá đơn này sau trong mục Đơn hàng của tôi (trang Tài khoản).")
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
    """Trang đăng nhập / đăng ký: đã đăng nhập thì về trang chủ (như web)."""
    if current_user() is not None:
        st.switch_page(PAGES["home"])


def flash(kind, message):
    """Thông báo hiện ở lần chạy sau (giống flash của web), dùng khi chuyển trang."""
    st.session_state.setdefault("_flash", []).append((kind, message))


def show_flash():
    for kind, message in st.session_state.pop("_flash", []):
        getattr(st, kind)(message)


def logout():
    auth.delete_session(st.session_state.get("_session_token"))
    st.session_state.clear()
    st.session_state["_cookie_checked"] = True  # cookie cũ vẫn còn trong st.context.cookies của phiên này
    st.session_state["_cookie"] = None          # xóa cookie ở lần chạy sau
    flash("success", "Bạn đã đăng xuất.")
