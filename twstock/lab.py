"""Research tools (研究室) and trading arithmetic, with no Streamlit code:
Taiwan trading costs, strategy backtest, technical scenarios, the time machine (bootstrap replay), DCF sensitivity,
trade-journal statistics, holdings risk and the simulated-trading matcher."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from . import indicators as ind


# ---------------------------------------------------------------- costs
def tax_rate(code: str) -> float:
    """證交稅 %: 0.1 for ETFs (codes starting 00), 0.3 for stocks."""
    return 0.1 if str(code).startswith("00") else 0.3


def fee(amount: float, p: dict) -> float:
    """Broker fee: amount × 0.1425% × discount, at least NT$20 (NT$1 for an odd-lot order under 1,000 shares is not modelled)."""
    return max(p["minFee"], round(amount * p["fee"] / 100 * p["disc"])) if amount else 0


def sell_net(code: str, price: float, shares: float, p: dict) -> float:
    amt = price * shares
    return amt - fee(amt, p) - round(amt * tax_rate(code) / 100)


def tick(price: float, etf: bool = False) -> float:
    """Price step: ETFs 0.01 under 50 and 0.05 above; stocks 0.01 / 0.05 / 0.1 / 0.5 / 1 / 5."""
    if etf:
        return 0.01 if price < 50 else 0.05
    for lim, t in ((10, 0.01), (50, 0.05), (100, 0.1), (500, 0.5), (1000, 1)):
        if price < lim:
            return t
    return 5


def round_tick(price: float, etf: bool = False) -> float:
    t = tick(price, etf)
    return round(round(price / t) * t, 2)


# ---------------------------------------------------------------- strategy backtest
STRATEGIES = {
    "ma": ("均線交叉", [("fast", "短均線", 5), ("slow", "長均線", 20)], "短均線向上穿過長均線買進，向下穿過賣出。"),
    "rsi": ("RSI 逆勢", [("lo", "RSI 低於買進", 30), ("hi", "RSI 高於賣出", 60)], "RSI14 跌破下限的隔天買進，升破上限賣出。"),
    "brk": ("突破", [("n", "創 N 日新高買進", 20), ("m", "跌破 M 日低點賣出", 10)], "收盤高於前 N 日最高價買進，低於前 M 日最低價賣出。"),
    "kd": ("KD 交叉", [("k0", "K 低於此值的黃金交叉才買", 30), ("k1", "K 高於此值的死亡交叉才賣（0 = 任何）", 0)], "K 由下往上穿過 D 買進，由上往下穿過 D 賣出。"),
}


def signals(df: pd.DataFrame, strat: str, prm: dict) -> np.ndarray:
    cl, n = df["close"].to_numpy(), len(df)
    sig = np.zeros(n, dtype=int)
    if strat == "ma":
        f, s = ind.sma(df["close"], int(prm["fast"])).to_numpy(), ind.sma(df["close"], int(prm["slow"])).to_numpy()
        for i in range(1, n):
            if np.isnan([f[i], s[i], f[i - 1], s[i - 1]]).any():
                continue
            if f[i] > s[i] and f[i - 1] <= s[i - 1]:
                sig[i] = 1
            elif f[i] < s[i] and f[i - 1] >= s[i - 1]:
                sig[i] = -1
    elif strat == "rsi":
        r = ind.rsi(df["close"]).to_numpy()
        for i in range(15, n):
            sig[i] = 1 if r[i] < prm["lo"] else -1 if r[i] > prm["hi"] else 0
    elif strat == "brk":
        N, M = int(prm["n"]), int(prm["m"])
        hi, lo = df["high"].to_numpy(), df["low"].to_numpy()
        for i in range(max(N, M), n):
            if cl[i] > hi[i - N:i].max():
                sig[i] = 1
            elif cl[i] < lo[i - M:i].min():
                sig[i] = -1
    elif strat == "kd":
        k = ind.kd(df)
        K, D = k["K"].to_numpy(), k["D"].to_numpy()
        for i in range(10, n):
            if K[i] > D[i] and K[i - 1] <= D[i - 1] and K[i - 1] < prm["k0"]:
                sig[i] = 1
            elif K[i] < D[i] and K[i - 1] >= D[i - 1] and (not prm["k1"] or K[i - 1] > prm["k1"]):
                sig[i] = -1
    return sig


def backtest(df: pd.DataFrame, strat: str, prm: dict, cost: dict):
    """Signals on the close, filled at the next day's open with slippage; fees on both sides, tax on the sale.
    cost: fee, tax, slip, stop as fractions. Returns (trades DataFrame, equity Series starting at 1)."""
    sig = signals(df, strat, prm)
    o, cl, d = df["open"].to_numpy(), df["close"].to_numpy(), df["date"].to_numpy()
    n = len(df)
    trades, eq = [], np.ones(n)
    pos, cash_eq, pend = None, 1.0, 0
    for i in range(n):
        if pend == 1 and pos is None and i > 0:
            pos = {"i": i, "px": o[i] * (1 + cost["slip"]), "eq": cash_eq}
        elif pend == -1 and pos is not None:
            out = o[i] * (1 - cost["slip"])
            r = out * (1 - cost["fee"] - cost["tax"]) / (pos["px"] * (1 + cost["fee"])) - 1
            cash_eq = pos["eq"] * (1 + r)
            trades.append({"進場日": d[pos["i"]], "出場日": d[i], "進場價": pos["px"], "出場價": out, "淨報酬%": r * 100,
                           "持有日": i - pos["i"], "i0": pos["i"], "未平倉": False})
            pos = None
        pend = 0
        eq[i] = pos["eq"] * (cl[i] * (1 - cost["fee"] - cost["tax"]) / (pos["px"] * (1 + cost["fee"]))) if pos else cash_eq
        if i < n - 1:
            if pos is None and sig[i] == 1:
                pend = 1
            elif pos is not None and (sig[i] == -1 or (cost["stop"] and cl[i] <= pos["px"] * (1 - cost["stop"]))):
                pend = -1
    if pos is not None:
        trades.append({"進場日": d[pos["i"]], "出場日": pd.NaT, "進場價": pos["px"], "出場價": cl[-1],
                       "淨報酬%": (eq[-1] / pos["eq"] - 1) * 100, "持有日": n - 1 - pos["i"], "i0": pos["i"], "未平倉": True})
    return pd.DataFrame(trades), pd.Series(eq, index=df["date"])


def bt_stats(trades: pd.DataFrame, eq: pd.Series, lo: int, hi: int) -> dict:
    t = trades[(trades["i0"] >= lo) & (trades["i0"] < hi) & ~trades["未平倉"]] if len(trades) else trades
    seg = eq.iloc[lo:hi].to_numpy()
    w = t[t["淨報酬%"] > 0]["淨報酬%"] if len(t) else pd.Series(dtype=float)
    l_ = t[t["淨報酬%"] <= 0]["淨報酬%"] if len(t) else pd.Series(dtype=float)
    gw, gl = w.sum(), -l_.sum()
    mdd = float((seg / np.maximum.accumulate(seg) - 1).min() * 100) if len(seg) else np.nan
    base = eq.iloc[lo - 1] if lo else 1.0
    return {"交易次數": len(t), "勝率%": len(w) / len(t) * 100 if len(t) else np.nan,
            "獲利因子": gw / gl if gl else (np.inf if gw else np.nan), "最大回撤%": mdd,
            "平均每筆%": t["淨報酬%"].mean() if len(t) else np.nan, "累積報酬%": (seg[-1] / base - 1) * 100 if len(seg) else np.nan}


def bt_warnings(all_: dict, ins: dict, oos: dict, bh: float) -> list[str]:
    w = []
    if all_["交易次數"] < 30:
        w.append(f"只有 {all_['交易次數']} 筆交易，樣本太少，勝率與獲利因子很容易是運氣。")
    if ins["累積報酬%"] > 0 and oos["累積報酬%"] < 0:
        w.append("樣本內賺錢、樣本外虧損：典型的過度擬合跡象，參數可能只適合過去。")
    if all_["累積報酬%"] < bh * 100:
        w.append(f"策略報酬 {all_['累積報酬%']:.1f}% 低於同期買進持有 {bh * 100:.1f}%。")
    return w


# ---------------------------------------------------------------- technical scenarios
def weekly(df: pd.DataFrame) -> pd.DataFrame:
    g = df.set_index("date").resample("W-FRI")
    w = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last(), "volume": g["volume"].sum()})
    return w.dropna().reset_index()


def regress(v: np.ndarray) -> dict:
    x = np.arange(len(v))
    b, a = np.polyfit(x, v, 1)
    res = v - (a + b * x)
    return {"a": a, "b": b, "sd": res.std(), "r2": 1 - (res ** 2).sum() / ((v - v.mean()) ** 2).sum()}


def scenarios(df: pd.DataFrame) -> dict:
    """Daily + weekly technical picture: support / resistance levels and the conditions of the bull, range and bear cases."""
    c = df["close"]
    i = len(df) - 1
    last = c.iloc[i]
    ma20, ma60 = ind.sma(c, 20), ind.sma(c, 60)
    m = ind.macd(c)
    bb = ind.bollinger(c)
    w = weekly(df)
    wma10 = w["close"].tail(10).mean() if len(w) >= 10 else np.nan
    reg = regress(c.tail(60).to_numpy())
    k = min(60, len(df)) - 1
    chan_hi, chan_lo = reg["a"] + reg["b"] * k + 2 * reg["sd"], reg["a"] + reg["b"] * k - 2 * reg["sd"]
    hi = lambda n: df["high"].tail(n).max()   # noqa: E731
    lo = lambda n: df["low"].tail(n).min()    # noqa: E731
    w52h = w["high"].tail(52).max() if len(w) >= 52 else np.nan
    w52l = w["low"].tail(52).min() if len(w) >= 52 else np.nan
    levels = [("MA20", ma20.iloc[i]), ("MA60", ma60.iloc[i]), ("20 日低點", lo(20)), ("60 日低點", lo(60) if len(df) >= 60 else np.nan),
              ("20 日高點", hi(20)), ("60 日高點", hi(60) if len(df) >= 60 else np.nan), ("週線 10MA", wma10),
              ("趨勢通道上緣", chan_hi), ("趨勢通道下緣", chan_lo), ("前 52 週高點", w52h), ("前 52 週低點", w52l)]
    sup = sorted([x for x in levels if pd.notna(x[1]) and x[1] < last], key=lambda x: -x[1])
    res = sorted([x for x in levels if pd.notna(x[1]) and x[1] > last], key=lambda x: x[1])
    ma20_up = ma20.iloc[i] > ma20.iloc[i - 5]
    bw = ((bb["upper"] - bb["lower"]) / bb["mid"]).dropna()
    bw_med = bw.tail(120).median()
    slope = reg["b"] / last * 100
    wk_close = w["close"].iloc[-1] if len(w) else np.nan

    def cond(text, v):
        return (text, None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(v))

    S1, R1 = (sup[0] if sup else None), (res[0] if res else None)
    return {
        "close": last, "support": sup[:4], "resistance": res[:4], "slope": slope, "r2": reg["r2"],
        "bull": [cond("收盤在 MA20 之上", last > ma20.iloc[i]), cond("MA20 比 5 日前高（月線上彎）", ma20_up),
                 cond("週收盤在週 10MA 之上", wk_close > wma10 if pd.notna(wma10) else None), cond("MACD 柱狀為正", m["OSC"].iloc[i] > 0)],
        "range": [cond(f"收盤介於最近支撐 {S1[1]:.2f} 與壓力 {R1[1]:.2f} 之間" if S1 and R1 else "收盤介於支撐與壓力之間", bool(S1 and R1)),
                  cond("布林通道寬度低於近半年中位數（收斂）", bw.iloc[-1] < bw_med if len(bw) else None),
                  cond("60 日趨勢線斜率接近 0（每日 ±0.1% 內）", abs(slope) < 0.1)],
        "bear": [cond("收盤在 MA20 之下", last < ma20.iloc[i]), cond("MA20 比 5 日前低（月線下彎）", not ma20_up),
                 cond("週收盤在週 10MA 之下", wk_close < wma10 if pd.notna(wma10) else None), cond("MACD 柱狀為負", m["OSC"].iloc[i] < 0)],
        "S1": S1, "R1": R1,
    }


# ---------------------------------------------------------------- time machine
def time_machine(df: pd.DataFrame, look: int, entry: float, tp: float, sl: float, days: int, runs: int = 10_000, seed: int = 7) -> dict:
    """Replay `runs` paths from the entry price by drawing real daily (close, high, low) ratios of the last `look` days with replacement.
    A path ends at the target (+tp) or the stop (−sl), whichever its day's high / low reaches first (both on one day counts as the stop)."""
    src = df.tail(look + 1)
    p = src["close"].to_numpy()
    D = np.column_stack([src["close"].to_numpy()[1:] / p[:-1], src["high"].to_numpy()[1:] / p[:-1], src["low"].to_numpy()[1:] / p[:-1]])
    rng = np.random.default_rng(seed)
    up, dn = entry * (1 + tp), entry * (1 - sl)
    P = np.full(runs, entry)
    res = np.zeros(runs, dtype=int)
    hit_day = np.zeros(runs)
    keep = 150
    paths = np.full((keep, days + 1), np.nan)
    paths[:, 0] = entry
    both = 0
    for d in range(days):
        live = res == 0
        if not live.any():
            break
        x = D[rng.integers(0, len(D), runs)]
        hi, lo = P * x[:, 1], P * x[:, 2]
        newP = P * x[:, 0]
        hT, hS = (hi >= up) & live, (lo <= dn) & live
        both += int((hT & hS).sum())
        res[hS] = -1
        res[hT & ~hS] = 1
        newly = (hT | hS)
        hit_day[newly] = d + 1
        newP[res == 1] = up
        newP[res == -1] = dn
        P = np.where(live, newP, P)
        paths[:, d + 1] = np.clip(P[:keep], dn, up)
    q = np.quantile(P, [0.1, 0.5, 0.9])
    return {"target": int((res == 1).sum()), "stop": int((res == -1).sum()), "none": int((res == 0).sum()), "both": both,
            "paths": paths, "result": res[:keep], "up": up, "dn": dn, "q10": q[0], "q50": q[1], "q90": q[2],
            "avg_day": float(hit_day[res != 0].mean()) if (res != 0).any() else np.nan, "n": len(D),
            "from": src["date"].iloc[0], "to": src["date"].iloc[-1]}


