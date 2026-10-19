"""Pure Plotly figure builders: every function here takes plain data (arrays,
Series, DataFrames, primitives) and returns a ``go.Figure`` -- no streamlit
import, no active app/session required, so each is directly unit-testable
(docs/task_list.md T9's ``test_flow_figure_pure``; resolves docs/audit_v1.md
PY-009's 6-level-deep, untestable module-level flow-diagram code).

Styling (colors/fonts/layout chrome) is applied via
``markov_regime.ui.theme.style_fig``; callers (``ui/tabs/*.py``) own
Streamlit containers, titles, and ``st.plotly_chart`` calls.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from markov_regime.domain.regime import STATES
from markov_regime.ui import theme

#: Below this 1-step transition probability, the REGIME FLOW diagram skips
#: drawing an edge entirely (keeps the diagram legible; matches v1).
_MIN_EDGE_PROB_TO_DRAW = 0.001
_FLOW_NODE_POSITIONS: dict[int, tuple[float, float]] = {
    2: (0.0, 1.0),
    0: (-0.9, -0.55),
    1: (0.9, -0.55),
}


def price_regime_figure(
    view: pd.DataFrame, labels: pd.Series, ticker: str, last_close: float
) -> go.Figure:
    """Candlestick + volume + regime strip, 3 stacked rows sharing an x-axis,
    with translucent regime-colored shading behind the price panel."""
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.02, row_heights=[0.74, 0.18, 0.08]
    )
    _add_candlestick(fig, view, ticker)
    if "Volume" in view.columns:
        _add_volume_bar(fig, view)
    lab_v = labels.reindex(view.index).dropna().astype(int)
    _add_regime_strip(fig, lab_v)
    fig.update_layout(shapes=_regime_shading_shapes(lab_v))
    fig.add_hline(
        y=float(last_close), line=dict(color="#9ca3af", width=1, dash="dash"), row=1, col=1
    )

    theme.style_fig(fig, height=520)
    fig.update_layout(xaxis_rangeslider_visible=False, hovermode="x unified", bargap=0)
    fig.update_yaxes(showticklabels=False, row=2, col=1)
    fig.update_yaxes(showticklabels=False, row=3, col=1)
    if not (view.index.dayofweek >= 5).any():
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    return fig


def _add_candlestick(fig: go.Figure, view: pd.DataFrame, ticker: str) -> None:
    fig.add_trace(
        go.Candlestick(
            x=view.index,
            open=view["Open"],
            high=view["High"],
            low=view["Low"],
            close=view["Close"],
            increasing=dict(line=dict(color=theme.GREEN, width=1), fillcolor=theme.GREEN),
            decreasing=dict(line=dict(color=theme.RED, width=1), fillcolor=theme.RED),
            name=ticker,
        ),
        row=1,
        col=1,
    )


def _add_volume_bar(fig: go.Figure, view: pd.DataFrame) -> None:
    colors = np.where(view["Close"] >= view["Open"], theme.GREEN, theme.RED)
    fig.add_trace(
        go.Bar(
            x=view.index, y=view["Volume"], marker_color=colors, marker_line_width=0, opacity=0.55,
            name="Volume",
        ),
        row=2,
        col=1,
    )


def _add_regime_strip(fig: go.Figure, lab_v: pd.Series) -> None:
    colors = [theme.REGIME_COLOR[v] for v in lab_v.to_numpy()]
    names = [theme.REGIME_NAME[v] for v in lab_v.to_numpy()]
    fig.add_trace(
        go.Bar(
            x=lab_v.index, y=np.ones(len(lab_v)), marker_color=colors, marker_line_width=0,
            customdata=names, hovertemplate="%{customdata}<extra>regime</extra>",
        ),
        row=3,
        col=1,
    )


def _regime_shading_shapes(lab_v: pd.Series) -> list[dict]:
    shapes: list[dict] = []
    prev_value, segment_start = None, None
    for date, value in [*lab_v.items(), (None, None)]:
        if value != prev_value:
            if prev_value is not None:
                shapes.append(
                    dict(
                        type="rect", xref="x", yref="y domain", x0=segment_start,
                        x1=date or lab_v.index[-1], y0=0, y1=1,
                        fillcolor=theme.REGIME_COLOR[prev_value], opacity=0.07, line_width=0,
                        layer="below",
                    )
                )
            prev_value, segment_start = value, date
    return shapes


def transition_heatmap_figure(matrix: np.ndarray) -> go.Figure:
    """1-step or n-step transition matrix as a percentage heatmap."""
    text = [[f"{v * 100:.1f}%" for v in row] for row in matrix]
    fig = go.Figure(
        go.Heatmap(
            z=matrix * 100,
            x=[f"→ {s}" for s in STATES],
            y=list(STATES),
            text=text,
            texttemplate="%{text}",
            textfont=dict(family=theme.MONO, size=14, color="#fff"),
            colorscale=[[0, "#0b0b0b"], [0.5, "#7a3f00"], [1, theme.ORANGE]],
            zmin=0,
            zmax=100,
            showscale=False,
            hovertemplate="%{y} %{x}: %{z:.1f}%<extra></extra>",
        )
    )
    theme.style_fig(fig, height=300)
    fig.update_yaxes(autorange="reversed", side="left")
    return fig


def regime_flow_figure(P: np.ndarray) -> go.Figure:
    """Directed-graph view of the 1-step transition matrix: one curved edge
    per non-negligible (i != j) transition, one labeled node per regime."""
    fig = go.Figure()
    n_states = P.shape[0]
    for i in range(n_states):
        for j in range(n_states):
            if i == j or P[i, j] < _MIN_EDGE_PROB_TO_DRAW:
                continue
            _add_flow_edge(fig, P, i, j)
    for state, (x, y) in _FLOW_NODE_POSITIONS.items():
        _add_flow_node(fig, P, state, x, y)
    theme.style_fig(fig, height=300)
    fig.update_xaxes(visible=False, range=[-1.35, 1.35])
    fig.update_yaxes(visible=False, range=[-0.95, 1.3])
    return fig


def _add_flow_edge(fig: go.Figure, P: np.ndarray, i: int, j: int) -> None:
    (x0, y0), (x1, y1) = _FLOW_NODE_POSITIONS[i], _FLOW_NODE_POSITIONS[j]
    mid_x, mid_y = (x0 + x1) / 2, (y0 + y1) / 2
    normal_x, normal_y = -(y1 - y0), (x1 - x0)
    control_x, control_y = mid_x + 0.28 * normal_x, mid_y + 0.28 * normal_y
    t = np.linspace(0, 1, 40)
    bezier_x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * control_x + t**2 * x1
    bezier_y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * control_y + t**2 * y1
    color = theme.ORANGE if j > i else theme.MAGENTA
    fig.add_trace(
        go.Scatter(
            x=bezier_x, y=bezier_y, mode="lines", hoverinfo="text",
            text=f"{STATES[i]} → {STATES[j]}: {P[i, j] * 100:.1f}%",
            line=dict(color=color, width=1.5 + 30 * P[i, j]), opacity=0.8,
        )
    )
    fig.add_annotation(
        x=bezier_x[26], y=bezier_y[26], text=f"{P[i, j] * 100:.1f}%", showarrow=False,
        font=dict(color=color, size=11), bgcolor=theme.PANEL,
    )


def _add_flow_node(fig: go.Figure, P: np.ndarray, state: int, x: float, y: float) -> None:
    fig.add_trace(
        go.Scatter(
            x=[x], y=[y], mode="markers+text", hoverinfo="skip",
            marker=dict(
                symbol="square", size=34, color="#161616",
                line=dict(color=theme.REGIME_COLOR[state], width=2),
            ),
            text=[STATES[state][:4].upper()], textfont=dict(color="#fff", size=10),
        )
    )
    label_y = y - 0.22 if state != 2 else y + 0.2
    fig.add_annotation(
        x=x, y=label_y, text=f"stay {P[state, state] * 100:.1f}%", showarrow=False,
        font=dict(color=theme.REGIME_COLOR[state], size=10),
    )


def stationary_bar_figure(pi: np.ndarray) -> go.Figure:
    """Horizontal bar chart of the stationary distribution, one bar/state."""
    n_states = len(pi)
    fig = go.Figure(
        go.Bar(
            x=[pi[j] * 100 for j in range(n_states)],
            y=list(STATES[:n_states]),
            orientation="h",
            marker_color=[theme.REGIME_COLOR[j] for j in range(n_states)],
            text=[f"{pi[j] * 100:.1f}%" for j in range(n_states)],
            textposition="outside",
            textfont=dict(color=theme.TEXT),
        )
    )
    theme.style_fig(fig, height=220)
    fig.update_yaxes(side="left")
    fig.update_xaxes(range=[0, max(pi) * 130])
    return fig


def equity_curve_figure(
    dates: Sequence, strategy_equity: pd.Series, buy_hold_equity: pd.Series, ticker: str
) -> go.Figure:
    """Strategy vs. Buy & Hold equity curves, same x-axis."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates, y=strategy_equity, name="Strategy", line=dict(color=theme.ORANGE, width=2)
        )
    )
    fig.add_trace(
        go.Scatter(
            x=dates, y=buy_hold_equity, name=f"Buy&Hold {ticker}",
            line=dict(color=theme.CYAN, width=1.3, dash="dot"),
        )
    )
    theme.style_fig(fig, height=400, legend=True)
    fig.update_layout(hovermode="x unified")
    return fig


