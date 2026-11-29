import numpy as np
import pandas as pd
import pytest

from fnbseg.build import build_features
from fnbseg.customers import CustomerScaler, customer_features, taste_vectors
from fnbseg.extract import build_aliases, extract_review_items, find_items, match_recommended, score_eval
from fnbseg.menu import build_tag_space, load_feature_config, load_menu, price_band
from fnbseg.textnorm import normalize_text


@pytest.fixture(scope="module")
def fcfg():
    return load_feature_config()


@pytest.fixture(scope="module")
def menu(fcfg):
    return load_menu("kfc", fcfg)


@pytest.fixture(scope="module")
def space(menu, fcfg):
    return build_tag_space(menu, fcfg)


@pytest.fixture(scope="module")
def aliases(menu):
    return build_aliases(menu)


def items_in(text, aliases, fcfg):
    e = fcfg["extract"]
    return [m.item_id for m in find_items(normalize_text(text), aliases, fuzzy_threshold=e["fuzzy_threshold"],
                                          min_fuzzy_len=e["min_fuzzy_alias_len"])]


# ---------- bước 2 ----------

def test_menu_tags_and_price_band(menu, fcfg):
    row = menu.set_index("item_id").loc["burger_zinger"]
    assert set(row["tags"]) == {"loai:burger", "dam:ga", "vi:cay", "hinh_thuc:mon_le", "gia:trung_binh"}
    assert price_band(39000, fcfg["price_bands_vnd"]) == "re"
    assert price_band(185000, fcfg["price_bands_vnd"]) == "cao"


def test_unknown_tag_rejected(fcfg, tmp_path):
    (tmp_path / "x.csv").write_text(
        "item_id,name,price_vnd,group,loai,dam,vi,aliases,available,source\n"
        "a,A,10000,mon_le,ga,ga,chua_cay,a,1,test\n", encoding="utf-8")
    with pytest.raises(ValueError, match="vi:chua_cay"):
        load_menu("x", fcfg, menu_dir=tmp_path)


def test_item_vectors_binary_by_default(space, menu):
    assert space.mode == "binary"
    assert set(np.unique(space.item_matrix)) == {0.0, 1.0}
    row = dict(zip(space.tag_names, space.item_vector("ga_ran")))
    assert {t for t, v in row.items() if v == 1} == set(menu.set_index("item_id").loc["ga_ran", "tags"])
    idf = dict(zip(space.tag_names, space.idf))
    assert idf["dam:ga"] < idf["dam:tom"]  # IDF vẫn được tính sẵn cho bước chấm điểm


def test_item_vectors_idf_l2_option(menu, fcfg):
    space = build_tag_space(menu, {**fcfg, "item_vector": "idf_l2"})
    assert np.allclose(np.linalg.norm(space.item_matrix, axis=1), 1.0)
    row = dict(zip(space.tag_names, space.item_vector("ga_ran")))
    assert row["loai:ga"] > row["hinh_thuc:mon_le"]  # tag hiếm nặng hơn tag phổ biến
    with pytest.raises(ValueError):
        build_tag_space(menu, {**fcfg, "item_vector": "abc"})


def test_new_item_gets_vector_from_tags(space, menu):
    tags = menu.set_index("item_id").loc["burger_tom", "tags"]
    assert np.allclose(space.vectorize_tags(tags), space.item_vector("burger_tom"))


# ---------- bước 3 ----------

@pytest.mark.parametrize("text,expected", [
    ("Cơm gà rán ngon, pepsi mát", ["com_ga_ran", "pepsi"]),          # alias dài thắng "gà rán"
    ("khoai tây chiên nguội, gà thì ngon", ["khoai_tay_chien", "ga_ran"]),
    ("burger tom ngon, mi y hoi nhat", ["burger_tom", "mi_y_xuc_xich"]),  # review không dấu
    ("nước chấm ăn kèm ngon", []),                                     # "kèm" không phải "kem"
    ("nhân viên trả lời chậm", []),
    ("hamburgur tôm hơi khô", ["burger_tom"]),                         # lỗi chính tả -> fuzzy
    ("Mì ý gà viên và bánh tart trứng", ["mi_y_ga_vien", "banh_trung"]),
    ("mua combo 1 người ăn thử", []),                                  # số khác -> không fuzzy sang combo 2 người
    ("vỏ vàng giòn rụm", []),                                          # không cắt "g giòn" giữa từ
    ("buger gà yo ngon", ["burger_ga_yo"]),                           # fuzzy trọn từ vẫn khớp
])
def test_find_items(text, expected, aliases, fcfg):
    assert items_in(text, aliases, fcfg) == expected


def test_match_recommended(aliases):
    got = match_recommended("Bánh Tart Trứng, Gà Rán Cay, Combo 2 Người, Gà", aliases, 85)
    assert {i for i, _, _ in got} == {"banh_trung", "ga_ran_cay", "combo_nhom_2", "ga_ran"}
    assert match_recommended(None, aliases, 85) == []


def _reviews(rows):
    base = {"chain": "kfc", "place_id": "P1", "published_at": "2025-01-01", "recommended_dishes": None,
            "price_min_vnd": None, "price_max_vnd": None, "service_type": None, "group_size": None,
            "rating_food": None, "rating_service": None, "rating_atmosphere": None}
    df = pd.DataFrame([base | r for r in rows])
    df["text_norm"] = df["text_vi"].map(normalize_text)
    return df


