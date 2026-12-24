"""用保存的页面样本测试解析器（不联网）。"""
import json
from pathlib import Path

from sources import dcsa, drewry, sse, terminals

FX = Path(__file__).parent / "fixtures"
FIX = FX
ROOT = Path(__file__).resolve().parent.parent


def test_sse_ccfi():
    tables = sse.parse_tables((FX / "sse_ccfi.html").read_text(encoding="utf-8"))
    period, values, prev, prev_values = sse.extract_series(tables)
    assert period == "2026-12-18" and prev == "2026-12-11"
    assert values["中国出口集装箱运价综合指数"] == 1889.10
    assert prev_values["欧洲航线 (EUROPE SERVICE)"] == 1891.75
    hist = sse.merge_history({}, {"period": period, "values": values, "prev_period": prev, "prev_values": prev_values})
    assert hist["series"]["日本航线 (JAPAN SERVICE)"] == {"2026-12-11": 1066.93, "2026-12-18": 1049.10}


def test_sse_scfi_skips_blank_rows():
    tables = sse.parse_tables((FX / "sse_scfi.html").read_text(encoding="utf-8"))
    period, values, _, _ = sse.extract_series(tables)
    assert period == "2026-12-18"
    assert values == {"综合指数 Comprehensive Index": 3812.91}


def test_drewry():
    d = drewry.parse((FX / "drewry.html").read_text(encoding="utf-8"))
    assert d["composite"] == 4609
    assert d["routes"] == {"上海 → 鹿特丹": 4869, "上海 → 热那亚": 6670, "上海 → 洛杉矶": 6316, "上海 → 纽约": 7660}
    assert d["period"].endswith("-12-17")


def test_dcsa_port_schedule():
    tmap = terminals.lookup([{"port": "CNSGH", "alt_port": "CNSHA", "code": "SECT", "name": "SHANGHAI EAST CONTAINER TERMINAL"}])
    rows = dcsa.parse_port_schedules(json.loads((FX / "port_schedules.json").read_text()), "马士基", tmap)
    assert len(rows) == 1
    r = rows[0]
    assert r["terminal"] == "沪东（外高桥四期）" and r["area"] == "外高桥"  # 上海码头显示中文名和港区
    assert r["eta"].startswith("2026-12-22T10") and r["eta_type"] == "预计"
    assert r["voyage_out"] == "452E" and r["service"] == "AE7"


def test_terminals_csv():
    csv_text = ("UNLOCODE,Alternative UNLOCODE,Terminal Code,Terminal Facility Name,Terminal Company Name,Latitude (DMS),"
                "Longitude (DMS),Latitude,Longitude,Last change,Valid from,Valid to,Terminal Website,Terminal Address,Remarks\n"
                "CNYTN,,YICT,YANTIAN INTERNATIONAL CONTAINER TERMINAL,YICT,,,22.57,114.27,,2020-01-01,,https://www.yict.com.cn,,\n"
                "CNXXX,,OLD,OLD TERMINAL,X,,,,,,2000-01-01,2010-01-01,,,\n")
    t = terminals.parse(csv_text)
    assert [x["code"] for x in t] == ["YICT"]


def test_sse_date_only_header():
    html = ('<table class="lb1"><tr><td>航线</td><td>单位</td><td>指数/运价 2026-12-18</td><td>与上期比涨跌</td></tr>'
            '<tr><td>综合指数</td><td>点</td><td>1627.42</td><td>1.12</td></tr></table>')
    period, values, _, _ = sse.extract_series(sse.parse_tables(html))
    assert period == "2026-12-18" and values == {"综合指数": 1627.42}


def test_news_eworldship():
    from sources import news
    items = news.parse((FX / "eworldship.html").read_text(encoding="utf-8"), "https://www.eworldship.com/shipping")
    assert [i["time"] for i in items] == ["2026-12-19", "2026-12-18"]
    assert items[0]["link"] == "https://www.eworldship.com/html/2026/port_1219/230010.html"
    assert items[0]["topic"] == "港口与码头" and items[1]["topic"] == "集运与船公司"


