"""Tài khoản: đăng ký, đăng nhập, hồ sơ, phiên đăng nhập.

- Mật khẩu băm bằng scrypt; sai MAX_ATTEMPTS lần liên tiếp thì khóa LOCK_MINUTES phút.
- Phiên đăng nhập: mã ngẫu nhiên trong cookie, database chỉ lưu bản băm.
"""
import hashlib
import json
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta

from back_end import db
from k_mean.model import SELECTABLE_GROUPS

MAX_ATTEMPTS = 5
LOCK_MINUTES = 15
PASSWORD_MIN, PASSWORD_MAX = 8, 72
SESSION_DAYS = 7

CONTACT_FIELDS = ["name", "phone", "address_line", "address_commune", "address_province"]
SURVEY_FIELDS = ["taste_groups"]

class AuthError(Exception):
    """Lỗi hiển thị được cho người dùng."""


connect = db.connect
_connect = db.connect


def _now():
    return db.now()


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        _, salt, digest = stored.split("$")
        check = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1)
        return hmac.compare_digest(check.hex(), digest)
    except (ValueError, TypeError):
        return False


def validate_password(password, confirm):
    if not PASSWORD_MIN <= len(password.encode()) <= PASSWORD_MAX:
        raise AuthError(f"Mật khẩu phải từ {PASSWORD_MIN} đến {PASSWORD_MAX} ký tự.")
    if password != confirm:
        raise AuthError("Mật khẩu nhập lại không khớp.")


def _clean_phone(phone):
    phone = (phone or "").strip()
    if phone and not re.fullmatch(r"0\d{9}", phone):
        raise AuthError("Số điện thoại phải gồm 10 chữ số và bắt đầu bằng 0.")
    return phone or None


def register(name, email, password, confirm, phone=""):
    """Tạo tài khoản khách hàng, trả về user_id."""
    name, email = name.strip(), email.strip().lower()
    if not name:
        raise AuthError("Vui lòng nhập họ tên.")
    if len(name) > 100:
        raise AuthError("Họ tên tối đa 100 ký tự.")
    if len(email) > 100 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise AuthError("Email không hợp lệ.")
    phone = _clean_phone(phone)
    validate_password(password, confirm)
    with _connect() as conn:
        try:
            row = conn.execute(
                "INSERT INTO users (name, email, phone, password_hash, created_at) VALUES (?, ?, ?, ?, ?)"
                " RETURNING user_id",
                (name, email, phone, hash_password(password), _now().isoformat(" "))).fetchone()
        except db.IntegrityError:
            raise AuthError("Email này đã được đăng ký!") from None
        return row[0]


def login(email, password):
    """Trả về user_id nếu đúng; sai thì tăng bộ đếm và khóa tạm khi quá số lần."""
    email = email.strip().lower()
    with _connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        now = _now()
        if user and user["locked_until"] and datetime.fromisoformat(user["locked_until"]) > now:
            remain = -(-(datetime.fromisoformat(user["locked_until"]) - now).seconds // 60)
            raise AuthError(f"Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau {remain} phút.")
        if user and verify_password(password, user["password_hash"]):
            conn.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE user_id = ?",
                         (user["user_id"],))
            return user["user_id"]
        if user:
            attempts = user["failed_attempts"] + 1
            if attempts >= MAX_ATTEMPTS:
                conn.execute("UPDATE users SET failed_attempts = 0, locked_until = ? WHERE user_id = ?",
                             ((now + timedelta(minutes=LOCK_MINUTES)).isoformat(" "), user["user_id"]))
            else:
                conn.execute("UPDATE users SET failed_attempts = ? WHERE user_id = ?",
                             (attempts, user["user_id"]))
    raise AuthError("Email hoặc mật khẩu không chính xác!")


def load_cart(user_id):
    """Giỏ hàng đã lưu của khách: {mã: số lượng} (rỗng nếu chưa có hoặc dữ liệu hỏng)."""
    with _connect() as conn:
        row = conn.execute("SELECT cart FROM users WHERE user_id = ?", (user_id,)).fetchone()
    try:
        data = json.loads(row["cart"]) if row and row["cart"] else {}
        return {str(k): int(v) for k, v in data.items() if int(v) > 0}
    except (ValueError, TypeError, AttributeError):
        return {}


