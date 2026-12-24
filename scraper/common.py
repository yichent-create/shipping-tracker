"""Shared helpers: HTTP session with retries, JSON IO, time helpers."""
from __future__ import annotations

import json
import os
import re
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from datetime import datetime, timedelta, timezone
from pathlib import Path

import ssl

import requests
from requests.adapters import HTTPAdapter

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "docs" / "data"
HISTORY_DIR = DATA_DIR / "history"

CST = timezone(timedelta(hours=8))  # 北京时间

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def now_cst() -> datetime:
    return datetime.now(CST)


def now_iso() -> str:
    return now_cst().strftime("%Y-%m-%d %H:%M")


class _LegacyDHAdapter(HTTPAdapter):
    """部分国内网站 TLS 使用较短的 DH 密钥，OpenSSL 3 默认拒绝。
    仅对这些站点降低安全级别 (SECLEVEL=1)，证书校验保持开启。"""

    def init_poolmanager(self, *a, **kw):
        ctx = ssl.create_default_context()
        ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
        kw["ssl_context"] = ctx
        return super().init_poolmanager(*a, **kw)


LEGACY_TLS_HOSTS = ["https://www.eworldship.com"]


def session() -> requests.Session:
    s = requests.Session()
    for h in LEGACY_TLS_HOSTS:
        s.mount(h, _LegacyDHAdapter())
    s.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
    return s


_ROBOTS: dict[str, RobotFileParser | None] = {}


def robots_allowed(s: requests.Session, url: str) -> bool:
    """遵守目标网站 robots.txt；robots.txt 无法获取时视为允许。"""
    parts = urlsplit(url)
    host = f"{parts.scheme}://{parts.netloc}"
    if host not in _ROBOTS:
        rp = None
        try:
            r = s.get(host + "/robots.txt", timeout=15)
            if r.status_code == 200 and "html" not in r.headers.get("Content-Type", ""):
                rp = RobotFileParser()
                rp.parse(r.text.splitlines())
        except requests.RequestException:
            rp = None
        _ROBOTS[host] = rp
    rp = _ROBOTS[host]
    return True if rp is None else rp.can_fetch(UA, url)


class RobotsDisallowed(Exception):
    pass


def get(s: requests.Session, url: str, *, retries: int = 3, timeout: int = 40, **kw) -> requests.Response:
    return _request(s, "GET", url, retries=retries, timeout=timeout, **kw)


def post(s: requests.Session, url: str, *, retries: int = 3, timeout: int = 40, **kw) -> requests.Response:
    """POST（例如 ASP.NET 翻页回发），与 get 一样做 robots 检查、超时和重试。"""
    return _request(s, "POST", url, retries=retries, timeout=timeout, **kw)


def _request(s: requests.Session, method: str, url: str, *, retries: int, timeout: int, **kw) -> requests.Response:
    if not robots_allowed(s, url):
        raise RobotsDisallowed(f"robots.txt 不允许抓取 {url}")
    last: Exception | None = None
    for i in range(retries):
        try:
            r = s.request(method, url, timeout=timeout, **kw)
            if r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            return r
        except RobotsDisallowed:
            raise
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    assert last is not None
    raise last


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def to_float(text: str | None):
    if text is None:
        return None
    t = text.replace(",", "").replace("%", "").strip()
    if not re.fullmatch(r"[-+]?\d+(\.\d+)?", t):
        return None
    return float(t)


def env(name: str) -> str | None:
    v = os.environ.get(name, "").strip()
    return v or None
