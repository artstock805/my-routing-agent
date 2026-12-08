"""Black terminal theme: palette, global CSS, and shared Plotly figure styling.

Ported from v1 ``trading-dashboard/app.py``'s inline CSS/style block (module
scope, mixed with layout code -- see docs/audit_v1.md PY-009). Split out here
so the palette and :func:`style_fig` are importable and unit-testable without
a running Streamlit session.

Pure data + one Plotly-mutating helper: no yfinance import (streamlit/plotly
are fine in ``ui/``, see docs/architecture.md section 3).
"""

from __future__ import annotations

import plotly.graph_objects as go

BG, PANEL, BORDER, GRID = "#000000", "#070707", "#1c1c1c", "#141414"
TEXT, DIM = "#d4d4d4", "#7a7a7a"
ORANGE, GREEN, RED = "#ff8c00", "#22c55e", "#ef4444"
CYAN, BLUE, PURPLE, MAGENTA, YELLOW = "#22d3ee", "#3b82f6", "#a78bfa", "#d946ef", "#facc15"
MONO = "'JetBrains Mono', 'IBM Plex Mono', Consolas, monospace"

#: Regime label (0=Bear/1=Sideways/2=Bull) -> display color, matches v1.
REGIME_COLOR: dict[int, str] = {0: RED, 1: "#a3a3a3", 2: GREEN}
REGIME_NAME: dict[int, str] = {0: "BEAR", 1: "SIDEWAYS", 2: "BULL"}
#: Position (+1/0/-1) -> (label, color), matches v1's POS_NAME.
POS_NAME: dict[int, tuple[str, str]] = {
    1: ("LONG", GREEN),
    0: ("FLAT", "#a3a3a3"),
    -1: ("SHORT", RED),
}
#: Price-chart period selector -> months of history (None = ALL).
PERIODS: dict[str, int | None] = {"1M": 1, "3M": 3, "6M": 6, "1Y": 12, "5Y": 60, "ALL": None}

GLOBAL_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&display=swap');
html, body, .stApp, .stApp * {{ font-family: {MONO} !important; }}
/* keep Streamlit's icon ligatures ("info", "expand_more") rendering as icons */
.stApp [data-testid="stIconMaterial"] {{ font-family: 'Material Symbols Rounded' !important; }}
.stApp {{ background: {BG}; }}
[data-testid="stHeader"] {{ background: {BG}; height: 2.2rem; }}
[data-testid="stDecoration"] {{ display: none; }}
.block-container {{ padding: 2.4rem 0.9rem 3.2rem !important; max-width: 100% !important; }}
[data-testid="stSidebar"] {{ border-right: 1px solid {BORDER}; }}
[data-testid="stSidebar"] h2 {{ color: {ORANGE}; font-size: .85rem; letter-spacing: .15em; }}
[data-testid="stVerticalBlock"] {{ gap: .55rem; }}

