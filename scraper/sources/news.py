"""航运行业新闻：Google News RSS（在 GitHub 服务器上抓取，生成到网站数据里）。

Google 新闻链接在国内打不开，网页上标题默认链接到百度搜索该标题，另附原文链接。"""
from __future__ import annotations

import re
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from bs4 import BeautifulSoup

from common import CST, get


def _rss(q: str, lang: str) -> str:
    if lang == "zh":
        return f"https://news.google.com/rss/search?q={quote(q)}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
    return f"https://news.google.com/rss/search?q={quote(q)}&hl=en-US&gl=US&ceid=US:en"


def parse(xml: str, topic: str) -> list[dict]:
    soup = BeautifulSoup(xml, "xml")
    out = []
    for it in soup.find_all("item"):
        title = it.title.get_text(strip=True) if it.title else ""
        src_el = it.find("source") or it.find("News:Source")
        src = src_el.get_text(strip=True) if src_el else ""
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        try:
            dt = parsedate_to_datetime(it.pubDate.get_text()).astimezone(CST).strftime("%Y-%m-%d %H:%M")
        except Exception:  # noqa: BLE001
            dt = ""
        out.append({"topic": topic, "title": title, "source": src, "time": dt,
                    "link": it.link.get_text(strip=True) if it.link else ""})
    return out


def fetch(s, topics: list[dict], per_topic: int = 15) -> list[dict]:
    items, seen = [], set()
    for t in topics:
        found = parse(get(s, _rss(t["query"], t.get("lang", "zh"))).text, t["name"])
        for n in found[:per_topic]:
            key = re.sub(r"\W", "", n["title"])[:40]
            if key in seen:
                continue
            seen.add(key)
            items.append(n)
    items.sort(key=lambda x: x["time"], reverse=True)
    return items
