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
from datetime import date, timedelta

import pandas as pd
import requests
from requests.adapters import HTTPAdapter

FINMIND = "https://api.finmindtrade.com/api/v4/data"
TWSE_OPEN = "https://openapi.twse.com.tw/v1"
TIMEOUT = 20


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


def twse_day_all() -> pd.DataFrame:
    """Latest day quote of every TWSE-listed stock: code, name, open, high, low, close, change, pct, volume, value."""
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
    j = _get_json(f"{TWSE_OPEN}/exchangeReport/BWIBBU_ALL")
    if not isinstance(j, list) or not j:
        raise DataError("證交所沒有回傳本益比資料")
    df = pd.DataFrame(j).rename(columns={"Code": "code", "PEratio": "pe", "DividendYield": "yield", "PBratio": "pb"})
    for c in ("pe", "yield", "pb"):
        df[c] = _num(df[c])
    return df[["code", "pe", "yield", "pb"]]


def last_quote(code: str) -> dict:
    """Latest close and change of one stock (any market) from its recent daily prices."""
    h = price_history(code, 20)
    if len(h) < 2:
        raise DataError(f"{code} 資料不足")
    c, p = h["close"].iloc[-1], h["close"].iloc[-2]
    return {"code": code, "close": c, "change": c - p, "pct": (c - p) / p * 100, "date": h["date"].iloc[-1]}
