"""Re-export of the ``PriceSource`` protocol.

The canonical definition (and the rationale for why it lives in the domain
layer rather than here) is ``markov_regime.domain.source.PriceSource`` --
see that module's docstring. This module exists so callers can also import
``PriceSource`` from ``markov_regime.data.source``, the file location
docs/architecture.md section 2 documents ("data/source.py PriceSource
Protocol"). ``data`` importing from ``domain`` is the allowed direction
(docs/architecture.md section 3: "data는 domain의 PriceSource Protocol을
구현한다").
"""

from __future__ import annotations

from markov_regime.domain.source import PriceSource

__all__ = ["PriceSource"]
