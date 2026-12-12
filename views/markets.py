import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twstock import consts, ui

st.title("市場")
t_etf, t_fo, t_ipo, t_world = st.tabs(["ETF", "期權", "新股與可轉債", "他國股市"])

with t_etf:
    info = ui.load(ui.stocks)
    mk = ui.load(ui.market)
    if info is not None and mk is not None:
        etf = info[info["industry"].astype(str).str.contains("ETF|受益證券")]["code"]
        d = mk[mk["code"].isin(etf)].dropna(subset=["close"])
        kind = st.segmented_control("分類", ["全部", "成交量", "槓桿反向", "債券型", "高股息"], default="全部", key="etfk") or "全部"
        x = d.copy()
        if kind == "槓桿反向":
            x = x[x["name"].str.contains("正2|反1|反|槓桿")]
        elif kind == "債券型":
            x = x[x["code"].str.endswith("B") | x["name"].str.contains("債")]
        elif kind == "高股息":
            x = x[x["name"].str.contains("高股息|高息|股息")]
        x = x.sort_values("volume", ascending=False)
        t = pd.DataFrame({"代號": x["code"], "名稱": x["name"], "收盤": x["close"], "漲跌幅": x["pct"], "成交量（張）": x["volume"] / 1000,
                          "成交值（億）": x["value"] / 1e8})
        st.caption(f"{len(t)} 檔・點一列打開個股分析")
        ui.click_table(t, {"收盤": "{:,.2f}", "漲跌幅": "{:+.2f}%", "成交量（張）": "{:,.0f}", "成交值（億）": "{:,.2f}"}, ["漲跌幅"], key="etf", height=480)
        st.subheader("ETF 規模與折溢價")
        pick = st.selectbox("ETF", t["代號"].tolist()[:200] or ["0050"], format_func=lambda c: f"{c} {ui.name_of(c)}")
        nav = ui.get("etf_nav", pick, quiet=True)
        if nav is None or nav.empty:
            st.warning("讀不到：還沒有這檔 ETF 的淨值紀錄（由 GitHub Actions 的 Daily data 工作每天累積）")
        else:
            fig = go.Figure(go.Bar(x=nav["day"], y=nav["units"], name="受益權單位數", marker_color=ui.BLUE))
            fig.add_trace(go.Scatter(x=nav["day"], y=nav["premium_pct"], name="折溢價 %", yaxis="y2", line=dict(color=ui.ORANGE)))
            fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False))
            ui.chart(ui.layout(fig, 320), "etfnav")

with t_fo:
    st.subheader("期貨商品")
    futs = [("TX", "臺指期"), ("MTX", "小臺指"), ("TE", "電子期"), ("TF", "金融期"), ("XIF", "非金電期"), ("GTF", "櫃買期")]
    cols = st.columns(3)
    for i, (fid, nm) in enumerate(futs):
        with cols[i % 3]:
            f = ui.get("futures_daily", fid, 60, quiet=True)
            if f is None or len(f) < 2:
                st.markdown(f"**{nm} ({fid})**")
                st.caption("讀不到")
                continue
            c, p = f["close"].iloc[-1], f["close"].iloc[-2]
            st.metric(f"{nm} ({fid})", ui.num(c, 0), f"{c - p:+,.0f} ({ui.pct((c - p) / p * 100)})",
                      delta_color="inverse" if ui.store.prefs()["up_red"] else "normal")
            st.caption(f"未平倉 {f['open_interest'].iloc[-1]:,.0f} 口・{f['date'].iloc[-1]:%m/%d}")
    st.caption("選擇權未平倉分布與 Put/Call Ratio 在「籌碼 → 選擇權」")
    if st.button("打開籌碼"):
        st.switch_page(st.session_state["_pages"]["chips"])

with t_ipo:
    st.subheader("新股申購")
    ui.no_server("新股申購（申購中、即將開始、近期抽籤）")
    st.subheader("可轉換公司債")
    ui.no_server("可轉換公司債")
    st.link_button("到證交所看公開申購公告", "https://www.twse.com.tw/zh/announcement/public.html")

with t_world:
    country = st.segmented_control("國家", list(consts.COUNTRIES), default="美國", key="country") or "美國"
    items = consts.COUNTRIES[country]
    if not items:
        st.warning(f"讀不到：FinMind 沒有{country}股市資料")
    else:
        cols = st.columns(5)
        for i, (fid, nm) in enumerate(items):
            with cols[i % 5]:
                h = ui.get("us_history", fid, 400, quiet=True)
                if h is None or len(h) < 2:
                    st.markdown(f"**{nm}**")
                    st.caption("讀不到")
                    continue
                c, p = h["close"].iloc[-1], h["close"].iloc[-2]
                st.metric(nm, ui.num(c), ui.pct((c - p) / p * 100), delta_color="inverse" if ui.store.prefs()["up_red"] else "normal")
                color = ui.up() if c >= h["close"].iloc[-60] else ui.down()
                fig = go.Figure(go.Scatter(x=h["date"].tail(60), y=h["close"].tail(60), line=dict(color=color, width=1.5)))
                fig.update_layout(height=90, margin=dict(l=0, r=0, t=0, b=0), xaxis=dict(visible=False), yaxis=dict(visible=False))
                ui.chart(fig, f"w_{fid}")
