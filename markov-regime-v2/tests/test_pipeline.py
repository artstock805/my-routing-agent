"""RED-first unit tests for domain.pipeline (T8): the run_analysis use-case
that wires label_regimes -> P/pi/P_n -> walk_forward_frame -> simulate ->
compare_variants into one RegimeAnalysis (docs/architecture.md section 5)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain import pipeline
from markov_regime.domain.config import AnalysisConfig, RegimeConfig, StrategyConfig
from markov_regime.domain.types import RegimeAnalysis


def test_run_analysis_returns_regime_analysis(gbm_ohlc: pd.DataFrame) -> None:
    cfg = AnalysisConfig(
        ticker="FAKE",
        years=5,
        n_step=3,
        regime=RegimeConfig(window=10, threshold=0.01),
        strategy=StrategyConfig(min_train=50, allow_short=False, min_signal=0.0),
    )

    result = pipeline.run_analysis(gbm_ohlc, cfg)

    assert isinstance(result, RegimeAnalysis)
    assert not result.close.empty
    assert result.P.shape == (3, 3)
    assert result.pi.shape == (3,)
    np.testing.assert_allclose(result.P_n, np.linalg.matrix_power(result.P, cfg.n_step))
    assert not result.frame.empty
    assert not result.sim.daily.empty
    assert len(result.buy_eq) == len(result.frame)
    assert set(result.variants.keys()) == {v.name for v in pipeline.variants_module.VARIANTS}


def test_run_analysis_returns_none_for_empty_ohlc() -> None:
    cfg = AnalysisConfig(ticker="FAKE", years=5, n_step=1)

    result = pipeline.run_analysis(pd.DataFrame(), cfg)

    assert result is None


def test_run_analysis_returns_none_when_history_too_short() -> None:
    close = pd.Series(
        100.0 + np.arange(40) * 0.1, index=pd.bdate_range("2021-01-01", periods=40)
    )
    ohlc = pd.DataFrame({"Close": close})
    cfg = AnalysisConfig(
        ticker="FAKE",
        years=5,
        n_step=1,
        regime=RegimeConfig(window=5, threshold=0.01),
        strategy=StrategyConfig(min_train=200, allow_short=False, min_signal=0.0),
    )

    result = pipeline.run_analysis(ohlc, cfg)

    assert result is None


def test_run_analysis_returns_none_when_labels_shorter_than_min_train() -> None:
    """close is long enough to pass the first length guard, but the
    window-shortened labels series is still too short for a walk-forward
    frame -- a distinct early-return branch from the plain too-short case."""
    close = pd.Series(
        100.0 + np.arange(85) * 0.1, index=pd.bdate_range("2021-01-01", periods=85)
    )
    ohlc = pd.DataFrame({"Close": close})
    cfg = AnalysisConfig(
        ticker="FAKE",
        years=5,
        n_step=1,
        regime=RegimeConfig(window=45, threshold=0.01),
        strategy=StrategyConfig(min_train=50, allow_short=False, min_signal=0.0),
    )

    result = pipeline.run_analysis(ohlc, cfg)

    assert result is None


def test_buy_eq_starts_at_initial_cash(gbm_ohlc: pd.DataFrame) -> None:
    cfg = AnalysisConfig(
        ticker="FAKE",
        years=5,
        n_step=1,
        regime=RegimeConfig(window=10, threshold=0.01),
        strategy=StrategyConfig(min_train=50, allow_short=False, min_signal=0.0),
    )

    result = pipeline.run_analysis(gbm_ohlc, cfg)

    assert result.buy_eq.iloc[0] == pytest.approx(cfg.portfolio.initial_cash)


def test_run_analysis_includes_direction_forecast(gbm_ohlc: pd.DataFrame) -> None:
    cfg = AnalysisConfig(
        ticker="FAKE",
        years=5,
        n_step=3,
        regime=RegimeConfig(window=10, threshold=0.01),
        strategy=StrategyConfig(min_train=50, allow_short=False, min_signal=0.0),
    )

    result = pipeline.run_analysis(gbm_ohlc, cfg)

    assert result is not None and result.forecast is not None
    assert [h.horizon for h in result.forecast.horizons] == list(cfg.forecast.horizons)
    assert result.forecast.state == int(result.labels.iloc[-1])
    assert result.forecast.as_of == result.close.index[-1]
