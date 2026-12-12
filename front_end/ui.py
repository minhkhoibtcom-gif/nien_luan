"""Giao diện cửa hàng đồ ăn nhanh FASTBITE (tên giả định của đồ án): tông đỏ - vàng, thanh trên cùng có logo,
banner, thẻ món, thẻ combo, chân trang. Bố cục theo web bán sữa La Che Fresca (đồ án CT275).

Các khối Streamlit được đặt key (st.container(key=...)) để CSS nhắm đúng lớp .st-key-<key>.
"""
import base64
import html
import io
import mimetypes
import re
from functools import lru_cache
from pathlib import Path

import streamlit as st
from PIL import Image

from back_end import combos
from back_end import db
from back_end import reviews
from back_end.menu import CATEGORY_ICON, GROUP_ICON, MENU_SOURCE, image_path, list_price

ASSETS = Path(__file__).resolve().parent / "assets"
LOGO = ASSETS / "logo.png"
SITE_NAME = "FASTBITE"
SLOGAN = "Đồ ăn nhanh ngon, giao nhanh cho mọi nhà."

# Bảng màu (khớp .streamlit/config.toml)
RED = "#d62828"
RED_DARK = "#9d0208"
YELLOW = "#f6aa1c"
CREAM = "#fff3e0"
INK = "#2b2d42"

