import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twstock import ui

st.title("復盤")
t1, t2, t3 = st.tabs(["今日復盤", "判斷命中率", "每日預測對帳"])

with t1:
    mk = ui.load(ui.market)
    ti = ui.get("price_history", "TAIEX", 60, quiet=True)
    if mk is not None:
        d = mk[mk["code"].str.len() == 4].dropna(subset=["pct"])
        if ti is not None and len(ti) > 1:
            c, p = ti["close"].iloc[-1], ti["close"].iloc[-2]
            a, b, c_, d_ = st.columns(4)
            a.metric("加權指數", ui.num(c), ui.pct((c - p) / p * 100), delta_color="inverse" if ui.store.prefs()["up_red"] else "normal")
            b.metric("上漲／下跌家數", f"{int((d['pct'] > 0).sum())} / {int((d['pct'] < 0).sum())}")
            c_.metric("漲停／跌停", f"{int((d['pct'] >= 9.4).sum())} / {int((d['pct'] <= -9.4).sum())}")
            d_.metric("成交值（億）", ui.num(d["value"].sum() / 1e8, 0))
        st.subheader("漲跌分布")
        bins = [-100, -9, -6, -3, -0.0001, 0.0001, 3, 6, 9, 100]
        labels = ["≤-9%", "-9~-6", "-6~-3", "-3~0", "0", "0~3", "3~6", "6~9", "≥9%"]
        cnt = pd.cut(d["pct"], bins=bins, labels=labels).value_counts().reindex(labels)
        fig = go.Figure(go.Bar(x=labels, y=cnt.values, marker_color=[ui.down()] * 4 + [ui.GREY] + [ui.up()] * 4, text=cnt.values))
        ui.chart(ui.layout(fig, 280, legend=False), "dist")
        info = ui.load(ui.stocks, quiet=True)
        if info is not None:
            x = d.merge(info[["code", "industry"]], on="code")
            g = x.groupby("industry")["pct"].mean().sort_values()
            a, b = st.columns(2)
            with a:
                st.markdown("**最強產業**")
                ui.table(g.tail(5).iloc[::-1].reset_index().rename(columns={"industry": "產業", "pct": "平均漲跌"}), {"平均漲跌": "{:+.2f}%"}, ["平均漲跌"])
            with b:
                st.markdown("**最弱產業**")
                ui.table(g.head(5).reset_index().rename(columns={"industry": "產業", "pct": "平均漲跌"}), {"平均漲跌": "{:+.2f}%"}, ["平均漲跌"])
        mi = ui.get("market_inst_day", quiet=True)
        if mi:
            st.caption(f"三大法人 {mi['date']}：外資 {mi['外資']:+.1f} 億、投信 {mi['投信']:+.1f} 億、自營商 {mi['自營商']:+.1f} 億")
with t2:
    ui.no_server("判斷命中率（盤前／收盤分析的歷史判斷）")
with t3:
    ui.no_server("每日預測對帳")
