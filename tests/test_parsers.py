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
