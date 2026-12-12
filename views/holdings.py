import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from twstock import lab, store, ui

st.title("持股與損益")
p = store.prefs()
mode = st.segmented_control("帳戶", ["持股與損益", "模擬交易"], default="持股與損益", key="acct") or "持股與損益"

# ================================================================ real holdings (entered by hand, kept in this browser)
if mode == "持股與損益":
    holds = store.get("holdings", []) or []
    cash = float(store.get("cash", 0) or 0)
    with st.expander("新增／更新持股", expanded=not holds):
        with st.form("hold_add", clear_on_submit=True, border=False):
            c = st.columns([1, 1, 1, 1, 1])
            code = c[0].text_input("代號", placeholder="2330")
            shares = c[1].number_input("股數（1 張 = 1000）", 0, step=1000)
            cost = c[2].number_input("總成本（含手續費，元）", 0.0, step=1000.0)
            px_ = c[3].number_input("現價（選填，查不到才填）", 0.0)
            indy = c[4].text_input("產業（選填）")
            if st.form_submit_button("加入／更新", type="primary") and code and shares and cost:
                holds = [h for h in holds if h["code"] != code.strip()] + [{"code": code.strip(), "shares": shares, "cost": cost, "px": px_ or None, "ind": indy or None}]
                store.put("holdings", holds)
                st.rerun()
        c1, c2, c3 = st.columns(3)
        new_cash = c1.number_input("現金（元）", 0.0, value=cash, step=10000.0)
        tol = c2.number_input("可承受損失 %", 1.0, 100.0, float(p["tol"]))
        cap = c3.number_input("單檔上限 %", 1.0, 100.0, float(p["cap"]))
        if (new_cash, tol, cap) != (cash, p["tol"], p["cap"]):
            store.put("cash", new_cash)
            store.put("prefs", {**(store.get("prefs", {}) or {}), "tol": tol, "cap": cap})
            st.rerun()
        up_ = st.file_uploader("匯入 CSV（欄位：code,shares,cost）", type="csv")
        if up_ is not None:
            imp = pd.read_csv(up_, dtype={"code": str})
            store.put("holdings", imp[["code", "shares", "cost"]].to_dict("records"))
            st.rerun()

    if not holds:
        st.info("還沒有持股。輸入代號、股數與總成本（券商庫存的「總成本」）。")
        st.stop()
    codes = [h["code"] for h in holds]
    prices = ui.last_prices(codes)
    df, total = lab.holdings_table(holds, prices, ui.names(), ui.industries(), cash, p)
    mv, cost_sum = df["市值"].sum(), df["成本"].sum()
    pnl = df["損益"].sum()
    a, b, c, d = st.columns(4)
    a.metric("總資產", ui.num(total, 0))
    b.metric("股票市值", ui.num(mv, 0))
    c.metric("未實現損益（扣賣出成本）", ui.signed(pnl), ui.pct(pnl / cost_sum * 100) if cost_sum else None,
             delta_color="inverse" if p["up_red"] else "normal")
    d.metric("現金", ui.num(cash, 0))
    ui.click_table(df, {"股數": "{:,.0f}", "現價": "{:,.2f}", "市值": "{:,.0f}", "成本": "{:,.0f}", "損益": "{:+,.0f}",
                        "報酬率": "{:+.2f}%", "權重": "{:.1f}%"}, ["損益", "報酬率"], key="holds")
    c1, c2 = st.columns([4, 1])
    rm = c1.selectbox("刪除持股", codes, label_visibility="collapsed", format_func=lambda x: f"{x} {ui.name_of(x)}")
    if c2.button("刪除", width="stretch"):
        store.put("holdings", [h for h in holds if h["code"] != rm])
        st.rerun()
    st.download_button("匯出 CSV", pd.DataFrame(holds).to_csv(index=False).encode("utf-8-sig"), "holdings.csv")

    l, r = st.columns(2)
    with l:
        st.subheader("產業配置")
        g = df.groupby("產業")["市值"].sum().reset_index()
        if cash:
            g = pd.concat([g, pd.DataFrame([{"產業": "現金", "市值": cash}])])
        ui.chart(px.pie(g, names="產業", values="市值", hole=0.5).update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0)), "alloc")
    with r:
        st.subheader("集中度")
        over = df[df["權重"] > p["cap"]]
        fig = go.Figure(go.Bar(x=df["權重"], y=df["名稱"].where(df["名稱"] != "", df["代號"]), orientation="h",
                               marker_color=[ui.ORANGE if w > p["cap"] else ui.BLUE for w in df["權重"]]))
        fig.add_vline(x=p["cap"], line=dict(color=ui.ORANGE, dash="dash"), annotation_text=f"上限 {p['cap']:.0f}%")
        ui.chart(ui.layout(fig, 320, legend=False), "conc")
        if len(over):
            st.warning(f"超過單檔上限：{'、'.join(over['代號'])}")

    st.subheader("預估年股息")
    rows = []
    for h in holds:
        dv = ui.get("dividends", h["code"], 3, quiet=True)
        if dv is not None and len(dv):
            cash_div = dv["現金股利"].iloc[-1]
            rows.append({"代號": h["code"], "名稱": ui.name_of(h["code"]), "最近年度現金股利": cash_div, "預估股息（元）": cash_div * h["shares"]})
    if rows:
        dd = pd.DataFrame(rows)
        ui.table(dd, {"最近年度現金股利": "{:.2f}", "預估股息（元）": "{:,.0f}"})
        st.caption(f"合計約 {dd['預估股息（元）'].sum():,.0f} 元，以最近一年度配息推估，不是公司公告")
    else:
        st.info("沒有資料")

    st.subheader("持股走勢與 0050 比較")
    closes = {}
    for c_ in codes + ["0050"]:
        hh = ui.load(ui.history, c_, 200, quiet=True)
        if hh is not None:
            closes[c_] = hh.set_index("date")["close"]
    if "0050" in closes and len(closes) > 1:
        cl = pd.DataFrame(closes).ffill().dropna()
        shares = {h["code"]: h["shares"] for h in holds}
        port = sum(cl[c_] * shares[c_] for c_ in codes if c_ in cl) + cash
        comp = pd.DataFrame({"date": cl.index, "目前持股": port / port.iloc[0] * 100, "0050": cl["0050"] / cl["0050"].iloc[0] * 100})
        ui.line_chart(comp, "date", ["目前持股", "0050"], h=300, key="vs0050")
        st.caption("用今天的股數與現金回推約半年的走勢（不是帳戶的真實紀錄），起點 = 100")

        st.subheader("損益日曆")
        daily = (port.diff()).dropna().tail(60)
        cal = pd.DataFrame({"date": daily.index, "損益": daily.values})
        cal["週"] = cal["date"].dt.strftime("%G-W%V")
        cal["星期"] = cal["date"].dt.dayofweek.map(dict(enumerate("一二三四五六日")))
        piv = cal.pivot_table(index="週", columns="星期", values="損益", aggfunc="sum").reindex(columns=list("一二三四五"))
        fig = go.Figure(go.Heatmap(z=piv.values, x=piv.columns, y=piv.index, colorscale=[[0, ui.down()], [0.5, "#1f2937"], [1, ui.up()]], zmid=0,
                                   text=np.vectorize(lambda v: "" if pd.isna(v) else f"{v:+,.0f}")(piv.values), texttemplate="%{text}"))
        fig.update_layout(height=40 + 26 * len(piv), margin=dict(l=0, r=0, t=10, b=0), yaxis=dict(autorange="reversed"))
        ui.chart(fig, "pnlcal")
        st.caption("以目前持股回推每日市值變化（近 60 個交易日）")

        st.subheader("相關性、β 與壓力測試")
        weights = {c_: float(df.loc[df["代號"] == c_, "權重"].iloc[0]) / 100 for c_ in codes if c_ in cl and len(df.loc[df["代號"] == c_])}
        rk = lab.risk(cl, weights, "0050", p["tol"], total)
        a, b = st.columns([3, 2])
        with a:
            ui.chart(px.imshow(rk["corr"], text_auto=".2f", color_continuous_scale="RdBu_r", zmin=-1, zmax=1).update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0)), "corr")
        with b:
            st.metric("組合 β（對 0050）", f"{rk['port_beta']:.2f}")
            for k, v in rk["stress"].items():
                st.write(f"{k}：約 {v:+,.0f} 元" + ("（超過可承受損失）" if v < rk["limit"] else ""))
            st.caption(f"可承受損失 {p['tol']:.0f}% ＝ {rk['limit']:+,.0f} 元・β 用近半年日報酬估計")

    st.subheader("部位大小計算")
    c = st.columns(4)
    entry = c[0].number_input("進場價", 0.0, value=100.0)
    stop = c[1].number_input("停損價", 0.0, value=95.0)
    riskp = c[2].number_input("單筆最多虧損（總資產 %）", 0.1, 10.0, 1.0)
    code_s = c[3].text_input("代號（決定稅率）", "2330")
    if entry > stop > 0:
        per_share = entry - stop + entry * p["fee"] / 100 * p["disc"] + stop * (p["fee"] / 100 * p["disc"] + lab.tax_rate(code_s) / 100)
        n_ = int(total * riskp / 100 / per_share)
        st.info(f"最多 {n_:,} 股（約 {n_ // 1000} 張又 {n_ % 1000} 股），停損時虧損約 {n_ * per_share:,.0f} 元（含手續費與證交稅）")

