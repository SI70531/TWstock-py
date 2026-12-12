import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twstock import consts, store, ui, watchlist

st.title("總覽")


def spark(df: pd.DataFrame, key: str, h: int = 120):
    color = ui.up() if df["close"].iloc[-1] >= df["close"].iloc[0] else ui.down()
    fig = go.Figure(go.Scatter(x=df["date"], y=df["close"], mode="lines", line=dict(color=color, width=1.8)))
    lo, hi = df["close"].min(), df["close"].max()
    fig.update_layout(height=h, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                      yaxis=dict(range=[lo - (hi - lo) * 0.1, hi + (hi - lo) * 0.1], visible=False),
                      xaxis=dict(tickformat="%m/%d", nticks=4))
    ui.chart(fig, key)


def card(label: str, df, key: str, digits: int = 2):
    if df is None or len(df) < 2:
        st.markdown(f"**{label}**")
        st.caption("讀不到")
        return
    c, p = df["close"].iloc[-1], df["close"].iloc[-2]
    st.metric(label, ui.num(c, digits), f"{c - p:+,.{digits}f} ({ui.pct((c - p) / p * 100)})",
              delta_color="inverse" if store.prefs().get("up_red", True) else "normal")
    spark(df.tail(120), key)
    st.caption(f"{df['date'].iloc[-1]:%Y-%m-%d}")


# ---------------------------------------------------------------- 8 index cards
st.subheader("指數")
tw = [("TAIEX", "加權指數 (TAIEX)", ("price_history", "TAIEX", 400)),
      ("TX", "台指期 (TX)", ("futures_daily", "TX", 400)),
      ("TPEx", "櫃買指數 (TPEx)", ("price_history", "TPEx", 400)),
      ("TE", "電子期 (TE)", ("futures_daily", "TE", 400))]
us = [(fid, f"{name} ({ab})", ("us_history", fid, 400)) for fid, ab, name in consts.US_INDICES]
frames = {}
for row in (tw, us):
    cols = st.columns(4)
    for col, (k, label, args) in zip(cols, row):
        with col:
            frames[k] = ui.get(*args, quiet=True)
            card(label, frames[k], f"idx_{k}")

# ---------------------------------------------------------------- futures / spot spread
st.subheader("期現貨價差")
tx, ti = frames.get("TX"), frames.get("TAIEX")
if tx is None or ti is None:
    st.warning("讀不到：台指期或加權指數沒有資料")
else:
    rng = st.radio("期間", ["一個月", "三個月", "一年"], horizontal=True, label_visibility="collapsed")
    n = {"一個月": 22, "三個月": 66, "一年": 250}[rng]
    sp = tx.merge(ti, on="date", suffixes=("_f", "_s")).tail(n)
    sp["價差"] = sp["close_f"] - sp["close_s"]
    l, r = st.columns([3, 1])
    with l:
        ui.bars_signed(sp["date"], sp["價差"], "價差", h=260, key="spread")
    with r:
        last = sp.iloc[-1]
        st.metric("最新價差（點）", ui.signed(last["價差"], 2), "正價差" if last["價差"] > 0 else "逆價差", delta_color="off")
        st.metric("期間平均", ui.signed(sp["價差"].mean(), 2))
        st.caption(f"{last['date']:%Y-%m-%d}・台指期近月收盤 − 加權指數收盤")

# ---------------------------------------------------------------- market chips temperature
st.subheader("大盤籌碼溫度")
left, right = st.columns([2, 3])
with left:
    mi = ui.get("market_inst_day", quiet=True)
    mg = ui.get("margin", quiet=True)
    if mi is None and mg is None:
        st.warning("讀不到：證交所沒有法人或融資資料")
    else:
        m = None
        if mi:
            st.caption(f"三大法人（億元）・{mi['date']}")
            a, b, c = st.columns(3)
            for col, k in zip((a, b, c), ("外資", "投信", "自營商")):
                col.metric(k, ui.signed(mi[k], 1))
        if mg:
            d, tot, _ = mg
            st.caption(f"融資融券・{d}")
            a, b = st.columns(2)
            m, s = tot.get("融資金額"), tot.get("融券")
            if m:
                a.metric("融資餘額（億）", ui.num(m["now"] / 1e5, 1), f"{(m['now'] - m['prev']) / 1e5:+,.2f}", delta_color="off")
            if s:
                b.metric("融券（張）", ui.num(s["now"], 0), f"{s['now'] - s['prev']:+,.0f}", delta_color="off")
        if mi and m:
            score = (1 if mi["外資"] > 0 else -1) + (1 if mi["投信"] > 0 else -1) + (1 if m["now"] < m["prev"] else -1)
            label = {3: "偏熱：法人買、融資減", 1: "略偏多", -1: "略偏空", -3: "偏冷：法人賣、融資增"}.get(score, "中性")
            st.info(f"溫度：{label}（外資、投信、融資增減三項各算一分）")
