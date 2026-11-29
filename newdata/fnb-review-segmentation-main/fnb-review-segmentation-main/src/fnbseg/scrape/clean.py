"""Bước 1b: gộp các file đã ẩn danh, bỏ trùng, chuẩn hóa văn bản, loại review rỗng/quá ngắn."""
from __future__ import annotations

import logging

import pandas as pd

from ..textnorm import normalize_text

log = logging.getLogger(__name__)


def clean_reviews(df: pd.DataFrame, min_words: int) -> tuple[pd.DataFrame, dict[str, int]]:
    stats = {"input": len(df)}

    # Lần cào sau ghi đè lần trước (review có thể được sửa).
    df = df.sort_values("scraped_at").drop_duplicates("review_id", keep="last")
    stats["after_dedup_review_id"] = len(df)

    # Ưu tiên văn bản gốc; nếu review không phải tiếng Việt thì dùng bản dịch (đã yêu cầu language=vi).
    use_translated = df["original_language"].notna() & (df["original_language"] != "vi") & df["text_translated"].notna()
    df = df.assign(text_vi=df["text"].where(~use_translated, df["text_translated"]))
    df["text_norm"] = df["text_vi"].map(normalize_text)
    df["n_words"] = df["text_norm"].str.split().str.len().fillna(0).astype(int)

    stats["empty"] = int((df["n_words"] == 0).sum())
    stats["too_short"] = int(((df["n_words"] > 0) & (df["n_words"] < min_words)).sum())
    df = df[df["n_words"] >= min_words]

    # Cùng một người dán cùng nội dung ở cùng chi nhánh.
    df = df.drop_duplicates(["reviewer_hash", "place_id", "text_norm"], keep="last")
    stats["after_dedup_content"] = len(df)

    df = df.assign(published_at=pd.to_datetime(df["published_at"], utc=True, errors="coerce"))
    df = df.sort_values(["chain", "place_id", "published_at"]).reset_index(drop=True)
    stats["output"] = len(df)
    stats["reviewers"] = int(df["reviewer_hash"].nunique())
    return df, stats