def _series(name):
    html = (FX / name).read_text(encoding="utf-8")
    return sse.extract_series(sse.parse_tables(html), sse.table_titles(html))


def test_sse_ctfi_period_from_title():
    period, values, _, _ = _series("sse_ctfi.html")
    assert period == "2026-12-18"
    assert values["综合指数"] == 8756.51
    assert values["中东湾拉斯坦努拉—中国宁波(CT1) ME Gulf Ras Tannura to China Ningbo(CT1)"] == 11542.23
    assert len(values) == 2  # rowspan 子行（WS 等）不混入


def test_sse_gcspi_monthly_period():
    period, values, _, _ = _series("sse_gcspi.html")
    assert period == "2026-11"
    assert values == {"综合准班率指数(%)": 27.27, "到离港服务准班率指数(%)": 24.42, "收发货服务准班率指数(%)": 30.12}


def test_sse_no_values_raises(monkeypatch):
    import pytest

    class R:
        text = '<table class="lb1"><tr><td>班轮公司</td><td>本期</td></tr><tr><td>本期</td><td>与上期比涨跌</td></tr></table>'
        apparent_encoding = "utf-8"
        encoding = "utf-8"

    monkeypatch.setattr(sse, "get", lambda s, url: R())
    with pytest.raises(sse.NoValues):
        sse.fetch_index(None, "gcspi_ca")


def test_drewry_no_date_raises():
    import pytest
    html = (FX / "drewry.html").read_text(encoding="utf-8").replace(" - 17 Dec", "")
    with pytest.raises(ValueError):
        drewry.parse(html)


def test_sino_latest():
    from sources import sino
    d = sino.parse(json.loads((FX / "sino_latest.json").read_text(encoding="utf-8")))
    assert d["month"] == "2026-12" and d["attribution"] == "SINO Shipping Lane Tracker, 2026-12"
    by = {r["slug"]: r for r in d["rows"]}
    assert "china" not in by  # 起运地本身不列为目的地
    de = by["germany"]
    assert de["name"] == "德国" and de["sea_20gp"] == [2250, 2750] and de["sea_40gp"] == [3555, 4345]
    assert de["transit_sea"] == [25, 33] and de["provenance_cn"] == "实测"
    assert de["air_perkg"] == 7.1 and de["transit_air"] == [5, 6] and de["provenance_air_cn"] == "实测"
    af = by["afghanistan"]
    assert af["provenance_cn"] == "推算" and af["air_perkg"] is None and af["provenance_air_cn"] == "未知"


def test_shanghai_terminal_alias():
    t = terminals.lookup([
        {"port": "CNSGH", "alt_port": "CNSHG", "code": "SGICT", "name": "SHANGHAI GUANDONG INTERNATIONAL CONTAINER TERMINAL"},
        {"port": "CNSGH", "alt_port": "", "code": "WAIG", "name": "SIPG ZHENDONG CONTAINER TERMINAL"},
    ])
    assert (t["CNSHA:SGICT"]["name_cn"], t["CNSHA:SGICT"]["area"]) == ("冠东（洋山三期）", "洋山")
    assert t["CNSHA:WAIG"]["area"] == "外高桥"
    assert t["CNSHG:WAIG"]["name_cn"].startswith("振东")


def test_sino_schema_errors():
    import pytest
    from sources import sino
    good = json.loads((FX / "sino_latest.json").read_text(encoding="utf-8"))
    bad = dict(good, license="")
    with pytest.raises(ValueError):
        sino.parse(bad)
    bad2 = json.loads(json.dumps(good))
    del bad2["countries"][0]["rates"]["sea_20gp_usd"]
    with pytest.raises(ValueError):
        sino.parse(bad2)


