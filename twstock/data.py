"""Data loading for TWstock-py.

Sources (the same open data the original TWstock site reads):
  - TWSE open API (openapi.twse.com.tw): every listed stock's day quote, PE / PB / yield.
  - FinMind (api.finmindtrade.com): daily prices of any stock or index, stock list with industry,
    institutional investors. Works without a token (rate limited); set FINMIND_TOKEN for more requests.

Every function returns a pandas DataFrame or raises DataError with the reason the data could not be read.
Nothing here imports Streamlit, so the module also runs in Colab or a plain .py script.
"""
from __future__ import annotations

import os
import ssl
import sys
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests
from requests.adapters import HTTPAdapter

FINMIND = "https://api.finmindtrade.com/api/v4/data"
TWSE_OPEN = "https://openapi.twse.com.tw/v1"
TWSE_RWD = "https://www.twse.com.tw/rwd/zh/afterTrading"
TIMEOUT = 20
IN_BROWSER = sys.platform == "emscripten"   # running in the browser (Pyodide): requests go through fetch


class DataError(Exception):
    """Raised when data cannot be read; the message says why."""


class _TWSEAdapter(HTTPAdapter):
    """TWSE's certificate lacks a key identifier that Python 3.13's strict mode wants.
    Certificates are still verified; only the strict-X509 flag is cleared."""

    def init_poolmanager(self, *args, **kwargs):
        ctx = ssl.create_default_context()
        ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
        kwargs["ssl_context"] = ctx
        return super().init_poolmanager(*args, **kwargs)


if IN_BROWSER:   # the browser sets its own headers and TLS; openapi.twse.com.tw sends no CORS header there
    _session = requests
else:
    _session = requests.Session()
    _session.headers["User-Agent"] = "Mozilla/5.0 (compatible; TWstock-py)"
    _session.mount("https://", _TWSEAdapter())


