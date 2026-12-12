import json

import streamlit as st

from twstock import store

st.title("設定")
p = store.prefs()
st.subheader("顯示")
colors = st.radio("漲跌顏色", ["紅漲綠跌", "綠漲紅跌"], index=0 if p["up_red"] else 1, horizontal=True)
st.subheader("交易成本")
c = st.columns(4)
fee = c[0].number_input("手續費 %", 0.0, 1.0, float(p["fee"]), step=0.0005, format="%.4f")
disc = c[1].number_input("手續費折數", 0.1, 1.0, float(p["disc"]), step=0.05)
min_fee = c[2].number_input("最低手續費（元）", 0, 100, int(p["minFee"]))
slip = c[3].number_input("滑價 %（單邊）", 0.0, 2.0, float(p["slip"]), step=0.05)
if st.button("儲存", type="primary"):
    store.put("prefs", {**(store.get("prefs", {}) or {}), "up_red": colors == "紅漲綠跌", "fee": fee, "disc": disc, "minFee": min_fee, "slip": slip})
    st.success("已儲存")
    st.rerun()

st.subheader("備份與還原")
st.caption("自選股、持股、模擬交易、交易日誌、事件與設定都只存在這個瀏覽器（或本機 data/ 資料夾）")
names = ["watchlists", "holdings", "cash", "sim", "journal", "events", "screens", "dcf", "prefs"]
backup = {n: store.get(n) for n in names if store.get(n) is not None}
st.download_button("下載備份（JSON）", json.dumps(backup, ensure_ascii=False, indent=1).encode("utf-8"), "twstock-backup.json")
up = st.file_uploader("還原備份", type="json")
if up is not None and st.button("還原"):
    for k, v in json.load(up).items():
        if k in names:
            store.put(k, v)
    st.success("已還原")

st.subheader("沒有的功能")
st.write("登入帳號、跨裝置同步、即時報價、分析團隊與提問、盤前／盤中／收盤分析、LINE 與 Telegram 通知需要伺服器，這個版本沒有。")
