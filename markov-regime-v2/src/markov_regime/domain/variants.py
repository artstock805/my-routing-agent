"""Strategy variant comparison: run walk_forward_frame + simulate under a
small preset set of (allow_short, min_signal) combinations and return one
SimResult per named variant.

Ported from v1 ``app.py`` (``VARIANTS``, ``compare_variants``).

Resolves (docs/audit_v1.md):
- PY-007: full type hints (v1's ``compare_variants`` had none).

Never mutates the caller's ``StrategyConfig``/``PortfolioConfig`` -- each
variant is derived with ``dataclasses.replace`` (rules/common/coding-style.md:
"ALWAYS create new objects, NEVER mutate existing ones").

Pure numpy/pandas: no streamlit/plotly/yfinance imports.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import pandas as pd

from markov_regime.domain import signal
from markov_regime.domain.config import PortfolioConfig, StrategyConfig
from markov_regime.domain.portfolio import simulate
from markov_regime.domain.types import SimResult


@dataclass(frozen=True)
class Variant:
    """One named (allow_short, min_signal) preset compared side by side."""

    name: str
    allow_short: bool
    min_signal: float


VARIANTS: tuple[Variant, ...] = (
    Variant("A - Long/Short", True, 0.0),
    Variant("B - Long/Cash", False, 0.0),
    Variant("C - Long/Short + filter 0.1", True, 0.1),
    Variant("D - Long/Cash + filter 0.1", False, 0.1),
)


def compare_variants(
    close: pd.Series,
    labels: pd.Series,
    strategy: StrategyConfig,
    portfolio: PortfolioConfig,
) -> dict[str, SimResult]:
    """One ``SimResult`` per named variant in :data:`VARIANTS`.

    ``strategy``/``portfolio`` are never mutated: each variant derives its
    own ``StrategyConfig`` via ``dataclasses.replace`` before use.
    """
    return {
        variant.name: _run_variant(close, labels, strategy, portfolio, variant)
        for variant in VARIANTS
    }


def _run_variant(
    close: pd.Series,
    labels: pd.Series,
    strategy: StrategyConfig,
    portfolio: PortfolioConfig,
    variant: Variant,
) -> SimResult:
    variant_strategy = replace(
        strategy, allow_short=variant.allow_short, min_signal=variant.min_signal
    )
    frame = signal.walk_forward_frame(
        close,
        labels,
        variant_strategy.min_train,
        variant_strategy.allow_short,
        variant_strategy.min_signal,
    )
    return simulate(frame, portfolio)
