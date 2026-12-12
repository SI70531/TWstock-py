"""Streamlit helpers shared by the pages: cached loaders, the 讀不到 message, number formats, chart colours."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import data

UP, DOWN, FLAT = "#ff4d4f", "#22c55e", "#9ca3af"   # Taiwan colours: red up, green down
ORANGE, BLUE, PURPLE = "#ff8a3d", "#60a5fa", "#c084fc"


@st.cache_data(ttl=600, show_spinner=False)
def history(code: str, days: int) -> pd.DataFrame:
    return data.price_history(code, days)


@st.cache_data(ttl=600, show_spinner=False)
def day_all() -> pd.DataFrame:
    return data.twse_day_all()


@st.cache_data(ttl=3600, show_spinner=False)
def valuation() -> pd.DataFrame:
    return data.twse_valuation()


@st.cache_data(ttl=86400, show_spinner=False)
def stocks() -> pd.DataFrame:
    return data.stock_list()


@st.cache_data(ttl=1800, show_spinner=False)
def inst(code: str, days: int = 30) -> pd.DataFrame:
    return data.institutional(code, days)


@st.cache_data(ttl=1800, show_spinner=False)
def market_inst(days: int = 30) -> pd.DataFrame:
    return data.market_institutional(days)


@st.cache_data(ttl=600, show_spinner=False)
def quote(code: str) -> dict:
    return data.last_quote(code)


def load(fn, *args):
    """Run a loader; on failure show 讀不到 with the reason and return None (never stale or sample data)."""
    try:
        with st.spinner("讀取中…"):
            return fn(*args)
    except data.DataError as e:
        st.warning(f"讀不到：{e}")
    except Exception as e:   # noqa: BLE001 - any other failure is still shown, not hidden
        st.warning(f"讀不到：{type(e).__name__}")
    return None


def name_of(code: str) -> str:
    try:
        s = stocks()
        hit = s.loc[s["code"] == code, "name"]
        return hit.iloc[0] if len(hit) else ""
    except Exception:   # noqa: BLE001
        return ""


def pct(v) -> str:
    """Percent change always with a sign and two decimals, e.g. +0.00%."""
    return "—" if v is None or pd.isna(v) else f"{v:+.2f}%"


def num(v, d: int = 2) -> str:
    return "—" if v is None or pd.isna(v) else f"{v:,.{d}f}"


def color_change(v) -> str:
    if v is None or pd.isna(v) or v == 0:
        return f"color: {FLAT}"
    return f"color: {UP if v > 0 else DOWN}"


def open_stock(code: str):
    st.session_state["stock_code"] = code
    st.switch_page(st.session_state["_pages"]["stock"])
