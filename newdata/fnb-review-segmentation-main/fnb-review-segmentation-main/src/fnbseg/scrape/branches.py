"""Bước 0: tìm danh sách chi nhánh của chuỗi trong khu vực bằng Google Maps Scraper."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Iterable

import pandas as pd

from .apify_runner import Runner
from ..config import Chain, Config
from ..textnorm import match_key

log = logging.getLogger(__name__)

BRANCH_COLUMNS = [
    "chain", "place_id", "name", "address", "district", "city", "lat", "lng",
    "total_score", "reviews_count", "category", "google_maps_url",
    "permanently_closed", "temporarily_closed", "discovered_at",
]


def build_discover_input(cfg: Config, chain: Chain) -> dict[str, Any]:
    return {
        "searchStringsArray": chain.search_terms,
        "locationQuery": cfg.location_query,
        "maxCrawledPlacesPerSearch": cfg.max_places_per_search,
        "language": cfg.language,
        "searchMatching": "only_includes",  # Apify tự lọc tên chứa từ khóa (+$0.001/chi nhánh)
        "maxReviews": 0,
        "maxImages": 0,
        "scrapePlaceDetailPage": False,
    }


def estimate_discover_cost(cfg: Config, chain: Chain) -> float:
    p = cfg.pricing
    n = cfg.max_places_per_search * len(chain.search_terms)
    return p["actor_start"] + n * (p["place"] + p["place_filter"])


def _is_in_region(place: dict[str, Any], patterns: list[str]) -> bool:
    haystack = match_key(" ".join(str(place.get(k) or "") for k in ("address", "city", "state")))
    return any(p in haystack for p in patterns)


def filter_places(places: Iterable[dict[str, Any]], cfg: Config, chain: Chain) -> pd.DataFrame:
    name_re = re.compile(chain.name_pattern)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows, seen = [], set()
    dropped = {"name": 0, "region": 0, "dup": 0}
    for p in places:
        pid = p.get("placeId")
        if not pid or pid in seen:
            dropped["dup"] += 1
            continue
        if not name_re.search(match_key(p.get("title"))):
            dropped["name"] += 1
            continue
        if not _is_in_region(p, cfg.address_patterns):
            dropped["region"] += 1
            continue
        seen.add(pid)
        loc = p.get("location") or {}
        rows.append({
            "chain": chain.key,
            "place_id": pid,
            "name": p.get("title"),
            "address": p.get("address"),
            "district": p.get("neighborhood"),
            "city": p.get("city"),
            "lat": loc.get("lat"),
            "lng": loc.get("lng"),
            "total_score": p.get("totalScore"),
            "reviews_count": p.get("reviewsCount"),
            "category": p.get("categoryName"),
            "google_maps_url": p.get("url"),
            "permanently_closed": bool(p.get("permanentlyClosed")),
            "temporarily_closed": bool(p.get("temporarilyClosed")),
            "discovered_at": now,
        })
    log.info("[%s] giữ %d chi nhánh; loại: %s", chain.key, len(rows), dropped)
    return pd.DataFrame(rows, columns=BRANCH_COLUMNS)


def discover(cfg: Config, chain: Chain, runner: Runner) -> pd.DataFrame:
    result = runner.run(
        cfg.places_actor,
        build_discover_input(cfg, chain),
        max_charge_usd=estimate_discover_cost(cfg, chain) * 1.2,
    )
    df = filter_places(result.items, cfg, chain)
    log.info("[%s] run %s (%s), chi phí báo về: %s USD", chain.key, result.run_id, result.status, result.cost_usd)
    return df
