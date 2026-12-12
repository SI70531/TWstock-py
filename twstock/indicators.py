"""Technical indicators, ported from the original TWstock (src/js/core/indicators.js).
They follow TradingView's defaults; KD is the Taiwan version (K = 2/3 K + 1/3 RSV, starting at 50).
Each function takes a price DataFrame (date, open, high, low, close, volume) or a Series and returns Series."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    """EMA seeded with the SMA of the first n values (as TradingView and the original site do)."""
    out = pd.Series(np.nan, index=s.index)
    vals = s.to_numpy(dtype=float)
    if len(vals) < n:
        return out
    a = 2 / (n + 1)
    prev = vals[:n].mean()
    res = [np.nan] * (n - 1) + [prev]
    for v in vals[n:]:
        prev = v * a + prev * (1 - a)
        res.append(prev)
    return pd.Series(res, index=s.index)


def rma(s: pd.Series, n: int) -> pd.Series:
    """Wilder's smoothing, used by RSI."""
    vals = s.to_numpy(dtype=float)
    res = [np.nan] * len(vals)
    ok = ~np.isnan(vals)
    idx = np.flatnonzero(ok)
    if len(idx) < n:
        return pd.Series(res, index=s.index)
    prev = vals[idx[:n]].mean()
    res[idx[n - 1]] = prev
    for i in idx[n:]:
        prev = (prev * (n - 1) + vals[i]) / n
        res[i] = prev
    return pd.Series(res, index=s.index)


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up, dn = rma(d.clip(lower=0), n), rma((-d).clip(lower=0), n)
    out = 100 - 100 / (1 + up / dn)
    out[dn == 0] = 100
    out[(up == 0) & (dn > 0)] = 0
    return out


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    dif = ema(close, fast) - ema(close, slow)
    sig = ema(dif.dropna(), signal).reindex(close.index)
    return pd.DataFrame({"DIF": dif, "MACD": sig, "OSC": dif - sig})


def kd(df: pd.DataFrame, n: int = 9) -> pd.DataFrame:
    hh = df["high"].rolling(n, min_periods=n).max()
    ll = df["low"].rolling(n, min_periods=n).min()
    rsv = ((df["close"] - ll) / (hh - ll) * 100).where(hh != ll, 50)
    k_vals, d_vals, k, d = [], [], 50.0, 50.0
    for r in rsv:
        if np.isnan(r):
            k_vals.append(np.nan)
            d_vals.append(np.nan)
            continue
        k = k * 2 / 3 + r / 3
        d = d * 2 / 3 + k / 3
        k_vals.append(k)
        d_vals.append(d)
    return pd.DataFrame({"K": k_vals, "D": d_vals}, index=df.index)


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    return pd.DataFrame({"upper": mid + k * sd, "mid": mid, "lower": mid - k * sd})


def bias(close: pd.Series, n: int = 20) -> pd.Series:
    """乖離率 (%)."""
    m = sma(close, n)
    return (close - m) / m * 100