# ---------------------------------------------------------------- DCF sensitivity
def dcf_value(rev: float, shares: float, cash: float, g: float, m: float, r: float, gT: float):
    """Five years of FCF = revenue × FCF margin, discounted; then a Gordon terminal value. Values in 億; returns (value per share, terminal share %)."""
    if r <= gT or shares <= 0:
        return np.nan, np.nan
    pv, fcf, rv = 0.0, 0.0, rev
    for y in range(1, 6):
        rv *= 1 + g / 100
        fcf = rv * m / 100
        pv += fcf / (1 + r / 100) ** y
    tv = fcf * (1 + gT / 100) / ((r - gT) / 100)
    pvT = tv / (1 + r / 100) ** 5
    return (pv + pvT + cash) / shares, pvT / (pv + pvT) * 100


def dcf_sensitivity(rev, shares, cash, g, m, r, gT) -> list[tuple[str, float]]:
    v = lambda **k: dcf_value(rev, shares, cash, k.get("g", g), k.get("m", m), k.get("r", r), k.get("gT", gT))[0]   # noqa: E731
    s = [("營收成長 ±2 個百分點", v(g=g + 2) - v(g=g - 2)), ("現金流率 ±2 個百分點", v(m=m + 2) - v(m=m - 2)),
         ("折現率 ±1 個百分點", v(r=r - 1) - v(r=r + 1)), ("永續成長 ±0.5 個百分點", v(gT=gT + 0.5) - v(gT=gT - 0.5))]
    return sorted(s, key=lambda x: -abs(x[1]) if pd.notna(x[1]) else 0)


