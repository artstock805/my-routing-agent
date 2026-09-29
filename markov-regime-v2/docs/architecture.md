# markov-regime-v2 아키텍처 설계 (v1 읽기 전용 분석 기반)

## 1. v1 현황과 기술 부채
- `app.py`(728줄) 한 파일에 UI, `yf.download`, `analyse`, `compare_variants`, B&H 지표, `fit_hmm`이 모두 들어 있다.
- `screen.py`가 `streamlit`과 `yfinance`를 직접 import한다. 그래서 테스트할 때 네트워크와 Streamlit이 필요하다. 데이터 수집 코드는 `app.fetch_ohlc`와 중복된다.
- `portfolio.simulate`는 `nonlocal` 클로저로 상태를 바꾼다. 결과는 타입 없는 dict다.
- 버그가 있다. `compute_metrics`의 `total_fees`가 실제로는 pnl 합계를 반환한다(`if False` 잔재).
- 사용자가 입력한 ticker가 `unsafe_allow_html` HTML 안에 escape 없이 들어간다.

## 2. 계층별 모듈 (`markov-regime-v2/`)
```
src/markov_regime/
  domain/                      # 순수 Python: numpy/pandas만 사용, streamlit/yfinance/plotly 금지
    config.py      frozen 설정 dataclass
    types.py       결과 dataclass (RegimeAnalysis, SimResult, Metrics, ScreenRow)
    regime.py      label_regimes, build_transition_matrix, stationary_distribution, n_step_forecast
    signal.py      signal_from_matrix, position_from_signal, walk_forward_frame
    portfolio.py   simulate: 불변 상태 fold, 거래 원장
    metrics.py     compute_metrics, buy_hold_metrics (app.py에서 추출)
    variants.py    VARIANTS와 compare_variants
    screener.py    screen_universe(PriceSource 주입), 통과 규칙
    hmm.py         fit_hmm (hmmlearn은 선택 의존성, 함수 안에서 lazy import)
    pipeline.py    run_analysis(): 유스케이스 조립
  data/
    source.py      PriceSource Protocol
    yfinance_source.py  YFinanceSource (재시도, MultiIndex 평탄화)
  ui/                          # streamlit/plotly는 이 계층에만
    theme.py       팔레트, CSS, style_fig
    components.py  panel, box, fnum, fvol (html.escape 적용)
    state.py       사이드바 → AnalysisConfig 변환, session_state
    cache.py       st.cache_data로 source와 pipeline을 감싸는 어댑터
    tabs/overview.py, transition.py, backtest.py, paper_trade.py, hmm.py, screener.py
  app.py           진입점 (약 80줄): 조립만 담당
tests/  conftest.py (FakePriceSource, 합성 GBM/계단형 가격), test_*.py (domain 모듈별 1개)
pyproject.toml (pytest --cov=markov_regime.domain --cov-fail-under=80), requirements.txt, run_dashboard.bat, .streamlit/config.toml
```

## 3. 의존 방향 규칙
- 의존 방향은 `ui → domain.pipeline → domain.*` 하나뿐이고, `data`는 `domain`의 `PriceSource` Protocol을 구현한다.
- `domain`은 `ui`와 `data`를 import하지 않는다. 금지 대상은 streamlit, plotly, yfinance다. 이 규칙은 `tests/test_architecture.py`가 AST 검사로 강제한다.
- 캐시(`st.cache_data`)는 `ui/cache.py`에만 둔다. domain은 부작용 없는 함수로 유지한다.
- 탭 모듈끼리는 서로 import하지 않는다. 각 탭은 `RegimeAnalysis`와 `AnalysisConfig`만 받는다.

## 4. 핵심 타입과 시그니처
```python
@dataclass(frozen=True)
class RegimeConfig:   window: int = 20; threshold: float = 0.02
@dataclass(frozen=True)
class StrategyConfig: min_train: int = 252; allow_short: bool = False; min_signal: float = 0.0
@dataclass(frozen=True)
class PortfolioConfig: initial_cash: float = 10_000; fee_bps: int = 10
@dataclass(frozen=True)
class AnalysisConfig: ticker: str; years: int; n_step: int
    regime: RegimeConfig; strategy: StrategyConfig; portfolio: PortfolioConfig
    # __post_init__에서 범위 검증, ticker는 정규식 ^[A-Z0-9.\-^=]{1,15}$

class PriceSource(Protocol):
    def fetch_ohlc(self, symbol: str, years: int) -> pd.DataFrame: ...  # 빈 DF = 실패

@dataclass(frozen=True)
class RegimeAnalysis: ohlc; close; labels; P: np.ndarray; pi; P_n; frame; sim: SimResult; buy_eq; variants

def run_analysis(ohlc: pd.DataFrame, cfg: AnalysisConfig) -> RegimeAnalysis | None
def simulate(frame: pd.DataFrame, cfg: PortfolioConfig) -> SimResult
def screen_universe(symbols: Sequence[str], source: PriceSource, cfg: AnalysisConfig) -> pd.DataFrame
```
`dataclasses.replace`로 설정을 바꿔 가며 variant를 만든다. 원본 설정 객체는 수정하지 않는다.

