"""Direction forecast: the odds that the price ends down / flat / up over the
next ``h`` days, conditioned on today's regime label.

See docs/superpowers/specs/2026-10-19-direction-forecast-design.md section 3.
The regime label alone is ~84% sticky day to day (its 20-day windows
overlap), so predicting tomorrow's *label* says little; this module instead
predicts the *price* outcome bucket and always reports it next to the base
rate (the same odds ignoring the regime) and a walk-forward track record.

Point-in-time rule (no look-ahead): a forecast made on day ``t`` only counts
past days ``s`` whose outcome was already settled on ``t``, i.e.
``s + h <= t``. ``point_in_time_probabilities`` enforces this for every day
at once with prefix sums, so the walk-forward track record is O(n).

Pure numpy/pandas: no streamlit/plotly/yfinance imports (enforced by
``tests/test_architecture.py``).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from markov_regime.domain.config import ForecastConfig
from markov_regime.domain.types import ForecastResult, HorizonForecast, TrackRecord

DOWN, FLAT, UP = 0, 1, 2
_N_BUCKETS = 3
_N_STATES = 3

#: Below this many same-regime past days, the UI flags the odds as unreliable.
MIN_SAMPLES = 30
_Z95 = 1.96
_CALIBRATION_BINS = 5
FAN_DAYS = 20
FAN_QUANTILES = (0.10, 0.25, 0.50, 0.75, 0.90)


def flat_band(flat_band_1d: float, horizon: int) -> float:
    """The +/- return that still counts as flat over ``horizon`` days."""
    return flat_band_1d * math.sqrt(horizon)


def forward_buckets(close: pd.Series, horizon: int, band: float) -> pd.Series:
    """Outcome bucket of each day: UP if the return ``horizon`` days later is
    above ``+band``, DOWN if below ``-band``, else FLAT (an exact ``+/-band``
    move is FLAT). The last ``horizon`` days have no outcome yet (NaN)."""
    ret = close.shift(-horizon) / close - 1
    known = ret.notna()
    buckets = pd.Series(np.nan, index=close.index, dtype=float)
    buckets[known] = FLAT
    buckets[known & (ret > band)] = UP
    buckets[known & (ret < -band)] = DOWN
    return buckets


def wilson_interval(k: int, n: int, z: float = _Z95) -> tuple[float, float]:
    """95% Wilson score interval for ``k`` successes out of ``n``."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def _settled_counts(labels: pd.Series, buckets: pd.Series, horizon: int) -> np.ndarray:
    """``counts[t, state, bucket]`` over past days ``s`` with ``s + h <= t``."""
    lab = labels.to_numpy(dtype=float)
    buck = buckets.to_numpy(dtype=float)
    n = len(lab)
    valid = np.flatnonzero(~np.isnan(lab) & ~np.isnan(buck))
    onehot = np.zeros((n, _N_STATES, _N_BUCKETS))
    onehot[valid, lab[valid].astype(int), buck[valid].astype(int)] = 1.0
    prefix = np.cumsum(onehot, axis=0)
    counts = np.zeros_like(prefix)
    if horizon < n:
        counts[horizon:] = prefix[: n - horizon]
    return counts


