import json
from pathlib import Path

import pandas as pd
import pytest

from fnbseg.scrape.apify_runner import PII_FIELDS, RunResult
from fnbseg.scrape.branches import filter_places
from fnbseg.scrape.clean import clean_reviews
from fnbseg.cli import main
from fnbseg.config import load_config
from fnbseg.scrape.reviews import plan_reviews, scrape_reviews
from fnbseg.scrape.sanitize import hash_reviewer, parse_price_range, sanitize_review
from fnbseg.scrape.storage import Paths, read_all_sanitized, read_manifest, write_branches
from fnbseg.textnorm import normalize_text

FIX = Path(__file__).parent / "fixtures"
SALT = b"test-salt"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


@pytest.fixture
def cfg():
    return load_config()


class FakeRunner:
    _seq = 0

    def __init__(self, items_by_place):
        self.items_by_place = items_by_place
        self.calls, self.deleted = [], []

    def run(self, actor_id, run_input, *, max_charge_usd=None, omit_fields=None):
        self.calls.append({"actor": actor_id, "input": run_input, "omit": omit_fields, "max": max_charge_usd})
        items = [i for pid in run_input["placeIds"] for i in self.items_by_place.get(pid, [])]
        FakeRunner._seq += 1  # run ID thật của Apify luôn duy nhất
        n = FakeRunner._seq
        return RunResult(run_id=f"run{n}", status="SUCCEEDED", dataset_id=f"ds{len(self.calls)}", items=iter(items))

    def delete_dataset(self, dataset_id):
        self.deleted.append(dataset_id)


# ---------- text / sanitize ----------

@pytest.mark.parametrize("raw,expected", [
    ("Hoà cả làng, KHOẺ re", "hòa cả làng, khỏe re"),
    ("Quý khách thuý", "quý khách thúy"),
    ("Ngonnnn quá 😋😋 http://a.b/c", "ngonn quá"),
    (None, ""),
])
def test_normalize_text(raw, expected):
    assert normalize_text(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("₫1–100.000", (1, 100000)),
    ("₫100,000–200,000", (100000, 200000)),
    ("200-300k", (200000, 300000)),
    ("100-200 N ₫", (100000, 200000)),
    ("1-100.000 ₫", (1, 100000)),
    ("₫500,000+", (500000, None)),
    (None, (None, None)),
])
def test_parse_price(raw, expected):
    assert parse_price_range(raw) == expected


def test_hash_is_stable_and_salted():
    assert hash_reviewer("123", SALT) == hash_reviewer("123", SALT)
    assert hash_reviewer("123", SALT) != hash_reviewer("123", b"other")
    assert hash_reviewer(None, SALT) is None


def test_sanitize_maps_vi_and_en_keys_and_drops_pii():
    items = load("reviews.json")
    vi = sanitize_review(items[0] | {"name": "Nguyễn Văn A", "reviewerUrl": "u", "reviewerPhotoUrl": "p"},
                         chain="kfc", salt=SALT, run_id="r", scraped_at="t")
    en = sanitize_review(items[1], chain="kfc", salt=SALT, run_id="r", scraped_at="t")

    assert (vi["service_type"], vi["meal_type"], vi["price_min_vnd"], vi["price_max_vnd"]) == ("Ăn tại chỗ", "Bữa trưa", 1, 100000)
    assert (vi["rating_food"], vi["rating_service"], vi["rating_atmosphere"]) == (5, 4, 4)
    assert (en["service_type"], en["meal_type"], en["price_max_vnd"]) == ("Take out", "Dinner", 200000)
    assert en["recommended_dishes"] == "Zinger" and en["context_extra"] is None
    real = sanitize_review(items[4], chain="kfc", salt=SALT, run_id="r", scraped_at="t")
    assert (real["service_type"], real["meal_type"], real["group_size"], real["visit_day"]) == ("Mang đi", "Bữa tối", "2 người", "Ngày trong tuần")
    assert (real["price_min_vnd"], real["price_max_vnd"]) == (100000, 200000) and real["context_extra"] is None
    assert vi["n_images"] == 2 and vi["has_owner_response"] is True

    dumped = json.dumps(vi, ensure_ascii=False)
    for secret in ("Nguyễn Văn A", "1107587599", "https://x/1.jpg"):
        assert secret not in dumped
    assert vi["reviewer_hash"] == hash_reviewer("1107587599", SALT)


