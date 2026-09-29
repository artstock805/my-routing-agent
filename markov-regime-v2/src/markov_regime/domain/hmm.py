"""Hidden Markov Model regime detection (optional dependency: hmmlearn).

- hmmlearn is imported lazily inside :func:`fit_hmm`, not at module level, so
  the rest of ``markov_regime`` installs and imports without it (see
  ``pyproject.toml`` ``[project.optional-dependencies] hmm`` and
  docs/architecture.md section 6, "HMM은 선택 의존성").
- MLE-8: v1 fit the model on the *entire* selected date range and reported
  the last hidden state as "CURRENT HIDDEN STATE", implying a live,
  point-in-time signal. But Baum-Welch fitting + Viterbi decoding over the
  whole sequence uses information from *every* date in the range, including
  dates after any given day -- so that label is not causal (changing the
  date-range slider can retroactively change a past day's labeled state).
  A true walk-forward per-day refit is a materially larger feature than this
  task's scope; instead, v2 makes the look-ahead explicit and impossible to
  miss: :class:`HMMResult` always carries ``in_sample=True``, and callers
  (the UI, T9) are expected to label it as a post-hoc/in-sample view, never
  as a real-time trading signal.
- PY-005: v1 caught a blanket ``except Exception`` around the whole fit and
  surfaced only a one-line UI toast, with nothing logged server-side --
  unrecoverable for debugging. v2 catches the specific exceptions this kind
  of numerical fit can raise (``ValueError`` for bad/NaN input,
  ``numpy.linalg.LinAlgError`` for a singular covariance during Baum-Welch),
  logs the full traceback via ``logging.exception`` first, then re-raises as
  :class:`HMMFitError` so a caller can show a generic message while the real
  cause stays recoverable from logs.

Pure numpy/pandas + a lazy hmmlearn import: no streamlit/plotly/yfinance
imports at module level (enforced by tests/test_architecture.py).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)

_N_COMPONENTS = 3
_N_ITER = 200
_RANDOM_STATE = 42


class HMMFitError(RuntimeError):
    """Raised when hmmlearn is unavailable or the fit fails numerically.

    Replaces v1's blanket ``except Exception`` (PY-005): the original cause
    is always logged server-side via ``logging.exception`` before this is
    raised, so a UI caller can show a generic message without losing the
    real diagnostic.
    """


@dataclass(frozen=True)
class HMMResult:
    """Result of an in-sample Gaussian HMM fit.

    MLE-8: ``in_sample`` is always ``True`` -- this is a post-hoc Viterbi
    decode over the *entire* input series, not a point-in-time signal.
    """

    hidden_states: np.ndarray
    means: np.ndarray
    stds: np.ndarray
    in_sample: bool = True


def fit_hmm(returns: np.ndarray) -> HMMResult:
    """Fit a 3-state Gaussian HMM to ``returns`` (in-sample; see MLE-8 in the
    module docstring).

    Raises :class:`HMMFitError` if hmmlearn is not installed, or if the fit
    fails numerically -- both cases are logged server-side first (PY-005).
    """
    hmmlearn_hmm = _import_hmmlearn()
    X = np.asarray(returns).reshape(-1, 1)
    model = hmmlearn_hmm.GaussianHMM(
        n_components=_N_COMPONENTS,
        covariance_type="diag",
        n_iter=_N_ITER,
        random_state=_RANDOM_STATE,
    )
    try:
        model.fit(X)
        hidden = model.predict(X)
    except (ValueError, np.linalg.LinAlgError) as exc:
        logger.exception("fit_hmm: hmmlearn fit failed for a %d-row returns series", len(X))
        raise HMMFitError(f"HMM fit failed: {exc}") from exc

    means = np.array([model.means_[k][0] for k in range(_N_COMPONENTS)])
    stds = np.sqrt(np.array([model.covars_[k].ravel()[0] for k in range(_N_COMPONENTS)]))
    return HMMResult(hidden_states=hidden, means=means, stds=stds, in_sample=True)


def _import_hmmlearn():
    try:
        from hmmlearn import hmm as hmmlearn_hmm
    except ImportError as exc:
        logger.info("fit_hmm: hmmlearn not installed, HMM analysis unavailable")
        raise HMMFitError("hmmlearn is not installed (optional dependency)") from exc
    return hmmlearn_hmm
