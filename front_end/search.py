"""Ô tìm món trên thanh đầu trang: vừa gõ vừa gợi ý các món có tên gần giống.

Gợi ý chạy ngay trong trình duyệt (không phải chờ máy chủ) nên danh sách món được gửi kèm ô tìm. Cách so khớp
(hàm search trong JS) giống hệt back_end.menu.search để gợi ý và trang kết quả luôn ra cùng một danh sách.
- Bấm một gợi ý: mở trang chi tiết món. Bấm kính lúp hoặc Enter: mở trang Sản phẩm với từ khóa đã gõ.
"""
import streamlit as st

from back_end.menu import CATEGORY_ICON, search_category

KEY = "nav_search"
MAX_HINTS = 6

HTML = """
<form class="box" role="search" autocomplete="off">
  <input type="text" maxlength="60" placeholder="Tìm món..." aria-label="Tìm món" role="combobox"
         aria-expanded="false" aria-controls="hints">
  <button type="submit" aria-label="Tìm">
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.6"
         stroke-linecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/></svg>
  </button>
  <div class="hints" id="hints" role="listbox" hidden></div>
</form>
"""

CSS = """
.box { position: relative; display: flex; width: 100%; margin: 0; font-family: var(--st-font), Roboto, sans-serif; }
input { flex: 1; min-width: 0; height: 2.2rem; padding: 0 .4rem 0 .9rem; font: inherit; font-size: .9rem;
  color: var(--st-text-color); background: #fff; border: 1px solid var(--st-border-color); border-right: none;
  border-radius: 999px 0 0 999px; outline: none; box-sizing: border-box; }
input:focus { border-color: var(--st-primary-color); }
button { flex: none; width: 2.6rem; height: 2.2rem; display: flex; align-items: center; justify-content: center;
  color: #fff; background: var(--st-primary-color); border: none; border-radius: 0 999px 999px 0; cursor: pointer; }
button:hover { filter: brightness(.88); }
.hints { position: absolute; top: calc(100% + .35rem); right: 0; width: max(100%, 290px); z-index: 1000;
  background: #fff; border: 1px solid var(--st-border-color); border-radius: 12px; overflow: hidden;
  box-shadow: 0 10px 28px rgba(43, 45, 66, .18); }
.hints[hidden] { display: none; }
.hint { display: flex; align-items: center; gap: .6rem; padding: .5rem .8rem; cursor: pointer; font-size: .9rem; }
.hint.on { background: var(--st-secondary-background-color); }
.hint .name { flex: 1; min-width: 0; font-weight: 500; color: var(--st-text-color); }
.hint .name small { display: block; font-weight: 400; color: #6c757d; }
.hint .price { font-weight: 700; color: var(--st-primary-color); white-space: nowrap; }
.empty { padding: .7rem .9rem; font-size: .88rem; color: #6c757d; }
@media (max-width: 640px) { .hints { left: 0; right: auto; width: 100%; } }
"""

