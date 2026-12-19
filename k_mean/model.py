"""Phân khúc khách hàng theo khẩu vị (K-Means, 7 cụm) và tag yêu thích của từng cụm."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from scipy.optimize import linear_sum_assignment
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "taste"
MENU_FILE = ROOT / "data" / "menu.csv"

K = 7
SEEDS = range(10)
N_INIT = 5
MIN_MENTIONS = 2
CLIP = 4.0
# Tag yêu thích: điểm trong cụm >= FAV_MIN và >= FAV_LIFT lần mức chung
FAV_LIFT = 1.3
FAV_MIN = 0.10
FAV_MAX = 4
FAV_SKIP = ("hinh_thuc:", "gia:", "loai:nuoc")  # tag món nào / combo nào cũng có

GROUPS = ["ga_truyen_thong", "ga_cay", "burger", "com", "mi_y", "an_kem", "trang_mieng", "nuoc", "combo"]
GROUP_LABEL = {"ga_truyen_thong": "Gà rán truyền thống", "ga_cay": "Gà cay", "burger": "Burger", "com": "Cơm",
               "mi_y": "Mì Ý", "an_kem": "Khoai, gà viên, salad (ăn kèm)", "trang_mieng": "Tráng miệng",
               "nuoc": "Nước uống", "combo": "Combo"}
SELECTABLE_GROUPS = GROUPS[:-1]
ONLY_CHICKEN = "chi_ga_ran"
NUM_COLS = GROUPS + ["n_mon"]
CAT_COLS = ["mon_kem"]
CAT_VALUES = {"mon_kem": [g for g in GROUPS if g != "ga_truyen_thong"] + [ONLY_CHICKEN]}

TAG_LABEL = {
    "loai:ga": "gà", "loai:burger": "burger", "loai:com": "cơm", "loai:mi_y": "mì Ý", "loai:an_kem": "món ăn kèm",
    "loai:nuoc": "nước uống", "loai:trang_mieng": "tráng miệng", "dam:ga": "nhân gà", "dam:bo": "nhân bò",
    "dam:tom": "nhân tôm", "dam:ca": "nhân cá", "dam:khong": "không thịt", "vi:cay": "vị cay",
    "vi:pho_mai": "vị phô mai", "vi:sot_ngot": "sốt ngọt", "vi:bo_toi": "bơ tỏi", "vi:truyen_thong": "vị truyền thống",
    "hinh_thuc:mon_le": "món lẻ", "hinh_thuc:combo_1": "combo 1 người", "hinh_thuc:combo_nhom": "phần nhóm",
    "gia:re": "giá rẻ", "gia:trung_binh": "giá trung bình", "gia:cao": "giá cao",
}

# Tên cụm -> đặc trưng nổi bật của tâm cụm
SEGMENT_KEYS = {"Hội Hảo Ngọt": "trang_mieng", "Hội Gà Rán Chính Hiệu": "ga_truyen_thong", "Hội Khoai Giòn": "an_kem",
                "Hội Mê Cay": "ga_cay", "Hội Mì Ý": "mi_y", "Hội Burger": "burger", "Hội Ăn Thả Ga": "n_mon"}
SEGMENT_ORDER = list(SEGMENT_KEYS)
SEGMENT_CODE = {"Hội Hảo Ngọt": "TM", "Hội Gà Rán Chính Hiệu": "GR", "Hội Khoai Giòn": "AK", "Hội Mê Cay": "GC", "Hội Mì Ý": "MY",
                "Hội Burger": "BG", "Hội Ăn Thả Ga": "NM"}

STRATEGIES = {
    "Hội Hảo Ngọt": ["Gà rán kèm bánh trứng, kem (tráng miệng chiếm gần nửa món); hay chọn vị sốt ngọt.",
                         "Combo gà + tráng miệng, gợi ý thêm món tráng miệng khi thanh toán."],
    "Hội Gà Rán Chính Hiệu": ["Gần như chỉ gọi gà rán truyền thống (khoảng 86% món), ít món kèm.",
                              "Combo xoay quanh gà rán (nhiều miếng, gà quay, gà phi lê); thử giới thiệu thêm món ăn kèm."],
    "Hội Khoai Giòn": ["Gà rán luôn đi cùng khoai chiên và các món ăn kèm (khoai nghiền, salad, bắp cải).",
                    "Combo gà + khoai / món ăn kèm, giới thiệu món ăn kèm mới."],
    "Hội Mê Cay": ["Ưa vị cay: gà giòn cay, gà sốt cay.",
               "Combo có món cay; món cay mới (burger cay, cơm gà cay) nên giới thiệu cho nhóm này trước."],
    "Hội Mì Ý": ["Gà rán đi cùng mì Ý (sốt ngọt).", "Combo mì Ý + gà, thử các loại mì Ý khác."],
    "Hội Burger": ["Thích burger (gà, tôm, cay), hay kèm tráng miệng.", "Combo burger, burger mới."],
    "Hội Ăn Thả Ga": ["Mỗi lần gọi nhiều món nhất, có cả cơm gà; thường ăn tại quán theo nhóm.",
                      "Combo nhiều món / phần nhóm, cơm gà."],
}


@dataclass
class TasteModel:
    km: KMeans
    scaler: StandardScaler
    segment_names: dict        # nhãn cụm -> tên cụm
    customers: pd.DataFrame
    tags: list
    tag_profile: pd.DataFrame  # điểm trung bình từng tag theo cụm, thêm hàng "Chung"
    favorites: dict            # tên cụm -> [tag yêu thích]
    n_mon_median: float


def read_table(path):
    """Đọc CSV, tự nhận dấu phân cách "," hoặc ";" (file mở rồi lưu lại bằng Excel tiếng Việt thường đổi sang ";")."""
    with open(path, encoding="utf-8-sig") as fh:
        header = fh.readline()
    return pd.read_csv(path, sep=";" if header.count(";") > header.count(",") else ",", encoding="utf-8-sig")


def load_tags(path=DATA_DIR / "item_vectors.csv"):
    """Tag của từng món: DataFrame index = item_id, cột = tag (0/1)."""
    return read_table(path).set_index("item_id").astype(float)


def item_groups(menu=None, tags=None):
    """Nhóm món (GROUPS) của từng mã món trong menu, suy ra từ tag loai:* của món (không theo danh mục hiển thị,
    vd gà viên bày ở danh mục Gà giòn nhưng tag là món ăn kèm). Món chưa có tag thì suy theo danh mục."""
    menu = read_table(MENU_FILE) if menu is None else menu
    tags = load_tags() if tags is None else tags
    by_tag = {"loai:burger": "burger", "loai:com": "com", "loai:mi_y": "mi_y", "loai:an_kem": "an_kem",
              "loai:trang_mieng": "trang_mieng", "loai:nuoc": "nuoc"}
    by_category = {"Burger": "burger", "Cơm": "com", "Mì Ý": "mi_y", "Món thêm": "an_kem",
                   "Món phụ": "trang_mieng", "Thức uống": "nuoc"}
    out = {}
    for r in menu.itertuples():
        t = tags.loc[r.item_id] if r.item_id in tags.index else None
        if t is not None and t.get("loai:ga", 0) > 0:
            out[r.item_id] = "ga_cay" if t.get("vi:cay", 0) > 0 else "ga_truyen_thong"
        elif t is not None and any(t.get(k, 0) > 0 for k in by_tag):
            out[r.item_id] = next(g for k, g in by_tag.items() if t.get(k, 0) > 0)
        elif r.category == "Gà giòn":
            out[r.item_id] = "ga_truyen_thong"
        else:
            out[r.item_id] = by_category.get(r.category, "an_kem")
    return out


def group_of(item_id, groups):
    if item_id in groups:
        return groups[item_id]
    return "combo" if str(item_id).startswith("combo_") else None


def main_side(shares):
    """Nhóm món đi kèm chính: nhóm có tỷ lệ cao nhất, không tính gà truyền thống."""
    side = {g: shares.get(g, 0) for g in GROUPS if g != "ga_truyen_thong"}
    best = max(side, key=side.get)
    return best if side[best] > 0 else ONLY_CHICKEN


def _features(mentions, groups):
    """Bảng đặc trưng mỗi khách từ các lượt nhắc món (reviewer_hash, item_id)."""
    m = mentions.assign(g=mentions["item_id"].map(lambda i: group_of(i, groups))).dropna(subset=["g"])
    share = pd.crosstab(m["reviewer_hash"], m["g"], normalize="index").reindex(columns=GROUPS, fill_value=0.0)
    share["n_mon"] = m.groupby("reviewer_hash").size()
    share["mon_kem"] = [main_side(r) for r in share[GROUPS].to_dict("records")]
    return share


def _encode(model_scaler, num):
    return np.clip(model_scaler.transform(num), -CLIP, CLIP)


def _one_hot(cats):
    """One-hot (0/1) của các thuộc tính phân loại theo CAT_VALUES; None (không rõ) thì cả nhóm bằng 0."""
    return np.array([[1.0 if row.get(col) == v else 0.0 for col in CAT_COLS for v in CAT_VALUES[col]]
                     for row in cats], dtype=float)


def _matrix(scaler, num, cats):
    return np.hstack([_encode(scaler, num), _one_hot(cats)])


def _name_clusters(centroids_scaled):
    """Ghép cặp cụm - tên sao cho tổng giá trị (chuẩn hóa) của đặc trưng nổi bật là lớn nhất."""
    cols = [NUM_COLS.index(SEGMENT_KEYS[s]) for s in SEGMENT_ORDER]
    score = centroids_scaled[:, :len(NUM_COLS)][:, cols]
    rows, names = linear_sum_assignment(-score)
    return {int(r): SEGMENT_ORDER[c] for r, c in zip(rows, names)}


def train(data_dir=DATA_DIR):
    tags = load_tags(data_dir / "item_vectors.csv")
    groups = item_groups(tags=tags)
    reviews = read_table(data_dir / "review_items.csv")
    pos = reviews[reviews["weight"] >= 0]
    counts = pos.groupby("reviewer_hash").size()
    pos = pos[pos["reviewer_hash"].isin(counts[counts >= MIN_MENTIONS].index)]
    feat = _features(pos, groups)

    scaler = StandardScaler().fit(feat[NUM_COLS])
    X = _matrix(scaler, feat[NUM_COLS], feat[CAT_COLS].to_dict("records"))
    km = min((KMeans(n_clusters=K, n_init=N_INIT, random_state=s).fit(X) for s in SEEDS), key=lambda m: m.inertia_)
    names = _name_clusters(km.cluster_centers_)
    feat["Segment"] = pd.Categorical([names[int(c)] for c in km.labels_], categories=SEGMENT_ORDER, ordered=True)

    # Vector tag của khách = trung bình tag các món đã nhắc
    known = pos[pos["item_id"].isin(tags.index)]
    cust_tags = tags.loc[known["item_id"]].set_index(known["reviewer_hash"].to_numpy()).groupby(level=0).mean()
    cust_tags = cust_tags.reindex(feat.index).fillna(0.0)
    profile = cust_tags.groupby(feat["Segment"], observed=True).mean().reindex(SEGMENT_ORDER)
    overall = cust_tags.mean()
    profile.loc["Chung"] = overall
    favorites = {}
    for seg in SEGMENT_ORDER:
        lift = profile.loc[seg] / overall.replace(0, np.nan)
        ok = [t for t in tags.columns if not t.startswith(FAV_SKIP)
              and profile.loc[seg, t] >= FAV_MIN and lift.get(t, 0) >= FAV_LIFT]
        favorites[seg] = sorted(ok, key=lambda t: -lift[t])[:FAV_MAX]
    return TasteModel(km, scaler, names, feat.reset_index(), list(tags.columns), profile, favorites,
                      float(feat["n_mon"].median()))


@lru_cache(maxsize=1)
def trained():
    """Mô hình đã huấn luyện, dùng chung trong cả tiến trình (huấn luyện một lần, khoảng vài giây)."""
    return train()


def _customer_vector(model, shares, n_items=None):
    """Vector 19 cột (đã chuẩn hóa) của một khách từ tỷ lệ nhóm món; None nếu không có món nào."""
    total = sum(shares.get(g, 0) for g in GROUPS)
    if total <= 0:
        return None
    row = {g: shares.get(g, 0) / total for g in GROUPS}
    row["n_mon"] = model.n_mon_median if n_items is None else float(n_items)
    return _matrix(model.scaler, pd.DataFrame([row])[NUM_COLS], [{"mon_kem": main_side(row)}])


def predict_shares(model, shares, n_items=None):
    """Xếp một khách vào cụm có tâm gần nhất, từ tỷ lệ nhóm món ({nhóm: tỷ lệ}, tổng 1). Thiếu số món thì lấy
    trung vị. Trả về tên cụm, hoặc None nếu không có món nào."""
    x = _customer_vector(model, shares, n_items)
    return None if x is None else model.segment_names[int(model.km.predict(x)[0])]


def segment_distances(model, shares, n_items=None):
    """Khoảng cách Euclid từ một khách tới tâm từng cụm (Series tên cụm -> khoảng cách, gần nhất đứng đầu);
    None nếu không có món nào."""
    x = _customer_vector(model, shares, n_items)
    if x is None:
        return None
    return pd.Series({model.segment_names[i]: float(d) for i, d in enumerate(model.km.transform(x)[0])}).sort_values()


def segment_profile(model):
    """Bảng đặc điểm từng cụm: quy mô, tỷ lệ nhóm món (%), số món, tag yêu thích."""
    c = model.customers
    g = c.groupby("Segment", observed=True)
    out = pd.DataFrame({"Số khách": g.size(), "Tỷ lệ (%)": (g.size() / len(c) * 100).round(1)})
    for grp in GROUPS:
        out[f"{GROUP_LABEL[grp]} (%)"] = (g[grp].mean() * 100).round(0)
    out["Số món TB"] = g["n_mon"].mean().round(1)
    out["Tag yêu thích"] = [", ".join(TAG_LABEL.get(t, t) for t in model.favorites[s]) for s in out.index]
    return out.reindex(SEGMENT_ORDER)
