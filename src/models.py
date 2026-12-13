# -*- coding: utf-8 -*-
"""資料模型：Category、Product、QuoteItem、Quote。"""

from dataclasses import dataclass, field


@dataclass
class Product:
    """單一商品（各分類的下拉選項）。"""

    value: int  # option value（原站索引，含跳號）
    name: str  # 品名
    group: str = ""  # OPTGROUP 子分類（ex: DDR5 單條）
    orig_price: int = 0  # option 內原始價
    price: int = 0  # 即時單價（優先）
    status: str = ""  # 異動/熱賣/專業/無貨/停售
    raw: str = ""  # 原始 option 文字
    orderable: bool = True  # False = 群組標題／副標題（原站不可選），只顯示不能估價

    @property
    def subtotal(self):
        return self.price  # 單品小計（未乘數量）


@dataclass
class Category:
    """一個分類（原站 n1..n30）。"""

    index: int
    name: str
    products: list = field(default_factory=list)  # list[Product]

    @property
    def count(self):
        return sum(1 for product in self.products if product.orderable)


@dataclass
class QuoteItem:
    """報價單中的單一商品（含數量）。"""

    category: str = ""  # 分類名
    group: str = ""  # OPTGROUP 子分類
    product_name: str = ""  # 品名
    unit_price: int = 0  # 單價（含稅）
    qty: int = 1
    status: str = ""
    raw: str = ""
    source_id: tuple = ()  # category index + option value

    @property
    def subtotal(self) -> int:
        return self.unit_price * self.qty

    def to_row(self):
        return {
            "分類": self.category,
            "子分類": self.group,
            "品名": self.product_name,
            "單價": self.unit_price,
            "數量": self.qty,
            "小計": self.subtotal,
            "狀態": self.status,
            "備註": self.raw,
        }


@dataclass
class Quote:
    """報價單：多個商品 + 總和，依分類分組。"""

    items: list = field(default_factory=list)
    title: str = "CPC電腦估價單"

    def add(self, category, product_name, unit_price, group="", status="", raw="", source_id=()):
        existing = next(
            (
                i
                for i in self.items
                if (i.source_id, i.category, i.group, i.product_name, i.unit_price, i.raw)
                == (source_id, category, group, product_name, unit_price, raw)
            ),
            None,
        )
        if existing:
            existing.qty += 1
        else:
            self.items.append(
                QuoteItem(category, group, product_name, unit_price, 1, status, raw, source_id)
            )

    def remove(self, index):
        if 0 <= index < len(self.items):
            del self.items[index]

    def clear(self):
        self.items.clear()

    def set_qty(self, index, qty):
        if 0 <= index < len(self.items):
            self.items[index].qty = max(1, qty)

    def adjust_qty(self, index, delta):
        if 0 <= index < len(self.items):
            self.items[index].qty = max(1, self.items[index].qty + delta)

    def total(self) -> int:
        return sum(i.subtotal for i in self.items)

    def total_count(self) -> int:
        return sum(i.qty for i in self.items)

    def count(self) -> int:
        return len(self.items)

    def grouped(self):
        """依分類分組，回傳 [(category, group_name, [items]), ...]。
        保留加入順序，group 為 OPTGROUP 子分類（可為空）。"""
        order = []
        groups = {}
        for item in self.items:
            if item.category not in groups:
                groups[item.category] = {"_order": [], "_map": {}}
                order.append(item.category)
            bucket = groups[item.category]
            gk = item.group or ""
            if gk not in bucket["_map"]:
                bucket["_order"].append(gk)
                bucket["_map"][gk] = []
            bucket["_map"][gk].append(item)
        result = []
        for cat in order:
            bucket = groups[cat]
            for gk in bucket["_order"]:
                result.append((cat, gk, bucket["_map"][gk]))
        return result

    def to_list(self):
        return [i.to_row() for i in self.items]
