"""So sánh K-Prototypes (K = 6, mô hình app dùng trước đây) với K-Means (K = 7, mô hình app đang dùng) trên dữ liệu cụm khẩu vị (data/taste/).

Cùng 206 khách và cùng đặc trưng với k_mean/model.py:
- K-Prototypes: 10 cột số (đã chuẩn hóa, cắt ±4) + 2 cột phân loại (món đi kèm chính, kênh mua) giữ nguyên.
- K-Means: 10 cột số như trên + 2 cột phân loại đổi sang one-hot.
Mỗi cách, mỗi K chạy 10 hạt giống (5 lần khởi tạo mỗi hạt giống), giữ lần có cost / inertia nhỏ nhất.

Chạy từ thư mục gốc dự án:
    venv\\Scripts\\python analysis\\so_sanh_kmeans_kprototypes\\so_sanh.py
Kết quả ghi vào thư mục này: so_sanh.xlsx (mỗi bảng một sheet), so_sanh.md, các file CSV
và biểu đồ trong bieu_do/.
"""
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]  # thư mục gốc dự án
sys.path.insert(0, str(ROOT))

import gower
import numpy as np
import pandas as pd
from kmodes.kprototypes import KPrototypes
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score, silhouette_score

from k_mean import model as S

SEEDS = range(10)
K_RANGE = range(2, 11)
K_KP, K_KM = 6, 7

model = S.trained()
cus = model.customers
Xn = S._encode(model.scaler, cus[S.NUM_COLS])
cat = cus[S.CAT_COLS].astype(str)
X_km = np.hstack([Xn, pd.get_dummies(cat).to_numpy(float)])
X_kp = np.column_stack([Xn, cat.to_numpy()]).astype(object)
CAT_IDX = [Xn.shape[1], Xn.shape[1] + 1]
G = pd.DataFrame(Xn, columns=[f"n{i}" for i in range(Xn.shape[1])])
for col in S.CAT_COLS:
    G[col] = pd.Series(cat[col].to_numpy(), dtype=object)
D = gower.gower_matrix(G, cat_features=[False] * Xn.shape[1] + [True] * len(S.CAT_COLS))


def fit_kp(k, seed):
    r = KPrototypes(n_clusters=k, init="Cao", n_init=5, random_state=seed).fit(X_kp, categorical=CAT_IDX)
    return r.cost_, r.labels_


def fit_km(k, seed):
    r = KMeans(k, n_init=5, random_state=seed).fit(X_km)
    return r.inertia_, r.labels_


def evaluate(fit, k):
    runs = [fit(k, s) for s in SEEDS]
    labels = min(runs, key=lambda r: r[0])[1]
    stability = np.mean([adjusted_rand_score(runs[i][1], runs[j][1])
                         for i in range(len(runs)) for j in range(i + 1, len(runs))])
    sizes = np.bincount(labels, minlength=k)
    return labels, {"Silhouette (Gower) ↑": silhouette_score(D, labels, metric="precomputed"),
                    "Davies–Bouldin ↓": davies_bouldin_score(Xn, labels),
                    "Calinski–Harabasz ↑": calinski_harabasz_score(Xn, labels),
                    "Độ ổn định (ARI 10 lần chạy) ↑": stability,
                    "Cụm nhỏ nhất (khách)": int(sizes.min()),
                    "Cụm nhỏ nhất (%)": sizes.min() / len(labels) * 100}


# ---------- Bảng 3: chỉ số theo K cho cả hai cách ----------
by_k, labels, seconds = [], {}, {}
for name, fit in (("K-Prototypes", fit_kp), ("K-Means", fit_km)):
    t0 = time.time()
    for k in K_RANGE:
        lab, met = evaluate(fit, k)
        labels[(name, k)] = lab
        by_k.append({"Thuật toán": name, "K": k, **met})
    seconds[name] = time.time() - t0
by_k = pd.DataFrame(by_k)

# ---------- Bảng 1: chỉ số K-Prototypes K = 6 và K-Means K = 7 ----------
kp = by_k[(by_k["Thuật toán"] == "K-Prototypes") & (by_k.K == K_KP)].iloc[0]
km = by_k[(by_k["Thuật toán"] == "K-Means") & (by_k.K == K_KM)].iloc[0]
better_low = {"Davies–Bouldin ↓"}
rows = []
for col in ["Silhouette (Gower) ↑", "Davies–Bouldin ↓", "Calinski–Harabasz ↑", "Độ ổn định (ARI 10 lần chạy) ↑",
            "Cụm nhỏ nhất (khách)", "Cụm nhỏ nhất (%)"]:
    a, b = kp[col], km[col]
    win = "Ngang nhau" if round(a, 3) == round(b, 3) else (
        "K-Prototypes" if (a < b) == (col in better_low) else "K-Means")
    rows.append({"Tiêu chí": col, f"K-Prototypes (K = {K_KP})": round(a, 3), f"K-Means (K = {K_KM})": round(b, 3),
                 "Bên tốt hơn": win})
