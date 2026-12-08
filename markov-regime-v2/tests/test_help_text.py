"""ui/help_text.py: the click-to-open explanations shown next to every
MODEL SETTINGS sidebar control (one ⓘ popover per setting + a guide)."""

from __future__ import annotations

import pytest

from markov_regime.ui.help_text import GUIDE, SETTING_HELP, SETTING_KEYS

_EXPECTED_KEYS = (
    "years", "window", "threshold", "min_train", "initial_cash",
    "fee_bps", "n_step", "flat_band", "pos_mode", "min_signal", "show_hmm",
)


def test_every_sidebar_setting_has_help_in_sidebar_order() -> None:
    assert SETTING_KEYS == _EXPECTED_KEYS


@pytest.mark.parametrize("key", _EXPECTED_KEYS)
def test_help_entry_has_title_and_body(key: str) -> None:
    entry = SETTING_HELP[key]
    assert entry.title.strip()
    assert len(entry.body.strip()) > 40


def test_help_entries_are_immutable() -> None:
    with pytest.raises(AttributeError):
        SETTING_HELP["years"].title = "changed"  # type: ignore[misc]


def test_guide_mentions_run_button() -> None:
    assert "RUN" in GUIDE
