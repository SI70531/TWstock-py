import plotly.graph_objects as go
import streamlit as st

from twstock import ui

st.title("總覽")

# ---------------------------------------------------------------- indices
INDICES = [("TAIEX", "加權指數 (TAIEX)"), ("TPEx", "櫃買指數 (TPEx)")]
cols = st.columns(len(INDICES))
for col, (code, label) in zip(cols, INDICES):
    with col:
        h = ui.load(ui.history, code, 200)
        if h is None or len(h) < 2:
            continue
        c, p = h["close"].iloc[-1], h["close"].iloc[-2]
        st.metric(label, ui.num(c), f"{c - p:+,.2f} ({ui.pct((c - p) / p * 100)})", delta_color="inverse")
        line = ui.UP if h["close"].iloc[-1] >= h["close"].iloc[0] else ui.DOWN
        fig = go.Figure(go.Scatter(x=h["date"], y=h["close"], mode="lines", line=dict(color=line, width=2),
                                   fill="tozeroy", fillcolor="rgba(255,138,61,0.08)"))
        fig.update_layout(height=220, margin=dict(l=0, r=0, t=10, b=0), yaxis=dict(range=[h["close"].min() * 0.98, h["close"].max() * 1.02]))
        st.plotly_chart(fig, width="stretch", key=f"idx_{code}")
        st.caption(f"{h['date'].iloc[-1]:%Y-%m-%d}")

# ---------------------------------------------------------------- institutional investors
st.subheader("三大法人買賣超（億元）")
mi = ui.load(ui.market_inst, 40)
if mi is not None:
    mi = mi.tail(15)
    fig = go.Figure()
    for who, colr in (("外資", ui.ORANGE), ("投信", ui.BLUE), ("自營商", ui.PURPLE)):
        fig.add_bar(x=mi["date"].dt.strftime("%m/%d"), y=mi[who] / 1e8, name=who, marker_color=colr)
    fig.update_layout(barmode="relative", height=300, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"))
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- rankings (listed stocks)
st.subheader("上市排行")
d = ui.load(ui.day_all)
if d is not None:
    d = d.dropna(subset=["close", "pct"])
    d = d[d["code"].str.len() == 4]   # ordinary shares only
    st.caption(f"資料日期 {d['date'].iloc[0] if len(d) else ''}")
    show = ["code", "name", "close", "pct", "volume"]
    names = {"code": "代號", "name": "名稱", "close": "收盤", "pct": "漲跌幅", "volume": "成交股數"}

    def table(df):
        df = df[show].rename(columns=names)
        return df.style.format({"收盤": "{:,.2f}", "漲跌幅": "{:+.2f}%", "成交股數": "{:,.0f}"}).map(ui.color_change, subset=["漲跌幅"])

    a, b, c = st.columns(3)
    with a:
        st.markdown("**漲幅**")
        st.dataframe(table(d.nlargest(15, "pct")), hide_index=True, width="stretch")
    with b:
        st.markdown("**跌幅**")
        st.dataframe(table(d.nsmallest(15, "pct")), hide_index=True, width="stretch")
    with c:
        st.markdown("**成交量**")
        st.dataframe(table(d.nlargest(15, "volume")), hide_index=True, width="stretch")

    up, down = int((d["pct"] > 0).sum()), int((d["pct"] < 0).sum())
    st.caption(f"上漲 {up} 家・下跌 {down} 家・平盤 {len(d) - up - down} 家")
