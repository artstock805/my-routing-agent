"""RED-first unit tests for domain.portfolio (T4): immutable fold simulation
with the double-fee (MLE-1), trade-pnl-vs-ledger (MLE-9), and total_fees
(MLE-5/PY-003) defects fixed, plus a purity check for the step function
(PY-004: no `nonlocal`-mutated closure state)."""

from __future__ import annotations

import dataclasses

import pandas as pd
import pytest

from markov_regime.domain import portfolio
from markov_regime.domain.config import PortfolioConfig


def _frame(rows: list[dict]) -> pd.DataFrame:
    """Minimal walk-forward-shaped frame: date/price/position/strategy_return."""
    base = pd.bdate_range("2021-01-01", periods=len(rows))
    out = []
    for date, row in zip(base, rows, strict=True):
        out.append(
            {
                "date": date,
                "price": row["price"],
                "position": row["position"],
                "strategy_return": row.get("strategy_return", 0.0),
            }
        )
    return pd.DataFrame(out)


def test_long_short_open_close_symmetric_fee_loss() -> None:
    """MLE-1: opening then immediately closing a LONG and a SHORT position at
    the same price, same notional, same fee_bps must lose exactly the same
    dollar amount (one fee's worth) -- not double for the short side."""
    cfg = PortfolioConfig(initial_cash=10_000.0, fee_bps=10)
    long_frame = _frame([{"price": 100.0, "position": 1}, {"price": 100.0, "position": 0}])
    short_frame = _frame([{"price": 100.0, "position": -1}, {"price": 100.0, "position": 0}])

    long_result = portfolio.simulate(long_frame, cfg)
    short_result = portfolio.simulate(short_frame, cfg)

    long_final = long_result.daily["equity"].iloc[-1]
    short_final = short_result.daily["equity"].iloc[-1]

    assert long_final == pytest.approx(short_final, abs=1e-6)
    assert long_final < cfg.initial_cash  # one fee's worth of loss did occur


def test_total_fees_equals_ledger_fee_sum() -> None:
    """MLE-5 / PY-003: `total_fees` must equal the sum of the ledger's own
    `fee` column, not the sum of closed-trade PnL (v1's dead `if False`
    branch bug)."""
    cfg = PortfolioConfig(initial_cash=10_000.0, fee_bps=25)
    frame = _frame(
        [
            {"price": 100.0, "position": 1},
            {"price": 105.0, "position": -1},
            {"price": 95.0, "position": 1},
            {"price": 110.0, "position": 0},
        ]
    )

    result = portfolio.simulate(frame, cfg)

    # metrics.total_fees is rounded to 2dp; the ledger's own `fee` column
    # entries are individually rounded to 4dp, so compare at 2dp precision.
    assert result.metrics.total_fees == pytest.approx(result.ledger["fee"].sum(), abs=0.01)
    assert result.metrics.total_fees > 0.0


def test_trade_pnl_matches_ledger_cash() -> None:
    """MLE-9: a closed trade's recorded PnL must equal the actual realized
    change in cash from opening to closing (derived from the same ledger
    values), not a separately re-derived formula that can disagree with the
    real cash account once fees interact with rounding.

    F1: this must actually pin the pnl *formula*, not just structural facts
    that hold trivially for any close. We compare `result.metrics.
    avg_trade_pnl` (the aggregated value derived from `_close_position`'s
    `pnl = cash - entry.equity_at_open`) against `close_row['cash'] -
    (open_row['equity'] + open_row['fee'])` -- `open_row['equity']` is the
    *post-fee* account equity recorded right after opening, so adding back
    the open-side fee reconstructs `entry.equity_at_open` (the *pre-fee*
    equity at the moment of opening) entirely from values a reader can see
    on the ledger. This assertion would fail if `_close_position` reverted
    to v1's separately re-derived formula (`entry.qty * (price -
    entry.price) - fees`)."""
    cfg = PortfolioConfig(initial_cash=10_000.0, fee_bps=15)
    frame = _frame(
        [
            {"price": 100.0, "position": -1},
            {"price": 90.0, "position": 0},
        ]
    )

    result = portfolio.simulate(frame, cfg)

    assert len(result.ledger) == 2
    open_row = result.ledger.iloc[0]
    close_row = result.ledger.iloc[1]
    # The realized trade pnl is exactly the cash delta over the round trip,
    # since qty returns to zero on close (equity == cash at that point).
    assert close_row["equity"] == pytest.approx(close_row["cash"])
    assert close_row["cash"] != open_row["cash"]

    open_equity_at_entry = open_row["equity"] + open_row["fee"]
    expected_pnl = close_row["cash"] - open_equity_at_entry
    assert result.metrics.n_round_trips == 1
    assert result.metrics.avg_trade_pnl == pytest.approx(expected_pnl, abs=0.02)


def test_step_is_pure() -> None:
    """PY-004: the per-row step function must not mutate its input state and
    must be a frozen dataclass -- calling it twice with the same inputs
    yields equal (but distinct) new states, and the original state argument
    is left untouched."""
    state = portfolio.SimState(cash=10_000.0, qty=0.0, side=0, open_trade=None)
    assert dataclasses.is_dataclass(state) and state.__dataclass_params__.frozen

    date = pd.Timestamp("2021-01-04")
    new_state_1, ledger_1, closed_1 = portfolio.step(
        state, price=100.0, date=date, target=1, fee_rate=0.001
    )
    new_state_2, ledger_2, closed_2 = portfolio.step(
        state, price=100.0, date=date, target=1, fee_rate=0.001
    )

    # original state object is unchanged (frozen + no nonlocal mutation)
    assert state.cash == 10_000.0
    assert state.qty == 0.0
    assert state.side == 0
    # repeated calls with identical inputs are referentially independent but
    # value-equal
    assert new_state_1 == new_state_2
    assert new_state_1 is not state


def test_simulate_empty_frame_returns_empty_result() -> None:
    result = portfolio.simulate(pd.DataFrame(), PortfolioConfig())

    assert result.daily.empty
    assert result.ledger.empty
    assert result.metrics.n_round_trips == 0


def test_flat_frame_produces_no_trades_and_no_fees() -> None:
    cfg = PortfolioConfig(initial_cash=10_000.0, fee_bps=10)
    frame = _frame([{"price": 100.0, "position": 0}, {"price": 101.0, "position": 0}])

    result = portfolio.simulate(frame, cfg)

    assert result.ledger.empty
    assert result.metrics.total_fees == 0.0
    assert result.daily["equity"].iloc[-1] == pytest.approx(cfg.initial_cash)
