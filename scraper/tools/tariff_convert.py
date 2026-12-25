"""把《中华人民共和国进出口税则（2026）》PDF 转成网页用的 JSON（每年运行一次，不在定时任务里跑）。

原件：国务院关税税则委员会公告 2025 年第 12 号（2025-12-31）附件
https://gss.mof.gov.cn/gzdt/zhengcefabu/202512/P020251231607833453633.pdf
用法：python scraper/tools/tariff_convert.py <原件.pdf> docs/data/hs
输出：
  index.json          全部税号的编码 + 名称（供品名搜索）
  ch/<两位章号>.json   每章各税号的完整税率
原件的税率写法照原样保留（例如 "10"、"20①"），只把脚注编号换成脚注原文、把"∆"暂定税率拆成单独字段。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pdfplumber

SOURCE = "国务院关税税则委员会公告2025年第12号《中华人民共和国进出口税则（2026）》"
SOURCE_URL = "https://gss.mof.gov.cn/gzdt/zhengcefabu/202512/P020251231607833453633.pdf"  # 原件 PDF（约 70MB，点击会下载）
SOURCE_PAGE = "https://gss.mof.gov.cn/gzdt/zhengcefabu/202512/t20251231_3981044.htm"  # 公告网页（页面上显示这个链接）
VERSION = "2026-01-01"
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
RATE = re.compile(rf"^(?:\d+(?:\.\d+)?)?[{CIRCLED}]*(?:[∆△]\d+(?:\.\d+)?[{CIRCLED}]*)?$")
CODE8 = re.compile(r"^\d{4}\.\d{4}$")
EXCODE = re.compile(r"^ex(\d{8})$")
PAGES: list[int] = []  # 调试用：只转换这些页
HEAD4 = re.compile(r"^\d{2}\.\d{2}$")


def lines_of(page):
    """按纵坐标把词归成行（容差 3pt），行内按横坐标排序。"""
    rows: list[list[dict]] = []
    for w in sorted(page.extract_words(), key=lambda w: (round(w["top"]), w["x0"])):
        for r in rows:
            if abs(r[0]["top"] - w["top"]) <= 3:
                r.append(w)
                break
        else:
            rows.append([w])
    for r in rows:
        r.sort(key=lambda w: w["x0"])
    return sorted(rows, key=lambda r: r[0]["top"])


def split_rate(raw: str, notes: dict) -> dict:
    """'7∆5' → {'rate':'7','provisional':'5'}；脚注编号换成原文。"""
    out: dict = {}
    base, _, prov = raw.replace("△", "∆").partition("∆")
    marks = [c for c in raw if c in CIRCLED]
    out["rate"] = base.strip(CIRCLED) or None
    if prov:
        out["provisional"] = prov.strip(CIRCLED)
    if marks:
        out["notes"] = [notes.get(m, m) for m in marks]
    return out


def convert(pdf_path: Path) -> tuple[dict, dict]:
    items: dict[str, dict] = {}
    stack: list[tuple[int, str]] = []  # (级别, 名称)；级别 = 短横线数量，四位品目为 0
    last = None      # 最近一个正在续行的对象：('name', item) / ('agr', item) / ('spec', item) / ('head', idx)
    export_mode = False
    counts = {"import_rows": 0, "export_rows": 0, "export_unmatched": 0, "pages": 0, "table_pages": 0}
    with pdfplumber.open(pdf_path) as pdf:
        counts["pages"] = len(pdf.pages)
        pages = pdf.pages
        if PAGES:
            pages = [pdf.pages[i] for i in PAGES]
        for page in pages:
            pno = page.page_number
            lines = lines_of(page)
            hdr = next((ln for ln in lines if ln[0]["text"] == "序号" and any(w["text"] == "税则号列" for w in ln)
                        and any(w["text"].startswith(("最惠国", "出口税率")) for w in ln)), None)
            if hdr is None:
                continue
            counts["table_pages"] += 1
            H = {w["text"]: w for w in hdr}
            export_mode = not any(t.startswith("最惠国") for t in H)
            # 本页脚注：行首是圈码
            notes = {}
            for ln in lines:
                t = "".join(w["text"] for w in ln)
                if t and t[0] in CIRCLED and ln[0]["x0"] < 100:
                    notes[t[0]] = t[1:].strip()
            body = [ln for ln in lines if ln[0]["top"] > hdr[0]["top"] + 3]
            if export_mode:
                for ln in body:
                    t = [w["text"] for w in ln]
                    if len(t) >= 3 and t[0].isdigit() and (re.fullmatch(r"\d{8}", t[1]) or CODE8.match(t[1]) or EXCODE.match(t[1])):
                        code = t[1].replace(".", "")
                        m = EXCODE.match(code)
                        key = m.group(1) if m else code
                        rate = t[-1]
                        rec = {"rate_raw": rate, "name": "".join(t[2:-1]), **split_rate(rate, notes)}
                        if m:
                            rec["ex"] = True
                        if key in items:
                            items[key].setdefault("export", []).append(rec)
                        else:
                            counts["export_unmatched"] += 1
                        counts["export_rows"] += 1
                continue
            x_name = H["税则号列"]["x1"] + 2
            x_mfn = next(w for t, w in H.items() if t.startswith("最惠国"))["x0"] - 2
            x_agr = next(w for t, w in H.items() if t.startswith("最惠国"))["x1"] + 6
            x_spec = next(w for t, w in H.items() if t.startswith("特惠"))["x0"]
            x_gen = next(w for t, w in H.items() if t.startswith("普通"))["x0"]
            for ln in body:
                t0 = ln[0]["text"]
                if t0 and t0[0] in CIRCLED and ln[0]["x0"] < 100:
                    continue  # 脚注
                if len(ln) == 1 and t0.isdigit() and ln[0]["top"] > 740:
                    continue  # 页码
                zone = {"seq": [], "code": [], "name": [], "mfn": [], "agr": [], "spec": [], "gen": []}
                for w in ln:
                    x = w["x0"]
                    if x < x_name:  # 序号和税则号列挨得很近，按内容区分
                        tx = w["text"]
                        zone["code" if (CODE8.match(tx) or EXCODE.match(tx) or HEAD4.match(tx)) else "seq"].append(tx)
                    elif x < x_mfn:
                        zone["name"].append(w["text"])
                    elif x < x_agr:
                        zone["mfn"].append(w["text"])
                    elif x < x_spec:
                        zone["agr"].append(w["text"])
                        zone.setdefault("agrw", []).append((pno, w["top"], w["text"]))
                    elif x < x_gen:
                        zone["spec"].append(w["text"])
                    else:
                        zone["gen"].append(w["text"])
                code = "".join(zone["code"])
                name = "".join(zone["name"])
                exm = EXCODE.match("".join(zone["seq"] + zone["code"]).split(" ")[0]) or EXCODE.match(code)
                if exm or (zone["seq"] and EXCODE.match(zone["seq"][0])):
                    raw0 = exm.group(1) if exm else EXCODE.match(zone["seq"][0]).group(1)
                    rate = "".join(zone["mfn"])
                    it = items.get(raw0)
                    rec = {"name": name, "rate_raw": rate, **split_rate(rate, notes)}
                    if it is not None:
                        it.setdefault("ex", []).append(rec)
                        last = ("exname", rec)
                    continue
                if zone["seq"] and zone["seq"][0].isdigit() and CODE8.match(code):
                    counts["import_rows"] += 1
                    c8 = code.replace(".", "")
                    level = len(name) - len(name.lstrip("-"))
                    path = [n for lv, n in stack if lv < level]
                    mfn_raw = "".join(zone["mfn"])
                    it = {"code": c8, "seq": int(zone["seq"][0]), "name": name.lstrip("-"), "level": level, "path": path,
                          "mfn_raw": mfn_raw, "mfn": split_rate(mfn_raw, notes), "agreements": [],
                          "special_raw": "", "general_raw": "".join(zone["gen"])}
                    it["general"] = split_rate(it["general_raw"], notes)
                    if c8 in items:
                        raise ValueError(f"税号重复：{c8}")
                    items[c8] = it
                    it["_agrw"] = list(zone.get("agrw", []))
                    it["special_raw"] += "".join(zone["spec"])
                    it["_notes"] = notes
                    last = ("name", it)
                    continue
                if HEAD4.match(code):
                    stack = [(0, f"{code} {name.rstrip('：:')}")]
                    last = ("head", len(stack) - 1)
                    continue
                cur = items.get(last[1]["code"]) if last and last[0] == "name" else None
                if name:
                    if name.startswith("-"):
                        level = len(name) - len(name.lstrip("-"))
                        stack = [(lv, n) for lv, n in stack if lv < level] + [(level, name.lstrip("-").rstrip("：:"))]
                        last = ("head", len(stack) - 1)
                    elif last and last[0] == "head":
                        lv, n = stack[last[1]]
                        stack[last[1]] = (lv, (n + name).rstrip("：:"))
                    elif last and last[0] == "exname":
                        last[1]["name"] += name
                    elif cur is not None:
                        cur["name"] += name
                if cur is not None:
                    if zone["agr"]:
                        cur["_agrw"] += zone.get("agrw", [])
                    if zone["spec"]:
                        cur["special_raw"] += "".join(zone["spec"])
                    if zone["mfn"] and not zone["agr"]:
                        cur["mfn_raw"] += "".join(zone["mfn"])
    for it in items.values():
        notes = it.pop("_notes", {})
        sp = it.pop("special_raw")
        m = re.match(rf"^(\d+(?:\.\d+)?[{CIRCLED}]*|[{CIRCLED}])?(.*)$", sp)
        it["special"] = {**split_rate(m.group(1) or "", notes), "parties": m.group(2)} if sp else None
        it["agreements"] = _agreements(it.pop("_agrw"))
        for a in it["agreements"]:
            a.update(split_rate(a.pop("rate_raw"), notes))
    return items, counts


def _agreements(words: list[tuple]) -> list[dict]:
    """协定税率栏：左侧是税率，右侧是协定简称（可能折成多行）。
    简称按纵坐标挂到同一行的税率上；同一行没有税率的，是上一条简称的续行。
    （长货品名称折行时，税率和简称可能被拆到不同的"行"里，所以不能按行顺序拼接。）"""
    rates = [(p, y, tx) for p, y, tx in words if RATE.match(tx)]
    names = sorted((p, y, tx) for p, y, tx in words if not RATE.match(tx))
    out = [{"rate_raw": tx, "parties": "", "_pos": (p, y)} for p, y, tx in sorted(rates)]
    for p, y, tx in names:
        same = [a for a in out if a["_pos"][0] == p and abs(a["_pos"][1] - y) <= 4]
        if same:
            same[0]["parties"] += tx
            continue
        before = [a for a in out if a["_pos"] < (p, y)]
        if before:
            before[-1]["parties"] += tx
    for a in out:
        a.pop("_pos")
    return out


def headings(items: dict) -> dict:
    """4 位品目 -> 品目标题（供品名搜索按"品目标题命中"排序）。"""
    out: dict[str, str] = {}
    for c8, it in items.items():
        p = it.get("path") or []
        m = re.match(r"^\d\d\.\d\d (.+)$", p[0]) if p else None
        if m:
            out.setdefault(c8[:4], m.group(1))
    return out


def main() -> None:
    pdf_path, out = Path(sys.argv[1]), Path(sys.argv[2])
    sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    items, counts = convert(pdf_path)
    meta = {"source": SOURCE, "source_url": SOURCE_URL, "source_page": SOURCE_PAGE, "version": VERSION, "sha256": sha, **counts, "items": len(items)}
    (out / "ch").mkdir(parents=True, exist_ok=True)
    chapters: dict[str, dict] = {}
    for c8, it in items.items():
        chapters.setdefault(c8[:2], {})[c8] = it
    for ch, d in chapters.items():
        (out / "ch" / f"{ch}.json").write_text(json.dumps({"meta": meta, "items": d}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    index = [[c8, it["name"], (it["path"][-1] if it["path"] else "")] for c8, it in items.items()]
    (out / "index.json").write_text(json.dumps({"meta": meta, "items": index, "headings": headings(items)},
                                               ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
