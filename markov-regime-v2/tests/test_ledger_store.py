"""LedgerStore: append-only JSONL persistence with tolerant loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from markov_regime.data.ledger_store import DuplicateEntryError, LedgerStore
from markov_regime.domain.ledger import HorizonSnapshot, LedgerEntry


def _entry(as_of: str = "2026-01-02", ticker: str = "SPY", note: str = "한글 메모") -> LedgerEntry:
    snap = HorizonSnapshot(1, 0.005, (0.2, 0.3, 0.5), (0.3, 0.4, 0.3), 0.01, float("nan"), "buy")
    return LedgerEntry(
        id=f"{ticker}-{as_of}", ticker=ticker, as_of=as_of, entry_close=100.0, action="buy",
        note=note, recorded_at="2026-01-02T10:00:00+09:00", regime=2, days_in_state=3,
        fee_bps=10, flat_band_1d=0.005, horizons=(snap,),
    )


def test_missing_file_loads_as_empty_ledger(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "nope" / "ledger.jsonl")

    assert store.load() == ([], 0)


def test_append_then_load_round_trips_and_creates_parent_dir(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "paper" / "ledger.jsonl")
    entry = _entry()

    store.append(entry)
    entries, skipped = store.load()

    assert skipped == 0
    assert [e.id for e in entries] == [entry.id]
    assert entries[0].note == "한글 메모"
    assert entries[0].horizons[0].probs == (0.2, 0.3, 0.5)


def test_file_has_one_utf8_json_object_per_line(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    store = LedgerStore(path)
    store.append(_entry("2026-01-02"))
    store.append(_entry("2026-01-05"))

    lines = path.read_text(encoding="utf-8").splitlines()

    assert len(lines) == 2
    assert json.loads(lines[1])["as_of"] == "2026-01-05"


def test_append_rejects_duplicate_id_without_overwriting(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "ledger.jsonl")
    store.append(_entry(note="first"))

    with pytest.raises(DuplicateEntryError):
        store.append(_entry(note="second"))

    entries, _ = store.load()
    assert [e.note for e in entries] == ["first"]


def test_delete_removes_only_that_entry(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "ledger.jsonl")
    store.append(_entry("2026-01-02"))
    store.append(_entry("2026-01-05"))

    removed = store.delete("SPY-2026-01-02")

    assert removed is True
    assert [e.id for e in store.load()[0]] == ["SPY-2026-01-05"]


def test_delete_unknown_id_returns_false_and_keeps_file(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "ledger.jsonl")
    store.append(_entry())

    assert store.delete("QQQ-2026-01-02") is False
    assert len(store.load()[0]) == 1


def test_delete_on_missing_file_returns_false(tmp_path: Path) -> None:
    assert LedgerStore(tmp_path / "ledger.jsonl").delete("x") is False


def test_corrupt_lines_are_skipped_and_counted(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    store = LedgerStore(path)
    store.append(_entry())
    with path.open("a", encoding="utf-8") as fh:
        fh.write("{not json\n")
        fh.write('{"id": "x"}\n')  # valid JSON, missing fields
        fh.write("\n")  # blank lines are ignored, not counted

    entries, skipped = store.load()

    assert len(entries) == 1
    assert skipped == 2


def test_append_after_corrupt_line_still_works(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    path.write_text("{broken", encoding="utf-8")  # no trailing newline
    store = LedgerStore(path)

    store.append(_entry())

    entries, skipped = store.load()
    assert len(entries) == 1 and skipped == 1


def test_delete_preserves_unreadable_lines(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    store = LedgerStore(path)
    store.append(_entry("2026-01-02"))
    with path.open("a", encoding="utf-8") as fh:
        fh.write("{broken\n")

    store.delete("SPY-2026-01-02")

    assert path.read_text(encoding="utf-8").strip() == "{broken"


def test_note_with_unicode_line_separators_round_trips(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "ledger.jsonl")
    note = "a b\u0085c\x1cd\x1de\x1ef"
    store.append(_entry(note=note))

    entries, skipped = store.load()

    assert skipped == 0
    assert entries[0].note == note


def test_append_does_not_rewrite_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = LedgerStore(tmp_path / "ledger.jsonl")
    store.append(_entry("2026-01-02"))

    def boom(*_args, **_kwargs):
        raise PermissionError("locked")

    monkeypatch.setattr("os.replace", boom)
    store.append(_entry("2026-01-05"))

    assert len(store.load()[0]) == 2
