"""Drewry World Container Index (WCI)，每周四更新，数据来自官网文字说明。"""
from __future__ import annotations

import re
from datetime import datetime

from bs4 import BeautifulSoup

from common import get, now_cst

URL = "https://www.drewry.co.uk/supply-chain-advisors/world-container-index-assessed-by-drewry"

ROUTE_RE = re.compile(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)?) to ([A-Z][a-z]+(?: [A-Z][a-z]+)?)\b")
USD_RE = re.compile(r"\$([\d,]+)")

CN = {
    "Shanghai": "上海", "Rotterdam": "鹿特丹", "Genoa": "热那亚", "Los Angeles": "洛杉矶",
    "New York": "纽约", "Rotterdam ": "鹿特丹",
}


def _cn(name: str) -> str:
    return CN.get(name, name)


def parse(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    paras = [p.get_text(" ", strip=True) for p in soup.select("p, li")]
    paras = [p for p in paras if "$" in p and ("WCI" in p or " to " in p)]

    composite = None
    routes: dict[str, float] = {}
    for p in paras:
        if composite is None and "WCI" in p:
            m = re.search(r"\$([\d,]+) per 40ft", p)
            if m:
                composite = float(m.group(1).replace(",", ""))
        for sent in re.split(r"(?<=[.;])\s+", p):
            rts = [r for r in ROUTE_RE.findall(sent) if r[0] in CN or r[1] in CN]
            usd = USD_RE.findall(sent)
            if rts and len(rts) == len(usd):
                for (a, b), v in zip(rts, usd):
                    routes[f"{_cn(a)} → {_cn(b)}"] = float(v.replace(",", ""))

    period = None
    m = re.search(r"(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", title)
    if m:
        today = now_cst()
        d = datetime.strptime(f"{m.group(1)} {m.group(2)} {today.year}", "%d %b %Y")
        if d.month > today.month:  # 跨年
            d = d.replace(year=today.year - 1)
        period = d.strftime("%Y-%m-%d")

    if composite is None:
        raise ValueError(f"未能从页面解析出 WCI 综合指数（页面标题：{title!r}，匹配段落 {len(paras)} 个，长度 {len(html)}）")
    if period is None:
        raise ValueError(f"未能从页面标题解析出数据期：{title!r}")
    return {
        "url": URL,
        "title": title,
        "period": period,
        "composite": composite,
        "routes": routes,
        "commentary": paras[:6],
    }


def fetch(s) -> dict:
    r = get(s, URL)
    if r.status_code != 200:
        raise ValueError(f"HTTP {r.status_code}（最终地址 {r.url}）")
    return parse(r.text)


def merge_history(hist: dict, d: dict) -> dict:
    series = hist.setdefault("series", {})
    series.setdefault("WCI 综合指数 (美元/40尺)", {})[d["period"]] = d["composite"]
    for k, v in d["routes"].items():
        series.setdefault(k, {})[d["period"]] = v
    return hist
