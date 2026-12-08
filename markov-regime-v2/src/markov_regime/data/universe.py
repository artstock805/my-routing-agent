"""Ticker universes for the command-row picker: crawled index constituents
(Wikipedia), Yahoo predefined screeners, and free-text symbol search.

Every external response is untrusted (rules/common/coding-style.md "Input
Validation"): symbols are normalized to Yahoo form and re-checked against
``domain.config.is_valid_ticker`` (the same allow-list as the ticker box,
SEC-003/SEC-004) before they can reach the UI. A failed or empty crawl
never raises -- it falls back to a small built-in list and says so via
``Universe.source`` so the UI can show it.

Network access is injected (``http_get`` / ``screen`` / ``search``) so the
parsers are tested offline (tests/test_universe.py).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import requests
import yfinance as yf
from bs4 import BeautifulSoup

from markov_regime.domain.config import is_valid_ticker

logger = logging.getLogger(__name__)

_HTTP_TIMEOUT_SECONDS = 15
_USER_AGENT = "Mozilla/5.0 (markov-regime-dashboard; universe crawler)"
_SCREEN_COUNT = 100
_SEARCH_MAX_RESULTS = 15
_SEARCH_QUOTE_TYPES = frozenset({"EQUITY", "ETF", "CRYPTOCURRENCY", "INDEX", "MUTUALFUND"})

_WIKI_BASE = "https://en.wikipedia.org/wiki/"


@dataclass(frozen=True)
class Listing:
    symbol: str
    name: str


@dataclass(frozen=True)
class Universe:
    name: str
    listings: tuple[Listing, ...]
    source: str  # "live" | "fallback"


@dataclass(frozen=True)
class _WikiSpec:
    page: str
    symbol_cols: tuple[str, ...]
    name_cols: tuple[str, ...]


@dataclass(frozen=True)
class _ScreenSpec:
    query: str


_CATALOG: Mapping[str, _WikiSpec | _ScreenSpec] = {
    "S&P 500": _WikiSpec("List_of_S%26P_500_companies", ("Symbol",), ("Security",)),
    "NASDAQ-100": _WikiSpec(
        "List_of_NASDAQ-100_companies", ("Ticker", "Symbol"), ("Company", "Security")
    ),
    "DOW 30": _WikiSpec(
        "List_of_Dow_Jones_Industrial_Average_companies", ("Symbol", "Ticker"), ("Company",)
    ),
    "CRYPTO": _ScreenSpec("all_cryptocurrencies_us"),
    "US MOST ACTIVE": _ScreenSpec("most_actives"),
    "TOP US ETFs": _ScreenSpec("top_etfs_us"),
}
UNIVERSE_NAMES: tuple[str, ...] = tuple(_CATALOG)

_FALLBACK: tuple[Listing, ...] = tuple(
    Listing(symbol, name)
    for symbol, name in (
        ("SPY", "SPDR S&P 500 ETF"), ("QQQ", "Invesco QQQ"), ("DIA", "SPDR Dow Jones ETF"),
        ("IWM", "iShares Russell 2000"), ("AAPL", "Apple"), ("MSFT", "Microsoft"),
        ("NVDA", "NVIDIA"), ("AMZN", "Amazon"), ("GOOGL", "Alphabet"), ("TSLA", "Tesla"),
        ("BTC-USD", "Bitcoin USD"), ("ETH-USD", "Ethereum USD"), ("GLD", "SPDR Gold"),
        ("TLT", "iShares 20+ Year Treasury"), ("005930.KS", "Samsung Electronics"),
    )
)

HttpGet = Callable[..., Any]
ScreenFn = Callable[..., Mapping[str, Any]]
SearchFn = Callable[..., Any]


def _normalize_symbol(raw: str) -> str:
    """Wikipedia writes share classes as ``BRK.B``; Yahoo expects ``BRK-B``."""
    return raw.strip().upper().replace(".", "-")


def _dedupe_valid(pairs: Iterable[tuple[str, str]]) -> tuple[Listing, ...]:
    seen: set[str] = set()
    out: list[Listing] = []
    for symbol, name in pairs:
        if symbol in seen or not is_valid_ticker(symbol):
            continue
        seen.add(symbol)
        out.append(Listing(symbol, name.strip()))
    return tuple(out)


def _column_index(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    for candidate in candidates:
        if candidate in headers:
            return headers.index(candidate)
    return None


def parse_wikipedia_constituents(
    html: str, symbol_cols: tuple[str, ...], name_cols: tuple[str, ...]
) -> tuple[Listing, ...]:
    """Extract (symbol, name) rows from the page's ``#constituents`` table."""
    table = BeautifulSoup(html, "lxml").find("table", id="constituents")
    if table is None:
        return ()
    rows = table.find_all("tr")
    if not rows:
        return ()
    headers = [cell.get_text(strip=True) for cell in rows[0].find_all(["th", "td"])]
    sym_i = _column_index(headers, symbol_cols)
    name_i = _column_index(headers, name_cols)
    if sym_i is None or name_i is None:
        return ()

    pairs = []
    for row in rows[1:]:
        cells = [cell.get_text(strip=True) for cell in row.find_all(["th", "td"])]
        if len(cells) > max(sym_i, name_i):
            pairs.append((_normalize_symbol(cells[sym_i]), cells[name_i]))
    return _dedupe_valid(pairs)


