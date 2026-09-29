"""Markov Regime Terminal v2 -- thin entrypoint: wires ``ui.state`` (sidebar
-> ``AnalysisConfig`` + ``st.session_state``), ``ui.cache`` (PriceSource-
backed fetch/analyse, the ``MARKOV_PRICE_SOURCE=fake`` offline switch), and
``ui.tabs.*`` (six independent tab renderers) together.

Resolves docs/audit_v1.md PY-009: v1's ``app.py`` was a 728-line monolith
mixing UI, data-fetch, and orchestration as bare module-level script code
with up to 6 levels of nesting. All computation lives in ``domain/*``, all
data access in ``data/*``, all presentation in ``ui/*``; this file only
assembles them.

Run with: ``streamlit run app.py`` (or ``run_dashboard.bat`` on Windows,
which binds ``--server.address 127.0.0.1`` -- see docs/audit_v1.md SEC-001).
"""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.ui import cache, components, state, theme
from markov_regime.ui.tabs import backtest, hmm, overview, paper_trade, screener, transition

_TAB_LABELS = ["OVERVIEW", "TRANSITION", "BACKTEST", "PAPER TRADE", "HMM", "SCREENER"]


def _read_sidebar() -> tuple[state.SidebarInputs, bool]:
    with st.sidebar:
        st.header("MODEL SETTINGS")
        years = st.slider("데이터 기간 (년)", 1, 20, 10)
        window = st.number_input("롤링 윈도우 (거래일)", 5, 120, 20)
        threshold = st.number_input("레짐 임계값", 0.005, 0.2, 0.02, step=0.005, format="%.3f")
        min_train = st.number_input("최소 학습 기간 (거래일)", 100, 1000, 252, step=50)
        initial_cash = st.number_input("초기 자본금 ($)", 1_000, 1_000_000, 10_000, step=1_000)
        fee_bps = st.number_input("수수료 (bps)", 0, 100, 10, step=5)
        n_step = st.number_input("n-step 전이행렬 (n)", 1, 20, 5)
        st.markdown("**STRATEGY**")
        pos_mode = st.radio("포지션 모드", ["Long/Cash", "Long/Short"], horizontal=True)
        min_signal = st.number_input(
            "확신도 필터 |signal| >", 0.0, 0.9, 0.0, step=0.05, format="%.2f"
        )
        show_hmm = st.checkbox("HMM 추가 분석 (hmmlearn)", value=False)
        st.caption("값을 바꾼 뒤 상단 ▶ RUN 을 누르면 반영됩니다.")

    inputs = state.SidebarInputs(
        ticker=st.session_state["ticker_input"],
        years=int(years),
        window=int(window),
        threshold=float(threshold),
        min_train=int(min_train),
        initial_cash=float(initial_cash),
        fee_bps=int(fee_bps),
        n_step=int(n_step),
        allow_short=pos_mode == "Long/Short",
        min_signal=float(min_signal),
    )
    return inputs, show_hmm


def _render_command_row() -> bool:
    col1, col2, col3 = st.columns([1.6, 1.6, 0.6], vertical_alignment="center")
    col1.markdown('<div class="mt-title">REGIME RESEARCH</div>', unsafe_allow_html=True)
    col2.text_input(
        "티커", key="ticker_input", label_visibility="collapsed",
        placeholder="> Enter ticker (SPY, NVDA, BTC-USD ...)",
        on_change=state.request_run, args=(st.session_state,),
    )
    return col3.button("▶ RUN", key="run_button", type="primary", width="stretch")


def _update_active_config(run_clicked: bool, inputs: state.SidebarInputs) -> None:
    if not (run_clicked or state.should_run(st.session_state)):
        return
    try:
        st.session_state["active"] = state.build_config(inputs)
    except state.ConfigValidationError as exc:
        st.session_state.pop("active", None)
        st.error(str(exc))


