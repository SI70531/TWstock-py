from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from twstock import ml, ui

st.title("報酬預測模型")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
KAGGLE = "https://www.kaggle.com/datasets/chadchiu/2000-2023-taiwan-stock-monthly-data"


@st.cache_data(show_spinner=False, max_entries=2)
def read_file(path: str) -> pd.DataFrame:
    return ml.load(path)


@st.cache_data(show_spinner=False, max_entries=2)
def read_upload(name: str, raw: bytes) -> pd.DataFrame:
    import io
    buf = io.BytesIO(raw)
    buf.name = name
    return ml.load(buf)


@st.cache_data(show_spinner=False)
def fake() -> pd.DataFrame:
    return ml.synthetic(300, (2000, 2023), 30)


# ---------------------------------------------------------------- 1. data
st.header("1. 資料")
local = sorted(p.name for p in DATA_DIR.glob("*") if p.suffix.lower() in (".pickle", ".pkl", ".csv"))
sources = [*(f"data/{n}" for n in local), "上傳檔案", "模擬資料（測試流程用）"]
src = st.radio("資料來源", sources, horizontal=True)
st.caption(f"台股月資料 2000–2023：[Kaggle]({KAGGLE})，把 rank_port_ml_lagclose10_2000-2023.pickle 放進 data/ 資料夾或直接上傳。")

df = None
try:
    if src == "上傳檔案":
        up = st.file_uploader("pickle 或 CSV", type=["pickle", "pkl", "csv"])
        if up is not None:
            with st.spinner("讀取中…"):
                df = read_upload(up.name, up.getvalue())
    elif src.startswith("模擬資料"):
        df = fake()
        st.warning("模擬資料：隨機產生，只用來測試流程，不是真實股價。")
    else:
        with st.spinner("讀取中…"):
            df = read_file(str(DATA_DIR / src.removeprefix("data/")))
except Exception as e:   # noqa: BLE001
    st.warning(f"讀不到：{e}")
if df is None:
    st.stop()

info = ml.describe(df)
feats = ml.feature_columns(df)
a, b, c, d, e = st.columns(5)
a.metric("筆數", f"{info['rows']:,}")
b.metric("股票數", f"{info['tickers']:,}")
c.metric("特徵 (x)", info["features"])
d.metric("期間", f"{info['first']}–{info['last']}")
e.metric("缺值比例", f"{info['missing_pct']:.2f}%")

with st.expander("資料內容與 y 分布"):
    st.dataframe(df.head(50), width="stretch")
    l, r = st.columns(2)
    y_clip = df[ml.Y_COL].clip(df[ml.Y_COL].quantile(0.005), df[ml.Y_COL].quantile(0.995))
    l.plotly_chart(px.histogram(y_clip, nbins=80, title="y（return）分布，去掉頭尾 0.5%").update_layout(showlegend=False, height=320),
                   width="stretch")
    per_year = df.groupby("Year")["ticker"].nunique().reset_index(name="股票數")
    r.plotly_chart(px.bar(per_year, x="Year", y="股票數", title="每年股票數").update_layout(height=320), width="stretch")
    st.dataframe(df[feats].describe().T, width="stretch")

# ---------------------------------------------------------------- 2. settings
st.header("2. 設定")
years = sorted(df["Year"].astype(int).unique())
with st.form("cfg"):
    c1, c2, c3 = st.columns(3)
    split_year = c1.select_slider("訓練集到哪一年（之後是測試集）", years[1:-1], value=min(2018, years[-2]))
    selector = c2.selectbox("特徵選擇方法", list(ml.SELECTORS), format_func=ml.SELECTORS.get)
    k = c3.slider("保留特徵數 k", 1, len(feats), min(20, len(feats)))
    c4, c5, c6 = st.columns(3)
    folds = c4.slider("交叉驗證折數", 2, 10, 5)
    groups = c5.select_slider("回測分組", [5, 10], value=10)
    max_rows = c6.select_slider("訓練集最多筆數（加快速度）", [50_000, 100_000, 200_000, 500_000, 0], value=200_000,
                                format_func=lambda v: "全部" if v == 0 else f"{v:,}")
    models = st.multiselect("模型", ml.MODEL_NAMES, default=ml.MODEL_NAMES, placeholder="選擇模型")
    go_ = st.form_submit_button("執行", type="primary", width="stretch")

if go_ and models:
    cfg = ml.Config(split_year=split_year, selector=selector, k=k, models=models, cv_splits=folds, groups=groups,
                    max_train_rows=max_rows or None)
    bar = st.progress(0.0, "讀取中…")
    try:
        st.session_state["ml_result"] = ml.run(df, cfg, lambda f, t: bar.progress(min(f, 1.0), t))
        st.session_state["ml_source"] = src
    except Exception as e:   # noqa: BLE001
        st.warning(f"執行失敗：{e}")
    bar.empty()

res: ml.Result | None = st.session_state.get("ml_result")
if res is None or st.session_state.get("ml_source") != src:
    st.stop()
cfg = res.config
pct = 100 / res.scale   # multiply a return by this to get percent

# ---------------------------------------------------------------- 3. feature selection
st.header("3. 特徵選擇")
st.caption(f"{ml.SELECTORS[cfg.selector]}，只用訓練集（≤ {cfg.split_year}）計算，保留前 {cfg.k} 個")
top = res.ranking.head(max(cfg.k, 30)).iloc[::-1]
fig = go.Figure(go.Bar(x=top["score"], y=top["feature"], orientation="h",
                       marker_color=[ui.ORANGE if f in res.selected else "#475569" for f in top["feature"]]))
