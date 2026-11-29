"""Bước 1a: cào review của các chi nhánh đã tìm được, ẩn danh hóa ngay khi nhận."""
from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from .apify_runner import PII_FIELDS, BudgetExhausted, Runner
from ..config import Chain, Config
from .geo import select_cluster
from .sanitize import sanitize_review
from .storage import Paths, append_manifest, read_branches, scraped_place_ids, write_sanitized

log = logging.getLogger(__name__)


@dataclass
class ReviewPlan:
    chain: Chain
    places: pd.DataFrame          # các chi nhánh sẽ cào, có cột est_reviews
    skipped_done: int
    skipped_closed: int
    max_reviews: int | None       # None = lấy toàn bộ review của mỗi chi nhánh
    est_reviews: int
    est_cost_usd: float
    batches: list[list[str]]

    @property
    def n_batches(self) -> int:
        return len(self.batches)


# Hệ số an toàn: reviews_count lúc discover có thể thấp hơn thực tế (review mới).
EST_SAFETY = 1.15


def batch_cap_usd(cfg: Config, est_reviews: float) -> float:
    return est_reviews * cfg.pricing["review"] * EST_SAFETY + cfg.pricing["actor_start"]


def make_batches(cfg: Config, places: pd.DataFrame, max_batch_usd: float | None) -> list[list[str]]:
    """Gom chi nhánh thành lô: tối đa places_per_run chi nhánh và trần chi phí <= max_batch_usd."""
    batches, cur, cur_est = [], [], 0.0
    for pid, est in zip(places["place_id"], places["est_reviews"]):
        too_big = max_batch_usd is not None and cur and batch_cap_usd(cfg, cur_est + est) > max_batch_usd
        if len(cur) >= cfg.places_per_run or too_big:
            batches.append(cur)
            cur, cur_est = [], 0.0
        cur.append(pid)
        cur_est += est
    if cur:
        batches.append(cur)
    return batches


def plan_reviews(cfg: Config, chain: Chain, paths: Paths, *, max_branches: int | None = None,
                 max_reviews: int | None = None, rescrape: bool = False,
                 place_ids: list[str] | None = None, full: bool = False,
                 cluster_budget_usd: float | None = None, center: tuple[float, float] | None = None,
                 max_batch_usd: float | None = None) -> ReviewPlan:
    """full=True: lấy toàn bộ review mỗi chi nhánh. cluster_budget_usd: chọn cụm chi nhánh gần nhau vừa ngân sách."""
    branches = read_branches(paths, chain.key)
    max_reviews = None if full else (max_reviews or cfg.max_reviews_per_place)

    closed = branches["permanently_closed"].fillna(False).astype(bool)
    skipped_closed = int(closed.sum())
    todo = branches[~closed]

    if place_ids:
        todo = todo[todo["place_id"].isin(place_ids)]

    skipped_done = 0
    if not rescrape:
        done = scraped_place_ids(paths, chain.key)
        mask = todo["place_id"].isin(done)
        skipped_done = int(mask.sum())
        todo = todo[~mask]

    if cluster_budget_usd is not None:
        # Chừa phí khởi động actor (ước lượng ~1 lô cho mỗi 5 chi nhánh) rồi đổi ra số review.
        budget_reviews = cluster_budget_usd / (cfg.pricing["review"] * EST_SAFETY)
        todo = select_cluster(todo, budget_reviews * 0.97, max_reviews=max_reviews, center=center)
    else:
        # Ưu tiên chi nhánh nhiều review để chạy thử ít chi nhánh vẫn có nhiều dữ liệu.
        todo = todo.sort_values("reviews_count", ascending=False, na_position="last")
        est = todo["reviews_count"].fillna(max_reviews or 0)
        todo = todo.assign(est_reviews=(est.clip(upper=max_reviews) if max_reviews else est).astype(int))
    if max_branches:
        todo = todo.head(max_branches)
    todo = todo.reset_index(drop=True)

    batches = make_batches(cfg, todo, max_batch_usd)
    est_reviews = int(todo["est_reviews"].sum()) if len(todo) else 0
    est_cost = est_reviews * cfg.pricing["review"] + len(batches) * cfg.pricing["actor_start"]
    return ReviewPlan(chain, todo, skipped_done, skipped_closed, max_reviews, est_reviews,
                      round(est_cost, 4), batches)


def build_reviews_input(cfg: Config, place_ids: list[str], max_reviews: int, start_date: str | None) -> dict[str, Any]:
    run_input: dict[str, Any] = {
        "placeIds": place_ids,
        "maxReviews": max_reviews,
        "reviewsSort": cfg.reviews_sort,
        "language": cfg.language,
        "reviewsOrigin": "google",
        # Cần True để có reviewerId (băm ngay sau đó). Tên/ảnh/link bị omit khi tải về.
        "personalData": True,
    }
    if start_date:
        run_input["reviewsStartDate"] = start_date
    return run_input


def scrape_reviews(cfg: Config, plan: ReviewPlan, runner: Runner, paths: Paths, *, salt: bytes,
                   start_date: str | None = None, keep_remote: bool = False) -> dict[str, int]:
    totals = Counter()
    start_date = start_date or cfg.reviews_start_date
    est_of = dict(zip(plan.places["place_id"], plan.places["est_reviews"]))

    for batch_no, batch in enumerate(plan.batches, 1):
        est = [est_of[p] for p in batch]
        # maxReviews áp cho từng chi nhánh; chế độ full lấy theo chi nhánh lớn nhất trong lô + dư.
        per_place_cap = plan.max_reviews or int(max(est) * EST_SAFETY) + 50
        cap_usd = batch_cap_usd(cfg, sum(est))
        log.info("[%s] lô %d/%d: %d chi nhánh, ~%d review, trần $%.2f",
                 plan.chain.key, batch_no, plan.n_batches, len(batch), sum(est), cap_usd)
        try:
            result = runner.run(
                cfg.reviews_actor,
                build_reviews_input(cfg, batch, per_place_cap, start_date),
                max_charge_usd=cap_usd,
                omit_fields=PII_FIELDS,
            )
        except BudgetExhausted as exc:
            log.warning("[%s] dừng ở lô %d: %s", plan.chain.key, batch_no, exc)
            totals["stopped_no_budget"] += 1
            break
        scraped_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        file_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{result.run_id}"

        records = [
            sanitize_review(item, chain=plan.chain.key, salt=salt, run_id=result.run_id, scraped_at=scraped_at)
            for item in result.items
        ]
        if records:
            out = write_sanitized(paths, plan.chain.key, file_id, records)
            log.info("[%s] lưu %d review -> %s", plan.chain.key, len(records), out)

        per_place = Counter(r["place_id"] for r in records)
        append_manifest(paths, [
            {"chain": plan.chain.key, "place_id": pid, "run_id": result.run_id, "status": result.status,
             "n_reviews": per_place.get(pid, 0), "max_reviews": per_place_cap,
             "start_date": start_date, "scraped_at": scraped_at}
            for pid in batch
        ])

        missing_ids = sum(1 for r in records if r["reviewer_hash"] is None)
        if missing_ids:
            log.warning("[%s] %d review không có reviewerId (không gắn được với khách).", plan.chain.key, missing_ids)

        if not keep_remote:
            try:
                runner.delete_dataset(result.dataset_id)
            except Exception as exc:  # không chặn pipeline vì lỗi dọn dẹp
                log.warning("Không xóa được dataset %s trên Apify: %s", result.dataset_id, exc)

        totals["runs"] += 1
        totals["reviews"] += len(records)
        totals["failed_runs"] += result.status != "SUCCEEDED"
    return dict(totals)