## 5. 데이터 흐름
1. 사이드바와 티커 입력을 `state.build_config()`가 검증해 `AnalysisConfig`(frozen)로 만든다.
2. `cache.fetch(source, ticker, years)`가 `YFinanceSource.fetch_ohlc`를 호출해 OHLC DataFrame을 받는다.
3. `cache.analyse(ohlc, cfg)`가 `pipeline.run_analysis`를 호출한다. 순서는 `label_regimes` → `P`, `pi`, `P_n` → `walk_forward_frame` → `simulate` → `compare_variants`이며, 결과는 `RegimeAnalysis`다.
4. `app.py`가 시세 스트립을 그린 뒤, 각 `tabs/*.render(analysis, cfg)`를 호출해 6개 탭을 그린다.
5. SCREENER 탭은 `screen_universe(symbols, cached_source, cfg)`를 호출한다. ANALYSE 버튼은 session_state를 갱신하고 재실행한다.

## 6. 트레이드오프

| 결정 | 장점 | 단점 | 대안 |
|---|---|---|---|
| src 레이아웃, 3계층 | 테스트 격리, 규칙을 기계적으로 검사 가능 | 파일 수 증가(약 20개) | 평면 4파일 유지 (부채가 그대로 남음) |
| Protocol 주입 | 오프라인·결정적 테스트, 다른 데이터 소스로 교체 쉬움 | 간접 계층 1단 추가 | `monkeypatch`로 yfinance 대체 (취약함) |
| frozen dataclass 결과 | 타입 안정성, 캐시 키가 명확함 | 내부 DataFrame 자체는 가변(관례로 복사해서 사용) | TypedDict (런타임 불변성 보장 없음) |
| 캐시를 UI 계층에만 | domain을 순수하게 유지 | 캐시 해싱 비용 때문에 ohlc를 `hash_funcs`로 처리해야 함 | domain에서 `functools.lru_cache` 사용 (DF는 해시 불가) |
| simulate를 불변 fold로 재작성 | 원장 재현성, 테스트 용이 | v1과 수치 동등성 회귀 테스트가 필요 | 기존 클로저 유지 |
| HMM은 선택 의존성 | 가벼운 설치 | 해당 모듈 커버리지는 `importorskip`으로 처리 | 필수 의존성으로 포함 |

회귀 기준으로 v1 `regime`/`portfolio` 출력을 고정 fixture로 저장해 v2와 비교한다. `total_fees`만 의도적으로 수정한다.

## 7. 레포트용: 오케스트레이션 외에 이 단계에서 쓴 ECC 기능
- **`ecc:architect` 에이전트**: 현황 분석, 설계, 트레이드오프 표, 체크리스트 절차에 따라 설계했다.
- **`rules/python/coding-style.md`**: frozen dataclass로 불변성을 지키고 타입 주석을 붙이는 근거다.
- **`rules/python/patterns.md`**: `PriceSource`에 Protocol(덕 타이핑)과 DTO dataclass 패턴을 적용했다.
- **`rules/common/testing.md`, `rules/python/testing.md`**: pytest, 커버리지 80% 이상(`--cov-fail-under=80`), AAA 구조의 근거다.
- **`rules/common/coding-style.md`**: 파일 800줄 상한과 "작은 파일 여러 개" 원칙에 따라 728줄짜리 `app.py`를 탭 단위로 나눴다.
- **`rules/common/security.md`**: 입력 검증(ticker 정규식)과 HTML escape를 넣은 근거다.

이 단계에서 실제로 쓴 것은 architect 에이전트와 위 규칙 파일뿐이다. tdd-guide, code-reviewer, security-reviewer, python-reviewer는 구현 단계에서 쓰면 레포트에 적을 수 있지만, 이 단계에서는 쓰지 않았다.

참고한 파일: `C:/Users/Aiffel/Downloads/my-routing-agent/trading-dashboard/app.py`, `regime.py`, `portfolio.py`, `screen.py`. 파일은 수정하지 않았다.