# ================================================================ simulated trading (no cash limit)
else:
    sim = store.get("sim", {"orders": [], "fills": []}) or {"orders": [], "fills": []}
    # match open orders against their day's bar when it exists
    changed = False
    for o in sim["orders"]:
        if o["status"] != "委託中":
            continue
        hh = ui.load(ui.history, o["code"], 30, quiet=True)
        if hh is None:
            continue
        bar = hh[hh["date"] == pd.Timestamp(o["day"])]
        if len(bar):
            px_ = lab.match(o, bar.iloc[0].to_dict())
            o["status"] = "已成交" if px_ else "未成交"
            if px_:
                sim["fills"].append({"time": o["day"], "code": o["code"], "side": o["side"], "shares": o["shares"], "price": round(px_, 2)})
            changed = True
        elif pd.Timestamp(o["day"]) < hh["date"].iloc[-1]:
            o["status"] = "未成交"
            changed = True
    if changed:
        store.put("sim", sim)
    book = lab.apply_fills(sim["fills"], p)
    prices = ui.last_prices(list(book.positions))
    rows = [{"代號": c, "名稱": ui.name_of(c), "股數": q["shares"], "成本": q["cost"], "現價": prices.get(c),
             "市值": prices.get(c, np.nan) * q["shares"], "損益": lab.sell_net(c, prices.get(c, np.nan), q["shares"], p) - q["cost"]}
            for c, q in book.positions.items()]
    pos = pd.DataFrame(rows)
    unreal = pos["損益"].sum() if len(pos) else 0.0
    a, b, c, d = st.columns(4)
    a.metric("持股市值", ui.num(pos["市值"].sum() if len(pos) else 0, 0))
    b.metric("持股成本", ui.num(pos["成本"].sum() if len(pos) else 0, 0))
    c.metric("未實現損益", ui.signed(unreal))
    d.metric("已實現損益", ui.signed(book.realized))
    l, r = st.columns([2, 3])
    with l, st.container(border=True):
        st.subheader("下單")
        with st.form("order", clear_on_submit=True, border=False):
            c1, c2 = st.columns(2)
            code = c1.text_input("代號", placeholder="2330")
            side = c2.radio("買賣", ["買進", "賣出"], horizontal=True)
            c3, c4 = st.columns(2)
            typ = c3.radio("價格", ["限價", "市價"], horizontal=True)
            price = c4.number_input("限價", 0.0, step=0.5)
            shares = st.number_input("股數", 1, value=1000, step=1000)
            day = lab.order_day()
            if st.form_submit_button(f"送出（{day:%m/%d} 有效）", type="primary") and code:
                code = code.strip()
                if typ == "限價":
                    price = lab.round_tick(price, code.startswith("00"))
                sim["orders"].append({"id": len(sim["orders"]) + 1, "day": day.isoformat(), "code": code, "side": side, "type": typ,
                                      "price": price if typ == "限價" else None, "shares": shares, "status": "委託中"})
                store.put("sim", sim)
                st.rerun()
        st.caption("委託在它的交易日收盤資料出來後撮合：市價用開盤價；限價買進在最低價碰到時成交，限價賣出在最高價碰到時成交")
    with r:
        st.subheader("目前部位")
        if len(pos):
            ui.click_table(pos, {"股數": "{:,.0f}", "成本": "{:,.0f}", "現價": "{:,.2f}", "市值": "{:,.0f}", "損益": "{:+,.0f}"}, ["損益"], key="simpos")
        else:
            st.info("沒有資料")
        st.subheader("委託中")
        op = [o for o in sim["orders"] if o["status"] == "委託中"]
        if op:
            ui.table(pd.DataFrame(op)[["day", "code", "side", "type", "price", "shares"]].rename(
                columns={"day": "日期", "code": "代號", "side": "買賣", "type": "價格", "price": "限價", "shares": "股數"}))
            if st.button("取消全部委託"):
                for o in op:
                    o["status"] = "已取消"
                store.put("sim", sim)
                st.rerun()
        else:
            st.caption("沒有委託")
    st.subheader("成交與帳戶紀錄")
    if sim["fills"]:
        f = pd.DataFrame(sim["fills"]).iloc[::-1].rename(columns={"time": "日期", "code": "代號", "side": "買賣", "shares": "股數", "price": "成交價"})
        ui.table(f, {"成交價": "{:,.2f}", "股數": "{:,.0f}"})
        st.subheader("交易統計")
        n_buy = sum(1 for x in sim["fills"] if x["side"] == "買進")
        st.write(f"成交 {len(sim['fills'])} 筆（買 {n_buy}、賣 {len(sim['fills']) - n_buy}）・已實現損益 {book.realized:+,.0f} 元・未實現 {unreal:+,.0f} 元")
    else:
        st.caption("沒有成交")
    if st.button("清空模擬交易"):
        store.put("sim", {"orders": [], "fills": []})
        st.rerun()
