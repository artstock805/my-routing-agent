"""``st.cache_data``-wrapped adapters over the domain layer's pure functions.

Resolves docs/architecture.md section 3 ("캐시는 ui/cache.py에만 둔다. domain은
부작용 없는 함수로 유지한다"): ``domain.pipeline.run_analysis`` and any
``PriceSource`` stay pure/cache-agnostic; this module is the only place that
imports ``streamlit`` for caching purposes.

Also implements the T9/T10 ``MARKOV_PRICE_SOURCE=fake`` switch: setting this
environment variable to ``fake`` (case-insensitive) makes
:func:`get_price_source` return :class:`markov_regime.data.fake_source.FakePriceSource`
instead of the real, network-calling
:class:`markov_regime.data.yfinance_source.YFinanceSource` -- so
``streamlit.testing.v1.AppTest`` can render every tab, including SCREENER's
arbitrary universe, fully offline.
"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from markov_regime.data import universe
from markov_regime.data.fake_source import FakePriceSource
from markov_regime.data.universe import Listing, Universe
from markov_regime.data.yfinance_source import YFinanceSource
from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.pipeline import run_analysis
from markov_regime.domain.source import PriceSource
from markov_regime.domain.types import RegimeAnalysis

#: Set to "fake" (any case) to use the offline synthetic PriceSource instead
#: of yfinance -- see ``data/fake_source.py`` and docs/task_list.md T10.
PRICE_SOURCE_ENV_VAR = "MARKOV_PRICE_SOURCE"

_FETCH_TTL_SECONDS = 1800
_ANALYSE_TTL_SECONDS = 3600
_UNIVERSE_TTL_SECONDS = 86_400
_SEARCH_TTL_SECONDS = 3600


def get_price_source() -> PriceSource:
    """The active :class:`PriceSource`, selected by :data:`PRICE_SOURCE_ENV_VAR`."""
    if os.environ.get(PRICE_SOURCE_ENV_VAR, "").strip().lower() == "fake":
        return FakePriceSource()
    return YFinanceSource()


@st.cache_data(ttl=_FETCH_TTL_SECONDS, show_spinner=False)
def fetch_ohlc(source: PriceSource, symbol: str, years: int) -> pd.DataFrame:
    """Cached OHLC fetch. ``source`` is part of the cache key (a frozen
    dataclass, so it hashes on its fields) so switching sources never serves
    stale cross-source data."""
    return source.fetch_ohlc(symbol, years)


@st.cache_data(ttl=_ANALYSE_TTL_SECONDS, show_spinner=False)
def analyse(ohlc: pd.DataFrame, cfg: AnalysisConfig) -> RegimeAnalysis | None:
    """Cached wrapper over the domain layer's single use-case entry point."""
    return run_analysis(ohlc, cfg)


def _offline() -> bool:
    return os.environ.get(PRICE_SOURCE_ENV_VAR, "").strip().lower() == "fake"


@st.cache_data(ttl=_UNIVERSE_TTL_SECONDS, show_spinner=False)
def load_universe(name: str) -> Universe:
    """Crawled ticker universe (index members / screener), cached for a day.
    Offline mode (``MARKOV_PRICE_SOURCE=fake``) never touches the network."""
    if _offline():
        return universe.fallback_universe(name)
    return universe.load_universe(name)


@st.cache_data(ttl=_SEARCH_TTL_SECONDS, show_spinner=False)
def search_listings(query: str) -> tuple[Listing, ...]:
    """Cached Yahoo symbol search; empty in offline mode."""
    if _offline():
        return ()
    return universe.search_listings(query)