JS = r"""
const plain = (s) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d");
const words = (s) => plain(s).split(/[^a-z0-9]+/).filter(Boolean);

function distance(a, b) {                       // số lỗi gõ để a thành b (kể cả đảo hai chữ liền nhau)
  let before = [], prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= b.length; j++) {
      row.push(Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], before[j - 2] + 1);
    }
    before = prev; prev = row;
  }
  return prev[b.length];
}

function tokenScore(token, word) {              // càng nhỏ càng giống; null = không giống
  if (word === token) return 0;
  if (word.startsWith(token)) return 1;
  if (token.length >= 2 && word.includes(token)) return 2;
  const allow = token.length >= 6 ? 2 : token.length >= 4 ? 1 : 0;
  if (!allow) return null;
  const d = Math.min(distance(token, word), distance(token, word.slice(0, token.length)));
  return d <= allow ? 10 + d : null;            // gõ sai chính tả
}

export function search(query, items) {
  const tokens = words(query);
  if (!tokens.length) return [];
  const phrase = tokens.join(" ");
  const found = [];
  items.forEach((item, index) => {
    const name = words(item.name), category = words(item.match);
    let total = 0;
    for (const t of tokens) {
      const scores = [...name.map((w) => tokenScore(t, w)),
                      ...category.map((w) => { const s = tokenScore(t, w); return s === null ? null : s + 3; })]
        .filter((s) => s !== null);
      if (!scores.length) return;
      total += Math.min(...scores);
    }
    const full = name.join(" ");
    if (full.startsWith(phrase)) total -= 2; else if (full.includes(phrase)) total -= 1;
    found.push({ item, total, index });
  });
  const exact = found.filter((f) => f.total < 10);   // có món khớp đúng chữ thì bỏ các món chỉ gần giống
  return (exact.length ? exact : found).sort((a, b) => a.total - b.total || a.index - b.index).map((f) => f.item);
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const form = parentElement.querySelector("form");
  const input = form.querySelector("input"), list = form.querySelector(".hints");
  form._items = data.items;
  if (form._value !== data.value) { form._value = data.value; input.value = data.value; }
  if (form._ready) return;
  form._ready = true;
  let hints = [], active = -1;

  const close = () => { list.hidden = true; active = -1; input.setAttribute("aria-expanded", "false"); };
  const send = (value) => {
    close(); input.blur();
    setTriggerValue("submit", { ...value, at: Date.now() });   // at: tìm lại đúng từ cũ vẫn được gửi
  };
  const mark = (n) => {
    active = n;
    list.querySelectorAll(".hint").forEach((el, i) => {
      el.classList.toggle("on", i === n); el.setAttribute("aria-selected", i === n);
    });
  };
  const show = () => {
    const query = input.value.trim();
    if (!words(query).length) return close();
    hints = search(query, form._items).slice(0, data.max);
    list.replaceChildren();
    active = -1;
    if (!hints.length) {
      const empty = document.createElement("div");
      empty.className = "empty"; empty.textContent = "Không có món nào gần giống.";
      list.append(empty);
    }
    hints.forEach((item, i) => {
      const row = document.createElement("div"); row.className = "hint"; row.setAttribute("role", "option");
      const icon = document.createElement("span"); icon.textContent = item.icon;
      const name = document.createElement("span"); name.className = "name"; name.textContent = item.name;
      const cat = document.createElement("small"); cat.textContent = item.category; name.append(cat);
      const price = document.createElement("span"); price.className = "price"; price.textContent = item.price;
      row.append(icon, name, price);
      row.onmouseenter = () => mark(i);
      row.onmousedown = (e) => { e.preventDefault(); input.value = ""; send({ code: item.code }); };
      list.append(row);
    });
    list.hidden = false; input.setAttribute("aria-expanded", "true");
  };

  input.oninput = show;
  input.onfocus = show;
  input.onblur = close;
  input.onkeydown = (e) => {
    e.stopPropagation();                        // không để phím tắt của Streamlit bắt chữ đang gõ
    if (e.key === "Escape") close();
    if (list.hidden || !hints.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); mark((active + 1) % hints.length); }
    if (e.key === "ArrowUp") { e.preventDefault(); mark((active - 1 + hints.length) % hints.length); }
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    if (!list.hidden && active >= 0) { const code = hints[active].code; input.value = ""; return send({ code }); }
    send({ query: input.value.trim() });
  };
}
"""

_box = st.components.v2.component("fastbite_search", html=HTML, css=CSS, js=JS)


def _remember():
    st.session_state["_search_goto"] = st.session_state[KEY]["submit"]


def search_box(menu, value=""):
    """Vẽ ô tìm; value: từ khóa đang xem ở trang Sản phẩm (để ô tìm không bị trống sau khi tìm)."""
    items = [{"code": r.item_id, "name": r.name, "category": r.category, "match": search_category(r.category),
              "icon": CATEGORY_ICON.get(r.category, "🍽️"),
              "price": f"{r.price:,}₫".replace(",", ".")} for r in menu.itertuples()]
    _box(key=KEY, data={"items": items, "value": value, "max": MAX_HINTS}, on_submit_change=_remember)


def go(products, product):
    """Chuyển trang theo lần tìm vừa gửi (gọi trước khi chạy trang)."""
    goto = st.session_state.pop("_search_goto", None)
    if not goto:
        return
    if goto.get("code"):
        st.switch_page(product, query_params={"ma": str(goto["code"])})
    query = str(goto.get("query") or "")[:60]
    st.switch_page(products, query_params={"tim": query} if query else {})
