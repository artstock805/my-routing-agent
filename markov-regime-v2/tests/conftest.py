"""Shared pytest fixtures: FakePriceSource + synthetic GBM/step price series.

These fixtures are offline and deterministic (seeded), per rules/common/testing.md
(no network access in unit tests) and rules/common/coding-style.md (immutability:
FakePriceSource returns copies, never the stored frame itself).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixtures.synthetic import make_gbm_close, make_ohlc_frame, make_step_close  # noqa: E402


class FakePriceSource:
    """Offline, deterministic stand-in for ``data.YFinanceSource``.

    Implements the ``PriceSource`` protocol duck type: ``fetch_ohlc(symbol,
    years) -> pd.DataFrame``. Unknown symbols return an empty DataFrame,
    mirroring the "empty frame = failure" convention used across v1 and v2.
    """

    def __init__(self, frames: dict[str, pd.DataFrame] | None = None) -> None:
        self._frames = dict(frames or {})

    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame:
        del years  # unused: the fake source ignores the lookback window
        frame = self._frames.get(symbol)
        return frame.copy() if frame is not None else pd.DataFrame()


@pytest.fixture
def gbm_close() -> pd.Series:
    """Seeded GBM close-price series (300 business days)."""
    return make_gbm_close()


@pytest.fixture
def step_close() -> pd.Series:
    """Deterministic step close-price series with clear Bull/Bear/Sideways runs."""
    return make_step_close()


@pytest.fixture
def gbm_ohlc(gbm_close: pd.Series) -> pd.DataFrame:
    return make_ohlc_frame(gbm_close)


@pytest.fixture
def fake_price_source(gbm_ohlc: pd.DataFrame) -> FakePriceSource:
    return FakePriceSource({"FAKE": gbm_ohlc})


@pytest.fixture
def step_price_source(step_close: pd.Series) -> FakePriceSource:
    """Offline PriceSource serving the clear-trend step fixture under
    symbol "STEP" (used where a screen/analysis needs to reliably pass)."""
    return FakePriceSource({"STEP": make_ohlc_frame(step_close)})
