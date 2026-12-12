import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from twstock import indicators as ind
from twstock import parts, ui

st.title("個股分析")

PERIODS = {"3 個月": 90, "6 個月": 180, "1 年": 365, "3 年": 365 * 3, "5 年": 365 * 5}
WARMUP = 120   # extra days so the long averages already have values at the left edge

c1, c2, c3 = st.columns([2, 2, 3])
code = c1.text_input("股票代號", value=st.session_state.get("stock_code", "2330")).strip().upper()
st.session_state["stock_code"] = code
period = c2.selectbox("期間", list(PERIODS), index=2)
extra = c3.selectbox("副圖指標", ["MACD", "KD", "RSI", "乖離率"])
overlays = st.multiselect("主圖", ["MA5", "MA20", "MA60", "布林通道"], default=["MA5", "MA20", "MA60"], placeholder="不加")

if not code:
    st.stop()

h = ui.load(ui.history, code, PERIODS[period] + WARMUP)
if h is None:
    st.stop()

# indicators on the full series, then cut the warm-up away
h["MA5"], h["MA20"], h["MA60"] = ind.sma(h["close"], 5), ind.sma(h["close"], 20), ind.sma(h["close"], 60)
bb = ind.bollinger(h["close"])
m = ind.macd(h["close"])
k = ind.kd(h)
h["RSI"], h["BIAS"] = ind.rsi(h["close"]), ind.bias(h["close"])
start = h["date"].iloc[-1] - pd.Timedelta(days=PERIODS[period])
v = h["date"] >= start
hv, bbv, mv, kv = h[v], bb[v], m[v], k[v]

# ---------------------------------------------------------------- header
last, prev = h.iloc[-1], h.iloc[-2]
chg = last["close"] - prev["close"]
name = ui.name_of(code)
a, b, c, d, e, f = st.columns([2, 1, 1, 1, 1, 1])
a.metric(f"{code} {name}", ui.num(last["close"]), f"{chg:+,.2f} ({ui.pct(chg / prev['close'] * 100)})", delta_color="inverse" if ui.store.prefs().get("up_red", True) else "normal")
b.metric("最高", ui.num(last["high"]))
c.metric("最低", ui.num(last["low"]))
d.metric("成交量（張）", ui.num(last["volume"] / 1000, 0))
e.metric("RSI(14)", ui.num(last["RSI"]))
f.metric("K / D", f"{k['K'].iloc[-1]:.0f} / {k['D'].iloc[-1]:.0f}")
st.caption(f"{last['date']:%Y-%m-%d}")

# ---------------------------------------------------------------- chart
fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.6, 0.15, 0.25], vertical_spacing=0.02)
fig.add_trace(go.Candlestick(x=hv["date"], open=hv["open"], high=hv["high"], low=hv["low"], close=hv["close"], name="K 線",
                             increasing=dict(line_color=ui.up(), fillcolor=ui.up()), decreasing=dict(line_color=ui.down(), fillcolor=ui.down())),
              row=1, col=1)
for ma, colr in (("MA5", "#facc15"), ("MA20", ui.BLUE), ("MA60", ui.PURPLE)):
    if ma in overlays:
        fig.add_trace(go.Scatter(x=hv["date"], y=hv[ma], name=ma, line=dict(color=colr, width=1.2)), row=1, col=1)
if "布林通道" in overlays:
    for col_, dash in (("upper", "dot"), ("mid", "dash"), ("lower", "dot")):
        fig.add_trace(go.Scatter(x=hv["date"], y=bbv[col_], name=f"BB {col_}", line=dict(color="#94a3b8", width=1, dash=dash)), row=1, col=1)

vol_colors = [ui.up() if c_ >= o_ else ui.down() for c_, o_ in zip(hv["close"], hv["open"])]
fig.add_trace(go.Bar(x=hv["date"], y=hv["volume"] / 1000, marker_color=vol_colors, name="成交量（張）", showlegend=False), row=2, col=1)

if extra == "MACD":
    fig.add_trace(go.Bar(x=hv["date"], y=mv["OSC"], marker_color=[ui.up() if x >= 0 else ui.down() for x in mv["OSC"].fillna(0)], name="OSC"), row=3, col=1)
    fig.add_trace(go.Scatter(x=hv["date"], y=mv["DIF"], name="DIF", line=dict(color=ui.ORANGE, width=1.2)), row=3, col=1)
    fig.add_trace(go.Scatter(x=hv["date"], y=mv["MACD"], name="MACD", line=dict(color=ui.BLUE, width=1.2)), row=3, col=1)
