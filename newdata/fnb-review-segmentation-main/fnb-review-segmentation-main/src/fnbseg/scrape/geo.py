"""Chọn cụm chi nhánh gần nhau để tăng số khách review ở nhiều chi nhánh.

Nếu mỗi chi nhánh chỉ cào một phần f số review, xác suất bắt được cả hai review của một khách
đi hai chi nhánh chỉ ~f². Vì vậy với ngân sách cố định, cào TOÀN BỘ review của một cụm chi nhánh
gần nhau cho nhiều khách trùng hơn là cào nông nhiều chi nhánh rải rác.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

EARTH_KM = 6371.0


def distance_matrix_km(lat: np.ndarray, lng: np.ndarray) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lng)
    a = np.sin((la[:, None] - la) / 2) ** 2 + np.cos(la[:, None]) * np.cos(la) * np.sin((lo[:, None] - lo) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))


def _take_until_budget(order, cost: np.ndarray, budget: float) -> list[int]:
    taken, total = [], 0.0
    for j in order:
        if total + cost[j] > budget:
            break
        taken.append(j)
        total += cost[j]
    return taken


def select_cluster(branches: pd.DataFrame, budget_reviews: float, *, max_reviews: int | None = None,
                   center: tuple[float, float] | None = None) -> pd.DataFrame:
    """Trả về các chi nhánh gần tâm nhất (sắp theo khoảng cách) cho tới khi hết ngân sách review.

    center=None: thử từng chi nhánh làm tâm, chọn tâm lấy được nhiều chi nhánh nhất; hòa thì chọn bán kính nhỏ hơn.
    Thêm cột distance_km và est_reviews.
    """
    b = branches.dropna(subset=["lat", "lng"]).reset_index(drop=True)
    if b.empty:
        return b.assign(distance_km=[], est_reviews=[])
    est = b["reviews_count"].fillna(0).to_numpy(float)
    if max_reviews:
        est = np.minimum(est, max_reviews)

    if center is not None:
        dist = distance_matrix_km(np.r_[center[0], b["lat"]], np.r_[center[1], b["lng"]])[0, 1:]
    else:
        d = distance_matrix_km(b["lat"].to_numpy(), b["lng"].to_numpy())
        best = None
        for i in range(len(b)):
            taken = _take_until_budget(np.argsort(d[i]), est, budget_reviews)
            radius = d[i, taken[-1]] if taken else np.inf
            key = (len(taken), -radius)
            if best is None or key > best[0]:
                best = (key, i)
        dist = d[best[1]]

    taken = _take_until_budget(np.argsort(dist), est, budget_reviews)
    return b.loc[taken].assign(distance_km=dist[taken].round(2), est_reviews=est[taken].astype(int))
