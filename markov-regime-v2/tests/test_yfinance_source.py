"""RED-first unit tests for data.yfinance_source (T6).

All tests mock ``yfinance.download`` -- no network access, per
rules/common/testing.md and docs/task_list.md T6 ("YFinanceSource tests must
mock yfinance (no network)").

Resolves (docs/audit_v1.md):
- PY-002: one single OHLC fetch path (v1 duplicated this between app.py's
  ``fetch_ohlc`` and screen.py's ``fetch_close``).
- SEC-005: every download call passes an explicit ``timeout`` instead of
  risking an indefinite hang.
"""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd
import pytest

from markov_regime.data.yfinance_source import YFinanceSource


def _multiindex_ohlc(symbol: str, n: int = 5) -> pd.DataFrame:
    dates = pd.bdate_range("2023-01-02", periods=n)
    columns = pd.MultiIndex.from_product(
        [["Open", "High", "Low", "Close", "Volume"], [symbol]]
    )
    data = {
        (field, symbol): (list(range(100, 100 + n)) if field != "Volume" else [1_000] * n)
        for field in ["Open", "High", "Low", "Close", "Volume"]
    }
    return pd.DataFrame(data, index=dates, columns=columns)


def test_multiindex_flatten() -> None:
    """yfinance returns per-ticker MultiIndex columns for a single symbol;
    fetch_ohlc must return a flat column Index."""
    raw = _multiindex_ohlc("AAPL")
    source = YFinanceSource()

    with patch("markov_regime.data.yfinance_source.yf.download", return_value=raw) as mocked:
        result = source.fetch_ohlc("AAPL", years=1)

    mocked.assert_called_once()
    assert not isinstance(result.columns, pd.MultiIndex)
    assert set(result.columns) == {"Open", "High", "Low", "Close", "Volume"}
    assert len(result) == 5


def test_flat_columns_pass_through_unchanged() -> None:
    """A frame that already has flat columns (not a MultiIndex -- some
    yfinance code paths return this directly) must pass through unchanged."""
    dates = pd.bdate_range("2023-01-02", periods=3)
    flat = pd.DataFrame(
        {"Open": [1.0, 2.0, 3.0], "High": [1.0, 2.0, 3.0], "Low": [1.0, 2.0, 3.0],
         "Close": [1.0, 2.0, 3.0], "Volume": [100, 100, 100]},
        index=dates,
    )
    source = YFinanceSource()

    with patch("markov_regime.data.yfinance_source.yf.download", return_value=flat):
        result = source.fetch_ohlc("AAPL", years=1)

    assert list(result.columns) == list(flat.columns)
    pd.testing.assert_frame_equal(result, flat)


def test_failure_returns_empty_df() -> None:
    """An always-empty download (bad ticker / provider outage) must return
    an empty DataFrame after retries, not raise or return None (PY-006's
    "empty frame = failure" convention)."""
    source = YFinanceSource()

    with patch(
        "markov_regime.data.yfinance_source.yf.download", return_value=pd.DataFrame()
    ) as mocked:
        result = source.fetch_ohlc("BADTICKER", years=1)

    assert result.empty
    assert mocked.call_count == source.max_attempts


def test_download_exception_returns_empty_df() -> None:
    """A raised exception (network error) must be caught, logged, and turned
    into an empty-DataFrame failure -- never propagated to the caller."""
    source = YFinanceSource()

    with patch(
        "markov_regime.data.yfinance_source.yf.download", side_effect=RuntimeError("boom")
    ) as mocked:
        result = source.fetch_ohlc("AAPL", years=1)

    assert result.empty
    assert mocked.call_count == source.max_attempts


def test_timeout_passed() -> None:
    """SEC-005: yfinance must always be called with an explicit timeout."""
    raw = _multiindex_ohlc("AAPL")
    source = YFinanceSource(timeout=10)

    with patch("markov_regime.data.yfinance_source.yf.download", return_value=raw) as mocked:
        source.fetch_ohlc("AAPL", years=1)

    _, kwargs = mocked.call_args
    assert kwargs["timeout"] == 10


def test_retries_up_to_max_attempts_then_succeeds() -> None:
    """First attempt fails (empty), second succeeds -- retry logic works and
    stops as soon as a non-empty frame comes back."""
    raw = _multiindex_ohlc("AAPL")
    source = YFinanceSource(max_attempts=2)

    with patch(
        "markov_regime.data.yfinance_source.yf.download",
        side_effect=[pd.DataFrame(), raw],
    ) as mocked:
        result = source.fetch_ohlc("AAPL", years=1)

    assert mocked.call_count == 2
    assert not result.empty


def test_fetch_ohlc_matches_price_source_protocol() -> None:
    """YFinanceSource must be usable anywhere the PriceSource Protocol is
    expected (structural typing, no explicit inheritance needed)."""
    from markov_regime.data.source import PriceSource

    source: PriceSource = YFinanceSource()
    assert hasattr(source, "fetch_ohlc")


@pytest.mark.parametrize("years", [1, 5, 20])
def test_fetch_ohlc_builds_date_window_of_requested_years(years: int) -> None:
    raw = _multiindex_ohlc("AAPL")
    source = YFinanceSource()

    with patch("markov_regime.data.yfinance_source.yf.download", return_value=raw) as mocked:
        source.fetch_ohlc("AAPL", years=years)

    _, kwargs = mocked.call_args
    start = pd.Timestamp(kwargs["start"])
    end = pd.Timestamp(kwargs["end"])
    assert (end - start).days == pytest.approx(365.25 * years, abs=2)
