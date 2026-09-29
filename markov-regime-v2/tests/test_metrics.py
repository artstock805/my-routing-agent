"""RED-first unit tests for domain.metrics (T5): unified Sharpe/CAGR
annualization (MLE-2, MLE-6, MLE-7, PY-011)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain import metrics
from markov_regime.domain.constants import CRYPTO_DAYS_PER_YEAR, TRADING_DAYS_PER_YEAR


def _daily(dates: pd.DatetimeIndex, equity: list[float]) -> pd.DataFrame:
    return pd.DataFrame({"date": dates, "equity": equity})


def test_crypto_annualization_365() -> None:
    """MLE-6: an index containing weekend bars (crypto-style 365-day
    calendar) must use 365 for annualization, not a hardcoded sqrt(252)."""
    dates_crypto = pd.date_range("2021-01-01", periods=10, freq="D")  # includes weekends
    dates_equity = pd.bdate_range("2021-01-01", periods=10)  # business days only

    assert metrics.infer_periods_per_year(dates_crypto) == CRYPTO_DAYS_PER_YEAR
    assert metrics.infer_periods_per_year(dates_equity) == TRADING_DAYS_PER_YEAR


def test_sharpe_uses_net_equity_returns() -> None:
    """MLE-2: `sharpe_net` must be derived from the fee-adjusted equity
    curve's daily returns, not the fee-blind `strategy_return` column --
    these differ whenever fees are non-zero, and v1 conflated them under one
    unlabeled `sharpe` field."""
    dates = pd.bdate_range("2021-01-01", periods=6)
    # Equity curve that steadily loses money to fees (net returns negative),
    # while the fee-blind signal return is flat-positive (gross returns
    # positive) -- the two Sharpe values must therefore differ in sign.
    daily = _daily(dates, [10_000.0, 9_900.0, 9_800.0, 9_700.0, 9_600.0, 9_500.0])
    frame = pd.DataFrame(
        {
            "price": [100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
            "strategy_return": [np.nan, 0.012, 0.009, 0.011, 0.010, 0.013],
        }
    )
    ledger = pd.DataFrame()
    closed_trades: list[dict] = []

    result = metrics.compute_metrics(daily, ledger, closed_trades, frame, initial_cash=10_000.0)

    assert result.sharpe_net < 0
    assert result.sharpe_gross > 0
    assert result.sharpe_net != result.sharpe_gross


def test_buy_hold_and_strategy_cagr_same_calendar_basis() -> None:
    """MLE-7 / PY-011: buy_hold_metrics' CAGR must use the same calendar-day
    basis (days/365.25) as compute_metrics' strategy CAGR -- not a
    bar-count/252 approximation. For an identical price path used both as
    the strategy's own equity curve and as the buy&hold benchmark, the two
    CAGR values must match exactly."""
    dates = pd.bdate_range("2021-01-01", periods=300)  # ~1.19 calendar years of bdates
    close = pd.Series(100.0 * 1.5 ** (np.arange(300) / 299), index=dates)

    daily = _daily(dates, close.tolist())
    frame = pd.DataFrame({"price": close.values, "strategy_return": [np.nan] * 300})

    strategy_metrics = metrics.compute_metrics(
        daily, pd.DataFrame(), [], frame, initial_cash=close.iloc[0]
    )
    bh = metrics.buy_hold_metrics(close, initial_cash=close.iloc[0])

    assert bh["cagr_pct"] == pytest.approx(strategy_metrics.cagr_pct, abs=1e-6)


def test_total_fees_zero_when_ledger_empty() -> None:
    daily = _daily(pd.bdate_range("2021-01-01", periods=3), [10_000.0, 10_000.0, 10_000.0])
    frame = pd.DataFrame({"price": [100.0, 100.0, 100.0], "strategy_return": [np.nan, 0.0, 0.0]})

    result = metrics.compute_metrics(daily, pd.DataFrame(), [], frame, initial_cash=10_000.0)

    assert result.total_fees == 0.0


def test_empty_daily_returns_empty_metrics() -> None:
    result = metrics.compute_metrics(
        pd.DataFrame(), pd.DataFrame(), [], pd.DataFrame(), initial_cash=10_000.0
    )

    assert result.n_round_trips == 0
    assert np.isnan(result.sharpe_net)
    assert np.isnan(result.sharpe_gross)


def test_infer_periods_per_year_empty_index_defaults_to_trading_days() -> None:
    assert metrics.infer_periods_per_year(pd.DatetimeIndex([])) == TRADING_DAYS_PER_YEAR


def test_buy_hold_metrics_empty_close_returns_nan_cagr() -> None:
    result = metrics.buy_hold_metrics(pd.Series([], dtype=float), initial_cash=10_000.0)

    assert result["final_equity"] == 10_000.0
    assert np.isnan(result["cagr_pct"])


def test_trade_stats_win_rate_and_avg_pnl_match_hand_computed_values() -> None:
    """F1: no test anywhere in the T4/T5 slice checked `_trade_stats`' win
    rate / avg pnl arithmetic against a known-correct value (C6/C7 in
    tests/characterization/test_v1_portfolio.py deliberately exclude
    `avg_trade_pnl`/`win_rate_pct` from their comparison list). Pin both
    against a hand-computed value from a fixed set of closed trades: 2 wins
    (+100, +50) out of 3 trades (1 loss, -30) -> win_rate = 2/3 ~= 66.7%,
    avg_pnl = (100 + 50 - 30) / 3 = 40.0."""
    closed_trades = [
        {"pnl": 100.0},
        {"pnl": -30.0},
        {"pnl": 50.0},
    ]
    daily = _daily(pd.bdate_range("2021-01-01", periods=3), [10_000.0, 10_050.0, 10_120.0])
    frame = pd.DataFrame(
        {"price": [100.0, 101.0, 102.0], "strategy_return": [np.nan, 0.01, 0.01]}
    )
    ledger = pd.DataFrame({"fee": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0]})

    result = metrics.compute_metrics(daily, ledger, closed_trades, frame, initial_cash=10_000.0)

    assert result.n_round_trips == 3
    assert result.win_rate_pct == pytest.approx(200.0 / 3.0, abs=0.05)
    assert result.avg_trade_pnl == pytest.approx(40.0, abs=0.005)


def test_cagr_same_day_start_end_is_nan_not_zero_division() -> None:
    same_day = pd.Timestamp("2021-01-01")
    dates = pd.DatetimeIndex([same_day, same_day])
    daily = _daily(dates, [10_000.0, 10_000.0])
    frame = pd.DataFrame({"price": [100.0, 100.0], "strategy_return": [np.nan, 0.0]})

    result = metrics.compute_metrics(daily, pd.DataFrame(), [], frame, initial_cash=10_000.0)

    assert np.isnan(result.cagr_pct)
