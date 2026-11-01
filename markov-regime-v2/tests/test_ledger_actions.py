"""ledger_actions: store location and the record-button callback logic."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from markov_regime.data.ledger_store import LedgerStore
from markov_regime.ui import ledger_actions as la
from test_ledger import _forecast  # tests dir is on sys.path (conftest)


def test_ledger_path_honours_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    target = tmp_path / "x.jsonl"
    monkeypatch.setenv("MARKOV_LEDGER_PATH", str(target))

    assert la.ledger_path() == target


def test_ledger_path_defaults_to_paper_dir_next_to_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MARKOV_LEDGER_PATH", raising=False)

    path = la.ledger_path()

    assert path.parts[-2:] == ("paper", "ledger.jsonl")
    assert (path.parent.parent / "app.py").exists()


def _record(state: dict, store: LedgerStore, action: str = "buy") -> None:
    la.record_decision(
        state, store, "SPY", _forecast(), action, fee_bps=10, flat_band_1d=0.005,
        now=pd.Timestamp("2026-01-03 09:00", tz="Asia/Seoul"),
    )


def test_record_decision_saves_entry_and_sets_success_flash(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "l.jsonl")
    state = {la.NOTE_KEY: "  메모  "}

    _record(state, store)

    entries, _ = store.load()
    assert [(e.id, e.action, e.note) for e in entries] == [("SPY-2026-01-02", "buy", "메모")]
    assert entries[0].recorded_at.startswith("2026-01-03T09:00")
    kind, text = state[la.FLASH_KEY]
    assert kind == "success" and "SPY" in text
    assert state[la.NOTE_KEY] == ""


def test_record_decision_duplicate_warns_and_keeps_first(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "l.jsonl")
    state: dict = {}
    _record(state, store, "buy")

    _record(state, store, "sell")

    assert [e.action for e in store.load()[0]] == ["buy"]
    kind, text = state[la.FLASH_KEY]
    assert kind == "warning" and "이미 기록했습니다" in text


def test_pop_flash_returns_message_once() -> None:
    state = {la.FLASH_KEY: ("success", "ok")}

    assert la.pop_flash(state) == ("success", "ok")
    assert la.pop_flash(state) is None


@pytest.mark.parametrize(
    ("action", "phrase"), [("buy", "'매수'를"), ("sell", "'매도'를"), ("hold", "'관망'을")]
)
def test_flash_uses_correct_object_particle(tmp_path: Path, action: str, phrase: str) -> None:
    state: dict = {}

    _record(state, LedgerStore(tmp_path / "l.jsonl"), action)

    assert phrase in state[la.FLASH_KEY][1]


def test_record_decision_survives_os_error_with_warning() -> None:
    class BrokenStore:
        def append(self, _entry) -> None:
            raise PermissionError("locked")

    state: dict = {}

    _record(state, BrokenStore(), "buy")  # type: ignore[arg-type]

    kind, text = state[la.FLASH_KEY]
    assert kind == "warning" and "저장하지 못했습니다" in text


def test_delete_entry_removes_row_resets_checkbox_and_flashes(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "l.jsonl")
    state: dict = {}
    _record(state, store)
    state.update({la.DELETE_ID_KEY: "SPY-2026-01-02", la.DELETE_OK_KEY: True})

    la.delete_entry(state, store)

    assert store.load()[0] == []
    assert state[la.DELETE_OK_KEY] is False
    assert la.DELETE_ID_KEY not in state
    assert state[la.DELETE_FLASH_KEY][0] == "success"


def test_delete_entry_warns_when_nothing_deleted(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "l.jsonl")
    state = {la.DELETE_ID_KEY: "ghost", la.DELETE_OK_KEY: True}

    la.delete_entry(state, store)

    assert state[la.DELETE_FLASH_KEY][0] == "warning"
    assert state[la.DELETE_OK_KEY] is False