.mt-top {{ display:flex; flex-wrap:wrap; align-items:center; gap:.2rem 1.1rem; padding:.45rem .8rem;
  background:#050505; border:1px solid {BORDER}; font-size:.8rem; color:{DIM}; letter-spacing:.06em; }}
.mt-top .brand {{ color:{ORANGE}; font-weight:700; }} .mt-top .brand b {{ color:#fff; }}
.mt-top .sep {{ color:#333; }} .mt-top .live {{ color:{GREEN}; font-weight:700; }}
.mt-top .live::before {{ content:"\\25CF "; }} .mt-top .w {{ color:#e5e5e5; }}
.mt-top .o {{ color:{ORANGE}; }} .mt-top .g {{ color:{GREEN}; }}
.mt-top .right {{ margin-left:auto; }}
.mt-title {{ font-size:1.05rem; font-weight:700; letter-spacing:.18em; color:{ORANGE}; white-space:nowrap; }}
.mt-title span {{ color:#fff; margin-left:.9rem; letter-spacing:.05em; }}
.mt-hint {{ color:{DIM}; font-size:.75rem; text-align:right; }}

.mt-quote {{ display:flex; flex-wrap:wrap; gap:.3rem 1.8rem; align-items:baseline; padding:.55rem .8rem;
  border-top:1px solid {BORDER}; border-bottom:1px solid {BORDER}; font-size:.85rem; color:{DIM}; }}
.mt-quote .sym {{ color:{ORANGE}; font-weight:700; }} .mt-quote .px {{ color:#fff; font-weight:700; }}
.mt-quote b {{ color:#e5e5e5; font-weight:500; }}

.pnl {{ background:{PANEL}; border:1px solid {BORDER}; padding:.55rem .75rem .6rem; }}
.pnl-h {{ font-weight:700; font-size:.8rem; letter-spacing:.14em; padding-bottom:.4rem;
  margin-bottom:.35rem; border-bottom:1px solid {BORDER}; }}
.kv {{ display:flex; justify-content:space-between; gap:.6rem; font-size:.8rem; line-height:1.72; }}
.kv span {{ color:{DIM}; text-transform:uppercase; }} .kv b {{ font-weight:500; text-align:right; }}
.badge {{ margin-top:.5rem; text-align:center; padding:.28rem 0; font-weight:700; font-size:.8rem;
  letter-spacing:.2em; border:1px solid {BORDER}; background:#0d0d0d; }}
.pnl p {{ font-size:.8rem; line-height:1.6; color:{TEXT}; margin:0; }}
.bar {{ height:5px; background:#161616; margin:-.15rem 0 .35rem; }} .bar i {{ display:block; height:100%; }}
[class*="st-key-box_"] {{ background:{PANEL}; border:1px solid {BORDER}; padding:.55rem .6rem .3rem; }}

.stTabs [role="tablist"] {{ gap:0 !important; border-bottom:1px solid {BORDER}; }}
.stTabs [data-testid="stTab"] {{ padding:.55rem 1.5rem !important; margin:0 !important; letter-spacing:.12em;
  color:{DIM}; border-bottom:2px solid transparent; }}
.stTabs [data-testid="stTab"] p {{ font-size:.8rem; }}
.stTabs [data-testid="stTab"]:hover {{ color:{TEXT}; }}
.stTabs [data-testid="stTab"][aria-selected="true"] {{ color:{ORANGE}; background:#0a0a0a; border-bottom-color:{ORANGE}; }}

.stButton button, .stFormSubmitButton button {{ letter-spacing:.12em; text-transform:uppercase; font-size:.78rem; }}
.stButton button[kind="primary"] {{ color:#000; font-weight:700; }}
[data-baseweb="input"] input {{ color:{ORANGE}; }}
[data-testid="stSegmentedControl"] button {{ font-size:.75rem; padding:.1rem .8rem; min-height:1.9rem; }}
[data-testid="stSegmentedControl"] button[aria-checked="true"] {{ background:{ORANGE}; color:#000; }}

.mt-status {{ position:fixed; left:0; right:0; bottom:0; z-index:999; display:flex; gap:1.4rem;
  padding:.25rem .9rem; background:#050505; border-top:1px solid {BORDER}; font-size:.72rem; color:{DIM}; }}
.mt-status .ready {{ margin-left:auto; color:{GREEN}; font-weight:700; }}
</style>
"""


def inject_global_css() -> None:
    """Render :data:`GLOBAL_CSS` into the current Streamlit app (side effect;
    kept to one line so ``app.py`` has a single, obvious call site)."""
    import streamlit as st

    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


def style_fig(fig: go.Figure, height: int, legend: bool = False) -> go.Figure:
    """Apply the shared black-terminal Plotly theme to ``fig`` in place and
    return it (matches v1's ``style_fig`` call-site convention)."""
    fig.update_layout(
        height=height,
        margin=dict(t=8, b=22, l=6, r=6),
        paper_bgcolor=PANEL,
        plot_bgcolor=PANEL,
        font=dict(family=MONO, color=DIM, size=11),
        showlegend=legend,
        legend=dict(orientation="h", y=1.02, x=0, font=dict(color=TEXT), bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor="#111", bordercolor=ORANGE, font=dict(family=MONO, color=TEXT)),
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor=BORDER, tickfont=dict(color=DIM))
    fig.update_yaxes(
        gridcolor=GRID, zeroline=False, linecolor=BORDER, side="right", tickfont=dict(color=DIM)
    )
    return fig
