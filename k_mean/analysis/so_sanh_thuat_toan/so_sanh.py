"""So sánh K-Means (K = 7) với các thuật toán phân cụm khác và các chỉ số để chọn K cho K-Means"""
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.path.insert(0, str(ROOT))

import gower
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from kmodes.kprototypes import KPrototypes
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from sklearn.cluster import DBSCAN, AgglomerativeClustering, KMeans, MiniBatchKMeans
from sklearn.metrics import adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.neighbors import NearestNeighbors

from k_mean import model as S

K = S.K
SEEDS = range(10)
K_RANGE = range(2, 11)

model = S.trained()
cus = model.customers
Xn = S._encode(model.scaler, cus[S.NUM_COLS])
cat = cus[S.CAT_COLS].astype(str)
X = np.hstack([Xn, pd.get_dummies(cat).to_numpy(float)])
X_kp = np.column_stack([Xn, cat.to_numpy()]).astype(object)
CAT_IDX = list(range(Xn.shape[1], Xn.shape[1] + len(S.CAT_COLS)))
G = pd.DataFrame(Xn, columns=[f"n{i}" for i in range(Xn.shape[1])])
for col in S.CAT_COLS:
    G[col] = pd.Series(cat[col].to_numpy(), dtype=object)
D = gower.gower_matrix(G, cat_features=[False] * Xn.shape[1] + [True] * len(S.CAT_COLS))
N = len(cus)


def scores(labels):
    """Chỉ số chung; điểm nhiễu (-1) của DBSCAN không tính vào chỉ số."""
    labels = np.asarray(labels)
    keep = labels >= 0
    lab = labels[keep]
    k = len(set(lab))
    if k < 2:
        return {"Silhouette (Gower) ↑": np.nan, "Davies–Bouldin ↓": np.nan, "Calinski–Harabasz ↑": np.nan}
    return {"Silhouette (Gower) ↑": silhouette_score(D[np.ix_(keep, keep)], lab, metric="precomputed"),
            "Davies–Bouldin ↓": davies_bouldin_score(Xn[keep], lab),
            "Calinski–Harabasz ↑": calinski_harabasz_score(Xn[keep], lab)}


def stability(runs):
    return float(np.mean([adjusted_rand_score(runs[i], runs[j])
                          for i in range(len(runs)) for j in range(i + 1, len(runs))]))


# ---------- 1. Chọn K cho K-Means: Elbow (inertia) + Silhouette + DB + CH + ổn định + cụm nhỏ nhất ----------
rows = []
for k in K_RANGE:
    fits = [KMeans(k, n_init=S.N_INIT, random_state=s).fit(X) for s in SEEDS]
    best = min(fits, key=lambda m: m.inertia_)
    sizes = np.bincount(best.labels_, minlength=k)
    rows.append({"K": k, "Inertia (Elbow) ↓": best.inertia_, **scores(best.labels_),
                 "Độ ổn định (ARI) ↑": stability([f.labels_ for f in fits]),
                 "Cụm nhỏ nhất (khách)": int(sizes.min()), "Cụm nhỏ nhất (%)": sizes.min() / N * 100})
chon_k = pd.DataFrame(rows)
chon_k["Inertia giảm so với K-1 (%)"] = (-chon_k["Inertia (Elbow) ↓"].pct_change() * 100)
chon_k.round(3).to_csv(OUT / "chon_k.csv", index=False, encoding="utf-8-sig")
km_labels = min((KMeans(K, n_init=S.N_INIT, random_state=s).fit(X) for s in SEEDS),
                key=lambda m: m.inertia_).labels_


# ---------- 2. So sánh thuật toán ----------
def run(name, fit_many, note):
    t0 = time.time()
    runs = fit_many()
    secs = time.time() - t0
    labels = runs[0] if len(runs) == 1 else runs[-1]
    labels = np.asarray(labels)
    clusters = sorted(set(labels[labels >= 0]))
    sizes = [int((labels == c).sum()) for c in clusters]
    return {"Thuật toán": name, "Số cụm": len(clusters), **scores(labels),
            "Độ ổn định (ARI) ↑": "tất định" if len(runs) == 1 else round(stability(runs[:-1]), 3),
            "Cụm nhỏ nhất (khách)": min(sizes) if sizes else 0,
            "Cụm lớn nhất (%)": max(sizes) / N * 100 if sizes else 0,
            "Điểm nhiễu (khách)": int((labels < 0).sum()),
            "Giống K-Means K=7 (ARI)": adjusted_rand_score(km_labels, labels),
            "Thời gian (giây)": secs, "Ghi chú": note}, labels


