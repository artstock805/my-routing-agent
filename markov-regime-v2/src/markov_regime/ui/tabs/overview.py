"""OVERVIEW tab: today's trading, regime status, performance, the price +
regime chart, next-day forecast, 52-week range, n-step outlook, stationary
distribution, and a plain-language model summary.

Ported from v1 ``trading-dashboard/app.py``'s ``tab_ov`` block (previously
~170 lines of bare module-level script code mixing layout and computation --
docs/audit_v1.md PY-009) into a single :func:`render(analysis, cfg)` entry
point plus small column helpers, each taking explicit arguments only (no
module globals). Shows both ``sharpe_net`` and ``sharpe_gross`` where v1
showed one ambiguous ``Sharpe`` (MLE-2 fix, see ``domain/metrics.py``).

Must not import any sibling ``ui/tabs/*`` module (enforced by
``tests/test_architecture.py``).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.regime import STATES, n_step_forecast
from markov_regime.domain.types import RegimeAnalysis
from markov_regime.ui import charts, theme
from markov_regime.ui.components import box, esc, fnum, fvol, panel, plot, show, sign_color


def render(analysis: RegimeAnalysis, cfg: AnalysisConfig) -> None:
    df = analysis.ohlc
    last, prev = df.iloc[-1], df.iloc[-2]
    cur = int(analysis.labels.iloc[-1])
    days_in = _days_in_current_regime(analysis.labels)
    wf_last = analysis.frame.iloc[-1]
    p_n = n_step_forecast(analysis.P, cfg.n_step)

    left, mid, right = st.columns([1.05, 2.6, 1.1])
    with left:
        _render_left_column(analysis, cfg, last, prev, cur, days_in, wf_last)
    with mid:
        _render_price_chart(analysis, cfg, df, last)
    with right:
        _render_right_column(analysis, cur, wf_last, p_n)

    _render_summary_row(analysis, cfg, cur, days_in, wf_last)


def _days_in_current_regime(labels: pd.Series) -> int:
    """Consecutive trailing days in the current regime (matches v1's
    ``(labels[::-1] != cur).argmax()`` idiom, pure and unit-testable)."""
    current = int(labels.iloc[-1])
    mismatch = (labels.iloc[::-1] != current).to_numpy()
    if not mismatch.any():
        return len(labels)
    return int(np.argmax(mismatch))


def _render_left_column(analysis, cfg, last, prev, cur, days_in, wf_last) -> None:
    m = analysis.sim.metrics
    show(
        panel(
            "TODAY'S TRADING",
            theme.ORANGE,
            [
                ("Open", fnum(float(last["Open"]), pre="$"), theme.CYAN),
                ("High", fnum(float(last["High"]), pre="$"), theme.GREEN),
                ("Low", fnum(float(last["Low"]), pre="$"), theme.RED),
                ("Prev Close", fnum(float(prev["Close"]), pre="$"), "#fff"),
                ("Volume", fvol(float(last.get("Volume", float("nan")))), theme.CYAN),
            ],
        )
    )
    show(
        panel(
            "REGIME STATUS",
            theme.CYAN,
            [
                ("Current", theme.REGIME_NAME[cur], theme.REGIME_COLOR[cur]),
                ("Days in", f"{days_in}d", theme.CYAN),
                ("Persist P(i->i)", f"{analysis.P[cur, cur] * 100:.1f}%", theme.CYAN),
                ("WF Signal", f"{wf_last['signal']:+.3f}", sign_color(wf_last["signal"])),
                (
                    "Window / Thr",
                    f"{cfg.regime.window}d / {cfg.regime.threshold * 100:.1f}%",
                    theme.TEXT,
                ),
            ],
        )
    )
    show(panel("PERFORMANCE", theme.PURPLE, _performance_rows(m)))


def _performance_rows(m) -> list[tuple[str, str, str]]:
    return [
        ("Strategy", fnum(m.total_return_pct, "{:+,.1f}", suf="%"), sign_color(m.total_return_pct)),
        ("CAGR", fnum(m.cagr_pct, "{:+.2f}", suf="%"), sign_color(m.cagr_pct)),
        (
            "Buy & Hold",
            fnum(m.buy_hold_return_pct, "{:+,.1f}", suf="%"),
            sign_color(m.buy_hold_return_pct),
        ),
        ("Sharpe (net)", fnum(m.sharpe_net, "{:.2f}"), sign_color(m.sharpe_net, theme.PURPLE)),
        (
            "Sharpe (gross)",
            fnum(m.sharpe_gross, "{:.2f}"),
            sign_color(m.sharpe_gross, theme.PURPLE),
        ),
        ("Max DD", fnum(m.mdd_pct, "{:.1f}", suf="%"), theme.RED),
        ("Win Rate", fnum(m.win_rate_pct, "{:.1f}", suf="%"), theme.PURPLE),
        ("Trades", f"{m.n_round_trips}", theme.PURPLE),
    ]


def _render_price_chart(analysis: RegimeAnalysis, cfg: AnalysisConfig, df, last) -> None:
    with box("price", f"PRICE · REGIME  ─  {cfg.ticker}", theme.ORANGE):
        period = (
            st.segmented_control(
                "PERIOD", list(theme.PERIODS), key="period", label_visibility="collapsed"
            )
            or "1Y"
        )
        months = theme.PERIODS[period]
        if months is None:
            view = df
        else:
            view = df.loc[df.index >= df.index[-1] - pd.DateOffset(months=months)]
        fig = charts.price_regime_figure(view, analysis.labels, cfg.ticker, float(last["Close"]))
        plot(fig)


def _render_right_column(analysis: RegimeAnalysis, cur: int, wf_last, p_n) -> None:
    pos_txt, pos_c = theme.POS_NAME[int(wf_last["position"])]
    nxt = analysis.P[cur]
    show(
        panel(
            "NEXT-DAY FORECAST",
            theme.ORANGE,
            [
                ("P -> Bull", f"{nxt[2] * 100:.1f}%", theme.GREEN),
                ("__bar__", nxt[2] * 100, theme.GREEN),
                ("P -> Sideways", f"{nxt[1] * 100:.1f}%", "#a3a3a3"),
                ("__bar__", nxt[1] * 100, "#a3a3a3"),
                ("P -> Bear", f"{nxt[0] * 100:.1f}%", theme.RED),
                ("__bar__", nxt[0] * 100, theme.RED),
                ("Signal", f"{nxt[2] - nxt[0]:+.3f}", sign_color(nxt[2] - nxt[0])),
            ],
            badge=(pos_txt, pos_c),
        )
    )
    _render_range_and_forecast_panels(analysis, cur, p_n)


def _render_range_and_forecast_panels(analysis: RegimeAnalysis, cur: int, p_n) -> None:
    df = analysis.ohlc
    week = df.tail(252)
    show(
        panel(
            "52 WEEK RANGE",
            theme.GREEN,
            [
                ("High", fnum(float(week["High"].max()), pre="$"), theme.GREEN),
                ("Low", fnum(float(week["Low"].min()), pre="$"), theme.RED),
                (
                    "Avg Vol (3M)",
                    fvol(float(df["Volume"].tail(63).mean())) if "Volume" in df else "—",
                    theme.CYAN,
                ),
            ],
        )
    )
    show(
        panel(
            "N-STEP OUTLOOK",
            theme.CYAN,
            [
                (f"{STATES[j]} ahead", f"{p_n[cur, j] * 100:.1f}%", theme.REGIME_COLOR[j])
                for j in (2, 1, 0)
            ],
        )
    )
    show(
        panel(
            "STATIONARY π",
            theme.BLUE,
            [(STATES[j], f"{analysis.pi[j] * 100:.1f}%", theme.REGIME_COLOR[j]) for j in (2, 1, 0)],
        )
    )


def _render_summary_row(
    analysis: RegimeAnalysis, cfg: AnalysisConfig, cur, days_in, wf_last
) -> None:
    pos_txt, pos_c = theme.POS_NAME[int(wf_last["position"])]
    df = analysis.ohlc
    left, right = st.columns([2.2, 1])
    with left:
        overview_html = _model_overview_html(cfg, cur, days_in, pos_txt, pos_c)
        show(panel("MODEL OVERVIEW", theme.CYAN, body=overview_html))
    with right:
        show(
            panel(
                "MODEL INFO",
                theme.ORANGE,
                [
                    ("Data span", f"{df.index[0]:%Y-%m-%d} ~", theme.TEXT),
                    ("Bars", f"{len(df):,}", theme.CYAN),
                    ("Min train", f"{cfg.strategy.min_train}d", theme.CYAN),
                    ("Fee", f"{cfg.portfolio.fee_bps} bps", theme.CYAN),
                ],
            )
        )


def _model_overview_html(
    cfg: AnalysisConfig, cur: int, days_in: int, pos_txt: str, pos_c: str
) -> str:
    ticker = esc(cfg.ticker)
    side_word = "숏" if cfg.strategy.allow_short else "현금"
    regime_name = esc(theme.REGIME_NAME[cur])
    return (
        f"<p>{ticker}의 {cfg.regime.window}거래일 롤링 수익률이 "
        f"+{cfg.regime.threshold * 100:.1f}% 초과면 <b style='color:{theme.GREEN}'>BULL</b>, "
        f"-{cfg.regime.threshold * 100:.1f}% 미만이면 <b style='color:{theme.RED}'>BEAR</b>, "
        f"그 사이는 <b>SIDEWAYS</b>로 라벨링합니다. "
        f"매일 그 시점까지의 데이터로만 전이행렬을 "
        f"갱신(워크포워드)하고, P(→Bull) − P(→Bear)가 "
        f"+{cfg.strategy.min_signal:.2f} 초과면 롱, -{cfg.strategy.min_signal:.2f} 미만이면 "
        f"{side_word}, 그 사이는 현금으로 둡니다. "
        f"현재 {regime_name} 레짐 {days_in}일째이며 모델 포지션은 "
        f"<b style='color:{pos_c}'>{esc(pos_txt)}</b>입니다.</p>"
    )