fig.update_layout(height=max(320, 18 * len(top)), margin=dict(l=0, r=0, t=10, b=0))
st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- 4. cross validation
st.header("4. 交叉驗證（walk-forward）")
st.caption("訓練期間依時間切成連續區塊，每一折用過去訓練、下一段驗證，避免用到未來資料")
cv_all = pd.concat([d.assign(模型=n) for n, d in res.cv.items()], ignore_index=True)
fig = px.line(cv_all, x="fold", y="IC", color="模型", markers=True, hover_data=["驗證期間", "R²", "方向正確率"])
fig.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0), xaxis=dict(dtick=1))
st.plotly_chart(fig, width="stretch")
summary = cv_all.groupby("模型")[["R²", "MSE", "方向正確率", "IC"]].agg(["mean", "std"])
summary.columns = [f"{a} {'平均' if b == 'mean' else '標準差'}" for a, b in summary.columns]
st.dataframe(summary.style.format("{:.4f}"), width="stretch")

# ---------------------------------------------------------------- 5. test set
st.header(f"5. 測試集（{cfg.split_year + 1} 之後）")
t = res.test.copy()
st.dataframe(t.style.format({"R²": "{:.4f}", "MSE": "{:.6f}", "方向正確率": "{:.2%}", "IC": "{:.4f}", "CV 平均 IC": "{:.4f}",
                             "多空年化報酬": "{:+.2%}", "多空夏普": "{:.2f}"}),
             hide_index=True, width="stretch")
st.caption("IC：每個月預測值與實際報酬的排序相關，再取平均；個股月報酬雜訊很大，R² 接近 0 是正常的，排序能力 (IC) 才是重點")

best = t["模型"].iloc[0]
name = st.selectbox("看哪個模型", list(res.predictions), index=list(res.predictions).index(best))

# ---------------------------------------------------------------- 6. backtest
st.header("6. 分組回測")
l, r = st.columns(2)
with l:
    g = res.groups[name] * pct
    fig = go.Figure(go.Bar(x=[f"G{i}" for i in g.index], y=g.values, marker_color=[ui.up() if v >= 0 else ui.down() for v in g.values]))
    fig.update_layout(title=f"{name}：各組平均月報酬 (%)（G1 預測最低 → G{cfg.groups} 最高）", height=360, margin=dict(l=0, r=0, t=40, b=0))
    st.plotly_chart(fig, width="stretch")
with r:
    bt = res.backtests[name]
    cum = (1 + bt / res.scale).cumprod()
    x = pd.to_datetime(cum.index.astype(str), format="%Y%m")
    fig = go.Figure()
    for col, colr in (("多空", ui.ORANGE), ("多方 (最高組)", ui.up()), ("空方 (最低組)", ui.down()), ("全市場平均", "#94a3b8")):
        fig.add_trace(go.Scatter(x=x, y=cum[col], name=col, line=dict(color=colr, width=2 if col == "多空" else 1.3)))
    fig.update_layout(title="累積淨值（起始 1）", height=360, margin=dict(l=0, r=0, t=40, b=0), legend=dict(orientation="h"))
    st.plotly_chart(fig, width="stretch")

stats = pd.DataFrame({col: ml.portfolio_stats(bt[col], res.scale) for col in bt.columns}).T
st.dataframe(stats.style.format({"年化報酬": "{:+.2%}", "年化夏普": "{:.2f}", "月勝率": "{:.1%}", "最大回落": "{:.1%}"}),
             width="stretch")

with st.expander("全部模型的多空累積淨值"):
    fig = go.Figure()
    for n, b_ in res.backtests.items():
        c_ = (1 + b_["多空"] / res.scale).cumprod()
        fig.add_trace(go.Scatter(x=pd.to_datetime(c_.index.astype(str), format="%Y%m"), y=c_, name=n))
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"))
    st.plotly_chart(fig, width="stretch")

with st.expander("預測值 vs 實際報酬（抽樣 5,000 筆）"):
    sp = res.split
    s = pd.DataFrame({"預測": res.predictions[name] * pct, "實際": sp.y_test.to_numpy() * pct})
    s = s.sample(min(5000, len(s)), random_state=0)
    fig = px.scatter(s, x="預測", y="實際", opacity=0.3)
    fig.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- 7. picks
st.header("7. 模型選股")
sp = res.split
picks = pd.DataFrame({"period": sp.p_test.to_numpy(), "ticker": sp.t_test.astype(str).to_numpy(),
                      "預測報酬": res.predictions[name] * pct, "實際報酬": sp.y_test.to_numpy() * pct})
months = sorted(picks["period"].unique())
m = st.select_slider("月份", months, value=months[-1], format_func=lambda p: f"{p // 100}/{p % 100:02d}")
top = picks[picks["period"] == m].nlargest(20, "預測報酬")[["ticker", "預測報酬", "實際報酬"]]
st.caption(f"{name} 在 {m // 100}/{m % 100:02d} 預測報酬最高的 20 檔，以及當月實際報酬；點一列打開個股分析")
ev = st.dataframe(top.style.format({"預測報酬": "{:+.2f}%", "實際報酬": "{:+.2f}%"}).map(ui.color_change, subset=["實際報酬"]),
                  hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row")
if ev and ev.selection and ev.selection.rows:
    code = str(top.iloc[ev.selection.rows[0]]["ticker"]).split()[0]
    ui.open_stock(code)
hit = float((top["實際報酬"] > picks.loc[picks["period"] == m, "實際報酬"].mean()).mean())
st.caption(f"這 20 檔中 {hit:.0%} 打敗當月全市場平均")
