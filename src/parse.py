# -*- coding: utf-8 -*-
"""解析商品 HTML → Category 列表。
==============================
重點：
  - HTMLParser 解析 OPTION / OPTGROUP，支援省略結尾標籤
  - 即時價格優先使用 c分類[value]，避免 Q() 位置與 HTML 不同步
  - 符號解碼（&#x2764❤️、↗↘）與特殊值（99999/99998）
"""

import re
import html as htmlmod
from html.parser import HTMLParser

from . import config
from .models import Category, Product


def _text(s):
    """移除 HTML 標籤。"""
    return re.sub(r"<[^>]+>", " ", s)


def _unescape(s):
    """解碼 HTML 實體（&#x2764→❤）並壓縮空白。"""
    return htmlmod.unescape(re.sub(r"\s+", " ", s))


def _parse_price_text(txt):
    """從 Q() 第 4 參數提取即時單價。
    '6990 ★'→6990, '99999'→99999, '48990↗$55990 ★'→55990（優先取 $ 後新價）。"""
    txt = re.sub(r"[\"']", "", txt)
    m = re.search(r"\$(\d[\d,]*)", txt)
    if m:
        return int(m.group(1).replace(",", ""))
    m = re.match(r"\s*(\d[\d,]*)", txt)
    return int(m.group(1).replace(",", "")) if m else 0


_ITEM_PRICE_RE = re.compile(r",\s*\$(\d[\d,]*)")


def _parse_option_text(txt):
    """從 option 文字提取：(品名, 原始價, 狀態)。
    只有可選（有 `, $價格`）的 option 才是商品，其餘回傳 None。
    格式：「商品名, $價格 ◆ ★ 熱賣」或「商品名, $43990↘$33990 ◆ ★」。"""
    raw = re.sub(r"\s+", " ", txt)
    if not raw:
        return None
    pm = _ITEM_PRICE_RE.search(raw)
    if not pm:
        return None  # 群組標題／副標題／說明列
    orig = int(pm.group(1).replace(",", ""))
    name = re.sub(r",\s*\$[0-9,]+.*$", "", raw).strip()
    status = ""
    if "↗" in raw or "↘" in raw:
        status = "異動"
    elif "❤" in raw or "♥" in raw:
        status = "專業"
    elif "熱賣" in raw:
        status = "熱賣"
    return name, orig, status


class _SelectParser(HTMLParser):
    """依文件順序解析選項，忽略註解並支援省略結尾標籤。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.options = []
        self.group = ""
        self.group_disabled = False
        self.current = None
        self.parts = []

    def finish_option(self):
        if self.current is not None:
            attrs, group, disabled = self.current
            self.options.append((attrs, group, disabled, "".join(self.parts)))
        self.current = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "optgroup":
            self.finish_option()
            self.group = re.sub(r"\s+", " ", attrs.get("label") or "").strip()
            self.group_disabled = "disabled" in attrs
        elif tag == "option":
            self.finish_option()
            self.current = (attrs, self.group,
                            self.group_disabled or "disabled" in attrs)
        elif self.current is not None:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("option", "optgroup", "select"):
            self.finish_option()
        if tag in ("optgroup", "select"):
            self.group = ""
            self.group_disabled = False

    def handle_data(self, data):
        if self.current is not None:
            self.parts.append(data)

def _parse_select(inner):
    """解析群組，保留所有實際 OPTION 的 DOM 序號。"""
    parser = _SelectParser()
    parser.feed(inner)
    parser.close()
    parser.finish_option()
    products, slot = [], {}
    seen_values = set()
    for i, (attrs, group, disabled, txt) in enumerate(parser.options):
        txt = re.sub(r"\s+", " ", txt)
        try:
            val = int(attrs.get("value", "0"))
        except (TypeError, ValueError):
            val = 0
        if val > 0:
            if val in seen_values:
                raise ValueError(f"商品識別碼重複：{val}，未套用資料；請重新更新。")
            seen_values.add(val)
        if val == 0 and i == 0 and not disabled:
            continue
        parsed = _parse_option_text(txt)
        if disabled or not parsed or val == 0:
            if not txt.strip():
                continue
            products.append(Product(value=val or -(i + 1), name=txt.strip(),
                                    group=group, orderable=False, raw=txt,
                                    status="價格待確認" if parsed and val == 0 else ""))
            continue
        name, orig, status = parsed
        if attrs.get("class", "") in ("r", "b"):
            status = "熱賣"
        suffix = txt[_ITEM_PRICE_RE.search(txt).end():]
        changed = re.findall(r"[↗↘]\s*\$(\d[\d,]*)", suffix)
        price = int(changed[-1].replace(",", "")) if changed else orig
        p = Product(value=val, name=name, group=group, orig_price=orig,
                    price=price, status=status, raw=txt)
        _set_price(p, price)
        products.append(p)
        slot[i] = p
    return products, slot


def _set_price(product, price):
    """無貨、停售與未確認價格禁止加入報價。"""
    product.price = price if price and price not in config.SPECIAL else 0
    if price is None:
        product.status = "價格待確認"
    elif price == 99999:
        product.status = "無貨"
    elif price in (0, 99998):
        product.status = "停售"
    elif price != product.orig_price and product.status != "熱賣":
        product.status = "異動"
    product.orderable = bool(price and price not in config.SPECIAL)


def _apply_realtime_price(cats, slots, ajax):
    """cN 陣列按 value 對應；Q 的位置可能屬於已篩選過的 DOM。"""
    tables = {}
    for match in re.finditer(r"\bc(\d+)\s*=\s*\[([^\]]*)\]", ajax):
        # 僅解析數字，絕不執行來源網站的 JavaScript。
        tables[int(match[1])] = [
            int(value.strip()) if value.strip().isdigit() else None
            for value in match[2].split(",")
        ]
    if not tables:
        raise ValueError("即時價格回應缺少商品價格表，未套用資料；請重新更新。")
    for category in cats:
        if category not in tables:
            if tables:
                for product in slots.get(category, {}).values():
                    _set_price(product, None)
            continue
        table = tables[category]
        for product in slots.get(category, {}).values():
            price = table[product.value] if 0 <= product.value < len(table) else None
            _set_price(product, price)



def parse_categories(html, ajax=None):
    """解析 HTML（+ 選配 ajax）回傳 list[Category]。"""
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    # 1) 抓各 n_a select 的商品
    sel = re.compile(r"<SELECT\b[^>]*\bname\s*=\s*['\"]?(n\d+)\b[^>]*>(.*?)</SELECT\s*>", re.I | re.S)
    cats = {}
    slots = {}  # 分類 a -> {option 序號: Product}
    for m in sel.finditer(html):
        idx = int(m.group(1)[1:])  # n1 -> 1
        if idx in cats:
            raise ValueError(f"商品分類重複：{idx}，未套用資料。")
        cats[idx], slots[idx] = _parse_select(m.group(2))

    # 2) 套用即時價
    if ajax is not None:
        if not cats:
            raise ValueError("找不到商品分類，來源格式可能已變更；未套用資料。")
        _apply_realtime_price(cats, slots, ajax)

    # 3) 抓分類名（Tfix 表格：<TD class=w>序號 <TD class=t>品名）
    name_rows = re.findall(
        r"<TR[^>]*><TD class=w>(\d+)<TD class=t>([^<]+)", html, re.S | re.I
    )
    names = {
        int(num): _unescape(re.sub(r"\s+", " ", name)).strip()
        for num, name in name_rows
    }

    return [
        Category(index=idx, name=names.get(idx, f"分類{idx}"), products=cats[idx])
        for idx in sorted(cats)
    ]
