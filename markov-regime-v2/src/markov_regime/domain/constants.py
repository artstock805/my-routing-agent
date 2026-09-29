"""Shared numeric constants for the domain layer.

Resolves PY-011: v1 duplicated the trading-days-per-year magic number
(``np.sqrt(252)``) across ``portfolio.py`` and ``app.py`` with no shared
name, and hardcoded it regardless of the traded asset's actual calendar.
"""

from __future__ import annotations

#: Equity/ETF markets trade roughly this many days per calendar year.
TRADING_DAYS_PER_YEAR = 252

#: Crypto pairs (e.g. BTC-USD) trade every calendar day, including weekends.
CRYPTO_DAYS_PER_YEAR = 365

#: Calendar-day basis for CAGR annualization, used uniformly for both the
#: strategy's and buy & hold's CAGR (MLE-7): (end_date - start_date).days / this.
DAYS_PER_YEAR_CALENDAR = 365.25
