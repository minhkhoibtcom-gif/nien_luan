from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "scrape.yaml"
DATA_DIR = PROJECT_ROOT / "data"


@dataclass(frozen=True)
class Chain:
    key: str
    display_name: str
    search_terms: list[str]
    name_pattern: str


@dataclass(frozen=True)
class Config:
    region_name: str
    location_query: str
    address_patterns: list[str]
    language: str
    places_actor: str
    reviews_actor: str
    pricing: dict[str, float]
    max_places_per_search: int
    max_reviews_per_place: int
    reviews_sort: str
    reviews_start_date: str | None
    places_per_run: int
    max_cost_usd: float
    max_batch_usd: float
    min_words: int
    chains: dict[str, Chain]

    def chain(self, key: str) -> Chain:
        if key not in self.chains:
            raise SystemExit(f"Chuỗi '{key}' không có trong config. Có: {', '.join(self.chains)}")
        return self.chains[key]

    def resolve_chains(self, keys: list[str] | None) -> list[Chain]:
        if not keys or keys == ["all"]:
            return list(self.chains.values())
        return [self.chain(k) for k in keys]


def load_config(path: Path = DEFAULT_CONFIG) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    chains = {
        key: Chain(
            key=key,
            display_name=c.get("display_name", key),
            search_terms=list(c["search_terms"]),
            name_pattern=c["name_pattern"],
        )
        for key, c in raw["chains"].items()
    }
    rv = raw["reviews"]
    return Config(
        region_name=raw["region"]["name"],
        location_query=raw["region"]["location_query"],
        address_patterns=list(raw["region"]["address_patterns"]),
        language=raw.get("language", "vi"),
        places_actor=raw["actors"]["places"],
        reviews_actor=raw["actors"]["reviews"],
        pricing={k: float(v) for k, v in raw["pricing_usd"].items()},
        max_places_per_search=int(raw["discover"]["max_places_per_search"]),
        max_reviews_per_place=int(rv["max_reviews_per_place"]),
        reviews_sort=rv["sort"],
        reviews_start_date=rv.get("start_date"),
        places_per_run=int(rv["places_per_run"]),
        max_cost_usd=float(rv["max_cost_usd"]),
        max_batch_usd=float(rv.get("max_batch_usd", 2.0)),
        min_words=int(raw["clean"]["min_words"]),
        chains=chains,
    )