def _screener_config(inputs: state.SidebarInputs) -> AnalysisConfig:
    """A best-effort ``AnalysisConfig`` for the SCREENER tab: only the shared
    strategy/portfolio knobs matter there, not ``ticker`` (each screened
    symbol supplies its own). Falls back to defaults if the sidebar's current
    ticker/window combo happens to be invalid."""
    try:
        return state.build_config(replace(inputs, ticker="SPY"))
    except state.ConfigValidationError:
        return AnalysisConfig(ticker="SPY", years=inputs.years, n_step=inputs.n_step)


def _run_analysis(cfg: AnalysisConfig | None):
    if cfg is None:
        return None
    source = cache.get_price_source()
    with st.spinner(f"{cfg.ticker} 데이터 수집 & 분석 중 …"):
        ohlc = cache.fetch_ohlc(source, cfg.ticker, cfg.years)
    if ohlc.empty:
        st.error(f"'{cfg.ticker}' 데이터를 가져오지 못했습니다. 티커를 확인하세요.")
        return None
    analysis = cache.analyse(ohlc, cfg)
    if analysis is None:
        st.warning("데이터가 부족합니다. 기간을 늘리거나 최소 학습 기간을 줄이세요.")
    return analysis


def _render_quote_strip(analysis, cfg: AnalysisConfig) -> None:
    df = analysis.ohlc
    last, prev = df.iloc[-1], df.iloc[-2]
    change = float(last["Close"] - prev["Close"])
    change_pct = change / float(prev["Close"]) * 100
    cur = int(analysis.labels.iloc[-1])
    components.show(
        components.quote_strip_html(
            ticker=cfg.ticker,
            last_close=float(last["Close"]),
            change=change,
            change_pct=change_pct,
            volume_text=components.fvol(float(last.get("Volume", float("nan")))),
            high=float(last["High"]),
            low=float(last["Low"]),
            regime_name=theme.REGIME_NAME[cur],
            regime_color=theme.REGIME_COLOR[cur],
            as_of=f"{df.index[-1]:%Y-%m-%d}",
        )
    )


def _render_tabs(
    analysis, cfg: AnalysisConfig, show_hmm: bool, screener_cfg: AnalysisConfig
) -> None:
    tabs = st.tabs(_TAB_LABELS)
    tab_ov, tab_tx, tab_bt, tab_pt, tab_hmm, tab_scr = tabs

    if analysis is None:
        for tab in tabs[:5]:
            with tab:
                st.info("분석 결과가 없습니다. 상단에 티커를 입력하고 ▶ RUN 을 누르세요.")
    else:
        with tab_ov:
            overview.render(analysis, cfg)
        with tab_tx:
            transition.render(analysis, cfg)
        with tab_bt:
            backtest.render(analysis, cfg)
        with tab_pt:
            paper_trade.render(analysis, cfg)
        with tab_hmm:
            hmm.render(analysis, cfg, show_hmm)

    with tab_scr:
        screener.render(screener_cfg, cache.get_price_source(), st.session_state)


def main() -> None:
    st.set_page_config(page_title="Markov Regime Terminal", page_icon="\U0001F4C8", layout="wide")
    theme.inject_global_css()
    state.init_session_state(st.session_state)

    inputs, show_hmm = _read_sidebar()

    now = pd.Timestamp.now(tz="Asia/Seoul")
    active = st.session_state.get("active")
    active_ticker = (
        active.ticker if active is not None else st.session_state["ticker_input"].upper()
    )
    components.show(
        components.top_bar_html(active_ticker, inputs.initial_cash, f"{now:%d %b %y %H:%M:%S} KST")
    )

    run_clicked = _render_command_row()
    _update_active_config(run_clicked, inputs)

    cfg = st.session_state.get("active")
    analysis = _run_analysis(cfg)
    if analysis is not None:
        _render_quote_strip(analysis, cfg)

    _render_tabs(analysis, cfg, show_hmm, _screener_config(inputs))
    components.show(components.status_bar_html(ready=analysis is not None))


main()
