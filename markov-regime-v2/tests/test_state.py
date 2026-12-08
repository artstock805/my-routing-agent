"""ui/state.py: sidebar inputs -> AnalysisConfig, plus session_state helpers.

Uses a plain dict as a stand-in for ``st.session_state`` -- both support
``setdefault``/``pop``/item access, so these tests need no streamlit runtime
(docs/task_list.md T9 acceptance: "화면에 원시 예외 메시지를 노출하지 않는다").
"""

from __future__ import annotations

import pytest

from markov_regime.domain.config import AnalysisConfig
from markov_regime.ui.state import (
    ConfigValidationError,
    SidebarInputs,
    build_config,
    init_session_state,
    request_run,
    select_screened_symbol,
    select_universe_symbol,
    should_run,
)


def _inputs(**overrides) -> SidebarInputs:
    base = dict(
        ticker="spy",
        years=10,
        window=20,
        threshold=0.02,
        min_train=252,
        initial_cash=10_000.0,
        fee_bps=10,
        n_step=5,
        allow_short=False,
        min_signal=0.0,
    )
    base.update(overrides)
    return SidebarInputs(**base)


def test_build_config_passes_flat_band_into_forecast_config() -> None:
    cfg = build_config(_inputs(flat_band_1d=0.012))
    assert cfg.forecast.flat_band_1d == pytest.approx(0.012)


def test_build_config_wraps_invalid_flat_band_as_config_validation_error() -> None:
    with pytest.raises(ConfigValidationError):
        build_config(_inputs(flat_band_1d=0.0))


def test_build_config_uppercases_and_strips_ticker() -> None:
    cfg = build_config(_inputs(ticker="  spy  "))
    assert isinstance(cfg, AnalysisConfig)
    assert cfg.ticker == "SPY"


def test_build_config_wraps_invalid_ticker_as_config_validation_error() -> None:
    with pytest.raises(ConfigValidationError) as exc_info:
        build_config(_inputs(ticker="<img src=x>"))
    exc = exc_info.value
    # Must be exactly the UI-owned wrapper type, never a bare ValueError
    # (or some other ValueError subclass) escaping domain/config.py.
    assert type(exc) is ConfigValidationError
    # Message is the controlled "invalid ticker ..." string build_config
    # produces, not a raw traceback/repr of an unrelated internal error.
    assert str(exc).startswith("invalid ticker ")


def test_build_config_propagates_window_vs_min_train_rule() -> None:
    with pytest.raises(ConfigValidationError):
        build_config(_inputs(window=300, min_train=252))


def test_init_session_state_sets_defaults_once() -> None:
    session = {"ticker_input": "NVDA"}
    init_session_state(session)
    assert session["ticker_input"] == "NVDA"
    assert session["period"] == "1Y"


def test_request_run_sets_flag() -> None:
    session: dict = {}
    request_run(session)
    assert session["_run"] is True


def test_select_screened_symbol_copies_selection_and_requests_run() -> None:
    session = {"screen_sel": "AAPL"}
    select_screened_symbol(session)
    assert session["ticker_input"] == "AAPL"
    assert session["_run"] is True


def test_select_universe_symbol_copies_pick_and_requests_run() -> None:
    session = {"universe_pick": "NVDA"}
    select_universe_symbol(session)
    assert session["ticker_input"] == "NVDA"
    assert session["_run"] is True


def test_select_universe_symbol_ignores_cleared_pick() -> None:
    session = {"universe_pick": None, "ticker_input": "SPY"}
    select_universe_symbol(session)
    assert session["ticker_input"] == "SPY"
    assert "_run" not in session


def test_should_run_true_on_first_load_with_no_active_config() -> None:
    session: dict = {}
    assert should_run(session) is True


def test_should_run_pops_one_shot_flag() -> None:
    session = {"_run": True, "active": object()}
    assert should_run(session) is True
    assert "_run" not in session
    assert should_run(session) is False