def _quote_name(quote: Mapping[str, Any]) -> str:
    return str(quote.get("shortName") or quote.get("longName") or quote.get("shortname")
               or quote.get("longname") or "")


def _crawl_wiki(spec: _WikiSpec, http_get: HttpGet) -> tuple[Listing, ...]:
    resp = http_get(_WIKI_BASE + spec.page, headers={"User-Agent": _USER_AGENT},
                    timeout=_HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return parse_wikipedia_constituents(resp.text, spec.symbol_cols, spec.name_cols)


def _crawl_screen(spec: _ScreenSpec, screen: ScreenFn) -> tuple[Listing, ...]:
    quotes = screen(spec.query, count=_SCREEN_COUNT).get("quotes", [])
    return _dedupe_valid((str(q.get("symbol", "")).strip().upper(), _quote_name(q)) for q in quotes)


def fallback_universe(name: str) -> Universe:
    """The built-in list, labelled ``name`` (offline mode / failed crawl)."""
    return Universe(name, _FALLBACK, "fallback")


def load_universe(
    name: str, *, http_get: HttpGet = requests.get, screen: ScreenFn = yf.screen
) -> Universe:
    """Crawl universe ``name`` (one of ``UNIVERSE_NAMES``; ``KeyError`` otherwise).

    Never raises for network/parse problems: falls back to ``_FALLBACK``.
    """
    spec = _CATALOG[name]
    try:
        if isinstance(spec, _WikiSpec):
            listings = _crawl_wiki(spec, http_get)
        else:
            listings = _crawl_screen(spec, screen)
    except Exception as exc:  # network, HTTP status, or upstream format change
        logger.warning("load_universe(%s): crawl failed, using fallback: %s", name, exc)
        listings = ()
    if not listings:
        return fallback_universe(name)
    return Universe(name, listings, "live")


def search_listings(query: str, *, search: SearchFn = yf.Search) -> tuple[Listing, ...]:
    """Yahoo free-text symbol search (English names work best, e.g. "samsung").

    Returns ``()`` for a blank query or on any search failure.
    """
    q = query.strip()
    if not q:
        return ()
    try:
        quotes = search(q, max_results=_SEARCH_MAX_RESULTS).quotes
    except Exception as exc:
        logger.warning("search_listings(%r) failed: %s", q, exc)
        return ()
    pairs = []
    for quote in quotes:
        if quote.get("quoteType") not in _SEARCH_QUOTE_TYPES:
            continue
        exch = quote.get("exchDisp")
        name = _quote_name(quote) + (f" · {exch}" if exch else "")
        pairs.append((str(quote.get("symbol", "")).strip().upper(), name))
    return _dedupe_valid(pairs)
