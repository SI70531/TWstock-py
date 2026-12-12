import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twstock import consts, store, ui, watchlist

st.title("股票")
t_list, t_screen, t_rev, t_group, t_rank, t_div = st.tabs(["清單", "選股", "營收", "族群", "排行", "除權息"])
FMT = {"收盤": "{:,.2f}", "漲跌": "{:+,.2f}", "漲跌幅": "{:+.2f}%", "成交量（張）": "{:,.0f}"}


def quotes(codes):
    """Latest close of each code: from the market list when it has it, else the stock's own daily prices."""
    rows = []
    mk = ui.load(ui.market, quiet=True)
    m = mk.set_index("code") if mk is not None else None
    names = ui.names()
    for c in codes:
        if m is not None and c in m.index and pd.notna(m.loc[c, "close"]):
            r = m.loc[c]
            rows.append({"代號": c, "名稱": r["name"], "收盤": r["close"], "漲跌": r["change"], "漲跌幅": r["pct"],
                         "成交量（張）": r["volume"] / 1000, "日期": str(r["date"])})
            continue
        try:
            q = ui.quote(c)
            rows.append({"代號": c, "名稱": names.get(c, ""), "收盤": q["close"], "漲跌": q["change"], "漲跌幅": q["pct"],
                         "成交量（張）": None, "日期": f"{q['date']:%Y-%m-%d}"})
        except Exception as e:   # noqa: BLE001
            rows.append({"代號": c, "名稱": names.get(c, ""), "收盤": None, "漲跌": None, "漲跌幅": None, "成交量（張）": None, "日期": f"讀不到：{e}"})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 清單
with t_list:
    lists = watchlist.load()
    names = watchlist.NAMES + ["強勢股"]
    which = st.segmented_control("清單", names, default="自選1", key="wl") or "自選1"
    if which == "強勢股":
        mk = ui.load(ui.market)
        if mk is not None:
            d = mk[(mk["code"].str.len() == 4) & (mk["volume"] >= 1e6)].dropna(subset=["pct"])
            x = d.nlargest(30, "pct")
            x = pd.DataFrame({"代號": x["code"], "名稱": x["name"], "收盤": x["close"], "漲跌": x["change"], "漲跌幅": x["pct"],
                              "成交量（張）": x["volume"] / 1000})
            st.caption("當日漲幅最大、成交量 1,000 張以上的 30 檔")
            ui.click_table(x, FMT, ["漲跌", "漲跌幅"], key="strong", height=560)
    else:
        with st.form(f"add_{which}", clear_on_submit=True, border=False):
            c1, c2 = st.columns([5, 1])
            code = c1.text_input("股票代號", label_visibility="collapsed", placeholder="輸入股票代號，例如 2330")
            if c2.form_submit_button("加入", width="stretch") and code:
                if watchlist.add(which, code):
                    st.rerun()
                st.toast(f"{code.strip()} 已在{which}")
        codes = lists[which]
        if not codes:
            st.info("沒有資料")
        else:
            df = quotes(codes)
            ui.click_table(df, FMT, ["漲跌", "漲跌幅"], key=f"wl_{which}")
            c1, c2 = st.columns([4, 1])
            pick = c1.selectbox("移除", codes, label_visibility="collapsed", format_func=lambda c: f"{c} {ui.name_of(c)}", key=f"rm_{which}")
            if c2.button("移除", width="stretch", key=f"rmb_{which}"):
                watchlist.remove(which, pick)
                st.rerun()
            st.caption("點一列打開個股分析")

