"""Offline stand-ins for twstock.data, used only by the tests (the real app never shows made-up data)."""
import numpy as np
import pandas as pd

from twstock import data

CODES = [str(1101 + i) for i in range(300)] + ["2330", "2454", "2317", "0050", "00878"]
INDS = ["半導體業", "電子零組件業", "金融保險業", "航運業", "ETF"]


def _rng(s):
    return np.random.default_rng(abs(hash(s)) % 2**32)


def _hist(code, days=365):
    rng = _rng(code)
    n = max(40, int(days * 0.68))
    d = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, n)))
    o = c * (1 + rng.normal(0, 0.005, n))
    return pd.DataFrame({"date": d, "open": o, "high": np.maximum(o, c) * 1.01, "low": np.minimum(o, c) * 0.99,
                         "close": c, "volume": rng.integers(1e6, 5e7, n).astype(float)})


def _day_all():
    rng = _rng("day")
    close = rng.uniform(10, 1000, len(CODES))
    chg = close * rng.normal(0, 0.03, len(CODES))
    return pd.DataFrame({"code": CODES, "name": [f"股{c}" for c in CODES], "open": close, "high": close, "low": close,
                         "close": close, "change": chg, "pct": chg / (close - chg) * 100,
                         "volume": rng.uniform(1e5, 5e7, len(CODES)), "value": rng.uniform(1e7, 5e9, len(CODES)), "date": "2026-12-11"})


def _val():
    rng = _rng("val")
    return pd.DataFrame({"code": CODES, "pe": rng.uniform(5, 40, len(CODES)), "yield": rng.uniform(0, 8, len(CODES)), "pb": rng.uniform(0.5, 5, len(CODES))})


def _list():
    return pd.DataFrame({"code": CODES, "name": [f"股{c}" for c in CODES], "industry": [INDS[i % 5] for i in range(len(CODES))], "market": "twse"})


def _inst(days=30):
    d = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=30)
    rng = _rng("inst")
    out = pd.DataFrame({"date": d, "外資": rng.normal(0, 5e9, 30), "投信": rng.normal(0, 1e9, 30), "自營商": rng.normal(0, 1e9, 30)})
    out["合計"] = out[["外資", "投信", "自營商"]].sum(axis=1)
    return out


def _t86(day=None):
    rng = _rng("t86")
    df = pd.DataFrame({"code": CODES, "name": [f"股{c}" for c in CODES], "外資": rng.normal(0, 2000, len(CODES)),
                       "投信": rng.normal(0, 300, len(CODES)), "自營商": rng.normal(0, 300, len(CODES))})
    df["合計"] = df[["外資", "投信", "自營商"]].sum(axis=1)
    return "2026-12-11", df


def _streak(days=10):
    rng = _rng("streak")
    df = pd.DataFrame({"code": CODES, "name": [f"股{c}" for c in CODES]})
    for i in range(days):
        ds = (pd.Timestamp("2026-12-11") - pd.Timedelta(days=i)).date().isoformat()
        df[f"f_{ds}"] = rng.normal(0, 1000, len(CODES))
        df[f"t_{ds}"] = rng.normal(0, 100, len(CODES))
    return df


def _margin(day=None):
    rng = _rng("mg")
    per = pd.DataFrame({"code": CODES, "name": [f"股{c}" for c in CODES], "融資餘額": rng.uniform(100, 50000, len(CODES)),
                        "融資增減": rng.normal(0, 500, len(CODES)), "融券餘額": rng.uniform(0, 5000, len(CODES)), "融券增減": rng.normal(0, 100, len(CODES))})
    per["券資比"] = per["融券餘額"] / per["融資餘額"] * 100
    tot = {"融資": {"prev": 1e6, "now": 1.01e6}, "融券": {"prev": 2e5, "now": 1.9e5}, "融資金額": {"prev": 3e8, "now": 3.02e8}}
    return "2026-12-11", tot, per


def _sectors(back=(0, 5, 20)):
    names = ["水泥類指數", "食品類指數", "半導體類指數", "金融保險類指數", "航運類指數", "電子零組件類指數"]
    rng = _rng("sec")
    return {b: ("2026-12-11", pd.DataFrame({"name": names, "close": rng.uniform(100, 500, 6) * (1 - b / 100), "change": 1.0, "pct": rng.normal(0, 1, 6)}))
            for b in back}


def _turnover(months=3):
    d = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=60)
    rng = _rng("fm")
    return pd.DataFrame({"date": d, "成交金額": rng.uniform(3000, 6000, 60), "成交股數": 50.0, "TAIEX": 23000 + np.cumsum(rng.normal(0, 100, 60)), "漲跌點數": 0.0})


def _ex(a=30, b=30):
    t = pd.Timestamp.today().normalize()
    return pd.DataFrame({"date": [t - pd.Timedelta(days=5), t + pd.Timedelta(days=5), t + pd.Timedelta(days=9)], "code": ["2330", "0050", "1101"],
                         "name": ["台積電", "元大台灣50", "台泥"], "kind": ["息", "息", "權息"], "value": [4.5, 1.0, 1.2], "upcoming": [False, True, True]})


def _flags():
    return pd.DataFrame({"code": ["1101", "1102"], "name": ["股1101", "股1102"], "kind": ["處置", "注意"], "info": ["2026/12/01-12/12・人工管制", "漲幅過大"]})


def _holidays(year=None):
    return pd.DataFrame({"date": pd.to_datetime([f"{pd.Timestamp.today().year}-{pd.Timestamp.today().month:02d}-25"]), "name": ["行憲紀念日"], "note": [""]})


