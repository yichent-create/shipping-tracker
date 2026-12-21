"""全球集装箱码头目录：SMDG Terminal Code List（行业标准码头代码表）。"""
from __future__ import annotations

import csv
import io

from common import get

URL = "https://raw.githubusercontent.com/smdg-org/Terminal-Code-List/master/SMDG%20Terminal%20Code%20List.csv"


def parse(text: str) -> list[dict]:
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        if r.get("Valid to"):
            continue  # 已停用
        out.append({
            "port": r["UNLOCODE"],
            "alt_port": r.get("Alternative UNLOCODE") or "",
            "code": r["Terminal Code"],
            "name": r["Terminal Facility Name"],
            "company": r.get("Terminal Company Name") or "",
            "lat": r.get("Latitude") or "",
            "lon": r.get("Longitude") or "",
            "website": r.get("Terminal Website") or "",
            "address": r.get("Terminal Address") or "",
        })
    return out


def fetch(s) -> list[dict]:
    r = get(s, URL)
    r.encoding = "utf-8"
    return parse(r.text)


def lookup(terminals: list[dict]) -> dict:
    """'PORT:CODE' -> terminal (包含别名港口代码，如 上海 CNSGH/CNSHA)."""
    m = {}
    for t in terminals:
        for p in filter(None, [t["port"], *t["alt_port"].replace(";", ",").split(",")]):
            m[f"{p.strip()}:{t['code']}"] = t
    return m
