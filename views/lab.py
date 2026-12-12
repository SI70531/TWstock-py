import uuid
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from twstock import consts, lab, parts, store, ui

st.title("研究室")
TOOLS = ["技術情境", "策略回測", "時光機", "同業比較", "敏感度", "交易日誌", "事件日曆", "提示詞"]
tool = st.segmented_control("工具", TOOLS, default="技術情境", key="labtool") or "技術情境"
p = store.prefs()

if tool in ("技術情境", "策略回測", "時光機", "同業比較", "提示詞"):
    code = st.text_input("股票代號", value=st.session_state.get("stock_code", "2330"), key="labcode").strip().upper()
    st.session_state["stock_code"] = code
    st.caption(f"分析對象：{ui.name_of(code)} {code}（資料自動讀取）")
    parts.TOOLS[tool](code)

elif tool == "敏感度":
    st.subheader("財報情境與敏感度（簡易自由現金流折現）")
    d0 = {"code": "", "rev": 1000.0, "sh": 10.0, "cash": 0.0, "r": 10.0, "gT": 2.0,
          "cases": {"保守": [0.0, 8.0], "基準": [8.0, 12.0], "樂觀": [15.0, 15.0]}, **(store.get("dcf", {}) or {})}
    c = st.columns(6)
    code = c[0].text_input("代號（取現價比較，選填）", d0["code"])
    rev = c[1].number_input("最近一年營收（億）", 0.0, value=float(d0["rev"]))
    sh = c[2].number_input("流通股數（億股）", 0.01, value=float(d0["sh"]))
    cash = c[3].number_input("淨現金（億，負債多填負數）", value=float(d0["cash"]))
    r = c[4].number_input("折現率 %", 0.0, 30.0, float(d0["r"]))
    gT = c[5].number_input("永續成長率 %", -5.0, 10.0, float(d0["gT"]))
    cases = st.data_editor(pd.DataFrame([{"情境": k, "未來 5 年營收年成長 %": v[0], "自由現金流率 %（FCF／營收）": v[1]} for k, v in d0["cases"].items()]),
                           hide_index=True, disabled=["情境"], width="stretch")
    if st.button("計算", type="primary"):
        cs = {row["情境"]: [row["未來 5 年營收年成長 %"], row["自由現金流率 %（FCF／營收）"]] for _, row in cases.iterrows()}
        store.put("dcf", {"code": code, "rev": rev, "sh": sh, "cash": cash, "r": r, "gT": gT, "cases": cs})
        px_ = ui.last_prices([code]).get(code) if code else None
        res = {k: lab.dcf_value(rev, sh, cash, g, m, r, gT) for k, (g, m) in cs.items()}
        fig = go.Figure(go.Bar(x=[v[0] for v in res.values()], y=list(res), orientation="h", marker_color=[ui.down(), ui.BLUE, ui.up()],
                               text=[f"{v[0]:,.1f}" for v in res.values()]))
        if px_:
            fig.add_vline(x=px_, line=dict(color=ui.ORANGE, dash="dash"), annotation_text=f"現價 {px_:,.2f}")
        fig.update_layout(title="每股價值（元）")
        ui.chart(ui.layout(fig, 260, legend=False), "dcf")
        g, m = cs["基準"]
        a, b = st.columns(2)
        with a:
            st.markdown("**最敏感的變數**（基準情境，每股價值變動）")
            for k, v in lab.dcf_sensitivity(rev, sh, cash, g, m, r, gT):
                st.write(f"{k}：{abs(v):,.1f} 元")
            st.caption(f"基準情境中終值占比 {res['基準'][1]:.0f}%（越高越依賴遠期假設）")
        with b:
            rs, gs = [r + x for x in (-2, -1, 0, 1, 2)], [g + x for x in (-4, -2, 0, 2, 4)]
            grid = pd.DataFrame([[lab.dcf_value(rev, sh, cash, gg, m, rr, gT)[0] for gg in gs] for rr in rs],
                                index=[f"折現率 {x:.1f}%" for x in rs], columns=[f"成長 {x:.0f}%" for x in gs])
            st.dataframe(grid.style.format("{:,.1f}"), width="stretch")
        st.caption("公式：每年 FCF＝營收×FCF 率，前 5 年逐年折現；第 5 年後用 FCF×(1+g)/(r−g) 求終值再折現；加淨現金後除以股數。情境是假設不是預測。")

