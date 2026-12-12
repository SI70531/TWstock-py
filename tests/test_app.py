"""Runs every page offline with stand-in data and checks that nothing raises.
python -m pytest tests  (or: python tests/test_app.py)"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import fake_data  # noqa: E402
from twstock import indicators as ind  # noqa: E402
from twstock import ml  # noqa: E402

fake_data.install()


def run_page(name, **state):
    at = AppTest.from_file(str(ROOT / "views" / f"{name}.py"), default_timeout=300)
    at.session_state["_pages"] = {}
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_overview():
    at = run_page("overview")
    assert len(at.metric) == 2 and not at.warning


def test_stock_page():
    for extra in ("MACD", "KD", "RSI", "乖離率"):
        at = run_page("stock", stock_code="2330")
        at.selectbox[1].set_value(extra).run()
        assert not at.exception and not at.warning


def test_watchlist():
    at = run_page("watchlist")
    assert not at.exception


def test_screener():
    at = run_page("screener")
    assert not at.warning


def test_model_page():
    at = run_page("model")
    at.radio[0].set_value("模擬資料（測試流程用）").run()
    at.multiselect[0].set_value(["Ridge", "梯度提升"]).run()
    at.button[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert "ml_result" in at.session_state


def test_indicators():
    h = fake_data._hist("2330", 300)
    assert ind.rsi(h["close"]).dropna().between(0, 100).all()
    k = ind.kd(h).dropna()
    assert k["K"].between(0, 100).all()
    m = ind.macd(h["close"]).dropna()
    assert np.allclose(m["OSC"], m["DIF"] - m["MACD"])
    assert np.isclose(ind.sma(pd.Series([1, 2, 3, 4.0]), 2).iloc[-1], 3.5)


def test_ml_no_lookahead():
    df = ml.synthetic(60, (2010, 2016), 8)
    sp = ml.time_split(df, 2014, ml.feature_columns(df))
    assert sp.p_train.max() < sp.p_test.min()


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
