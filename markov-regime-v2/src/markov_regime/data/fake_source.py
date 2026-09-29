"""FakePriceSource: deterministic, offline PriceSource selected by the
``MARKOV_PRICE_SOURCE=fake`` environment variable (``ui/cache.py``).

This is a real, importable production code path -- not a pytest test double
(see ``tests/conftest.py``'s own ``FakePriceSource`` for that, which is
fixture-backed and only serves a couple of named symbols). This one generates
a seeded synthetic price series for *any* symbol, so
``streamlit.testing.v1.AppTest`` can drive every tab -- including the
SCREENER's arbitrary universe input -- fully offline (docs/task_list.md T10).

Pure numpy/pandas: no streamlit/yfinance imports.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

_TRADING_DAYS_PER_YEAR = 252
_START_PRICE = 100.0
_DRIFT = 0.0003
_VOLATILITY = 0.01
_HIGH_LOW_SPREAD_PCT = 0.004


def _seed_for_symbol(symbol: str) -> int:
    """A small, stable, deterministic per-symbol seed (crc32 of the symbol
    name) -- not cryptographic, just a cheap way to make each symbol's
    synthetic series distinct and reproducible run-to-run."""
    return zlib.crc32(symbol.encode("utf-8"))


def _synthetic_close(symbol: str, n_days: int) -> pd.Series:
    rng = np.random.default_rng(_seed_for_symbol(symbol))
    end = pd.Timestamp.today().normalize()
    dates = pd.bdate_range(end=end, periods=n_days)
    shocks = rng.normal(loc=_DRIFT, scale=_VOLATILITY, size=n_days)
    log_prices = np.log(_START_PRICE) + np.cumsum(shocks)
    return pd.Series(np.exp(log_prices), index=dates, name="Close")


@dataclass(frozen=True)
class FakePriceSource:
    """Implements ``domain.source.PriceSource`` with seeded synthetic GBM
    data -- no network access, deterministic per symbol."""

    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame:
        symbol = str(symbol).strip()
        if not symbol:
            return pd.DataFrame()

        n_days = max(int(years) * _TRADING_DAYS_PER_YEAR, _TRADING_DAYS_PER_YEAR)
        close = _synthetic_close(symbol, n_days)
        return pd.DataFrame(
            {
                "Open": close.shift(1).bfill(),
                "High": close * (1 + _HIGH_LOW_SPREAD_PCT),
                "Low": close * (1 - _HIGH_LOW_SPREAD_PCT),
                "Close": close,
                "Volume": 1_000_000,
            },
            index=close.index,
        )
