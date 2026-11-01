"""FORECAST tab (the main tab): odds that the price ends up / flat / down
1, 5 and 20 trading days from today, each next to its base rate, plus the
walk-forward track record, a calibration chart, and the forward price fan.

See docs/superpowers/specs/2026-10-19-direction-forecast-design.md section 4.

Must not import any sibling ``ui/tabs/*`` module.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import pandas as pd
import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.forecast import DOWN, FLAT, MIN_SAMPLES, UP
from markov_regime.domain.ledger import follow_action
from markov_regime.domain.types import ForecastResult, HorizonForecast, RegimeAnalysis, TrackRecord
from markov_regime.ui import charts, ledger_actions, theme
from markov_regime.ui.components import box, esc, plot, show

_HORIZON_NAMES = {1: "내일 (1일)", 5: "1주 (5일)", 20: "1개월 (20일)"}
_REGIME_KO = {0: "하락장", 1: "횡보장", 2: "상승장"}
#: (bucket, label, color) in reading order: up first.
_BUCKET_ROWS = ((UP, "오름", theme.GREEN), (FLAT, "횡보", "#a3a3a3"), (DOWN, "내림", theme.RED))
#: A conditional-vs-base gap at least this large (in %p) is highlighted.
_NOTABLE_DELTA_PP = 5.0
_FAN_HISTORY_DAYS = 60
_MINUS = "−"

_TRACK_NOTE = (
    "적중률: 가장 높은 확률을 고른 예보가 실제로 맞은 비율. "
    "기준 적중률: 국면을 무시하고 평소 비율로 골랐을 때. "
    "개선도: 확률의 정확도(Brier 점수)가 평소 비율보다 얼마나 나은지 — 0보다 커야 의미가 있습니다. "
    "모든 날짜는 그날까지 확정된 데이터로만 다시 예보해서 채점했습니다."
)
_DISCLAIMER = (
    "※ 과거에 같은 국면이었던 날들의 실제 결과 비율입니다. 날짜가 겹치는 표본이라 실제 불확실성은 "
    "표시보다 큽니다. 투자 권유가 아닌 참고 정보입니다."
)


def horizon_label(horizon: int) -> str:
    return _HORIZON_NAMES.get(horizon, f"{horizon}일 뒤")


def _signed(value: float, suffix: str) -> str:
    sign = "+" if value >= 0 else _MINUS
    return f"{sign}{abs(value):.1f}{suffix}"


def _pct(value: float) -> str:
    return "—" if math.isnan(value) else f"{value * 100:.1f}%"


def _stacked_bar_html(probs: Sequence[float]) -> str:
    if any(math.isnan(p) for p in probs):
        return '<div style="height:10px;background:#1c1c1c;margin:.4rem 0"></div>'
    segments = "".join(
        f'<i style="display:block;width:{probs[bucket] * 100:.1f}%;background:{color}"></i>'
        for bucket, _label, color in _BUCKET_ROWS
    )
    return f'<div style="display:flex;height:10px;margin:.4rem 0">{segments}</div>'


def _bucket_row_html(hf: HorizonForecast, bucket: int, label: str, color: str, top: bool) -> str:
    p, base = hf.probs[bucket], hf.base[bucket]
    if math.isnan(p):
        value, delta, delta_color = "—", "", theme.DIM
    else:
        gap = (p - base) * 100
        value, delta = _pct(p), _signed(gap, "%p")
        notable = abs(gap) >= _NOTABLE_DELTA_PP and not hf.low_sample
        delta_color = (theme.GREEN if gap > 0 else theme.RED) if notable else theme.DIM
    weight = "700" if top else "400"
    return (
        f'<div class="kv"><span style="color:{color}">{esc(label)}</span>'
        f'<b style="color:#fff;font-weight:{weight}">{esc(value)}'
        f' <span style="color:{delta_color};font-weight:400;text-transform:none">'
        f"{esc(delta)}</span></b></div>"
    )


def _track_line_html(tr: TrackRecord) -> str:
    if tr.n_evaluated == 0:
        return f'<div style="color:{theme.DIM};font-size:.75rem">적중 기록 없음</div>'
    return (
        f'<div style="color:{theme.DIM};font-size:.75rem;margin-top:.3rem">'
        f"전체 기간: 적중 {_pct(tr.hit_rate)} · 평소로 찍으면 {_pct(tr.base_hit_rate)}"
        f" · 개선도 {esc(_signed(tr.skill * 100, '%'))}</div>"
        f"{_regime_track_line_html(tr)}"
    )


def _regime_track_line_html(tr: TrackRecord) -> str:
    """The same scores over past days in today's regime only."""
    if tr.regime_n == 0 or math.isnan(tr.regime_skill):
        return ""
    few = tr.regime_n < MIN_SAMPLES
    skill_color = theme.GREEN if tr.regime_skill > 0 else theme.RED
    color = theme.DIM if few else skill_color
    note = " · 표본 적음" if few else ""
    regime = _REGIME_KO.get(tr.regime_state, "현재 국면")
    return (
        f'<div style="color:{theme.DIM};font-size:.75rem">'
        f"{esc(regime)}일 때만: 적중 {_pct(tr.regime_hit_rate)} · 평소로 찍으면 "
        f"{_pct(tr.regime_base_hit_rate)} · 개선도 "
        f'<b style="color:{color}">{esc(_signed(tr.regime_skill * 100, "%"))}</b>'
        f" ({tr.regime_n:,}일{note})</div>"
    )