# ---------------------------------------------------------------- trade journal
JOURNAL_COLS = [("din", "進場日"), ("dout", "出場日"), ("code", "代號"), ("qty", "股數"), ("pin", "進場價"), ("pout", "出場價"),
                ("stop", "原定停損價"), ("plan", "照計畫(Y/N)"), ("why", "進場理由"), ("note", "出場原因／心得")]


def journal_calc(trades: list[dict], p: dict) -> pd.DataFrame:
    rows = []
    for t in trades:
        qty, pin = float(t.get("qty") or 0), float(t.get("pin") or 0)
        pout = float(t["pout"]) if t.get("pout") not in (None, "") else np.nan
        closed = bool(t.get("dout")) and pd.notna(pout) and pout > 0
        buy = pin * qty
        cost = buy + fee(buy, p)
        net = sell_net(t.get("code", ""), pout, qty, p) if closed else np.nan
        stop = float(t["stop"]) if t.get("stop") not in (None, "") else np.nan
        days = (pd.Timestamp(t["dout"]) - pd.Timestamp(t["din"])).days if closed and t.get("din") else np.nan
        rows.append({**t, "closed": closed, "cost": cost, "pnl": net - cost, "ret": (net / cost - 1) * 100 if cost else np.nan,
                     "days": days, "stop_missing": pd.isna(stop), "over_stop": closed and pd.notna(stop) and pout < stop * 0.97})
    return pd.DataFrame(rows)


