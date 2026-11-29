"""Bước 4: vector khẩu vị khách + feature hành vi, chuẩn hóa StandardScaler.

Hàm `customer_features` là pipeline dùng chung cho huấn luyện và cho web (concept mục 4: phải giống hệt).
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from .menu import TagSpace
from .textnorm import match_key

BEHAVIOR_COLUMNS = [
    "n_reviews", "n_items", "avg_stars", "avg_price_vnd", "combo_ratio",
    "avg_rating_food", "avg_rating_service", "avg_rating_atmosphere",
    "share_dine_in", "share_takeout", "share_delivery", "avg_group_size",
]


def _service_kind(value) -> str | None:
    k = match_key(value) if isinstance(value, str) else ""
    if not k:
        return None
    if "tai cho" in k or "dine" in k:
        return "dine_in"
    if "giao" in k or "deliver" in k:
        return "delivery"
    if "mang di" in k or "take" in k:
        return "takeout"
    return None


def _group_size(value) -> float:
    m = re.search(r"\d+", value) if isinstance(value, str) else None
    return float(m.group()) if m else np.nan


def _price_mid(lo, hi) -> float:
    if pd.notna(lo) and pd.notna(hi):
        return (lo + hi) / 2
    return lo if pd.notna(lo) else hi


def taste_vectors(review_items: pd.DataFrame, space: TagSpace) -> pd.DataFrame:
    """vector khách = Σ(trọng số × vector món) / Σ|trọng số|, gộp theo (khách, món) trước."""
    agg = review_items.groupby(["reviewer_hash", "item_id"], as_index=False)["weight"].sum()
    idx = {iid: i for i, iid in enumerate(space.item_ids)}
    agg = agg[agg["item_id"].isin(idx)]
    rows = {}
    for reviewer, g in agg.groupby("reviewer_hash"):
        w = g["weight"].to_numpy(float)
        m = space.item_matrix[[idx[i] for i in g["item_id"]]]
        denom = np.abs(w).sum()
        rows[reviewer] = (w[:, None] * m).sum(axis=0) / denom if denom else np.zeros(len(space.tag_names))
    cols = [f"taste__{t}" for t in space.tag_names]
    out = pd.DataFrame.from_dict(rows, orient="index", columns=cols)
    out.index.name = "reviewer_hash"
    return out


def behavior_features(reviews: pd.DataFrame, review_items: pd.DataFrame, menu: pd.DataFrame) -> pd.DataFrame:
    r = reviews.assign(
        price_mid=[_price_mid(a, b) for a, b in zip(reviews["price_min_vnd"], reviews["price_max_vnd"])],
        service_kind=reviews["service_type"].map(_service_kind),
        group_n=reviews.get("group_size", pd.Series(index=reviews.index, dtype=object)).map(_group_size),
    )
    g = r.groupby("reviewer_hash")
    out = pd.DataFrame({
        "n_reviews": g.size(),
        "avg_stars": g["stars"].mean(),
        "avg_price_vnd": g["price_mid"].mean(),
        "avg_rating_food": g["rating_food"].mean(),
        "avg_rating_service": g["rating_service"].mean(),
        "avg_rating_atmosphere": g["rating_atmosphere"].mean(),
        "avg_group_size": g["group_n"].mean(),
    })
    known = r[r["service_kind"].notna()]
    shares = pd.crosstab(known["reviewer_hash"], known["service_kind"], normalize="index")
    for kind in ("dine_in", "takeout", "delivery"):
        out[f"share_{kind}"] = shares[kind] if kind in shares else np.nan

    combo = menu.set_index("item_id")["is_combo"]
    distinct = review_items.drop_duplicates(["reviewer_hash", "item_id"])
    out["n_items"] = distinct.groupby("reviewer_hash").size()
    out["combo_ratio"] = distinct.assign(c=distinct["item_id"].map(combo).astype(float)).groupby("reviewer_hash")["c"].mean()
    out["n_items"] = out["n_items"].fillna(0).astype(int)
    out.index.name = "reviewer_hash"
    return out[BEHAVIOR_COLUMNS]


def customer_features(reviews: pd.DataFrame, review_items: pd.DataFrame, menu: pd.DataFrame,
                      space: TagSpace) -> pd.DataFrame:
    """Một dòng mỗi khách có ít nhất 1 món được nhắc."""
    reviews = reviews[reviews["reviewer_hash"].notna()]
    review_items = review_items[review_items["reviewer_hash"].notna()]
    taste = taste_vectors(review_items, space)
    behavior = behavior_features(reviews, review_items, menu)
    return taste.join(behavior, how="left")


class CustomerScaler:
    """Điền giá trị thiếu bằng trung vị tập huấn luyện rồi StandardScaler. Lưu bằng joblib cùng model."""

    def __init__(self):
        self.columns: list[str] = []
        self.fill_values: dict[str, float] = {}
        self.scaler = StandardScaler()

    def fit(self, X: pd.DataFrame) -> "CustomerScaler":
        self.columns = list(X.columns)
        self.fill_values = {c: (float(v) if pd.notna(v) else 0.0) for c, v in X.median().items()}
        self.scaler.fit(self._fill(X))
        return self

    def _fill(self, X: pd.DataFrame) -> np.ndarray:
        return X[self.columns].fillna(self.fill_values).fillna(0.0).to_numpy(float)

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame(self.scaler.transform(self._fill(X)), index=X.index, columns=self.columns)