def _warnings_html(hf: HorizonForecast, tr: TrackRecord) -> str:
    notes = []
    if hf.low_sample:
        notes.append(f"표본 부족 ({hf.n}일) — 확률을 믿기 어렵습니다")
    if tr.n_evaluated and not math.isnan(tr.skill) and tr.skill <= 0:
        notes.append("이 종목·설정에서는 평소 비율보다 나은 예보가 아니었습니다")
    return "".join(
        f'<div style="color:{theme.YELLOW};font-size:.75rem;margin-top:.2rem">⚠ {esc(n)}</div>'
        for n in notes
    )


def forecast_card_html(hf: HorizonForecast, tr: TrackRecord) -> str:
    """One horizon's card: stacked bar, up/flat/down odds with the gap to the
    base rate, sample size, track-record line, and warnings."""
    top = -1 if any(math.isnan(p) for p in hf.probs) else max(range(3), key=lambda b: hf.probs[b])
    rows = "".join(
        _bucket_row_html(hf, bucket, label, color, bucket == top)
        for bucket, label, color in _BUCKET_ROWS
    )
    meta = f"횡보 범위 ±{hf.band * 100:.2f}% · 같은 국면 표본 {hf.n:,}일"
    return (
        f'<div class="pnl"><div class="pnl-h" style="color:{theme.ORANGE}">'
        f"{esc(horizon_label(hf.horizon))}</div>"
        f'<div style="color:{theme.DIM};font-size:.75rem">{esc(meta)}</div>'
        f"{_stacked_bar_html(hf.probs)}{rows}{_track_line_html(tr)}{_warnings_html(hf, tr)}</div>"
    )


def track_table(track: Sequence[TrackRecord]) -> pd.DataFrame:
    """Per-horizon walk-forward scores, formatted for display."""
    return pd.DataFrame(
        [
            {
                "기간": horizon_label(tr.horizon),
                "평가 일수": tr.n_evaluated,
                "적중률": _pct(tr.hit_rate),
                "기준 적중률": _pct(tr.base_hit_rate),
                "개선도": "—" if math.isnan(tr.skill) else _signed(tr.skill * 100, "%"),
                "현재 국면 일수": tr.regime_n,
                "현재 국면 개선도": "—"
                if math.isnan(tr.regime_skill)
                else _signed(tr.regime_skill * 100, "%"),
            }
            for tr in track
        ]
    )


