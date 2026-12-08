"""Sidebar-input validation and ``st.session_state`` orchestration helpers.

Resolves docs/audit_v1.md PY-009 (v1 collected/validated sidebar inputs as
bare module-level statements mixed with layout code) and the T9 acceptance
criterion "화면에 원시 예외 메시지를 노출하지 않는다" (never surface a raw
exception to the screen): :func:`build_config` catches
``domain.config.AnalysisConfig``'s ``ValueError`` and re-raises it as
:class:`ConfigValidationError`, a small, UI-owned type ``app.py`` can catch
and display with ``st.error`` -- never an uncaught domain exception.

Every function here takes/returns a plain ``MutableMapping`` in place of
``st.session_state`` (which is itself dict-like), so these are testable with
a plain ``dict`` and no streamlit runtime.

Pure Python + ``domain.config``: no streamlit import (keeps this importable
in tests without a running app; ``app.py`` is the only caller that ever
passes it a real ``st.session_state``).
"""

from __future__ import annotations

import logging
from collections.abc import MutableMapping
from dataclasses import dataclass

from markov_regime.domain.config import (
    AnalysisConfig,
    ForecastConfig,
    PortfolioConfig,
    RegimeConfig,
    StrategyConfig,
)

logger = logging.getLogger(__name__)

DEFAULT_TICKER = "SPY"
DEFAULT_PERIOD = "1Y"


class ConfigValidationError(ValueError):
    """A sidebar input failed :class:`AnalysisConfig`'s validation.

    Wraps the original ``ValueError`` with the same, already-safe message
    (see ``domain/config.py``: messages describe the violated constraint,
    never leak internals) so ``app.py`` can catch one UI-owned type and show
    it with ``st.error`` instead of letting a bare domain exception surface.
    """


@dataclass(frozen=True)
class SidebarInputs:
    """Raw values read from the MODEL SETTINGS sidebar + ticker box, before
    validation. Mirrors v1's ``params`` dict (app.py line 295), typed."""

    ticker: str
    years: int
    window: int
    threshold: float
    min_train: int
    initial_cash: float
    fee_bps: int
    n_step: int
    allow_short: bool
    min_signal: float
    flat_band_1d: float = ForecastConfig().flat_band_1d


def build_config(inputs: SidebarInputs) -> AnalysisConfig:
    """Validate ``inputs`` into a frozen :class:`AnalysisConfig`.

    Raises :class:`ConfigValidationError` (never a bare ``ValueError``) if
    any field is out of range -- see ``domain/config.py`` for the rules.
    """
    ticker = inputs.ticker.strip().upper()
    try:
        return AnalysisConfig(
            ticker=ticker,
            years=inputs.years,
            n_step=inputs.n_step,
            regime=RegimeConfig(window=inputs.window, threshold=inputs.threshold),
            strategy=StrategyConfig(
                min_train=inputs.min_train,
                allow_short=inputs.allow_short,
                min_signal=inputs.min_signal,
            ),
            portfolio=PortfolioConfig(initial_cash=inputs.initial_cash, fee_bps=inputs.fee_bps),
            forecast=ForecastConfig(flat_band_1d=inputs.flat_band_1d),
        )
    except ValueError as exc:
        logger.warning("build_config: rejected sidebar input for ticker=%r: %s", ticker, exc)
        raise ConfigValidationError(str(exc)) from exc


def init_session_state(session_state: MutableMapping) -> None:
    """Set the two session defaults v1 relied on (``ticker_input``,
    ``period``) -- idempotent, matches v1's ``ss.setdefault`` calls."""
    session_state.setdefault("ticker_input", DEFAULT_TICKER)
    session_state.setdefault("period", DEFAULT_PERIOD)


def request_run(session_state: MutableMapping) -> None:
    """Mark that the next script run should (re)analyse the active ticker
    (mirrors v1's ``_request_run`` on-change callback)."""
    session_state["_run"] = True


def select_screened_symbol(session_state: MutableMapping) -> None:
    """Copy the SCREENER tab's selected symbol into the main ticker box and
    request a run (mirrors v1's ``_analyse_screened`` callback)."""
    session_state["ticker_input"] = session_state["screen_sel"]
    session_state["_run"] = True


def select_universe_symbol(session_state: MutableMapping) -> None:
    """Command-row universe picker callback: copy the picked symbol into the
    ticker box and request a run. A cleared pick (``None``) is a no-op."""
    picked = session_state.get("universe_pick")
    if not picked:
        return
    session_state["ticker_input"] = picked
    session_state["_run"] = True


def should_run(session_state: MutableMapping) -> bool:
    """True iff this script run should (re)compute the active analysis: the
    RUN button was clicked, an on-change callback set the one-shot ``_run``
    flag (popped here so it only fires once), or there is no ``active``
    config yet (first load). Mirrors v1's
    ``run or ss.pop("_run", False) or "active" not in ss``, minus the button
    click itself (the caller ORs this with the button's return value)."""
    return bool(session_state.pop("_run", False)) or "active" not in session_state
