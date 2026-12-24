"""主程序：抓取所有数据源，写入 docs/data/ 供网页读取。单个数据源失败不影响其他数据源。"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from datetime import datetime  # noqa: E402

from common import CST, DATA_DIR, HISTORY_DIR, now_cst, now_iso, read_json, session, write_json  # noqa: E402
from sources import airports, dcsa, drewry, kpl, news, quotes, sino, sse, terminals  # noqa: E402

CONFIG = yaml.safe_load((Path(__file__).parent / "config.yaml").read_text(encoding="utf-8"))

# 各数据源最短抓取间隔（小时）。Tang 要求约 12 小时更新一次；定时任务每 4 小时尝试，未到间隔的来源跳过。
# quotes 是仓库内的报价表，不联网，每次运行都重新读取（过期/超 7 天标记随日期变化）。
# 判断是否到期时留 1 小时余量，避免定时任务晚几分钟启动就整整错过一轮。
INTERVAL = {"sse": 12, "drewry": 12, "terminals": 24, "schedule": 12, "news": 12, "sino": 24, "airports": 720, "kpl": 12, "quotes": 0}


DUE_MARGIN = 3600  # 秒

STATE_PATH = Path(__file__).resolve().parent.parent / ".state" / "checked.json"  # 不提交，由 Actions 缓存保存
SCRAPER_DIR = Path(__file__).resolve().parent


def _due(checked: dict, status: dict, name: str, force: bool) -> bool:
    if force or name not in checked or name not in status:  # 本地无数据时总是抓取
        return True
    hours = INTERVAL.get(name.split(":")[0], 1)
    try:
        last = datetime.strptime(checked[name], "%Y-%m-%d %H:%M").replace(tzinfo=CST)
    except ValueError:
        return True
    return (now_cst() - last).total_seconds() >= hours * 3600 - DUE_MARGIN


def _snap(d: dict) -> str:
    return json.dumps({k: v for k, v in d.items() if k not in ("status", "updated_at")}, sort_keys=True, ensure_ascii=False)


def main(only: set[str] | None = None) -> int:
    s = session()
    latest_path = DATA_DIR / "latest.json"
    latest = read_json(latest_path, {})
    status = latest.setdefault("status", {})
    checked = read_json(STATE_PATH, {})
    before_all = _snap(latest)
    ok_count = 0
    tried = 0

    def run(name: str, fn):
        """status[name].time = 数据最近一次发生变化的时间（无变化不改写，避免空提交）。"""
        nonlocal ok_count, tried
        if only and name not in only and name.split(":")[0] not in only:
            return
        if not _due(checked, status, name, bool(only) or FORCE):
            print(f"[SKIP] {name}（未到抓取间隔）")
            return
        tried += 1
        checked[name] = now_iso()
        prev = status.get(name, {})
        before = _snap(latest)
        try:
            fn()
            ok_count += 1
            changed = _snap(latest) != before
            if changed or not prev.get("ok"):
                status[name] = {"ok": True, "time": now_iso()}
            print(f"[OK]   {name}{'' if changed else '（无变化）'}")
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"[:300]
            if prev.get("ok") or "ok" not in prev:
                status[name] = {"ok": False, "time": now_iso(), "error": err,
                                "last_ok": prev.get("time") if prev.get("ok") else None}
            print(f"[FAIL] {name}: {e}")
            traceback.print_exc()

    # 1. 上海航交所指数
    sse_out = latest.setdefault("sse", {})
    for ix in CONFIG["sse_indices"]:
        def job(ix=ix):
            d = sse.fetch_index(s, ix["code"])
            d.update(name=ix["name"], group=ix["group"])
            sse_out[ix["code"]] = d
            hp = HISTORY_DIR / f"sse_{ix['code']}.json"
            write_json(hp, sse.merge_history(read_json(hp, {}), d))
        run(f"sse:{ix['code']}", job)

    # 2. Drewry WCI
    def job_drewry():
        d = drewry.fetch(s)
        latest["drewry"] = d
        hp = HISTORY_DIR / "drewry_wci.json"
        write_json(hp, drewry.merge_history(read_json(hp, {}), d))
    run("drewry", job_drewry)

    # 2b. SINO 各国海运/空运月度基准价（每月发布，每天最多检查一次）
    def job_sino():
        latest["sino"] = sino.fetch(s)
    run("sino", job_sino)

    # 2c. 空运目的地机场表（OurAirports，每月最多更新一次）
    def job_airports():
        known = set(read_json(SCRAPER_DIR / "data" / "country_zh.json", {}))
        city_zh = read_json(SCRAPER_DIR / "data" / "airport_city_zh.json", {}).get("cities", {})
        write_json(DATA_DIR / "airports.json", airports.fetch(s, known, city_zh))
    run("airports", job_airports)

    # 2d. PVG 空运运价表（第三方货代公开页；未获对方同意前不公开价格）
    def job_kpl():
        latest["kpl"] = kpl.summarize(kpl.fetch(s), bool(CONFIG.get("kpl_publish_prices")))
    run("kpl", job_kpl)

    # 各国常用基本港（仓库内静态对照表，不抓取）
    latest["base_ports"] = read_json(SCRAPER_DIR / "data" / "base_ports.json", {}).get("ports", {})

    # 本公司报价表（仓库内 CSV，人工录入，不联网）
    def job_quotes():
        text = (SCRAPER_DIR / "data" / "quotes" / "company.csv").read_text(encoding="utf-8")
        latest["quotes"] = quotes.parse(text, now_cst().date())
    run("quotes", job_quotes)

    # 3. 码头目录
    term_list: list = read_json(DATA_DIR / "terminals.json", [])

    def job_terms():
        nonlocal term_list
        term_list = terminals.fetch(s)
        write_json(DATA_DIR / "terminals.json", term_list)
    run("terminals", job_terms)
    tmap = terminals.lookup(term_list)

    # 4. 船期 / 靠泊（需 API Key）
    sched = latest.setdefault("schedules", {})
    for c in CONFIG["carriers"]:
        def job_c(c=c):
            res = dcsa.fetch_carrier(s, c, CONFIG["ports"], CONFIG["lanes"], tmap, CONFIG.get("port_days", 7))
            if res is None:
                sched[c["name"]] = {"configured": False}
                return
            if not res["port_calls"] and not res["routes"] and res["errors"]:
                raise RuntimeError("; ".join(res["errors"][:3]))
            sched[c["name"]] = {"configured": True, "updated": now_iso(), **res}
        run(f"schedule:{c['name']}", job_c)

    # 5. 新闻（config 中 news 为空时不抓取）
    if CONFIG.get("news"):
        def job_news():
            latest["news"] = news.fetch(s, CONFIG["news"])
        run("news", job_news)

    # 清理已从配置中移除的数据项，避免页面显示停更的旧数据
    keep_sse = {ix["code"] for ix in CONFIG["sse_indices"]}
    for code in list(latest.get("sse", {})):
        if code not in keep_sse:
            latest["sse"].pop(code)
            status.pop(f"sse:{code}", None)
    if not CONFIG.get("news"):
        latest.pop("news", None)
        status.pop("news", None)

    latest["config"] = {"ports": CONFIG["ports"], "lanes": CONFIG["lanes"], "port_days": CONFIG.get("port_days", 7),
                        "carriers": [c["name"] for c in CONFIG["carriers"]]}
    if _snap(latest) != before_all or "updated_at" not in latest:
        latest["updated_at"] = now_iso()
    write_json(latest_path, latest)
    write_json(STATE_PATH, checked)
    print(f"完成：尝试 {tried} 项，成功 {ok_count} 项")
    # 全部跳过属于正常情况；尝试了却全部失败才算任务失败
    return 0 if ok_count or not tried else 1


FORCE = False

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--force" in args:
        FORCE = True
        args.remove("--force")
    sys.exit(main(set(args) or None))