def journal_stats(df: pd.DataFrame) -> dict:
    C = df[df["closed"]].sort_values("dout") if len(df) else df
    if not len(C):
        return {}
    W, L = C[C["pnl"] > 0], C[C["pnl"] <= 0]
    gw, gl = W["pnl"].sum(), -L["pnl"].sum()
    streak = worst = 0
    for v in C["pnl"]:
        streak = streak + 1 if v <= 0 else 0
        worst = max(worst, streak)
    return {"n": len(C), "net": gw - gl, "win": len(W) / len(C) * 100, "avg_win": W["pnl"].mean() if len(W) else np.nan,
            "avg_loss": L["pnl"].abs().mean() if len(L) else np.nan, "pf": gw / gl if gl else np.inf, "exp": (gw - gl) / len(C),
            "worst": worst, "hold_win": W["days"].mean() if len(W) else np.nan, "hold_loss": L["days"].mean() if len(L) else np.nan,
            "no_stop": (int(C["stop_missing"].sum()), C.loc[C["stop_missing"], "pnl"].sum()),
            "off_plan": (int((C["plan"] == "N").sum()), C.loc[C["plan"] == "N", "pnl"].sum()),
            "over": int(C["over_stop"].sum())}


def journal_rules(s: dict) -> list[tuple[str, str]]:
    """Rules drawn from the record, each with a way to check it (only where the record shows the problem)."""
    out = []
    if not s:
        return out
    if s["no_stop"][0]:
        out.append(("每筆交易進場前寫下停損價", f"檢核：沒設停損的交易數維持 0（目前 {s['no_stop'][0]} 筆）"))
    if s["over"]:
        out.append(("跌破停損當天收盤前出場", f"檢核：出場價低於停損 3% 以上的交易數維持 0（目前 {s['over']} 筆）"))
    if s["off_plan"][0] and s["off_plan"][1] < 0:
        out.append(("沒照計畫的交易先停一週再交易", f"檢核：沒照計畫的筆數逐月下降（目前 {s['off_plan'][0]} 筆，合計 {s['off_plan'][1]:,.0f}）"))
    if pd.notna(s["hold_loss"]) and pd.notna(s["hold_win"]) and s["hold_loss"] > s["hold_win"] * 1.5:
        out.append(("虧損部位持有天數不超過獲利部位的平均", f"檢核：賠錢交易平均持有 ≤ {s['hold_win']:.1f} 天（目前 {s['hold_loss']:.1f} 天）"))
    if s["worst"] >= 3:
        out.append((f"連續虧損 {s['worst']} 筆以上時，下一筆部位減半", "檢核：連虧後的下一筆股數 ≤ 平常的一半"))
    return out


