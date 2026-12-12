"""Offline stand-ins for twstock.data, used only by the tests (the real app never shows made-up data)."""
import numpy as np
import pandas as pd

from twstock import data


def _hist(code, days=365):
    rng = np.random.default_rng(abs(hash(code)) % 2**32)
    n = max(30, int(days * 0.68))
    d = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, n)))
    o = c * (1 + rng.normal(0, 0.005, n))
    return pd.DataFrame({"date": d, "open": o, "high": np.maximum(o, c) * 1.01, "low": np.minimum(o, c) * 0.99,
                         "close": c, "volume": rng.integers(1e6, 5e7, n).astype(float)})


def _day_all():
    rng = np.random.default_rng(1)
    codes = [str(1101 + i) for i in range(300)] + ["0050", "00878"]
    close = rng.uniform(10, 1000, len(codes))
    chg = close * rng.normal(0, 0.02, len(codes))
    return pd.DataFrame({"code": codes, "name": [f"股{c}" for c in codes], "open": close, "high": close, "low": close,
                         "close": close, "change": chg, "pct": chg / (close - chg) * 100,
                         "volume": rng.uniform(1e5, 5e7, len(codes)), "value": 0.0, "date": "2026-12-11"})


def _val():
    rng = np.random.default_rng(2)
    codes = [str(1101 + i) for i in range(300)]
    return pd.DataFrame({"code": codes, "pe": rng.uniform(5, 40, 300), "yield": rng.uniform(0, 8, 300), "pb": rng.uniform(0.5, 5, 300)})


def _list():
    codes = [str(1101 + i) for i in range(300)] + ["2330", "2454", "0050"]
    return pd.DataFrame({"code": codes, "name": [f"股{c}" for c in codes], "industry": ["半導體業", "電子零組件業", "金融保險業"] * 101,
                         "market": "twse"})


def _inst(days=30):
    d = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=15)
    rng = np.random.default_rng(3)
    out = pd.DataFrame({"date": d, "外資": rng.normal(0, 5e9, 15), "投信": rng.normal(0, 1e9, 15), "自營商": rng.normal(0, 1e9, 15)})
    out["合計"] = out[["外資", "投信", "自營商"]].sum(axis=1)
    return out


def install():
    data.price_history = _hist
    data.twse_day_all = _day_all
    data.twse_valuation = _val
    data.stock_list = _list
    data.market_institutional = _inst
    data.institutional = lambda code, days=30: _inst(days)