def test_weights_from_stars_and_out_of_stock(menu, fcfg):
    reviews = _reviews([
        {"review_id": "a", "reviewer_hash": "u1", "stars": 5, "text_vi": "Gà rán ngon"},
        {"review_id": "b", "reviewer_hash": "u1", "stars": 1, "text_vi": "Burger tôm nguội, hết kem cũng không báo"},
        {"review_id": "c", "reviewer_hash": "u2", "stars": 3, "text_vi": "không nhắc món",
         "recommended_dishes": "Bánh Trứng"},
    ])
    items = extract_review_items(reviews, menu, fcfg["extract"]).set_index(["review_id", "item_id"])
    assert items.loc[("a", "ga_ran"), "weight"] == 2
    assert items.loc[("b", "burger_tom"), "weight"] == -1
    assert items.loc[("b", "kem"), "weight"] == 0 and items.loc[("b", "kem"), "out_of_stock"]
    assert items.loc[("c", "banh_trung"), "weight"] == 1  # món đề xuất: tối thiểu +1 dù 3 sao


def test_score_eval():
    labeled = pd.DataFrame({"predicted_items": ["ga_ran|kem", np.nan, "pepsi"],
                            "true_items": ["ga_ran", "burger_tom", np.nan]})
    s = score_eval(labeled)
    assert (s["tp"], s["fp"], s["fn"], s["reviews"]) == (1, 1, 1, 2)


# ---------- bước 4 ----------

def test_taste_vector_formula(space):
    items = pd.DataFrame({"reviewer_hash": ["u", "u", "u"], "item_id": ["ga_ran", "burger_tom", "ga_ran"],
                          "weight": [2, -1, 1]})
    v = taste_vectors(items, space).loc["u"].to_numpy()
    expected = (3 * space.item_vector("ga_ran") - 1 * space.item_vector("burger_tom")) / 4
    assert np.allclose(v, expected)
    # Với vector 0/1: tỷ lệ khen ròng. Gà rán (+3) có gà, burger tôm (-1) không -> 3/4; cả hai là món lẻ -> (3-1)/4.
    row = taste_vectors(items, space).loc["u"]
    assert row["taste__loai:ga"] == pytest.approx(0.75)
    assert row["taste__hinh_thuc:mon_le"] == pytest.approx(0.5)
    assert row["taste__dam:tom"] == pytest.approx(-0.25)


def test_customer_features_and_scaler(menu, space, fcfg):
    reviews = _reviews([
        {"review_id": "a", "reviewer_hash": "u1", "stars": 5, "text_vi": "Gà rán và khoai tây chiên ngon",
         "price_min_vnd": 100000, "price_max_vnd": 200000, "service_type": "Ăn tại chỗ", "group_size": "2 người"},
        {"review_id": "b", "reviewer_hash": "u2", "stars": 4, "text_vi": "Combo 2 người ổn",
         "service_type": "Mua mang đi"},
        {"review_id": "c", "reviewer_hash": "u3", "stars": 5, "text_vi": "Burger zinger cay, pepsi",
         "price_min_vnd": 1, "price_max_vnd": 100000},
    ])
    items = extract_review_items(reviews, menu, fcfg["extract"])
    feats = customer_features(reviews, items, menu, space)
    assert feats.loc["u1", "n_items"] == 2 and feats.loc["u1", "avg_price_vnd"] == 150000
    assert feats.loc["u1", "share_dine_in"] == 1.0 and feats.loc["u1", "avg_group_size"] == 2
    assert feats.loc["u2", "combo_ratio"] == 1.0 and feats.loc["u2", "share_takeout"] == 1.0

    scaler = CustomerScaler().fit(feats)
    scaled = scaler.transform(feats)
    assert not scaled.isna().any().any()
    assert np.allclose(scaled.mean(), 0, atol=1e-9)


def test_build_end_to_end(tmp_path, fcfg):
    reviews = _reviews([
        {"review_id": "a", "reviewer_hash": "u1", "stars": 5, "text_vi": "Gà rán và khoai tây chiên ngon"},
        {"review_id": "b", "reviewer_hash": "u2", "stars": 2, "text_vi": "Mì ý nhạt, pepsi hết ga"},
        {"review_id": "c", "reviewer_hash": "u3", "stars": 5, "text_vi": "nhân viên dễ thương"},
    ])
    (tmp_path / "processed").mkdir()
    reviews.to_parquet(tmp_path / "processed" / "reviews_clean.parquet", index=False)

    stats = build_features("kfc", tmp_path, fcfg)
    assert stats["customers"] == 2 and stats["customers_train"] == 2
    assert stats["extraction"]["reviews_with_item"] == 2
    for f in ("item_vectors", "review_items", "customers", "customers_scaled"):
        assert (tmp_path / "features" / "kfc" / f"{f}.parquet").exists()
    assert (tmp_path / "models" / "kfc_features.joblib").exists()
    assert (tmp_path / "eval" / "kfc_extraction_sample.csv").exists()
