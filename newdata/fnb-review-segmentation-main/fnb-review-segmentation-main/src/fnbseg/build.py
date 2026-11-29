"""Chạy bước 2 -> 4 trên data/processed/reviews_clean.parquet và lưu kết quả.

data/features/{chain}/item_vectors.parquet|csv  vector món (bước 2); mô tả 4 file: docs/features_csv.md
data/features/{chain}/review_items.parquet|csv  món tách từ review + trọng số (bước 3)
data/features/{chain}/customers.parquet|csv     feature thô của khách, cột is_train (bước 4), xem docs/customers_csv.md
data/features/{chain}/customers_scaled.parquet|csv  sau StandardScaler (đầu vào cho phân cụm)
data/eval/{chain}_extraction_sample.csv         mẫu để kiểm tra tay bước 3
data/models/{chain}_features.joblib             TagSpace + scaler + cấu hình, dùng lại khi phục vụ web
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd

from .customers import CustomerScaler, customer_features
from .extract import extract_review_items, extraction_stats, make_eval_sample
from .menu import build_tag_space, load_menu

log = logging.getLogger(__name__)


def _save(df: pd.DataFrame, stem: Path) -> None:
    """Ghi parquet (cho code) và CSV utf-8-sig (mở bằng Excel). Mô tả cột: docs/features_csv.md."""
    df.to_parquet(stem.with_suffix(".parquet"), index=False)
    df.to_csv(stem.with_suffix(".csv"), index=False, encoding="utf-8-sig")


def build_features(chain: str, data_dir: Path, fcfg: dict) -> dict:
    clean_path = data_dir / "processed" / "reviews_clean.parquet"
    if not clean_path.exists():
        raise SystemExit(f"Chưa có {clean_path}. Chạy 'fnbseg collect' hoặc 'fnbseg clean' trước.")
    reviews = pd.read_parquet(clean_path)
    reviews = reviews[reviews["chain"] == chain].reset_index(drop=True)
    if reviews.empty:
        raise SystemExit(f"Không có review nào của chuỗi '{chain}' trong {clean_path}")

    out_dir = data_dir / "features" / chain
    out_dir.mkdir(parents=True, exist_ok=True)

    # Bước 2
    menu = load_menu(chain, fcfg)
    space = build_tag_space(menu, fcfg)
    _save(space.to_frame(), out_dir / "item_vectors")

    # Bước 3
    items = extract_review_items(reviews, menu, fcfg["extract"])
    _save(items, out_dir / "review_items")
    eval_path = data_dir / "eval" / f"{chain}_extraction_sample.csv"
    eval_path.parent.mkdir(parents=True, exist_ok=True)
    if eval_path.exists():
        log.info("Giữ nguyên %s (có thể đã gán nhãn tay); xóa file để tạo mẫu mới.", eval_path)
    else:
        make_eval_sample(reviews, items, fcfg["extract"]["eval_sample_size"]).to_csv(
            eval_path, index=False, encoding="utf-8-sig")

    # Bước 4
    customers = customer_features(reviews, items, menu, space)
    min_items = fcfg["customers"]["min_items_for_training"]
    customers["is_train"] = customers["n_items"] >= min_items
    _save(customers.reset_index(), out_dir / "customers")

    feature_cols = [c for c in customers.columns if c != "is_train"]
    train = customers[customers["is_train"]]
    if train.empty:
        log.warning("Không có khách nào có >= %d món; fit scaler trên toàn bộ khách (chỉ để chạy thử).", min_items)
        train = customers
    scaler = CustomerScaler().fit(train[feature_cols]) if len(train) else None
    if scaler:
        scaled = scaler.transform(customers[feature_cols]).assign(is_train=customers["is_train"])
        _save(scaled.reset_index(), out_dir / "customers_scaled")

    models = data_dir / "models"
    models.mkdir(parents=True, exist_ok=True)
    joblib.dump({
        "chain": chain, "tag_space": space, "scaler": scaler, "feature_columns": feature_cols,
        "menu": menu[["item_id", "name", "price_vnd", "group", "tags", "is_combo", "available"]],
        "config": fcfg, "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, models / f"{chain}_features.joblib")

    stats = {
        "menu_items": len(menu),
        "tags": len(space.tag_names),
        "extraction": extraction_stats(reviews, items),
        "customers": int(len(customers)),
        "customers_train": int(customers["is_train"].sum()),
        "reviewers_total": int(reviews["reviewer_hash"].nunique()),
        "reviewers_multi_review": int((reviews.groupby("reviewer_hash").size() >= 2).sum()),
        "reviewers_multi_branch": int((reviews.groupby("reviewer_hash")["place_id"].nunique() >= 2).sum()),
    }
    (out_dir / "build_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return stats
