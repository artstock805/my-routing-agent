"""SCREENER tab: run ``domain.screener.screen_universe`` over a user-entered
symbol list (offline, via an injected ``PriceSource``), then let the user
promote a screened symbol into the main ticker box.

Ported from v1 ``trading-dashboard/app.py``'s ``tab_scr`` block plus
``screen.py``'s ``DEFAULT_UNIVERSE``.

Resolves docs/audit_v1.md SEC-002 (unbounded screener input): the text area
itself has no length cap, but ``domain.screener.MAX_UNIVERSE_SIZE`` (50)
truncates the parsed symbol list before any per-symbol fetch/backtest work
happens (enforced inside ``screen_universe`` itself, not duplicated here).

``render`` takes an extra ``source``/``session_state`` beyond
``(analysis, cfg)`` -- the documented exception in docs/architecture.md
section 5 ("SCREENER 탭은 screen_universe(symbols, cached_source,
cfg)를 호출한다"): screening does not depend on any single
ticker's ``RegimeAnalysis``.

Must not import any sibling ``ui/tabs/*`` module.
"""

from __future__ import annotations

from collections.abc import MutableMapping

import pandas as pd
import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.screener import screen_universe
from markov_regime.domain.source import PriceSource
from markov_regime.ui import charts, theme
from markov_regime.ui.components import box, plot
from markov_regime.ui.state import select_screened_symbol

DEFAULT_UNIVERSE = (
    "SPY", "QQQ", "DIA", "IWM", "MDY",
    "BTC-USD", "ETH-USD",
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "TSLA",
)


def render(cfg: AnalysisConfig, source: PriceSource, session_state: MutableMapping) -> None:
    universe_text = st.text_area(
        "후보 종목 풀 (콤마로 구분)",
        value=", ".join(DEFAULT_UNIVERSE),
        height=80,
    )
    st.caption("통과 조건: 전략 > Buy&Hold · Sharpe > 0.5 · MDD > −25%")
    _handle_run_button(universe_text, source, cfg, session_state)

    result = session_state.get("screen_df")
    if result is None:
        st.info("후보 풀을 확인하고 🛰 RUN SCREENER 를 누르세요.")
    elif result.empty:
        st.info("통과한 종목이 없습니다.")
    else:
        _render_results(result, session_state)


def _handle_run_button(
    universe_text: str, source: PriceSource, cfg: AnalysisConfig, session_state: MutableMapping
) -> None:
    if not st.button("🛰 RUN SCREENER", type="primary", width="stretch"):
        return
    symbols = _parse_universe(universe_text)
    if not symbols:
        st.warning("종목 풀을 입력하세요.")
        return
    with st.spinner(f"{len(symbols)}개 종목 스크리닝 중 …"):
        session_state["screen_df"] = _screen_with_metrics(symbols, source, cfg)


def _parse_universe(text: str) -> list[str]:
    return [token.strip().upper() for token in text.replace(" ", "").split(",") if token.strip()]


def _screen_with_metrics(
    symbols: list[str], source: PriceSource, cfg: AnalysisConfig
) -> pd.DataFrame:
    """PERF-2: display ``screen_universe``'s own rows (metrics included) --
    no second fetch and no per-symbol ``run_analysis`` re-run."""
    base = screen_universe(symbols, source, cfg)
    return pd.DataFrame([_display_row(r) for r in base.to_dict("records")])


def _display_row(record: dict) -> dict:
    regime = record["regime"]
    has_regime = regime is not None and not pd.isna(regime)
    return {
        **{k: v for k, v in record.items() if k != "score"},
        "reason": record["reason"] or "",
        "regime": theme.REGIME_NAME[int(regime)] if has_regime else "—",
    }


def _render_results(result: pd.DataFrame, session_state: MutableMapping) -> None:
    left, right = st.columns([1.7, 1])
    with left:
        _render_table(result)
        _render_promote_control(result, session_state)
    with right:
        _render_bar_chart(result)


def _render_table(result: pd.DataFrame) -> None:
    with box("scr_tbl", "SCREEN RESULTS", theme.ORANGE):
        display = result.copy()
        display["passed"] = display["passed"].map({True: "✅ PASS", False: "❌ FAIL"})
        st.dataframe(display, width="stretch", height=380, hide_index=True)


def _render_promote_control(result: pd.DataFrame, session_state: MutableMapping) -> None:
    st.selectbox(
        "메인 분석 종목으로 설정", result["symbol"].tolist(), key="screen_sel"
    )
    st.button(
        "ANALYSE ▶",
        type="primary",
        width="stretch",
        on_click=select_screened_symbol,
        args=(session_state,),
    )


def _render_bar_chart(result: pd.DataFrame) -> None:
    with box("scr_bar", "STRATEGY vs BUY & HOLD (%)", theme.CYAN):
        fig = charts.screener_bar_figure(
            symbols=result["symbol"].tolist(),
            strategy_return_pct=result["strategy_return_pct"].tolist(),
            buy_hold_return_pct=result["buy_hold_return_pct"].tolist(),
            passed=result["passed"].tolist(),
        )
        plot(fig)
