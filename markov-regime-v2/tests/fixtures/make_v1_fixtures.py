"""Generate JSON fixtures from v1 ``regime.py``/``portfolio.py``.

Imports the v1 modules directly from
``C:/Users/Aiffel/Downloads/my-routing-agent/trading-dashboard`` via a
``sys.path`` insert (v1 is read-only; nothing here modifies it), runs them on
deterministic synthetic prices (seeded GBM + a step series, both from
``tests/fixtures/synthetic.py``), and writes the results to
``tests/fixtures/v1_regime.json`` / ``tests/fixtures/v1_portfolio.json``.

v1 source commit (monorepo HEAD at generation time): see ``V1_COMMIT_HASH``
below. v1 files read: ``regime.py``, ``portfolio.py`` (unmodified).

Run:
    <venv>/Scripts/python.exe tests/fixtures/make_v1_fixtures.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

import numpy as np
import pandas as pd

_THIS_DIR = Path(__file__).resolve().parent
_MONOREPO_ROOT = _THIS_DIR.parents[2]  # .../my-routing-agent
_V1_DIR = _MONOREPO_ROOT / "trading-dashboard"

sys.path.insert(0, str(_THIS_DIR))  # for `synthetic`
sys.path.insert(0, str(_V1_DIR))  # for v1's `regime` / `portfolio`

import portfolio as v1_portfolio  # type: ignore[import-not-found]  # noqa: E402
import regime as v1_regime  # type: ignore[import-not-found]  # noqa: E402
from synthetic import make_gbm_close, make_step_close  # noqa: E402

# Recorded manually: `git -C <monorepo_root> rev-parse HEAD` at generation time.
# v1's regime.py/portfolio.py are untouched by this repo's history, so any
# commit that includes trading-dashboard/regime.py & portfolio.py unmodified
# is a valid reference; this is the HEAD as of writing this script.
V1_COMMIT_HASH = "c8a3bca5bbdef1eaa0e5b784588b4af130b2da9f"

WINDOW = 20
THRESHOLD = 0.02
MIN_TRAIN = 60
N_ROWS = 200
INITIAL_CASH = 10_000.0
FEE_BPS_ZERO = 0
FEE_BPS_NONZERO = 10


def _json_default(obj: Any) -> Any:
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.bool_):
        return bool(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _series_to_lists(series: pd.Series) -> dict[str, list[Any]]:
    return {
        "dates": [pd.Timestamp(d).isoformat() for d in series.index],
        "values": series.tolist(),
    }


def _sim_result_to_dict(result: dict[str, Any]) -> dict[str, Any]:
    daily = result["daily"]
    ledger = result["ledger"]
    return {
        "daily": daily.to_dict(orient="records") if not daily.empty else [],
        "ledger": ledger.to_dict(orient="records") if not ledger.empty else [],
        "metrics": result["metrics"],
    }


def build_regime_fixture() -> dict[str, Any]:
    """C1-C4: label_regimes / build_transition_matrix / stationary / n_step_forecast
    on a deterministic step series with clear Bull/Bear/Sideways runs, plus
    C5/C8: a walk-forward frame (long-only) on a seeded GBM series.
    """
    step_close = make_step_close(n=N_ROWS)
    step_labels = v1_regime.label_regimes(step_close, window=WINDOW, threshold=THRESHOLD)
    transition_matrix = v1_regime.build_transition_matrix(step_labels)
    stationary = v1_regime.stationary_distribution(transition_matrix)
    forecast_n5 = v1_regime.n_step_forecast(transition_matrix, 5)

    gbm_close = make_gbm_close(n=N_ROWS)
    gbm_labels = v1_regime.label_regimes(gbm_close, window=WINDOW, threshold=THRESHOLD)
    walk_forward = v1_regime.walk_forward_frame(
        gbm_close, gbm_labels, min_train=MIN_TRAIN, allow_short=False, min_signal=0.0
    )

    return {
        "v1_commit_hash": V1_COMMIT_HASH,
        "window": WINDOW,
        "threshold": THRESHOLD,
        "min_train": MIN_TRAIN,
        "allow_short": False,
        "min_signal": 0.0,
        "step_close": _series_to_lists(step_close),
        "step_labels": _series_to_lists(step_labels),
        "transition_matrix": transition_matrix,
        "stationary": stationary,
        "forecast_n5": forecast_n5,
        "gbm_close": _series_to_lists(gbm_close),
        "gbm_labels": _series_to_lists(gbm_labels),
        "walk_forward": walk_forward.to_dict(orient="records") if not walk_forward.empty else [],
    }


def build_portfolio_fixture() -> dict[str, Any]:
    """C6/C7: simulate() on the same long-only walk-forward frame, fee_bps=0 and >0."""
    gbm_close = make_gbm_close(n=N_ROWS)
    gbm_labels = v1_regime.label_regimes(gbm_close, window=WINDOW, threshold=THRESHOLD)
    walk_forward = v1_regime.walk_forward_frame(
        gbm_close, gbm_labels, min_train=MIN_TRAIN, allow_short=False, min_signal=0.0
    )

    fee0 = v1_portfolio.simulate(walk_forward, initial_cash=INITIAL_CASH, fee_bps=FEE_BPS_ZERO)
    fee_n = v1_portfolio.simulate(walk_forward, initial_cash=INITIAL_CASH, fee_bps=FEE_BPS_NONZERO)

    return {
        "v1_commit_hash": V1_COMMIT_HASH,
        "min_train": MIN_TRAIN,
        "initial_cash": INITIAL_CASH,
        "fee_bps_zero": FEE_BPS_ZERO,
        "fee_bps_nonzero": FEE_BPS_NONZERO,
        "fee0": _sim_result_to_dict(fee0),
        "fee_nonzero": _sim_result_to_dict(fee_n),
    }


def _write_json(path: Path, data: dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=_json_default, allow_nan=True)
        fh.write("\n")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    _write_json(_THIS_DIR / "v1_regime.json", build_regime_fixture())
    _write_json(_THIS_DIR / "v1_portfolio.json", build_portfolio_fixture())
    logger.info("wrote fixtures to %s (v1 commit %s)", _THIS_DIR, V1_COMMIT_HASH)


if __name__ == "__main__":
    main()