def drawdown_figure(dates: Sequence, equity: pd.Series) -> go.Figure:
    """Filled-area drawdown-percent chart from an equity curve."""
    eq = pd.Series(equity).reset_index(drop=True)
    dd = (eq / eq.cummax() - 1) * 100
    fig = go.Figure(
        go.Scatter(
            x=dates, y=dd, fill="tozeroy", line=dict(color=theme.RED, width=1),
            fillcolor="rgba(239,68,68,0.18)", name="DD",
        )
    )
    theme.style_fig(fig, height=220)
    return fig


def position_bar_figure(dates: Sequence, actual_position: pd.Series) -> go.Figure:
    """Daily actual-position bar chart: +1 long / 0 flat / -1 short."""
    colors = pd.Series(actual_position).map({1: theme.GREEN, 0: "#525252", -1: theme.RED})
    fig = go.Figure(go.Bar(x=dates, y=actual_position, marker_color=colors, marker_line_width=0))
    theme.style_fig(fig, height=200)
    fig.update_yaxes(dtick=1, range=[-1.2, 1.2])
    return fig


def screener_bar_figure(
    symbols: Sequence[str],
    strategy_return_pct: Sequence[float],
    buy_hold_return_pct: Sequence[float],
    passed: Sequence[bool],
) -> go.Figure:
    """Grouped horizontal bar chart: strategy vs. buy & hold return per symbol."""
    pass_colors = [theme.ORANGE if p else "#525252" for p in passed]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=list(symbols), x=list(strategy_return_pct), orientation="h", name="Strategy",
            marker_color=pass_colors,
        )
    )
    fig.add_trace(
        go.Bar(
            y=list(symbols), x=list(buy_hold_return_pct), orientation="h", name="Buy&Hold",
            marker_color=theme.CYAN, opacity=0.6,
        )
    )
    theme.style_fig(fig, height=470, legend=True)
    fig.update_layout(barmode="group")
    fig.update_yaxes(side="left", autorange="reversed")
    return fig


