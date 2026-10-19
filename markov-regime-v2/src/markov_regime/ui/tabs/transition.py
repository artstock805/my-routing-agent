"""TRANSITION tab: 1-step and n-step transition-matrix heatmaps, the regime
flow diagram, the stationary distribution, and per-regime persistence.

Ported from v1 ``trading-dashboard/app.py``'s ``tab_mx`` block. The flow
diagram in particular was a 6-level-deep nested loop mixed with layout code
in v1 (docs/audit_v1.md PY-009); here it is one call to the pure
``ui.charts.regime_flow_figure``.

Must not import any sibling ``ui/tabs/*`` module.
"""

from __future__ import annotations

import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.regime import STATES, n_step_forecast
from markov_regime.domain.types import RegimeAnalysis
from markov_regime.ui import charts, theme
from markov_regime.ui.components import box, panel, plot, show


def render(analysis: RegimeAnalysis, cfg: AnalysisConfig) -> None:
    p_n = n_step_forecast(analysis.P, cfg.n_step)

    col1, col2, col3 = st.columns([1, 1, 1.15])
    with col1, box("p1", "1-STEP TRANSITION MATRIX", theme.ORANGE):
        plot(charts.transition_heatmap_figure(analysis.P), key="transition_p1")
    with col2, box("pn", f"{cfg.n_step}-STEP TRANSITION MATRIX", theme.PURPLE):
        # n=1 makes p_n == P: an identical figure, so it needs its own key.
        plot(charts.transition_heatmap_figure(p_n), key="transition_pn")
    with col3, box("flow", "REGIME FLOW", theme.MAGENTA):
        plot(charts.regime_flow_figure(analysis.P), key="transition_flow")

    _render_stationary_and_persistence(analysis)


def _render_stationary_and_persistence(analysis: RegimeAnalysis) -> None:
    left, right = st.columns([1.3, 1])
    with left, box("pi", "STATIONARY DISTRIBUTION  (장기 레짐 비율)", theme.BLUE):
        plot(charts.stationary_bar_figure(analysis.pi), key="transition_pi")
    with right:
        show(panel("PERSISTENCE (DIAGONAL)", theme.ORANGE, _persistence_rows(analysis.P)))


def _persistence_rows(P) -> list[tuple[str, str, str]]:
    diag_rows = [
        (f"{state} -> {state}", f"{P[i, i] * 100:.1f}%", theme.REGIME_COLOR[i])
        for i, state in enumerate(STATES)
    ]
    duration_rows = [
        (f"Exp. duration {state}", f"{1 / max(1 - P[i, i], 1e-9):.1f}d", theme.DIM)
        for i, state in enumerate(STATES)
    ]
    return diag_rows + duration_rows
