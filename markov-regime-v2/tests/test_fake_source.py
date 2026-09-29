"""data/fake_source.py: deterministic offline PriceSource used by
MARKOV_PRICE_SOURCE=fake (docs/task_list.md T10) so streamlit.testing.v1.AppTest
can render every tab without network access."""

from __future__ import annotations

import pandas as pd

from markov_regime.data.fake_source import FakePriceSource


def test_fetch_ohlc_returns_flat_ohlcv_columns() -> None:
    source = FakePriceSource()
    df = source.fetch_ohlc("SPY", years=5)
    assert list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert not df.empty


def test_fetch_ohlc_is_deterministic_for_same_symbol() -> None:
    source = FakePriceSource()
    a = source.fetch_ohlc("NVDA", years=3)
    b = source.fetch_ohlc("NVDA", years=3)
    pd.testing.assert_frame_equal(a, b)


def test_fetch_ohlc_differs_across_symbols() -> None:
    source = FakePriceSource()
    a = source.fetch_ohlc("AAA", years=3)
    b = source.fetch_ohlc("BBB", years=3)
    assert not a["Close"].equals(b["Close"])


def test_fetch_ohlc_scales_length_with_years() -> None:
    source = FakePriceSource()
    short = source.fetch_ohlc("SPY", years=1)
    long_ = source.fetch_ohlc("SPY", years=10)
    assert len(long_) > len(short)


def test_fetch_ohlc_rejects_empty_symbol() -> None:
    source = FakePriceSource()
    df = source.fetch_ohlc("   ", years=5)
    assert df.empty
