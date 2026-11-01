"""LEDGER tab pure helpers: summary tiles, recent-decision strip, entries table."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pytest

pytest.importorskip("streamlit")

from markov_regime.domain import ledger  # noqa: E402
from markov_regime.ui import theme  # noqa: E402
from markov_regime.ui.tabs import ledger as tab  # noqa: E402
from test_ledger import _close, _entry  # noqa: E402  (tests dir is on sys.path via conftest)

TODAY = pd.Timestamp("2026-03-02")


def _settled(action: str, later_close: float, as_of: str):
    entry = _entry(action, as_of=as_of)
    close = _close([100, later_close], start=as_of)
    return entry, ledger.settle(entry, close, TODAY)


def _book():
    a, ra = _settled("buy", 101, "2026-01-02")  # hit
    b, rb = _settled("buy", 99, "2026-01-05")  # miss (DOWN)
    c, rc = _settled("hold", 100.1, "2026-01-06")  # hold
    d = _entry("buy", as_of="2026-02-27")  # pending
    rd = ledger.settle(d, _close([100], start="2026-02-27"), TODAY)
    entries = [a, b, c, d]
    return entries, {a.id: ra, b.id: rb, c.id: rc, d.id: rd}


def test_strip_has_one_square_per_entry_in_time_order_with_status_colors() -> None:
    entries, results = _book()

    html = tab.strip_html(entries, results, horizon=1)

    colors = [c for c in (theme.GREEN, theme.RED, tab.HOLD_GREY, theme.YELLOW) if c in html]
    assert html.count("<i ") == 4
    assert len(colors) == 4
    order = [html.index(c) for c in (theme.GREEN, theme.RED, tab.HOLD_GREY, theme.YELLOW)]
    assert order == sorted(order)


def test_strip_shows_only_most_recent_30() -> None:
    entries = [_entry("buy", as_of=f"2026-01-{d:02d}") for d in range(1, 32)] + [
        _entry("buy", as_of="2026-02-02")
    ]

    html = tab.strip_html(entries, {}, horizon=1)

    assert html.count("<i ") == 30


def test_strip_unsettled_without_result_counts_as_pending() -> None:
    html = tab.strip_html([_entry("buy")], {}, horizon=1)

    assert theme.YELLOW in html


def test_tiles_show_six_labels_and_formatted_numbers() -> None:
    entries, results = _book()
    summary = ledger.summarize(entries, results, 1)

    html = tab.tiles_html(len(entries), summary)

    for label in ("기록", "정산", "내 적중률", "내 누적 손익", "수수료 합계", "예보 따라하기"):
        assert label in html
    assert "4건" in html and "3건" in html
    assert "그냥 보유" in html
    assert "%" in html


def test_tiles_on_empty_summary_use_dashes_not_nan() -> None:
    html = tab.tiles_html(0, ledger.summarize([], {}, 1))

    assert "nan" not in html.lower()
    assert "—" in html


def test_entries_table_is_newest_first_with_korean_columns_and_status() -> None:
    entries, results = _book()

    df = tab.entries_table(entries, results, horizon=1)

    assert list(df.columns) == [
        "날짜", "종목", "내 판단", "예보 판단", "당시 오름/내림 확률", "상태", "수익률", "메모",
    ]
    assert list(df["날짜"]) == ["2026-02-27", "2026-01-06", "2026-01-05", "2026-01-02"]
    assert list(df["상태"]) == ["대기", "정산", "정산", "정산"]
    assert list(df["내 판단"]) == ["매수", "관망", "매수", "매수"]
    assert df.iloc[3]["수익률"] == "+1.00%"
    assert df.iloc[0]["수익률"] == "—"
    assert df.iloc[0]["당시 오름/내림 확률"] == "50.0% / 20.0%"
    assert df.iloc[0]["예보 판단"] == "매수"


def test_entries_table_no_data_label() -> None:
    entry = _entry("buy", as_of="2025-01-02")
    results = {entry.id: ledger.settle(entry, _close([100], start="2025-01-02"), TODAY)}

    df = tab.entries_table([entry], results, horizon=1)

    assert df.iloc[0]["상태"] == "데이터 없음"


def test_entries_table_empty_has_columns() -> None:
    df = tab.entries_table([], {}, horizon=1)

    assert df.empty and "날짜" in df.columns


def test_tiles_show_dashes_for_pnl_when_nothing_settled() -> None:
    entry = _entry("buy")  # recorded but pending
    results = {entry.id: ledger.settle(entry, _close([100], start=entry.as_of), TODAY)}

    html = tab.tiles_html(1, ledger.summarize([entry], results, 1))

    assert "+0.0%" not in html and "0.0%" not in html.replace("—", "")
    assert html.count("—") >= 4  # 적중률, 내 손익, 따라하기 손익, 그냥 보유(+수수료)


def test_load_closes_returns_datetime_indexed_series_for_empty_fetch() -> None:
    @dataclass(frozen=True)
    class EmptySource:
        def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame:
            return pd.DataFrame()

    closes = tab._load_closes([_entry("buy")], EmptySource(), years=1)

    assert isinstance(closes["SPY"].index, pd.DatetimeIndex) and closes["SPY"].empty