rows += [
    {"Tiêu chí": f"Thời gian chạy (K = 2…10, mỗi K {len(SEEDS)} lần, giây)",
     f"K-Prototypes (K = {K_KP})": round(seconds["K-Prototypes"], 1), f"K-Means (K = {K_KM})": round(seconds["K-Means"], 1),
     "Bên tốt hơn": "K-Means"},
    {"Tiêu chí": "Dữ liệu đầu vào", f"K-Prototypes (K = {K_KP})": "Số + phân loại dùng trực tiếp",
     f"K-Means (K = {K_KM})": "Phải đổi cột phân loại sang one-hot", "Bên tốt hơn": "K-Prototypes"},
    {"Tiêu chí": "Giống nhau giữa hai cách chia (ARI)",
     f"K-Prototypes (K = {K_KP})": round(adjusted_rand_score(labels[("K-Prototypes", K_KP)], labels[("K-Means", K_KM)]), 2),
     f"K-Means (K = {K_KM})": "", "Bên tốt hơn": ""},
]
metrics = pd.DataFrame(rows)

# ---------- Bảng 2: các cụm ----------
tags = S.load_tags()
reviews = S.read_table(S.DATA_DIR / "review_items.csv")
liked = reviews[(reviews.weight >= 0) & reviews.reviewer_hash.isin(cus.reviewer_hash)]
known = liked[liked.item_id.isin(tags.index)]
cust_tags = (tags.loc[known.item_id].set_index(known.reviewer_hash.to_numpy()).groupby(level=0).mean()
             .reindex(cus.reviewer_hash).fillna(0.0))
overall = cust_tags.mean()
names = S.read_table(S.MENU_FILE).set_index("item_id")["name"]


def describe(lab, k):
    mask = lab == k
    sub = cus[mask]
    prof = cust_tags[mask].mean()
    lift = prof / overall.replace(0, np.nan)
    fav = sorted([t for t in tags.columns if not t.startswith(S.FAV_SKIP)
                  and prof[t] >= S.FAV_MIN and lift.get(t, 0) >= S.FAV_LIFT], key=lambda t: -lift[t])[:S.FAV_MAX]
    groups = (sub[S.GROUPS].mean() * 100).round(0)
    top = liked[liked.reviewer_hash.isin(sub.reviewer_hash)].item_id.value_counts(normalize=True).head(4)
    return {"Số khách": len(sub), "Tỷ lệ (%)": round(len(sub) / len(cus) * 100, 1),
            "Số món TB": round(sub.n_mon.mean(), 1),
            "Nhóm món nổi bật": ", ".join(f"{S.GROUP_LABEL[g]} {int(v)}%" for g, v in groups.sort_values(ascending=False).items() if v >= 8),
            "Món hay nhắc": ", ".join(f"{names.get(i, i)} {v:.0%}" for i, v in top.items()),
            "Tag yêu thích": ", ".join(S.TAG_LABEL.get(t, t) for t in fav)}


# Tên cụm K-Prototypes K = 6 (tên dùng trước khi app chuyển sang K-Means): ghép cụm với đặc trưng nổi bật
from scipy.optimize import linear_sum_assignment
KP_KEYS = {"Hội Hảo Ngọt": "trang_mieng", "Hội Khoai Giòn": "an_kem", "Hội Mê Cay": "ga_cay",
           "Hội Mì Ý": "mi_y", "Hội Burger": "burger", "Hội Ăn Thả Ga": "n_mon"}
KP_ORDER = list(KP_KEYS)
_raw = labels[("K-Prototypes", K_KP)]
_cent = np.array([Xn[_raw == k].mean(axis=0) for k in range(K_KP)])
_r, _c = linear_sum_assignment(-_cent[:, [S.NUM_COLS.index(v) for v in KP_KEYS.values()]])
kp_lab = np.array([dict(zip(_r, (KP_ORDER[i] for i in _c)))[k] for k in _raw])
# K-Means K = 7: dùng đúng tên cụm của mô hình app (cùng cấu hình, cùng hạt giống)
km_lab = cus["Segment"].astype(str).to_numpy()
assert adjusted_rand_score(km_lab, labels[("K-Means", K_KM)]) > 0.999, "K-Means trong script khác mô hình của app"
KM_ORDER = list(S.SEGMENT_ORDER)
cross = pd.crosstab(pd.Series(km_lab, name="K-Means"), pd.Series(kp_lab, name="K-Prototypes"))
clusters = []
for seg in KP_ORDER:
    d = describe(kp_lab, seg)
    clusters.append({"Thuật toán": f"K-Prototypes (K = {K_KP})", "Cụm": seg, **d, "Ứng với cụm bên kia": ""})
