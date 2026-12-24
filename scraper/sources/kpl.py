"""PVG 出发空运运价表：kplsha.com（第三方货代公开报价页，ASP.NET GridView 分页）。

只读取公开页面；翻页按页面自己的 __doPostBack 表单回发。页面未注明币种与公司名，
页面展示时默认只显示条数和来源链接（具体价格需对方同意后再公开）。
"""
from __future__ import annotations

import re
import time
from datetime import date

from bs4 import BeautifulSoup

from common import get, now_cst, post

URL = "http://www.kplsha.com/TicketInfo.aspx?QYG=PVG&MDG=&HKGS="
POST_URL = "http://www.kplsha.com/TicketInfo.aspx?QYG=PVG&MDG=&HKGS="
GRID = "ctl00_pageBody_GridViewTicket"
EXPECTED_HEAD = ["起运港", "目的港", "航空公司", "航班周期", "到达天数", "包装规范",
                 "+45", "+100", "+300", "+500", "+1000", "+2000", "备注"]
BREAKS = ["45", "100", "300", "500", "1000", "2000"]
MAX_PAGES = 20
PAGE_DELAY = 2.0
TIME_LIMIT = 180  # 秒；超过即停止，保留上次数据


class LayoutChanged(Exception):
    pass


_DATE_RE = re.compile(r"^\s*(\d{1,2})\s*/\s*(\d{1,2})\s*(?:号|起|日)?")


def effective_date(remark: str, today: date) -> str:
    """备注开头的 “12/26 起”“1/3 号” 解析为生效日期；解析不出返回 “未注明”。"""
    m = _DATE_RE.match(remark or "")
    if not m:
        return "未注明"
    mo, d = int(m.group(1)), int(m.group(2))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return "未注明"
    year = today.year
    if mo - today.month > 6:      # 例如 1 月看到 12/26：去年
        year -= 1
    elif today.month - mo > 6:    # 例如 12 月看到 1/3：明年
        year += 1
    try:
        return date(year, mo, d).isoformat()
    except ValueError:
        return "未注明"


def _num(s: str):
    s = s.strip()
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def parse_page(html: str, today: date) -> tuple[list[dict], bool, dict]:
    """返回 (报价行, 是否有下一页, 回发表单字段)。"""
    soup = BeautifulSoup(html, "lxml")
    table = soup.find("table", id=GRID)
    if table is None:
        raise LayoutChanged("找不到运价表")
    rows = table.find_all("tr", recursive=False) or table.select("tbody > tr")
    head = [th.get_text(" ", strip=True) for th in rows[0].find_all("th")]
    if len(head) != len(EXPECTED_HEAD) or not all(h.startswith(e) for h, e in zip(head, EXPECTED_HEAD)):
        raise LayoutChanged(f"表头变化：{head}")
    out = []
    for tr in rows[1:]:
        tds = tr.find_all("td", recursive=False)
        if len(tds) != len(EXPECTED_HEAD):
            continue  # 分页行
        c = [td.get_text(" ", strip=True) for td in tds]
        pol, pod = c[0].upper(), c[1].upper()
        if not (re.fullmatch(r"[A-Z]{3}", pol) and re.fullmatch(r"[A-Z]{3}", pod)):
            continue
        tt = c[4]
        via = re.findall(r"\b([A-Z]{3})\s*转", tt)
        out.append({
            "pol": pol, "pod": pod, "airline": c[2], "frequency": c[3],
            "transit": tt, "direct": tt.startswith("直达"), "via": via,
            "packaging": c[5],
            "rates": {b: _num(v) for b, v in zip(BREAKS, c[6:12])},
            "remark": c[12], "effective": effective_date(c[12], today),
        })
    has_next = "Page$Next" in str(table)
    form = {i.get("name"): i.get("value", "") for i in soup.select("input[type=hidden]") if i.get("name")}
    return out, has_next, form


def fetch(s) -> dict:
    today = now_cst().date()
    start = time.monotonic()
    r = get(s, URL)
    r.raise_for_status()
    r.encoding = r.apparent_encoding or "utf-8"
    rows, has_next, form = parse_page(r.text, today)
    pages = 1
    truncated = False
    while has_next:
        if pages >= MAX_PAGES or time.monotonic() - start > TIME_LIMIT:
            truncated = True
            break
        time.sleep(PAGE_DELAY)
        data = dict(form, __EVENTTARGET="ctl00$pageBody$GridViewTicket", __EVENTARGUMENT="Page$Next")
        r = post(s, POST_URL, data=data, headers={"Referer": URL})
        r.raise_for_status()
        r.encoding = r.apparent_encoding or "utf-8"
        more, has_next, form = parse_page(r.text, today)
        rows += more
        pages += 1
    if not rows:
        raise ValueError("运价表为空")
    if time.monotonic() - start > TIME_LIMIT:
        raise TimeoutError(f"抓取超过 {TIME_LIMIT} 秒，已停止")
    return {"url": URL, "pages": pages, "truncated": truncated, "currency": "未注明",
            "fetched": now_cst().strftime("%Y-%m-%d %H:%M"), "rows": rows}


def summarize(d: dict, publish_prices: bool) -> dict:
    """写入公开的 latest.json。未获对方同意公开价格时，只保留每个目的地的条数、航司、时效等，不含价格和备注。"""
    by_pod: dict[str, dict] = {}
    for r in d["rows"]:
        g = by_pod.setdefault(r["pod"], {"count": 0, "airlines": [], "transit": [], "effective": []})
        g["count"] += 1
        for k, v in (("airlines", r["airline"]), ("transit", r["transit"]), ("effective", r["effective"])):
            if v and v not in g[k]:
                g[k].append(v)
        if publish_prices:
            g.setdefault("rows", []).append(r)
    return {k: d[k] for k in ("url", "pages", "truncated", "currency", "fetched")} | {
        "publish_prices": publish_prices, "total": len(d["rows"]), "by_pod": by_pod}
