"""Deterministic synthetic price generators.

Shared by pytest fixtures (``tests/conftest.py``) and the v1 fixture-generation
script (``tests/fixtures/make_v1_fixtures.py``). This module intentionally has
no pytest or v1 imports so it can be imported standalone by the generation
script via a plain ``sys.path`` insert.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def make_gbm_close(
    seed: int = 42,
    n: int = 300,
    start_price: float = 100.0,
    mu: float = 0.0003,
    sigma: float = 0.01,
    start_date: str = "2020-01-01",
) -> pd.Series:
    """Seeded geometric Brownian motion close-price series (business-day index)."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start_date, periods=n)
    shocks = rng.normal(loc=mu, scale=sigma, size=n)
    log_prices = np.log(start_price) + np.cumsum(shocks)
    return pd.Series(np.exp(log_prices), index=dates, name="close")


def make_step_close(
    n: int = 300,
    start_price: float = 100.0,
    step_len: int = 25,
    up_pct: float = 0.05,
    down_pct: float = -0.04,
    start_date: str = "2020-01-01",
) -> pd.Series:
    """Deterministic alternating up/down step series.

    Produces clear, non-degenerate Bull/Bear/Sideways regimes, useful for
    characterization fixtures where a purely random walk could occasionally
    produce a degenerate (all-Sideways) transition matrix.
    """
    dates = pd.bdate_range(start_date, periods=n)
    prices = [start_price]
    direction = 1
    for i in range(1, n):
        if i % step_len == 0:
            direction *= -1
        pct = up_pct if direction == 1 else down_pct
        prices.append(prices[-1] * (1 + pct / step_len))
    return pd.Series(prices, index=dates, name="close")


def make_ohlc_frame(close: pd.Series) -> pd.DataFrame:
    """Build a minimal OHLCV frame around a close series for PriceSource fakes."""
    return pd.DataFrame(
        {
            "Open": close.shift(1).fillna(close.iloc[0]),
            "High": close * 1.001,
            "Low": close * 0.999,
            "Close": close,
            "Volume": 1_000_000,
        },
        index=close.index,
    )
