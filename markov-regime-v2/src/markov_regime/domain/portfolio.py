"""Immutable-fold backtest simulation: apply a position sequence to an
initial cash balance and produce a daily equity curve, a trade ledger, and
summary metrics.

Ported from v1 ``trading-dashboard/portfolio.py`` with defect fixes:

- MLE-1 (PY-004 root cause aside): opening a SHORT position charged the fee
  twice -- once inside the ``proceeds`` expression (already fee-adjusted)
  and once more subtracted from ``cash``. Long opens only ever charged the
  fee once, so short and long entries were not economically symmetric. Fixed
  by charging the fee exactly once on both sides (see ``_open_position``).
- MLE-9: a closed trade's recorded PnL is now the *actual* realized change
  in cash across the round trip (``close_cash - open_equity_at_entry``),
  derived from the same ledger values the daily equity curve uses --
  instead of a separately re-derived formula that assumed a single
  entry+exit fee and could silently disagree with the real cash account.
- MLE-5 / PY-003: ``total_fees`` is the sum of the ledger's own ``fee``
  column, not v1's dead-code-masked sum of closed-trade PnL
  (``if False else sum(t["pnl"] ...)``).
- PY-004: state is threaded through an immutable ``SimState`` frozen
  dataclass via a pure ``step`` function -- no ``nonlocal``-mutated closures.
- PY-008: the unused, dead ``gross_pnl`` local is not reintroduced.

Sharpe/CAGR annualization fixes (MLE-2, MLE-6, MLE-7, PY-011) live in
``domain/metrics.py`` (T5); this module only orchestrates the fold and
delegates metric computation to ``metrics.compute_metrics``.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from markov_regime.domain import metrics as metrics_module
from markov_regime.domain.config import PortfolioConfig
from markov_regime.domain.types import SimResult

_ACTION_OPEN = "OPEN"
_ACTION_CLOSE = "CLOSE"

# F2: every row date threaded through the fold is a pandas Timestamp (either
# from `frame.itertuples()` over a datetime64 column, or a test-constructed
# `pd.Timestamp` directly) -- named here so call sites read as intent, not a
# bare `object`.
DateLike = pd.Timestamp


@dataclass(frozen=True)
class OpenTrade:
    """A currently-open position's entry facts, needed to compute realized
    PnL (MLE-9) when it is later closed."""

    date: object
    side: int
    price: float
    qty: float
    equity_at_open: float


@dataclass(frozen=True)
class SimState:
    """Immutable simulation state threaded through the fold (PY-004).

    Invariant: ``side == 0`` iff ``qty == 0`` iff ``open_trade is None`` --
    :func:`_open_position` and :func:`_close_position` always set all three
    together, so callers never observe a partially-open state.
    """

    cash: float
    qty: float
    side: int  # +1 long, -1 short, 0 flat
    open_trade: OpenTrade | None


def _equity(state: SimState, price: float) -> float:
    return state.cash + state.qty * price


def _close_position(
    state: SimState, price: float, date: DateLike, fee_rate: float
) -> tuple[SimState, dict, dict | None]:
    """Pure: close an open position at ``price``. Only ever called by
    :func:`step` when ``state.side != 0`` (which, by the ``SimState``
    invariant that side and qty are always set together, implies
    ``state.qty != 0``). Returns (new_state, ledger_row, closed_trade_or_None)."""
    notional = abs(state.qty) * price
    fee = notional * fee_rate
    if state.side > 0:
        cash = state.cash + state.qty * price - fee
    else:
        cash = state.cash - abs(state.qty) * price - fee

    new_state = SimState(cash=cash, qty=0.0, side=0, open_trade=None)
    ledger_row = _ledger_row(date, _ACTION_CLOSE, price, 0.0, 0.0, fee, cash, cash)

    entry = state.open_trade  # always set alongside qty/side, see class docstring
    closed_trade = {
        "entry_date": entry.date,
        "exit_date": date,
        "side": "LONG" if entry.side > 0 else "SHORT",
        "entry_price": entry.price,
        "exit_price": price,
        "qty": entry.qty,
        # MLE-9: realized pnl is the actual cash delta over the round trip,
        # derived from the same ledger cash values -- not a separately
        # re-derived formula.
        "pnl": cash - entry.equity_at_open,
    }
    return new_state, ledger_row, closed_trade


def _open_position(
    state: SimState, target_side: int, price: float, date: DateLike, fee_rate: float
) -> tuple[SimState, dict]:
    """Pure: open a new position (long or short) sized off all available
    equity. MLE-1 fix: short entries now charge the fee exactly once,
    symmetric with long entries."""
    equity = _equity(state, price)
    if target_side > 0:
        new_qty = equity / (price * (1 + fee_rate))
        cash = equity - new_qty * price * (1 + fee_rate)
        fee = new_qty * price * fee_rate
    else:
        new_qty = -equity / (price * (1 + fee_rate))
        proceeds = -new_qty * price * (1 - fee_rate)  # already fee-adjusted, once
        cash = equity + proceeds
        fee = -new_qty * price * fee_rate

    new_state = SimState(
        cash=cash,
        qty=new_qty,
        side=target_side,
        open_trade=OpenTrade(
            date=date, side=target_side, price=price, qty=abs(new_qty), equity_at_open=equity
        ),
    )
    notional = abs(new_qty) * price
    ledger_row = _ledger_row(
        date, _ACTION_OPEN, price, abs(new_qty), notional, fee, cash, _equity(new_state, price)
    )
    return new_state, ledger_row


def _ledger_row(
    date: DateLike,
    action: str,
    price: float,
    qty: float,
    notional: float,
    fee: float,
    cash: float,
    equity: float,
) -> dict:
    return {
        "date": date,
        "action": action,
        "price": round(price, 4),
        "qty": round(qty, 6),
        "notional": round(notional, 2),
        "fee": round(fee, 4),
        "cash": round(cash, 2),
        "equity": round(equity, 2),
    }


def step(
    state: SimState, price: float, date: DateLike, target: int, fee_rate: float
) -> tuple[SimState, list[dict], dict | None]:
    """Pure per-row transition: close a stale position (if side changed) and
    open the new one. Returns (new_state, ledger_rows_emitted, closed_trade_or_None)."""
    if target == state.side:
        return state, [], None

    ledger_rows: list[dict] = []
    closed_trade = None
    current = state
    if current.side != 0:
        current, close_row, closed_trade = _close_position(current, price, date, fee_rate)
        ledger_rows.append(close_row)
    if target != 0:
        current, open_row = _open_position(current, target, price, date, fee_rate)
        ledger_rows.append(open_row)
    return current, ledger_rows, closed_trade


def simulate(frame: pd.DataFrame, cfg: PortfolioConfig) -> SimResult:
    if frame.empty:
        return _empty_result()

    fee_rate = cfg.fee_bps / 10_000
    state = SimState(cash=cfg.initial_cash, qty=0.0, side=0, open_trade=None)
    daily_rows: list[dict] = []
    ledger_rows: list[dict] = []
    closed_trades: list[dict] = []

    for row in frame.itertuples(index=False):
        target = int(row.position)
        price = float(row.price)
        date = row.date
        state, new_ledger_rows, closed_trade = step(state, price, date, target, fee_rate)
        ledger_rows.extend(new_ledger_rows)
        if closed_trade is not None:
            closed_trades.append(closed_trade)
        daily_rows.append(
            {
                "date": date,
                "price": price,
                "target_position": target,
                "actual_position": state.side,
                "cash": round(state.cash, 2),
                "equity": round(_equity(state, price), 2),
            }
        )

    daily = pd.DataFrame(daily_rows)
    ledger = pd.DataFrame(ledger_rows) if ledger_rows else pd.DataFrame()
    metrics = metrics_module.compute_metrics(daily, ledger, closed_trades, frame, cfg.initial_cash)
    return SimResult(daily=daily, ledger=ledger, metrics=metrics)


def _empty_result() -> SimResult:
    return SimResult(
        daily=pd.DataFrame(), ledger=pd.DataFrame(), metrics=metrics_module.empty_metrics()
    )