for k in KM_ORDER:
    d = describe(km_lab, k)
    match = ", ".join(f"{s} ({n})" for s, n in cross.loc[k].sort_values(ascending=False).items() if n > 0)
    clusters.append({"Thuật toán": f"K-Means (K = {K_KM})", "Cụm": k, **d, "Ứng với cụm bên kia": match})
clusters = pd.DataFrame(clusters)
cross = cross.reindex(index=KM_ORDER, columns=KP_ORDER, fill_value=0)
cross.index = [f"K-Means: {i}" for i in cross.index]

def md(df, index=False):
    """Bảng Markdown (không cần thư viện tabulate)."""
    df = df.reset_index() if index else df
    head = "| " + " | ".join(map(str, df.columns)) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(str(v) for v in row) + " |\n" for row in df.itertuples(index=False))


# ---------- Ghi file ----------
by_k_out = by_k.round(3)
with pd.ExcelWriter(OUT / "so_sanh.xlsx") as xw:
    metrics.to_excel(xw, sheet_name="1. Chi so", index=False)
    clusters.to_excel(xw, sheet_name="2. Cac cum", index=False)
    cross.to_excel(xw, sheet_name="3. Doi chieu cum")
    by_k_out.to_excel(xw, sheet_name="4. Chi so theo K", index=False)
    for ws in xw.book.worksheets:
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col) + 2))
metrics.to_csv(OUT / "1_chi_so.csv", index=False, encoding="utf-8-sig")
clusters.to_csv(OUT / "2_cac_cum.csv", index=False, encoding="utf-8-sig")
cross.to_csv(OUT / "3_doi_chieu_cum.csv", encoding="utf-8-sig")
by_k_out.to_csv(OUT / "4_chi_so_theo_k.csv", index=False, encoding="utf-8-sig")
with open(OUT / "so_sanh.md", "w", encoding="utf-8") as f:
    f.write(f"# So sánh K-Prototypes (K = {K_KP}) và K-Means (K = {K_KM})\n\n"
            f"{len(cus)} khách của dữ liệu cụm khẩu vị (data/taste/); mỗi cách, mỗi K chạy {len(SEEDS)} hạt giống, "
            "giữ lần có cost / inertia nhỏ nhất. Tạo bởi `so_sanh.py`.\n\n")
    f.write("## 1. Chỉ số đánh giá\n\n" + md(metrics) + "\n\n")
    f.write("## 2. Các cụm\n\n" + md(clusters) + "\n\n")
    f.write("## 3. Đối chiếu cụm (số khách)\n\n" + md(cross.rename_axis("K-Means / K-Prototypes"), index=True) + "\n\n")
    f.write("## 4. Chỉ số theo K\n\n" + md(by_k_out) + "\n")
# ---------- Biểu đồ ----------
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FIG = OUT / "bieu_do"
FIG.mkdir(exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
COLOR = {"K-Prototypes": "#d62828", "K-Means": "#2a78d6"}
PICK = {"K-Prototypes": K_KP, "K-Means": K_KM}
figs = []

# Hình 1: bốn chỉ số theo K, đánh dấu K được chọn của mỗi cách
fig, axs = plt.subplots(2, 2, figsize=(9, 6))
for ax, col in zip(axs.flat, ["Silhouette (Gower) ↑", "Davies–Bouldin ↓", "Calinski–Harabasz ↑",
                              "Độ ổn định (ARI 10 lần chạy) ↑"]):
    for name, marker in (("K-Prototypes", "o"), ("K-Means", "s")):
        d = by_k[by_k["Thuật toán"] == name]
        ax.plot(d.K, d[col], marker=marker, color=COLOR[name], lw=2, ms=5, label=name)
        sel = d[d.K == PICK[name]]
        ax.plot(sel.K, sel[col], marker=marker, ms=13, mfc="none", mec=COLOR[name], mew=2)
    ax.set_title(col); ax.set_xticks(list(K_RANGE)); ax.set_xlabel("Số cụm K"); ax.grid(axis="y", color="#e5e5e5")
axs[0, 0].legend(frameon=False)
fig.suptitle(f"Chỉ số theo K (ô đánh dấu: K-Prototypes K = {K_KP}, K-Means K = {K_KM})")
fig.tight_layout(); figs.append("1_chi_so_theo_k.png"); fig.savefig(FIG / figs[-1], dpi=200); plt.close(fig)

# Hình 2: so sánh trực tiếp các chỉ số của hai mô hình được chọn
cols = ["Silhouette (Gower) ↑", "Davies–Bouldin ↓", "Calinski–Harabasz ↑", "Độ ổn định (ARI 10 lần chạy) ↑"]
fig, axs = plt.subplots(1, 4, figsize=(11, 3.4))
for ax, col in zip(axs, cols):
    vals = [kp[col], km[col]]
    bars = ax.bar([f"K-Proto\nK={K_KP}", f"K-Means\nK={K_KM}"], vals, color=[COLOR["K-Prototypes"], COLOR["K-Means"]], width=0.6)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.3g}", ha="center", va="bottom", fontsize=9)
    ax.set_title(col, fontsize=9); ax.set_ylim(0, max(vals) * 1.2)
