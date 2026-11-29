"""Bước 3: tách món từ review (so khớp tên + tên gọi khác bằng rapidfuzz) và gán trọng số theo số sao."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import pandas as pd
from rapidfuzz import fuzz, process

from .textnorm import match_key, normalize_text

log = logging.getLogger(__name__)

# Món đứng ngay sau "hết" / "không có" / "không còn" (có dấu hoặc không dấu).
_OUT_OF_STOCK = re.compile(r"(?:hết|het|không có|khong co|không còn|khong con)\s*$")


@dataclass(frozen=True)
class Alias:
    item_id: str
    raw: str
    accented: str   # normalize_text(alias)
    stripped: str   # bỏ dấu


@dataclass(frozen=True)
class Match:
    item_id: str
    alias: str
    start: int
    end: int
    score: float
    method: str     # exact | fuzzy


def build_aliases(menu: pd.DataFrame) -> list[Alias]:
    out = []
    for r in menu.itertuples():
        for a in r.alias_list:
            acc = normalize_text(a)
            out.append(Alias(r.item_id, a, acc, match_key(acc)))
    # Alias dài trước: khi chồng lấn, "cơm gà rán" thắng "gà rán".
    return sorted(out, key=lambda a: len(a.accented), reverse=True)


def has_diacritics(text: str, min_ratio: float = 0.05) -> bool:
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 10:
        return any(ord(c) > 127 for c in letters)
    return sum(ord(c) > 127 for c in letters) / len(letters) >= min_ratio


_NUMBER_WORDS = {"mot": "1", "hai": "2", "ba": "3", "bon": "4", "nam": "5", "sau": "6", "bay": "7",
                 "tam": "8", "chin": "9", "muoi": "10"}


def _numbers(text: str) -> set[str]:
    """Số trong đoạn văn bản, dạng chữ số hoặc chữ ("ba người" -> {"3"})."""
    out = set()
    for tok in re.findall(r"\w+", match_key(text)):
        if tok.isdigit():
            out.add(tok)
        elif tok in _NUMBER_WORDS:
            out.add(_NUMBER_WORDS[tok])
    return out


def _on_word_boundaries(text: str, start: int, end: int) -> bool:
    """Đoạn khớp fuzzy phải là trọn từ: tránh "g giòn" cắt ra từ "vàng giòn"."""
    span = text[start:end]
    if not span.strip() or span[0].isspace() or span[-1].isspace():
        return False
    left_ok = start == 0 or not text[start - 1].isalnum()
    right_ok = end == len(text) or not text[end].isalnum()
    return left_ok and right_ok


def find_items(text_norm: str, aliases: list[Alias], *, fuzzy_threshold: float, min_fuzzy_len: int) -> list[Match]:
    """Trả về các món được nhắc (mỗi món một lần), đã xử lý chồng lấn giữa các alias."""
    if not text_norm:
        return []
    # Review có dấu: so khớp có dấu ("kèm" khác "kem", "trả" khác "trà").
    # Review viết không dấu: so khớp bỏ dấu, bỏ alias một từ quá ngắn vì dễ nhầm.
    accented = has_diacritics(text_norm)
    text = text_norm if accented else match_key(text_norm)

    candidates: list[Match] = []
    for a in aliases:
        pat = a.accented if accented else a.stripped
        if not accented and " " not in pat and len(pat) <= 4:
            continue
        hits = [m.span() for m in re.finditer(rf"(?<!\w){re.escape(pat)}(?!\w)", text)]
        if hits:
            candidates += [Match(a.item_id, a.raw, s, e, 100.0, "exact") for s, e in hits]
        elif len(pat) >= min_fuzzy_len and not any(ch.isdigit() for ch in pat):
            # Alias có chữ số ("combo 2 người") chỉ khớp chính xác: fuzzy coi "1" và "2" gần như nhau.
            al = fuzz.partial_ratio_alignment(pat, text, score_cutoff=fuzzy_threshold)
            if (al is not None and _on_word_boundaries(text, al.dest_start, al.dest_end)
                    and _numbers(text[al.dest_start:al.dest_end]) == _numbers(pat)):
                candidates.append(Match(a.item_id, a.raw, al.dest_start, al.dest_end, al.score, "fuzzy"))

    candidates.sort(key=lambda m: (m.end - m.start, m.score), reverse=True)
    taken: list[tuple[int, int]] = []
    best: dict[str, Match] = {}
    for m in candidates:
        if any(m.start < e and s < m.end for s, e in taken):
            continue
        taken.append((m.start, m.end))
        if m.item_id not in best or m.score > best[m.item_id].score:
            best[m.item_id] = m
    return sorted(best.values(), key=lambda m: m.start)


def match_recommended(raw: str | None, aliases: list[Alias], threshold: float) -> list[tuple[str, str, float]]:
    """'Bánh Tart Trứng, Gà Rán Cay' -> [(item_id, dish, score), ...]."""
    if not isinstance(raw, str) or not raw.strip():
        return []
    exact = {a.stripped: a.item_id for a in reversed(aliases)}
    long_aliases = [a for a in aliases if len(a.stripped) >= 5]  # alias ngắn ("gà") chỉ khớp chính xác
    keys = [a.stripped for a in long_aliases]
    out = {}
    for dish in raw.split(","):
        d = match_key(normalize_text(dish))
        if not d:
            continue
        if d in exact:
            hit = (d, 100.0, None)
            item_id = exact[d]
        else:
            hit = process.extractOne(d, keys, scorer=fuzz.WRatio, score_cutoff=threshold)
            item_id = long_aliases[hit[2]].item_id if hit else None
        if hit:
            if item_id not in out or hit[1] > out[item_id][2]:
                out[item_id] = (item_id, dish.strip(), hit[1])
    return list(out.values())


def star_weight(stars, weights: dict) -> int:
    if pd.isna(stars):
        return 0
    return int(weights.get(int(round(stars)), 0))


def extract_review_items(reviews: pd.DataFrame, menu: pd.DataFrame, ecfg: dict) -> pd.DataFrame:
    aliases = build_aliases(menu)
    weights = {int(k): v for k, v in ecfg["star_weights"].items()}
    rows = []
    for r in reviews.itertuples():
        found: dict[str, dict] = {}
        searched = r.text_norm if has_diacritics(r.text_norm) else match_key(r.text_norm)  # cùng chuỗi find_items dùng
        for m in find_items(r.text_norm, aliases, fuzzy_threshold=ecfg["fuzzy_threshold"],
                            min_fuzzy_len=ecfg["min_fuzzy_alias_len"]):
            found[m.item_id] = {"source": "text", "alias": m.alias, "matched_text": searched[m.start:m.end],
                                "score": m.score, "method": m.method,
                                "out_of_stock": bool(_OUT_OF_STOCK.search(searched[max(0, m.start - 12):m.start]))}
        for item_id, dish, score in match_recommended(getattr(r, "recommended_dishes", None), aliases,
                                                      ecfg["recommended_threshold"]):
            if item_id in found:
                found[item_id]["source"] = "both"
            else:
                found[item_id] = {"source": "recommended", "alias": dish, "matched_text": dish,
                                  "score": score, "method": "recommended", "out_of_stock": False}

        w = star_weight(r.stars, weights)
        for item_id, info in found.items():
            if info["source"] != "text":
                weight = max(w, ecfg["recommended_min_weight"])
            elif info["out_of_stock"]:
                weight = 0  # "hết kem": khách chê việc hết món, không phải chê món
            else:
                weight = w
            rows.append({"review_id": r.review_id, "reviewer_hash": r.reviewer_hash, "chain": r.chain,
                         "place_id": r.place_id, "published_at": r.published_at, "stars": r.stars,
                         "item_id": item_id, **info, "weight": weight})
    cols = ["review_id", "reviewer_hash", "chain", "place_id", "published_at", "stars", "item_id",
            "source", "alias", "matched_text", "score", "method", "out_of_stock", "weight"]
    return pd.DataFrame(rows, columns=cols)


def extraction_stats(reviews: pd.DataFrame, items: pd.DataFrame) -> dict:
    n = len(reviews)
    with_item = items["review_id"].nunique()
    return {
        "reviews": n,
        "reviews_with_item": int(with_item),
        "coverage": round(with_item / n, 3) if n else 0.0,
        "mentions": len(items),
        "by_source": items["source"].value_counts().to_dict(),
        "by_method": items["method"].value_counts().to_dict(),
        "top_items": items["item_id"].value_counts().head(10).to_dict(),
    }


def make_eval_sample(reviews: pd.DataFrame, items: pd.DataFrame, n: int, seed: int = 42) -> pd.DataFrame:
    """File để kiểm tra tay: điền cột true_items (item_id cách nhau bởi '|', hoặc 'none' nếu review
    không nhắc món nào), rồi chạy 'extract-eval'. Dòng để trống true_items bị bỏ qua khi chấm."""
    sample = reviews.sample(min(n, len(reviews)), random_state=seed)
    pred = items.groupby("review_id")["item_id"].apply(lambda s: "|".join(sorted(s)))
    out = sample[["review_id", "stars", "text_vi", "recommended_dishes"]].copy()
    out["predicted_items"] = out["review_id"].map(pred).fillna("")
    out["true_items"] = ""
    return out.reset_index(drop=True)


def score_eval(labeled: pd.DataFrame) -> dict:
    """Precision/recall ở mức (review, món) trên file đã gán nhãn tay."""
    tp = fp = fn = 0
    labeled = labeled[labeled["true_items"].notna()]
    for r in labeled.itertuples():
        pred = set(filter(None, r.predicted_items.split("|"))) if isinstance(r.predicted_items, str) else set()
        true = set(filter(None, str(r.true_items).split("|"))) - {"none"}
        tp += len(pred & true)
        fp += len(pred - true)
        fn += len(true - pred)
    p = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    return {"reviews": len(labeled), "tp": tp, "fp": fp, "fn": fn, "precision": round(p, 3),
            "recall": round(rc, 3), "f1": round(2 * p * rc / (p + rc), 3) if p + rc else 0.0}
