"""Data loading for TWstock-py.

Sources, all public and readable from a browser page:
  - TWSE daily reports (www.twse.com.tw/rwd): day quotes, PE / PB / yield, institutional investors, margin,
    ex-dividend, attention / disposition stocks, holidays, sector indices, market turnover.
  - FinMind (api.finmindtrade.com): daily prices of any stock or index, futures and options, stock list with
    industry, monthly revenue, financial statements, dividends, PER history, shareholding.
    Works without a token (rate limited); set FINMIND_TOKEN for more requests.
  - This repo's own data branches, written by the Python jobs in tools/: OTC list, warrants, ETF NAV,
    TDCC shareholding, investor conferences, buybacks, announcements.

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
TWSE_WWW = "https://www.twse.com.tw/rwd/zh"
RAW = "https://raw.githubusercontent.com/SI70531/TWstock-py"   # files published by this repo's GitHub Actions jobs (tools/)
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


def _twse_report(name: str, extra: dict, pick, days=None, date_key: str = "date"):
    """Read a www.twse.com.tw daily report, going back day by day until one has data. `pick(json)` returns (fields, rows) or None.
    `name` is a path under rwd/zh (a bare name means afterTrading/<name>)."""
    last = "沒有資料"
    path = name if "/" in name else f"afterTrading/{name}"
    for d in days or _recent_trading_days():
        try:
            j = _get_json(f"{TWSE_WWW}/{path}", {date_key: d.strftime("%Y%m%d"), "response": "json", **extra})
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


# ================================================================ more TWSE daily reports
def trading_days_back(n: int):
    return _recent_trading_days(n)


def _ix(fields, *subs):
    for i, f in enumerate(fields):
        if all(x in f for x in subs):
            return i
    return -1


def inst_by_stock(day=None) -> tuple[str, pd.DataFrame]:
    """三大法人買賣超 of every listed stock on one day (TWSE T86), in lots (張): code, name, 外資, 投信, 自營商, 合計."""
    def pick(j):
        return (j.get("fields"), j.get("data")) if j.get("data") else None

    d, fields, rows = _twse_report("fund/T86", {"selectType": "ALLBUT0999"}, pick, [day] if day else None)
    iF = _ix(fields, "外陸資買賣超股數", "不含")
    iF = iF if iF >= 0 else _ix(fields, "外資", "買賣超")
    iT, iD, iA = _ix(fields, "投信買賣超"), _ix(fields, "自營商買賣超股數"), _ix(fields, "三大法人買賣超")
    df = pd.DataFrame(rows)
    out = pd.DataFrame({"code": df[0].astype(str).str.strip(), "name": df[1].astype(str).str.strip(),
                        "外資": _num(df[iF]) / 1000, "投信": _num(df[iT]) / 1000,
                        "自營商": _num(df[iD]) / 1000 if iD >= 0 else float("nan"), "合計": _num(df[iA]) / 1000})
    return d, out


def inst_streak(days: int = 10) -> pd.DataFrame:
    """Each listed stock's 外資 / 投信 net lots over the last `days` trading days (one T86 read per day).
    Columns: code, name, then f_<yyyy-mm-dd>, t_<yyyy-mm-dd> per day, newest first."""
    frames, names = [], {}
    for d in _recent_trading_days(days + 4):
        try:
            ds, t = inst_by_stock(d)
        except DataError:
            continue
        names.update(dict(zip(t["code"], t["name"])))
        frames.append(t.set_index("code")[["外資", "投信"]].rename(columns={"外資": f"f_{ds}", "投信": f"t_{ds}"}))
        if len(frames) >= days:
            break
    if not frames:
        raise DataError("證交所沒有法人資料")
    out = pd.concat(frames, axis=1).fillna(0).reset_index().rename(columns={"index": "code"})
    out.insert(1, "name", out["code"].map(names))
    return out


def streak_count(row, prefix: str) -> int:
    """Consecutive days (newest first) of buying (>0, positive count) or selling (<0, negative count)."""
    vals = [row[c] for c in row.index if c.startswith(prefix)]
    n, sign = 0, 0
    for v in vals:
        s = (v > 0) - (v < 0)
        if s == 0 or (sign and s != sign):
            break
        sign = s
        n += 1
    return n * sign


def market_inst_day() -> dict:
    """三大法人 net buy/sell of the market (億元) on the latest day (TWSE BFI82U)."""
    for d in _recent_trading_days():
        try:
            j = _get_json(f"{TWSE_WWW}/fund/BFI82U", {"type": "day", "dayDate": d.strftime("%Y%m%d"), "response": "json"})
        except DataError:
            continue
        if j.get("stat") != "OK" or not j.get("data"):
            continue
        o = {"date": d.isoformat(), "外資": 0.0, "投信": 0.0, "自營商": 0.0}
        for r in j["data"]:
            n = str(r[0]).replace(" ", "")
            v = pd.to_numeric(str(r[3]).replace(",", ""), errors="coerce") / 1e8
            if "合計" in n or pd.isna(v):
                continue
            k = "外資" if "外資" in n else "投信" if "投信" in n else "自營商" if "自營" in n else None
            if k:
                o[k] += v
        o["合計"] = o["外資"] + o["投信"] + o["自營商"]
        return o
    raise DataError("證交所沒有法人資料")


def margin(day=None) -> tuple[str, dict, pd.DataFrame]:
    """融資融券 (TWSE MI_MARGN): (date, totals, per stock). Totals: 融資 / 融券 in lots and 融資金額 in NT$ thousand, each {prev, now}.
    Per stock (lots): code, name, 融資餘額, 融資增減, 融券餘額, 融券增減, 券資比."""
    def pick(j):
        tabs = j.get("tables") or []
        tot = next((t for t in tabs if t.get("data") and "融資" in str(t["data"][0][0])), None)
        per = next((t for t in tabs if (t.get("fields") or [""])[0] == "代號" and t.get("data")), None)
        return (tot, per) if tot and per else None

    d, tot, per = _twse_report("marginTrading/MI_MARGN", {"selectType": "ALL"}, pick, [day] if day else None)
    totals = {}
    for r in tot["data"]:
        k = "融資金額" if "融資金額" in r[0] else "融資" if "融資" in r[0] else "融券" if "融券" in r[0] else None
        if k:
            totals[k] = {"prev": float(str(r[4]).replace(",", "") or 0), "now": float(str(r[5]).replace(",", "") or 0)}
    df = pd.DataFrame(per["data"])
    out = pd.DataFrame({"code": df[0].astype(str).str.strip(), "name": df[1].astype(str).str.strip(),
                        "融資餘額": _num(df[6]), "融資增減": _num(df[6]) - _num(df[5]),
                        "融券餘額": _num(df[12]), "融券增減": _num(df[12]) - _num(df[11])})
    out["券資比"] = (out["融券餘額"] / out["融資餘額"] * 100).where(out["融資餘額"] > 0)
    return d, totals, out


def sector_indices(day=None) -> tuple[str, pd.DataFrame]:
    """Sector price indices of one day (TWSE MI_INDEX type=IND): name, close, change, pct."""
    def pick(j):
        for t in j.get("tables", []):
            f = t.get("fields") or []
            if f and "指數" in f[0] and t.get("data"):
                return f, t["data"]
        return None

    d, fields, rows = _twse_report("MI_INDEX", {"type": "IND"}, pick, [day] if day else None)
    df = pd.DataFrame(rows)
    sign = df[2].astype(str).str.contains("-|green", regex=True).map({True: -1, False: 1})
    out = pd.DataFrame({"name": df[0].astype(str).str.strip(), "close": _num(df[1]),
                        "change": _num(df[3]).abs() * sign, "pct": _num(df[4])})
    return d, out


def sector_history(back: tuple[int, ...] = (0, 5, 20)) -> dict[int, tuple[str, pd.DataFrame]]:
    """Sector indices today and `back` trading days ago, for industry rotation."""
    days = _recent_trading_days(max(back) + 12)
    out = {}
    for b in back:
        for d in days[b:b + 6]:
            try:
                out[b] = sector_indices(d)
                break
            except DataError:
                continue
    if 0 not in out:
        raise DataError("證交所沒有類股指數")
    return out


def market_turnover(months: int = 3) -> pd.DataFrame:
    """Market turnover per day (TWSE FMTQIK): date, 成交金額 (億), 成交股數 (億), TAIEX, 漲跌點數."""
    rows = []
    today = date.today()
    for i in range(months):
        y, m = today.year, today.month - i
        while m <= 0:
            y, m = y - 1, m + 12
        try:
            j = _get_json(f"{TWSE_WWW}/afterTrading/FMTQIK", {"date": f"{y}{m:02d}01", "response": "json"})
        except DataError:
            continue
        for r in j.get("data") or []:
            rows.append([roc_slash(r[0]), _f(r[2]) / 1e8, _f(r[1]) / 1e8, _f(r[4]), _f(r[5])])
    if not rows:
        raise DataError("證交所沒有成交資料")
    df = pd.DataFrame(rows, columns=["date", "成交金額", "成交股數", "TAIEX", "漲跌點數"])
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    return df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)


def _f(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("+", ""))
    except ValueError:
        return float("nan")


def roc_slash(v) -> str:
    """'115/12/11' or '115年12月11日' -> '2026-12-11'."""
    import re
    m = re.match(r"\s*(\d{2,3})\D(\d{1,2})\D(\d{1,2})", str(v))
    return f"{int(m[1]) + 1911}-{int(m[2]):02d}-{int(m[3]):02d}" if m else str(v)


def ex_dividends(days_ahead: int = 30, days_back: int = 30) -> pd.DataFrame:
    """Ex-right / ex-dividend days of listed stocks (TWSE TWT49U results, then TWT48U upcoming):
    date, code, name, kind (權 / 息 / 權息), value (cash dividend or 權值+息值 when known), upcoming."""
    out = []
    start, end = date.today() - timedelta(days=days_back), date.today()
    try:
        j = _get_json(f"{TWSE_WWW}/exRight/TWT49U", {"startDate": start.strftime("%Y%m%d"), "endDate": end.strftime("%Y%m%d"), "response": "json"})
        for r in j.get("data") or []:
            out.append([roc_slash(r[0]), str(r[1]).strip(), str(r[2]).strip(), str(r[6]).strip(), _f(r[5]), False])
    except DataError:
        pass
    try:
        j = _get_json(f"{TWSE_WWW}/exRight/TWT48U", {"response": "json"})
        f = j.get("fields") or []
        iD, iC, iN, iK = _ix(f, "除權除息日期"), _ix(f, "股票代號"), _ix(f, "名稱"), _ix(f, "除權息")
        iCash = _ix(f, "現金股利")
        for r in j.get("data") or []:
            out.append([roc_slash(r[iD]), str(r[iC]).strip(), str(r[iN]).strip(), str(r[iK]).strip(),
                        _f(r[iCash]) if iCash >= 0 else float("nan"), True])
    except (DataError, IndexError):
        pass
    if not out:
        raise DataError("證交所沒有除權息資料")
    df = pd.DataFrame(out, columns=["date", "code", "name", "kind", "value", "upcoming"]).drop_duplicates(["date", "code"])
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    return df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)


def flags() -> pd.DataFrame:
    """注意股 and 處置股 (TWSE announcements): code, name, kind (注意 / 處置), info."""
    rows = []
    for kind, path, extra in (("處置", "announcement/punish", {}), ("注意", "announcement/notice", {})):
        try:
            if kind == "注意":
                d = _recent_trading_days(1)[0].strftime("%Y%m%d")
                extra = {"startDate": d, "endDate": d}
            j = _get_json(f"{TWSE_WWW}/{path}", {"response": "json", **extra})
        except DataError:
            continue
        f = j.get("fields") or []
        if j.get("stat") != "OK":
            continue
        cell = lambda r, k: str(r[f.index(k)]).strip() if k in f else ""   # noqa: E731
        for r in j.get("data") or []:
            info = (f"{cell(r, '處置起迄時間')}・{cell(r, '處置措施')}" if kind == "處置"
                    else cell(r, "注意交易資訊").rstrip("。"))
            rows.append([cell(r, "證券代號"), cell(r, "證券名稱"), kind, info])
    if not rows:
        raise DataError("證交所沒有注意股與處置股資料")
    return pd.DataFrame(rows, columns=["code", "name", "kind", "info"]).drop_duplicates("code", keep="first")


def holidays(year: int | None = None) -> pd.DataFrame:
    """Market holidays (TWSE holidaySchedule): date, name, note."""
    year = year or date.today().year
    j = _get_json(f"{TWSE_WWW}/holidaySchedule/holidaySchedule", {"response": "json", "queryYear": year})
    rows = []
    for r in j.get("data") or []:
        d = str(r[0])
        rows.append([d[:10] if d[:4].isdigit() else roc_slash(d), str(r[1]).strip(), str(r[2] if len(r) > 2 else "").strip()])
    if not rows:
        raise DataError("證交所沒有休市日資料")
    df = pd.DataFrame(rows, columns=["date", "name", "note"])
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    return df.dropna(subset=["date"])


def lending(day=None) -> pd.DataFrame:
    """借券賣出 balance per stock (TWSE TWT93U), lots: code, 借券前日餘額, 借券今日餘額."""
    def pick(j):
        return (None, j.get("data")) if j.get("data") else None

    _, _, rows = _twse_report("marginTrading/TWT93U", {}, pick, [day] if day else None)
    df = pd.DataFrame(rows)
    return pd.DataFrame({"code": df[0].astype(str).str.strip(), "借券前日餘額": _num(df[8]) / 1000, "借券今日餘額": _num(df[12]) / 1000})


def month_revenue_all() -> tuple[str, pd.DataFrame]:
    """Latest monthly revenue of every listed company (TWSE open data t187ap05_L): code, name, industry, revenue (千元), mom, yoy.
    openapi.twse.com.tw sends no CORS header, so in the browser this says 讀不到 with that reason."""
    if IN_BROWSER:
        raise DataError("證交所開放資料不允許網頁直接讀取（沒有 CORS），請在本機或 Colab 執行")
    j = _get_json(f"{TWSE_OPEN}/opendata/t187ap05_L")
    if not isinstance(j, list) or not j:
        raise DataError("證交所沒有月營收資料")
    df = pd.DataFrame(j)
    col = lambda k: next(c for c in df.columns if k in c)   # noqa: E731
    out = pd.DataFrame({"code": df[col("公司代號")].astype(str).str.strip(), "name": df[col("公司名稱")].astype(str).str.strip(),
                        "industry": df[col("產業別")].astype(str).str.strip(), "revenue": _num(df[col("營業收入-當月營收")]),
                        "mom": _num(df[col("上月比較增減")]), "yoy": _num(df[col("去年同月增減")])})
    ym = str(df[col("資料年月")].iloc[0])
    return f"{int(ym[:-2]) + 1911}-{ym[-2:]}", out


# ================================================================ more FinMind
def _fm(dataset, code=None, days=400, start=None) -> pd.DataFrame:
    df = finmind(dataset, code, start or days_ago(days))
    if df.empty:
        raise DataError(f"{code or ''} 沒有資料".strip())
    return df


def month_revenue(code: str, years: int = 3) -> pd.DataFrame:
    """Monthly revenue (NT$): month, revenue, mom %, yoy %."""
    df = _fm("TaiwanStockMonthRevenue", code, 365 * years + 60)
    df["month"] = pd.to_datetime(dict(year=df["revenue_year"], month=df["revenue_month"], day=1))
    df = df.sort_values("month")[["month", "revenue"]].drop_duplicates("month").reset_index(drop=True)
    df["revenue"] = pd.to_numeric(df["revenue"], errors="coerce")
    df["月增率"] = df["revenue"].pct_change() * 100
    df["年增率"] = df["revenue"].pct_change(12) * 100
    return df


def statements(code: str, kind: str = "is", years: int = 3) -> pd.DataFrame:
    """Financial statements by quarter. kind: is 損益表 / bs 資產負債表 / cf 現金流量表.
    Returns a wide table: rows = item (origin_name), columns = quarter end dates, newest first."""
    ds = {"is": "TaiwanStockFinancialStatements", "bs": "TaiwanStockBalanceSheet", "cf": "TaiwanStockCashFlowsStatement"}[kind]
    df = _fm(ds, code, 365 * years + 100)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    w = df.pivot_table(index="origin_name", columns="date", values="value", aggfunc="first")
    return w[sorted(w.columns, reverse=True)]


def quarterly_eps(code: str, years: int = 5) -> pd.DataFrame:
    df = _fm("TaiwanStockFinancialStatements", code, 365 * years + 100)
    e = df[df["type"] == "EPS"].copy()
    e["value"] = pd.to_numeric(e["value"], errors="coerce")
    e["date"] = pd.to_datetime(e["date"])
    return e[["date", "value"]].rename(columns={"value": "EPS"}).sort_values("date").reset_index(drop=True)


def dividends(code: str, years: int = 10) -> pd.DataFrame:
    """Dividend policy per year: year, 現金股利, 股票股利, 合計."""
    df = _fm("TaiwanStockDividend", code, 365 * years)
    cash = [c for c in df.columns if c in ("CashEarningsDistribution", "CashStatutorySurplus")]
    stock = [c for c in df.columns if c in ("StockEarningsDistribution", "StockStatutorySurplus")]
    out = pd.DataFrame({"year": df["year"].astype(str),
                        "現金股利": df[cash].apply(pd.to_numeric, errors="coerce").sum(axis=1),
                        "股票股利": df[stock].apply(pd.to_numeric, errors="coerce").sum(axis=1)})
    out = out.groupby("year", as_index=False).sum()
    out["合計"] = out["現金股利"] + out["股票股利"]
    return out


def dividend_results(code: str, years: int = 6) -> pd.DataFrame:
    """Ex-dividend days with before price and reference price: date, before, reference, value, kind."""
    df = _fm("TaiwanStockDividendResult", code, 365 * years)
    out = pd.DataFrame({"date": pd.to_datetime(df["date"]), "before": pd.to_numeric(df["before_price"], errors="coerce"),
                        "reference": pd.to_numeric(df["after_price"], errors="coerce"),
                        "value": pd.to_numeric(df["stock_and_cache_dividend"], errors="coerce"),
                        "kind": df.get("stock_or_cache_dividend", "")})
    return out.sort_values("date").reset_index(drop=True)


def per_history(code: str, years: int = 5) -> pd.DataFrame:
    """Daily PER, PBR and dividend yield: date, PER, PBR, yield."""
    df = _fm("TaiwanStockPER", code, 365 * years)
    df["date"] = pd.to_datetime(df["date"])
    out = df.rename(columns={"dividend_yield": "yield"})[["date", "PER", "PBR", "yield"]]
    for c in ("PER", "PBR", "yield"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out.sort_values("date").reset_index(drop=True)


def margin_history(code: str, days: int = 120) -> pd.DataFrame:
    """融資融券 balance per day (lots): date, 融資餘額, 融券餘額."""
    df = _fm("TaiwanStockMarginPurchaseShortSale", code, days)
    out = pd.DataFrame({"date": pd.to_datetime(df["date"]),
                        "融資餘額": pd.to_numeric(df["MarginPurchaseTodayBalance"], errors="coerce"),
                        "融券餘額": pd.to_numeric(df["ShortSaleTodayBalance"], errors="coerce")})
    return out.sort_values("date").reset_index(drop=True)


def foreign_holding(code: str, days: int = 365) -> pd.DataFrame:
    """Foreign shareholding ratio per day: date, 外資持股比例 (%)."""
    df = _fm("TaiwanStockShareholding", code, days)
    return pd.DataFrame({"date": pd.to_datetime(df["date"]),
                         "外資持股比例": pd.to_numeric(df["ForeignInvestmentSharesRatio"], errors="coerce")}).sort_values("date")


def holding_levels(code: str) -> pd.DataFrame:
    """股權分散 (TDCC) on the latest week: level, people, percent."""
    df = _fm("TaiwanStockHoldingSharesPer", code, 21)
    last = df[df["date"] == df["date"].max()]
    out = pd.DataFrame({"level": last["HoldingSharesLevel"], "人數": pd.to_numeric(last["people"], errors="coerce"),
                        "比例": pd.to_numeric(last["percent"], errors="coerce")})
    out = out[~out["level"].astype(str).str.contains("total|差異", case=False)]
    out.attrs["date"] = str(df["date"].max())
    return out.reset_index(drop=True)


def futures_daily(code: str = "TX", days: int = 120) -> pd.DataFrame:
    """Near-month futures daily bars (regular session): date, open, high, low, close, volume, open_interest."""
    df = _fm("TaiwanFuturesDaily", code, days)
    if "trading_session" in df:
        df = df[df["trading_session"] == "position"]
    df = df[df["contract_date"].astype(str).str.len() == 6]   # monthly contracts only
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["date", "contract_date"]).groupby("date").first().reset_index()   # nearest month each day
    out = df.rename(columns={"max": "high", "min": "low"})[["date", "open", "high", "low", "close", "volume", "open_interest"]]
    for c in out.columns[1:]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out[out["close"] > 0].reset_index(drop=True)


def futures_institutional(code: str = "TX", days: int = 60) -> pd.DataFrame:
    """期貨三大法人 net open interest (contracts): date, 外資, 投信, 自營商."""
    df = _fm("TaiwanFuturesInstitutionalInvestors", code, days)
    group = {"外資": "外資", "外資及陸資": "外資", "投信": "投信", "自營商": "自營商",
             "Foreign_Investor": "外資", "Investment_Trust": "投信", "Dealer": "自營商"}
    df["who"] = df["institutional_investors"].map(group)
    df["net"] = pd.to_numeric(df["long_open_interest_balance_volume"], errors="coerce") - pd.to_numeric(df["short_open_interest_balance_volume"], errors="coerce")
    out = df.dropna(subset=["who"]).pivot_table(index="date", columns="who", values="net", aggfunc="sum").reset_index()
    out["date"] = pd.to_datetime(out["date"])
    return out.sort_values("date").reset_index(drop=True)


def options_oi(days: int = 10) -> tuple[str, pd.DataFrame]:
    """臺指選擇權 (TXO) open interest by strike on the latest day, nearest monthly expiry: strike, call_oi, put_oi."""
    df = _fm("TaiwanOptionDaily", "TXO", days)
    if "trading_session" in df:
        df = df[df["trading_session"] == "position"]
    d = df["date"].max()
    df = df[(df["date"] == d) & (df["contract_date"].astype(str).str.len() == 6)]
    df = df[df["contract_date"] == df["contract_date"].min()]
    df["open_interest"] = pd.to_numeric(df["open_interest"], errors="coerce")
    df["strike_price"] = pd.to_numeric(df["strike_price"], errors="coerce")
    w = df.pivot_table(index="strike_price", columns="call_put", values="open_interest", aggfunc="sum").fillna(0)
    w = w.rename(columns={"call": "call_oi", "put": "put_oi", "買權": "call_oi", "賣權": "put_oi"}).reset_index().rename(columns={"strike_price": "strike"})
    w.attrs["expiry"] = str(df["contract_date"].min())
    return str(d), w


def put_call_ratio(days: int = 30) -> pd.DataFrame:
    """臺指選擇權 Put/Call ratio per day, worked out from every TXO strike: date, 成交量比, 未平倉比 (%)."""
    df = _fm("TaiwanOptionDaily", "TXO", days)
    if "trading_session" in df:
        df = df[df["trading_session"] == "position"]
    for c in ("volume", "open_interest"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    g = df.groupby(["date", "call_put"])[["volume", "open_interest"]].sum().unstack()
    cp = lambda k, side: g[(k, side)] if (k, side) in g else g[(k, {"call": "買權", "put": "賣權"}[side])]   # noqa: E731
    out = pd.DataFrame({"成交量比": cp("volume", "put") / cp("volume", "call") * 100,
                        "未平倉比": cp("open_interest", "put") / cp("open_interest", "call") * 100}).reset_index()
    out["date"] = pd.to_datetime(out["date"])
    return out.sort_values("date").reset_index(drop=True)


def us_history(code: str, days: int = 365) -> pd.DataFrame:
    """US stock or index daily closes (FinMind USStockPrice): date, open, high, low, close, volume."""
    df = _fm("USStockPrice", code, days)
    df["date"] = pd.to_datetime(df["date"])
    out = df.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume", "Adj_Close": "adj"})
    for c in ("open", "high", "low", "close", "volume"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out[["date", "open", "high", "low", "close", "volume"]].sort_values("date").reset_index(drop=True)


# ================================================================ this repo's data branches (tools/)
def _raw(branch: str, path: str):
    j = _get_json(f"{RAW}/{branch}/{path}")
    if not j:
        raise DataError("沒有資料")
    return j


def _cols_rows(j) -> pd.DataFrame:
    return pd.DataFrame(j.get("rows", []), columns=j.get("cols")) if j.get("cols") else pd.DataFrame(j.get("rows", []))


def otc_list() -> tuple[str, pd.DataFrame]:
    """上櫃 / 興櫃 stocks with their latest price (tools/otc_list.py → data branch)."""
    j = _raw("data", "otc.json")
    df = pd.DataFrame(j.get("list", []), columns=["code", "name", "close", "change", "open", "high", "low", "lots", "market"])
    prev = df["close"] - df["change"]
    df["pct"] = (df["change"] / prev * 100).where(prev > 0)
    df["volume"] = df["lots"] * 1000
    return str(j.get("date", "")), df


def warrants(code: str) -> pd.DataFrame:
    """Warrants on one underlying stock (tools/daily.py → daily branch)."""
    return _cols_rows(_raw("daily", f"w/{code}.json"))


def etf_nav(code: str) -> pd.DataFrame:
    df = _cols_rows(_raw("daily", f"e/{code}.json"))
    df["day"] = pd.to_datetime(df["day"].astype(str), format="%Y%m%d", errors="coerce")
    return df


def tdcc_history(code: str) -> pd.DataFrame:
    df = _cols_rows(_raw("daily", f"h/{code}.json"))
    df["week"] = pd.to_datetime(df["week"].astype(str), format="%Y%m%d", errors="coerce")
    return df


def announcements(code: str) -> pd.DataFrame:
    return _cols_rows(_raw("daily", f"n/{code}.json"))


def conferences() -> pd.DataFrame:
    return pd.DataFrame(_raw("daily", "m/conf.json").get("rows", []))


def buybacks() -> pd.DataFrame:
    return pd.DataFrame(_raw("daily", "m/buyback.json").get("rows", []))