CSS = f"""
<style>
/* Ẩn thanh header mặc định của Streamlit (vẽ đè một đường kẻ ngang lên thanh menu) */
header[data-testid="stHeader"], [data-testid="stDecoration"] {{ display: none; }}
.block-container {{ padding-top: 1.5rem; max-width: 1200px; }}
/* Ẩn dòng "Press Enter to submit form" và bộ đếm ký tự dưới ô nhập */
[data-testid="InputInstructions"] {{ display: none !important; }}

/* Thanh trên cùng: container xếp ngang, các nhóm tự giãn đều, chữ không bị cắt */
.st-key-navbar {{
  background: linear-gradient(135deg, #fff8ec 0%, {CREAM} 50%, #ffffff 100%);
  border: 1px solid rgba(214, 40, 40, .15); border-radius: 14px; padding: .55rem 1rem;
}}
.st-key-navbar [data-testid="stPageLink"] a {{ font-weight: 600; white-space: nowrap; padding: .25rem .55rem; }}
.st-key-navbar [data-testid="stPageLink"] a p {{ color: {INK}; white-space: nowrap; font-size: .95rem; }}
/* Nút Đăng xuất / Đăng ký gọn lại cho vừa một hàng */
.st-key-navbar [data-testid="stButton"] button:not(.st-key-brand button) {{
  min-height: 2.1rem; padding: .2rem .9rem; white-space: nowrap;
}}
.st-key-navbar [data-testid="stButton"] button p {{ font-size: .95rem; white-space: nowrap; }}
/* Màn hình rộng: logo | liên kết | lời chào luôn trên một hàng; màn hình hẹp vẫn được xuống dòng */
@media (min-width: 1000px) {{
  .st-key-navbar {{ flex-wrap: nowrap; }}
  /* Khách chưa đăng nhập: ô tìm co lại khi thiếu chỗ để nút Đăng ký không tràn khỏi khung */
  .st-key-navbar:has(.st-key-nav_links) > div:has(.st-key-nav_search_box) {{ flex: 0 1 230px; min-width: 130px; }}
  .st-key-navbar:has(.st-key-nav_links) .st-key-nav_search_box {{ width: 100% !important; }}
}}
/* Đã đăng nhập có tới 5 liên kết: bỏ icon, sát lại và cho ô tìm co giãn để vừa một hàng;
   màn hình dưới 1200px thì ô tìm xuống hàng thứ hai */
.st-key-nav_links_user {{ gap: .1rem !important; }}
.st-key-nav_links_user [data-testid="stPageLink"] a > span:has([data-testid="stIconMaterial"]) {{ display: none; }}
.st-key-navbar:has(.st-key-nav_links_user) .st-key-nav_search_box {{ width: 100% !important; }}
.st-key-navbar:has(.st-key-nav_links_user) > div:has(.st-key-nav_search_box) {{ flex: 1 1 130px; min-width: 0; max-width: 230px; }}
@media (max-width: 1199px) {{
  .st-key-navbar [data-testid="stPageLink"] a > span:has([data-testid="stIconMaterial"]) {{ display: none; }}
  .st-key-navbar:has(.st-key-nav_links_user) {{ flex-wrap: wrap; }}
  .st-key-navbar:has(.st-key-nav_links_user) > div:has(.st-key-nav_search_box) {{ order: 5; flex: 1 1 100%; max-width: none; }}
}}
.st-key-navbar [data-testid="stPageLink"] a:hover p {{ color: {RED}; }}
.st-key-navbar [data-testid="stMarkdownContainer"] p {{ margin: 0; }}
/* Logo + tên cửa hàng là một nút: bấm vào về trang chủ */
.st-key-brand button {{
  background: url("{{logo}}") left center / 40px 40px no-repeat !important;
  padding: 0 0 0 52px !important; min-height: 40px; border: none !important; box-shadow: none !important;
}}
.st-key-brand button p {{ color: {RED} !important; font-size: 1.35rem !important; font-weight: 800; letter-spacing: .5px; }}
.st-key-brand button:hover p {{ color: {RED_DARK} !important; }}
.lcf-brand-row {{ display: flex; align-items: center; gap: .6rem; }}
.lcf-brand-row img {{ width: 40px; height: 40px; border-radius: 10px; object-fit: cover; }}
.lcf-brand {{ color: {RED}; font-size: 1.35rem; font-weight: 800; line-height: 1; white-space: nowrap; letter-spacing: .5px; }}
/* Chữ kiểu tiêu đề (font headingFont trong config.toml): logo, tiêu đề mục, tên món, giá, logo chân trang */
.st-key-brand button p, .lcf-brand, .lcf-section-title, .lcf-card-name, .lcf-price, .lcf-f-brand b,
.lcf-auth-hero h1 {{ font-family: "Baloo 2", sans-serif !important; }}

/* Danh mục ở trang Sản phẩm: danh sách dọc liền nhau, mục đang chọn tô đỏ; điện thoại thì thành một hàng vuốt ngang */
.st-key-catlist {{ border: 1px solid #ead9c2; border-radius: 12px; overflow: hidden; background: #fff; }}
.st-key-catlist button {{ justify-content: flex-start; border: none !important; border-radius: 0; min-height: 2.6rem; padding: .4rem 1rem; }}
.st-key-catlist button > div {{ justify-content: flex-start; }}
.st-key-catlist button[kind="secondary"]:hover {{ background: {CREAM}; }}
.st-key-catlist > div + div {{ border-top: 1px solid #f1e4d0; }}
@media (max-width: 640px) {{
  .st-key-catlist {{ flex-direction: row !important; flex-wrap: nowrap !important; overflow-x: auto; }}
  .st-key-catlist > div {{ flex: 0 0 auto; width: auto !important; }}
  .st-key-catlist > div + div {{ border-top: none; border-left: 1px solid #f1e4d0; }}
  .st-key-catlist button {{ white-space: nowrap; width: auto !important; }}
  .st-key-navbar > div:has(.st-key-nav_search_box) {{ order: 5; flex: 1 1 100%; }}
  .st-key-nav_search_box {{ width: 100% !important; }}
}}

/* Banner */
.st-key-hero, .lcf-hero {{
  background: linear-gradient(135deg, #fff1e6 0%, #ffffff 55%, #fff6d6 100%);
  border-radius: 14px; padding: 1.8rem 2rem;
}}
.lcf-hero h1, .st-key-hero h1 {{ color: {RED_DARK}; font-weight: 800; margin: .5rem 0; padding: 0; }}
.lcf-hero p {{ margin: 0; color: {INK}; }}
.lcf-badge {{
  display: inline-block; background: {CREAM}; color: {RED_DARK};
  border-radius: 999px; padding: .25rem .8rem; font-size: .8rem; font-weight: 600; margin-right: .35rem;
}}
.lcf-lead {{ font-size: 1.15rem; color: {INK}; margin-bottom: 1rem; }}
.lcf-hero-art {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: .8rem; justify-items: center; }}
.lcf-hero-art span {{ font-size: 4.2rem; width: 6.5rem; height: 6.5rem; display: flex; align-items: center;
  justify-content: center; background: #fff; border-radius: 50%; box-shadow: 0 .5rem 1rem rgba(214, 40, 40, .15); }}

/* Thẻ: trắng, không viền, đổ bóng, bo góc */
div[data-testid="stMetric"], div[data-testid="stForm"], .st-key-card, .st-key-auth_card,
.st-key-profile_card {{
  background: #fff; border: none !important; border-radius: 12px;
  box-shadow: 0 .125rem .5rem rgba(0, 0, 0, .08); padding: 1rem 1.2rem;
}}
div[data-testid="stMetricValue"] {{ color: {RED_DARK}; }}

.lcf-section-title {{ text-align: center; font-weight: 800; font-size: 1.8rem; color: {INK}; margin: 2rem 0 1rem; }}
.lcf-section-soft {{ background: {CREAM}; border-radius: 14px; padding: 1rem 1.2rem; margin: .5rem 0 1rem; }}

/* Nhóm món */
.lcf-cats {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .8rem; }}
.lcf-cat {{ background: #fff; border-radius: 12px; padding: 1rem .5rem; text-align: center;
  box-shadow: 0 .125rem .5rem rgba(0, 0, 0, .08); transition: transform .15s, box-shadow .15s; }}
.lcf-cat:hover {{ transform: translateY(-4px); box-shadow: 0 .5rem 1rem rgba(214, 40, 40, .2); }}
.lcf-cat .lcf-cat-icon {{ font-size: 2.2rem; }}
.lcf-cat div {{ font-weight: 600; margin-top: .3rem; color: {INK}; }}
.lcf-cat small {{ color: #6c757d; }}

/* Thẻ món / combo */
.lcf-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; margin: .5rem 0 1rem; }}
.lcf-grid.lcf-grid-3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
@media (max-width: 900px) {{ .lcf-grid, .lcf-grid.lcf-grid-3, .lcf-cats {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
.lcf-card {{
  background: #fff; border-radius: 12px; overflow: hidden; display: flex; flex-direction: column;
  box-shadow: 0 .125rem .5rem rgba(0, 0, 0, .08); transition: transform .15s, box-shadow .15s;
}}
.lcf-card:hover {{ transform: translateY(-4px); box-shadow: 0 .75rem 1.5rem rgba(214, 40, 40, .18); }}
.lcf-card.lcf-highlight {{ outline: 3px solid {YELLOW}; }}
/* Thẻ trong cột Streamlit: cao bằng nhau để nút Thêm vào giỏ thẳng hàng */
.lcf-card.lcf-combo, .lcf-card.lcf-item {{ margin-bottom: .5rem; }}
/* Các cột trong một hàng cao bằng nhau; cho thẻ giãn hết phần còn lại của cột (mọi lớp bọc của Streamlit giữa
   cột và thẻ đều thành flex dọc) nên nút Thêm vào giỏ luôn nằm ở đáy, thẳng hàng dù thẻ nhiều hay ít dòng. */
[data-testid="stElementContainer"]:has(.lcf-card),
[data-testid="stElementContainer"]:has(.lcf-card) div:has(.lcf-card) {{
  flex: 1 1 auto; display: flex; flex-direction: column;
}}
.lcf-card.lcf-combo, .lcf-card.lcf-item {{ flex: 1 1 auto; }}
/* Thẻ món bấm được nằm trong thêm một container (cardlink_): lớp bọc của nó cũng phải giãn theo cột */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-cardlink_"]) {{ flex: 1 1 auto; }}
/* Thẻ combo: thành phần nằm trong mục gập, bấm mũi tên để mở; hàng có thẻ đang mở thì các thẻ khác giữ nguyên chiều cao */
.lcf-combo .lcf-card-body {{ container-type: inline-size; }}
.lcf-combo .lcf-card-name {{ min-height: 2.6em; }}
[data-testid="stHorizontalBlock"]:has(.lcf-combo details[open]) {{ align-items: flex-start; }}
.lcf-combo details {{ border: none; background: none; }}
.lcf-combo summary {{ display: flex; align-items: center; justify-content: space-between; cursor: pointer; list-style: none;
  padding: .3rem 0; font-size: .85rem; font-weight: 600; color: #6c757d; }}
.lcf-combo summary::-webkit-details-marker {{ display: none; }}
.lcf-combo summary:hover {{ color: {RED}; }}
.lcf-combo summary::after {{ content: ""; width: .5rem; height: .5rem; margin: 0 .3rem .25rem 0; flex: none;
  border: solid currentColor; border-width: 0 2px 2px 0; transform: rotate(45deg); transition: transform .15s ease; }}
.lcf-combo details[open] summary::after {{ transform: rotate(225deg); margin-bottom: -.2rem; }}
/* Giá combo, giá lẻ và % giảm luôn trên một dòng: cỡ chữ co theo bề rộng thẻ (cqi) */
.lcf-combo .lcf-price-row {{ flex-wrap: nowrap; white-space: nowrap; gap: 2.5cqi; }}
.lcf-combo .lcf-price {{ font-size: min(1.2rem, 8.8cqi); }}
.lcf-combo .lcf-old {{ font-size: min(.9rem, 6.5cqi); }}
.lcf-combo .lcf-save {{ font-size: min(.75rem, 5.8cqi); padding: .05rem .5em; }}
.lcf-card img {{ width: 100%; height: 160px; object-fit: cover; background: #fff; }}
.lcf-emoji {{ height: 160px; display: flex; align-items: center; justify-content: center; font-size: 4rem;
  background: linear-gradient(135deg, {CREAM} 0%, #fff8ec 100%); }}
/* Ảnh combo theo cụm: mỗi cụm một màu nền */
.lcf-pic .lcf-emoji {{ background: var(--seg-bg); }}
.lcf-seg-sv {{ --seg-bg: linear-gradient(135deg, #e3f2fd 0%, #bbdefb 100%); }}
.lcf-seg-work {{ --seg-bg: linear-gradient(135deg, #fff3e0 0%, #ffcc80 100%); }}
.lcf-seg-loyal {{ --seg-bg: linear-gradient(135deg, #fce4ec 0%, #f8bbd0 100%); }}
.lcf-card-body {{ padding: .8rem 1rem 1rem; display: flex; flex-direction: column; gap: .3rem; flex: 1; }}
.lcf-card-name {{ font-weight: 700; color: {INK}; font-size: 1rem; line-height: 1.3; }}
.lcf-card-meta {{ color: #6c757d; font-size: .82rem; }}
.lcf-card ul {{ margin: .2rem 0 .2rem 1rem; padding: 0; font-size: .85rem; color: {INK}; }}
.lcf-offer {{ font-size: .82rem; color: {RED_DARK}; background: #fff1e6; border-radius: 8px; padding: .4rem .6rem; }}
.lcf-price-row {{ margin-top: auto; display: flex; align-items: baseline; gap: .5rem; flex-wrap: wrap; }}
.lcf-price {{ color: {RED}; font-weight: 800; font-size: 1.2rem; }}
.lcf-old {{ color: #9aa0a6; text-decoration: line-through; font-size: .9rem; }}
.lcf-save {{ background: {YELLOW}; color: {INK}; border-radius: 999px; padding: .05rem .5rem; font-size: .75rem; font-weight: 700; }}

/* Cam kết dịch vụ */
.lcf-features {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1.5rem; text-align: center;
  background: {CREAM}; border-radius: 14px; padding: 2rem 1.5rem; margin-top: 2rem; }}
@media (max-width: 700px) {{ .lcf-features {{ grid-template-columns: 1fr; }} }}
.lcf-features .lcf-feat-icon {{ font-size: 2.6rem; margin-bottom: .5rem; }}
.lcf-features h5 {{ font-weight: 700; color: {INK}; }}
.lcf-features p {{ color: #6c757d; margin: 0; }}

/* Trang đăng nhập / đăng ký */
.lcf-auth-hero {{
  background: linear-gradient(160deg, {RED} 0%, {RED_DARK} 100%); color: #fff; text-align: center;
  border-radius: 18px; padding: 4rem 2rem; min-height: 520px;
  display: flex; flex-direction: column; justify-content: center; align-items: center;
}}
.lcf-auth-hero img {{ width: 160px; height: 160px; border-radius: 28px; object-fit: cover;
  box-shadow: 0 .5rem 1.5rem rgba(0, 0, 0, .25); margin-bottom: 1rem; }}
.lcf-auth-hero h1 {{ color: #fff; font-weight: 800; font-size: 2.6rem; }}
.lcf-auth-hero p {{ font-size: 1.2rem; margin-top: .8rem; }}
.st-key-auth_card {{ margin-top: 2.5rem; padding: 1.5rem 1.8rem; border-radius: 28px; }}
/* Form nằm trong thẻ đăng nhập/đăng ký: không vẽ thêm khung thứ hai */
.st-key-auth_card div[data-testid="stForm"] {{ box-shadow: none; padding: 0; }}

/* Chân trang: nền đỏ sẫm, 3 cột (thương hiệu | thực đơn | liên hệ) + dải bản quyền */
.st-key-footer {{
  margin-top: 3rem; padding: 2rem 2rem 1.1rem; border-radius: 18px; gap: .6rem;
  background: linear-gradient(135deg, #2b0a0a 0%, #4a1010 60%, #5c1414 100%); color: #f3d6b0;
  border-top: 4px solid {YELLOW};
}}
.st-key-footer [data-testid="stMarkdownContainer"] p {{ margin: 0; }}
.lcf-f-brand {{ display: flex; align-items: center; gap: .6rem; margin-bottom: .7rem; }}
.lcf-f-brand img {{ width: 42px; height: 42px; border-radius: 11px; object-fit: cover; }}
.lcf-f-brand b {{ color: #fff; font-size: 1.3rem; letter-spacing: .04em; }}
.lcf-f-text {{ font-size: .9rem; line-height: 1.6; color: #f3d6b0; }}
.lcf-f-title {{
  color: {YELLOW}; font-weight: 800; font-size: .82rem; letter-spacing: .08em; text-transform: uppercase;
  margin-bottom: .55rem;
}}
.lcf-f-list {{ list-style: none; padding: 0; margin: 0; font-size: .9rem; line-height: 2; color: #f3d6b0; }}
.lcf-f-list li {{ margin: 0; padding: 0; }}
.lcf-f-list.nowrap li {{ white-space: nowrap; }}
.lcf-f-chips {{ display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .9rem; }}
.lcf-f-chips span {{
  border: 1px solid rgba(246, 170, 28, .45); color: #ffe2ad; border-radius: 999px;
  padding: .15rem .65rem; font-size: .75rem; white-space: nowrap;
}}
.lcf-f-bottom {{
  border-top: 1px solid rgba(255, 255, 255, .14); margin-top: 1.2rem; padding-top: .9rem;
  display: flex; flex-wrap: wrap; justify-content: space-between; gap: .4rem 1.5rem;
  font-size: .78rem; color: #d9b48a;
}}
.lcf-f-bottom b {{ color: #fff; }}

/* Menu trang quản trị: hẹp -> hàng nút trên nội dung; rộng (màn hình >= 1500px CSS, tức 1920px ở thu phóng 125%) -> cột dọc ở lề trái ngoài khung,
   dính theo khi cuộn (cao 0 nên không chiếm chỗ của nội dung) */
.st-key-admin_nav {{ flex-wrap: wrap; }}
.st-key-admin_nav [data-testid="stButton"] button {{
  justify-content: flex-start; border-radius: 12px; padding: .55rem .9rem;
  border: 1px solid #f3d6b0; background: #fffaf2; color: {INK};
}}
.st-key-admin_nav [data-testid="stButton"] button > div {{ justify-content: flex-start; width: 100%; }}
.st-key-admin_nav [data-testid="stButton"] button p {{ text-align: left; white-space: nowrap; }}
.st-key-admin_nav [data-testid="stButton"] button:hover {{ border-color: {RED}; color: {RED}; }}
.st-key-admin_nav [data-testid="stButton"] button[kind="primary"] {{
  background: {RED}; border-color: {RED}; color: #fff;
}}
.st-key-admin_nav [data-testid="stButton"] button[kind="primary"]:hover {{ background: {RED_DARK}; color: #fff; }}
@media (min-width: 1500px) {{
  .st-key-admin_nav {{
    position: sticky; top: 5rem; z-index: 5; overflow: visible; align-self: flex-start;
    height: 0 !important; min-height: 0 !important; max-height: 0 !important;
    flex-direction: column !important; flex-wrap: nowrap; width: 212px !important; margin-left: -228px;
    margin-bottom: -1rem;
  }}
  .st-key-admin_nav [data-testid="stButton"] button {{ padding: .5rem .7rem; }}
  .st-key-admin_nav > div, .st-key-admin_nav [data-testid="stButton"],
  .st-key-admin_nav [data-testid="stButton"] button {{ width: 100% !important; flex: 0 0 auto !important; }}
}}

/* Thông báo "Có x đơn mới" + nút Tải lại trang (trang quản trị): nổi ở góc phải dưới màn hình */
.st-key-admin_new_orders {{
  position: fixed; right: 1.5rem; bottom: 1.5rem; z-index: 1000; width: auto !important; max-width: 92vw;
  background: #fff; border: 1px solid #f6aa1c; border-left: 6px solid {RED}; border-radius: 14px;
  padding: .6rem .7rem .6rem 1rem; gap: 1rem; box-shadow: 0 10px 30px rgba(43, 45, 66, .22);
  animation: lcf-pop .25s ease-out;
}}
@keyframes lcf-pop {{ from {{ transform: translateY(20px); opacity: 0; }} to {{ transform: none; opacity: 1; }} }}
.lcf-new-orders {{ color: {INK}; font-size: 1rem; white-space: nowrap; }}
.lcf-new-orders b {{ color: {RED}; }}

/* Ô thống kê đơn hàng bấm được để lọc (nút trong suốt phủ lên ô); ô đang lọc viền đỏ */
[class*="st-key-stat_"] {{ position: relative; }}
[class*="st-key-stat_"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {{
  position: absolute !important; inset: 0; z-index: 3; margin: 0; opacity: 0;
  width: 100% !important; height: 100% !important;
}}
[class*="st-key-stat_"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) * {{
  width: 100% !important; height: 100% !important; max-width: none !important; cursor: pointer;
}}
[class*="st-key-stat_"] div[data-testid="stMetric"] {{ transition: transform .15s ease, box-shadow .15s ease; }}
[class*="st-key-stat_"]:hover div[data-testid="stMetric"] {{
  transform: translateY(-3px); box-shadow: 0 10px 24px rgba(43, 45, 66, .14);
}}
[class*="st-key-stat_on_"] div[data-testid="stMetric"] {{ box-shadow: 0 0 0 2px {RED}, 0 .125rem .5rem rgba(0, 0, 0, .08); }}

/* Thanh chuyển trang (ui.pager_bar): ô số trang nền kem viền cam nhạt, trang đang xem nền đỏ */
[class*="st-key-pager_"] {{ margin-top: .8rem; }}
[class*="st-key-pager_"] [data-testid="stButton"] button {{
  min-width: 46px; min-height: 42px; padding: 0 .85rem; border-radius: 10px; font-weight: 700;
  background: {CREAM}; border: 1px solid #f3d6b0; color: {INK}; box-shadow: none;
}}
[class*="st-key-pager_"] [data-testid="stButton"] button p {{ font-weight: 700; }}
[class*="st-key-pager_"] [data-testid="stButton"] button:hover {{ border-color: {RED}; color: {RED}; }}
[class*="st-key-pager_"] [data-testid="stButton"] button[kind="primary"] {{
  background: {RED}; border-color: {RED}; color: #fff;
}}
[class*="st-key-pager_"] [data-testid="stButton"] button[kind="primary"]:hover {{ background: {RED_DARK}; color: #fff; }}
.lcf-pager-info {{
  display: inline-flex; align-items: center; min-height: 42px; padding: 0 1rem; border-radius: 10px;
  background: {CREAM}; border: 1px solid #f3d6b0; color: {INK}; font-weight: 700; white-space: nowrap;
}}
/* Thanh điều hướng dạng breadcrumb (ui.breadcrumb): Trang chủ / Sản phẩm / ... */
.st-key-breadcrumb {{
  background: {CREAM}; border: 1px solid #f3d6b0; border-radius: 10px; padding: .35rem .9rem;
  margin-bottom: .6rem; gap: .1rem .45rem !important; flex-wrap: wrap; align-items: center;
}}
.st-key-breadcrumb [data-testid="stElementContainer"] {{ height: auto !important; width: auto !important; align-self: center; }}
.st-key-breadcrumb [data-testid="stMarkdown"], .st-key-breadcrumb [data-testid="stMarkdownContainer"] {{
  height: auto !important; display: flex; align-items: center; margin: 0 !important;
}}
.st-key-breadcrumb [data-testid="stMarkdownContainer"] p {{ margin: 0; font-size: .92rem; line-height: 1.5; color: #8a8f98; }}
.st-key-breadcrumb [data-testid="stPageLink"] a {{ background: transparent !important; padding: 0 .1rem !important; min-height: 0 !important; }}
.st-key-breadcrumb [data-testid="stPageLink"] a > span:has([data-testid="stIconMaterial"]),
.st-key-breadcrumb [data-testid="stPageLink"] [data-testid="stIconMaterial"] {{ display: none !important; }}
.st-key-breadcrumb [data-testid="stPageLink"] a p {{ color: {RED}; font-weight: 600; font-size: .92rem; }}
.st-key-breadcrumb [data-testid="stPageLink"] a:hover p {{ color: {RED_DARK}; text-decoration: underline; }}
.lcf-crumb-current {{ color: #5c6270 !important; }}

/* Thẻ món bấm được (mở trang chi tiết): link trong suốt phủ kín thẻ */
[class*="st-key-cardlink_"] {{ position: relative; }}
[class*="st-key-cardlink_"] [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) {{
  position: absolute !important; inset: 0; z-index: 3; margin: 0; opacity: 0;
  width: 100% !important; height: 100% !important;
}}
[class*="st-key-cardlink_"] [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) * {{
  width: 100% !important; height: 100% !important; max-width: none !important;
}}
[class*="st-key-cardlink_"] .lcf-card {{ transition: transform .15s ease, box-shadow .15s ease; }}
[class*="st-key-cardlink_"]:hover .lcf-card {{ transform: translateY(-3px); box-shadow: 0 10px 24px rgba(43, 45, 66, .14); }}

/* Trang chi tiết món */
.lcf-detail-img {{ background: #fff; border: 1px solid #f3d6b0; border-radius: 16px; overflow: hidden;
  box-shadow: 0 6px 18px rgba(43, 45, 66, .08); }}
.lcf-detail-img img {{ width: 100%; height: 360px; object-fit: cover; display: block; }}
.lcf-detail-img .lcf-emoji {{ height: 360px; font-size: 7rem; }}
.lcf-detail-name {{ font-size: 2rem; font-weight: 800; color: {INK}; line-height: 1.2; margin: .3rem 0; }}
.lcf-detail-price {{ color: {RED}; font-weight: 800; font-size: 2rem; margin: .2rem 0 .6rem; }}
.lcf-detail-meta {{ color: {INK}; font-size: .95rem; line-height: 1.9; }}
.lcf-detail-meta b {{ color: {INK}; }}
.lcf-stars {{ color: {YELLOW}; letter-spacing: 1px; }}
.lcf-stars-off {{ color: #d9d9d9; }}
.lcf-card-rating {{ font-size: .82rem; color: #6c757d; }}
.lcf-rating-big {{ font-size: 2.6rem; font-weight: 800; color: {INK}; line-height: 1; }}
.lcf-bar {{ display: flex; align-items: center; gap: .5rem; font-size: .85rem; color: #6c757d; margin: .15rem 0; }}
.lcf-bar-track {{ flex: 1; height: 8px; background: #f1e4d1; border-radius: 4px; overflow: hidden; }}
.lcf-bar-fill {{ height: 100%; background: {YELLOW}; }}
.lcf-review {{ border-bottom: 1px solid #f1e4d1; padding: .7rem 0; }}
.lcf-review-head {{ display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .6rem; }}
.lcf-review-name {{ font-weight: 700; color: {INK}; }}
.lcf-review-date {{ color: #8a8f98; font-size: .82rem; }}
.lcf-bought {{ font-size: .75rem; color: #2a9d8f; background: #e6f4f1; border-radius: 999px; padding: .05rem .5rem; }}
.lcf-review-text {{ margin-top: .25rem; color: {INK}; white-space: pre-wrap; }}

/* Thành phần combo bấm được: mở hộp nhỏ chi tiết món (popover của trình duyệt, không chuyển trang, không tải lại) */
.lcf-combo li button {{ all: unset; cursor: pointer; border-bottom: 1px dashed #c9b79c; }}
.lcf-combo li button:hover, .lcf-combo li button:focus-visible {{ color: {RED}; border-bottom-color: {RED}; }}
.lcf-pop {{ width: min(320px, 90vw); padding: 0; border: none; border-radius: 14px; overflow: hidden; color: {INK};
  box-shadow: 0 18px 48px rgba(43, 45, 66, .28); font-family: inherit; }}
.lcf-pop::backdrop {{ background: rgba(43, 45, 66, .35); }}
.lcf-pop img {{ width: 100%; height: 180px; object-fit: cover; display: block; }}
.lcf-pop .lcf-emoji {{ height: 140px; }}
.lcf-pop-body {{ padding: .8rem 1rem 1rem; display: flex; flex-direction: column; gap: .35rem; }}
.lcf-pop-body .lcf-badge {{ align-self: flex-start; margin: 0; }}
.lcf-pop-name {{ font-family: "Baloo 2", sans-serif; font-weight: 800; font-size: 1.25rem; line-height: 1.2; }}
.lcf-pop-price {{ font-family: "Baloo 2", sans-serif; color: {RED}; font-weight: 800; font-size: 1.2rem; }}
.lcf-pop-meta {{ font-size: .85rem; color: #6c757d; }}
.lcf-pop-close {{ position: absolute; top: .5rem; right: .5rem; width: 2rem; height: 2rem; border: none; border-radius: 50%;
  background: rgba(255, 255, 255, .92); color: {INK}; font-size: 1.2rem; line-height: 1; cursor: pointer;
  box-shadow: 0 2px 6px rgba(0, 0, 0, .18); }}
.lcf-pop-close:hover {{ color: {RED}; }}
</style>
"""


