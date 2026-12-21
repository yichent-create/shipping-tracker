"""SINO Shipping Lane Tracker 开放数据：中国出口到各国的海运 20GP/40GP 月度基准价区间、空运每公斤价格。

- 数据：https://www.sino-shipping.com/lane-tracker/latest.json （文档 /lane-tracker/open-data/）
- 许可：CC BY 4.0，须署名 "SINO Shipping Lane Tracker, <月份>"
- 性质：单一货代的月度基准价区间，不是交易所指数，也不是船公司报价；
  provenance.sea_fcl 标明该国海运整箱价为实测 (measured) 或推算 (extrapolated)。
- 每月发布一次，本站每天最多检查一次。
"""
from __future__ import annotations

import json
from pathlib import Path

from common import get

URL = "https://www.sino-shipping.com/lane-tracker/latest.json"
PAGE = "https://www.sino-shipping.com/zh/lane-tracker/"
NAMES = json.loads((Path(__file__).resolve().parent.parent / "data" / "country_zh.json").read_text(encoding="utf-8"))

PROVENANCE_CN = {"measured": "实测", "extrapolated": "推算", "not_offered": "不提供", "unknown": "未知"}


def _range(v):
    if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
        return [v[0], v[1]]
    return None


def parse(data: dict) -> dict:
    # 结构校验：字段缺失说明对方改版，直接失败（页面保留旧数据并标"过期"），不显示空值
    if not data.get("license"):
        raise ValueError("SINO 数据缺少 license 字段")
    if not isinstance(data.get("countries"), list) or not data["countries"]:
        raise ValueError("SINO 数据缺少 countries 列表")
    rows = []
    for c in data["countries"]:
        rates_raw = c.get("rates")
        if not isinstance(rates_raw, dict) or "sea_20gp_usd" not in rates_raw or "sea_40gp_usd" not in rates_raw:
            raise ValueError(f"SINO 数据结构变化：{c.get('slug')} 缺少 sea_20gp_usd / sea_40gp_usd")
        slug = c.get("slug")
        if not slug or slug == "china":  # 起运地就是中国
            continue
        rates = c.get("rates") or {}
        r20, r40 = _range(rates.get("sea_20gp_usd")), _range(rates.get("sea_40gp_usd"))
        air = rates.get("air_perkg_usd") if isinstance(rates.get("air_perkg_usd"), (int, float)) else None
        if not r20 and not r40 and air is None:
            continue  # 没有任何数据的国家不列出（下拉框只列有数据的）
        provs = c.get("provenance") or {}
        prov = provs.get("sea_fcl", "unknown")
        prov_air = provs.get("air", "unknown")
        mom = c.get("mom_delta") or {}
        td = c.get("transit_days") or {}
        rows.append({
            "slug": slug,
            "name": NAMES.get(slug, slug),
            "sea_20gp": r20,
            "sea_40gp": r40,
            "transit_sea": _range(td.get("sea")),
            "mom_20gp": mom.get("sea_20gp"),
            "mom_40gp": mom.get("sea_40gp"),
            "provenance": prov,
            "provenance_cn": PROVENANCE_CN.get(prov, prov),
            "air_perkg": air,
            "transit_air": _range(td.get("air")),
            "mom_air": mom.get("air"),
            "provenance_air_cn": PROVENANCE_CN.get(prov_air, prov_air),
        })
    rows.sort(key=lambda r: r["name"])
    if not rows:
        raise ValueError("SINO 数据中没有任何国家的价格")
    month = data.get("month")
    if not month:
        raise ValueError("SINO 数据缺少 month 字段")
    return {
        "url": URL,
        "page": PAGE,
        "month": month,
        "published": data.get("published"),
        "license": data.get("license"),
        "attribution": f"SINO Shipping Lane Tracker, {month}",
        "disclaimer": data.get("disclaimer"),
        "origin": "中国",
        "rows": rows,
    }


def fetch(s) -> dict:
    r = get(s, URL)
    r.raise_for_status()
    return parse(r.json())