fig.tight_layout(); figs.append("2_chi_so_hai_mo_hinh.png"); fig.savefig(FIG / figs[-1], dpi=200); plt.close(fig)

# Hình 3: kích thước cụm
fig, axs = plt.subplots(1, 2, figsize=(11, 3.8))
kp_sizes = pd.Series(kp_lab).value_counts().reindex(KP_ORDER)
km_sizes = pd.Series(km_lab).value_counts().reindex(KM_ORDER)
for ax, sizes, name in ((axs[0], kp_sizes, f"K-Prototypes (K = {K_KP})"),
                        (axs[1], km_sizes, f"K-Means (K = {K_KM})")):
    ax.barh(list(sizes.index)[::-1], list(sizes.values)[::-1], color=COLOR[name.split(" (")[0]])
    for y, v in enumerate(list(sizes.values)[::-1]):
        ax.text(v + 0.5, y, f"{v} ({v / len(cus):.0%})", va="center", fontsize=9)
    ax.axvline(len(cus) * 0.08, color="gray", ls="--", lw=1); ax.set_title(name); ax.set_xlabel("Số khách (vạch: 8%)")
    ax.set_xlim(0, sizes.max() * 1.3)
fig.tight_layout(); figs.append("3_kich_thuoc_cum.png"); fig.savefig(FIG / figs[-1], dpi=200); plt.close(fig)

# Hình 4: hồ sơ nhóm món của từng cụm
glabels = [S.GROUP_LABEL[g].replace(" (ăn kèm)", "") for g in S.GROUPS]
kp_prof = cus.groupby(kp_lab)[S.GROUPS].mean().reindex(KP_ORDER) * 100
km_prof = cus.groupby(km_lab)[S.GROUPS].mean().reindex(KM_ORDER) * 100
fig, axs = plt.subplots(2, 1, figsize=(10, 7.5))
for ax, prof, ylab, title in ((axs[0], kp_prof, list(kp_prof.index), f"K-Prototypes (K = {K_KP})"),
                              (axs[1], km_prof, list(km_prof.index), f"K-Means (K = {K_KM})")):
    im = ax.imshow(prof.values, cmap="Blues", aspect="auto", vmin=0, vmax=90)
    ax.set_yticks(range(len(ylab))); ax.set_yticklabels([f"{y} ({n})" for y, n in zip(ylab, (kp_sizes if ax is axs[0] else km_sizes).values)])
    ax.set_xticks(range(len(glabels))); ax.set_xticklabels(glabels, rotation=25, ha="right")
    for i in range(prof.shape[0]):
        for j in range(prof.shape[1]):
            v = prof.values[i, j]
            ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8, color="white" if v > 50 else "black")
    ax.set_title(f"{title}: % món mỗi nhóm trong các lượt nhắc")
fig.tight_layout(); figs.append("4_ho_so_cum.png"); fig.savefig(FIG / figs[-1], dpi=200); plt.close(fig)

# Hình 5: đối chiếu khách giữa hai cách chia
fig, ax = plt.subplots(figsize=(8, 4.8))
cm = cross
ax.imshow(cm.values, cmap="Greens", aspect="auto")
ax.set_xticks(range(cm.shape[1])); ax.set_xticklabels(cm.columns, rotation=20, ha="right")
ax.set_yticks(range(cm.shape[0])); ax.set_yticklabels(cm.index)
for i in range(cm.shape[0]):
    for j in range(cm.shape[1]):
        v = cm.values[i, j]
        if v:
            ax.text(j, i, v, ha="center", va="center", fontsize=9, color="white" if v > 25 else "black")
ax.set_xlabel(f"Cụm K-Prototypes (K = {K_KP})"); ax.set_title("Số khách chung giữa hai cách chia")
fig.tight_layout(); figs.append("5_doi_chieu_cum.png"); fig.savefig(FIG / figs[-1], dpi=200); plt.close(fig)

with open(OUT / "so_sanh.md", "a", encoding="utf-8") as f:
    f.write("\n## Biểu đồ\n\n" + "".join(f"![{p}](bieu_do/{p})\n\n" for p in figs))

print("Đã ghi:", ", ".join(p.name for p in sorted(OUT.iterdir()) if p.suffix in (".xlsx", ".md", ".csv")))
