import pandas as pd
import streamlit as st

from twstock import ui, watchlist

st.title("股票")

lists = watchlist.load()
tabs = st.tabs(watchlist.NAMES)
for tab, name in zip(tabs, watchlist.NAMES):
    with tab:
        with st.form(f"add_{name}", clear_on_submit=True, border=False):
            c1, c2 = st.columns([4, 1])
            code = c1.text_input("股票代號", key=f"in_{name}", label_visibility="collapsed", placeholder="輸入股票代號，例如 2330")
            if c2.form_submit_button("加入", width="stretch") and code:
                if watchlist.add(name, code):
                    st.rerun()
                else:
                    st.toast(f"{code.strip()} 已在{name}")

        codes = lists[name]
        if not codes:
            st.info("沒有資料")
            continue

        rows = []
        for c in codes:
            try:
                q = ui.quote(c)
                rows.append({"代號": c, "名稱": ui.name_of(c), "收盤": q["close"], "漲跌": q["change"], "漲跌幅": q["pct"],
                             "日期": f"{q['date']:%m/%d}"})
            except Exception as e:   # noqa: BLE001
                rows.append({"代號": c, "名稱": ui.name_of(c), "收盤": None, "漲跌": None, "漲跌幅": None, "日期": f"讀不到：{e}"})
        df = pd.DataFrame(rows)
        st.dataframe(
            df.style.format({"收盤": lambda v: ui.num(v), "漲跌": lambda v: "—" if pd.isna(v) else f"{v:+,.2f}",
                             "漲跌幅": ui.pct}).map(ui.color_change, subset=["漲跌", "漲跌幅"]),
            hide_index=True, width="stretch")

        c1, c2, c3 = st.columns([3, 1, 1])
        pick = c1.selectbox("選擇股票", codes, key=f"pick_{name}", label_visibility="collapsed",
                            format_func=lambda c: f"{c} {ui.name_of(c)}")
        if c2.button("個股分析", key=f"open_{name}", width="stretch"):
            ui.open_stock(pick)
        if c3.button("移除", key=f"rm_{name}", width="stretch"):
            watchlist.remove(name, pick)
            st.rerun()