def best_of(fits, cost):
    """Chạy 10 hạt giống: trả về list nhãn, nhãn tốt nhất (cost nhỏ nhất) để cuối list."""
    fits = list(fits)
    best = min(fits, key=cost)
    return [f.labels_ if hasattr(f, "labels_") else f[1] for f in fits] + [
        best.labels_ if hasattr(best, "labels_") else best[1]]


def gmm_runs():
    fits = [GaussianMixture(K, covariance_type="diag", n_init=3, random_state=s, reg_covar=1e-3).fit(X) for s in SEEDS]
    labs = [f.predict(X) for f in fits]
    best = int(np.argmin([f.bic(X) for f in fits]))
    return labs + [labs[best]]


def kp_runs():
    out = []
    for s in SEEDS:
        r = KPrototypes(n_clusters=K, init="Cao", n_init=5, random_state=s).fit(X_kp, categorical=CAT_IDX)
        out.append((r.cost_, r.labels_))
    return [o[1] for o in out] + [min(out, key=lambda o: o[0])[1]]


# DBSCAN: eps theo "khuỷu" của đồ thị khoảng cách tới láng giềng thứ min_samples (dò trong vùng phân vị 80–95)
MIN_SAMPLES = 5  # 206 khách: min_samples lớn (≈ số chiều = 19) làm gần hết khách thành 1 cụm / nhiễu
kdist = np.sort(NearestNeighbors(n_neighbors=MIN_SAMPLES).fit(X).kneighbors(X)[0][:, -1])
eps_grid = np.unique(np.quantile(kdist[kdist > 0], np.linspace(.2, .98, 60)))
db_best = max(((e, DBSCAN(eps=e, min_samples=MIN_SAMPLES).fit_predict(X)) for e in eps_grid),
              key=lambda t: (scores(t[1])["Silhouette (Gower) ↑"] if len(set(t[1][t[1] >= 0])) >= 2 else -1))
EPS = db_best[0]

BATCH = 32  # 206 khách: lô mặc định 1024 > số khách sẽ thành K-Means thường
results, all_labels = [], {}
for name, fit_many, note in [
    (f"K-Means (K = {K}) – đang dùng", lambda: best_of(
        (KMeans(K, n_init=S.N_INIT, random_state=s).fit(X) for s in SEEDS), lambda m: m.inertia_),
     "Nhanh, tâm cụm dễ giải thích, xếp khách mới bằng tâm gần nhất"),
    (f"Mini-batch K-Means (K = {K}, b = {BATCH})", lambda: best_of(
        (MiniBatchKMeans(K, batch_size=BATCH, n_init=S.N_INIT, random_state=s).fit(X) for s in SEEDS),
        lambda m: m.inertia_),
     "Mỗi vòng chỉ dùng một lô nhỏ khách để cập nhật tâm; nhanh trên dữ liệu lớn"),
    (f"K-Prototypes (K = {K})", kp_runs, "Dùng thẳng cột phân loại; chậm, kém ổn định hơn"),
    (f"Hierarchical Ward (K = {K})", lambda: [AgglomerativeClustering(K, linkage="ward").fit_predict(X)],
     "Tất định; không có tâm để xếp khách mới, phải huấn luyện lại"),
    (f"Hierarchical average + Gower (K = {K})", lambda: [fcluster(linkage(squareform(D, checks=False), "average"),
                                                                    K, criterion="maxclust") - 1],
     "Xử lý được dữ liệu hỗn hợp; dễ dồn khách vào một cụm lớn"),
    (f"Gaussian Mixture (K = {K})", gmm_runs, "Cụm mềm (xác suất); nhiều tham số so với 206 khách"),
    (f"DBSCAN (eps = {EPS:.2f}, min_samples = {MIN_SAMPLES})",
     lambda: [db_best[1]], "Không cần K nhưng nhạy eps; bỏ một phần khách thành nhiễu"),
]:
    r, lab = run(name, fit_many, note)
    results.append(r)
    all_labels[name] = lab
cmp = pd.DataFrame(results)
cmp.round(3).to_csv(OUT / "so_sanh.csv", index=False, encoding="utf-8-sig")

# ---------- 3. Biểu đồ ----------
FIG = OUT / "bieu_do"
FIG.mkdir(exist_ok=True)
plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": .3, "font.size": 10})
RED, BLUE = "#d62828", "#2a78d6"

