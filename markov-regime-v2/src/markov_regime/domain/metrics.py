"""Backtest summary metrics: unified Sharpe/CAGR annualization.

Ported from v1 ``trading-dashboard/portfolio.py`` (``compute_metrics``) and
``app.py`` (buy & hold CAGR in ``compare_variants``), with defect fixes:

- MLE-2: v1's single ``sharpe`` field was computed from the fee-blind
  ``frame["strategy_return"]`` column while every other metric used the
  fee-adjusted equity curve -- risk-adjusted and realized performance could
  disagree wildly. v2 exposes both, clearly labeled: ``sharpe_net`` (fee-
  adjusted daily equity returns -- the one that should drive decisions) and
  ``sharpe_gross`` (fee-blind signal-only returns, kept for comparison).
- MLE-6 / PY-011: annualization uses ``periods_per_year``, inferred from the
  actual bar cadence (365 if the index contains any weekend date -- crypto's
  calendar -- else 252) instead of a hardcoded ``sqrt(252)``.
- MLE-7 / PY-011: one shared ``_cagr`` helper (calendar-day basis,
  ``days / 365.25``) is used for both the strategy's CAGR
  (:func:`compute_metrics`) and buy & hold's CAGR (:func:`buy_hold_metrics`),
  instead of two different "years" definitions (calendar days vs.
  bar-count/252) that made the two numbers incomparable side by side.
- MLE-5 / PY-003: ``total_fees`` is the real ledger fee sum.

Pure numpy/pandas: no streamlit/plotly/yfinance imports.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from markov_regime.domain.constants import (
    CRYPTO_DAYS_PER_YEAR,
    DAYS_PER_YEAR_CALENDAR,
    TRADING_DAYS_PER_YEAR,
)
from markov_regime.domain.types import Metrics

_WEEKEND_ISO_WEEKDAY_THRESHOLD = 5  # ISO weekday: 0=Mon .. 5=Sat, 6=Sun


def infer_periods_per_year(index: pd.Index) -> int:
    """365 if ``index`` contains any weekend date (crypto-style calendar
    trading), else 252 (equity/ETF trading-day calendar). MLE-6 fix."""
    if len(index) == 0:
        return TRADING_DAYS_PER_YEAR
    weekday = pd.DatetimeIndex(index).weekday
    has_weekend_bar = bool(np.any(weekday >= _WEEKEND_ISO_WEEKDAY_THRESHOLD))
    return CRYPTO_DAYS_PER_YEAR if has_weekend_bar else TRADING_DAYS_PER_YEAR


def _sharpe(returns: pd.Series, periods_per_year: int) -> float:
    clean = returns.dropna()
    if len(clean) < 2 or clean.std(ddof=1) == 0:
        return float("nan")
    return float(clean.mean() / clean.std(ddof=1) * np.sqrt(periods_per_year))


def _cagr(start_value: float, end_value: float, start_date, end_date) -> float:
    """Shared calendar-day CAGR basis for both strategy and buy & hold
    (MLE-7): ``(end_date - start_date).days / 365.25`` years."""
    years = (pd.Timestamp(end_date) - pd.Timestamp(start_date)).days / DAYS_PER_YEAR_CALENDAR
    if years <= 0 or start_value <= 0:
        return float("nan")
    return (end_value / start_value) ** (1 / years) - 1


def _trade_stats(
    closed_trades: list[dict], ledger: pd.DataFrame
) -> tuple[int, float, float, float]:
    """(n_round_trips, win_rate, avg_trade_pnl, total_fees). MLE-5/PY-003:
    `total_fees` sums the ledger's own `fee` column, not closed-trade PnL."""
    n_rounds = len(closed_trades)
    wins = sum(1 for t in closed_trades if t["pnl"] > 0)
    win_rate = wins / n_rounds if n_rounds else float("nan")
    avg_pnl = float(np.mean([t["pnl"] for t in closed_trades])) if n_rounds else float("nan")
    total_fees = float(ledger["fee"].sum()) if not ledger.empty else 0.0
    return n_rounds, win_rate, avg_pnl, total_fees


