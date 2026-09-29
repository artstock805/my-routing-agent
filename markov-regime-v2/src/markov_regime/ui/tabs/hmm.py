"""HMM tab: optional Gaussian-HMM hidden-state view.

Ported from v1 ``trading-dashboard/app.py``'s ``tab_hmm`` block, with two
defect fixes carried up from ``domain/hmm.py``:

- SEC-007 / PY-005: v1 caught a blanket ``except Exception`` and rendered the
  raw exception text (``st.warning(f"... {e}")``) straight to the UI. Here,
  :func:`markov_regime.domain.hmm.fit_hmm` already logs the real cause
  server-side before raising :class:`HMMFitError`; this tab shows only a
  fixed, generic message -- never ``str(exc)``.
- MLE-8: the hidden-state decode is fit on the *entire* selected date range
  (Baum-Welch + Viterbi use future-relative-to-any-given-day information), so
  it is not a point-in-time trading signal. ``HMMResult.in_sample`` is always
  ``True``; this tab renders that as an explicit, impossible-to-miss caution
  rather than v1's vague "Baum-Welch는 국소최적점에
  수렴할 수 있습니다" note.

Must not import any sibling ``ui/tabs/*`` module.
"""

from __future__ import annotations

import logging

import numpy as np
import streamlit as st

from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.hmm import HMMFitError, fit_hmm
from markov_regime.domain.types import RegimeAnalysis
from markov_regime.ui import charts, theme
from markov_regime.ui.components import box, panel, plot, show

logger = logging.getLogger(__name__)

_STATE_NAMES = ("Bear", "Sideways", "Bull")
_GENERIC_FIT_ERROR_MESSAGE = (
    "HMM 분석을 수행할 수 없습니다 "
    "(hmmlearn 미설치 또는 수치적 오류). 자세한 내용은 서버 로그를 확인하세요."
)


def render(analysis: RegimeAnalysis, cfg: AnalysisConfig, show_hmm: bool) -> None:
    del cfg
    if not show_hmm:
        st.info("좌측 MODEL SETTINGS 에서 'HMM 추가 분석'을 켜세요.")
        return

    returns = analysis.close.pct_change().dropna()
    try:
        with st.spinner("HMM 학습 중 …"):
            result = fit_hmm(returns.to_numpy())
    except HMMFitError:
        logger.info("hmm tab: fit_hmm failed, showing generic message to user")
        st.warning(_GENERIC_FIT_ERROR_MESSAGE)
        return

    order = np.argsort(result.means)
    rank_of = {int(state): rank for rank, state in enumerate(order)}
    prices = analysis.close.loc[returns.index]

    left, right = st.columns([2.6, 1])
    with left, box("hmm", "HIDDEN STATES  ─  GAUSSIAN HMM (3)", theme.MAGENTA):
        plot(charts.hmm_scatter_figure(prices, result.hidden_states, rank_of))
    with right:
        _render_state_panels(result, order, rank_of)


def _render_state_panels(result, order, rank_of) -> None:
    show(
        panel(
            "STATE MEANS (DAILY)",
            theme.MAGENTA,
            _state_mean_rows(result, order),
        )
    )
    current_rank = rank_of[int(result.hidden_states[-1])]
    show(
        panel(
            "CURRENT HIDDEN STATE",
            theme.ORANGE,
            badge=(_STATE_NAMES[current_rank].upper(), theme.REGIME_COLOR[current_rank]),
        )
    )
    st.caption(
        "⚠ in-sample 사후 분석입니다: 전체 구간을 사용해 fit했기 때문에"
        " 실시간 트레이딩 시그널로 쓸 수 없습니다 (기간을 바꾸면"
        " 과거 날짜의 히든 스테이트도 바뀌는 이유).",
    )


def _state_mean_rows(result, order) -> list[tuple[str, str, str]]:
    mean_rows = [
        (_STATE_NAMES[rank], f"{result.means[state] * 100:+.3f}%", theme.REGIME_COLOR[rank])
        for rank, state in enumerate(order)
    ]
    std_rows = [
        (f"sigma {_STATE_NAMES[rank]}", f"{result.stds[state] * 100:.2f}%", theme.DIM)
        for rank, state in enumerate(order)
    ]
    return mean_rows + std_rows
