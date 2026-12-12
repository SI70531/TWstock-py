"""Machine-learning pipeline for the Python final project (course topic 4-(1)):
predict next-month stock returns (y) from the features (x) of the 2000-2023 Taiwan stock monthly dataset
(Kaggle: chadchiu/2000-2023-taiwan-stock-monthly-data, file rank_port_ml_lagclose10_2000-2023.pickle).

Steps
  1. load      read the pickle (pd.read_pickle); y = return, id columns = Year, Month, ticker, x = every other numeric column
  2. split     by time: train on the years up to `split_year`, test on the years after (no look-ahead)
  3. select    rank the features on the training set only (F-test, mutual information, Lasso or random forest) and keep the top k
  4. CV        walk-forward cross validation on the training months (each fold trains on the past, validates on the next block)
  5. fit/test  refit every model on the whole training set and score it on the test years
  6. backtest  each month sort stocks by predicted return into groups; long the top group, short the bottom one

The module has no Streamlit code, so `ml/train.py` and the Colab notebook use exactly the same steps as the app.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.feature_selection import f_regression, mutual_info_regression
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Lasso, LinearRegression, Ridge
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ID_COLS = ("Year", "Month", "ticker")
Y_COL = "return"

JOBS = 1 if sys.platform == "emscripten" else -1   # the browser (Pyodide) has no worker processes

MODEL_NAMES = ["線性迴歸", "Ridge", "Lasso", "隨機森林", "梯度提升", "神經網路 (MLP)"]
SELECTORS = {"f_test": "F 檢定 (f_regression)", "mutual_info": "互資訊 (mutual information)",
             "lasso": "Lasso 係數", "random_forest": "隨機森林重要度"}


# ---------------------------------------------------------------- 1. load
def load(path_or_buffer) -> pd.DataFrame:
    """Read the course pickle (or a CSV with the same columns)."""
    name = str(getattr(path_or_buffer, "name", path_or_buffer))
    df = pd.read_csv(path_or_buffer) if name.lower().endswith(".csv") else pd.read_pickle(path_or_buffer)
    if not isinstance(df, pd.DataFrame):
        raise ValueError("檔案內容不是 DataFrame")
    df = df.reset_index(drop=df.index.name is None or df.index.name in df.columns)
    missing = [c for c in (*ID_COLS, Y_COL) if c not in df.columns]
    if missing:
        raise ValueError(f"缺少欄位：{', '.join(missing)}")
    return df


def feature_columns(df: pd.DataFrame, y_col: str = Y_COL) -> list[str]:
    """x = every numeric column except y and the id columns."""
    skip = {y_col, *ID_COLS}
    return [c for c in df.columns if c not in skip and pd.api.types.is_numeric_dtype(df[c])]


def period(df: pd.DataFrame) -> pd.Series:
    return df["Year"].astype(int) * 100 + df["Month"].astype(int)


def describe(df: pd.DataFrame, y_col: str = Y_COL) -> dict:
    feats = feature_columns(df, y_col)
    return {
        "rows": len(df), "tickers": df["ticker"].nunique(), "features": len(feats),
        "first": f"{int(df['Year'].min())}", "last": f"{int(df['Year'].max())}",
        "months": period(df).nunique(), "missing_pct": float(df[feats].isna().mean().mean() * 100),
        "y_mean": float(df[y_col].mean()), "y_std": float(df[y_col].std()),
    }


# ---------------------------------------------------------------- 2. split
@dataclass
class Split:
    X_train: pd.DataFrame
    y_train: pd.Series
    p_train: pd.Series
    X_test: pd.DataFrame
    y_test: pd.Series
    p_test: pd.Series
    t_test: pd.Series


def time_split(df: pd.DataFrame, split_year: int, features: list[str], y_col: str = Y_COL,
               max_train_rows: int | None = None, seed: int = 0) -> Split:
    df = df.dropna(subset=[y_col])
    tr, te = df[df["Year"] <= split_year], df[df["Year"] > split_year]
    if tr.empty or te.empty:
        raise ValueError("切分年份讓訓練集或測試集是空的")
    if max_train_rows and len(tr) > max_train_rows:
        tr = tr.sample(max_train_rows, random_state=seed)
    tr = tr.sort_values(["Year", "Month"])
    return Split(tr[features], tr[y_col], period(tr), te[features], te[y_col], period(te), te["ticker"])


# ---------------------------------------------------------------- 3. feature selection
def rank_features(X: pd.DataFrame, y: pd.Series, method: str = "f_test", seed: int = 0, sample: int = 50_000) -> pd.DataFrame:
    """Score every feature on the training data. Returns feature, score (higher = more useful), sorted."""
    if len(X) > sample:
        idx = X.sample(sample, random_state=seed).index
        X, y = X.loc[idx], y.loc[idx]
    Xi = pd.DataFrame(SimpleImputer(strategy="median").fit_transform(X), columns=X.columns)
    if method == "f_test":
        score, _ = f_regression(Xi, y)
    elif method == "mutual_info":
        score = mutual_info_regression(Xi, y, random_state=seed)
    elif method == "lasso":
        m = Lasso(alpha=_lasso_alpha(y), max_iter=5000).fit(StandardScaler().fit_transform(Xi), y)
        score = np.abs(m.coef_)
    elif method == "random_forest":
        m = RandomForestRegressor(n_estimators=100, max_depth=6, min_samples_leaf=50, n_jobs=JOBS, random_state=seed).fit(Xi, y)
        score = m.feature_importances_
    else:
        raise ValueError(method)
    out = pd.DataFrame({"feature": X.columns, "score": np.nan_to_num(score)})
    return out.sort_values("score", ascending=False).reset_index(drop=True)


def _lasso_alpha(y: pd.Series) -> float:
    return float(y.std()) * 0.01


# ---------------------------------------------------------------- models
def make_model(name: str, y_std: float = 1.0, seed: int = 0):
    imp = SimpleImputer(strategy="median")
    if name == "線性迴歸":
        return make_pipeline(imp, StandardScaler(), LinearRegression())
    if name == "Ridge":
        return make_pipeline(imp, StandardScaler(), Ridge(alpha=10.0))
    if name == "Lasso":
        return make_pipeline(imp, StandardScaler(), Lasso(alpha=y_std * 0.01, max_iter=5000))
    if name == "隨機森林":
        return make_pipeline(imp, RandomForestRegressor(n_estimators=150, max_depth=6, min_samples_leaf=100,
                                                        max_features=0.5, n_jobs=JOBS, random_state=seed))
    if name == "梯度提升":
        return make_pipeline(imp, HistGradientBoostingRegressor(max_depth=4, learning_rate=0.05, max_iter=200,
                                                                min_samples_leaf=100, random_state=seed))
    if name == "神經網路 (MLP)":
        return make_pipeline(imp, StandardScaler(), MLPRegressor(hidden_layer_sizes=(64, 32), alpha=1e-3,
                                                                 learning_rate_init=1e-3, max_iter=200,
                                                                 early_stopping=True, random_state=seed))
    raise ValueError(name)


# ---------------------------------------------------------------- metrics
def monthly_ic(pred, actual, periods) -> float:
    """Information coefficient: mean over months of the rank correlation between predicted and actual returns."""
    d = pd.DataFrame({"p": np.asarray(pred), "a": np.asarray(actual), "t": np.asarray(periods)})
    ics = d.groupby("t").apply(lambda g: g["p"].rank().corr(g["a"].rank()) if len(g) > 2 else np.nan, include_groups=False)
    return float(ics.mean())


def scores(pred, actual, periods) -> dict:
    pred, actual = np.asarray(pred), np.asarray(actual)
    return {
        "R²": r2_score(actual, pred),
        "MSE": mean_squared_error(actual, pred),
        "方向正確率": float(np.mean(np.sign(pred) == np.sign(actual))),
        "IC": monthly_ic(pred, actual, periods),
    }


# ---------------------------------------------------------------- 4. walk-forward cross validation
def walk_forward_cv(name: str, X: pd.DataFrame, y: pd.Series, periods: pd.Series, n_splits: int = 5, seed: int = 0) -> pd.DataFrame:
    """The training months are cut into n_splits + 1 consecutive blocks; fold i trains on blocks 0..i, validates on block i+1."""
    months = np.sort(periods.unique())
    blocks = np.array_split(months, n_splits + 1)
    rows = []
    for i in range(n_splits):
        tr_m, va_m = np.concatenate(blocks[: i + 1]), blocks[i + 1]
        tr, va = periods.isin(tr_m).to_numpy(), periods.isin(va_m).to_numpy()
        m = make_model(name, float(y.std()), seed).fit(X[tr], y[tr])
        s = scores(m.predict(X[va]), y[va], periods[va])
        rows.append({"fold": i + 1, "驗證期間": f"{va_m[0]}–{va_m[-1]}", **s})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 6. long-short backtest
def backtest(pred, actual, periods, groups: int = 10) -> pd.DataFrame:
    """Each month: sort stocks by predicted return into `groups` groups (1 = lowest, groups = highest),
    take the mean actual return of each group. Long-short = top group minus bottom group."""
    d = pd.DataFrame({"p": np.asarray(pred), "a": np.asarray(actual), "t": np.asarray(periods)})
    d["g"] = d.groupby("t")["p"].transform(lambda s: pd.qcut(s.rank(method="first"), groups, labels=False) + 1 if len(s) >= groups else np.nan)
    m = d.dropna(subset=["g"]).pivot_table(index="t", columns="g", values="a", aggfunc="mean")
    m.columns = [int(c) for c in m.columns]
    out = pd.DataFrame(index=m.index)
    out["多方 (最高組)"] = m[groups]
    out["空方 (最低組)"] = m[1]
    out["多空"] = m[groups] - m[1]
    out["全市場平均"] = d.groupby("t")["a"].mean()
    return out


def return_scale(y: pd.Series) -> float:
    """1 if returns are decimals (0.05 = 5%), 100 if they are already percent."""
    return 100.0 if y.abs().quantile(0.9) > 1.5 else 1.0


def portfolio_stats(r: pd.Series, scale: float = 1.0) -> dict:
    r = r.dropna() / scale
    ann = (1 + r).prod() ** (12 / len(r)) - 1 if len(r) else np.nan
    sharpe = r.mean() / r.std() * np.sqrt(12) if r.std() > 0 else np.nan
    cum = (1 + r).cumprod()
    mdd = (cum / cum.cummax() - 1).min()
    return {"年化報酬": ann, "年化夏普": sharpe, "月勝率": float((r > 0).mean()), "最大回落": mdd}


def group_means(pred, actual, periods, groups: int = 10) -> pd.Series:
    """Average actual return of each predicted-return group over all months (should rise from group 1 to the top)."""
    d = pd.DataFrame({"p": np.asarray(pred), "a": np.asarray(actual), "t": np.asarray(periods)})
    d["g"] = d.groupby("t")["p"].transform(lambda s: pd.qcut(s.rank(method="first"), groups, labels=False) + 1 if len(s) >= groups else np.nan)
    return d.dropna().groupby(d["g"].dropna().astype(int))["a"].mean()


# ---------------------------------------------------------------- the whole experiment
@dataclass
class Config:
    split_year: int = 2018
    selector: str = "f_test"
    k: int = 20
    models: list[str] = field(default_factory=lambda: list(MODEL_NAMES))
    cv_splits: int = 5
    groups: int = 10
    max_train_rows: int | None = 200_000
    seed: int = 0


@dataclass
class Result:
    config: Config
    ranking: pd.DataFrame
    selected: list[str]
    cv: dict[str, pd.DataFrame]
    test: pd.DataFrame
    predictions: dict[str, np.ndarray]
    backtests: dict[str, pd.DataFrame]
    groups: dict[str, pd.Series]
    split: Split
    scale: float


def run(df: pd.DataFrame, cfg: Config, progress=None) -> Result:
    """Run steps 2-6. `progress(fraction, text)` is called along the way when given."""
    say = progress or (lambda f, t: None)
    feats = feature_columns(df)
    sp = time_split(df, cfg.split_year, feats, max_train_rows=cfg.max_train_rows, seed=cfg.seed)
    say(0.05, "特徵選擇")
    ranking = rank_features(sp.X_train, sp.y_train, cfg.selector, cfg.seed)
    selected = ranking["feature"].head(cfg.k).tolist()
    Xtr, Xte = sp.X_train[selected].reset_index(drop=True), sp.X_test[selected].reset_index(drop=True)
    ytr, yte = sp.y_train.reset_index(drop=True), sp.y_test.reset_index(drop=True)
    ptr, pte = sp.p_train.reset_index(drop=True), sp.p_test.reset_index(drop=True)
    scale = return_scale(ytr)

    cv, test_rows, preds, bts, grs = {}, [], {}, {}, {}
    n = len(cfg.models)
    for i, name in enumerate(cfg.models):
        say(0.1 + 0.85 * i / n, f"{name}：交叉驗證")
        cv[name] = walk_forward_cv(name, Xtr, ytr, ptr, cfg.cv_splits, cfg.seed)
        say(0.1 + 0.85 * (i + 0.7) / n, f"{name}：測試")
        m = make_model(name, float(ytr.std()), cfg.seed).fit(Xtr, ytr)
        p = m.predict(Xte)
        preds[name] = p
        bt = backtest(p, yte, pte, cfg.groups)
        bts[name] = bt
        grs[name] = group_means(p, yte, pte, cfg.groups)
        st = portfolio_stats(bt["多空"], scale)
        test_rows.append({"模型": name, **scores(p, yte, pte),
                          "CV 平均 IC": cv[name]["IC"].mean(), "多空年化報酬": st["年化報酬"], "多空夏普": st["年化夏普"]})
    say(1.0, "完成")
    test = pd.DataFrame(test_rows).sort_values("IC", ascending=False).reset_index(drop=True)
    return Result(cfg, ranking, selected, cv, test, preds, bts, grs, sp, scale)


def synthetic(n_tickers: int = 300, years: tuple[int, int] = (2000, 2023), n_features: int = 30, seed: int = 0) -> pd.DataFrame:
    """A made-up dataset with the course pickle's columns, for tests and for trying the pipeline offline.
    Never shown as real data: the app labels it 模擬資料."""
    rng = np.random.default_rng(seed)
    rows = []
    for yr in range(years[0], years[1] + 1):
        for mo in range(1, 13):
            X = rng.normal(size=(n_tickers, n_features))
            mkt = rng.normal(0.008, 0.05)
            y = mkt + 0.01 * X[:, 0] - 0.008 * X[:, 1] + 0.005 * np.tanh(X[:, 2] * X[:, 3]) + rng.normal(0, 0.08, n_tickers)
            d = pd.DataFrame(X, columns=[f"x{j + 1}" for j in range(n_features)])
            d.insert(0, "ticker", [f"{1101 + t}" for t in range(n_tickers)])
            d.insert(0, "Month", mo)
            d.insert(0, "Year", yr)
            d["return"] = y
            rows.append(d)
    return pd.concat(rows, ignore_index=True)
