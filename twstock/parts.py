"""Page parts used on more than one page (個股分析 and 研究室): each draws one card for one stock."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from . import lab, prompts, store, ui, watchlist
from . import indicators as ind


def _hist(code: str, days: int):
    return ui.load(ui.history, code, days)


# ================================================================ 深度資料
def deep(code: str):
    t = st.segmented_control("深度資料", ["營收", "財報", "EPS", "股利", "籌碼", "本益比河流圖", "股權分散"], default="營收", key=f"deep_{code}") or "營收"
    if t == "營收":
        r = ui.get("month_revenue", code, 3)
        if r is None:
            return
        fig = go.Figure(go.Bar(x=r["month"], y=r["revenue"] / 1e8, name="營收（億）", marker_color=ui.BLUE))
        fig.add_trace(go.Scatter(x=r["month"], y=r["年增率"], name="年增率 %", yaxis="y2", line=dict(color=ui.ORANGE)))
        fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False))
        ui.chart(ui.layout(fig, 320), f"rev_{code}")
        x = r.iloc[::-1].head(12)
        ui.table(pd.DataFrame({"月份": x["month"].dt.strftime("%Y-%m"), "營收（億）": x["revenue"] / 1e8, "月增率": x["月增率"], "年增率": x["年增率"]}),
                 {"營收（億）": "{:,.2f}", "月增率": "{:+.1f}%", "年增率": "{:+.1f}%"}, ["月增率", "年增率"])
    elif t == "財報":
        kind = st.radio("報表", ["損益表", "資產負債表", "現金流量表"], horizontal=True, key=f"fs_{code}")
        w = ui.get("statements", code, {"損益表": "is", "資產負債表": "bs", "現金流量表": "cf"}[kind], 2)
        if w is not None:
            w = w.iloc[:, :8]
            w.columns = [str(c)[:7] for c in w.columns]
            st.dataframe((w / 1e3).style.format("{:,.0f}", na_rep="—"), width="stretch", height=480)
            st.caption("單位：千元（每股盈餘等比率項目照原值除以 1,000 顯示，請看原單位）・季資料")
    elif t == "EPS":
        e = ui.get("quarterly_eps", code, 5)
        if e is not None:
            e["近四季 EPS"] = e["EPS"].rolling(4).sum()
            fig = go.Figure(go.Bar(x=e["date"], y=e["EPS"], name="單季 EPS", marker_color=[ui.up() if v >= 0 else ui.down() for v in e["EPS"]]))
            fig.add_trace(go.Scatter(x=e["date"], y=e["近四季 EPS"], name="近四季合計", line=dict(color=ui.ORANGE)))
            ui.chart(ui.layout(fig, 320), f"eps_{code}")
    elif t == "股利":
        dv = ui.get("dividends", code, 10)
        if dv is not None:
            fig = go.Figure()
            fig.add_bar(x=dv["year"], y=dv["現金股利"], name="現金股利", marker_color=ui.ORANGE)
            fig.add_bar(x=dv["year"], y=dv["股票股利"], name="股票股利", marker_color=ui.BLUE)
            fig.update_layout(barmode="stack")
            ui.chart(ui.layout(fig, 300), f"div_{code}")
            ui.table(dv.iloc[::-1], {"現金股利": "{:.2f}", "股票股利": "{:.2f}", "合計": "{:.2f}"})
    elif t == "籌碼":
        l, r = st.columns(2)
        with l:
            it = ui.load(ui.inst, code, 60)
            if it is not None:
                it = it.tail(30)
                fig = go.Figure()
                for who, colr in (("外資", ui.ORANGE), ("投信", ui.BLUE), ("自營商", ui.PURPLE)):
                    fig.add_bar(x=it["date"], y=it[who] / 1000, name=who, marker_color=colr)
                fig.update_layout(barmode="relative", title="三大法人買賣超（張）")
                ui.chart(ui.layout(fig, 300), f"ci_{code}")
        with r:
            mg = ui.get("margin_history", code, 120)
            if mg is not None:
                ui.line_chart(mg, "date", ["融資餘額", "融券餘額"], h=300, title="融資融券餘額（張）", key=f"cm_{code}")
        fh = ui.get("foreign_holding", code, 365, quiet=True)
        if fh is not None and len(fh):
            ui.line_chart(fh, "date", ["外資持股比例"], h=240, title="外資持股比例（%）", key=f"fh_{code}")
    elif t == "本益比河流圖":
        per = ui.get("per_history", code, 5)
        px_ = _hist(code, 365 * 5)
        if per is not None and px_ is not None:
            dfm = px_.merge(per, on="date")
            dfm = dfm[dfm["PER"] > 0]
            if dfm.empty:
                st.info("沒有資料（虧損或沒有本益比）")
                return
            dfm["EPS"] = dfm["close"] / dfm["PER"]
            qs = dfm["PER"].quantile([0.1, 0.3, 0.5, 0.7, 0.9]).to_numpy()
            fig = go.Figure()
            for i, q in enumerate(qs):
                fig.add_trace(go.Scatter(x=dfm["date"], y=dfm["EPS"] * q, name=f"{q:.1f} 倍", line=dict(width=0.8),
                                         fill="tonexty" if i else None, opacity=0.6))
            fig.add_trace(go.Scatter(x=dfm["date"], y=dfm["close"], name="股價", line=dict(color="#f9fafb", width=2)))
            ui.chart(ui.layout(fig, 380), f"river_{code}")
            now = dfm["PER"].iloc[-1]
            st.caption(f"目前本益比 {now:.1f} 倍，位於近 5 年第 {(dfm['PER'] < now).mean() * 100:.0f} 百分位・河流用近 5 年本益比的 10 / 30 / 50 / 70 / 90 百分位乘以近四季 EPS")
    elif t == "股權分散":
        hl = ui.get("holding_levels", code)
        if hl is not None:
            fig = px.bar(hl, x="level", y="比例", text=hl["比例"].map(lambda v: f"{v:.1f}%"))
            fig.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="持股分級（股）", yaxis_title="占集保庫存 %")
            ui.chart(fig, f"hl_{code}")
            st.caption(f"集保結算所・{hl.attrs.get('date', '')}")
        th = ui.get("tdcc_history", code, quiet=True)
        if th is not None and len(th) > 1:
            ui.line_chart(th, "week", ["pct_1000", "pct_400"], h=240, title="千張大戶與 400 張以上持股比例（%）", key=f"tdcc_{code}")


# ================================================================ 股利與填息
def dividend_fill(code: str):
    dr = ui.get("dividend_results", code, 6)
    h = _hist(code, 365 * 6)
    if dr is None or h is None:
        return
    rows = []
    for _, r in dr.iterrows():
        after = h[h["date"] >= r["date"]]
        hit = after[after["close"] >= r["before"]]
        days = (h["date"].between(r["date"], hit["date"].iloc[0]).sum()) if len(hit) else None
        rows.append({"除權息日": r["date"].strftime("%Y-%m-%d"), "權值+息值": r["value"], "除權息前收盤": r["before"],
                     "參考價": r["reference"], "填息天數": days, "已填息": "是" if len(hit) else "尚未"})
    t = pd.DataFrame(rows).iloc[::-1]
    a, b, c = st.columns(3)
    done = t[t["已填息"] == "是"]
    a.metric("近年除權息次數", len(t))
    b.metric("填息率", f"{len(done) / len(t) * 100:.0f}%" if len(t) else "—")
    c.metric("平均填息天數", f"{done['填息天數'].mean():.0f} 天" if len(done) else "—")
    ui.table(t, {"權值+息值": "{:.2f}", "除權息前收盤": "{:,.2f}", "參考價": "{:,.2f}", "填息天數": "{:.0f}"})
    st.caption("填息天數：從除權息日（算第 1 天）起，收盤回到除權息前一天收盤價所需的交易日數")
    dv = ui.get("dividends", code, 3, quiet=True)
    last = h["close"].iloc[-1]
    if dv is not None and len(dv):
        cash = dv["現金股利"].iloc[-1]
        st.info(f"預估年股息：最近一年度現金股利 {cash:.2f} 元，以收盤 {last:,.2f} 計算殖利率約 {cash / last * 100:.2f}%（以過去配息推估，不是公司公告）")


# ================================================================ 比較（走勢疊圖）
def compare(code: str):
    others = st.multiselect("和哪些比較", ["0050", "TAIEX", "2330", "2454", "2317", "00878"], default=["0050", "TAIEX"], key=f"cmp_{code}",
                            accept_new_options=True, placeholder="輸入代號")
    days = st.select_slider("期間", [90, 180, 365, 730], value=365, key=f"cmpd_{code}", format_func=lambda d: f"{d} 天")
    series = {}
    for c in [code] + [o for o in others if o != code]:
        h = ui.load(ui.history, c, days, quiet=True)
        if h is None:
            st.caption(f"讀不到：{c}")
            continue
        series[f"{c} {ui.name_of(c)}".strip()] = h.set_index("date")["close"]
    if len(series) < 1:
        return
    df = pd.DataFrame(series).ffill().dropna()
    norm = df / df.iloc[0] * 100
    fig = px.line(norm, labels={"value": "起點 = 100", "date": "", "variable": ""})
    ui.chart(ui.layout(fig, 380), f"cmpfig_{code}")
    ret = (df.iloc[-1] / df.iloc[0] - 1) * 100
    vol = df.pct_change().std() * np.sqrt(250) * 100
    mdd = (df / df.cummax() - 1).min() * 100
    ui.table(pd.DataFrame({"商品": ret.index, "報酬": ret.values, "年化波動": vol.values, "最大回落": mdd.values,
                           "與本檔相關係數": df.pct_change().corr().iloc[0].values}),
             {"報酬": "{:+.1f}%", "年化波動": "{:.1f}%", "最大回落": "{:.1f}%", "與本檔相關係數": "{:.2f}"}, ["報酬"])


# ================================================================ 新聞與公告, 權證
def news(code: str):
    n = ui.get("announcements", code, quiet=True)
    if n is None or n.empty:
        st.warning("讀不到：這檔還沒有公告資料（由 GitHub Actions 的 Daily data 工作每天累積）")
    else:
        ui.table(n.rename(columns={"day": "日期", "time": "時間", "subject": "主旨"}))
    st.link_button("到公開資訊觀測站查看重大訊息", "https://mops.twse.com.tw/mops/#/web/t05st01")


def warrants(code: str):
    w = ui.get("warrants", code, quiet=True)
    if w is None or w.empty:
        st.warning("讀不到：這檔沒有權證資料（由 GitHub Actions 的 Daily data 工作產生）")
        return
    cp = st.segmented_control("類型", ["全部", "認購", "認售"], default="全部", key=f"wcp_{code}") or "全部"
    if cp != "全部":
        w = w[w["cp"] == ("C" if cp == "認購" else "P")]
    w = w.rename(columns={"code": "代號", "name": "名稱", "cp": "認購/售", "last": "最後交易日", "strike": "履約價", "ratio": "行使比例",
                          "vol": "成交量", "px": "收盤", "mkt": "市場"})
    ui.table(w[[c for c in ("代號", "名稱", "認購/售", "市場", "履約價", "行使比例", "最後交易日", "收盤", "成交量") if c in w]].head(80), height=460)


# ================================================================ research tools
def tool_scenarios(code: str):
    h = _hist(code, 420)
    if h is None or len(h) < 30:
        st.info("日線不足 30 日，無法分析。")
        return
    s = lab.scenarios(h)
    a, b = st.columns(2)
    with a:
        st.markdown("**支撐**")
        for n_, v in s["support"]:
            st.write(f"{n_}：{v:,.2f}（{(v / s['close'] - 1) * 100:+.1f}%）")
    with b:
        st.markdown("**壓力**")
        for n_, v in s["resistance"]:
            st.write(f"{n_}：{v:,.2f}（{(v / s['close'] - 1) * 100:+.1f}%）")
    cols = st.columns(3)
    spec = [("偏多情境", "bull", "MA20 上彎且收在月線上，量增突破最近壓力", "收盤跌破 MA20 且 MACD 柱轉負"),
            ("盤整情境", "range", "布林收斂後的帶量突破決定方向", "收盤突破壓力或跌破支撐"),
            ("偏空情境", "bear", "反彈不過 MA20、跌破最近支撐", "站回 MA20 且 MACD 柱轉正")]
    for col, (title, k, keep, fail) in zip(cols, spec):
        with col, st.container(border=True):
            items = s[k]
            st.markdown(f"**{title}**（{sum(1 for _, v in items if v)} / {len(items)} 條件成立）")
            for text, v in items:
                st.write(("✅ " if v else "⬜ " if v is False else "❔ ") + text + ("" if v is not None else "（無法判斷）"))
            st.caption(f"延續訊號：{keep}")
            st.caption(f"失效條件：{fail}")
    st.caption(f"60 日趨勢線斜率每日 {s['slope']:+.2f}%（R² {s['r2']:.2f}）・條件是規則判斷，不是預測")


def tool_backtest(code: str):
    p = store.prefs()
    names = {k: v[0] for k, v in lab.STRATEGIES.items()}
    c1, c2, c3 = st.columns(3)
    strat = c1.selectbox("策略", list(names), format_func=names.get, key=f"bts_{code}")
    months = c2.selectbox("期間", [12, 24, 36], index=1, format_func=lambda m: f"{m} 個月", key=f"btm_{code}")
    stop = c3.number_input("停損 %（0 = 不設）", 0.0, 50.0, 0.0, key=f"btstop_{code}")
    st.caption(lab.STRATEGIES[strat][2])
    pcols = st.columns(len(lab.STRATEGIES[strat][1]) + 2)
    prm = {k: pcols[i].number_input(t, value=float(d), key=f"btp_{code}_{strat}_{k}") for i, (k, t, d) in enumerate(lab.STRATEGIES[strat][1])}
    slip = pcols[-2].number_input("滑價 %（單邊）", 0.0, 2.0, float(p["slip"]), key=f"btslip_{code}")
    disc = pcols[-1].number_input("手續費折數", 0.1, 1.0, float(p["disc"]), key=f"btdisc_{code}")
    if not st.button("回測", type="primary", key=f"btgo_{code}"):
        return
    h = _hist(code, months * 31)
    if h is None or len(h) < 80:
        st.info("日線不足 80 日，回測沒有意義。")
        return
    cost = {"fee": p["fee"] / 100 * disc, "tax": lab.tax_rate(code) / 100, "slip": slip / 100, "stop": stop / 100}
    trades, eq = lab.backtest(h, strat, prm, cost)
    n, cut = len(h), int(len(h) * 0.7)
    all_, ins, oos = lab.bt_stats(trades, eq, 0, n), lab.bt_stats(trades, eq, 0, cut), lab.bt_stats(trades, eq, cut, n)
    bh = h["close"].iloc[-1] / h["open"].iloc[0] - 1
    tbl = pd.DataFrame([{"區間": f"全部 {h['date'].iloc[0]:%Y-%m-%d}～{h['date'].iloc[-1]:%Y-%m-%d}", **all_},
                        {"區間": "樣本內（前 70%）", **ins}, {"區間": f"樣本外（後 30%，自 {h['date'].iloc[cut]:%Y-%m-%d}）", **oos},
                        {"區間": "買進持有", "交易次數": 1, "累積報酬%": bh * 100}])
    ui.table(tbl, {"勝率%": "{:.1f}", "獲利因子": "{:.2f}", "最大回撤%": "{:.1f}", "平均每筆%": "{:+.2f}", "累積報酬%": "{:+.1f}"}, ["累積報酬%", "平均每筆%"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=eq.index, y=eq * 100, name="策略淨值（已扣成本）", line=dict(color=ui.ORANGE, width=2)))
    fig.add_trace(go.Scatter(x=h["date"], y=h["close"] / h["open"].iloc[0] * 100, name="買進持有", line=dict(color=ui.GREY)))
    fig.add_vline(x=h["date"].iloc[cut], line=dict(dash="dot", color="#64748b"))
    ui.chart(ui.layout(fig, 340), f"bteq_{code}")
    for w in lab.bt_warnings(all_, ins, oos, bh):
        st.warning(w)
    if len(trades):
        st.download_button("下載交易明細 CSV", trades.drop(columns=["i0"]).to_csv(index=False).encode("utf-8-sig"),
                           f"backtest-{code}-{strat}.csv", key=f"btcsv_{code}")
    st.caption("訊號用收盤、隔日開盤成交（避免前視偏誤）；未計入除權息、漲跌停無法成交與最低手續費。過去績效不代表未來。")
    st.session_state["bt_last"] = {"code": code, "text": f"{names[strat]}，參數 {prm}，停損 {stop}%"}


def tool_time_machine(code: str):
    c = st.columns(5)
    tp = c[0].number_input("停利 %", 1.0, 100.0, 8.0, key=f"tmtp_{code}")
    sl = c[1].number_input("停損 %", 1.0, 50.0, 5.0, key=f"tmsl_{code}")
    days = c[2].number_input("持有最多（交易日）", 1, 120, 20, key=f"tmd_{code}")
    look = c[3].selectbox("取樣最近", [60, 120, 250], format_func=lambda d: f"{d} 日", key=f"tml_{code}")
    entry = c[4].number_input("進場價（0 = 最新收盤）", 0.0, value=0.0, key=f"tme_{code}")
    if not st.button("重播一萬次", type="primary", key=f"tmgo_{code}"):
        return
    h = _hist(code, look * 2)
    if h is None or len(h) < look // 2:
        st.info("日線不足。")
        return
    P0 = entry or h["close"].iloc[-1]
    r = lab.time_machine(h, look, P0, tp / 100, sl / 100, int(days))
    fig = go.Figure()
    colors = {1: ui.up(), -1: ui.down(), 0: ui.GREY}
    for i in range(r["paths"].shape[0]):
        fig.add_trace(go.Scatter(y=r["paths"][i], mode="lines", line=dict(width=0.7, color=colors[int(r["result"][i])]), opacity=0.45,
                                 showlegend=False, hoverinfo="skip"))
    fig.add_hline(y=r["up"], line=dict(color=ui.up(), dash="dash"), annotation_text="停利")
    fig.add_hline(y=r["dn"], line=dict(color=ui.down(), dash="dash"), annotation_text="停損")
    fig.update_layout(xaxis_title="第幾個交易日", yaxis_title="價格")
    ui.chart(ui.layout(fig, 380, legend=False), f"tm_{code}")
    tot = r["target"] + r["stop"] + r["none"]
    a, b, c_, d = st.columns(4)
    a.metric("先到停利", f"{r['target'] / tot * 100:.1f}%")
    b.metric("先到停損", f"{r['stop'] / tot * 100:.1f}%")
    c_.metric("到期都沒碰到", f"{r['none'] / tot * 100:.1f}%")
    d.metric("平均出場日", f"{r['avg_day']:.1f}" if pd.notna(r["avg_day"]) else "—")
    st.caption(f"用 {r['from']:%Y-%m-%d}～{r['to']:%Y-%m-%d} 共 {r['n']} 個真實日報酬（含當日高低點）抽樣重播 10,000 次；"
               f"期末價格 10 / 50 / 90 百分位：{r['q10']:,.2f} / {r['q50']:,.2f} / {r['q90']:,.2f}。同一天同時碰到停利與停損算停損（{r['both']} 次）。")


def tool_peers(code: str):
    info = ui.load(ui.stocks, quiet=True)
    d = ui.load(ui.day_all, quiet=True)
    val = ui.get("twse_valuation", quiet=True)
    if info is None or d is None or val is None:
        st.warning("讀不到：股票清單或本益比沒有資料")
        return
    indy = dict(zip(info["code"], info["industry"])).get(code)
    same = info[info["industry"] == indy]["code"]
    x = d[d["code"].isin(same)].merge(val, on="code", how="left").nlargest(10, "value")
    if code not in set(x["code"]) and code in set(d["code"]):
        x = pd.concat([d[d["code"] == code].merge(val, on="code", how="left"), x])
    med = x[["pe", "yield", "pb"]].where(x[["pe", "yield", "pb"]] > 0).median()
    t = pd.DataFrame({"代號": x["code"], "名稱": x["name"], "收盤": x["close"], "漲跌幅": x["pct"], "本益比": x["pe"], "殖利率": x["yield"], "淨值比": x["pb"]})
    st.caption(f"同業：{indy}，成交值最大的 10 檔・中位數 本益比 {med['pe']:.1f}、殖利率 {med['yield']:.2f}%、淨值比 {med['pb']:.2f}")
    ui.click_table(t, {"收盤": "{:,.2f}", "漲跌幅": "{:+.2f}%", "本益比": "{:.1f}", "殖利率": "{:.2f}%", "淨值比": "{:.2f}"}, ["漲跌幅"], key=f"peer_{code}")
    st.caption("不要只因本益比較低就判定便宜：商業模式、會計口徑與成長階段不同時不能直接比較")
    st.session_state["peers_last"] = " ".join(t["代號"])


def tool_prompts(code: str):
    i = st.selectbox("提示詞", range(12), format_func=lambda k: f"{k + 1}. {prompts.PROMPTS[k][0]}", key=f"pr_{code}")
    attach = st.checkbox("附上已讀取的資料（OHLCV、技術數據）", value=True, key=f"pra_{code}")
    p = store.prefs()
    holds = store.get("holdings", []) or []
    name = ui.name_of(code) or code
    h = _hist(code, 220) if attach and i in prompts.WITH_DATA else None
    d = f"{h['date'].iloc[-1]:%Y-%m-%d}" if h is not None else ""
    bt = st.session_state.get("bt_last", {})
    text = prompts.fill(i, c=code, n=name, d=d, fee=p["fee"], disc=p["disc"], tax=lab.tax_rate(code), tol=p["tol"],
                        bt=bt.get("text", "［策略規則］") if bt.get("code") == code else "［策略規則］",
                        hold="\n".join(f"{x['code']}：{x['shares']} 股，成本 {x['cost']} 元" for x in holds) or "［股票代號、配置比例、現金比例］",
                        holdcodes="、".join(x["code"] for x in holds) or "請填入",
                        peers=st.session_state.get("peers_last", code),
                        trades="\n".join(str(t) for t in (store.get("journal", []) or [])[-20:]) or "［進出場時間、價格、部位、成本、結果及當時理由］")
    if h is not None:
        n = 140 if i == 1 else 60
        csv = h.tail(n).assign(volume=lambda x: (x["volume"] / 1000).round(), date=lambda x: x["date"].dt.strftime("%Y-%m-%d")).to_csv(index=False)
        text += f"\n\n---\n以下是從臺灣證券交易所與 FinMind 公開資料整理的數據（資料日期 {d}；未經你驗證）：\n日線 OHLCV（成交量單位：張）：\n{csv}"
    st.code(text, language=None, wrap_lines=True)
    st.caption("提示詞來自 Denghao 的貼文（研究輔助用途｜資料需查證｜不保證獲利）。方括號［］是需要你自己貼上的內容。右上角可以複製。")


TOOLS = {"技術情境": tool_scenarios, "策略回測": tool_backtest, "時光機": tool_time_machine, "同業比較": tool_peers, "提示詞": tool_prompts}


def add_to_watchlist(code: str):
    w1, w2 = st.columns([2, 1])
    target = w1.selectbox("加入自選", watchlist.NAMES, label_visibility="collapsed", key=f"addw_{code}")
    if w2.button("加入自選", width="stretch", key=f"addb_{code}"):
        st.toast(f"已加入{target}" if watchlist.add(target, code) else f"已在{target}")


_ = ind
