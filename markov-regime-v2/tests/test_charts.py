"""RED test for T9 (docs/task_list.md): ui/charts.py figure builders must be
pure functions -- callable and assertable with plain data, no running
Streamlit app/session required (PY-009: v1's flow diagram was 6-level-deep
module-level script code, untestable in isolation).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from markov_regime.ui import charts


def test_flow_figure_pure() -> None:
    """regime_flow_figure(P) builds a go.Figure from a plain ndarray alone --
    no streamlit import, no active app context, no I/O."""
    P = np.array([[0.7, 0.2, 0.1], [0.3, 0.4, 0.3], [0.1, 0.2, 0.7]])

    fig = charts.regime_flow_figure(P)

    assert isinstance(fig, go.Figure)
    assert len(fig.data) > 0


def test_transition_heatmap_figure_has_correct_shape() -> None:
    P = np.array([[0.7, 0.2, 0.1], [0.3, 0.4, 0.3], [0.1, 0.2, 0.7]])
    fig = charts.transition_heatmap_figure(P)
    assert isinstance(fig, go.Figure)
    heatmap = fig.data[0]
    assert heatmap.z.shape == (3, 3)


def test_stationary_bar_figure_one_bar_per_state() -> None:
    pi = np.array([0.2, 0.3, 0.5])
    fig = charts.stationary_bar_figure(pi)
    assert isinstance(fig, go.Figure)
    assert len(fig.data[0].x) == 3


def test_price_regime_figure_builds_without_streamlit() -> None:
    idx = pd.bdate_range("2024-01-01", periods=10)
    view = pd.DataFrame(
        {
            "Open": np.linspace(100, 110, 10),
            "High": np.linspace(101, 111, 10),
            "Low": np.linspace(99, 109, 10),
            "Close": np.linspace(100, 110, 10),
            "Volume": np.full(10, 1_000_000),
        },
        index=idx,
    )
    labels = pd.Series([1, 1, 2, 2, 2, 0, 0, 1, 2, 2], index=idx)

    fig = charts.price_regime_figure(view, labels, ticker="SPY", last_close=110.0)

    assert isinstance(fig, go.Figure)
    assert len(fig.data) >= 3


def test_equity_curve_figure_two_lines() -> None:
    idx = pd.bdate_range("2024-01-01", periods=5)
    strat = pd.Series([10_000, 10_100, 10_050, 10_200, 10_300], index=idx)
    buy = pd.Series([10_000, 10_050, 10_020, 10_150, 10_250], index=idx)

    fig = charts.equity_curve_figure(idx, strat, buy, ticker="SPY")

    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 2


def test_drawdown_figure_single_trace() -> None:
    idx = pd.bdate_range("2024-01-01", periods=5)
    eq = pd.Series([10_000, 9_800, 9_900, 10_100, 9_950], index=idx)
    fig = charts.drawdown_figure(idx, eq)
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 1


def test_position_bar_figure_single_trace() -> None:
    idx = pd.bdate_range("2024-01-01", periods=4)
    pos = pd.Series([1, 1, -1, 0], index=idx)
    fig = charts.position_bar_figure(idx, pos)
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 1


def test_screener_bar_figure_two_series() -> None:
    fig = charts.screener_bar_figure(
        symbols=["AAA", "BBB"],
        strategy_return_pct=[10.0, -5.0],
        buy_hold_return_pct=[8.0, -2.0],
        passed=[True, False],
    )
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 2


def test_hmm_scatter_figure_three_regime_traces() -> None:
    idx = pd.bdate_range("2024-01-01", periods=6)
    prices = pd.Series(np.linspace(100, 106, 6), index=idx)
    hidden = np.array([0, 0, 1, 1, 2, 2])
    rank_of = {0: 0, 1: 1, 2: 2}

    fig = charts.hmm_scatter_figure(prices, hidden, rank_of)

    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 3
