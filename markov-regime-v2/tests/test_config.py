"""RED tests for domain/config.py (T2).

Resolves (per docs/task_list.md T2 / docs/audit_v1.md):
- SEC-004: no input validation/allow-list on ticker or screener universe strings.
- SEC-003 (input side): unescaped ticker later reaches HTML; validating the
  charset here is the first line of defense.
- MLE-4 (input-validation part): window/min_train relationship is now checked
  explicitly instead of silently producing a degenerate warm-up matrix.
"""

from __future__ import annotations

import dataclasses

import pytest

from markov_regime.domain.config import (
    AnalysisConfig,
    PortfolioConfig,
    RegimeConfig,
    StrategyConfig,
)


def test_ticker_regex_rejects_html() -> None:
    with pytest.raises(ValueError, match="ticker"):
        AnalysisConfig(ticker="<img src=x onerror=alert(1)>", years=5, n_step=5)


def test_ticker_regex_accepts_typical_symbols() -> None:
    for ticker in ["AAPL", "BRK.B", "BTC-USD", "^GSPC", "EURUSD=X"]:
        cfg = AnalysisConfig(ticker=ticker, years=5, n_step=5)
        assert cfg.ticker == ticker


def test_ticker_regex_rejects_too_long_ticker() -> None:
    with pytest.raises(ValueError, match="ticker"):
        AnalysisConfig(ticker="A" * 16, years=5, n_step=5)


def test_config_frozen() -> None:
    cfg = AnalysisConfig(ticker="AAPL", years=5, n_step=5)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.ticker = "MSFT"  # type: ignore[misc]


def test_replace_creates_new_config_without_mutating_original() -> None:
    original = AnalysisConfig(ticker="AAPL", years=5, n_step=5)
    updated = dataclasses.replace(original, ticker="MSFT")

    assert original.ticker == "AAPL"
    assert updated.ticker == "MSFT"
    assert original is not updated


def test_window_ge_min_train_raises() -> None:
    with pytest.raises(ValueError, match="window"):
        AnalysisConfig(
            ticker="AAPL",
            years=5,
            n_step=5,
            regime=RegimeConfig(window=120, threshold=0.02),
            strategy=StrategyConfig(min_train=100),
        )


def test_window_below_min_train_is_accepted() -> None:
    cfg = AnalysisConfig(
        ticker="AAPL",
        years=5,
        n_step=5,
        regime=RegimeConfig(window=20, threshold=0.02),
        strategy=StrategyConfig(min_train=252),
    )
    assert cfg.regime.window < cfg.strategy.min_train


def test_years_out_of_range_raises() -> None:
    with pytest.raises(ValueError, match="years"):
        AnalysisConfig(ticker="AAPL", years=0, n_step=5)
    with pytest.raises(ValueError, match="years"):
        AnalysisConfig(ticker="AAPL", years=21, n_step=5)


def test_regime_config_frozen_and_defaults() -> None:
    cfg = RegimeConfig()
    assert cfg.window == 20
    assert cfg.threshold == 0.02
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.window = 30  # type: ignore[misc]


def test_strategy_config_defaults_allow_short_false() -> None:
    cfg = StrategyConfig()
    assert cfg.min_train == 252
    assert cfg.allow_short is False
    assert cfg.min_signal == 0.0


def test_portfolio_config_rejects_negative_fee() -> None:
    with pytest.raises(ValueError, match="fee_bps"):
        PortfolioConfig(fee_bps=-1)


def test_portfolio_config_rejects_non_positive_cash() -> None:
    with pytest.raises(ValueError, match="initial_cash"):
        PortfolioConfig(initial_cash=0)


def test_regime_config_rejects_non_positive_threshold() -> None:
    with pytest.raises(ValueError, match="window"):
        RegimeConfig(window=1)
    with pytest.raises(ValueError, match="threshold"):
        RegimeConfig(threshold=0)


def test_strategy_config_rejects_invalid_values() -> None:
    with pytest.raises(ValueError, match="min_train"):
        StrategyConfig(min_train=0)
    with pytest.raises(ValueError, match="min_signal"):
        StrategyConfig(min_signal=-0.1)


def test_n_step_must_be_positive() -> None:
    with pytest.raises(ValueError, match="n_step"):
        AnalysisConfig(ticker="AAPL", years=5, n_step=0)


def test_forecast_config_defaults_match_design() -> None:
    from markov_regime.domain.config import ForecastConfig

    cfg = ForecastConfig()

    assert cfg.horizons == (1, 5, 20)
    assert cfg.flat_band_1d == pytest.approx(0.005)
    assert AnalysisConfig(ticker="SPY", years=5, n_step=1).forecast == cfg


@pytest.mark.parametrize(
    "kwargs",
    [
        {"horizons": ()},
        {"horizons": (0, 5)},
        {"horizons": (5, 1)},
        {"horizons": (1, 1)},
        {"flat_band_1d": 0.0},
        {"flat_band_1d": 0.6},
    ],
)
def test_forecast_config_rejects_invalid_values(kwargs: dict) -> None:
    from markov_regime.domain.config import ForecastConfig

    with pytest.raises(ValueError):
        ForecastConfig(**kwargs)
