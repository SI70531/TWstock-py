"""TWstock-py: the core of TWstock (https://si70531.github.io/TWstock/) rewritten in Python with Streamlit.
Run: streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="TWstock", page_icon="📈", layout="wide")

pages = {
    "overview": st.Page("views/overview.py", title="總覽", icon="🏠", default=True),
    "watch": st.Page("views/watchlist.py", title="股票", icon="⭐"),
    "stock": st.Page("views/stock.py", title="個股分析", icon="🕯️"),
    "screener": st.Page("views/screener.py", title="選股", icon="🔎"),
    "model": st.Page("views/model.py", title="報酬預測模型", icon="🧪"),
}
st.session_state["_pages"] = pages

nav = st.navigation(list(pages.values()))
st.sidebar.caption("僅供研究與學習，不構成投資建議")
nav.run()
