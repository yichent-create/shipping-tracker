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


# 同一港口的不同 UN/LOCODE 写法：SMDG 用 CNSGH（备用 CNSHG），船公司多用 CNSHA
PORT_ALIASES = [{"CNSHA", "CNSGH", "CNSHG"}]

# 上海港集装箱码头：SMDG 代码 -> (中文名, 港区)
SHANGHAI = {
    "SPICT": ("浦东国际（外高桥一期）", "外高桥"),
    "WAIG": ("振东（外高桥二期）", "外高桥"),
    "SECT": ("沪东（外高桥四期）", "外高桥"),
    "SMCT": ("明东（外高桥五期）", "外高桥"),
    "SHENG": ("盛东（洋山一、二期）", "洋山"),
    "SGICT": ("冠东（洋山三期）", "洋山"),
    "SIPGSD": ("尚东（洋山四期）", "洋山"),
}


def _aliases(port: str) -> set[str]:
    for group in PORT_ALIASES:
        if port in group:
            return group
    return {port}


def lookup(terminals: list[dict]) -> dict:
    """'PORT:CODE' -> terminal。包含别名港口代码（上海 CNSHA/CNSGH/CNSHG 互通），
    上海码头附加 name_cn（中文名）与 area（外高桥/洋山）。"""
    m = {}
    for t in terminals:
        ports = set()
        for p in filter(None, [t["port"], *t.get("alt_port", "").replace(";", ",").split(",")]):
            ports |= _aliases(p.strip())
        t = dict(t)
        if ports & PORT_ALIASES[0] and t["code"] in SHANGHAI:
            t["name_cn"], t["area"] = SHANGHAI[t["code"]]
        for p in ports:
            m[f"{p}:{t['code']}"] = t
    return m