@st.cache_data(show_spinner=False)
def data_uri(path):
    if path is None or not Path(path).is_file():
        return ""
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode()


def html_block(markup):
    st.markdown(markup, unsafe_allow_html=True)


def esc(text):
    return html.escape(str(text))


def md(text):
    """Chữ khách gõ, đưa vào st.markdown mà không bị hiểu thành định dạng hay liên kết."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|~<>$:&])", r"\\\1", str(text))


def vnd(n):
    return f"{int(n):,}".replace(",", ".") + "₫"


def apply_theme():
    html_block(CSS.replace("{logo}", data_uri(LOGO)))


def pager(n_items, per_page, key, reset_on=None):
    """Trang đang xem (bắt đầu từ 1) và tổng số trang của danh sách n_items mục, mỗi trang per_page mục.
    reset_on: giá trị bộ lọc; bộ lọc đổi thì quay về trang 1."""
    pages = max(1, -(-n_items // per_page))
    state = f"{key}_page"
    if reset_on is not None and st.session_state.get(f"{key}_filter") != reset_on:
        st.session_state[f"{key}_filter"] = reset_on
        st.session_state[state] = 1
    page = min(max(int(st.session_state.get(state, 1)), 1), pages)
    st.session_state[state] = page
    return page, pages


def pager_bar(page, pages, key, window=5, align="center"):
    """Thanh chuyển trang dưới danh sách: "Trang x của y", tối đa `window` số trang quanh trang đang xem,
    "Trang Đầu" / "Trang Cuối". align: "left" / "center" / "right". Chỉ có 1 trang thì không vẽ."""
    if pages <= 1:
        return

    def go(target):
        st.session_state[f"{key}_page"] = target

    start = max(1, min(page - window // 2, pages - window + 1))
    end = min(pages, start + window - 1)
    with st.container(key=f"pager_{key}", horizontal=True, horizontal_alignment=align,
                      vertical_alignment="center", gap="small"):
        html_block(f'<span class="lcf-pager-info">Trang {page} của {pages}</span>')
        if start > 1:
            st.button("Trang Đầu", key=f"{key}_first", on_click=go, args=(1,))
        for p in range(start, end + 1):
            st.button(str(p), key=f"{key}_p{p}", type="primary" if p == page else "secondary",
                      on_click=go, args=(p,))
        if end < pages:
            st.button("Trang Cuối", key=f"{key}_last", on_click=go, args=(pages,))


def brand_button():
    """Logo + tên cửa hàng trên thanh menu; trả về True khi được bấm (nơi gọi chuyển về trang chủ)."""
    return st.button(SITE_NAME, key="brand", type="tertiary", help="Về trang chủ")



def hero(title, text="", badges=()):
    """Banner tiêu đề của trang (dùng cho trang quản trị, tài khoản); bỏ trống text thì chỉ có tiêu đề."""
    tags = "".join(f'<span class="lcf-badge">{esc(b)}</span>' for b in badges)
    para = f"<p>{esc(text)}</p>" if text else ""
    html_block(f'<div class="lcf-hero">{tags}<h1>{esc(title)}</h1>{para}</div>')


def hero_art():
    icons = "".join(f"<span>{i}</span>" for i in ("🍗", "🍝", "🍔", "🍟", "🥤", "🍨"))
    html_block(f'<div class="lcf-hero-art">{icons}</div>')


def section_title(text):
    html_block(f'<div class="lcf-section-title">{esc(text)}</div>')


def soft_note(markup):
    """Khối nền kem; markup đã được escape ở nơi gọi."""
    html_block(f'<div class="lcf-section-soft">{markup}</div>')


def categories(menu):
    """Ô nhóm lớn của thực đơn: Món chính (gà giòn, mì Ý, cơm, burger), Món thêm, Món phụ, Thức uống."""
    counts = menu["group"].value_counts()
    tiles = "".join(f'<div class="lcf-cat"><div class="lcf-cat-icon">{icon}</div><div>{esc(group)}</div>'
                    f'<small>{counts.get(group, 0)} món</small></div>' for group, icon in GROUP_ICON.items())
    html_block(f'<div class="lcf-cats">{tiles}</div>')


def features():
    items = [
        ("🛵", "Giao nhanh trong 30 phút", "Đơn trong nội thành được giao nóng hổi tới tận nơi."),
        ("🍗", "Chế biến mới mỗi ngày", "Gà và món chính được chế biến trong ngày, đóng gói kín."),
        ("💳", "Thanh toán linh hoạt", "Thanh toán khi nhận hàng hoặc chuyển khoản."),
    ]
    cols = "".join(f'<div><div class="lcf-feat-icon">{i}</div><h5>{esc(t)}</h5><p>{esc(d)}</p></div>'
                   for i, t, d in items)
    html_block(f'<div class="lcf-features">{cols}</div>')


def auth_hero():
    html_block(f'<div class="lcf-auth-hero"><img src="{data_uri(LOGO)}" alt="">'
               f'<h1>{SITE_NAME}</h1><p>{SLOGAN}</p></div>')


# Mỗi cụm một màu nền ảnh combo, nhìn là biết combo của cụm nào
SEGMENT_CLASS = {
    "Sinh viên thu nhập thấp": "lcf-seg-sv",
    "Người đi làm thu nhập khá": "lcf-seg-work",
    "Khách trung thành": "lcf-seg-loyal",
}


def _picture(code, icon, segment=None):
    """Ảnh món/combo (front_end/assets/products/<mã>.*), không có ảnh thì dùng emoji; combo có màu nền theo cụm."""
    img = data_uri(image_path(code))
    pic = f'<img src="{img}" alt="">' if img else f'<div class="lcf-emoji">{icon}</div>'
    if segment not in SEGMENT_CLASS:
        return pic
    return f'<div class="lcf-pic {SEGMENT_CLASS[segment]}">{pic}</div>'


def _card_grid(entries, columns, key_prefix, on_add, controls=None, link=None):
    """Vẽ thẻ theo hàng `columns` cột; mỗi thẻ kèm nút "Thêm vào giỏ" (on_add=None thì không có nút).
    entries: [(mã, tên hiển thị, html thẻ, đặt được hôm nay?, ghi chú khi chưa đặt được)].
    controls(mã): vẽ thêm nút riêng dưới mỗi thẻ (vd nút duyệt combo ở trang quản trị).
    link: trang mở khi bấm vào thẻ (truyền ?ma=<mã>), vd trang chi tiết món."""
    for start in range(0, len(entries), columns):
        cols = st.columns(columns, gap="medium")
        for col, (code, label, card, ok, note) in zip(cols, entries[start:start + columns]):
            with col:
                if link is not None:
                    with st.container(key=f"cardlink_{key_prefix}_{code}"):
                        html_block(card)
                        st.page_link(link, label=label, query_params={"ma": code})
                else:
                    html_block(card)
                if controls:
                    controls(code)
                if not on_add:
                    continue
                if not ok:
                    st.button(note, key=f"{key_prefix}_{code}", icon=":material/event_busy:", disabled=True,
                              width="stretch")
                elif st.button("Thêm vào giỏ", key=f"{key_prefix}_{code}", icon=":material/add_shopping_cart:",
                               type="primary", width="stretch"):
                    on_add(code, label)


def stars_html(rating):
    """Chuỗi 5 ngôi sao (tô vàng theo điểm làm tròn)."""
    full = int(round(rating or 0))
    return f'<span class="lcf-stars">{"★" * full}</span><span class="lcf-stars lcf-stars-off">{"★" * (5 - full)}</span>'


def item_cards(items, key_prefix="item", on_add=None, columns=4, detail_page=None, ratings=None):
    """Thẻ món lẻ: ảnh (hoặc biểu tượng nhóm món), nhóm món, tên, số sao, giá.
    detail_page: trang chi tiết món (có thì bấm vào thẻ để mở, ?ma=<mã>); ratings: {mã: (điểm TB, số đánh giá)}."""
    ratings = ratings or {}

    def rating_line(code):
        if code not in ratings:
            return ""
        avg, n = ratings[code]
        return f'<div class="lcf-card-rating">{stars_html(avg)} {avg:.1f} ({n})</div>'

    entries = [(r.item_id, r.name,
                f'<div class="lcf-card lcf-item">{_picture(r.item_id, CATEGORY_ICON.get(r.category, "🍽️"))}'
                f'<div class="lcf-card-body"><span class="lcf-badge" style="align-self:flex-start">{esc(r.category)}</span>'
                f'<div class="lcf-card-name">{esc(r.name)}</div>{rating_line(r.item_id)}'
                f'<div class="lcf-price-row"><span class="lcf-price">{vnd(r.price)}</span></div></div></div>',
                True, "")
               for r in items.itertuples()]

    _card_grid(entries, columns, key_prefix, on_add, link=detail_page)


def detail_image(code, icon):
    """Ảnh lớn của trang chi tiết món."""
    html_block(f'<div class="lcf-detail-img">{_picture(code, icon)}</div>')


def breadcrumb(crumbs):
    """Thanh điều hướng "Trang chủ / Sản phẩm / ...". crumbs: [(nhãn, trang hoặc None, query_params hoặc None)];
    mục cuối (trang đang xem) không bấm được."""
    with st.container(key="breadcrumb", horizontal=True, vertical_alignment="center"):
        for n, (label, page, params) in enumerate(crumbs):
            if n:
                st.markdown("/")
            if page is not None and n < len(crumbs) - 1:
                st.page_link(page, label=label, query_params=params)
            else:
                st.markdown(f'<span class="lcf-crumb-current">{esc(label)}</span>', unsafe_allow_html=True)


@lru_cache(maxsize=None)
def _thumb_uri(code):
    """Ảnh nhỏ (rộng 400px) của món cho hộp chi tiết trong thẻ combo; ảnh gốc nặng nên không nhúng nguyên."""
    path = image_path(code)
    if path is None:
        return ""
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((400, 400))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _item_popover(pop_id, row, ratings):
    """Hộp nhỏ chi tiết một món: ảnh, loại, tên, giá, số sao; bấm ra ngoài hoặc Esc để đóng."""
    thumb = _thumb_uri(row.item_id)
    pic = f'<img src="{thumb}" alt="">' if thumb else f'<div class="lcf-emoji">{CATEGORY_ICON.get(row.category, "🍽️")}</div>'
    avg, n = ratings.get(row.item_id, (None, 0))
    rating = f'{stars_html(avg)} {avg:.1f} ({n} đánh giá)' if n else "Chưa có đánh giá"
    return (f'<div class="lcf-pop" id="{pop_id}" popover>'
            f'<button class="lcf-pop-close" popovertarget="{pop_id}" popovertargetaction="hide" aria-label="Đóng">×</button>'
            f'{pic}<div class="lcf-pop-body"><span class="lcf-badge">{esc(row.category)}</span>'
            f'<div class="lcf-pop-name">{esc(row.name)}</div><div class="lcf-pop-price">{vnd(row.price)}</div>'
            f'<div class="lcf-pop-meta">{rating}</div></div></div>')


def combo_cards(combo_list, menu, highlight=None, extra_offer=None, columns=4, key_prefix="combo", on_add=None,
                controls=None, open_items=False):
    """Thẻ combo: tên, thành phần (gập lại, bấm mũi tên để xem), giá combo, giá lẻ gạch ngang, % tiết kiệm.
    highlight: combo_id được viền vàng (combo của khách); extra_offer: ưu đãi riêng của khách;
    open_items: mở sẵn phần thành phần (trang quản trị)."""
    entries = []
    names = menu.set_index("item_id")["name"]
    for c in combo_list:
        lp = list_price(c, menu)
        lines = "".join(f'<li><button type="button" popovertarget="pop-{key_prefix}-{item}">{qty} {esc(names[item])}'
                        f'</button></li>' for item, qty in c.items if item in names)
        offer = (f'<div class="lcf-offer"><b>Dành riêng cho bạn:</b> {esc(extra_offer)}</div>'
                 if extra_offer and c.combo_id == highlight else "")
        cls = "lcf-card lcf-combo lcf-highlight" if c.combo_id == highlight else "lcf-card lcf-combo"
        ok = combos.is_available(c)
        entries.append((c.combo_id, f"Combo {c.name}",
            f'<div class="{cls}">{_picture(c.combo_id, c.icon, c.segment)}<div class="lcf-card-body">'
            f'<div class="lcf-card-name">Combo {esc(c.name)}</div>'
            f'<details{" open" if open_items else ""}><summary>Thành phần combo</summary><ul>{lines}</ul></details>'
            f'{offer}'
            f'<div class="lcf-price-row"><span class="lcf-price">{vnd(c.price)}</span>'
            f'<span class="lcf-old">{vnd(lp)}</span><span class="lcf-save">-{1 - c.price / lp:.0%}</span></div>'
            f'</div></div>', ok, f"Chỉ áp dụng {combos.DAY_SHORT.get(c.day_type, '')}"))
    _card_grid(entries, columns, key_prefix, on_add, controls)
    # Hộp chi tiết của mỗi món có trong các combo trên (mỗi món một hộp, dùng chung cho mọi thẻ)
    used = {item for c in combo_list for item, _ in c.items}
    if used:
        ratings = reviews.all_summaries()
        html_block('<div class="lcf-pops">' + "".join(
            _item_popover(f"pop-{key_prefix}-{r.item_id}", r, ratings)
            for r in menu[menu["item_id"].isin(used)].itertuples()) + "</div>")


# Thông tin liên hệ của cửa hàng giả định (không phải của doanh nghiệp thật)
CONTACT = {
    "Địa chỉ": "Đường 3/2, Ninh Kiều, Cần Thơ",
    "Hotline": "1900 0000",
    "Email": "hotro@fastbite.vn",
    "Giờ mở cửa": "08:00 – 22:00, tất cả các ngày",
}


def footer(about=""):
    """Chân trang kiểu web bán hàng: thương hiệu | thực đơn | liên hệ, dải bản quyền bên dưới."""
    def title(text):
        html_block(f'<div class="lcf-f-title">{esc(text)}</div>')

    with st.container(key="footer"):
        brand, menu_col, contact = st.columns([1.6, 1, 1.4], gap="large")
        with brand:
            html_block(f'<div class="lcf-f-brand"><img src="{data_uri(LOGO)}" alt=""><b>{SITE_NAME}</b></div>'
                       f'<div class="lcf-f-text">{esc(SLOGAN)} Gà giòn, mì Ý, burger và combo tiết kiệm '
                       'được gợi ý riêng theo nhóm khách hàng của bạn.</div>'
                       '<div class="lcf-f-chips"><span>💵 Thanh toán khi nhận hàng</span>'
                       '<span>🏦 Chuyển khoản</span><span>⭐ Đánh giá sau mỗi đơn</span></div>')
        with menu_col:
            title("Thực đơn")
            items = "".join(f"<li>{icon} {esc(group)}</li>" for group, icon in GROUP_ICON.items())
            html_block(f'<ul class="lcf-f-list nowrap">{items}<li>🎁 Combo khuyến mãi</li></ul>')
        with contact:
            title("Liên hệ")
            icons = {"Địa chỉ": "📍", "Hotline": "📞", "Email": "✉️", "Giờ mở cửa": "🕘"}
            rows = "".join(f"<li>{icons[k]} {esc(v)}</li>" for k, v in CONTACT.items())
            html_block(f'<ul class="lcf-f-list">{rows}</ul>')
        html_block(f'<div class="lcf-f-bottom"><span>© {db.today().year} <b>{SITE_NAME}</b>. {esc(about)}</span>'
                   f'<span>{esc(MENU_SOURCE)} {SITE_NAME} và thông tin liên hệ là giả định của đồ án, '
                   'không liên quan tới Jollibee.</span></div>')
