"""船公司船期：DCSA Commercial Schedules v1 标准接口（马士基、赫伯罗特、MSC 等均已支持）。

- port-schedules : 某港口某天的挂靠船舶、航次、靠泊码头 (facilitySMDGCode)、预计/实际到离港时间
- point-to-point-routes : 起运港 → 目的港的航线、中转、航程天数

各船公司需在其开发者平台免费注册获取 API Key，填入 GitHub Secrets 后自动启用。
"""
from __future__ import annotations

from datetime import timedelta

from common import env, now_cst

EVENT_CN = {"ARRI": "到港", "DEPA": "离港"}
CLASS_CN = {"PLN": "计划", "EST": "预计", "ACT": "实际"}


def _ts_map(timestamps) -> dict:
    """{ 'ARRI': {'PLN': '...', 'EST': '...'}, 'DEPA': {...} }"""
    out: dict = {}
    for t in timestamps or []:
        ev = t.get("eventTypeCode")
        cl = t.get("eventClassifierCode")
        dt = t.get("eventDateTime")
        if ev and cl and dt:
            out.setdefault(ev, {})[cl] = dt
    return out


def _best(m: dict, ev: str) -> tuple[str | None, str | None]:
    d = m.get(ev, {})
    for cl in ("ACT", "EST", "PLN"):
        if d.get(cl):
            return d[cl], cl
    return None, None


def parse_port_schedules(payload, carrier: str, terminals: dict) -> list[dict]:
    rows = []
    items = payload if isinstance(payload, list) else [payload]
    for ps in items:
        loc = ps.get("location") or {}
        port = loc.get("UNLocationCode") or ""
        for vs in ps.get("vesselSchedules") or []:
            calls = vs.get("transportCalls") or [vs]  # 兼容两种结构
            for tc in calls:
                tloc = tc.get("location") or loc
                fac = tloc.get("facilitySMDGCode") or loc.get("facilitySMDGCode")
                term = terminals.get(f"{port}:{fac}") if fac else None
                ts = _ts_map(tc.get("timestamps"))
                eta, eta_c = _best(ts, "ARRI")
                etd, etd_c = _best(ts, "DEPA")
                rows.append({
                    "carrier": carrier,
                    "port": port,
                    "port_name": loc.get("locationName") or tloc.get("locationName"),
                    "terminal_code": fac,
                    "terminal": (term or {}).get("name_cn") or (term or {}).get("name") or tloc.get("locationName") or fac,
                    "area": (term or {}).get("area", ""),
                    "vessel": vs.get("vesselName"),
                    "imo": vs.get("vesselIMONumber"),
                    "voyage_in": tc.get("carrierImportVoyageNumber"),
                    "voyage_out": tc.get("carrierExportVoyageNumber"),
                    "service": tc.get("carrierServiceCode") or vs.get("carrierServiceCode"),
                    "eta": eta, "eta_type": CLASS_CN.get(eta_c or "", ""),
                    "etd": etd, "etd_type": CLASS_CN.get(etd_c or "", ""),
                })
    return rows


def parse_p2p(payload, carrier: str, pol: str, pod: str) -> list[dict]:
    out = []
    for route in payload if isinstance(payload, list) else []:
        legs = route.get("legs") or []
        if not legs:
            continue
        first, last = legs[0], legs[-1]
        vessels = []
        for lg in legs:
            tr = lg.get("transport") or {}
            v = (tr.get("vessel") or {}).get("name") or tr.get("vesselName")
            if v:
                vessels.append(v)
        svc = None
        for lg in legs:
            tr = lg.get("transport") or {}
            sp = tr.get("servicePartners") or []
            if sp and not svc:
                svc = sp[0].get("carrierServiceName") or sp[0].get("carrierServiceCode")
        # 中转港：各段船舶运输之间的衔接港（上一段到达地）
        vessel_legs = [l for l in legs if (l.get("transport") or {}).get("modeOfTransport") == "VESSEL"]
        via = []
        for l in vessel_legs[:-1]:
            loc = ((l.get("arrival") or {}).get("location") or {})
            name = loc.get("UNLocationCode") or loc.get("locationName")
            if name:
                via.append(name)
        dep = (first.get("departure") or {})
        arr = (last.get("arrival") or {})
        out.append({
            "carrier": carrier,
            "pol": pol, "pod": pod,
            "departure": dep.get("dateTime"),
            "arrival": arr.get("dateTime"),
            "transit_days": route.get("transitTime"),  # DCSA CS v1: transitTime 单位为天
            "transshipments": max(0, len(vessel_legs) - 1),
            "via": via,
            "vessels": vessels,
            "service": svc,
            "cutoffs": {c.get("cutOffDateTimeCode"): c.get("cutOffDateTime") for c in route.get("cutOffTimes") or []},
        })
    return out


def fetch_carrier(s, cfg: dict, ports: list[str], lanes: list[list[str]], terminals: dict, days: int = 14):
    key = env(cfg["secret_env"])
    if not key:
        return None  # 未配置
    headers = {cfg.get("auth_header", "Consumer-Key"): key, "Accept": "application/json", "API-Version": "1"}
    base = cfg["base_url"].rstrip("/")
    today = now_cst().date()
    port_rows, p2p_rows, errors = [], [], []

    for port in ports:
        for i in range(0, days, 1):
            d = (today + timedelta(days=i)).isoformat()
            try:
                r = s.get(f"{base}/port-schedules", params={"UNLocationCode": port, "date": d}, headers=headers, timeout=40)
                if r.status_code == 404:
                    continue
                r.raise_for_status()
                port_rows += parse_port_schedules(r.json(), cfg["name"], terminals)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{port} {d}: {e}")
                break

    for pol, pod in lanes:
        try:
            r = s.get(f"{base}/point-to-point-routes", headers=headers, timeout=60, params={
                "placeOfReceipt": pol, "placeOfDelivery": pod,
                "departureStartDate": today.isoformat(),
                "departureEndDate": (today + timedelta(days=28)).isoformat(),
            })
            r.raise_for_status()
            p2p_rows += parse_p2p(r.json(), cfg["name"], pol, pod)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{pol}->{pod}: {e}")

    # 去重
    seen, uniq = set(), []
    for r in port_rows:
        k = (r["port"], r["vessel"], r["voyage_out"], r["terminal_code"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    uniq.sort(key=lambda r: (r["port"], r["eta"] or ""))
    p2p_rows.sort(key=lambda r: (r["pol"], r["pod"], r["departure"] or ""))
    return {"port_calls": uniq, "routes": p2p_rows, "errors": errors}