# ---------------------------------------------------------------- holdings
def holdings_table(holds: list[dict], price: dict, names: dict, industry: dict, cash: float, p: dict) -> tuple[pd.DataFrame, float]:
    """Holdings with market value, P/L after selling costs, and weight. price: code → last close."""
    rows = []
    for h in holds:
        c = h["code"]
        px = float(h["px"]) if h.get("px") else price.get(c, np.nan)
        sh, cost = float(h["shares"]), float(h["cost"])
        mv = px * sh if pd.notna(px) else np.nan
        net = sell_net(c, px, sh, p) if pd.notna(px) else np.nan
        rows.append({"代號": c, "名稱": names.get(c, ""), "產業": h.get("ind") or industry.get(c, "其他"), "股數": sh, "現價": px,
                     "市值": mv, "成本": cost, "損益": net - cost, "報酬率": (net / cost - 1) * 100 if cost else np.nan})
    df = pd.DataFrame(rows)
    total = (df["市值"].sum() if len(df) else 0) + cash
    if len(df):
        df["權重"] = df["市值"] / total * 100 if total else np.nan
    return df, total


def risk(closes: pd.DataFrame, weights: dict, bench: str, tolerated: float, total: float) -> dict:
    """closes: date-indexed closes per code (plus the benchmark). Correlation, β to the benchmark,
    and the loss of a benchmark drop of 10% / 20% / 30% through each holding's β."""
    r = closes.pct_change().dropna(how="all")
    b = r[bench]
    betas = {c: r[c].cov(b) / b.var() for c in weights if c in r}
    port_beta = sum(betas.get(c, 1) * w for c, w in weights.items())
    stress = {f"大盤 -{x}%": -x / 100 * port_beta * total * sum(weights.values()) for x in (10, 20, 30)}
    return {"corr": r[[c for c in weights if c in r]].corr(), "beta": betas, "port_beta": port_beta, "stress": stress,
            "limit": -tolerated / 100 * total}


