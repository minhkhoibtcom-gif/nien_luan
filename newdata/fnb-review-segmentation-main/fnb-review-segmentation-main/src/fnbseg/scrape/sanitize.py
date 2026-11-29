"""Biến item thô từ Apify thành bản ghi đã ẩn danh.

Chỉ hàm này được chạm vào dữ liệu thô. Tên, ảnh đại diện, link hồ sơ, link review và ảnh
review KHÔNG bao giờ được ghi xuống đĩa; reviewer ID được băm HMAC ngay tại đây.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from typing import Any

from ..textnorm import match_key

# Các khóa trong reviewContext / reviewDetailedRating đổi theo ngôn ngữ giao diện Google.
# So khớp trên khóa đã bỏ dấu + viết thường; thứ tự quan trọng (khóa cụ thể đặt trước).
_CONTEXT_KEYS: list[tuple[str, tuple[str, ...]]] = [
    # Khóa tiếng Việt thực tế (kiểm tra 2026-11-29): "Loại đơn đặt món", "Loại hình bữa ăn",
    # "Quy mô nhóm", "Đã đến vào", "Giá mỗi người".
    ("price_per_person", ("price per person", "gia moi nguoi", "gia cho moi nguoi", "chi phi moi nguoi")),
    ("meal_type", ("loai hinh bua an", "meal type", "loai bua an", "bua an")),
    ("service_type", ("loai don dat mon", "service", "visit type", "dich vu", "hinh thuc")),
    ("group_size", ("quy mo nhom", "group size")),
    ("visit_day", ("da den vao", "visited on")),
    ("recommended_dishes", ("nhung mon an de xuat", "mon an de xuat", "recommended dishes")),
]
_RATING_KEYS: list[tuple[str, tuple[str, ...]]] = [
    ("rating_food", ("food", "do an", "mon an", "thuc an")),
    ("rating_service", ("service", "dich vu", "phuc vu")),
    ("rating_atmosphere", ("atmosphere", "khong khi", "bau khong khi")),
]

# "N" là cách Google viết tắt "nghìn": "100-200 N ₫".
_NUMBER_WITH_SUFFIX = re.compile(r"(\d[\d.,]*)\s*(k|n|nghin|ngan|tr|trieu)?\b")


class MissingSaltError(RuntimeError):
    pass


def get_salt() -> bytes:
    salt = os.environ.get("REVIEWER_HASH_SALT", "").strip()
    if not salt:
        raise MissingSaltError(
            "Thiếu REVIEWER_HASH_SALT trong .env. Không cào khi chưa có salt cố định, "
            "vì không thể băm reviewer ID nhất quán."
        )
    return salt.encode("utf-8")


def hash_reviewer(reviewer_id: str | None, salt: bytes) -> str | None:
    if not reviewer_id:
        return None
    return hmac.new(salt, str(reviewer_id).encode("utf-8"), hashlib.sha256).hexdigest()[:20]


def _map_keys(d: dict[str, Any] | None, table: list[tuple[str, tuple[str, ...]]]):
    mapped: dict[str, Any] = {}
    extra: dict[str, Any] = {}
    for raw_key, value in (d or {}).items():
        k = match_key(raw_key)
        for canonical, aliases in table:
            if canonical not in mapped and any(k == a or k.startswith(a) for a in aliases):
                mapped[canonical] = value
                break
        else:
            extra[raw_key] = value
    return mapped, extra


def _to_vnd(num: str, suffix: str | None) -> int | None:
    digits = re.sub(r"[.,]", "", num)
    if not digits:
        return None
    value = int(digits)
    if suffix in ("k", "n", "nghin", "ngan"):
        value *= 1_000
    elif suffix in ("tr", "trieu"):
        value *= 1_000_000
    return value


def parse_price_range(raw: str | None) -> tuple[int | None, int | None]:
    """'₫1–100,000' -> (1, 100000); '100.000-200.000 ₫' -> (100000, 200000); '₫500,000+' -> (500000, None)."""
    if not raw:
        return None, None
    key = match_key(raw)
    tokens = _NUMBER_WITH_SUFFIX.findall(key)
    # "200-300k": hậu tố cuối áp dụng cho cả các số không có hậu tố riêng.
    last_suffix = next((s for _, s in reversed(tokens) if s), None)
    values = [_to_vnd(n, s or last_suffix) for n, s in tokens]
    values = [v for v in values if v is not None]
    if not values:
        return None, None
    if len(values) == 1:
        return (values[0], None) if "+" in raw or "tren" in key else (None, values[0])
    return min(values[:2]), max(values[:2])


def _num(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def sanitize_review(item: dict[str, Any], *, chain: str, salt: bytes, run_id: str, scraped_at: str) -> dict[str, Any]:
    context, context_extra = _map_keys(item.get("reviewContext"), _CONTEXT_KEYS)
    ratings, rating_extra = _map_keys(item.get("reviewDetailedRating"), _RATING_KEYS)
    price_raw = context.get("price_per_person")
    price_min, price_max = parse_price_range(price_raw)

    return {
        "review_id": item.get("reviewId"),
        "reviewer_hash": hash_reviewer(item.get("reviewerId"), salt),
        "reviewer_review_count": item.get("reviewerNumberOfReviews"),
        "is_local_guide": item.get("isLocalGuide"),
        "chain": chain,
        "place_id": item.get("placeId"),
        "branch_name": item.get("title"),
        "stars": _num(item.get("stars")),
        "text": item.get("text"),
        "text_translated": item.get("textTranslated"),
        "original_language": item.get("originalLanguage"),
        "published_at": item.get("publishedAtDate"),
        "visited_in": item.get("visitedIn"),
        "likes_count": item.get("likesCount"),
        "meal_type": context.get("meal_type"),
        "service_type": context.get("service_type"),
        "group_size": context.get("group_size"),
        "visit_day": context.get("visit_day"),
        "recommended_dishes": context.get("recommended_dishes"),  # món khách tự gợi ý, rất có ích cho bước tách món
        "price_per_person_raw": price_raw,
        "price_min_vnd": price_min,
        "price_max_vnd": price_max,
        "rating_food": _num(ratings.get("rating_food")),
        "rating_service": _num(ratings.get("rating_service")),
        "rating_atmosphere": _num(ratings.get("rating_atmosphere")),
        "context_extra": json.dumps(context_extra | rating_extra, ensure_ascii=False) if (context_extra or rating_extra) else None,
        "has_owner_response": bool(item.get("responseFromOwnerText")),
        "n_images": len(item.get("reviewImageUrls") or []),
        "review_origin": item.get("reviewOrigin"),
        "run_id": run_id,
        "scraped_at": scraped_at,
    }
