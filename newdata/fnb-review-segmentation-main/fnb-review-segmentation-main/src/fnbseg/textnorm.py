"""Chuẩn hóa văn bản tiếng Việt."""
from __future__ import annotations

import re
import unicodedata

_TONES = "̣̀́̃̉"  # huyền, sắc, ngã, hỏi, nặng (dạng tổ hợp)

# Dấu đặt kiểu mới (hoà, khoẻ, thuý) -> kiểu cũ (hòa, khỏe, thúy), chỉ khi oa/oe/uy đứng cuối âm tiết.
# Bỏ qua "qu" + y (quý) vì "u" thuộc phụ âm đầu.
_TONE_PLACEMENT = re.compile(rf"(?<![qQ])([oOuU])([aAeEyY])([{_TONES}])(?![^\W\d_])")

_URL = re.compile(r"https?://\S+|www\.\S+")
_REPEAT = re.compile(r"([^\W\d_])\1{2,}")  # "ngonnnn" -> "ngonn"
_NON_TEXT = re.compile(r"[^\w\s.,!?%/\-]")
_SPACES = re.compile(r"\s+")


def normalize_tone_placement(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", _TONE_PLACEMENT.sub(r"\1\3\2", nfd))


def strip_accents(text: str) -> str:
    """Bỏ dấu, dùng để so khớp tên/địa chỉ (không dùng cho văn bản review)."""
    nfd = unicodedata.normalize("NFD", text)
    out = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return out.replace("đ", "d").replace("Đ", "D")


def normalize_text(text: str | None) -> str:
    """Viết thường, chuẩn hóa Unicode + vị trí dấu, bỏ URL/emoji/ký tự thừa."""
    if not isinstance(text, str) or not text:
        return ""
    t = unicodedata.normalize("NFC", text).lower()
    t = normalize_tone_placement(t)
    t = _URL.sub(" ", t)
    t = _NON_TEXT.sub(" ", t)
    t = _REPEAT.sub(r"\1\1", t)
    return _SPACES.sub(" ", t).strip()


def match_key(text: str | None) -> str:
    """Khóa so khớp: bỏ dấu, viết thường, gộp khoảng trắng."""
    if not isinstance(text, str) or not text:
        return ""
    return _SPACES.sub(" ", strip_accents(unicodedata.normalize("NFC", text)).lower()).strip()
