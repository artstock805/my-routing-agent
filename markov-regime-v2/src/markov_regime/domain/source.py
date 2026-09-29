"""PriceSource protocol: the domain layer's data-access port.

docs/architecture.md section 3 is explicit that ``data`` implements
*domain's* ``PriceSource`` Protocol, and that ``domain`` never imports
``data`` or ``ui``. The Protocol therefore lives here, in the domain layer
(the "port" in a ports-and-adapters/Repository-pattern split -- see
rules/common/patterns.md and rules/python/patterns.md): ``domain.screener``
depends on this type, never on ``data.yfinance_source`` directly.
``data.source`` re-exports this same class so callers can also reach it at
the file location docs/architecture.md section 2 documents.

``tests/conftest.py``'s ``FakePriceSource`` implements this Protocol
structurally (no inheritance needed -- ``typing.Protocol`` is duck-typed),
so domain tests never need network access.
"""

from __future__ import annotations

from typing import Protocol

import pandas as pd


class PriceSource(Protocol):
    """Fetches OHLC price history for a symbol.

    An empty ``DataFrame`` return value means "failure" (bad ticker, no
    data, network error after retries) -- see docs/architecture.md section 4.
    """

    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame: ...
