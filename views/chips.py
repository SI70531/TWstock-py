import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twstock import data, ui

st.title("籌碼")
tab_inst, tab_margin, tab_fut, tab_opt = st.tabs(["三大法人", "融資融券", "期貨籌碼", "選擇權"])
LOT = {"外資": "外資", "投信": "投信", "自營商": "自營商", "三大法人": "合計"}

with tab_inst:
    st.subheader("三大法人買賣超（億元）")
    hist = ui.get("market_institutional", 90, quiet=True)
    if hist is None:
        st.warning("讀不到：沒有法人資料")
    else:
        n = st.select_slider("天數", [10, 20, 40, 60], value=20)
        h = hist.tail(n)
        fig = go.Figure()
        for who, colr in (("外資", ui.ORANGE), ("投信", ui.BLUE), ("自營商", ui.PURPLE)):
            fig.add_bar(x=h["date"].dt.strftime("%m/%d"), y=h[who] / 1e8, name=who, marker_color=colr)
        fig.update_layout(barmode="group")
        ui.chart(ui.layout(fig, 300), "mi_bars")
        cum = h[["外資", "投信", "自營商"]].cumsum() / 1e8
        cum["date"] = h["date"]
        ui.line_chart(cum, "date", ["外資", "投信", "自營商"], h=240, title=f"近 {n} 日累計（億元）", key="mi_cum")

    st.subheader("法人買賣超排行（張）")
    got = ui.get("inst_by_stock", quiet=True)
    if got is None:
        st.warning("讀不到：證交所沒有法人資料")
    else:
        day, t = got
        who = st.segmented_control("法人", list(LOT), default="三大法人", key="inst_who") or "三大法人"
        col = LOT[who]
        fmt = {c: "{:+,.0f}" for c in ("外資", "投信", "自營商", "合計")}
        x = t[t["code"].str.len() == 4].rename(columns={"code": "代號", "name": "名稱"})
        a, b = st.columns(2)
        with a:
            st.markdown(f"**{who}買超**")
            ui.click_table(x.nlargest(20, col), fmt, list(fmt), key="ib")
        with b:
            st.markdown(f"**{who}賣超**")
            ui.click_table(x.nsmallest(20, col), fmt, list(fmt), key="is")
        st.caption(f"資料日期 {day}・證交所 T86・外資不含外資自營商")

    st.subheader("法人連續買賣超")
    st.caption("讀取最近 10 個交易日的 T86（每天一次查詢，第一次比較久）")
    if st.toggle("讀取連續買賣超", key="streak_on"):
        sk = ui.get("inst_streak", 10)
        if sk is not None:
            sk["外資連續"] = sk.apply(lambda r: data.streak_count(r, "f_"), axis=1)
            sk["投信連續"] = sk.apply(lambda r: data.streak_count(r, "t_"), axis=1)
            fcols = [c for c in sk.columns if c.startswith("f_")]
            tcols = [c for c in sk.columns if c.startswith("t_")]
            sk["外資累計"] = sk[fcols].sum(axis=1)
            sk["投信累計"] = sk[tcols].sum(axis=1)
            sk = sk[sk["code"].str.len() == 4].rename(columns={"code": "代號", "name": "名稱"})
            show = ["代號", "名稱", "外資連續", "外資累計", "投信連續", "投信累計"]
            fmt = {"外資累計": "{:+,.0f}", "投信累計": "{:+,.0f}", "外資連續": "{:+d}", "投信連續": "{:+d}"}
            a, b = st.columns(2)
            with a:
                st.markdown("**外資連續買超（天數）**")
                ui.click_table(sk.sort_values(["外資連續", "外資累計"], ascending=False).head(20)[show], fmt, show[2:], key="sf")
            with b:
                st.markdown("**投信連續買超（天數）**")
                ui.click_table(sk.sort_values(["投信連續", "投信累計"], ascending=False).head(20)[show], fmt, show[2:], key="st")
            st.caption(f"{len(fcols)} 個交易日・正數為連續買超天數，負數為連續賣超")