# ---------------------------------------------------------------- 選股
with t_screen:
    d = ui.load(ui.day_all)
    val = ui.get("twse_valuation", quiet=True)
    if d is not None and val is not None:
        df = d.merge(val, on="code", how="left")
        df = df[df["code"].str.len() == 4].dropna(subset=["close"])
        info = ui.load(ui.stocks, quiet=True)
        if info is not None:
            df = df.merge(info[["code", "industry"]], on="code", how="left")
        PRESETS = {
            "不限": {}, "高殖利率": {"yld": 5.0, "pe": (0.0, 20.0), "vol": 500},
            "低本益比": {"pe": (0.0, 12.0), "vol": 500}, "價值股": {"pe": (0.0, 15.0), "pb": 1.5, "yld": 3.0},
            "強勢放量": {"chg": (3.0, 10.0), "vol": 3000},
        }
        saved = store.get("screens", {}) or {}
        c0, c00 = st.columns([3, 2])
        preset = c0.segmented_control("內建策略", list(PRESETS), default="不限", key="preset") or "不限"
        mine = c00.selectbox("我的條件", ["—"] + list(saved), key="mine_screen")
        base = {"pe": (0.0, 100.0), "yld": 0.0, "pb": 10.0, "vol": 0, "price": (0.0, 3000.0), "chg": (-10.0, 10.0), "inds": []}
        cur = {**base, **PRESETS[preset], **(saved.get(mine, {}) if mine != "—" else {})}
        k = f"{preset}-{mine}"
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns(4)
            pe = c1.slider("本益比", 0.0, 100.0, tuple(cur["pe"]), step=0.5, key=f"pe{k}")
            yld = c2.slider("殖利率 ≥ (%)", 0.0, 15.0, float(cur["yld"]), step=0.5, key=f"y{k}")
            pb = c3.slider("股價淨值比 ≤", 0.0, 10.0, float(cur["pb"]), step=0.1, key=f"pb{k}")
            vol = c4.number_input("成交量 ≥（張）", 0, 1_000_000, int(cur["vol"]), step=100, key=f"v{k}")
            c5, c6, c7 = st.columns([2, 2, 3])
            price = c5.slider("股價", 0.0, 3000.0, tuple(cur["price"]), step=10.0, key=f"p{k}")
            chg = c6.slider("當日漲跌幅 (%)", -10.0, 10.0, tuple(cur["chg"]), step=0.5, key=f"c{k}")
            inds = c7.multiselect("產業", sorted(df["industry"].dropna().unique()) if "industry" in df else [], default=cur["inds"],
                                  placeholder="全部產業", key=f"i{k}")
        mask = (df["pe"].between(*pe) & (df["pe"] > 0 if pe[0] > 0 or pe[1] < 100 else True) & (df["yield"].fillna(0) >= yld)
                & ((df["pb"] <= pb) | (pb >= 10)) & (df["volume"] / 1000 >= vol) & df["close"].between(*price) & df["pct"].between(*chg))
        if inds:
            mask &= df["industry"].isin(inds)
        res = df[mask].copy()
        sort = st.radio("排序", ["殖利率", "本益比", "股價淨值比", "漲跌幅", "成交量"], horizontal=True)
        key_ = {"殖利率": ("yield", False), "本益比": ("pe", True), "股價淨值比": ("pb", True), "漲跌幅": ("pct", False), "成交量": ("volume", False)}[sort]
        res = res.sort_values(key_[0], ascending=key_[1])
        cols = {"code": "代號", "name": "名稱", "industry": "產業", "close": "收盤", "pct": "漲跌幅", "pe": "本益比",
                "yield": "殖利率", "pb": "股價淨值比", "volume": "成交量（張）"}
        res["volume"] = res["volume"] / 1000
        show = res[[c for c in cols if c in res]].rename(columns=cols)
        st.caption(f"符合 {len(show)} 檔・資料日期 {df['date'].iloc[0] if len(df) else ''}・點一列打開個股分析")
        ui.click_table(show, {"收盤": "{:,.2f}", "漲跌幅": "{:+.2f}%", "本益比": "{:.2f}", "殖利率": "{:.2f}%",
                              "股價淨值比": "{:.2f}", "成交量（張）": "{:,.0f}"}, ["漲跌幅"], key="screen", height=520)
        a, b, c = st.columns([2, 1, 1])
        nm = a.text_input("條件名稱", placeholder="存成我的條件（最多 8 組）", label_visibility="collapsed")
        if b.button("儲存條件", width="stretch") and nm:
            saved[nm] = {"pe": list(pe), "yld": yld, "pb": pb, "vol": vol, "price": list(price), "chg": list(chg), "inds": inds}
            store.put("screens", dict(list(saved.items())[-8:]))
            st.toast(f"已儲存「{nm}」")
        c.download_button("下載 CSV", show.to_csv(index=False).encode("utf-8-sig"), "screener.csv", "text/csv", width="stretch")

# ---------------------------------------------------------------- 營收
with t_rev:
    st.subheader("月營收排行")
    got = ui.get("month_revenue_all", quiet=False)
    if got is not None:
        ym, r = got
        kind = st.segmented_control("排序", ["年增率", "月增率", "營收"], default="年增率", key="rev_sort") or "年增率"
        col = {"年增率": "yoy", "月增率": "mom", "營收": "revenue"}[kind]
        x = r.dropna(subset=[col]).sort_values(col, ascending=False).head(50)
        x = x.assign(revenue=x["revenue"] / 1e5).rename(columns={"code": "代號", "name": "名稱", "industry": "產業", "revenue": "營收（億）",
                                                                  "mom": "月增率", "yoy": "年增率"})
        st.caption(f"{ym} 營收・上市公司")
        ui.click_table(x, {"營收（億）": "{:,.2f}", "月增率": "{:+.1f}%", "年增率": "{:+.1f}%"}, ["月增率", "年增率"], key="rev", height=520)