elif extra == "KD":
    fig.add_trace(go.Scatter(x=hv["date"], y=kv["K"], name="K", line=dict(color=ui.ORANGE, width=1.2)), row=3, col=1)
    fig.add_trace(go.Scatter(x=hv["date"], y=kv["D"], name="D", line=dict(color=ui.BLUE, width=1.2)), row=3, col=1)
    for y_ in (20, 80):
        fig.add_hline(y=y_, line=dict(color="#475569", dash="dot", width=1), row=3, col=1)
elif extra == "RSI":
    fig.add_trace(go.Scatter(x=hv["date"], y=hv["RSI"], name="RSI", line=dict(color=ui.ORANGE, width=1.2)), row=3, col=1)
    for y_ in (30, 70):
        fig.add_hline(y=y_, line=dict(color="#475569", dash="dot", width=1), row=3, col=1)
else:
    fig.add_trace(go.Scatter(x=hv["date"], y=hv["BIAS"], name="乖離率 (20)", line=dict(color=ui.ORANGE, width=1.2)), row=3, col=1)
    fig.add_hline(y=0, line=dict(color="#475569", dash="dot", width=1), row=3, col=1)

fig.update_layout(height=680, margin=dict(l=0, r=0, t=10, b=0), xaxis_rangeslider_visible=False,
                  legend=dict(orientation="h", y=1.02), hovermode="x unified")
fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- cards under the chart
tabs = st.tabs(["基本面與籌碼", "深度資料", "股利與填息", "比較", "新聞與公告", "權證", "研究工具"])
with tabs[0]:
    left, right = st.columns([1, 2])
    with left:
        st.subheader("估值")
        val = ui.get("twse_valuation", quiet=True)
        row = val[val["code"] == code] if val is not None else None
        if row is None or row.empty:
            st.info("沒有資料（只有上市股票）")
        else:
            r = row.iloc[0]
            x, y, z = st.columns(3)
            x.metric("本益比", ui.num(r["pe"]))
            y.metric("殖利率", f"{ui.num(r['yield'])}%")
            z.metric("股價淨值比", ui.num(r["pb"]))
        mg = ui.get("margin", quiet=True)
        if mg is not None:
            m = mg[2][mg[2]["code"] == code]
            if len(m):
                m = m.iloc[0]
                st.subheader("融資融券")
                a1, a2 = st.columns(2)
                a1.metric("融資餘額（張）", ui.num(m["融資餘額"], 0), ui.signed(m["融資增減"]), delta_color="off")
                a2.metric("融券餘額（張）", ui.num(m["融券餘額"], 0), ui.signed(m["融券增減"]), delta_color="off")
                st.caption(f"券資比 {ui.num(m['券資比'], 1)}%・{mg[0]}")
        fl = ui.get("flags", quiet=True)
        if fl is not None and code in set(fl["code"]):
            f = fl[fl["code"] == code].iloc[0]
            st.error(f"{f['kind']}股：{f['info']}" + ("。交易受限制，下單前先確認撮合方式與是否要預收款券。" if f["kind"] == "處置" else ""))
        parts.add_to_watchlist(code)
    with right:
        st.subheader("三大法人買賣超（張）")
        it = ui.load(ui.inst, code, 30)
        if it is not None:
            show = it.tail(10).copy()
            show["日期"] = show["date"].dt.strftime("%m/%d")
            for col_ in ("外資", "投信", "自營商", "合計"):
                show[col_] = show[col_] / 1000
            ui.table(show[["日期", "外資", "投信", "自營商", "合計"]].iloc[::-1], {c_: "{:+,.0f}" for c_ in ("外資", "投信", "自營商", "合計")},
                     ["外資", "投信", "自營商", "合計"])
with tabs[1]:
    parts.deep(code)
with tabs[2]:
    parts.dividend_fill(code)
with tabs[3]:
    parts.compare(code)
with tabs[4]:
    parts.news(code)
with tabs[5]:
    parts.warrants(code)
with tabs[6]:
    tool = st.segmented_control("研究工具", list(parts.TOOLS), default="技術情境", key="stool") or "技術情境"
    parts.TOOLS[tool](code)
