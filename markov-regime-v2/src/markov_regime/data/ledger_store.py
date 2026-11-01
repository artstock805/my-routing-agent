"""JSONL persistence for the paper ledger (one entry per line, append-only).

Loading tolerates damage: unreadable lines are skipped and counted so a
corrupt line never stops the app. Settlement results are never stored here.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from markov_regime.domain.ledger import LedgerEntry

_ENCODING = "utf-8"
_NEWLINE = chr(10)


class DuplicateEntryError(ValueError):
    """An entry with the same id (ticker + as_of) is already in the ledger."""


def _parse(line: str) -> LedgerEntry | None:
    try:
        return LedgerEntry.from_dict(json.loads(line))
    except (ValueError, KeyError, TypeError):
        return None


def _is_entry(line: str, entry_id: str) -> bool:
    entry = _parse(line)
    return entry is not None and entry.id == entry_id


class LedgerStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _lines(self) -> list[str]:
        if not self.path.exists():
            return []
        text = self.path.read_text(encoding=_ENCODING)
        # Split on a plain newline only: str.splitlines() also breaks on U+2028, U+0085 and
        # the C0 separators, which json.dumps(ensure_ascii=False) leaves raw inside notes.
        return [line for line in text.split(_NEWLINE) if line.strip()]

    def load(self) -> tuple[list[LedgerEntry], int]:
        """All readable entries in file order, plus the count of unreadable lines."""
        entries: list[LedgerEntry] = []
        skipped = 0
        for line in self._lines():
            entry = _parse(line)
            if entry is None:
                skipped += 1
            else:
                entries.append(entry)
        return entries, skipped

    def append(self, entry: LedgerEntry) -> None:
        if any(e.id == entry.id for e in self.load()[0]):
            raise DuplicateEntryError(entry.id)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry.to_dict(), ensure_ascii=False)
        prefix = "" if self._ends_cleanly() else _NEWLINE
        with self.path.open("a", encoding=_ENCODING, newline="") as fh:
            fh.write(prefix + line + _NEWLINE)

    def _ends_cleanly(self) -> bool:
        """True when the file is absent/empty or its last byte is a newline."""
        if not self.path.exists() or self.path.stat().st_size == 0:
            return True
        with self.path.open("rb") as fh:
            fh.seek(-1, os.SEEK_END)
            return fh.read(1) == _NEWLINE.encode(_ENCODING)

    def delete(self, entry_id: str) -> bool:
        """Remove one entry; unreadable lines are kept untouched."""
        lines = self._lines()
        kept = [line for line in lines if not _is_entry(line, entry_id)]
        if len(kept) == len(lines):
            return False
        self._write(kept)
        return True

    def _write(self, lines: list[str]) -> None:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text("".join(f"{line}\n" for line in lines), encoding=_ENCODING, newline="")
        os.replace(tmp, self.path)

