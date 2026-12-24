"""全球大型机场（OurAirports 开放数据，公共领域）。用于空运目的地下拉和城市搜索。"""
from __future__ import annotations

import csv
import io
import re

from common import get, read_json

BASE = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/"
AIRPORTS_URL = BASE + "airports.csv"
COUNTRIES_URL = BASE + "countries.csv"
PAGE = "https://ourairports.com/data/"

# OurAirports 国家英文名转成 slug 后与 SINO 不一致的，手工对照
ISO_TO_SLUG = {"CG": "congo", "CD": "democratic-republic-of-the-congo", "CI": "ivory-coast",
               "CV": "cabo-verde", "ST": "sao-tome-and-principe", "CZ": "czech-republic",
               "MK": "north-macedonia", "SZ": "eswatini", "TL": "timor-leste", "VA": "vatican-city",
               "KP": "north-korea", "KR": "south-korea", "FM": "micronesia", "TW": "taiwan", "HK": "hong-kong"}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def parse(airports_csv: str, countries_csv: str, known_slugs: set[str], city_zh: dict, min_count: int = 300) -> list[dict]:
    names = {r["code"]: r["name"] for r in csv.DictReader(io.StringIO(countries_csv))}
    out = []
    for r in csv.DictReader(io.StringIO(airports_csv)):
        if r.get("type") != "large_airport" or not r.get("iata_code") or r.get("iso_country") == "CN":
            continue
        iso = r["iso_country"]
        slug = ISO_TO_SLUG.get(iso) or _slug(names.get(iso, ""))
        iata = r["iata_code"].strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", iata):
            continue
        out.append({
            "iata": iata,
            "name": r["name"],
            "city": r.get("municipality") or "",
            "city_zh": city_zh.get(iata, ""),
            "iso": iso,
            "country": slug if slug in known_slugs else "",
        })
    if len(out) < min_count:
        raise ValueError(f"机场数量异常：{len(out)}")
    out.sort(key=lambda a: (a["city_zh"] == "", a["iata"]))
    return out


def fetch(s, known_slugs: set[str], city_zh: dict) -> list[dict]:
    a = get(s, AIRPORTS_URL)
    c = get(s, COUNTRIES_URL)
    a.encoding = c.encoding = "utf-8"
    return parse(a.text, c.text, known_slugs, city_zh)
