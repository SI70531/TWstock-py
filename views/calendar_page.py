import calendar
from datetime import date

import pandas as pd
import streamlit as st

from twstock import store, ui, watchlist

st.title("市場日曆")
c1, c2, c3 = st.columns([1, 1, 2])
year = c1.number_input("年", 2020, 2035, date.today().year)
month = c2.number_input("月", 1, 12, date.today().month)
view = c3.segmented_control("顯示", ["列表", "月曆"], default="列表", key="calview") or "列表"
scope = st.segmented_control("範圍", ["全部", "我的"], default="全部", key="calscope") or "全部"
mine = set(watchlist.all_codes()) | {h["code"] for h in (store.get("holdings", []) or [])}

events = []
hol = ui.get("holidays", int(year), quiet=True)
if hol is None:
    st.warning("讀不到：證交所沒有休市日資料")
else:
    for _, r in hol.iterrows():
        events.append({"date": r["date"], "類型": "休市", "代號": "", "名稱": "", "內容": r["name"]})
ex = ui.get("ex_dividends", 60, 60, quiet=True)
if ex is None:
    st.warning("讀不到：證交所沒有除權息資料")
else:
    for _, r in ex.iterrows():
        events.append({"date": r["date"], "類型": "除權息", "代號": r["code"], "名稱": r["name"],
                       "內容": f"除{r['kind']}" + (f"，{r['value']:.2f} 元" if pd.notna(r["value"]) else "")})
conf = ui.get("conferences", quiet=True)
if conf is None:
    st.caption("讀不到：法說會資料（由 GitHub Actions 的 Daily data 工作產生）")
else:
    for _, r in conf.iterrows():
        events.append({"date": pd.to_datetime(str(r.get("d", "")), format="%Y%m%d", errors="coerce"), "類型": "法說會",
                       "代號": str(r.get("c", "")), "名稱": str(r.get("n", "")), "內容": f"法說會 {r.get('tm', '')} {r.get('at', '')}".strip()})
for e in store.get("events", []) or []:
    if e.get("date"):
        events.append({"date": pd.Timestamp(e["date"]), "類型": "我的事件", "代號": e.get("code", ""), "名稱": "", "內容": e["title"]})

ev = pd.DataFrame(events)
if ev.empty:
    st.info("沒有資料")
    st.stop()
ev = ev.dropna(subset=["date"])
ev = ev[(ev["date"].dt.year == year) & (ev["date"].dt.month == month)]
if scope == "我的":
    ev = ev[(ev["代號"].isin(mine)) | (ev["類型"].isin(["休市", "我的事件"]))]
ev = ev.sort_values("date")

if view == "列表":
    if ev.empty:
        st.info("這個月沒有事件")
    else:
        ui.table(ev.assign(日期=ev["date"].dt.strftime("%m/%d (%a)"))[["日期", "類型", "代號", "名稱", "內容"]], height=560)
else:
    cal = calendar.Calendar(firstweekday=6)
    st.markdown("| 日 | 一 | 二 | 三 | 四 | 五 | 六 |\n|---|---|---|---|---|---|---|\n" + "\n".join(
        "| " + " | ".join(
            "" if d.month != month else f"**{d.day}**" + "".join(f"<br>{r['類型'][:2]} {r['名稱'] or r['內容']}"[:24]
                                                                  for _, r in ev[ev["date"].dt.date == d].head(3).iterrows())
            for d in week) + " |"
        for week in cal.monthdatescalendar(int(year), int(month))), unsafe_allow_html=True)
st.caption("休市日、除權息來自證交所；法說會來自每天累積的重大訊息；我的事件來自研究室的事件日曆")