def save_cart(user_id, cart):
    with _connect() as conn:
        conn.execute("UPDATE users SET cart = ? WHERE user_id = ?",
                     (json.dumps(cart, ensure_ascii=False) if cart else None, user_id))


def get_user(user_id):
    with _connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def all_customers():
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM users WHERE role = 'user' ORDER BY user_id").fetchall()
    return [dict(r) for r in rows]


def update_profile(user_id, values):
    """Lưu hồ sơ; ô bỏ trống lưu NULL, chỉ họ tên là bắt buộc."""
    data = {k: values.get(k) for k in CONTACT_FIELDS + SURVEY_FIELDS}
    for k in CONTACT_FIELDS:
        data[k] = (data[k] or "").strip() or None
    if not data["name"]:
        raise AuthError("Họ tên không được để trống.")
    if len(data["name"]) > 100:
        raise AuthError("Họ tên tối đa 100 ký tự.")
    data["phone"] = _clean_phone(data["phone"])
    for k in ("address_line", "address_commune", "address_province"):
        if data[k] and len(data[k]) > 255:
            raise AuthError("Địa chỉ quá dài.")
    groups = data["taste_groups"]
    if isinstance(groups, (list, tuple)):
        groups = ",".join(g for g in groups if g in SELECTABLE_GROUPS)
    data["taste_groups"] = groups or None
    data["profile_updated_at"] = _now().isoformat(" ")
    sets = ", ".join(f"{k} = ?" for k in data)
    with _connect() as conn:
        conn.execute(f"UPDATE users SET {sets} WHERE user_id = ?", (*data.values(), user_id))


def save_taste_groups(user_id, groups):
    """Lưu nhóm món yêu thích chọn ở hộp hỏi sau khi đăng nhập."""
    value = ",".join(g for g in groups if g in SELECTABLE_GROUPS)
    if not value:
        raise AuthError("Vui lòng chọn ít nhất một nhóm món.")
    with _connect() as conn:
        conn.execute("UPDATE users SET taste_groups = ?, profile_updated_at = ? WHERE user_id = ?",
                     (value, _now().isoformat(" "), user_id))


def turn_off_taste_prompt(user_id):
    with _connect() as conn:
        conn.execute("UPDATE users SET taste_prompt_off = TRUE WHERE user_id = ?", (user_id,))


def change_password(user_id, old, new, confirm):
    user = get_user(user_id)
    if not user or not verify_password(old, user["password_hash"]):
        raise AuthError("Mật khẩu hiện tại không đúng.")
    validate_password(new, confirm)
    with _connect() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE user_id = ?", (hash_password(new), user_id))


def ensure_admin(email, password, name="Quản trị viên"):
    """Tạo tài khoản admin lần đầu chạy app (nếu chưa có admin nào)."""
    with _connect() as conn:
        if conn.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone():
            return
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'admin', ?)"
            " ON CONFLICT DO NOTHING",
            (name, email.strip().lower(), hash_password(password), _now().isoformat(" ")))


# ---------- Phiên đăng nhập ----------

def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id):
    """Tạo mã phiên mới, trả về mã gốc để ghi vào cookie."""
    token = secrets.token_urlsafe(32)
    now = _now()
    with _connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(" "),))
        conn.execute("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                     (_token_hash(token), user_id, now.isoformat(" "),
                      (now + timedelta(days=SESSION_DAYS)).isoformat(" ")))
    return token


def session_user(token):
    """user_id của mã phiên còn hạn, không có thì None."""
    if not isinstance(token, str) or not token or len(token) > 100:
        return None
    with _connect() as conn:
        row = conn.execute("SELECT user_id FROM sessions WHERE token_hash = ? AND expires_at >= ?",
                           (_token_hash(token), _now().isoformat(" "))).fetchone()
    return row[0] if row else None


def delete_session(token):
    if token:
        with _connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