def test_dcsa_p2p_transshipment_ports():
    payload = [{"transitTime": 30, "legs": [
        {"transport": {"modeOfTransport": "VESSEL", "vessel": {"name": "A"}},
         "departure": {"location": {"UNLocationCode": "CNSHA"}, "dateTime": "2026-12-22T00:00:00Z"},
         "arrival": {"location": {"UNLocationCode": "SGSIN"}, "dateTime": "2026-12-28T00:00:00Z"}},
        {"transport": {"modeOfTransport": "VESSEL", "vessel": {"name": "B"}},
         "departure": {"location": {"UNLocationCode": "SGSIN"}, "dateTime": "2026-12-30T00:00:00Z"},
         "arrival": {"location": {"UNLocationCode": "NLRTM"}, "dateTime": "2027-01-21T00:00:00Z"}}]}]
    r = dcsa.parse_p2p(payload, "马士基", "CNSHA", "NLRTM")[0]
    assert r["transshipments"] == 1 and r["via"] == ["SGSIN"] and r["vessels"] == ["A", "B"]


def test_airports_ourairports():
    import pytest
    import json as _json
    from sources import airports
    known = set(_json.loads((ROOT / "scraper/data/country_zh.json").read_text(encoding="utf-8")))
    a = (FIX / "ourairports_airports.csv").read_text(encoding="utf-8")
    c = (FIX / "ourairports_countries.csv").read_text(encoding="utf-8")
    with pytest.raises(ValueError):  # 数量异常时报错，不覆盖旧数据
        airports.parse(a, c, known, {})
    rows = airports.parse(a, c, known, {"FRA": "法兰克福"}, min_count=1)
    codes = {r["iata"]: r for r in rows}
    assert "PVG" not in codes  # 起运地在中国，目的地不含中国机场
    assert codes["FRA"]["city_zh"] == "法兰克福" and codes["FRA"]["country"] == "germany"
    assert codes["ABJ"]["country"] == "ivory-coast"  # 手工对照的国家名
    assert codes["LAX"]["country"] == "united-states"
    assert all(r["iata"].isalpha() and len(r["iata"]) == 3 for r in rows)
    assert rows[0]["city_zh"]  # 有中文名的排在前面


def test_base_ports_table():
    import json as _json
    import re as _re
    sino_countries = set(_json.loads((ROOT / "scraper/data/country_zh.json").read_text(encoding="utf-8")))
    ports = _json.loads((ROOT / "scraper/data/base_ports.json").read_text(encoding="utf-8"))["ports"]
    assert len(ports) > 100
    seen = set()
    for slug, lst in ports.items():
        assert slug in sino_countries, slug  # 每个港口的国家都要在 SINO 国家列表里
        assert slug != "china"
        assert lst
        prefixes = {p["locode"][:2] for p in lst}
        assert len(prefixes) == 1, (slug, prefixes)  # 同一国家的港口国家代码一致
        for p in lst:
            assert _re.fullmatch(r"[A-Z]{2}[A-Z2-9]{3}", p["locode"]), p
            assert p["name"]
            assert p["locode"] not in seen, p
            seen.add(p["locode"])


def test_kpl_parse_pages_and_dates():
    from datetime import date
    from sources import kpl
    today = date(2026, 12, 24)
    rows, has_next, form = kpl.parse_page((FX / "kpl_page1.html").read_text(encoding="utf-8"), today)
    assert has_next and form["__VIEWSTATE"] == "VS1"
    assert len(rows) == 3
    sin = rows[0]
    assert (sin["pol"], sin["pod"], sin["airline"], sin["direct"]) == ("PVG", "SIN", "CK/MU", True)
    assert sin["rates"]["45"] == 1.11 and sin["rates"]["2000"] == 2.22
    assert sin["effective"] == "2026-12-26"
    assert rows[1]["rates"]["45"] is None and rows[1]["effective"] == "未注明"  # “/” 与无日期
    assert rows[2]["effective"] == "2027-01-03"  # 12 月看到 1/3 → 明年
    rows2, has_next2, _ = kpl.parse_page((FX / "kpl_page2.html").read_text(encoding="utf-8"), today)
    assert not has_next2 and rows2[0]["via"] == ["ICN"] and not rows2[0]["direct"]
    assert kpl.effective_date("12/26 起", date(2027, 1, 5)) == "2026-12-26"


