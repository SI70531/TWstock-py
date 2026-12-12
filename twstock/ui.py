"""Streamlit helpers shared by the pages: cached loaders, the 讀不到 message, number formats, chart colours."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import data, store

ORANGE, BLUE, PURPLE, GREY = "#ff8a3d", "#60a5fa", "#c084fc", "#9ca3af"
FLAT = GREY


def _colors():
    red, green = "#ff4d4f", "#22c55e"
    return (red, green) if store.prefs().get("up_red", True) else (green, red)


def up() -> str:
    return _colors()[0]


def down() -> str:
    return _colors()[1]


# kept as module attributes for older pages
UP, DOWN = "#ff4d4f", "#22c55e"

# ---------------------------------------------------------------- cached loaders
C10, C30, CDAY = 600, 1800, 86400


@st.cache_data(ttl=C10, show_spinner=False)
def history(code: str, days: int) -> pd.DataFrame:
    return data.price_history(code, days)


@st.cache_data(ttl=C10, show_spinner=False)
def day_all() -> pd.DataFrame:
    return data.twse_day_all()


@st.cache_data(ttl=C10, show_spinner=False)
def otc() -> pd.DataFrame:
    return data.otc_list()[1]


def market() -> pd.DataFrame:
    """Listed stocks plus 上櫃 / 興櫃 when that list can be read (with a market column)."""
    a = day_all().assign(market="上市")
    try:
        b = otc().copy()
        b["market"] = b["market"].map({"otc": "上櫃", "esb": "興櫃"}).fillna("上櫃")
        b["date"] = a["date"].iloc[0] if len(a) else ""
        a = pd.concat([a, b[[c for c in a.columns if c in b.columns]]], ignore_index=True)
    except Exception:   # noqa: BLE001 - the OTC list is optional
        pass
    return a.drop_duplicates("code")


@st.cache_data(ttl=3600, show_spinner=False)
def valuation() -> pd.DataFrame:
    return data.twse_valuation()


@st.cache_data(ttl=CDAY, show_spinner=False)
def stocks() -> pd.DataFrame:
    return data.stock_list()


@st.cache_data(ttl=C30, show_spinner=False)
def inst(code: str, days: int = 30) -> pd.DataFrame:
    return data.institutional(code, days)


@st.cache_data(ttl=C30, show_spinner=False)
def market_inst(days: int = 30) -> pd.DataFrame:
    return data.market_institutional(days)


@st.cache_data(ttl=C10, show_spinner=False)
def quote(code: str) -> dict:
    return data.last_quote(code)


@st.cache_data(ttl=C30, show_spinner=False)
def cached(fn_name: str, *args):
    """Generic cache for any twstock.data function by name."""
    return getattr(data, fn_name)(*args)


def load(fn, *args, quiet: bool = False):
    """Run a loader; on failure show 讀不到 with the reason and return None (never stale or sample data)."""
    try:
        with st.spinner("讀取中…"):
            return fn(*args)
    except data.DataError as e:
        if not quiet:
            st.warning(f"讀不到：{e}")
    except Exception as e:   # noqa: BLE001 - any other failure is still shown, not hidden
        if not quiet:
            st.warning(f"讀不到：{type(e).__name__}")
    return None


def get(fn_name: str, *args, quiet: bool = False):
    return load(cached, fn_name, *args, quiet=quiet)


def no_server(what: str):
    """Features that need the original site's server (AI notes, LINE, accounts, live quotes) are not in this version."""
    st.warning(f"讀不到：{what}需要連線到伺服器，這個版本沒有連線。")


# ---------------------------------------------------------------- names and lookups
def names() -> dict:
    try:
        s = stocks()
        return dict(zip(s["code"], s["name"]))
    except Exception:   # noqa: BLE001
        return {}


def industries() -> dict:
    try:
        s = stocks()
        return dict(zip(s["code"], s["industry"]))
    except Exception:   # noqa: BLE001
        return {}


def name_of(code: str) -> str:
    return names().get(code, "")


def last_prices(codes) -> dict:
    out = {}
    try:
        m = market().set_index("code")["close"]
        out = {c: m[c] for c in codes if c in m and pd.notna(m[c])}
    except Exception:   # noqa: BLE001
        pass
    for c in codes:
        if c not in out:
            try:
                out[c] = quote(c)["close"]
            except Exception:   # noqa: BLE001
                pass
    return out


# ---------------------------------------------------------------- formats
def pct(v) -> str:
    """Percent change always with a sign and two decimals, e.g. +0.00%."""
    return "—" if v is None or pd.isna(v) else f"{v:+.2f}%"


def num(v, d: int = 2) -> str:
    return "—" if v is None or pd.isna(v) else f"{v:,.{d}f}"


def signed(v, d: int = 0) -> str:
    return "—" if v is None or pd.isna(v) else f"{v:+,.{d}f}"


def color_change(v) -> str:
    if v is None or (isinstance(v, (int, float)) and pd.isna(v)) or not isinstance(v, (int, float)) or v == 0:
        return f"color: {FLAT}"
    return f"color: {up() if v > 0 else down()}"


def styled(df: pd.DataFrame, fmt: dict, tone: list | None = None):
    s = df.style.format(fmt, na_rep="—")
    if tone:
        s = s.map(color_change, subset=[c for c in tone if c in df.columns])
    return s


def table(df, fmt=None, tone=None, **kw):
    return st.dataframe(styled(df, fmt or {}, tone), hide_index=True, width="stretch", **kw)


def layout(fig: go.Figure, h: int = 320, legend: bool = True) -> go.Figure:
    fig.update_layout(height=h, margin=dict(l=0, r=0, t=30, b=0), hovermode="x unified",
                      legend=dict(orientation="h", y=1.08) if legend else None, showlegend=legend)
    return fig


def chart(fig, key=None):
    st.plotly_chart(fig, width="stretch", key=key)


def line_chart(df: pd.DataFrame, x: str, ys: list[str], colors=None, h=300, title=None, key=None):
    fig = go.Figure()
    for i, y in enumerate(ys):
        fig.add_trace(go.Scatter(x=df[x], y=df[y], name=y, line=dict(width=1.6, color=(colors or [ORANGE, BLUE, PURPLE, GREY])[i % 4])))
    if title:
        fig.update_layout(title=title)
    chart(layout(fig, h), key)


def bars_signed(x, y, name="", h=300, key=None, title=None):
    fig = go.Figure(go.Bar(x=x, y=y, name=name, marker_color=[up() if v >= 0 else down() for v in pd.Series(y).fillna(0)]))
    if title:
        fig.update_layout(title=title)
    chart(layout(fig, h, legend=False), key)


def open_stock(code: str):
    st.session_state["stock_code"] = str(code)
    st.switch_page(st.session_state["_pages"]["stock"])


def pick_row(event, df: pd.DataFrame, col: str = "代號"):
    """Open the stock of a clicked dataframe row."""
    rows = event.selection.rows if event and getattr(event, "selection", None) else []
    if rows:
        open_stock(str(df.iloc[rows[0]][col]))


def click_table(df: pd.DataFrame, fmt=None, tone=None, key=None, height=None, col="代號"):
    """A table where clicking a row opens that stock."""
    kw = {"height": height} if height else {}
    ev = st.dataframe(styled(df, fmt or {}, tone), hide_index=True, width="stretch", on_select="rerun",
                      selection_mode="single-row", key=key, **kw)
    pick_row(ev, df, col)
