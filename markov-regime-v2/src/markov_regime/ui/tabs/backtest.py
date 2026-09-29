"""BACKTEST tab: KPI row, the equity curve (strategy vs. Buy & Hold), the
strategy-variant comparison table, and the drawdown chart.

Ported from v1 ``trading-dashboard/app.py``'s ``tab_bt`` block. Shows both
``sharpe_net`` and ``sharpe_gross`` (MLE-2 fix) instead of v1's single
ambiguous ``Sharpe`` KPI.

Must not import any sibling ``ui/tabs/*`` module.
"""

from __future__ import annotations

import math

import pandas as pd
import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.types import RegimeAnalysis, SimResult
from markov_regime.ui import charts, theme
from markov_regime.ui.components import box, fnum, panel, plot, sign_color

_VARIANT_COLUMN_FORMATS = {
    "Return (%)": "{:+,.1f}",
    "CAGR (%)": "{:+.2f}",
    "Sharpe (net)": "{:.2f}",
    "MDD (%)": "{:.1f}",
    "Win Rate (%)": "{:.1f}",
    "Trades": "{:.0f}",
}


def render(analysis: RegimeAnalysis, cfg: AnalysisConfig) -> None:
    m = analysis.sim.metrics
    _render_kpi_row(m)
    _render_equity_curve(analysis, cfg.ticker)
    _render_variants_table(analysis)
    if len(analysis.sim.daily) > 1:
        _render_drawdown(analysis)


def _render_kpi_row(m) -> None:
    cols = st.columns(5)
    kpis = [
        ("STRATEGY", fnum(m.total_return_pct, "{:+,.1f}", suf="%"), sign_color(m.total_return_pct)),
        (
            "BUY & HOLD",
            fnum(m.buy_hold_return_pct, "{:+,.1f}", suf="%"),
            sign_color(m.buy_hold_return_pct),
        ),
        ("SHARPE (NET)", fnum(m.sharpe_net, "{:.2f}"), theme.PURPLE),
        ("SHARPE (GROSS)", fnum(m.sharpe_gross, "{:.2f}"), theme.PURPLE),
        ("MAX DRAWDOWN", fnum(m.mdd_pct, "{:.1f}", suf="%"), theme.RED),
    ]
    for col, (title, value, color) in zip(cols, kpis, strict=True):
        body = f'<div style="font-size:1.35rem;font-weight:700;color:{color}">{value}</div>'
        col.markdown(panel(title, theme.DIM, body=body), unsafe_allow_html=True)


def _render_equity_curve(analysis: RegimeAnalysis, ticker: str) -> None:
    with box("eq", "EQUITY CURVE  ─  STRATEGY vs BUY & HOLD", theme.YELLOW):
        fig = charts.equity_curve_figure(
            analysis.frame["date"], analysis.sim.daily["equity"], analysis.buy_eq, ticker
        )
        plot(fig)


def _render_variants_table(analysis: RegimeAnalysis) -> None:
    with box("var", "STRATEGY VARIANTS  ─  같은 레짐·전이행렬, 포지션 규칙만 다르게", theme.CYAN):
        table = _variants_table(analysis.variants)
        st.dataframe(table, width="stretch", hide_index=True)


def _variants_table(variants: dict[str, SimResult]) -> pd.DataFrame:
    rows = []
    for name, sim in variants.items():
        m = sim.metrics
        rows.append(
            {
                "Variant": name,
                "Return (%)": m.total_return_pct,
                "CAGR (%)": m.cagr_pct,
                "Sharpe (net)": m.sharpe_net,
                "MDD (%)": m.mdd_pct,
                "Win Rate (%)": m.win_rate_pct,
                "Trades": m.n_round_trips,
            }
        )
    df = pd.DataFrame(rows)
    for column, fmt in _VARIANT_COLUMN_FORMATS.items():
        df[column] = [
            "—" if value is None or (isinstance(value, float) and not math.isfinite(value))
            else fmt.format(value)
            for value in df[column]
        ]
    return df


def _render_drawdown(analysis: RegimeAnalysis) -> None:
    with box("dd", "DRAWDOWN (%)", theme.RED):
        fig = charts.drawdown_figure(analysis.frame["date"], analysis.sim.daily["equity"])
        plot(fig)
