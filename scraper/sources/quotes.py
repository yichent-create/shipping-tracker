"""本公司海运报价（Tang 公司自己的报价，人工录入）。

文件：scraper/data/quotes/company.csv（UTF-8，第一行为表头，格式见 README）。
不联网。格式错误的行会跳过，并记下行号和原因。录入人只填缩写，不要填全名或手机号。
不要从运去哪等第三方平台抄录报价：其用户协议禁止未经书面许可复制、传播平台内容。
网页表单（Cloudflare Worker，见 worker/）只能新增行；删除请把该行“已删除”列填“是”（软删除，可恢复）。
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date

HEADER = ["起运港", "目的港", "箱型", "价格", "币种", "船公司", "有效期起", "有效期止", "录入日期", "录入人", "编号", "已删除"]
ID = re.compile(r"[A-Za-z0-9]{4,16}")
DELETED = {"是", "Y", "YES", "1", "TRUE"}
FORMULA = ("=", "+", "-", "@")  # 用 Excel 打开时会被当成公式
CONTAINERS = {"20GP", "40GP", "40HQ", "45HQ", "20RF", "40RF", "40NOR", "20OT", "40OT", "20FR", "40FR", "20TK"}
LOCODE = re.compile(r"[A-Z]{2}[A-Z2-9]{3}")
CURRENCY = re.compile(r"[A-Z]{3}")
PHONE = re.compile(r"\d{7,}")
STALE_DAYS = 7
SOURCE = "本公司报价（人工录入）"


class RowError(ValueError):
    pass


def _date(s: str, field: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise RowError(f"{field}须为 YYYY-MM-DD 格式的日期") from None


def _price(s: str) -> float:
    try:
        p = float(s.replace(",", ""))
    except ValueError:
        raise RowError("价格须为数字") from None
    if p <= 0:
        raise RowError("价格须大于 0")
    return p


def parse_row(raw: list[str], today: date) -> dict:
    if len(raw) != len(HEADER):
        raise RowError(f"应有 {len(HEADER)} 列，实际 {len(raw)} 列")
    c = dict(zip(HEADER, (x.strip() for x in raw)))
    pol, pod = c["起运港"].upper(), c["目的港"].upper()
    if not LOCODE.fullmatch(pol) or not LOCODE.fullmatch(pod):
        raise RowError("起运港/目的港须为 5 位 UN/LOCODE，例如 CNSHA、DEHAM")
    box = c["箱型"].upper()
    if box not in CONTAINERS:
        raise RowError(f"箱型须为 {'/'.join(sorted(CONTAINERS))} 之一")
    price = _price(c["价格"])
    cur = c["币种"].upper()
    if not CURRENCY.fullmatch(cur):
        raise RowError("币种须为 3 位字母代码，例如 USD、CNY")
    vf = _date(c["有效期起"], "有效期起")
    vt = _date(c["有效期止"], "有效期止")
    entered = _date(c["录入日期"], "录入日期")
    if vf > vt:
        raise RowError("有效期起晚于有效期止")
    who = c["录入人"]
    if not who or len(who) > 10 or PHONE.search(who):
        raise RowError("录入人须填缩写（不超过 10 个字符，不要填手机号）")
    if c["船公司"].startswith(FORMULA) or who.startswith(FORMULA):
        raise RowError("船公司 / 录入人不能以 = + - @ 开头")
    if c["编号"] and not ID.fullmatch(c["编号"]):
        raise RowError("编号须为 4–16 位字母或数字")
    return {"pol": pol, "pod": pod, "container": box, "price": price, "currency": cur,
            "carrier": c["船公司"], "valid_from": vf.isoformat(), "valid_to": vt.isoformat(),
            "entered": entered.isoformat(), "by": who, "id": c["编号"],
            "expired": vt < today, "stale": (today - entered).days > STALE_DAYS}


def parse(text: str, today: date) -> dict:
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))  # Excel 另存的 UTF-8 带 BOM
    head = [h.strip() for h in next(reader, [])]
    if not head:
        raise ValueError("报价表为空（缺少表头）")
    if head != HEADER:
        raise ValueError(f"表头应为：{','.join(HEADER)}；实际为：{','.join(head)}")
    rows, skipped, deleted = [], [], 0
    for n, raw in enumerate(reader, start=2):
        if not any(x.strip() for x in raw):
            continue
        if len(raw) == len(HEADER) and raw[-1].strip().upper() in DELETED:
            deleted += 1  # 软删除：保留在表里，网页不显示
            continue
        try:
            row = parse_row(raw, today)
            row["id"] = row["id"] or f"L{n}"  # 手工录入没填编号时，用行号代替
            rows.append(row)
        except RowError as e:
            skipped.append({"line": n, "reason": str(e)})
    rows.sort(key=lambda r: (r["expired"], r["pol"], r["pod"], r["container"], r["price"]))
    return {"source": SOURCE, "rows": rows, "skipped": skipped, "deleted": deleted,
            "latest_entry": max((r["entered"] for r in rows), default=None)}
