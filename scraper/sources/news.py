"""航运行业新闻：国际船舶网 (eworldship.com) 航运频道。国内可直接打开原文链接。

文章链接格式 /html/<年>/<栏目>_<月日>/<编号>.html，发布日期从链接中解析。
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from common import get

LINK_RE = re.compile(r"/html/(\d{4})/([A-Za-z_]+?)_(\d{2})(\d{2})/(\d+)\.html$")

TOPIC = [
    (re.compile(r"集运|集装箱|运价|班轮|运费|附加费|GRI|PSS|马士基|中远|达飞|赫伯罗特|地中海航运|MSC|ONE|长荣|阳明|万海|HMM|以星"), "集运与船公司"),
    (re.compile(r"港|码头|靠泊|拥堵|吞吐"), "港口与码头"),
    (re.compile(r"干散|散货|BDI|油轮|油运|LNG|LPG|原油|成品油|VLCC"), "散货与油气"),
]


def topic_of(title: str) -> str:
    for rx, name in TOPIC:
        if rx.search(title):
            return name
    return "航运综合"


def parse(html: str, base: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    seen, out = set(), []
    for a in soup.find_all("a", href=True):
        m = LINK_RE.search(a["href"])
        title = a.get_text(" ", strip=True)
        if not m or len(title) < 8:
            continue
        aid = m.group(5)
        if aid in seen:
            continue
        seen.add(aid)
        out.append({
            "topic": topic_of(title),
            "title": title,
            "source": "国际船舶网",
            "time": f"{m.group(1)}-{m.group(3)}-{m.group(4)}",
            "link": urljoin(base, a["href"]),
            "id": int(aid),
        })
    out.sort(key=lambda x: (x["time"], x["id"]), reverse=True)
    return out


def fetch(s, sources: list[dict], limit: int = 60) -> list[dict]:
    items: list[dict] = []
    for src in sources:
        r = get(s, src["url"])
        r.encoding = r.apparent_encoding or "utf-8"
        items += parse(r.text, src["url"])
    uniq = {i["link"]: i for i in items}
    out = sorted(uniq.values(), key=lambda x: (x["time"], x["id"]), reverse=True)[:limit]
    for i in out:
        i.pop("id", None)
    if not out:
        raise ValueError("新闻页面中没有解析到文章")
    return out
