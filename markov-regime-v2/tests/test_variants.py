"""RED-first unit tests for domain.variants (T8).

Ported from v1 app.py's VARIANTS/compare_variants. The key defect this
guards against is a regression back to v1's PY-004-style config mutation:
`compare_variants` must derive each variant via `dataclasses.replace`,
never mutating the caller's `StrategyConfig`/`PortfolioConfig` in place.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain import regime, variants
from markov_regime.domain.config import PortfolioConfig, StrategyConfig
from markov_regime.domain.types import SimResult


@pytest.fixture
def _close_and_labels() -> tuple[pd.Series, pd.Series]:
    close = pd.Series(
        100.0 * np.cumprod(1.0 + np.random.default_rng(3).normal(0, 0.01, 120)),
        index=pd.bdate_range("2021-01-01", periods=120),
    )
    labels = regime.label_regimes(close, window=5, threshold=0.01)
    return close, labels


def test_variants_do_not_mutate_cfg(_close_and_labels) -> None:
    close, labels = _close_and_labels
    strategy = StrategyConfig(min_train=30, allow_short=False, min_signal=0.0)
    portfolio = PortfolioConfig(initial_cash=10_000.0, fee_bps=10)

    variants.compare_variants(close, labels, strategy, portfolio)

    assert strategy.min_train == 30
    assert strategy.allow_short is False
    assert strategy.min_signal == 0.0
    assert portfolio.initial_cash == 10_000.0
    assert portfolio.fee_bps == 10


def test_compare_variants_returns_one_sim_result_per_named_variant(_close_and_labels) -> None:
    close, labels = _close_and_labels
    strategy = StrategyConfig(min_train=30, allow_short=False, min_signal=0.0)
    portfolio = PortfolioConfig()

    results = variants.compare_variants(close, labels, strategy, portfolio)

    expected_names = {v.name for v in variants.VARIANTS}
    assert set(results.keys()) == expected_names
    for result in results.values():
        assert isinstance(result, SimResult)


def test_variants_cover_all_four_allow_short_min_signal_combinations() -> None:
    combos = {(v.allow_short, v.min_signal) for v in variants.VARIANTS}
    assert combos == {(True, 0.0), (False, 0.0), (True, 0.1), (False, 0.1)}
