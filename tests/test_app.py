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


import tempfile  # noqa: E402

from twstock import store  # noqa: E402

store.ROOT = __import__("pathlib").Path(tempfile.mkdtemp())   # tests never touch data/
store.put("holdings", [{"code": "2330", "shares": 1000, "cost": 500000}, {"code": "1101", "shares": 2000, "cost": 80000}])
store.put("cash", 100000)


def run_page(name, **state):
    at = AppTest.from_file(str(ROOT / "views" / f"{name}.py"), default_timeout=300)
    at.session_state["_pages"] = {}
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


PAGES = ["overview", "industry", "chips", "stocks", "stock", "holdings", "analysis", "review", "calendar_page", "markets", "lab", "settings"]


def test_every_page_runs():
    for name in PAGES:
        run_page(name, stock_code="2330")


def test_tabs_and_tools():
    at = run_page("stock", stock_code="2330")
    for extra in ("MACD", "KD", "RSI", "乖離率"):
        at.selectbox[1].set_value(extra).run()
        assert not at.exception, [e.value for e in at.exception]
    for i, tool in enumerate(["技術情境", "策略回測", "時光機", "同業比較", "敏感度", "交易日誌", "事件日曆", "提示詞"]):
        at = run_page("lab", stock_code="2330")
        at.segmented_control[0].set_value(tool).run()
        assert not at.exception, (tool, [e.value for e in at.exception])
        for b in at.button:
            if b.label in ("回測", "重播一萬次", "計算"):
                b.click().run()
                assert not at.exception, (tool, [e.value for e in at.exception])


def test_deep_data_tabs():
    for t in ["營收", "財報", "EPS", "股利", "籌碼", "本益比河流圖", "股權分散"]:
        at = run_page("stock", stock_code="2330")
        at.segmented_control[0].set_value(t).run()
        assert not at.exception, (t, [e.value for e in at.exception])


def test_sub_controls():
    at = run_page("chips")
    for v in ("外資", "投信"):
        at.segmented_control[0].set_value(v).run()
    at.toggle[0].set_value(True).run()
    assert not at.exception, [e.value for e in at.exception]
    at = run_page("stocks")
    at.segmented_control[0].set_value("強勢股").run()
    assert not at.exception, [e.value for e in at.exception]
    at = run_page("holdings")
    at.segmented_control[0].set_value("模擬交易").run()
    assert not at.exception, [e.value for e in at.exception]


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
