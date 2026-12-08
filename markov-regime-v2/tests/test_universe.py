"""data/universe.py: crawled ticker universes (Wikipedia index constituents,
Yahoo predefined screeners) and free-text symbol search.

All network access is injected (``http_get`` / ``screen`` / ``search``), so
these tests run offline against synthetic HTML/JSON -- never raw production
responses.
"""

from __future__ import annotations

import pytest

from markov_regime.data.universe import (
    UNIVERSE_NAMES,
    Listing,
    load_universe,
    parse_wikipedia_constituents,
    search_listings,
)

_WIKI_HTML = """
<html><body>
<table class="wikitable"><tr><th>Other</th></tr><tr><td>ignore me</td></tr></table>
<table id="constituents" class="wikitable sortable">
  <tr><th>Symbol</th><th>Security</th><th>GICS Sector</th></tr>
  <tr><td><a href="#">AAPL</a></td><td>Apple Inc.</td><td>IT</td></tr>
  <tr><td>BRK.B</td><td>Berkshire Hathaway</td><td>Financials</td></tr>
  <tr><td>msft</td><td>Microsoft</td><td>IT</td></tr>
  <tr><td>AAPL</td><td>Apple duplicate row</td><td>IT</td></tr>
  <tr><td>&lt;script&gt;</td><td>Injected</td><td>X</td></tr>
</table>
</body></html>
"""


class _FakeResponse:
    def __init__(self, text: str, status_code: int = 200) -> None:
        self.text = text
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _http_ok(_url, **_kwargs):
    return _FakeResponse(_WIKI_HTML)


def _http_boom(_url, **_kwargs):
    raise ConnectionError("network down")


def _screen_ok(query, count):  # mirrors yf.screen(query, count=...)
    return {"quotes": [
        {"symbol": "BTC-USD", "shortName": "Bitcoin USD"},
        {"symbol": "ETH-USD", "longName": "Ethereum USD"},
        {"symbol": "bad symbol!", "shortName": "junk"},
    ]}


def _symbols(html: str) -> list[str]:
    return [x.symbol for x in parse_wikipedia_constituents(html, ("Symbol",), ("Security",))]


class TestParseWikipediaConstituents:
    def test_reads_only_the_constituents_table(self) -> None:
        listings = parse_wikipedia_constituents(_WIKI_HTML, ("Symbol",), ("Security",))
        assert listings[0] == Listing("AAPL", "Apple Inc.")

    def test_normalizes_share_class_dot_to_yahoo_hyphen_and_uppercases(self) -> None:
        symbols = _symbols(_WIKI_HTML)
        assert "BRK-B" in symbols
        assert "MSFT" in symbols

    def test_drops_duplicates_and_symbols_failing_the_allow_list(self) -> None:
        assert _symbols(_WIKI_HTML) == ["AAPL", "BRK-B", "MSFT"]

    def test_accepts_alternate_column_names(self) -> None:
        html = _WIKI_HTML.replace("<th>Symbol</th>", "<th>Ticker</th>")
        listings = parse_wikipedia_constituents(
            html, ("Symbol", "Ticker"), ("Security", "Company")
        )
        assert len(listings) == 3

    def test_missing_table_returns_empty(self) -> None:
        assert parse_wikipedia_constituents("<html></html>", ("Symbol",), ("Security",)) == ()


class TestLoadUniverse:
    def test_catalog_lists_every_supported_universe(self) -> None:
        assert {"S&P 500", "NASDAQ-100", "DOW 30", "CRYPTO"} <= set(UNIVERSE_NAMES)

    def test_wikipedia_universe_live(self) -> None:
        uni = load_universe("S&P 500", http_get=_http_ok, screen=_screen_ok)
        assert uni.source == "live"
        assert [x.symbol for x in uni.listings] == ["AAPL", "BRK-B", "MSFT"]

    def test_screener_universe_live_filters_invalid_symbols(self) -> None:
        uni = load_universe("CRYPTO", http_get=_http_ok, screen=_screen_ok)
        assert uni.source == "live"
        assert uni.listings == (
            Listing("BTC-USD", "Bitcoin USD"),
            Listing("ETH-USD", "Ethereum USD"),
        )

    def test_network_failure_falls_back_to_builtin_list(self) -> None:
        uni = load_universe("S&P 500", http_get=_http_boom, screen=_screen_ok)
        assert uni.source == "fallback"
        assert "SPY" in [x.symbol for x in uni.listings]

    def test_empty_live_result_also_falls_back(self) -> None:
        uni = load_universe("CRYPTO", http_get=_http_ok, screen=lambda q, count: {"quotes": []})
        assert uni.source == "fallback"

    def test_unknown_universe_raises(self) -> None:
        with pytest.raises(KeyError):
            load_universe("MARS 100", http_get=_http_ok, screen=_screen_ok)


class _FakeSearch:
    def __init__(self, query, max_results):
        self.quotes = [
            {"symbol": "005930.KS", "shortname": "SamsungElec", "quoteType": "EQUITY",
             "exchDisp": "KSE"},
            {"symbol": "BTC=F", "shortname": "Bitcoin Futures", "quoteType": "FUTURE"},
            {"symbol": "IBIT", "longname": "iShares Bitcoin Trust ETF", "quoteType": "ETF"},
        ]


class TestSearchListings:
    def test_keeps_supported_quote_types_only(self) -> None:
        results = search_listings("samsung", search=_FakeSearch)
        assert [x.symbol for x in results] == ["005930.KS", "IBIT"]
        assert results[0].name == "SamsungElec · KSE"

    def test_blank_query_skips_network(self) -> None:
        def _never(*_a, **_k):
            raise AssertionError("search must not be called for a blank query")

        assert search_listings("   ", search=_never) == ()

    def test_search_failure_returns_empty(self) -> None:
        def _boom(*_a, **_k):
            raise ConnectionError("down")

        assert search_listings("apple", search=_boom) == ()
