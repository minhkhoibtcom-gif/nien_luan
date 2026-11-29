import pandas as pd
import pytest

from fnbseg.config import load_config
from fnbseg.scrape.apify_runner import BudgetExhausted, RunResult, TokenPool
from fnbseg.scrape.geo import select_cluster
from fnbseg.scrape.reviews import make_batches


def _branches():
    # Cụm A: 3 chi nhánh sát nhau ở Thủ Đức; B: 1 chi nhánh xa ở Q7.
    return pd.DataFrame({
        "place_id": ["a1", "a2", "a3", "b1"],
        "name": ["A1", "A2", "A3", "B1"],
        "lat": [10.850, 10.852, 10.848, 10.730],
        "lng": [106.770, 106.772, 106.768, 106.720],
        "reviews_count": [1000, 800, 600, 900],
    })


def test_select_cluster_prefers_dense_group():
    got = select_cluster(_branches(), budget_reviews=2500)
    assert set(got["place_id"]) == {"a1", "a2", "a3"}
    assert got["distance_km"].max() < 1


def test_select_cluster_with_center_and_cap():
    got = select_cluster(_branches(), budget_reviews=700, max_reviews=300, center=(10.73, 106.72))
    assert got["place_id"].tolist()[:1] == ["b1"] and got["est_reviews"].max() == 300


def test_make_batches_respects_cost_cap():
    cfg = load_config()
    places = pd.DataFrame({"place_id": list("abcd"), "est_reviews": [1500, 1500, 1500, 200]})
    batches = make_batches(cfg, places, max_batch_usd=2.2)  # ~1500 review * 0.0006 * 1.15 ≈ $1.04 mỗi chi nhánh
    assert batches == [["a", "b"], ["c", "d"]]


class FakeAccount:
    def __init__(self, credit):
        self.credit = credit
        self.deleted = []

    def remaining_usd(self):
        return self.credit

    def run(self, actor_id, run_input, *, max_charge_usd=None, omit_fields=None):
        self.credit -= max_charge_usd
        return RunResult(run_id="r", status="SUCCEEDED", dataset_id=f"ds{id(self)}", items=iter([]))

    def delete_dataset(self, dataset_id):
        self.deleted.append(dataset_id)


def test_token_pool_switches_and_stops():
    t1, t2 = FakeAccount(1.0), FakeAccount(2.0)
    pool = TokenPool([("T1", t1), ("T2", t2)], margin_usd=0.1)
    r1 = pool.run("x", {}, max_charge_usd=0.8)      # T1 đủ
    r2 = pool.run("x", {}, max_charge_usd=0.8)      # T1 còn 0.2 -> chuyển T2
    assert t1.credit == pytest.approx(0.2) and t2.credit == pytest.approx(1.2)
    pool.delete_dataset(r2.dataset_id)
    assert t2.deleted == [r2.dataset_id] and not t1.deleted   # xóa bằng đúng token đã tạo
    with pytest.raises(BudgetExhausted):
        pool.run("x", {}, max_charge_usd=1.5)
