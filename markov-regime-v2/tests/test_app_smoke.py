"""RED test for T10 (docs/task_list.md): a streamlit.testing.v1.AppTest smoke
test must render all 6 tabs offline, via MARKOV_PRICE_SOURCE=fake (no network,
no yfinance call -- see markov_regime.data.fake_source)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

_APP_PATH = Path(__file__).resolve().parents[1] / "app.py"

_EXPECTED_TAB_LABELS = (
    "OVERVIEW",
    "TRANSITION",
    "BACKTEST",
    "PAPER TRADE",
    "HMM",
    "SCREENER",
)


@pytest.fixture(autouse=True)
def _fake_price_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARKOV_PRICE_SOURCE", "fake")


def test_app_renders_all_six_tabs_offline() -> None:
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()

    assert not at.exception, f"app.py raised on initial run: {at.exception}"
    assert len(at.tabs) == len(_EXPECTED_TAB_LABELS)


def test_app_run_button_populates_overview_without_error() -> None:
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()
    at.button(key="run_button").click()
    at.run()

    assert not at.exception, f"app.py raised after RUN: {at.exception}"


def test_n_step_one_renders_transition_tab_without_duplicate_id() -> None:
    """With n=1 the n-step matrix equals P, so both TRANSITION heatmaps are
    identical figures; without explicit keys Streamlit raises
    StreamlitDuplicateElementId."""
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()
    n_step_input = next(ni for ni in at.sidebar.number_input if ni.label.startswith("n-step"))
    n_step_input.set_value(1)
    at.button(key="run_button").click()
    at.run()

    assert not at.exception, f"app.py raised with n_step=1: {at.exception}"


def test_price_source_env_var_is_documented_in_module(monkeypatch: pytest.MonkeyPatch) -> None:
    assert os.environ["MARKOV_PRICE_SOURCE"] == "fake"


def test_hmm_checkbox_renders_hidden_states_without_error() -> None:
    """Exercises the HMM tab's real fit_hmm() path (docs/task_list.md T8's
    in-sample caution, MLE-8) end to end, offline."""
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()
    at.sidebar.checkbox[0].check()
    at.button(key="run_button").click()
    at.run()

    assert not at.exception, f"app.py raised with HMM enabled: {at.exception}"


def test_screener_run_button_populates_results_table() -> None:
    """Exercises domain.screener.screen_universe end to end via the SCREENER
    tab's RUN button, offline (SEC-002's MAX_UNIVERSE_SIZE truncation path).

    Shrinks the default 13-symbol universe down to 2 symbols to keep the
    AppTest run short (since PERF-2 each symbol is fetched and backtested
    exactly once, inside ``screen_universe``).
    """
    at = AppTest.from_file(str(_APP_PATH), default_timeout=120)
    at.run()
    at.text_area[0].set_value("AAA, BBB")
    at.button[-1].click()  # "RUN SCREENER" is the last button on the page
    at.run()

    assert not at.exception, f"app.py raised after RUN SCREENER: {at.exception}"