with tab_margin:
    got = ui.get("margin", quiet=True)
    if got is None:
        st.warning("讀不到：證交所沒有融資融券資料")
    else:
        day, tot, per = got
        a, b, c = st.columns(3)
        if "融資金額" in tot:
            m = tot["融資金額"]
            a.metric("融資餘額（億元）", ui.num(m["now"] / 1e5, 2), f"{(m['now'] - m['prev']) / 1e5:+,.2f}", delta_color="off")
        if "融資" in tot:
            m = tot["融資"]
            b.metric("融資（張）", ui.num(m["now"], 0), f"{m['now'] - m['prev']:+,.0f}", delta_color="off")
        if "融券" in tot:
            m = tot["融券"]
            c.metric("融券（張）", ui.num(m["now"], 0), f"{m['now'] - m['prev']:+,.0f}", delta_color="off")
        st.caption(f"資料日期 {day}")
        st.subheader("融資融券增減排行（張）")
        kind = st.segmented_control("排行", ["融資增加", "融資減少", "融券增加", "融券減少", "券資比"], default="融資增加", key="mg_kind") or "融資增加"
        col, asc = {"融資增加": ("融資增減", False), "融資減少": ("融資增減", True), "融券增加": ("融券增減", False),
                    "融券減少": ("融券增減", True), "券資比": ("券資比", False)}[kind]
        x = per[per["code"].str.len() == 4]
        if kind == "券資比":
            x = x[x["融資餘額"] >= 1000]
        x = x.sort_values(col, ascending=asc).head(30).rename(columns={"code": "代號", "name": "名稱"})
        ui.click_table(x, {"融資餘額": "{:,.0f}", "融資增減": "{:+,.0f}", "融券餘額": "{:,.0f}", "融券增減": "{:+,.0f}", "券資比": "{:.1f}%"},
                       ["融資增減", "融券增減"], key="mg_rank", height=520)
        if kind == "券資比":
            st.caption("只列融資餘額 1,000 張以上")

        st.subheader("借券賣出餘額增減（張）")
        lb = ui.get("lending", quiet=True)
        if lb is None:
            st.warning("讀不到：證交所沒有借券資料")
        else:
            lb["增減"] = lb["借券今日餘額"] - lb["借券前日餘額"]
            lb = lb.merge(per[["code", "name"]], on="code", how="left").rename(columns={"code": "代號", "name": "名稱"})
            a, b = st.columns(2)
            fmt = {"借券前日餘額": "{:,.0f}", "借券今日餘額": "{:,.0f}", "增減": "{:+,.0f}"}
            with a:
                st.markdown("**增加最多**")
                ui.click_table(lb.nlargest(15, "增減"), fmt, ["增減"], key="lb_up")
            with b:
                st.markdown("**減少最多**")
                ui.click_table(lb.nsmallest(15, "增減"), fmt, ["增減"], key="lb_dn")

with tab_fut:
    st.subheader("期貨三大法人淨未平倉（口）")
    code = st.segmented_control("商品", ["TX", "MTX", "TE", "TF"], default="TX", key="fut_code",
                                format_func={"TX": "臺指期", "MTX": "小臺指", "TE": "電子期", "TF": "金融期"}.get) or "TX"
    fi = ui.get("futures_institutional", code, 90, quiet=True)
    if fi is None:
        st.warning("讀不到：沒有期貨法人資料")
    else:
        cols = [c for c in ("外資", "投信", "自營商") if c in fi]
        last = fi.iloc[-1]
        ms = st.columns(len(cols))
        for m, c in zip(ms, cols):
            prev = fi[c].iloc[-2] if len(fi) > 1 else float("nan")
            m.metric(c, ui.num(last[c], 0), ui.signed(last[c] - prev), delta_color="off")
        ui.line_chart(fi, "date", cols, h=300, key="fut_oi")
        st.caption(f"資料日期 {last['date']:%Y-%m-%d}・多方未平倉 − 空方未平倉")
    fd = ui.get("futures_daily", code, 120, quiet=True)
    if fd is not None:
        fig = go.Figure(go.Candlestick(x=fd["date"], open=fd["open"], high=fd["high"], low=fd["low"], close=fd["close"],
                                       increasing=dict(line_color=ui.up(), fillcolor=ui.up()), decreasing=dict(line_color=ui.down(), fillcolor=ui.down()), name=code))
        fig.add_trace(go.Scatter(x=fd["date"], y=fd["open_interest"], name="未平倉量", yaxis="y2", line=dict(color=ui.BLUE, width=1.2)))
        fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False), xaxis_rangeslider_visible=False)
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        ui.chart(ui.layout(fig, 360), "fut_k")

with tab_opt:
    l, r = st.columns(2)
    with l:
        st.subheader("買賣權比（Put/Call Ratio）")
        pc = ui.get("put_call_ratio", 45, quiet=True)
        if pc is None:
            st.warning("讀不到：沒有選擇權資料")
        else:
            a, b = st.columns(2)
            a.metric("未平倉比", f"{pc['未平倉比'].iloc[-1]:.1f}%")
            b.metric("成交量比", f"{pc['成交量比'].iloc[-1]:.1f}%")
            ui.line_chart(pc, "date", ["未平倉比", "成交量比"], h=300, key="pcr")
            st.caption("賣權 ÷ 買權 × 100。未平倉比高代表賣權部位多（常被視為支撐較強），僅供參考")
    with r:
        st.subheader("臺指選擇權未平倉分布")
        got = ui.get("options_oi", 10, quiet=True)
        if got is None:
            st.warning("讀不到：沒有選擇權資料")
        else:
            day, oi = got
            spot = None
            ti = ui.get("price_history", "TAIEX", 20, quiet=True)
            if ti is not None:
                spot = ti["close"].iloc[-1]
                oi = oi[(oi["strike"] > spot * 0.9) & (oi["strike"] < spot * 1.1)]   # near the money only
            fig = go.Figure()
            fig.add_bar(y=oi["strike"], x=oi["call_oi"], name="買權未平倉", orientation="h", marker_color=ui.up())
            fig.add_bar(y=oi["strike"], x=-oi["put_oi"], name="賣權未平倉", orientation="h", marker_color=ui.down())
            if spot:
                fig.add_hline(y=spot, line=dict(color=ui.ORANGE, dash="dash"), annotation_text=f"加權 {spot:,.0f}")
            fig.update_layout(barmode="overlay", height=520, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"))
            ui.chart(fig, "oi_dist")
            if len(oi):
                st.caption(f"{day}・到期月 {oi.attrs.get('expiry', '')}・壓力（買權最大）{oi.loc[oi['call_oi'].idxmax(), 'strike']:,.0f}・"
                           f"支撐（賣權最大）{oi.loc[oi['put_oi'].idxmax(), 'strike']:,.0f}・只看價平上下 10%")
_ = pd