def hmm_scatter_figure(
    prices: pd.Series, hidden_states: np.ndarray, rank_of: Mapping[int, int]
) -> go.Figure:
    """One scattergl trace per ranked hidden state (0=Bear..2=Bull), colored
    by :data:`markov_regime.ui.theme.REGIME_COLOR`."""
    names = ["Bear", "Sideways", "Bull"]
    fig = go.Figure()
    for rank in sorted(set(rank_of.values())):
        mask = np.array([rank_of[int(h)] == rank for h in hidden_states])
        fig.add_trace(
            go.Scattergl(
                x=prices.index[mask], y=prices.to_numpy()[mask], mode="markers",
                marker=dict(size=3, color=theme.REGIME_COLOR[rank]), name=names[rank],
            )
        )
    theme.style_fig(fig, height=420, legend=True)
    return fig


def _future_dates(as_of: pd.Timestamp, days: int) -> list[pd.Timestamp]:
    """``as_of`` followed by the next ``days`` business days (the fan starts
    at today's close, so its first point sits on the last historical bar)."""
    return [as_of, *pd.bdate_range(as_of + pd.Timedelta(days=1), periods=days)]


def forecast_fan_figure(history: pd.Series, fan: pd.DataFrame, last_close: float) -> go.Figure:
    """Recent closes plus the forward price range: shaded 10-90% and 25-75%
    bands and the median for today's regime, and the base-rate 10/90% lines
    dotted for comparison. ``fan`` rows are days ahead (1..N), values are
    forward returns."""
    x = _future_dates(history.index[-1], len(fan))

    def path(col: str) -> list[float]:
        return [last_close, *(last_close * (1 + fan[col].to_numpy()))]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=history.index, y=history, name="종가", line=dict(color=theme.TEXT, width=1.5))
    )
    for lo, hi, name, alpha in (("q10", "q90", "10~90%", 0.15), ("q25", "q75", "25~75%", 0.3)):
        fig.add_trace(go.Scatter(x=x, y=path(hi), line=dict(width=0), showlegend=False))
        fig.add_trace(
            go.Scatter(
                x=x, y=path(lo), name=name, fill="tonexty", line=dict(width=0),
                fillcolor=f"rgba(34,211,238,{alpha})",
            )
        )
    fig.add_trace(
        go.Scatter(x=x, y=path("q50"), name="중앙값", line=dict(color=theme.CYAN, dash="dash"))
    )
    for col, name in (("base_q10", "평소 10%"), ("base_q90", "평소 90%")):
        fig.add_trace(
            go.Scatter(x=x, y=path(col), name=name, line=dict(color=theme.DIM, dash="dot", width=1))
        )
    theme.style_fig(fig, height=360, legend=True)
    fig.update_layout(hovermode="x unified")
    return fig


def calibration_figure(track: Sequence) -> go.Figure:
    """Predicted "up" probability vs how often the price actually went up,
    one line per horizon, against the perfect-calibration diagonal."""
    colors = (theme.ORANGE, theme.PURPLE, theme.CYAN, theme.YELLOW)
    fig = go.Figure(
        go.Scatter(
            x=[0, 1], y=[0, 1], name="완벽한 예보", mode="lines",
            line=dict(color=theme.DIM, dash="dot", width=1),
        )
    )
    for i, record in enumerate(track):
        cal = record.calibration.dropna(subset=["actual"])
        fig.add_trace(
            go.Scatter(
                x=cal["predicted"], y=cal["actual"], name=f"{record.horizon}일",
                mode="lines+markers", line=dict(color=colors[i % len(colors)]),
                customdata=cal["n"],
                hovertemplate="예보 %{x:.0%} → 실제 %{y:.0%} (%{customdata}일)",
            )
        )
    theme.style_fig(fig, height=300, legend=True)
    fig.update_xaxes(range=[0, 1], tickformat=".0%", title_text="예보한 오름 확률")
    fig.update_yaxes(range=[0, 1], tickformat=".0%", side="left", title_text="실제 오름 비율")
    return fig