def point_in_time_probabilities(
    labels: pd.Series, buckets: pd.Series, horizon: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For every day ``t``: the conditional odds given that day's regime, the
    base-rate odds, and the same-regime sample size -- each built only from
    outcomes already settled on ``t``. Rows with no label or no history are
    NaN (sample size 0)."""
    counts = _settled_counts(labels, buckets, horizon)
    lab = labels.to_numpy(dtype=float)
    n_days = len(lab)

    cond = np.full((n_days, _N_BUCKETS), np.nan)
    n_cond = np.zeros(n_days, dtype=int)
    rows = np.flatnonzero(~np.isnan(lab))
    same_regime = counts[rows, lab[rows].astype(int)]
    n_cond[rows] = same_regime.sum(axis=1).astype(int)
    has_history = n_cond[rows] > 0
    cond[rows[has_history]] = same_regime[has_history] / n_cond[rows[has_history], None]

    base_counts = counts.sum(axis=1)
    totals = base_counts.sum(axis=1)
    base = np.full((n_days, _N_BUCKETS), np.nan)
    settled = totals > 0
    base[settled] = base_counts[settled] / totals[settled, None]
    return cond, base, n_cond


def horizon_forecast(
    labels: pd.Series, buckets: pd.Series, horizon: int, band: float
) -> HorizonForecast:
    """The forecast made on the last day (today) for ``horizon`` days ahead."""
    counts = _settled_counts(labels, buckets, horizon)[-1]
    state = int(labels.iloc[-1])
    same_regime = counts[state]
    n = int(same_regime.sum())
    n_total = int(counts.sum())
    probs = same_regime / n if n else np.full(_N_BUCKETS, np.nan)
    base = counts.sum(axis=0) / n_total if n_total else np.full(_N_BUCKETS, np.nan)
    return HorizonForecast(
        horizon=horizon,
        band=band,
        state=state,
        probs=tuple(float(p) for p in probs),
        base=tuple(float(b) for b in base),
        n=n,
        n_total=n_total,
        ci=tuple(wilson_interval(int(k), n) for k in same_regime),
        low_sample=n < MIN_SAMPLES,
    )


def _scores(pred: np.ndarray, ref: np.ndarray, actual: np.ndarray) -> dict[str, float]:
    """Hit rates and Brier scores of ``pred`` vs the base-rate ``ref``."""
    if len(actual) == 0:
        return dict.fromkeys(("hit", "base_hit", "brier", "base_brier", "skill"), math.nan)
    truth = np.eye(_N_BUCKETS)[actual]
    brier = float(np.mean(np.sum((pred - truth) ** 2, axis=1)))
    base_brier = float(np.mean(np.sum((ref - truth) ** 2, axis=1)))
    return {
        "hit": float(np.mean(pred.argmax(axis=1) == actual)),
        "base_hit": float(np.mean(ref.argmax(axis=1) == actual)),
        "brier": brier,
        "base_brier": base_brier,
        "skill": 1 - brier / base_brier if base_brier > 0 else math.nan,
    }


def track_record(
    labels: pd.Series, buckets: pd.Series, horizon: int, min_train: int
) -> TrackRecord:
    """Walk-forward accuracy: every day from ``min_train`` days after the
    first label whose outcome is known, scored against the base rate --
    over all those days, and again over only the days in today's regime."""
    cond, base, n_cond = point_in_time_probabilities(labels, buckets, horizon)
    lab = labels.to_numpy(dtype=float)
    buck = buckets.to_numpy(dtype=float)
    labelled = np.flatnonzero(~np.isnan(lab))
    start = labelled[0] + min_train if len(labelled) else len(lab)
    state = int(lab[-1]) if len(lab) and not np.isnan(lab[-1]) else -1

    eligible = (~np.isnan(lab)) & (~np.isnan(buck)) & (n_cond > 0) & ~np.isnan(base[:, 0])
    eligible[:start] = False
    if not eligible.any():
        return _empty_track_record(horizon, state)

    pred, ref = cond[eligible], base[eligible]
    actual = buck[eligible].astype(int)
    overall = _scores(pred, ref, actual)
    in_regime = lab[eligible] == state
    regime = _scores(pred[in_regime], ref[in_regime], actual[in_regime])
    return TrackRecord(
        horizon=horizon,
        n_evaluated=int(eligible.sum()),
        hit_rate=overall["hit"],
        base_hit_rate=overall["base_hit"],
        brier=overall["brier"],
        base_brier=overall["base_brier"],
        skill=overall["skill"],
        calibration=_calibration_table(pred[:, UP], actual == UP),
        regime_state=state,
        regime_n=int(in_regime.sum()),
        regime_hit_rate=regime["hit"],
        regime_base_hit_rate=regime["base_hit"],
        regime_skill=regime["skill"],
    )


def _empty_track_record(horizon: int, state: int) -> TrackRecord:
    return TrackRecord(
        regime_state=state,
        horizon=horizon,
        n_evaluated=0,
        hit_rate=math.nan,
        base_hit_rate=math.nan,
        brier=math.nan,
        base_brier=math.nan,
        skill=math.nan,
        calibration=_calibration_table(np.array([]), np.array([], dtype=bool)),
    )


def _calibration_table(p_up: np.ndarray, went_up: np.ndarray) -> pd.DataFrame:
    """Bin the predicted "up" odds into equal-width bins and compare each
    bin's average prediction with how often the price actually went up."""
    bins = np.minimum((p_up * _CALIBRATION_BINS).astype(int), _CALIBRATION_BINS - 1)
    rows = []
    for b in range(_CALIBRATION_BINS):
        in_bin = bins == b
        n = int(in_bin.sum())
        rows.append(
            {
                "bin_low": b / _CALIBRATION_BINS,
                "bin_high": (b + 1) / _CALIBRATION_BINS,
                "n": n,
                "predicted": float(p_up[in_bin].mean()) if n else math.nan,
                "actual": float(went_up[in_bin].mean()) if n else math.nan,
            }
        )
    return pd.DataFrame(rows)


def price_fan(
    close: pd.Series, labels: pd.Series, state: int, days: int = FAN_DAYS
) -> pd.DataFrame:
    """Quantiles of the ``k``-day forward return (k = 1..days) over past days
    in regime ``state``, plus the base-rate 10/90% band. Only returns already
    realized by the last bar exist, so this is point-in-time by construction."""
    lab = labels.reindex(close.index)
    names = [f"q{round(q * 100)}" for q in FAN_QUANTILES]
    rows = []
    for k in range(1, days + 1):
        ret = close.shift(-k) / close - 1
        cond = ret[(lab == state) & ret.notna()].to_numpy()
        base = ret[lab.notna() & ret.notna()].to_numpy()
        row = dict(zip(names, _quantiles(cond, FAN_QUANTILES), strict=True))
        row["base_q10"], row["base_q90"] = _quantiles(base, (0.10, 0.90))
        row["n"] = len(cond)
        rows.append(row)
    return pd.DataFrame(rows, index=pd.RangeIndex(1, days + 1, name="days"))


def _quantiles(values: np.ndarray, qs: tuple[float, ...]) -> list[float]:
    if len(values) == 0:
        return [math.nan] * len(qs)
    return [float(v) for v in np.quantile(values, qs)]


def _days_in_state(labels: pd.Series) -> int:
    lab = labels.dropna().to_numpy()
    if len(lab) == 0:
        return 0
    changes = np.flatnonzero(lab != lab[-1])
    return len(lab) - (changes[-1] + 1 if len(changes) else 0)


def build_forecast(
    close: pd.Series, labels: pd.Series, cfg: ForecastConfig, min_train: int
) -> ForecastResult:
    """All horizons' forecasts, track records, and the price fan for the last
    bar of ``close``. ``labels`` may be shorter than ``close`` (warm-up rows
    dropped); it is aligned to ``close``'s index here."""
    lab = labels.reindex(close.index).astype(float)
    forecasts, records = [], []
    for h in cfg.horizons:
        band = flat_band(cfg.flat_band_1d, h)
        buckets = forward_buckets(close, h, band)
        forecasts.append(horizon_forecast(lab, buckets, h, band))
        records.append(track_record(lab, buckets, h, min_train))
    state = int(lab.iloc[-1])
    return ForecastResult(
        as_of=close.index[-1],
        last_close=float(close.iloc[-1]),
        state=state,
        days_in_state=_days_in_state(lab),
        horizons=tuple(forecasts),
        track=tuple(records),
        fan=price_fan(close, lab, state, FAN_DAYS),
    )