def _header_html(result: ForecastResult, ticker: str) -> str:
    regime = _REGIME_KO.get(result.state, "—")
    color = theme.REGIME_COLOR.get(result.state, theme.TEXT)
    return (
        f'<div class="pnl"><div class="kv"><span>오늘 기준 · {esc(ticker)} · '
        f"{result.as_of:%Y-%m-%d} 종가 ${result.last_close:,.2f}</span>"
        f'<b style="color:{color}">현재 국면 {esc(regime)} ({result.days_in_state}일째)</b>'
        "</div></div>"
    )


#: Horizons whose forecast-following decision is shown next to the record buttons.
_FOLLOW_HORIZONS = (1, 5)
_RECORD_ACTIONS = (("buy", "매수 기록"), ("sell", "매도 기록"), ("hold", "관망 기록"))


def follow_text(result: ForecastResult) -> str:
    """What following the forecast would mean today, for 1 and 5 days."""
    parts = [
        f"{hf.horizon}일 {ledger_actions.ACTION_KO[follow_action(hf.probs)]}"
        for hf in result.horizons
        if hf.horizon in _FOLLOW_HORIZONS
    ]
    return "예보 따라하기: " + " · ".join(parts)


def record_header_html(result: ForecastResult, ticker: str) -> str:
    regime = _REGIME_KO.get(result.state, "—")
    return (
        f'<div style="color:{theme.DIM};font-size:.8rem;margin-bottom:.3rem">'
        f"기준: {esc(ticker)} · {result.as_of:%Y-%m-%d} 종가 ${result.last_close:,.2f} · "
        f"{esc(regime)} ({result.days_in_state}일째)</div>"
    )


def _render_record_box(result: ForecastResult, cfg: AnalysisConfig) -> None:
    with box("fc_record", "오늘 판단 기록", theme.GREEN):
        flash = ledger_actions.pop_flash(st.session_state)
        if flash is not None:
            (st.success if flash[0] == "success" else st.warning)(flash[1])
        show(record_header_html(result, cfg.ticker))
        st.text_input("메모 (선택)", key=ledger_actions.NOTE_KEY, max_chars=200)
        cols = st.columns([1, 1, 1, 2.4], vertical_alignment="center")
        for col, (action, label) in zip(cols, _RECORD_ACTIONS, strict=False):
            col.button(
                label, key=f"ledger_record_{action}", width="stretch",
                on_click=ledger_actions.record_decision,
                args=(
                    st.session_state, ledger_actions.get_store(), cfg.ticker, result, action,
                    cfg.portfolio.fee_bps, cfg.forecast.flat_band_1d,
                ),
            )
        cols[3].caption(follow_text(result))


def render(analysis: RegimeAnalysis, cfg: AnalysisConfig) -> None:
    result = analysis.forecast
    if result is None:
        st.info("예보를 계산할 데이터가 없습니다.")
        return

    show(_header_html(result, cfg.ticker))
    for col, hf, tr in zip(
        st.columns(len(result.horizons)), result.horizons, result.track, strict=True
    ):
        with col:
            show(forecast_card_html(hf, tr))

    with box("fc_fan", f"앞으로 {len(result.fan)}거래일 가격 범위 (현재 국면 기준)", theme.CYAN):
        history = analysis.close.iloc[-_FAN_HISTORY_DAYS:]
        plot(charts.forecast_fan_figure(history, result.fan, result.last_close), key="forecast_fan")

    left, right = st.columns([1.3, 1])
    with left, box("fc_track", "적중 기록", theme.ORANGE):
        st.dataframe(track_table(result.track), hide_index=True, width="stretch")
        st.caption(_TRACK_NOTE)
    with right, box("fc_cal", "보정: 예보한 오름 확률 vs 실제", theme.PURPLE):
        plot(charts.calibration_figure(result.track), key="forecast_calibration")

    _render_record_box(result, cfg)
    st.caption(_DISCLAIMER)
