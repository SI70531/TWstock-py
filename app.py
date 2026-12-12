"""TWstock-py: a Taiwan stock research website written in Python with Streamlit.
Run: streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="TWstock", page_icon="📈", layout="wide")

P = {
    "overview": st.Page("views/overview.py", title="總覽", icon="🏠", default=True),
    "industry": st.Page("views/industry.py", title="產業", icon="🏭"),
    "chips": st.Page("views/chips.py", title="籌碼", icon="💰"),
    "stocks": st.Page("views/stocks.py", title="股票", icon="⭐"),
    "stock": st.Page("views/stock.py", title="個股分析", icon="🕯️"),
    "holdings": st.Page("views/holdings.py", title="持股與損益", icon="💼"),
    "analysis": st.Page("views/analysis.py", title="分析", icon="🧠"),
    "review": st.Page("views/review.py", title="復盤", icon="🔁"),
    "calendar": st.Page("views/calendar_page.py", title="市場日曆", icon="📅"),
    "markets": st.Page("views/markets.py", title="市場", icon="🌏"),
    "lab": st.Page("views/lab.py", title="研究室", icon="🔬"),
    "model": st.Page("views/model.py", title="報酬預測模型", icon="🧪"),
    "settings": st.Page("views/settings.py", title="設定", icon="⚙️"),
}
st.session_state["_pages"] = P

nav = st.navigation({
    "": [P[k] for k in ("overview", "industry", "chips", "stocks", "stock", "holdings", "analysis", "review", "calendar")],
    "更多": [P[k] for k in ("markets", "lab", "model", "settings")],
}, expanded=True)
st.sidebar.caption("僅供研究與學習，不構成投資建議")
nav.run()
