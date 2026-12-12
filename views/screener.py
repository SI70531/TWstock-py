import streamlit as st

from twstock import ui

st.title("選股")

d = ui.load(ui.day_all)
val = ui.load(ui.valuation)
if d is None or val is None:
    st.stop()

df = d.merge(val, on="code", how="left")
df = df[df["code"].str.len() == 4].dropna(subset=["close"])
info = None
try:
    info = ui.stocks()
except Exception:   # noqa: BLE001 - the industry filter is just left out
    pass
if info is not None:
    df = df.merge(info[["code", "industry"]], on="code", how="left")

with st.container(border=True):
    c1, c2, c3, c4 = st.columns(4)
    pe = c1.slider("本益比", 0.0, 100.0, (0.0, 25.0), step=0.5)
    yld = c2.slider("殖利率 ≥ (%)", 0.0, 15.0, 3.0, step=0.5)
    pb = c3.slider("股價淨值比 ≤", 0.0, 10.0, 3.0, step=0.1)
    vol = c4.number_input("成交量 ≥（張）", 0, 1_000_000, 500, step=100)
    c5, c6, c7 = st.columns([2, 2, 3])
    price = c5.slider("股價", 0.0, 3000.0, (0.0, 3000.0), step=10.0)
    chg = c6.slider("當日漲跌幅 (%)", -10.0, 10.0, (-10.0, 10.0), step=0.5)
    inds = []
    if "industry" in df:
        inds = c7.multiselect("產業", sorted(df["industry"].dropna().unique()), placeholder="全部產業")

mask = (
    df["pe"].between(*pe) & (df["pe"] > 0)
    & (df["yield"] >= yld)
    & (df["pb"] <= pb)
    & (df["volume"] / 1000 >= vol)
    & df["close"].between(*price)
    & df["pct"].between(*chg)
)
if inds:
    mask &= df["industry"].isin(inds)
res = df[mask].copy()

sort = st.radio("排序", ["殖利率", "本益比", "股價淨值比", "漲跌幅", "成交量"], horizontal=True)
key = {"殖利率": ("yield", False), "本益比": ("pe", True), "股價淨值比": ("pb", True), "漲跌幅": ("pct", False), "成交量": ("volume", False)}[sort]
res = res.sort_values(key[0], ascending=key[1])
st.caption(f"符合 {len(res)} 檔・資料日期 {df['date'].iloc[0] if len(df) else ''}")

cols = {"code": "代號", "name": "名稱", "industry": "產業", "close": "收盤", "pct": "漲跌幅", "pe": "本益比",
        "yield": "殖利率", "pb": "股價淨值比", "volume": "成交量（張）"}
res["volume"] = res["volume"] / 1000
show = res[[c for c in cols if c in res]].rename(columns=cols)
event = st.dataframe(
    show.style.format({"收盤": "{:,.2f}", "漲跌幅": "{:+.2f}%", "本益比": "{:.2f}", "殖利率": "{:.2f}%",
                       "股價淨值比": "{:.2f}", "成交量（張）": "{:,.0f}"}).map(ui.color_change, subset=["漲跌幅"]),
    hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", height=560)

rows = event.selection.rows if event and event.selection else []
if rows:
    ui.open_stock(str(show.iloc[rows[0]]["代號"]))

st.download_button("下載 CSV", show.to_csv(index=False).encode("utf-8-sig"), "screener.csv", "text/csv")
