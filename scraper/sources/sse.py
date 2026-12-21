"""上海航运交易所 (sse.net.cn) 运价指数。

页面为服务端渲染的 HTML 表格 (table.lb1)，每周五更新。
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from common import get, to_float

BASE = "https://www.sse.net.cn/index/singleIndex?indexType="

DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def parse_tables(html: str) -> list[list[list[str]]]:
    soup = BeautifulSoup(html, "html.parser")
    tables = []
    for t in soup.select("table.lb1"):
        rows = []
        for tr in t.find_all("tr"):
            cells = [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in tr.find_all(["td", "th"])]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows)
    return tables


def extract_series(tables: list[list[list[str]]]):
    """Find '本期<date>' header column; return (period_date, {row_name: value}, prev_date)."""
    for rows in tables:
        header = rows[0]
        cur_idx = next((i for i, c in enumerate(header) if "本期" in c), None)
        if cur_idx is None:  # 例如 CDFI 表头为 "指数/运价 2026-12-18"
            cur_idx = next((i for i, c in enumerate(header) if DATE_RE.search(c) and "上期" not in c), None)
        if cur_idx is None:
            continue
        m = DATE_RE.search(header[cur_idx])
        if not m:
            continue
        period = m.group(1)
        prev_idx = next((i for i, c in enumerate(header) if "上期" in c), None)
        prev_date = None
        if prev_idx is not None:
            pm = DATE_RE.search(header[prev_idx])
            prev_date = pm.group(1) if pm else None
        values, prev_values = {}, {}
        for r in rows[1:]:
            if len(r) != len(header):
                continue
            v = to_float(r[cur_idx])
            if v is None:
                continue
            values[r[0]] = v
            if prev_idx is not None:
                pv = to_float(r[prev_idx])
                if pv is not None:
                    prev_values[r[0]] = pv
        if values:
            return period, values, prev_date, prev_values
    return None, {}, None, {}


def fetch_index(s, code: str) -> dict:
    r = get(s, BASE + code)
    r.encoding = r.apparent_encoding or "utf-8"
    tables = parse_tables(r.text)
    period, values, prev_date, prev_values = extract_series(tables)
    if not tables:
        raise ValueError("页面中未找到数据表")
    return {
        "code": code,
        "url": BASE + code,
        "period": period,
        "prev_period": prev_date,
        "tables": tables,
        "values": values,
        "prev_values": prev_values,
    }


def merge_history(hist: dict, idx: dict) -> dict:
    """hist = {"series": {name: {date: value}}}"""
    series = hist.setdefault("series", {})
    for date, vals in ((idx.get("prev_period"), idx.get("prev_values")), (idx.get("period"), idx.get("values"))):
        if not date or not vals:
            continue
        for name, v in vals.items():
            series.setdefault(name, {})[date] = v
    return hist