# ---------- discover ----------

def test_filter_places_keeps_only_chain_in_region(cfg):
    df = filter_places(load("places.json"), cfg, cfg.chain("kfc"))
    assert sorted(df["place_id"]) == ["P1", "P2", "P5"]  # bỏ Hà Nội, tên không khớp, trùng
    assert df.set_index("place_id").loc["P5", "permanently_closed"]


# ---------- reviews end-to-end với runner giả ----------

def _setup_branches(cfg, tmp_path):
    paths = Paths(tmp_path)
    write_branches(paths, "kfc", filter_places(load("places.json"), cfg, cfg.chain("kfc")))
    return paths


def test_plan_and_scrape(cfg, tmp_path):
    paths = _setup_branches(cfg, tmp_path)
    plan = plan_reviews(cfg, cfg.chain("kfc"), paths, max_reviews=100)
    assert list(plan.places["place_id"]) == ["P1", "P2"]  # P5 đóng cửa, sắp theo reviews_count
    assert plan.skipped_closed == 1
    assert plan.est_reviews == 100 + 30

    items = load("reviews.json")
    runner = FakeRunner({"P1": items[:2], "P2": items[2:]})
    totals = scrape_reviews(cfg, plan, runner, paths, salt=SALT)

    assert totals == {"runs": 1, "reviews": 5, "failed_runs": 0}
    call = runner.calls[0]
    assert call["input"]["placeIds"] == ["P1", "P2"] and call["input"]["language"] == "vi"
    assert call["input"]["personalData"] is True and call["omit"] == PII_FIELDS
    assert runner.deleted == ["ds1"]

    stored = read_all_sanitized(paths)
    assert len(stored) == 5 and "name" not in stored.columns
    assert {e["place_id"]: e["n_reviews"] for e in read_manifest(paths)} == {"P1": 2, "P2": 3}

    # Chạy lại: chi nhánh đã cào bị bỏ qua.
    again = plan_reviews(cfg, cfg.chain("kfc"), paths)
    assert again.places.empty and again.skipped_done == 2


def test_clean(cfg, tmp_path):
    paths = _setup_branches(cfg, tmp_path)
    plan = plan_reviews(cfg, cfg.chain("kfc"), paths)
    items = load("reviews.json")
    scrape_reviews(cfg, plan, FakeRunner({"P1": items[:2], "P2": items[2:]}), paths, salt=SALT)
    # Lần cào thứ hai trả lại R1 -> phải bị gộp.
    scrape_reviews(cfg, plan, FakeRunner({"P1": items[:1]}), paths, salt=SALT)

    df, stats = clean_reviews(read_all_sanitized(paths), cfg.min_words)
    assert stats["after_dedup_review_id"] == 5
    assert stats["empty"] == 1 and stats["too_short"] == 1
    assert sorted(df["review_id"]) == ["R1", "R2", "R5"]
    r2 = df.set_index("review_id").loc["R2"]
    assert r2["text_vi"] == "Burger zinger bị nguội"  # review tiếng Anh dùng bản dịch
    assert df["reviewer_hash"].nunique() == 2  # R1 và R5 cùng một khách


def test_cli_dry_run_needs_no_token(cfg, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    _setup_branches(cfg, tmp_path)
    main(["--data-dir", str(tmp_path), "discover", "--chain", "kfc", "--dry-run"])
    main(["--data-dir", str(tmp_path), "reviews", "--chain", "kfc", "--max-branches", "1", "--dry-run"])
    out = capsys.readouterr().out
    assert "locationQuery" in out and '"placeIds"' in out and "P1" in out
