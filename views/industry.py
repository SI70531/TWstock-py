import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from twstock import ui

st.title("產業")

mk = ui.load(ui.market)
info = ui.load(ui.stocks)
if mk is None or info is None:
    st.stop()
d = mk.dropna(subset=["close", "pct"])
d = d[d["code"].str.len() == 4].merge(info[["code", "industry"]], on="code", how="left")
d["industry"] = d["industry"].fillna("其他")
d = d[~d["industry"].isin(["ETF", "上櫃指數股票型基金(ETF)", "存託憑證", "Index", "大盤"])]

# ---------------------------------------------------------------- heat map + rotation + strength (one card on the original site)
st.subheader("類股熱力圖")
g = d.groupby("industry").apply(lambda x: pd.Series({
    "平均漲跌": x["pct"].mean(), "成交值": x["value"].sum(), "上漲": int((x["pct"] > 0).sum()),
    "下跌": int((x["pct"] < 0).sum()), "家數": len(x),
    "領漲": x.nlargest(1, "pct")["name"].iloc[0] if len(x) else ""}), include_groups=False).reset_index()
g["成交值"] = g["成交值"].fillna(0)
mode = st.radio("色塊大小", ["成交值", "家數"], horizontal=True)
fig = go.Figure(go.Treemap(labels=g["industry"] + "<br>" + g["平均漲跌"].map(ui.pct), parents=[""] * len(g),
                           values=g["成交值" if mode == "成交值" else "家數"].clip(lower=1),
                           marker=dict(colors=g["平均漲跌"], colorscale=[[0, ui.down()], [0.5, "#374151"], [1, ui.up()]], cmid=0, cmin=-4, cmax=4),
                           textinfo="label", hovertemplate="%{label}<extra></extra>"))
fig.update_layout(height=460, margin=dict(l=0, r=0, t=0, b=0))
ui.chart(fig, "ind_heat")
st.caption(f"資料日期 {d['date'].iloc[0] if len(d) else ''}・平均漲跌是產業內個股的簡單平均")

l, r = st.columns(2)
with l:
    st.subheader("產業強弱排行")
    rank = g.sort_values("平均漲跌", ascending=False)[["industry", "平均漲跌", "上漲", "下跌", "成交值", "領漲"]]
    rank["成交值"] = rank["成交值"] / 1e8
    ui.table(rank.rename(columns={"industry": "產業", "成交值": "成交值（億）"}),
             {"平均漲跌": "{:+.2f}%", "成交值（億）": "{:,.1f}"}, ["平均漲跌"], height=460)
with r:
    st.subheader("產業輪動")
    sh = ui.get("sector_history", (0, 5, 20), quiet=True)
    if sh is None:
        st.warning("讀不到：證交所沒有類股指數")
    else:
        now = sh[0][1].set_index("name")["close"]
        rot = pd.DataFrame({"今日": sh[0][1].set_index("name")["pct"]})
        for b, label in ((5, "5 日"), (20, "20 日")):
            if b in sh:
                rot[label] = (now / sh[b][1].set_index("name")["close"] - 1) * 100
        rot = rot.dropna().reset_index().rename(columns={"name": "類股"})
        rot = rot[rot["類股"].str.contains("類指數")]
        rot["類股"] = rot["類股"].str.replace("類指數", "", regex=False)
        if {"5 日", "20 日"} <= set(rot.columns):
            fig = px.scatter(rot, x="20 日", y="5 日", text="類股", color="今日", color_continuous_scale=[ui.down(), "#6b7280", ui.up()],
                             color_continuous_midpoint=0)
            fig.update_traces(textposition="top center", marker=dict(size=11))
            fig.add_hline(y=0, line=dict(color="#475569", dash="dot"))
            fig.add_vline(x=0, line=dict(color="#475569", dash="dot"))
            fig.update_layout(height=460, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="20 日漲跌 %", yaxis_title="5 日漲跌 %")
            ui.chart(fig, "rotation")
            st.caption("右上：中短期都強；左上：短期轉強；右下：短期轉弱；左下：都弱")
        else:
            ui.table(rot, {"今日": "{:+.2f}%"}, ["今日"])

# ---------------------------------------------------------------- valuation by industry
st.subheader("產業估值比較")
val = ui.get("twse_valuation", quiet=True)
if val is None:
    st.warning("讀不到：證交所沒有本益比資料")
else:
    v = d.merge(val, on="code")
    v = v[v["pe"] > 0]
    agg = v.groupby("industry").agg(家數=("code", "size"), 本益比中位數=("pe", "median"), 殖利率中位數=("yield", "median"),
                                    淨值比中位數=("pb", "median")).reset_index().rename(columns={"industry": "產業"})
    agg = agg[agg["家數"] >= 3].sort_values("本益比中位數")
    l2, r2 = st.columns([3, 2])
    with l2:
        fig = px.scatter(agg, x="本益比中位數", y="殖利率中位數", size="家數", text="產業", color="淨值比中位數", color_continuous_scale="Oranges")
        fig.update_traces(textposition="top center")
        fig.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0))
        ui.chart(fig, "ind_val")
    with r2:
        ui.table(agg, {"本益比中位數": "{:.1f}", "殖利率中位數": "{:.2f}%", "淨值比中位數": "{:.2f}"}, height=420)

# ---------------------------------------------------------------- one industry
st.subheader("產業成分股")
pick = st.selectbox("產業", sorted(d["industry"].unique()), index=sorted(d["industry"].unique()).index("半導體業") if "半導體業" in set(d["industry"]) else 0)
x = d[d["industry"] == pick].sort_values("pct", ascending=False)
x = x.assign(volume=x["volume"] / 1000)[["code", "name", "close", "pct", "volume"]].rename(
    columns={"code": "代號", "name": "名稱", "close": "收盤", "pct": "漲跌幅", "volume": "成交量（張）"})
ui.click_table(x, {"收盤": "{:,.2f}", "漲跌幅": "{:+.2f}%", "成交量（張）": "{:,.0f}"}, ["漲跌幅"], key="ind_members", height=400)