with right:
    hist = ui.get("market_institutional", 60, quiet=True)
    if hist is not None and len(hist):
        h = hist.tail(20)
        fig = go.Figure()
        for who, colr in (("外資", ui.ORANGE), ("投信", ui.BLUE), ("自營商", ui.PURPLE)):
            fig.add_bar(x=h["date"].dt.strftime("%m/%d"), y=h[who] / 1e8, name=who, marker_color=colr)
        fig.add_trace(go.Scatter(x=h["date"].dt.strftime("%m/%d"), y=h["合計"] / 1e8, name="合計", line=dict(color="#e5e7eb", width=1.5)))
        fig.update_layout(barmode="relative", title="三大法人買賣超（億元，近 20 日）")
        ui.chart(ui.layout(fig, 300), "inst_hist")

# ---------------------------------------------------------------- the board
st.subheader("盤後看板")
mk = ui.load(ui.market)
if mk is not None:
    d = mk.dropna(subset=["close", "pct"])
    d = d[d["code"].str.len() == 4]
    show = {"code": "代號", "name": "名稱", "close": "收盤", "pct": "漲跌幅", "volume": "成交量（張）"}

    def t(df):
        x = df[list(show)].rename(columns=show)
        x["成交量（張）"] = x["成交量（張）"] / 1000
        return x

    fmt = {"收盤": "{:,.2f}", "漲跌幅": "{:+.2f}%", "成交量（張）": "{:,.0f}"}
    a, b, c = st.columns(3)
    with a:
        st.markdown("**漲幅排行**")
        ui.click_table(t(d.nlargest(10, "pct")), fmt, ["漲跌幅"], key="b_up")
    with b:
        st.markdown("**跌幅排行**")
        ui.click_table(t(d.nsmallest(10, "pct")), fmt, ["漲跌幅"], key="b_dn")
    with c:
        st.markdown("**成交量前 10**")
        ui.click_table(t(d.nlargest(10, "volume")), fmt, ["漲跌幅"], key="b_vol")
    up_n, dn_n = int((d["pct"] > 0).sum()), int((d["pct"] < 0).sum())
    lim_up, lim_dn = int((d["pct"] >= 9.4).sum()), int((d["pct"] <= -9.4).sum())
    st.caption(f"資料日期 {d['date'].iloc[0] if len(d) else ''}・上漲 {up_n} 家（漲停 {lim_up}）・下跌 {dn_n} 家（跌停 {lim_dn}）・平盤 {len(d) - up_n - dn_n} 家")

    l, r = st.columns(2)
    with l:
        st.markdown("**自選股熱力圖**")
        mine = d[d["code"].isin(watchlist.all_codes())]
        if mine.empty:
            st.info("沒有資料")
        else:
            fig = go.Figure(go.Treemap(labels=mine["name"] + "<br>" + mine["pct"].map(ui.pct), parents=[""] * len(mine),
                                       values=mine["value"].fillna(1).clip(lower=1),
                                       marker=dict(colors=mine["pct"], colorscale=[[0, ui.down()], [0.5, "#374151"], [1, ui.up()]],
                                                   cmid=0, cmin=-5, cmax=5), textinfo="label"))
            fig.update_layout(height=320, margin=dict(l=0, r=0, t=0, b=0))
            ui.chart(fig, "heat_mine")
    with r:
        st.markdown("**注意股・處置股**")
        fl = ui.get("flags", quiet=True)
        if fl is None:
            st.warning("讀不到：證交所沒有注意股與處置股資料")
        elif fl.empty:
            st.info("今天沒有上市股票被列入。")
        else:
            st.caption(f"處置 {int((fl['kind'] == '處置').sum())}・注意 {int((fl['kind'] == '注意').sum())}")
            x = fl.rename(columns={"code": "代號", "name": "名稱", "kind": "類別", "info": "說明"}).sort_values("類別", ascending=False)
            ui.click_table(x, key="flags", height=290)

st.subheader("大盤成交金額")
fm = ui.get("market_turnover", 3, quiet=True)
if fm is None:
    st.warning("讀不到：證交所沒有成交資料")
else:
    fig = go.Figure(go.Bar(x=fm["date"], y=fm["成交金額"], name="成交金額（億）", marker_color=ui.BLUE))
    fig.add_trace(go.Scatter(x=fm["date"], y=fm["TAIEX"], name="加權指數", yaxis="y2", line=dict(color=ui.ORANGE)))
    fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False))
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    ui.chart(ui.layout(fig, 300), "turnover")