# ---------------------------------------------------------------- 族群
with t_group:
    st.subheader("族群／概念股")
    st.caption("自訂參考分類・今日平均漲跌")
    mk = ui.load(ui.market)
    if mk is not None:
        m = mk.set_index("code")
        rows = []
        for name, codes in consts.GROUPS:
            ms = m.loc[[c for c in codes if c in m.index]].dropna(subset=["pct"])
            if len(ms) >= 3:
                top, bot = ms["pct"].idxmax(), ms["pct"].idxmin()
                rows.append({"族群": name, "平均漲跌": ms["pct"].mean(), "上漲家數": f"{int((ms['pct'] > 0).sum())}/{len(ms)}",
                             "領漲": f"{ms.loc[top, 'name']} {ui.pct(ms.loc[top, 'pct'])}", "領跌": f"{ms.loc[bot, 'name']} {ui.pct(ms.loc[bot, 'pct'])}"})
        g = pd.DataFrame(rows)
        if g.empty:
            st.info("沒有資料")
        else:
            g = g.sort_values("平均漲跌", ascending=False)
            l, r = st.columns([2, 3])
            with l:
                fig = go.Figure(go.Bar(x=g["平均漲跌"], y=g["族群"], orientation="h", marker_color=[ui.up() if v >= 0 else ui.down() for v in g["平均漲跌"]]))
                fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0), yaxis=dict(autorange="reversed"))
                ui.chart(fig, "groups")
            with r:
                ui.table(g, {"平均漲跌": "{:+.2f}%"}, ["平均漲跌"], height=520)
            pick = st.selectbox("族群成分股", [n for n, _ in consts.GROUPS])
            ui.click_table(quotes(dict(consts.GROUPS)[pick]), FMT, ["漲跌", "漲跌幅"], key="grp_members")

# ---------------------------------------------------------------- 排行
with t_rank:
    mk = ui.load(ui.market)
    if mk is not None:
        d = mk[mk["code"].str.len() == 4].dropna(subset=["close", "pct"])
        kind = st.segmented_control("排行", ["漲幅", "跌幅", "成交量", "成交值", "漲停", "跌停", "上櫃漲幅"], default="漲幅", key="rank_kind") or "漲幅"
        x = {"漲幅": lambda: d.nlargest(50, "pct"), "跌幅": lambda: d.nsmallest(50, "pct"), "成交量": lambda: d.nlargest(50, "volume"),
             "成交值": lambda: d.nlargest(50, "value"), "漲停": lambda: d[d["pct"] >= 9.4].sort_values("pct", ascending=False),
             "跌停": lambda: d[d["pct"] <= -9.4].sort_values("pct"),
             "上櫃漲幅": lambda: d[d["market"] == "上櫃"].nlargest(50, "pct")}[kind]()
        x = pd.DataFrame({"代號": x["code"], "名稱": x["name"], "市場": x["market"], "收盤": x["close"], "漲跌": x["change"], "漲跌幅": x["pct"],
                          "成交量（張）": x["volume"] / 1000, "成交值（億）": x["value"] / 1e8})
        if x.empty:
            st.info("沒有資料")
        else:
            ui.click_table(x, {**FMT, "成交值（億）": "{:,.2f}"}, ["漲跌", "漲跌幅"], key="rank", height=560)
            if kind == "上櫃漲幅" and "上櫃" not in set(d["market"]):
                st.warning("讀不到：上櫃清單還沒有資料（由 GitHub Actions 的 OTC list 工作產生）")

# ---------------------------------------------------------------- 除權息
with t_div:
    st.subheader("除權息日曆")
    ex = ui.get("ex_dividends", 30, 30, quiet=False)
    if ex is not None:
        mine_only = st.toggle("只看我的自選與持股", value=False)
        mine = set(watchlist.all_codes()) | {h["code"] for h in (store.get("holdings", []) or [])}
        x = ex[ex["code"].isin(mine)] if mine_only else ex
        up_, past = x[x["date"] >= pd.Timestamp.today().normalize()], x[x["date"] < pd.Timestamp.today().normalize()]
        fmt = {"value": "{:.2f}"}
        a, b = st.columns(2)
        with a:
            st.markdown(f"**即將除權息（{len(up_)}）**")
            ui.click_table(up_.assign(date=up_["date"].dt.strftime("%m/%d"))[["date", "code", "name", "kind", "value"]]
                           .rename(columns={"date": "日期", "code": "代號", "name": "名稱", "kind": "權/息", "value": "現金股利"}),
                           {"現金股利": "{:.2f}"}, key="ex_up", height=460)
        with b:
            st.markdown(f"**最近已除權息（{len(past)}）**")
            p2 = past.sort_values("date", ascending=False)
            ui.click_table(p2.assign(date=p2["date"].dt.strftime("%m/%d"))[["date", "code", "name", "kind", "value"]]
                           .rename(columns={"date": "日期", "code": "代號", "name": "名稱", "kind": "權/息", "value": "權值+息值"}),
                           {"權值+息值": "{:.2f}"}, key="ex_past", height=460)
        if mine_only and x.empty:
            st.info("你的自選與持股近期沒有除權息")
