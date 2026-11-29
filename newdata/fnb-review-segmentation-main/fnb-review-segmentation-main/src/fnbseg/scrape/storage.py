"""Đường dẫn và đọc/ghi file dữ liệu.

data/
  branches/{chain}.csv                    danh sách chi nhánh (thông tin doanh nghiệp, không có PII)
  reviews/sanitized/{chain}/{run}.parquet review đã ẩn danh, mỗi lần gọi actor một file
  reviews/manifest.jsonl                  nhật ký: chi nhánh nào đã cào, lúc nào, bao nhiêu review
  processed/reviews_clean.parquet         sau bước clean (gộp, bỏ trùng, chuẩn hóa)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from ..config import DATA_DIR


class Paths:
    def __init__(self, root: Path = DATA_DIR):
        self.root = root

    def branches(self, chain: str) -> Path:
        return self.root / "branches" / f"{chain}.csv"

    def sanitized_dir(self, chain: str | None = None) -> Path:
        base = self.root / "reviews" / "sanitized"
        return base / chain if chain else base

    @property
    def manifest(self) -> Path:
        return self.root / "reviews" / "manifest.jsonl"

    @property
    def clean(self) -> Path:
        return self.root / "processed" / "reviews_clean.parquet"


def write_branches(paths: Paths, chain: str, df: pd.DataFrame) -> Path:
    out = paths.branches(chain)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    return out


def read_branches(paths: Paths, chain: str) -> pd.DataFrame:
    p = paths.branches(chain)
    if not p.exists():
        raise SystemExit(f"Chưa có {p}. Chạy 'discover --chain {chain}' trước.")
    return pd.read_csv(p, encoding="utf-8-sig")


def write_sanitized(paths: Paths, chain: str, run_id: str, records: list[dict[str, Any]]) -> Path:
    out = paths.sanitized_dir(chain) / f"{run_id}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_parquet(out, index=False)
    return out


def append_manifest(paths: Paths, entries: list[dict[str, Any]]) -> None:
    paths.manifest.parent.mkdir(parents=True, exist_ok=True)
    with paths.manifest.open("a", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def read_manifest(paths: Paths) -> list[dict[str, Any]]:
    if not paths.manifest.exists():
        return []
    with paths.manifest.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def scraped_place_ids(paths: Paths, chain: str) -> set[str]:
    return {e["place_id"] for e in read_manifest(paths) if e.get("chain") == chain and e.get("status") == "SUCCEEDED"}


def read_all_sanitized(paths: Paths) -> pd.DataFrame:
    files = sorted(paths.sanitized_dir().rglob("*.parquet"))
    if not files:
        raise SystemExit("Chưa có review nào trong data/reviews/sanitized. Chạy 'reviews' trước.")
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