def test_kpl_layout_change_and_private_summary():
    import pytest
    from datetime import date
    from sources import kpl
    html = (FX / "kpl_page1.html").read_text(encoding="utf-8").replace("航空公司 AIRLINE", "承运人")
    with pytest.raises(kpl.LayoutChanged):
        kpl.parse_page(html, date(2026, 12, 24))
    rows, _, _ = kpl.parse_page((FX / "kpl_page1.html").read_text(encoding="utf-8"), date(2026, 12, 24))
    d = {"url": kpl.URL, "pages": 1, "truncated": False, "currency": "未注明", "fetched": "x", "rows": rows}
    s = kpl.summarize(d, publish_prices=False)
    assert s["by_pod"]["SIN"]["count"] == 2 and s["total"] == 3
    assert "rows" not in s["by_pod"]["SIN"]
    assert "1.11" not in json.dumps(s) and "示例条款" not in json.dumps(s, ensure_ascii=False)  # 不含价格和备注
    assert "rows" in kpl.summarize(d, publish_prices=True)["by_pod"]["SIN"]


def test_kpl_fetch_follows_postback(monkeypatch):
    from sources import kpl
    pages = [(FX / "kpl_page1.html").read_text(encoding="utf-8"), (FX / "kpl_page2.html").read_text(encoding="utf-8")]
    sent = []

    class R:
        def __init__(self, t): self.text, self.apparent_encoding = t, "utf-8"
        def raise_for_status(self): pass

    monkeypatch.setattr(kpl, "get", lambda s, url: R(pages[0]))
    monkeypatch.setattr(kpl, "post", lambda s, url, data, headers: (sent.append(data), R(pages[1]))[1])
    monkeypatch.setattr(kpl, "PAGE_DELAY", 0)
    d = kpl.fetch(None)
    assert d["pages"] == 2 and len(d["rows"]) == 4 and not d["truncated"]
    assert sent[0]["__EVENTARGUMENT"] == "Page$Next" and sent[0]["__VIEWSTATE"] == "VS1"


# 本公司报价表：以下全部是虚构的示例数据，非真实报价
QUOTE_HEAD = "起运港,目的港,箱型,价格,币种,船公司,有效期起,有效期止,录入日期,录入人,编号,已删除\n"