# ---------------------------------------------------------------- simulated trading
def taipei_now() -> datetime:
    return datetime.now(timezone(timedelta(hours=8)))


def order_day(now: datetime | None = None) -> date:
    """The trading day an order placed now is good for: today before 13:30 on a weekday, else the next weekday."""
    now = now or taipei_now()
    d = now.date()
    if d.weekday() >= 5 or now.hour * 60 + now.minute >= 13 * 60 + 30:
        d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def match(order: dict, bar: dict) -> float | None:
    """Fill price of an order on its day's bar (open, high, low), or None when it does not fill.
    Market orders fill at the open; a limit buy fills when the low reaches the limit (at the open if it opened below);
    a limit sell when the high reaches it."""
    if order["type"] == "市價":
        return bar["open"]
    lim = float(order["price"])
    if order["side"] == "買進" and bar["low"] <= lim:
        return min(lim, bar["open"])
    if order["side"] == "賣出" and bar["high"] >= lim:
        return max(lim, bar["open"])
    return None


@dataclass
class Book:
    positions: dict
    realized: float
    fills: list


def apply_fills(fills: list[dict], p: dict) -> Book:
    """Positions (shares, cost incl. fees) and realized P/L from a list of fills, oldest first (average-cost method)."""
    pos, realized = {}, 0.0
    for f in sorted(fills, key=lambda x: x["time"]):
        c, sh, px = f["code"], float(f["shares"]), float(f["price"])
        amt = sh * px
        q = pos.setdefault(c, {"shares": 0.0, "cost": 0.0})
        if f["side"] == "買進":
            q["shares"] += sh
            q["cost"] += amt + fee(amt, p)
        else:
            sh = min(sh, q["shares"])
            if sh <= 0:
                continue
            part = q["cost"] * sh / q["shares"]
            realized += sell_net(c, px, sh, p) - part
            q["shares"] -= sh
            q["cost"] -= part
            if q["shares"] <= 0:
                pos.pop(c)
    return Book(pos, realized, fills)