fig, axes = plt.subplots(2, 3, figsize=(13, 7))
for ax, col, title, ylabel in zip(axes.flat,
                          ["Inertia (Elbow) ↓", "Silhouette (Gower) ↑", "Davies–Bouldin ↓", "Calinski–Harabasz ↑",
                           "Độ ổn định (ARI) ↑", "Cụm nhỏ nhất (khách)"],
                          ["Elbow: inertia", "Silhouette (Gower) – cao tốt", "Davies–Bouldin – thấp tốt",
                           "Calinski–Harabasz – cao tốt", "Độ ổn định 10 lần chạy (ARI)", "Cụm nhỏ nhất (khách)"],
                          ["Inertia", "Silhouette", "Chỉ số Davies–Bouldin", "Chỉ số Calinski–Harabasz", "ARI trung bình",
                           "Số khách của cụm nhỏ nhất"]):
    ax.plot(chon_k.K, chon_k[col], "-o", color=BLUE, lw=2)
    v = chon_k.loc[chon_k.K == K, col].iloc[0]
    ax.plot([K], [v], "o", color=RED, ms=11, zorder=5)
    ax.annotate(f"k = {K}", (K, v), textcoords="offset points", xytext=(8, 8), color=RED, fontweight="bold")
    ax.set_title(title)
    ax.set_xticks(list(K_RANGE))
    ax.set_xlabel("Số cụm k")
    ax.set_ylabel(ylabel)
fig.suptitle("Chọn số cụm k cho k-means (206 khách)", fontsize=13, fontweight="bold")
fig.tight_layout()
fig.savefig(FIG / "1_chon_k.png")
plt.close(fig)

short = [n.split(" (")[0].replace(" – đang dùng", "").replace("K-Means", "k-means") for n in cmp["Thuật toán"]]
fig, axes = plt.subplots(1, 3, figsize=(14, 4.6))
for ax, col in zip(axes, ["Silhouette (Gower) ↑", "Davies–Bouldin ↓", "Calinski–Harabasz ↑"]):
    colors = [RED if i == 0 else "#9aa5b1" for i in range(len(cmp))]
    ax.barh(short, cmp[col], color=colors)
    for y, v in enumerate(cmp[col]):
        ax.text(v, y, f" {v:.2f}", va="center", fontsize=9)
    ax.set_title(col)
    ax.set_xlabel("Giá trị chỉ số")
    ax.invert_yaxis()
axes[0].set_ylabel("Thuật toán")
fig.suptitle("So sánh các thuật toán phân cụm trên cùng dữ liệu", fontsize=13, fontweight="bold")
fig.tight_layout()
fig.savefig(FIG / "2_so_sanh_thuat_toan.png")
plt.close(fig)

fig, ax = plt.subplots(figsize=(10, 4.8))
for i, (name, lab) in enumerate(all_labels.items()):
    sizes = sorted([int((lab == c).sum()) for c in set(lab[lab >= 0])], reverse=True)
    left = 0
    for j, s in enumerate(sizes):
        ax.barh(i, s, left=left, color=plt.cm.tab10(j % 10), edgecolor="white")
        left += s
    noise = int((lab < 0).sum())
    if noise:
        ax.barh(i, noise, left=left, color="#cfcfcf", edgecolor="white", hatch="//")
ax.set_yticks(range(len(all_labels)))
ax.set_yticklabels(short)
ax.invert_yaxis()
ax.set_xlabel("Số khách (xám gạch = nhiễu của DBSCAN)")
ax.set_ylabel("Thuật toán")
ax.set_title("Kích thước các cụm của từng thuật toán", fontweight="bold")
fig.tight_layout()
fig.savefig(FIG / "3_kich_thuoc_cum.png")
plt.close(fig)


# ---------- 4. Báo cáo markdown ----------
def md(df):
    df = df.copy()
    for c in df.columns:
        if df[c].dtype.kind == "f":
            df[c] = df[c].round(3)
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "\n".join("| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |"
                            for r in df.itertuples(index=False))


(OUT / "so_sanh.md").write_text(
    f"# Chọn K và so sánh thuật toán phân cụm\n\n{N} khách của dữ liệu cụm khẩu vị (data/taste/). Tạo bởi `so_sanh.py`.\n\n"
    f"## 1. Chỉ số theo K (K-Means)\n\n{md(chon_k)}\n\n"
    f"## 2. So sánh thuật toán\n\n{md(cmp)}\n\n"
    "![](bieu_do/1_chon_k.png)\n\n![](bieu_do/2_so_sanh_thuat_toan.png)\n\n![](bieu_do/3_kich_thuoc_cum.png)\n",
    encoding="utf-8")
print(chon_k.round(3).to_string())
print(cmp.drop(columns="Ghi chú").round(3).to_string())
