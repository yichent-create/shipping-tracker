"""航运行业新闻：Google News RSS（在 GitHub 服务器上抓取，生成到网站数据里，国内访问网站不受影响）。"""
from __future__ import annotations

import re
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from bs4 import BeautifulSoup

from common import CST, get


def _bing(q: str, lang: str) -> str:
    mkt = "zh-CN" if lang == "zh" else "en-US"
    return f"https://www.bing.com/news/search?q={quote(q)}&format=rss&mkt={mkt}"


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
        # 优先 Bing（链接在国内可打开），失败再用 Google News
        found = []
        for url in (_bing(t["query"], t.get("lang", "zh")), _rss(t["query"], t.get("lang", "zh"))):
            try:
                found = parse(get(s, url, retries=2).text, t["name"])
            except Exception:  # noqa: BLE001
                found = []
            if found:
                break
        for n in found[:per_topic]:
            key = re.sub(r"\W", "", n["title"])[:40]
            if key in seen:
                continue
            seen.add(key)
            items.append(n)
    items.sort(key=lambda x: x["time"], reverse=True)
    return items