def _get_json(url: str, params: dict | None = None):
    try:
        r = _session.get(url, params=params, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise DataError(f"連線失敗（{type(e).__name__}）") from e
    if r.status_code != 200:
        raise DataError(f"伺服器回應 HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError as e:
        raise DataError("回應不是 JSON") from e


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.replace("+", "").str.strip(), errors="coerce")


# ---------------------------------------------------------------- FinMind
def finmind(dataset: str, data_id: str | None = None, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    params = {"dataset": dataset}
    if data_id:
        params["data_id"] = data_id
    if start:
        params["start_date"] = start
    if end:
        params["end_date"] = end
    token = os.environ.get("FINMIND_TOKEN")
    if token:
        params["token"] = token
    j = _get_json(FINMIND, params)
    if isinstance(j, dict) and j.get("status") not in (None, 200):
        raise DataError(f"FinMind：{j.get('msg', j.get('status'))}")
    rows = j.get("data", []) if isinstance(j, dict) else []
    return pd.DataFrame(rows)


def days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def price_history(code: str, days: int = 365) -> pd.DataFrame:
    """Daily OHLCV of a stock, ETF or index (TAIEX, TPEx), oldest first.
    Columns: date, open, high, low, close, volume."""
    df = finmind("TaiwanStockPrice", code, days_ago(days))
    if df.empty:
        raise DataError(f"{code} 沒有資料")
    df = df.rename(columns={"max": "high", "min": "low", "Trading_Volume": "volume"})
    df["date"] = pd.to_datetime(df["date"])
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[df["close"] > 0]   # FinMind writes 0 on days with no trade
    return df[["date", "open", "high", "low", "close", "volume"]].sort_values("date").reset_index(drop=True)


def stock_list() -> pd.DataFrame:
    """Every listed / OTC / emerging stock: code, name, industry, market."""
    df = finmind("TaiwanStockInfo")
    if df.empty:
        raise DataError("股票清單沒有資料")
    df = df.rename(columns={"stock_id": "code", "stock_name": "name", "industry_category": "industry", "type": "market"})
    df = df.drop_duplicates("code")
    return df[["code", "name", "industry", "market"]].reset_index(drop=True)


def institutional(code: str, days: int = 30) -> pd.DataFrame:
    """三大法人 net buy/sell (shares) of one stock per day: date, 外資, 投信, 自營商."""
    df = finmind("TaiwanStockInstitutionalInvestorsBuySell", code, days_ago(days))
    if df.empty:
        raise DataError(f"{code} 沒有法人資料")
    return _pivot_institutional(df)


def market_institutional(days: int = 30) -> pd.DataFrame:
    """三大法人 net buy/sell (TWD) of the whole market per day."""
    df = finmind("TaiwanStockTotalInstitutionalInvestors", None, days_ago(days))
    if df.empty:
        raise DataError("沒有法人資料")
    return _pivot_institutional(df)


def _pivot_institutional(df: pd.DataFrame) -> pd.DataFrame:
    group = {
        "Foreign_Investor": "外資", "Foreign_Dealer_Self": "外資",
        "Investment_Trust": "投信",
        "Dealer_self": "自營商", "Dealer_Hedging": "自營商", "Dealer": "自營商",
    }
    df = df[df["name"].isin(group)].copy()
    df["who"] = df["name"].map(group)
    df["net"] = pd.to_numeric(df["buy"], errors="coerce") - pd.to_numeric(df["sell"], errors="coerce")
    out = df.pivot_table(index="date", columns="who", values="net", aggfunc="sum").reset_index()
    out["date"] = pd.to_datetime(out["date"])
    for c in ("外資", "投信", "自營商"):
        if c not in out:
            out[c] = 0.0
    out["合計"] = out[["外資", "投信", "自營商"]].sum(axis=1)
    return out[["date", "外資", "投信", "自營商", "合計"]].sort_values("date").reset_index(drop=True)


# ---------------------------------------------------------------- TWSE open API
def roc_date(v) -> str:
    """'1151211' (民國 115 年) -> '2026-12-11'."""
    s = "".join(ch for ch in str(v) if ch.isdigit())
    if len(s) == 7:
        return f"{int(s[:3]) + 1911}-{s[3:5]}-{s[5:]}"
    return str(v)


def _recent_trading_days(n: int = 7):
    """Dates to try for the exchange's daily reports, newest first (today's appears after about 14:30 Taipei time)."""
    now = datetime.now(timezone(timedelta(hours=8)))
    d = now.date() if now.hour * 60 + now.minute >= 14 * 60 + 30 else now.date() - timedelta(days=1)
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out


def _twse_report(name: str, extra: dict, pick):
    """Read a www.twse.com.tw daily report, going back day by day until one has data. `pick(json)` returns (fields, rows) or None."""
    last = "沒有資料"
    for d in _recent_trading_days():
        try:
            j = _get_json(f"{TWSE_RWD}/{name}", {"date": d.strftime("%Y%m%d"), "response": "json", **extra})
        except DataError as e:
            last = str(e)
            continue
        got = pick(j) if isinstance(j, dict) and j.get("stat") == "OK" else None
        if got:
            return d.isoformat(), *got
    raise DataError(f"證交所{last}")


def twse_day_all() -> pd.DataFrame:
    """Latest day quote of every TWSE-listed stock: code, name, open, high, low, close, change, pct, volume, value, date."""
    def pick(j):
        for t in j.get("tables", []):
            f = t.get("fields") or []
            if "證券代號" in f and "收盤價" in f and len(t.get("data") or []) > 100:
                return f, t["data"]
        return None

    try:
        day, fields, rows = _twse_report("MI_INDEX", {"type": "ALLBUT0999"}, pick)
    except DataError:
        if IN_BROWSER:
            raise
        return _twse_day_all_open()
    df = pd.DataFrame(rows, columns=fields)
    col = lambda k: next(c for c in fields if k in c)   # noqa: E731
    sign = df[col("漲跌(+/-)")].astype(str).str.contains("-|green", regex=True).map({True: -1, False: 1})
    out = pd.DataFrame({
        "code": df[col("證券代號")].str.strip(), "name": df[col("證券名稱")].str.strip(),
        "open": _num(df[col("開盤價")]), "high": _num(df[col("最高價")]), "low": _num(df[col("最低價")]),
        "close": _num(df[col("收盤價")]), "change": _num(df[col("漲跌價差")]).abs() * sign,
        "volume": _num(df[col("成交股數")]), "value": _num(df[col("成交金額")]), "date": day,
    })
    prev = out["close"] - out["change"]
    out["pct"] = (out["change"] / prev * 100).where(prev > 0)
    return out[["code", "name", "open", "high", "low", "close", "change", "pct", "volume", "value", "date"]]


def _twse_day_all_open() -> pd.DataFrame:
    j = _get_json(f"{TWSE_OPEN}/exchangeReport/STOCK_DAY_ALL")
    if not isinstance(j, list) or not j:
        raise DataError("證交所沒有回傳資料")
    df = pd.DataFrame(j).rename(columns={
        "Code": "code", "Name": "name", "OpeningPrice": "open", "HighestPrice": "high", "LowestPrice": "low",
        "ClosingPrice": "close", "Change": "change", "TradeVolume": "volume", "TradeValue": "value", "Date": "date",
    })
    for c in ("open", "high", "low", "close", "change", "volume", "value"):
        df[c] = _num(df[c])
    prev = df["close"] - df["change"]
    df["pct"] = (df["change"] / prev * 100).where(prev > 0)
    df["date"] = df["date"].map(roc_date)
    return df[["code", "name", "open", "high", "low", "close", "change", "pct", "volume", "value", "date"]]


def twse_valuation() -> pd.DataFrame:
    """PE, dividend yield and PB of every TWSE-listed stock: code, pe, yield, pb."""
    def pick(j):
        return (j.get("fields"), j.get("data")) if j.get("fields") and j.get("data") else None

    _, fields, rows = _twse_report("BWIBBU_d", {"selectType": "ALL"}, pick)
    df = pd.DataFrame(rows, columns=fields)
    col = lambda k: next(c for c in fields if k in c)   # noqa: E731
    return pd.DataFrame({"code": df[col("代號")].astype(str).str.strip(), "pe": _num(df[col("本益比")]),
                         "yield": _num(df[col("殖利率")]), "pb": _num(df[col("淨值比")])})


def last_quote(code: str) -> dict:
    """Latest close and change of one stock (any market) from its recent daily prices."""
    h = price_history(code, 20)
    if len(h) < 2:
        raise DataError(f"{code} 資料不足")
    c, p = h["close"].iloc[-1], h["close"].iloc[-2]
    return {"code": code, "close": c, "change": c - p, "pct": (c - p) / p * 100, "date": h["date"].iloc[-1]}
