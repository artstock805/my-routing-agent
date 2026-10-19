"""Immutable configuration dataclasses with validation at the boundary.

See docs/architecture.md section 4 for the authoritative signatures, and
docs/audit_v1.md SEC-003/SEC-004/MLE-4 for the findings this resolves:
- SEC-004 / SEC-003 (input side): the ticker allow-list regex is the first
  line of defense against unescaped HTML/script strings reaching the UI.
- MLE-4 (input-validation part): ``regime.window`` must stay below
  ``strategy.min_train`` so the warm-up transition-count seed is never built
  from a window shorter than the data available to it.

All dataclasses are frozen; use ``dataclasses.replace(cfg, field=value)`` to
derive a modified copy without mutating the original (rules/common/coding-style.md).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Letters, digits, dot, hyphen, caret, equals sign: covers plain equities
# (AAPL), share classes (BRK.B), crypto pairs (BTC-USD), indices (^GSPC) and
# FX pairs (EURUSD=X) while rejecting HTML/script metacharacters outright.
_TICKER_PATTERN = re.compile(r"^[A-Z0-9.\-^=]{1,15}$")

_MIN_YEARS = 1
_MAX_YEARS = 20
_MAX_FLAT_BAND_1D = 0.5


def is_valid_ticker(symbol: str) -> bool:
    """Shared allow-list check (main ticker input and screener universe)."""
    return bool(_TICKER_PATTERN.match(symbol))


@dataclass(frozen=True)
class RegimeConfig:
    """Rolling-window regime labeling parameters (see domain/regime.py)."""

    window: int = 20
    threshold: float = 0.02

    def __post_init__(self) -> None:
        if self.window < 2:
            raise ValueError(f"window must be >= 2, got {self.window}")
        if self.threshold <= 0:
            raise ValueError(f"threshold must be > 0, got {self.threshold}")


@dataclass(frozen=True)
class StrategyConfig:
    """Walk-forward signal parameters (see domain/signal.py)."""

    min_train: int = 252
    allow_short: bool = False
    min_signal: float = 0.0

    def __post_init__(self) -> None:
        if self.min_train < 1:
            raise ValueError(f"min_train must be >= 1, got {self.min_train}")
        if self.min_signal < 0:
            raise ValueError(f"min_signal must be >= 0, got {self.min_signal}")


@dataclass(frozen=True)
class PortfolioConfig:
    """Backtest simulation parameters (see domain/portfolio.py)."""

    initial_cash: float = 10_000.0
    fee_bps: int = 10

    def __post_init__(self) -> None:
        if self.initial_cash <= 0:
            raise ValueError(f"initial_cash must be > 0, got {self.initial_cash}")
        if self.fee_bps < 0:
            raise ValueError(f"fee_bps must be >= 0, got {self.fee_bps}")


@dataclass(frozen=True)
class ForecastConfig:
    """Direction-forecast parameters (see domain/forecast.py).

    ``flat_band_1d`` is the +/- move that still counts as "flat" over one
    day; over ``h`` days the band widens to ``flat_band_1d * sqrt(h)``.
    """

    horizons: tuple[int, ...] = (1, 5, 20)
    flat_band_1d: float = 0.005

    def __post_init__(self) -> None:
        if not self.horizons:
            raise ValueError("horizons must not be empty")
        if any(h < 1 for h in self.horizons):
            raise ValueError(f"horizons must all be >= 1, got {self.horizons}")
        if list(self.horizons) != sorted(set(self.horizons)):
            raise ValueError(f"horizons must be strictly increasing, got {self.horizons}")
        if not (0 < self.flat_band_1d <= _MAX_FLAT_BAND_1D):
            raise ValueError(
                f"flat_band_1d must be within (0, {_MAX_FLAT_BAND_1D}], got {self.flat_band_1d}"
            )


@dataclass(frozen=True)
class AnalysisConfig:
    """Top-level, validated configuration for one end-to-end analysis run."""

    ticker: str
    years: int
    n_step: int
    regime: RegimeConfig = field(default_factory=RegimeConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    portfolio: PortfolioConfig = field(default_factory=PortfolioConfig)
    forecast: ForecastConfig = field(default_factory=ForecastConfig)

    def __post_init__(self) -> None:
        if not _TICKER_PATTERN.match(self.ticker):
            raise ValueError(
                f"invalid ticker {self.ticker!r}: must match {_TICKER_PATTERN.pattern}"
            )
        if not (_MIN_YEARS <= self.years <= _MAX_YEARS):
            raise ValueError(f"years must be within {_MIN_YEARS}..{_MAX_YEARS}, got {self.years}")
        if self.n_step < 1:
            raise ValueError(f"n_step must be >= 1, got {self.n_step}")
        if self.regime.window >= self.strategy.min_train:
            raise ValueError(
                "regime.window must be < strategy.min_train, otherwise the "
                "warm-up transition-count seed is built from too little data "
                f"(window={self.regime.window}, min_train={self.strategy.min_train})"
            )
