"""YFinanceSource: the sole OHLC data-fetch path.

Resolves (docs/audit_v1.md):
- PY-002: v1 duplicated this fetch-and-retry-and-flatten logic between
  ``app.py``'s ``fetch_ohlc`` and ``screen.py``'s ``fetch_close``. v2 has one
  path; ``domain.screener`` and the future ``ui.cache`` adapter both call
  this same ``YFinanceSource.fetch_ohlc``.
- SEC-005: every ``yf.download`` call passes an explicit ``timeout`` instead
  of risking an indefinite hang if Yahoo Finance is slow/unresponsive.

Flattens the per-ticker ``MultiIndex`` columns yfinance returns for a single
symbol, so callers always see a flat Open/High/Low/Close/Volume frame.

This module is the only place in the codebase allowed to import yfinance
from the ``data``/``domain`` layers (``domain/`` is enforced streamlit/
plotly/yfinance-free by ``tests/test_architecture.py``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 10
_DEFAULT_MAX_ATTEMPTS = 2
_DATE_FORMAT = "%Y-%m-%d"


def _flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Collapse yfinance's per-ticker ``MultiIndex`` columns to a flat Index."""
    if isinstance(df.columns, pd.MultiIndex):
        return df.set_axis(df.columns.get_level_values(0), axis="columns")
    return df


@dataclass(frozen=True)
class YFinanceSource:
    """Implements ``data.source.PriceSource`` against yfinance.

    Frozen/immutable per rules/common/coding-style.md; ``timeout``/
    ``max_attempts`` are configuration, not mutable state.
    """

    timeout: int = _DEFAULT_TIMEOUT_SECONDS
    max_attempts: int = _DEFAULT_MAX_ATTEMPTS

    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame:
        """Fetch ``years`` of daily OHLCV history for ``symbol``.

        Returns an empty ``DataFrame`` on failure (bad ticker, no data, or a
        network error surviving ``max_attempts`` retries) -- never raises,
        never returns ``None`` (docs/architecture.md section 4: "빈 DF = 실패").
        """
        end = pd.Timestamp.today().normalize()
        start = end - pd.DateOffset(years=years)

        for attempt in range(1, self.max_attempts + 1):
            df = self._download_once(symbol, start, end)
            if df is not None and not df.empty:
                return _flatten_columns(df)
            logger.warning(
                "fetch_ohlc: empty/failed download for %s (attempt %d/%d)",
                symbol,
                attempt,
                self.max_attempts,
            )
        return pd.DataFrame()

    def _download_once(
        self, symbol: str, start: pd.Timestamp, end: pd.Timestamp
    ) -> pd.DataFrame | None:
        try:
            return yf.download(
                symbol,
                start=start.strftime(_DATE_FORMAT),
                end=end.strftime(_DATE_FORMAT),
                progress=False,
                auto_adjust=True,
                timeout=self.timeout,
            )
        except Exception:
            logger.exception("fetch_ohlc: yf.download raised for %s", symbol)
            return None
