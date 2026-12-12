import streamlit as st

from twstock import ui

st.title("分析")
t = st.tabs(["盤前", "盤中", "收盤", "週回顧", "存檔"])
WHAT = {"盤前": "盤前分析（夜盤、美股、新聞 → 隔日開盤方向）", "盤中": "盤中分析", "收盤": "收盤摘要", "週回顧": "週回顧", "存檔": "分析存檔"}
for tab, (k, what) in zip(t, WHAT.items()):
    with tab:
        ui.no_server(what)
st.subheader("分析團隊與提問")
ui.no_server("分析團隊與提問")
st.caption("要自己做研究，可以到研究室的「提示詞」：12 個研究提示詞會自動帶入個股資料，複製後貼到 Claude 使用。")
if st.button("打開研究室"):
    st.switch_page(st.session_state["_pages"]["lab"])
