"""Bước 2: menu + bộ tag cố định -> vector món.

Hai kiểu vector (config/features.yaml, `item_vector`):
- binary (mặc định): 1 nếu món có tag, 0 nếu không. Dễ đọc; vector khách thành "tỷ lệ khen ròng" theo từng tag.
- idf_l2: nhân IDF (tag phổ biến nhẹ hơn) rồi chuẩn hóa độ dài về 1.
IDF luôn được tính và lưu trong TagSpace để bước chấm điểm gợi ý có thể dùng làm trọng số.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .config import PROJECT_ROOT

log = logging.getLogger(__name__)

FEATURES_CONFIG = PROJECT_ROOT / "config" / "features.yaml"
MENU_DIR = PROJECT_ROOT / "config" / "menus"
TAGGED_GROUPS = ("loai", "dam", "vi")  # nhập tay trong menu; hinh_thuc và gia được suy ra


def load_feature_config(path: Path = FEATURES_CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def split_list(value) -> list[str]:
    if not isinstance(value, str):
        return []
    return [v.strip() for v in value.split("|") if v.strip()]


def price_band(price: float, bands: dict) -> str:
    if price < bands["re_max"]:
        return "re"
    if price < bands["trung_binh_max"]:
        return "trung_binh"
    return "cao"


def tag_vocabulary(fcfg: dict) -> list[str]:
    """Thứ tự cột cố định của không gian tag: 'nhóm:tag'."""
    return [f"{group}:{tag}" for group, tags in fcfg["tags"].items() for tag in tags]


def item_tags(row: pd.Series, fcfg: dict) -> list[str]:
    tags = [f"{g}:{t}" for g in TAGGED_GROUPS for t in split_list(row[g])]
    tags.append(f"hinh_thuc:{row['group']}")
    tags.append(f"gia:{price_band(row['price_vnd'], fcfg['price_bands_vnd'])}")
    return tags


def load_menu(chain: str, fcfg: dict, menu_dir: Path = MENU_DIR) -> pd.DataFrame:
    path = menu_dir / f"{chain}.csv"
    if not path.exists():
        raise SystemExit(f"Chưa có menu {path}")
    menu = pd.read_csv(path, encoding="utf-8")
    if menu["item_id"].duplicated().any():
        raise ValueError(f"item_id trùng: {menu.loc[menu['item_id'].duplicated(), 'item_id'].tolist()}")

    vocab = set(tag_vocabulary(fcfg))
    menu["tags"] = menu.apply(lambda r: item_tags(r, fcfg), axis=1)
    errors = [(r.item_id, t) for r in menu.itertuples() for t in r.tags if t not in vocab]
    if errors:
        raise ValueError(f"Tag không có trong features.yaml (bộ tag cố định): {errors}")
    for r in menu.itertuples():
        if not 3 <= len(r.tags) <= 9:  # combo gồm nhiều loại món nên được phép nhiều tag hơn
            log.warning("Món %s có %d tag", r.item_id, len(r.tags))
    menu["alias_list"] = menu.apply(lambda r: list(dict.fromkeys([r["name"], *split_list(r["aliases"])])), axis=1)
    menu["is_combo"] = menu["group"].str.startswith("combo")
    menu["chain"] = chain
    return menu


@dataclass
class TagSpace:
    tag_names: list[str]
    idf: np.ndarray            # (n_tags,), luôn có để dùng làm trọng số khi chấm điểm
    item_ids: list[str]
    item_matrix: np.ndarray    # (n_items, n_tags): 0/1 nếu mode=binary, IDF + L2 nếu mode=idf_l2
    mode: str = "binary"

    def item_vector(self, item_id: str) -> np.ndarray:
        return self.item_matrix[self.item_ids.index(item_id)]

    def vectorize_tags(self, tags: list[str]) -> np.ndarray:
        """Dùng cho món mới: admin chọn tag -> có vector ngay, không cần huấn luyện lại."""
        return _encode(np.array([[1.0 if t in tags else 0.0 for t in self.tag_names]]), self.idf, self.mode)[0]

    def to_frame(self) -> pd.DataFrame:
        df = pd.DataFrame(self.item_matrix, columns=self.tag_names)
        df.insert(0, "item_id", self.item_ids)
        return df


ITEM_VECTOR_MODES = ("binary", "idf_l2")


def _encode(multi_hot: np.ndarray, idf: np.ndarray, mode: str) -> np.ndarray:
    if mode == "binary":
        return multi_hot.copy()
    if mode == "idf_l2":
        weighted = multi_hot * idf
        norms = np.linalg.norm(weighted, axis=1, keepdims=True)
        return np.divide(weighted, norms, out=np.zeros_like(weighted), where=norms > 0)
    raise ValueError(f"item_vector phải là một trong {ITEM_VECTOR_MODES}, nhận '{mode}'")


def build_tag_space(menu: pd.DataFrame, fcfg: dict) -> TagSpace:
    names = tag_vocabulary(fcfg)
    index = {t: i for i, t in enumerate(names)}
    multi_hot = np.zeros((len(menu), len(names)))
    for row, tags in enumerate(menu["tags"]):
        for t in tags:
            multi_hot[row, index[t]] = 1.0

    # IDF làm mượt (giống sklearn): tag xuất hiện ở mọi món có trọng số thấp nhất; tag không dùng vẫn hữu hạn.
    n = len(menu)
    df_t = multi_hot.sum(axis=0)
    idf = np.log((1 + n) / (1 + df_t)) + 1.0

    mode = fcfg.get("item_vector", "binary")
    return TagSpace(names, idf, menu["item_id"].tolist(), _encode(multi_hot, idf, mode), mode)
