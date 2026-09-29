"""RED tests for domain/types.py (T2): result dataclasses are frozen DTOs.

These are pure data containers (docs/architecture.md section 4); behavior
(``simulate``, ``run_analysis``, ...) is implemented in later tasks (T3-T8).
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain.types import Metrics, RegimeAnalysis, ScreenRow, SimResult


def _sample_metrics() -> Metrics:
    return Metrics(
        initial_cash=10_000.0,
        final_equity=11_000.0,
        total_return_pct=10.0,
        buy_hold_return_pct=8.0,
        cagr_pct=5.0,
        sharpe_net=1.2,
        sharpe_gross=1.4,
        mdd_pct=-3.5,
        n_round_trips=4,
        win_rate_pct=75.0,
        avg_trade_pnl=250.0,
        total_fees=12.5,
        years=1.0,
        periods_per_year=252,
    )


def test_metrics_is_frozen() -> None:
    metrics = _sample_metrics()
    with pytest.raises(dataclasses.FrozenInstanceError):
        metrics.sharpe_net = 0.0  # type: ignore[misc]


def test_sim_result_is_frozen_and_holds_frames() -> None:
    daily = pd.DataFrame({"date": [1, 2], "equity": [10_000.0, 10_050.0]})
    ledger = pd.DataFrame()
    result = SimResult(daily=daily, ledger=ledger, metrics=_sample_metrics())

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.daily = pd.DataFrame()  # type: ignore[misc]
    pd.testing.assert_frame_equal(result.daily, daily)


def test_screen_row_optional_reason_defaults_to_none() -> None:
    row = ScreenRow(symbol="AAPL", passed=True, reason=None)
    assert row.reason is None
    assert row.score is None


def test_regime_analysis_holds_all_documented_fields() -> None:
    daily = pd.DataFrame({"equity": [10_000.0]})
    sim = SimResult(daily=daily, ledger=pd.DataFrame(), metrics=_sample_metrics())
    close = pd.Series([100.0, 101.0])

    analysis = RegimeAnalysis(
        ohlc=pd.DataFrame({"Close": close}),
        close=close,
        labels=pd.Series([1, 2]),
        P=np.eye(3),
        pi=np.array([1 / 3, 1 / 3, 1 / 3]),
        P_n=np.eye(3),
        frame=pd.DataFrame(),
        sim=sim,
        buy_eq=pd.Series([1.0, 1.01]),
        variants={"A": sim},
    )

    with pytest.raises(dataclasses.FrozenInstanceError):
        analysis.sim = sim  # type: ignore[misc]
    assert analysis.variants["A"] is sim