elif tool == "交易日誌":
    trades = store.get("journal", []) or []
    with st.expander("新增一筆交易（做多；未出場的出場日與出場價留空）", expanded=not trades):
        with st.form("jadd", clear_on_submit=True, border=False):
            c = st.columns(5)
            din = c[0].date_input("進場日", value=date.today())
            dout = c[1].date_input("出場日", value=None)
            code = c[2].text_input("代號")
            qty = c[3].number_input("股數", 0, step=1000)
            pin = c[4].number_input("進場價", 0.0)
            c = st.columns(5)
            pout = c[0].number_input("出場價（0 = 未出場）", 0.0)
            stop = c[1].number_input("原定停損價（0 = 沒設）", 0.0)
            plan = c[2].selectbox("照計畫", ["Y", "N"], format_func={"Y": "照計畫執行", "N": "沒照計畫"}.get)
            why = c[3].text_input("進場理由")
            note = c[4].text_input("出場原因／心得")
            if st.form_submit_button("加入", type="primary") and code and qty and pin:
                trades.append({"id": uuid.uuid4().hex[:8], "din": din.isoformat(), "dout": dout.isoformat() if dout and pout else "",
                               "code": code.strip(), "qty": qty, "pin": pin, "pout": pout or "", "stop": stop or "", "plan": plan, "why": why, "note": note})
                store.put("journal", trades)
                st.rerun()
    if not trades:
        st.info("還沒有交易紀錄。")
        st.stop()
    jd = lab.journal_calc(trades, p)
    s = lab.journal_stats(jd)
    a, b = st.columns(2)
    with a, st.container(border=True):
        st.markdown("**紀錄能證明的事**")
        if not s:
            st.caption("至少要有已出場的交易才能統計。")
        else:
            st.write(f"已出場 {s['n']} 筆" + ("（少於 20 筆，統計很不穩定）" if s["n"] < 20 else ""))
            st.write(f"總淨損益 {s['net']:+,.0f}・勝率 {s['win']:.1f}%・獲利因子 {s['pf']:.2f}・每筆期望值 {s['exp']:+,.0f}")
            st.write(f"平均獲利 / 平均虧損 {s['avg_win']:,.0f} / {s['avg_loss']:,.0f}・最長連續虧損 {s['worst']} 筆")
            st.write(f"沒設停損 {s['no_stop'][0]} 筆（合計 {s['no_stop'][1]:+,.0f}）・沒照計畫 {s['off_plan'][0]} 筆（合計 {s['off_plan'][1]:+,.0f}）・停損沒執行 {s['over']} 筆")
    with b, st.container(border=True):
        st.markdown("**從紀錄推導的規則（附檢核方式）**")
        rules = lab.journal_rules(s)
        for rule, check in rules:
            st.write(f"• {rule}")
            st.caption(check)
        if not rules:
            st.caption("紀錄沒有顯示明顯的問題。")
    closed = jd[jd["closed"]].sort_values("dout")
    if len(closed):
        ui.bars_signed(closed["dout"] + " " + closed["code"], closed["pnl"], h=260, key="jbars", title="每筆淨損益（扣手續費與證交稅）")
    show = jd.rename(columns={"din": "進場日", "dout": "出場日", "code": "代號", "qty": "股數", "pin": "進場價", "pout": "出場價", "pnl": "淨損益", "days": "天數", "why": "理由"})
    ui.table(show[["進場日", "出場日", "代號", "股數", "進場價", "出場價", "淨損益", "天數", "理由"]],
             {"淨損益": "{:+,.0f}", "天數": "{:.0f}", "股數": "{:,.0f}"}, ["淨損益"])
    st.download_button("匯出 CSV", pd.DataFrame(trades).to_csv(index=False).encode("utf-8-sig"), "journal.csv")

elif tool == "事件日曆":
    events = store.get("events", []) or []
    with st.form("eadd", clear_on_submit=True):
        c = st.columns([1, 1, 1, 2])
        d = c[0].date_input("日期（不確定就留空＝待確認）", value=None)
        code = c[1].text_input("代號（選填）")
        typ = c[2].selectbox("類型", consts.EVENT_TYPES)
        title = c[3].text_input("事件")
        c = st.columns(3)
        src = c[0].text_input("官方來源連結")
        hyp = c[1].text_input("要驗證的投資假設")
        upd = c[2].text_input("事件前後要更新的資料")
        if st.form_submit_button("加入", type="primary") and title:
            events.append({"id": uuid.uuid4().hex[:8], "date": d.isoformat() if d else "", "code": code, "type": typ, "title": title,
                           "src": src, "hyp": hyp, "upd": upd, "fact": ""})
            store.put("events", events)
            st.rerun()
    today, in7 = date.today().isoformat(), (date.today() + timedelta(days=7)).isoformat()
    week = [e for e in events if not e["date"] or today <= e["date"] <= in7 or (e["date"] < today and not e.get("fact"))]
    a, b = st.columns(2)
    with a, st.container(border=True):
        st.markdown("**本週檢查清單**")
        for e in week:
            st.checkbox(("確認日期：" if not e["date"] else "補上結果：" if e["date"] < today else e["date"] + "：") + e["title"], key=f"chk_{e['id']}")
        if not week:
            st.caption("未來 7 天沒有事件，也沒有待確認或待補結果的項目。")
    with b, st.container(border=True):
        st.markdown("**全部事件**")
        for e in sorted(events, key=lambda e: e["date"] or "9999"):
            st.write(f"**{e['date'] or '待確認'}**　{e['type']}　{e['title']}　{ui.name_of(e['code']) if e['code'] else ''}")
            if e["hyp"]:
                st.caption(f"假設：{e['hyp']}")
            if not e["src"].startswith("http"):
                st.caption("沒有官方來源")
            if st.button("刪除", key=f"edel_{e['id']}"):
                store.put("events", [x for x in events if x["id"] != e["id"]])
                st.rerun()
        if not events:
            st.caption("還沒有事件。可先加入持股的下次月營收與季報日期。")
