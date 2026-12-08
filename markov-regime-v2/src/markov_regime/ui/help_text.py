"""Click-to-open explanations for the MODEL SETTINGS sidebar.

``app._read_sidebar`` renders one ⓘ popover per control (keyed by
``SETTING_KEYS``, in sidebar order) plus a ``GUIDE`` popover at the top.
Kept out of ``app.py`` so the entrypoint stays thin (docs/audit_v1.md
PY-009) and the copy can be edited without touching layout code.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class HelpEntry:
    title: str
    body: str  # Markdown


_ENTRIES: dict[str, HelpEntry] = {
    "years": HelpEntry(
        "데이터 기간 (년)",
        "Yahoo Finance에서 가져올 **가격 데이터 길이**입니다.\n\n"
        "- 길수록 폭락장·강세장 등 여러 국면이 확률표에 반영돼 **안정적**\n"
        "- 너무 길면 지금과 다른 옛 시장 구조까지 섞임\n"
        "- 너무 짧으면 최소 학습 기간(약 1년)을 빼고 남는 **백테스트 기간이 부족**\n\n"
        "상장 기간이 짧은 종목은 실제 상장 이후 데이터만 받아집니다.",
    ),
    "window": HelpEntry(
        "롤링 윈도우 (거래일)",
        "국면을 판정할 때 **최근 몇 거래일 수익률**을 볼지 정합니다 (20 ≈ 한 달).\n\n"
        "- **짧게 (5–10)**: 반응 빠름, 대신 잡음에 흔들려 거래·수수료 증가\n"
        "- **길게 (60–120)**: 큰 추세만 포착, 대신 전환 신호가 늦음\n\n"
        "이 전략의 약점인 *신호 지연*을 가장 크게 좌우하는 값입니다.",
    ),
    "threshold": HelpEntry(
        "레짐 임계값",
        "윈도우 수익률이 **+임계값 초과 → Bull**, **−임계값 미만 → Bear**, "
        "그 사이는 **Sideways** 입니다. (0.020 = 2%)\n\n"
        "- 작게: Sideways가 거의 사라지고 작은 움직임도 Bull/Bear로 판정\n"
        "- 크게: 큰 추세만 Bull/Bear\n\n"
        "**종목 변동성에 맞추세요** — 지수·대형주 2%, 변동성 큰 주식 4–5%, "
        "코인 5–10%.",
    ),
    "min_train": HelpEntry(
        "최소 학습 기간 (거래일)",
        "백테스트 시작 전, **확률표만 만들고 매매하지 않는 초기 기간**입니다 "
        "(252 ≈ 1년).\n\n"
        "- 짧으면 초반 확률표가 적은 표본이라 불안정\n"
        "- 길면 신뢰도는 오르지만 실제 매매 기간이 줄어듦\n\n"
        "⚠ **롤링 윈도우보다 커야** 합니다 (아니면 오류 표시).",
    ),
    "initial_cash": HelpEntry(
        "초기 자본금 ($)",
        "모의거래의 **시작 금액**입니다. 매 진입 시 전액을 투자합니다 (레버리지 없음).\n\n"
        "수익률·Sharpe·MDD 같은 **비율 지표는 변하지 않고**, 자산 곡선과 "
        "거래 로그의 금액만 비례해서 바뀝니다.",
    ),
    "fee_bps": HelpEntry(
        "수수료 (bps)",
        "거래할 때마다 거래 금액에서 떼는 **비용**입니다. 1bps = 0.01%, "
        "10bps = 0.1%.\n\n"
        "- 거래가 잦은 설정(짧은 윈도우, Long/Short)일수록 영향이 큼\n"
        "- 0으로 두면 결과가 **과대평가**됨\n\n"
        "증권사 수수료·환전·슬리피지를 감안하면 **10–30bps**가 현실적입니다.",
    ),
    "n_step": HelpEntry(
        "n-step 전이행렬 (n)",
        "**n거래일 뒤** 각 국면일 확률을 계산할 때의 n입니다.\n\n"
        "- OVERVIEW의 *n-STEP OUTLOOK*과 TRANSITION 탭의 *n-STEP 행렬*에만 사용\n"
        "- **매매 신호에는 영향 없음** (매매는 항상 1일 뒤 확률 기준)\n\n"
        "n을 키울수록 확률이 장기 비율(STATIONARY π)에 수렴합니다 — 먼 미래일수록 "
        "현재 국면 정보가 사라진다는 뜻입니다.",
    ),
    "flat_band": HelpEntry(
        "횡보 범위 (하루 기준, %)",
        "FORECAST 탭에서 가격이 이 범위 안에서 움직이면 **횡보**, "
        "넘으면 **오름/내림**으로 셉니다.\n\n"
        "- 기간이 길수록 √기간만큼 넓어짐: 0.5%면 1일 ±0.5%, 5일 ±1.1%, 20일 ±2.2%\n"
        "- 변동성이 큰 종목(코인, 소형 성장주)은 **1~2%**로 올려야 횡보가 의미 있게 잡힘\n"
        "- 너무 작으면 거의 모든 날이 오름/내림, 너무 크면 거의 모든 날이 횡보\n\n"
        "매매 신호와 백테스트에는 영향이 없습니다.",
    ),
    "pos_mode": HelpEntry(
        "포지션 모드",
        "**Bear 신호**가 나왔을 때 어떻게 할지 정합니다.\n\n"
        "| 모드 | Bear 신호일 때 |\n|---|---|\n"
        "| **Long/Cash** (기본) | 매도하고 현금 보유 |\n"
        "| Long/Short | 공매도로 하락에 베팅 |\n\n"
        "과거 검증에서 공매도는 늦은 신호 탓에 반등을 맞아 손실이 커서, "
        "**Long/Cash가 기본값**입니다.",
    ),
    "min_signal": HelpEntry(
        "확신도 필터 |signal| >",
        "signal = P(내일 Bull) − P(내일 Bear). 이 값의 절댓값이 필터 이하이면 "
        "**방향이 애매하다고 보고 진입하지 않습니다** (현금).\n\n"
        "- **0.00**: 필터 없음 — 조금이라도 Bull 쪽이면 매수\n"
        "- **0.10**: 확률 차이가 10%p 넘을 때만 진입 (SPY에선 주로 Sideways 구간이 걸러짐)\n\n"
        "크게 할수록 거래는 줄고 현금 보유 기간이 늘어납니다.",
    ),
    "show_hmm": HelpEntry(
        "HMM 추가 분석",
        "켜면 HMM 탭에서 **은닉 마르코프 모델**로 숨은 국면 3개를 추정합니다. "
        "±임계값 규칙 대신 수익률 분포(평균·변동성)에서 국면을 스스로 찾습니다.\n\n"
        "- **참고용** — 백테스트·매매 신호에는 쓰이지 않음\n"
        "- 학습에 수 초가 걸려 기본은 꺼져 있음\n"
        "- 전체 기간으로 학습하므로 과거 추정에 미래 데이터가 섞여 있음",
    ),
}

SETTING_HELP: Mapping[str, HelpEntry] = MappingProxyType(_ENTRIES)
SETTING_KEYS: tuple[str, ...] = tuple(_ENTRIES)

GUIDE = (
    "**설정 묶음**\n\n"
    "1. **국면 판정** — 데이터 기간 · 롤링 윈도우 · 레짐 임계값\n"
    "2. **학습·예측** — 최소 학습 기간 · n-step\n"
    "3. **매매 규칙** — 포지션 모드 · 확신도 필터\n"
    "4. **비용·자본** — 초기 자본금 · 수수료\n\n"
    "값을 바꾼 뒤 상단 **▶ RUN**을 눌러야 반영됩니다.\n\n"
    "**조정 팁**\n"
    "- 한 번에 **하나씩** 바꾸세요. 조금 바꿨는데 결과가 뒤집히면 우연일 가능성이 큽니다.\n"
    "- 종목 성격에 맞추세요:\n\n"
    "| 종목 | 추천 |\n|---|---|\n"
    "| 지수·대형주 | 윈도우 20 · 임계값 2% |\n"
    "| 고변동 주식 | 임계값 4–5% |\n"
    "| 코인 | 임계값 5–10% · 윈도우 20–30 |\n\n"
    "- 결과는 BACKTEST 탭 **STRATEGY VARIANTS** 표에서 Buy & Hold와 비교하세요."
)
