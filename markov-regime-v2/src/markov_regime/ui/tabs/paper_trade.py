"""PAPER TRADE tab: daily position bar chart, the trade ledger table, the
account summary panel, and round-trip stats.

Ported from v1 ``trading-dashboard/app.py``'s ``tab_tr`` block.

Must not import any sibling ``ui/tabs/*`` module.
"""

from __future__ import annotations

import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.types import RegimeAnalysis
from markov_regime.ui import charts, theme
from markov_regime.ui.components import box, fnum, panel, plot, show

_LEDGER_DISPLAY_COLUMNS = ["date", "action", "price", "qty", "cash", "equity", "fee"]


def render(analysis: RegimeAnalysis, cfg: AnalysisConfig) -> None:
    left, right = st.columns([2.6, 1])
    with left:
        _render_position_and_ledger(analysis)
    with right:
        _render_account_and_trips(analysis, cfg)


def _render_position_and_ledger(analysis: RegimeAnalysis) -> None:
    daily, ledger = analysis.sim.daily, analysis.sim.ledger
    with box("pos", "DAILY POSITION  (1=LONG · 0=FLAT · -1=SHORT)", theme.ORANGE):
        if not daily.empty:
            plot(charts.position_bar_figure(daily["date"], daily["actual_position"]))
    with box("ledger", "TRADE LOG", theme.CYAN):
        if ledger.empty:
            st.info("거래 없음")
        else:
            table = (
                ledger[_LEDGER_DISPLAY_COLUMNS]
                .sort_values("date", ascending=False)
                .reset_index(drop=True)
            )
            st.dataframe(table, width="stretch", height=380, hide_index=True)


def _render_account_and_trips(analysis: RegimeAnalysis, cfg: AnalysisConfig) -> None:
    m = analysis.sim.metrics
    daily = analysis.sim.daily
    last_day = daily.iloc[-1] if not daily.empty else None
    wf_last = analysis.frame.iloc[-1]
    pos_txt, pos_c = theme.POS_NAME[int(wf_last["position"])]

    show(
        panel(
            "ACCOUNT",
            theme.GREEN,
            [
                ("Initial", fnum(cfg.portfolio.initial_cash, "{:,.0f}", pre="$"), theme.TEXT),
                (
                    "Cash",
                    fnum(float(last_day["cash"]), pre="$") if last_day is not None else "—",
                    theme.CYAN,
                ),
                (
                    "Equity",
                    fnum(float(last_day["equity"]), pre="$") if last_day is not None else "—",
                    theme.GREEN,
                ),
                ("Position", pos_txt, pos_c),
            ],
            badge=(pos_txt, pos_c),
        )
    )
    show(
        panel(
            "ROUND TRIPS",
            theme.PURPLE,
            [
                ("Count", f"{m.n_round_trips}", theme.PURPLE),
                ("Win Rate", fnum(m.win_rate_pct, "{:.1f}", suf="%"), theme.PURPLE),
                ("Avg P&L", fnum(m.avg_trade_pnl, "{:+,.2f}", pre="$"), theme.PURPLE),
                ("Total Fees", fnum(m.total_fees, "{:,.2f}", pre="$"), theme.DIM),
                ("Years", f"{m.years}", theme.TEXT),
            ],
        )
    )