def compute_metrics(
    daily: pd.DataFrame,
    ledger: pd.DataFrame,
    closed_trades: list[dict],
    frame: pd.DataFrame,
    initial_cash: float,
) -> Metrics:
    if daily.empty:
        return empty_metrics()

    eq = daily["equity"].to_numpy()
    final_eq = float(eq[-1])
    total_return = final_eq / initial_cash - 1

    dates = pd.DatetimeIndex(pd.to_datetime(daily["date"]))
    start_date, end_date = dates[0], dates[-1]
    years = (end_date - start_date).days / DAYS_PER_YEAR_CALENDAR
    cagr = _cagr(initial_cash, final_eq, start_date, end_date)

    first_price = float(frame["price"].iloc[0])
    last_price = float(frame["price"].iloc[-1])
    buy_hold_return = last_price / first_price - 1

    periods_per_year = infer_periods_per_year(dates)
    sharpe_net = _sharpe(daily["equity"].pct_change(), periods_per_year)
    sharpe_gross = _sharpe(frame["strategy_return"], periods_per_year)

    eq_series = pd.Series(eq)
    running_max = eq_series.cummax()
    mdd = float(((eq_series - running_max) / running_max).min())

    n_rounds, win_rate, avg_pnl, total_fees = _trade_stats(closed_trades, ledger)

    return Metrics(
        initial_cash=initial_cash,
        final_equity=round(final_eq, 2),
        total_return_pct=round(total_return * 100, 2),
        buy_hold_return_pct=round(buy_hold_return * 100, 2),
        cagr_pct=round(cagr * 100, 2) if np.isfinite(cagr) else float("nan"),
        sharpe_net=round(sharpe_net, 3) if np.isfinite(sharpe_net) else float("nan"),
        sharpe_gross=round(sharpe_gross, 3) if np.isfinite(sharpe_gross) else float("nan"),
        mdd_pct=round(mdd * 100, 2),
        n_round_trips=n_rounds,
        win_rate_pct=round(win_rate * 100, 1) if np.isfinite(win_rate) else float("nan"),
        avg_trade_pnl=round(avg_pnl, 2) if np.isfinite(avg_pnl) else float("nan"),
        total_fees=round(total_fees, 2),
        years=round(years, 1),
        periods_per_year=periods_per_year,
    )


def buy_hold_metrics(close: pd.Series, initial_cash: float) -> dict[str, float]:
    """Buy & Hold benchmark metrics using the same calendar-day CAGR basis
    as :func:`compute_metrics` (MLE-7): both call the shared ``_cagr``
    helper, so the two numbers are directly comparable side by side."""
    if close.empty:
        return {"final_equity": initial_cash, "total_return_pct": 0.0, "cagr_pct": float("nan")}

    first_price = float(close.iloc[0])
    last_price = float(close.iloc[-1])
    final_equity = initial_cash * (last_price / first_price)
    total_return = last_price / first_price - 1
    cagr = _cagr(first_price, last_price, close.index[0], close.index[-1])

    return {
        "final_equity": round(final_equity, 2),
        "total_return_pct": round(total_return * 100, 2),
        "cagr_pct": round(cagr * 100, 2) if np.isfinite(cagr) else float("nan"),
    }


def empty_metrics() -> Metrics:
    return Metrics(
        initial_cash=float("nan"),
        final_equity=float("nan"),
        total_return_pct=float("nan"),
        buy_hold_return_pct=float("nan"),
        cagr_pct=float("nan"),
        sharpe_net=float("nan"),
        sharpe_gross=float("nan"),
        mdd_pct=float("nan"),
        n_round_trips=0,
        win_rate_pct=float("nan"),
        avg_trade_pnl=float("nan"),
        total_fees=0.0,
        years=0.0,
        periods_per_year=TRADING_DAYS_PER_YEAR,
    )