def test_quotes_parse_flags_and_skips():
    from datetime import date

    from sources import quotes
    text = "\ufeff" + QUOTE_HEAD + (
        "CNSHA,DEHAM,40HQ,\"1,234\",usd,示例船司A,2026-12-20,2027-01-05,2026-12-22,ZS,A1B2,\n"
        "cnsha,nlrtm,20gp,999,USD,,2026-12-01,2026-12-15,2026-12-01,LS,,\n"   # 已过期
        "CNSHA,DEHAM,20GP,500,USD,示例船司B,2026-12-10,2027-01-31,2026-12-10,WW,,\n"  # 录入超过 7 天
        "\n"
        "CNSHA,HAMBURG,20GP,1,USD,X,2026-12-01,2026-12-31,2026-12-01,ZS,,\n"
        "CNSHA,DEHAM,20GP,abc,USD,X,2026-12-01,2026-12-31,2026-12-01,ZS,,\n"
        "CNSHA,DEHAM,20GP,10,USD,X,2026/12/01,2026-12-31,2026-12-01,ZS,,\n"
        "CNSHA,DEHAM,20GP,10,USD,X,2026-12-31,2026-12-01,2026-12-01,ZS,,\n"
        "CNSHA,DEHAM,20GP,10,USD,X,2026-12-01,2026-12-31,2026-12-01,13800138000,,\n"
        "CNSHA,DEHAM,20GP,10,USD\n"
        "CNSHA,DEHAM,20GP,10,USD,=HYPERLINK(1),2026-12-01,2026-12-31,2026-12-01,ZS,,\n"
        "CNSHA,DEHAM,20GP,10,USD,X,2026-12-01,2026-12-31,2026-12-01,ZS,ab,\n"
        "CNSHA,DEHAM,20GP,10,USD,X,2026-12-01,2026-12-31,2026-12-01,ZS,DEL1,是\n"
    )
    d = quotes.parse(text, date(2026, 12, 24))
    assert [(r["pod"], r["container"], r["price"], r["expired"], r["stale"]) for r in d["rows"]] == [
        ("DEHAM", "20GP", 500.0, False, True),
        ("DEHAM", "40HQ", 1234.0, False, False),
        ("NLRTM", "20GP", 999.0, True, True),
    ]
    assert d["rows"][1]["currency"] == "USD" and d["latest_entry"] == "2026-12-22"
    reasons = {s["line"]: s["reason"] for s in d["skipped"]}
    assert sorted(reasons) == [6, 7, 8, 9, 10, 11, 12, 13]
    assert "UN/LOCODE" in reasons[6] and reasons[7] == "价格须为数字"
    assert "有效期起须为 YYYY-MM-DD" in reasons[8] and "晚于" in reasons[9]
    assert "手机号" in reasons[10] and "应有 12 列" in reasons[11]
    assert "= + - @" in reasons[12] and "编号" in reasons[13]
    assert d["deleted"] == 1
    assert d["rows"][1]["id"] == "A1B2" and d["rows"][0]["id"] == "L4"
    assert d["source"].startswith("本公司报价")


def test_quotes_bad_header_and_repo_sheet():
    from datetime import date

    import pytest

    from sources import quotes
    with pytest.raises(ValueError, match="表头应为"):
        quotes.parse("起运港,目的港\n", date(2026, 12, 24))
    with pytest.raises(ValueError, match="为空"):
        quotes.parse("", date(2026, 12, 24))
    # 仓库里的报价表必须能通过校验，且没有格式错误的行
    d = quotes.parse((ROOT / "scraper" / "data" / "quotes" / "company.csv").read_text(encoding="utf-8"), date(2026, 12, 24))
    assert d["skipped"] == []


def test_hs_tariff_data_matches_source_counts():
    """税率数据：条目数与原件一致（进口 8972 个税目），每章文件带出处信息。"""
    idx = json.loads((ROOT / "docs" / "data" / "hs" / "index.json").read_text(encoding="utf-8"))
    meta = idx["meta"]
    assert meta["sha256"] == "76af4db0b3af966ef4f95f4ffc6b4b2e34f1a95ef47f68e7299670a18b337d57"
    assert meta["import_rows"] == meta["items"] == len(idx["items"]) == 8972
    assert meta["export_rows"] == 102 and meta["export_unmatched"] == 0
    assert "2025年第12号" in meta["source"] and meta["version"] == "2026-01-01"
    ch = json.loads((ROOT / "docs" / "data" / "hs" / "ch" / "39.json").read_text(encoding="utf-8"))
    it = ch["items"]["39269090"]
    assert ch["meta"]["sha256"] == meta["sha256"]
    assert it["mfn"] == {"rate": "10"} and it["general"] == {"rate": "80"}
    assert [a["rate"] for a in it["agreements"]] == ["0", "5", "6.5", "6.9", "7", "8", "9.2"]
    total = sum(len(json.loads(f.read_text(encoding="utf-8"))["items"]) for f in (ROOT / "docs" / "data" / "hs" / "ch").glob("*.json"))
    assert total == 8972
