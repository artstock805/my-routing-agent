"""Frozen result dataclasses shared across the domain layer.

See docs/architecture.md section 4 for the authoritative field list. These
are pure DTOs with no behavior; ``simulate``/``run_analysis``/etc. are
implemented in later tasks (T3-T8) and return these types.

Frozen dataclasses prevent attribute *reassignment*, but the DataFrame/ndarray
fields they hold are themselves still mutable objects by convention -- callers
must treat them as read-only and copy before mutating (see docs/architecture.md
section 6, "frozen dataclass 결과" trade-off row).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Metrics:
    """Backtest summary metrics (mirrors v1 portfolio.compute_metrics output,
    with T5 fixes applied -- see domain/metrics.py):

    - MLE-2: the single ambiguous ``sharpe`` field is split into
      ``sharpe_net`` (fee-adjusted daily equity returns; the metric that
      should drive decisions) and ``sharpe_gross`` (fee-blind signal-only
      returns; kept for comparison, clearly labeled).
    - MLE-5 / PY-003: ``total_fees`` is the real ledger fee sum, not v1's
      dead-code-masked sum of closed-trade PnL.
    - MLE-6 / PY-011: ``periods_per_year`` records the annualization basis
      actually used (252 or 365), inferred from the data instead of a
      hardcoded magic number.
    """

    initial_cash: float
    final_equity: float
    total_return_pct: float
    buy_hold_return_pct: float
    cagr_pct: float
    sharpe_net: float
    sharpe_gross: float
    mdd_pct: float
    n_round_trips: int
    win_rate_pct: float
    avg_trade_pnl: float
    total_fees: float
    years: float
    periods_per_year: int


@dataclass(frozen=True)
class SimResult:
    """Output of ``domain.portfolio.simulate``: daily equity, ledger, metrics."""

    daily: pd.DataFrame
    ledger: pd.DataFrame
    metrics: Metrics


@dataclass(frozen=True)
class ScreenRow:
    """One row of the screener result table (resolves PY-006: no silent None)."""

    symbol: str
    passed: bool
    reason: str | None
    score: float | None = None
    # PERF-2: carried through so the UI never re-runs the pipeline to display them.
    metrics: Metrics | None = None
    current_regime: int | None = None


#: Probability triples below are ordered (down, flat, up) -- the same 0/1/2
#: order as the Bear/Sideways/Bull regime labels.
Triple = tuple[float, float, float]


@dataclass(frozen=True)
class HorizonForecast:
    """Odds that the price ends down / flat / up ``horizon`` days after the
    last bar, given today's regime (see domain/forecast.py)."""

    horizon: int
    band: float
    state: int
    probs: Triple
    base: Triple
    n: int
    n_total: int
    ci: tuple[tuple[float, float], ...]
    low_sample: bool


@dataclass(frozen=True)
class TrackRecord:
    """Walk-forward accuracy of one horizon's forecast vs the base rate."""

    horizon: int
    n_evaluated: int
    hit_rate: float
    base_hit_rate: float
    brier: float
    base_brier: float
    skill: float
    calibration: pd.DataFrame
    #: The same scores restricted to past days in today's regime -- the
    #: forecast can be much sharper there than on average (e.g. Bear days).
    regime_state: int = -1
    regime_n: int = 0
    regime_hit_rate: float = math.nan
    regime_base_hit_rate: float = math.nan
    regime_skill: float = math.nan


@dataclass(frozen=True)
class ForecastResult:
    """Everything the FORECAST tab shows for one analysis run."""

    as_of: pd.Timestamp
    last_close: float
    state: int
    days_in_state: int
    horizons: tuple[HorizonForecast, ...]
    track: tuple[TrackRecord, ...]
    fan: pd.DataFrame


@dataclass(frozen=True)
class RegimeAnalysis:
    """Full result of one end-to-end analysis run (see docs/architecture.md section 4).

    Field names follow standard Markov-chain notation used throughout the
    domain layer: ``P`` = transition matrix, ``pi`` = stationary distribution,
    ``P_n`` = n-step-ahead forecast matrix.
    """

    ohlc: pd.DataFrame
    close: pd.Series
    labels: pd.Series
    P: np.ndarray
    pi: np.ndarray
    P_n: np.ndarray
    frame: pd.DataFrame
    sim: SimResult
    buy_eq: pd.Series
    variants: dict[str, SimResult]
    forecast: ForecastResult | None = None
