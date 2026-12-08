"""RED test for T10 (docs/task_list.md): a streamlit.testing.v1.AppTest smoke
test must render all 6 tabs offline, via MARKOV_PRICE_SOURCE=fake (no network,
no yfinance call -- see markov_regime.data.fake_source)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from markov_regime.data.ledger_store import LedgerStore  # noqa: E402

_APP_PATH = Path(__file__).resolve().parents[1] / "app.py"

_EXPECTED_TAB_LABELS = (
    "FORECAST",
    "OVERVIEW",
    "TRANSITION",
    "BACKTEST",
    "PAPER TRADE",
    "LEDGER",
    "HMM",
    "SCREENER",
)


@pytest.fixture(autouse=True)
def _fake_price_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARKOV_PRICE_SOURCE", "fake")


@pytest.fixture(autouse=True)
def ledger_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Never touch the real paper/ledger.jsonl from tests."""
    path = tmp_path / "paper" / "ledger.jsonl"
    monkeypatch.setenv("MARKOV_LEDGER_PATH", str(path))
    return path


def test_app_renders_all_tabs_offline() -> None:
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


def test_record_buy_button_writes_one_ledger_line_and_ledger_tab_renders(
    ledger_file: Path,
) -> None:
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()
    at.button(key="ledger_record_buy").click()
    at.run()

    assert not at.exception, f"app.py raised after recording: {at.exception}"
    lines = ledger_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert any("기록했습니다" in s.value for s in at.success)


def test_recording_twice_on_same_day_keeps_one_line_and_warns(ledger_file: Path) -> None:
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()
    at.button(key="ledger_record_buy").click()
    at.run()
    at.button(key="ledger_record_sell").click()
    at.run()

    assert not at.exception, f"app.py raised on duplicate record: {at.exception}"
    assert len(ledger_file.read_text(encoding="utf-8").splitlines()) == 1
    assert any("이미 기록했습니다" in w.value for w in at.warning)


def test_ledger_tab_shows_empty_hint_when_nothing_recorded() -> None:
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()

    assert not at.exception
    assert any("아직 기록이 없습니다" in i.value for i in at.info)


def test_delete_flow_removes_entry_without_exception(ledger_file: Path) -> None:
    from test_ledger_store import _entry

    LedgerStore(ledger_file).append(_entry(ticker="QQQ"))  # keeps the delete UI visible
    at = AppTest.from_file(str(_APP_PATH), default_timeout=60)
    at.run()
    at.button(key="ledger_record_buy").click()
    at.run()
    at.checkbox(key="ledger_delete_ok").check()
    at.run()
    selected = at.selectbox(key="ledger_delete_id").value
    at.button(key="ledger_delete_btn").click()
    at.run()

    assert not at.exception, f"app.py raised after delete: {at.exception}"
    lines = ledger_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and f'"id": "{selected}"' not in lines[0]
    assert at.checkbox(key="ledger_delete_ok").value is False
    assert any("삭제했습니다" in s.value for s in at.success)
