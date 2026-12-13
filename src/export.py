# -*- coding: utf-8 -*-
"""匯出：完整分類報價 + 報價單 → Excel / CSV。"""

import csv
import re
from pathlib import Path

from . import config

_ILLEGAL = re.compile(r"[\[\]:*?/\\]")


def _xlsx_header(ws, titles, width_map=None):
    """寫入表頭並粗體。"""
    from openpyxl.styles import Font

    ws.append(titles)
    for c in ws[1]:
        c.font = Font(bold=True)
    if width_map:
        for col, w in width_map.items():
            ws.column_dimensions[col].width = w


def _safe_sheet_name(base, used):
    """Excel sheet 名稱：去非法字符、限 31 字、避免重名。"""
    name = _ILLEGAL.sub("_", base)[:31] or "sheet"
    n = 2
    while name in used:
        name = _ILLEGAL.sub("_", base)[: 31 - len(str(n)) - 1] + str(n)
        n += 1
    used.add(name)
    return name


def export_categories_xlsx(categories, path):
    """完整分類報價 → Excel（每分類一 sheet）。"""
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    used = set()
    for c in categories:
        ws = wb.create_sheet(title=_safe_sheet_name(f"{c.index}_{c.name[:20]}", used))
        _xlsx_header(
            ws,
            [
                "分類編號",
                "分類名稱",
                "子分類",
                "商品值",
                "品名",
                "原始價",
                "即時價",
                "狀態",
                "備註",
                "可加入報價",
            ],
            {
                "A": 10,
                "B": 18,
                "C": 16,
                "D": 8,
                "E": 45,
                "F": 10,
                "G": 10,
                "H": 10,
                "I": 40,
            },
        )
        for p in c.products:
            ws.append(
                [
                    c.index,
                    c.name,
                    p.group,
                    p.value,
                    p.name,
                    p.orig_price if p.orig_price else None,
                    p.price if p.orderable else None,
                    p.status,
                    p.raw,
                    "是" if p.orderable else "否",
                ]
            )
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return Path(path)


def export_categories_csv(categories, path):
    """完整分類報價 → CSV（UTF-8 with BOM，Excel 可開）。"""
    path = Path(path)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "分類編號",
                "分類名稱",
                "子分類",
                "商品值",
                "品名",
                "原始價",
                "即時價",
                "狀態",
                "備註",
                "可加入報價",
            ]
        )
        for c in categories:
            for p in c.products:
                w.writerow(
                    [
                        c.index,
                        c.name,
                        p.group,
                        p.value,
                        p.name,
                        p.orig_price if p.orig_price else "",
                        p.price if p.orderable else "",
                        p.status,
                        p.raw,
                        "是" if p.orderable else "否",
                    ]
                )
    return path


def export_quote_xlsx(quote_obj, path):
    """報價單 → Excel（依分類分組）。"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "報價單"
    _xlsx_header(
        ws,
        ["分類", "子分類", "品名", "單價", "數量", "小計", "狀態"],
        {"A": 18, "B": 16, "C": 45, "D": 10, "E": 8, "F": 12, "G": 10},
    )
    fill = PatternFill("solid", fgColor="FFF2CC")
    for cat, group, items in quote_obj.grouped():
        ws.append([cat, group or "—", "", "", "", "", ""])
        # ws[max_row] 是該列的 cell tuple，要逐格設定（舊版整列 .fill 會 AttributeError）
        for c in ws[ws.max_row]:
            c.fill = fill
        for it in items:
            ws.append(
                [
                    cat,
                    it.group,
                    it.product_name,
                    it.unit_price,
                    it.qty,
                    it.subtotal,
                    it.status,
                ]
            )
    ws.append(["", "", "總計", "", "", quote_obj.total(), ""])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return Path(path)


def export_quote_csv(quote_obj, path):
    """報價單 → CSV（依分類分組）。"""
    path = Path(path)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["分類", "子分類", "品名", "單價", "數量", "小計", "狀態"])
        for cat, group, items in quote_obj.grouped():
            w.writerow([cat, group or "—", "", "", "", "", ""])
            for it in items:
                w.writerow(
                    [
                        cat,
                        it.group,
                        it.product_name,
                        it.unit_price,
                        it.qty,
                        it.subtotal,
                        it.status,
                    ]
                )
        w.writerow(["", "", "總計", "", "", quote_obj.total(), ""])
    return path
