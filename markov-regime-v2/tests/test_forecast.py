"""domain/forecast.py: point-in-time "direction forecast" -- the odds that the
price ends up / flat / down over the next h days, conditioned on today's
regime, plus a walk-forward track record and a forward price fan.

See docs/superpowers/specs/2026-10-19-direction-forecast-design.md section 3.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain import forecast
from markov_regime.domain.config import ForecastConfig
from markov_regime.domain.regime import label_regimes

DOWN, FLAT, UP = 0, 1, 2

# Hand-checked example (h=1): bucket[s] is the outcome of day s -> s+1, so the
# last day has no outcome yet.
_LABELS = pd.Series([0, 0, 2, 2, 0, 2, 2, 0], dtype=float)
_BUCKETS = pd.Series([2, 1, 0, 2, 2, 1, 0, np.nan])


def test_flat_band_scales_with_square_root_of_horizon() -> None:
    assert forecast.flat_band(0.005, 1) == pytest.approx(0.005)
    assert forecast.flat_band(0.005, 4) == pytest.approx(0.01)
    assert forecast.flat_band(0.005, 20) == pytest.approx(0.005 * math.sqrt(20))


def test_forward_buckets_classifies_up_flat_down_and_leaves_tail_unknown() -> None:
    close = pd.Series([100.0, 101.0, 100.5, 100.5, 99.0])

    buckets = forecast.forward_buckets(close, horizon=1, band=0.005)

    assert buckets.iloc[:4].tolist() == [UP, FLAT, FLAT, DOWN]
    assert math.isnan(buckets.iloc[4])


def test_forward_buckets_exact_band_is_flat() -> None:
    close = pd.Series([100.0, 100.5, 99.5])
    band = 100.5 / 100.0 - 1  # the exact +band move

    buckets = forecast.forward_buckets(close, horizon=1, band=band)

    assert buckets.iloc[0] == FLAT


def test_forward_buckets_uses_horizon_days_ahead() -> None:
    close = pd.Series([100.0, 100.0, 103.0, 100.0])

    buckets = forecast.forward_buckets(close, horizon=2, band=0.01)

    assert buckets.iloc[0] == UP  # 100 -> 103
    assert buckets.iloc[1] == FLAT  # 100 -> 100
    assert buckets.iloc[2:].isna().all()


def test_wilson_interval_matches_known_value() -> None:
    lo, hi = forecast.wilson_interval(5, 10)

    assert lo == pytest.approx(0.2366, abs=1e-4)
    assert hi == pytest.approx(0.7634, abs=1e-4)


def test_wilson_interval_with_no_samples_is_full_range() -> None:
    assert forecast.wilson_interval(0, 0) == (0.0, 1.0)


def test_horizon_forecast_uses_only_settled_outcomes_for_todays_regime() -> None:
    result = forecast.horizon_forecast(_LABELS, _BUCKETS, horizon=1, band=0.005)

    # today's regime is Bear (0); Bear days with a settled outcome: s=0,1,4
    assert result.state == 0
    assert result.n == 3
    assert result.probs == pytest.approx((0.0, 1 / 3, 2 / 3))
    assert result.base == pytest.approx((2 / 7, 2 / 7, 3 / 7))
    assert result.n_total == 7
    assert result.low_sample is True
    assert len(result.ci) == 3


def test_horizon_forecast_with_no_matching_history_returns_nan_probs() -> None:
    labels = pd.Series([0.0, 0.0, 2.0])
    buckets = pd.Series([1.0, 2.0, np.nan])

    result = forecast.horizon_forecast(labels, buckets, horizon=1, band=0.005)

    assert result.n == 0
    assert all(math.isnan(p) for p in result.probs)
    assert result.low_sample is True


def test_track_record_matches_hand_computation() -> None:
    record = forecast.track_record(_LABELS, _BUCKETS, horizon=1, min_train=0)

    # evaluated days: t=1,3,4,5,6 (t=0 and t=2 have no same-regime history,
    # t=7 has no outcome yet)
    assert record.n_evaluated == 5
    assert record.hit_rate == pytest.approx(1 / 5)  # only t=6
    assert record.base_hit_rate == pytest.approx(1 / 5)  # only t=4
    brier = (2 + 2 + 0.5 + 1.5 + 2 / 3) / 5
    base_brier = (2 + 2 / 3 + 3 / 8 + 26 / 25 + 19 / 18) / 5
    assert record.brier == pytest.approx(brier)
    assert record.base_brier == pytest.approx(base_brier)
    assert record.skill == pytest.approx(1 - brier / base_brier)


def test_track_record_scores_days_in_todays_regime_separately() -> None:
    record = forecast.track_record(_LABELS, _BUCKETS, horizon=1, min_train=0)

    # today's regime is Bear (0); evaluated Bear days: t=1 and t=4
    assert record.regime_state == 0
    assert record.regime_n == 2
    assert record.regime_hit_rate == pytest.approx(0.0)
    assert record.regime_base_hit_rate == pytest.approx(0.5)  # t=4 base picked up
    brier, base_brier = (2 + 0.5) / 2, (2 + 3 / 8) / 2
    assert record.regime_skill == pytest.approx(1 - brier / base_brier)


def test_track_record_regime_scores_are_nan_without_regime_days() -> None:
    record = forecast.track_record(_LABELS, _BUCKETS, horizon=1, min_train=100)

    assert record.regime_n == 0
    assert math.isnan(record.regime_skill)


def test_track_record_starts_after_min_train() -> None:
    record = forecast.track_record(_LABELS, _BUCKETS, horizon=1, min_train=4)

    assert record.n_evaluated == 3  # t=4,5,6


def test_track_record_calibration_bins_predicted_up_probability() -> None:
    record = forecast.track_record(_LABELS, _BUCKETS, horizon=1, min_train=0)
    cal = record.calibration.set_index("bin_low")

    assert list(cal.index) == pytest.approx([0.0, 0.2, 0.4, 0.6, 0.8])
    assert cal["n"].tolist() == [1, 1, 2, 0, 1]
    assert cal.loc[0.0, "actual"] == pytest.approx(1.0)  # t=3 went up
    assert cal.loc[0.4, "predicted"] == pytest.approx(0.5)
    assert cal.loc[0.4, "actual"] == pytest.approx(0.5)
    assert math.isnan(cal.loc[0.6, "actual"])
    assert cal.loc[0.8, "actual"] == pytest.approx(0.0)


def test_track_record_with_nothing_to_evaluate_is_nan() -> None:
    record = forecast.track_record(_LABELS, _BUCKETS, horizon=1, min_train=100)

    assert record.n_evaluated == 0
    assert math.isnan(record.hit_rate)
    assert math.isnan(record.skill)


def test_point_in_time_probabilities_ignore_later_prices(gbm_close: pd.Series) -> None:
    """Changing prices after day k must not change any prediction made on or
    before day k (no look-ahead)."""
    k, h, band = 200, 5, forecast.flat_band(0.005, 5)
    altered = gbm_close.copy()
    altered.iloc[k + 1 :] = altered.iloc[k + 1 :] * 1.5

    def predictions(close: pd.Series) -> np.ndarray:
        labels = label_regimes(close, 20, 0.02).reindex(close.index)
        buckets = forecast.forward_buckets(close, h, band)
        cond, _base, _n = forecast.point_in_time_probabilities(labels, buckets, h)
        return cond[: k + 1]

    np.testing.assert_array_equal(predictions(gbm_close), predictions(altered))


def test_price_fan_quantiles_are_ordered_and_cover_twenty_days(gbm_close: pd.Series) -> None:
    labels = label_regimes(gbm_close, 20, 0.02).reindex(gbm_close.index)

    fan = forecast.price_fan(gbm_close, labels, state=int(labels.iloc[-1]), days=20)

    assert list(fan.index) == list(range(1, 21))
    quantile_cols = ["q10", "q25", "q50", "q75", "q90"]
    ordered = fan[quantile_cols].diff(axis=1).iloc[:, 1:].dropna()
    assert (ordered >= 0).all().all()
    assert {"base_q10", "base_q90"} <= set(fan.columns)
    assert (fan["base_q10"] <= fan["base_q90"]).all()


def test_build_forecast_returns_one_entry_per_horizon(gbm_close: pd.Series) -> None:
    labels = label_regimes(gbm_close, 20, 0.02)

    result = forecast.build_forecast(gbm_close, labels, ForecastConfig(), min_train=100)

    assert [h.horizon for h in result.horizons] == [1, 5, 20]
    assert [t.horizon for t in result.track] == [1, 5, 20]
    assert result.as_of == gbm_close.index[-1]
    assert result.last_close == pytest.approx(float(gbm_close.iloc[-1]))
    assert result.state == int(labels.iloc[-1])
    assert result.days_in_state >= 1
    assert len(result.fan) == 20
    for h in result.horizons:
        if h.n:
            assert sum(h.probs) == pytest.approx(1.0)
