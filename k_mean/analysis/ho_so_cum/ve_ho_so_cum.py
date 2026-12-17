"""Vẽ bảng nhiệt tỷ lệ % món thuộc từng nhóm trong 7 cụm k-means"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[2]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from k_mean import model as M

m = M.trained()
prof = M.segment_profile(m)
cols = [f"{M.GROUP_LABEL[g]} (%)" for g in M.GROUPS]
data = prof[cols].values

fig, ax = plt.subplots(figsize=(11, 4.6), dpi=200)
ax.imshow(data, cmap="Reds", vmin=0, vmax=100, aspect="auto")
ax.set_xticks(range(len(cols)),
              ["Ăn kèm (khoai, gà viên, salad)" if g == "an_kem" else M.GROUP_LABEL[g] for g in M.GROUPS],
              rotation=25, ha="right", fontsize=10)
ax.set_yticks(range(len(prof)), [f"{s} ({n})" for s, n in zip(prof.index, prof["Số khách"])], fontsize=10)
for i in range(data.shape[0]):
    for j in range(data.shape[1]):
        v = data[i, j]
        ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=9, color="white" if v > 55 else "#2b2d42")
ax.set_xlabel("Nhóm món", fontsize=11, labelpad=6)
ax.set_ylabel("Cụm (số khách)", fontsize=11)
for s in ax.spines.values():
    s.set_visible(False)
ax.tick_params(length=0)
fig.tight_layout()

(OUT / "bieu_do").mkdir(exist_ok=True)
fig.savefig(OUT / "bieu_do" / "ho_so_cum.png", facecolor="white")
prof[["Số khách"] + cols].round(1).to_csv(OUT / "ho_so_cum.csv", encoding="utf-8-sig")
print(prof[cols].round(0).to_string())
print("Đã lưu", OUT / "bieu_do" / "ho_so_cum.png")
