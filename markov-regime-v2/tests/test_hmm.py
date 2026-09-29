"""RED-first unit tests for domain.hmm (T8): optional hmmlearn dependency,
lazy-imported inside fit_hmm, with in_sample=True always set (MLE-8) and
specific-exception logging instead of a blanket `except Exception` (PY-005).

hmmlearn is an optional dependency (pyproject.toml `[project.optional-
dependencies] hmm`); every test that actually fits a model uses
`pytest.importorskip` so the suite stays green in an environment without it.
"""

from __future__ import annotations

import logging

import numpy as np
import pytest

hmmlearn = pytest.importorskip("hmmlearn")

from markov_regime.domain import hmm  # noqa: E402


def _synthetic_returns(n: int = 300, seed: int = 11) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.normal(loc=0.0005, scale=0.01, size=n)


def test_fit_hmm_returns_in_sample_result() -> None:
    returns = _synthetic_returns()

    result = hmm.fit_hmm(returns)

    assert result.in_sample is True
    assert result.hidden_states.shape == (len(returns),)
    assert result.means.shape == (3,)
    assert result.stds.shape == (3,)


def test_hmm_result_is_frozen_dataclass() -> None:
    import dataclasses

    result = hmm.fit_hmm(_synthetic_returns())

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.in_sample = False  # type: ignore[misc]


def test_hmm_specific_errors_logged(caplog: pytest.LogCaptureFixture) -> None:
    """PY-005: a numerical fit failure (NaN input -> ValueError deep inside
    hmmlearn) must be logged server-side via logging.exception (full
    traceback), then re-raised as a specific HMMFitError -- not swallowed by
    a blanket `except Exception` that only shows a one-line UI toast."""
    bad_returns = np.full(50, np.nan)

    with (
        caplog.at_level(logging.ERROR, logger="markov_regime.domain.hmm"),
        pytest.raises(hmm.HMMFitError),
    ):
        hmm.fit_hmm(bad_returns)

    assert any("fit_hmm" in record.message for record in caplog.records)
    assert any(record.exc_info is not None for record in caplog.records)


def test_hmm_fit_error_when_hmmlearn_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulates hmmlearn not being installed (ImportError path) without
    actually uninstalling it: fit_hmm must raise HMMFitError, not let the
    ImportError propagate raw."""
    import builtins

    real_import = builtins.__import__

    def _fake_import(name, *args, **kwargs):
        if name == "hmmlearn" or name.startswith("hmmlearn."):
            raise ImportError("no module named hmmlearn (simulated)")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)

    with pytest.raises(hmm.HMMFitError, match="hmmlearn"):
        hmm.fit_hmm(_synthetic_returns())
