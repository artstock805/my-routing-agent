"""Glue between the FORECAST/LEDGER tabs and the paper-ledger store.

Streamlit-free on purpose: callbacks take a ``MutableMapping`` in place of
``st.session_state`` (same convention as ``ui.state``), so they are testable
with a plain dict. Tabs must not import each other, so shared behaviour lives
here.
"""

from __future__ import annotations

import os
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

import pandas as pd

from markov_regime.data.ledger_store import DuplicateEntryError, LedgerStore
from markov_regime.domain.ledger import make_entry
from markov_regime.domain.types import ForecastResult

LEDGER_PATH_ENV_VAR = "MARKOV_LEDGER_PATH"
NOTE_KEY = "ledger_note"
FLASH_KEY = "ledger_flash"
DELETE_ID_KEY = "ledger_delete_id"
DELETE_OK_KEY = "ledger_delete_ok"
DELETE_FLASH_KEY = "ledger_delete_flash"
ACTION_KO = {"buy": "매수", "sell": "매도", "hold": "관망"}
_SAVE_FAILED = "기록을 저장하지 못했습니다. 파일 접근 권한이나 잠금(OneDrive·백신)을 확인하세요."
_REPO_ROOT = Path(__file__).resolve().parents[3]  # .../markov-regime-v2 (holds app.py)


def object_particle(word: str) -> str:
    """을 after a final consonant (batchim), otherwise 를."""
    last = ord(word[-1])
    has_batchim = 0xAC00 <= last <= 0xD7A3 and (last - 0xAC00) % 28 != 0
    return "을" if has_batchim else "를"


def ledger_path() -> Path:
    override = os.environ.get(LEDGER_PATH_ENV_VAR, "").strip()
    return Path(override) if override else _REPO_ROOT / "paper" / "ledger.jsonl"


def get_store() -> LedgerStore:
    return LedgerStore(ledger_path())


def record_decision(
    state: MutableMapping[str, Any],
    store: LedgerStore,
    ticker: str,
    forecast: ForecastResult,
    action: str,
    fee_bps: int,
    flat_band_1d: float,
    now: pd.Timestamp | None = None,
) -> None:
    """Button callback: save one decision and leave a one-shot flash message."""
    stamp = (now or pd.Timestamp.now(tz="Asia/Seoul")).isoformat()
    note = str(state.get(NOTE_KEY, "")).strip()
    entry = make_entry(ticker, forecast, action, note, fee_bps, flat_band_1d, stamp)
    try:
        store.append(entry)
    except DuplicateEntryError:
        state[FLASH_KEY] = ("warning", f"이미 기록했습니다 ({entry.id}). 덮어쓰지 않습니다.")
        return
    except OSError:
        state[FLASH_KEY] = ("warning", _SAVE_FAILED)
        return
    state[NOTE_KEY] = ""
    word = ACTION_KO[action]
    state[FLASH_KEY] = (
        "success",
        f"{ticker} {entry.as_of} 종가 기준 '{word}'{object_particle(word)} 기록했습니다. "
        "결과는 1일·5일·20일 뒤 실제 종가로 채점됩니다.",
    )


def pop_flash(state: MutableMapping[str, Any], key: str = FLASH_KEY) -> tuple[str, str] | None:
    return state.pop(key, None)


def delete_entry(state: MutableMapping[str, Any], store: LedgerStore) -> None:
    """Button callback: delete the selected entry, reset the confirm checkbox."""
    entry_id = state.pop(DELETE_ID_KEY, None)
    state[DELETE_OK_KEY] = False
    try:
        removed = bool(entry_id) and store.delete(entry_id)
    except OSError:
        state[DELETE_FLASH_KEY] = ("warning", "기록을 삭제하지 못했습니다. 파일 잠금을 확인하세요.")
        return
    state[DELETE_FLASH_KEY] = (
        ("success", f"{entry_id} 기록을 삭제했습니다.")
        if removed
        else ("warning", "삭제할 기록을 찾지 못했습니다. 이미 지워졌을 수 있습니다.")
    )
