"""Small HTML-panel building blocks for the black-terminal theme.

Resolves docs/audit_v1.md SEC-003: v1 interpolated free-text values (the
ticker input, screener selections) directly into ``st.markdown(...,
unsafe_allow_html=True)`` HTML with no escaping. Every string that reaches an
f-string here is passed through :func:`esc` (``html.escape``) first, so a
payload like ``<img src=x onerror=...>`` renders as inert text instead of
live markup -- regardless of whether the caller happens to pass a
user-derived value or a static label (escaping unconditionally is simpler and
strictly safer than trying to track which call sites are "safe").

Pure string/formatting helpers: no plotly import (that lives in
``ui/charts.py``); :func:`show`/:func:`box` are the only two functions that
touch a live ``streamlit`` session.
"""

from __future__ import annotations

import html
import math
from collections.abc import Iterable
from typing import Any

esc = html.escape


def _is_nan(value: Any) -> bool:
    return value is None or (isinstance(value, float) and not math.isfinite(value))


def fnum(value: Any, fmt: str = "{:,.2f}", pre: str = "", suf: str = "") -> str:
    """Format a number, or an em-dash for ``None``/``NaN``/``inf`` (matches v1)."""
    return "—" if _is_nan(value) else f"{pre}{fmt.format(value)}{suf}"


def fvol(value: Any) -> str:
    """Format a volume figure with a B/M/K magnitude suffix (matches v1)."""
    if _is_nan(value):
        return "—"
    for unit, divisor in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(value) >= divisor:
            return f"{value / divisor:.2f}{unit}"
    return f"{value:,.0f}"


def sign_color(value: Any, pos: str = "green", neg: str = "red", zero: str = "gray") -> str:
    """Pick ``pos``/``neg``/``zero`` by the sign of ``value`` (NaN -> zero)."""
    if _is_nan(value) or value == 0:
        return zero
    return pos if value > 0 else neg


def box_header_html(title: str, color: str) -> str:
    """The ``pnl-h`` header markup used inside a chart/table ``box`` container."""
    return f'<div class="pnl-h" style="color:{esc(color)}">{esc(title)}</div>'


def _row_html(label: str, value: str, color: str) -> str:
    if label == "__bar__":
        pct = float(value)
        return f'<div class="bar"><i style="width:{pct:.1f}%;background:{esc(color)}"></i></div>'
    return (
        f'<div class="kv"><span>{esc(label)}</span>'
        f'<b style="color:{esc(color)}">{esc(str(value))}</b></div>'
    )


def panel(
    title: str,
    color: str,
    rows: Iterable[tuple[str, Any, str]] = (),
    badge: tuple[str, str] | None = None,
    body: str = "",
) -> str:
    """Build one ``pnl`` card's HTML: a header, a list of label/value/color
    rows (or ``("__bar__", pct, color)`` progress bars), optional raw
    ``body`` HTML, and an optional bottom badge.

    ``body`` is trusted, pre-built HTML from a caller in this module/package
    (e.g. :func:`markov_regime.ui.tabs.overview`'s model-summary paragraph,
    itself built from ``esc``-ed pieces) -- never raw user input.
    """
    parts = [f'<div class="pnl">{box_header_html(title, color)}']
    parts.extend(_row_html(label, value, row_color) for label, value, row_color in rows)
    parts.append(body)
    if badge is not None:
        text, badge_color = badge
        parts.append(f'<div class="badge" style="color:{esc(badge_color)}">{esc(text)}</div>')
    parts.append("</div>")
    return "".join(parts)


def show(html_text: str) -> None:
    """Render pre-built HTML (from :func:`panel`/:func:`box_header_html`,
    already escaped at construction time) into the current Streamlit app."""
    import streamlit as st

    st.markdown(html_text, unsafe_allow_html=True)


def box(key: str, title: str, color: str) -> Any:
    """A titled bordered container for charts/tables (mirrors v1's ``box``)."""
    import streamlit as st

    container = st.container(key=f"box_{key}")
    container.markdown(box_header_html(title, color), unsafe_allow_html=True)
    return container


def plot(fig: Any, key: str | None = None) -> None:
    """Render a Plotly figure with the terminal's chrome-free chart config.

    Pass ``key`` whenever the same tab can render two identical figures
    (e.g. TRANSITION's 1-step and n-step heatmaps when n=1); otherwise
    Streamlit derives the same auto ID for both and raises
    ``StreamlitDuplicateElementId``.
    """
    import streamlit as st

    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)


def top_bar_html(ticker: str, initial_cash: float, now_str: str) -> str:
    """The fixed-format top command bar (mirrors v1's ``mt-top`` block);
    ``ticker`` is escaped (SEC-003) even though it is already allow-listed by
    ``domain.config.AnalysisConfig``'s regex -- defense in depth."""
    return (
        '<div class="mt-top"><span class="brand">MARKOV <b>TERMINAL</b></span>'
        '<span class="sep">|</span><span>REGIME RESEARCH DESK</span>'
        '<span class="sep">|</span><span class="live">LIVE</span>'
        f'<span class="w">{esc(now_str)}</span>'
        f'<span class="o">{esc(ticker)}</span>'
        f'<span class="g">${initial_cash:,.0f} CASH</span>'
        '<span class="right">3-STATE · WALK-FORWARD · yfinance</span></div>'
    )


def quote_strip_html(
    ticker: str,
    last_close: float,
    change: float,
    change_pct: float,
    volume_text: str,
    high: float,
    low: float,
    regime_name: str,
    regime_color: str,
    as_of: str,
) -> str:
    """The live quote strip under the top bar (mirrors v1's ``mt-quote``)."""
    arrow = "▲" if change >= 0 else "▼"
    color = sign_color(change)
    return (
        f'<div class="mt-quote"><span class="sym">{esc(ticker)}</span>'
        f'<span class="px">${last_close:,.2f}</span>'
        f'<span style="color:{esc(color)}">{change:+,.2f}</span>'
        f'<span style="color:{esc(color)}">{arrow}{abs(change_pct):.2f}%</span>'
        f"<span>VOL: <b>{esc(volume_text)}</b></span>"
        f'<span>H:<b>${high:,.2f}</b> L:<b>${low:,.2f}</b></span>'
        f'<span>REGIME: <b style="color:{esc(regime_color)}">{esc(regime_name)}</b></span>'
        f"<span>AS OF: <b>{esc(as_of)}</b></span></div>"
    )


def status_bar_html(ready: bool) -> str:
    """The fixed bottom status bar (mirrors v1's ``mt-status``)."""
    ready_text = "READY" if ready else "IDLE"
    return (
        '<div class="mt-status"><span>MARKOV TERMINAL v2.0</span>'
        "<span>EQ · ETF · CRYPTO</span>"
        "<span>markov-hedge-fund-method 기반 · 과거 백테스트는 미래 수익을"
        " 보장하지 않습니다</span>"
        f'<span class="ready">{ready_text}</span></div>'
    )