def _lending(day=None):
    rng = _rng("lb")
    return pd.DataFrame({"code": CODES, "借券前日餘額": rng.uniform(0, 1e4, len(CODES)), "借券今日餘額": rng.uniform(0, 1e4, len(CODES))})


def _rev_all():
    rng = _rng("rev")
    return "2026-11", pd.DataFrame({"code": CODES, "name": [f"股{c}" for c in CODES], "industry": "半導體業", "revenue": rng.uniform(1e5, 1e8, len(CODES)),
                                    "mom": rng.normal(0, 10, len(CODES)), "yoy": rng.normal(5, 20, len(CODES))})


def _mrev(code, years=3):
    m = pd.date_range(end=pd.Timestamp.today().normalize(), periods=36, freq="MS")
    r = pd.DataFrame({"month": m, "revenue": _rng(code).uniform(1e9, 2e9, 36)})
    r["月增率"] = r["revenue"].pct_change() * 100
    r["年增率"] = r["revenue"].pct_change(12) * 100
    return r


def _stmt(code, kind="is", years=3):
    cols = pd.date_range(end="2026-09-30", periods=8, freq="QE")[::-1]
    return pd.DataFrame(_rng(code).uniform(1e6, 1e9, (5, 8)), index=["營業收入", "營業毛利", "營業利益", "稅後淨利", "EPS"], columns=cols)


def _eps(code, years=5):
    return pd.DataFrame({"date": pd.date_range(end="2026-09-30", periods=20, freq="QE"), "EPS": _rng(code).uniform(1, 10, 20)})


def _div(code, years=10):
    return pd.DataFrame({"year": [str(y) for y in range(2017, 2026)], "現金股利": np.linspace(2, 5, 9), "股票股利": 0.0, "合計": np.linspace(2, 5, 9)})


def _divres(code, years=6):
    h = _hist(code, 365 * 6)
    pick = h.iloc[[100, 300, 500, 700]]
    return pd.DataFrame({"date": pick["date"].values, "before": pick["close"].values * 1.02, "reference": pick["close"].values, "value": 2.0, "kind": "息"})


def _per(code, years=5):
    h = _hist(code, 365 * years)
    return pd.DataFrame({"date": h["date"], "PER": np.linspace(10, 25, len(h)), "PBR": 2.0, "yield": 3.0})


def _mhist(code, days=120):
    h = _hist(code, days)
    return pd.DataFrame({"date": h["date"], "融資餘額": 1000 + np.arange(len(h)), "融券餘額": 100.0})


def _fh(code, days=365):
    h = _hist(code, days)
    return pd.DataFrame({"date": h["date"], "外資持股比例": np.linspace(70, 72, len(h))})


def _levels(code):
    df = pd.DataFrame({"level": ["1-999", "1,000-5,000", "400,001-600,000", "1,000,001以上"], "人數": [1e5, 5e4, 50, 30], "比例": [5.0, 10.0, 10.0, 75.0]})
    df.attrs["date"] = "2026-12-05"
    return df


def _fut(code="TX", days=120):
    h = _hist("fut" + code, days)
    return h.assign(open_interest=80000.0)


def _futinst(code="TX", days=60):
    d = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=40)
    rng = _rng("fi")
    return pd.DataFrame({"date": d, "外資": rng.normal(-20000, 5000, 40), "投信": rng.normal(10000, 1000, 40), "自營商": rng.normal(0, 3000, 40)})


def _oi(days=10):
    k = np.arange(20000, 26000, 100)
    df = pd.DataFrame({"strike": k, "call_oi": _rng("c").uniform(0, 1e4, len(k)), "put_oi": _rng("p").uniform(0, 1e4, len(k))})
    df.attrs["expiry"] = "202612"
    return "2026-12-11", df


def _pcr(days=30):
    d = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=30)
    return pd.DataFrame({"date": d, "成交量比": 90.0, "未平倉比": 110.0})


def _missing(*a, **k):
    raise data.DataError("沒有資料")


def install():
    data.price_history = lambda code, days=365: _hist(code, days) if code not in ("TAIEX", "TPEx") else _hist(code, days).assign(close=lambda x: x["close"] * 230)
    data.twse_day_all = _day_all
    data.twse_valuation = _val
    data.stock_list = _list
    data.market_institutional = _inst
    data.institutional = lambda code, days=30: _inst(days)
    data.inst_by_stock = _t86
    data.inst_streak = _streak
    data.market_inst_day = lambda: {"date": "2026-12-11", "外資": 120.0, "投信": 30.0, "自營商": -10.0, "合計": 140.0}
    data.margin = _margin
    data.sector_history = _sectors
    data.market_turnover = _turnover
    data.ex_dividends = _ex
    data.flags = _flags
    data.holidays = _holidays
    data.lending = _lending
    data.month_revenue_all = _rev_all
    data.month_revenue = _mrev
    data.statements = _stmt
    data.quarterly_eps = _eps
    data.dividends = _div
    data.dividend_results = _divres
    data.per_history = _per
    data.margin_history = _mhist
    data.foreign_holding = _fh
    data.holding_levels = _levels
    data.futures_daily = _fut
    data.futures_institutional = _futinst
    data.options_oi = _oi
    data.put_call_ratio = _pcr
    data.us_history = lambda code, days=365: _hist(code, days)
    for name in ("otc_list", "warrants", "etf_nav", "tdcc_history", "announcements", "conferences", "buybacks"):
        setattr(data, name, _missing)
