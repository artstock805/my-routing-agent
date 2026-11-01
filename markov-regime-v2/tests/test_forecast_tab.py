"""FORECAST tab: probability cards, track-record table, and the two pure
Plotly figures (forward price fan, calibration) -- all testable without a
running Streamlit app."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

pytest.importorskip("streamlit")

from markov_regime.domain.types import HorizonForecast, TrackRecord  # noqa: E402
from markov_regime.ui import charts  # noqa: E402
from markov_regime.ui.tabs import forecast as forecast_tab  # noqa: E402


def _calibration(predicted_up: float = 0.5, actual_up: float = 0.5) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "bin_low": [0.0, 0.2, 0.4, 0.6, 0.8],
            "bin_high": [0.2, 0.4, 0.6, 0.8, 1.0],
            "n": [0, 0, 10, 0, 0],
            "predicted": [math.nan, math.nan, predicted_up, math.nan, math.nan],
            "actual": [math.nan, math.nan, actual_up, math.nan, math.nan],
        }
    )


def _horizon(**overrides) -> HorizonForecast:
    fields = dict(
        horizon=1,
        band=0.005,
        state=0,
        probs=(0.307, 0.252, 0.441),
        base=(0.210, 0.500, 0.289),
        n=440,
        n_total=2491,
        ci=((0.26, 0.35), (0.21, 0.29), (0.39, 0.49)),
        low_sample=False,
    )
    return HorizonForecast(**{**fields, **overrides})


def _track(**overrides) -> TrackRecord:
    fields = dict(
        horizon=1,
        n_evaluated=2000,
        hit_rate=0.52,
        base_hit_rate=0.50,
        brier=0.60,
        base_brier=0.62,
        skill=0.032,
        calibration=_calibration(),
        regime_state=0,
        regime_n=439,
        regime_hit_rate=0.44,
        regime_base_hit_rate=0.29,
        regime_skill=0.187,
    )
    return TrackRecord(**{**fields, **overrides})


def _fan(days: int = 20) -> pd.DataFrame:
    k = np.arange(1, days + 1)
    spread = 0.01 * np.sqrt(k)
    return pd.DataFrame(
        {
            "q10": -1.3 * spread,
            "q25": -0.7 * spread,
            "q50": 0.001 * k,
            "q75": 0.7 * spread,
            "q90": 1.3 * spread,
            "base_q10": -1.2 * spread,
            "base_q90": 1.2 * spread,
            "n": 100,
        },
        index=pd.RangeIndex(1, days + 1, name="days"),
    )


def test_card_shows_each_bucket_with_percent_and_delta_vs_base() -> None:
    html = forecast_tab.forecast_card_html(_horizon(), _track())

    assert "내일 (1일)" in html
    assert "오름" in html and "44.1%" in html and "+15.2%p" in html
    assert "횡보" in html and "25.2%" in html and "−24.8%p" in html
    assert "내림" in html and "30.7%" in html
    assert "±0.50%" in html
    assert "440" in html


def test_card_shows_skill_within_todays_regime() -> None:
    html = forecast_tab.forecast_card_html(_horizon(), _track())

    assert "하락장일 때만" in html
    assert "+18.7%" in html
    assert "439" in html


def test_card_dims_regime_skill_when_few_regime_days() -> None:
    html = forecast_tab.forecast_card_html(_horizon(), _track(regime_n=12))

    assert "하락장일 때만" in html
    assert "표본 적음" in html


def test_card_flags_low_sample_and_no_skill() -> None:
    html = forecast_tab.forecast_card_html(_horizon(n=12, low_sample=True), _track(skill=-0.05))

    assert "표본 부족" in html
    assert "평소 비율보다 나은 예보가 아니었습니다" in html


def test_card_without_history_shows_dashes_not_numbers() -> None:
    nan3 = (math.nan, math.nan, math.nan)
    html = forecast_tab.forecast_card_html(
        _horizon(n=0, probs=nan3, low_sample=True), _track(n_evaluated=0, skill=math.nan)
    )

    assert "—" in html
    assert "nan" not in html.lower()


def test_track_table_has_one_row_per_horizon_in_percent() -> None:
    table = forecast_tab.track_table((_track(horizon=1), _track(horizon=5, hit_rate=0.4)))

    assert list(table["기간"]) == ["내일 (1일)", "1주 (5일)"]
    assert table.loc[1, "적중률"] == "40.0%"
    assert table.loc[0, "개선도"] == "+3.2%"
    assert table.loc[0, "현재 국면 개선도"] == "+18.7%"
    assert table.loc[0, "현재 국면 일수"] == 439


def test_forecast_fan_figure_extends_twenty_days_past_last_close() -> None:
    history = pd.Series(
        np.linspace(90, 100, 60), index=pd.bdate_range("2026-07-01", periods=60)
    )

    fig = charts.forecast_fan_figure(history, _fan(), last_close=100.0)

    assert isinstance(fig, go.Figure)
    future_x = fig.data[-1].x
    assert len(future_x) == 21  # today + 20 trading days
    assert pd.Timestamp(future_x[0]) == history.index[-1]
    median = next(t for t in fig.data if t.name == "중앙값")
    assert median.y[-1] == pytest.approx(100.0 * (1 + 0.02))


def test_calibration_figure_has_diagonal_plus_one_trace_per_horizon() -> None:
    track = (_track(horizon=1), _track(horizon=5), _track(horizon=20))

    fig = charts.calibration_figure(track)

    assert len(fig.data) == 1 + len(track)


# --- paper-ledger record box -------------------------------------------------


def _result_for_record():
    from test_ledger import _forecast

    return _forecast()


def test_follow_text_lists_one_and_five_day_decisions() -> None:
    text = forecast_tab.follow_text(_result_for_record())

    assert text == "예보 따라하기: 1일 매수 · 5일 매도"


def test_record_header_shows_ticker_close_and_regime() -> None:
    html = forecast_tab.record_header_html(_result_for_record(), "SPY")

    assert "SPY" in html and "2026-01-02" in html and "$123.45" in html
    assert "상승장" in html and "4일째" in html
