# markov-regime-v2 Phase-2 task_list

Verifier 결과 `real=false`로 판정된 finding은 없다. 그래서 제외한 항목은 없다. 판정을 받지 않은 finding은 †로 표시했고, 감사 원문의 severity를 그대로 적었다. 모든 태스크는 RED(실패하는 테스트) → GREEN → 리팩터 순서로 진행한다. 결함 수정은 orch-fix-defect 방식을 따른다. 먼저 회귀 테스트를 만들어 실패하는지 확인한 뒤에 고친다.

## 특성화 테스트 (v1 동작 고정, 변경 금지)
`tests/characterization/`에 둔다. v1 `regime.py`/`portfolio.py`로 합성 가격을 돌린 출력을 `tests/fixtures/v1_*.json`에 저장하고, v2와 비교한다.
- C1 `label_regimes`: 경계값이 `rolling > threshold` → 2, `< -threshold` → 0, 그 외 → 1이다. `±threshold`와 정확히 같은 값은 1이다. 비교는 워밍업 이후(NaN이 아닌) 구간만 한다.
- C2 `build_transition_matrix`: 각 행의 합이 1이다. 관측이 없는 행은 v1의 처리 방식을 그대로 따른다. 카운트 순서는 `labels[i] → labels[i+1]`이다.
- C3 `stationary_distribution`: `pi @ P ≈ pi`, `sum(pi) = 1`, `pi ≥ 0`이다. 결과는 v1 fixture와 `atol=1e-10` 안에서 일치한다.
- C4 `n_step_forecast`: `P_n == matrix_power(P, n)`이다.
- C5 `signal_from_matrix`/`position_from_signal`: v1과 같은 부호 규칙, 같은 `min_signal` 임계값, 같은 `allow_short=False` 클리핑을 쓴다.
- C6 롱 전용, `fee_bps=0`: `simulate` 결과 equity 곡선과 거래 원장이 v1과 같다.
- C7 롱 전용, `fee_bps>0`: equity가 v1과 같다. 롱 진입 수수료는 원래 정상이다. `sharpe`/`total_fees` 키는 의도된 변경이라 비교에서 뺀다.
- C8 워크포워드 인과성: 시점 t의 포지션은 `labels[:t+1]`만 사용한다(미래 데이터를 바꿔도 과거 포지션이 그대로인지 검사).

## 태스크 (순서 = 의존 순서)

**T0 스캐폴드와 아키텍처 가드**
- Files: `markov-regime-v2/pyproject.toml`, `requirements.txt`, `tests/conftest.py`, `tests/test_architecture.py`
- RED: `test_domain_imports_no_streamlit_plotly_yfinance`(AST 검사), `test_tabs_do_not_import_each_other`
- Resolves: PY-012 (기반), PY-001 (가드)
- Acceptance: `pytest --cov=markov_regime.domain --cov-fail-under=80`이 동작한다. `FakePriceSource`와 GBM/계단형 가격 fixture를 제공한다.

**T1 v1 특성화 fixture 생성**
- Files: `tests/fixtures/`, `tests/characterization/test_v1_*.py`
- RED: C1~C8. v2 모듈이 아직 없으므로 ImportError로 실패한다.
- Acceptance: fixture를 만든 스크립트와 v1 커밋 해시를 기록해 둔다.

**T2 설정과 입력 검증**
- Files: `domain/config.py`, `domain/types.py`
- RED: `test_ticker_regex_rejects_html`(`<img ...>` 입력), `test_config_frozen`, `test_window_ge_min_train_raises_or_warns`
- Resolves: SEC-004 †MEDIUM, SEC-003(입력 측), MLE-4(입력 검증 부분)
- Acceptance: 정규식은 `^[A-Z0-9.\-^=]{1,15}$`이다. `replace`로 새 설정을 만들어도 원본은 바뀌지 않는다.

**T3 regime 이식과 결함 수정**
- Files: `domain/regime.py`, `domain/signal.py`
- RED: `test_warmup_rows_excluded_not_sideways`(MLE-4), `test_walk_forward_counts_equal_full_matrix_counts_up_to_t`(MLE-3), `test_no_buy_hold_column`
- Resolves: MLE-4 MEDIUM, MLE-3 LOW, MLE-11 †LOW
- Acceptance: C1~C5, C8을 통과한다.

**T4 portfolio를 불변 fold로 재작성**
- Files: `domain/portfolio.py`
- RED: `test_long_short_open_close_symmetric_fee_loss`(MLE-1), `test_trade_pnl_matches_ledger_cash`(MLE-9), `test_total_fees_equals_ledger_fee_sum`(MLE-5/PY-003), `test_step_is_pure`
- Resolves: MLE-1 HIGH, MLE-5 †/PY-003 MEDIUM, MLE-9 †LOW, PY-004 LOW, PY-008 †(`gross_pnl`)
- Acceptance: `SimState`는 frozen이고 `nonlocal`이 없다. C6, C7을 통과한다.

**T5 지표 통일**
- Files: `domain/metrics.py`, `domain/constants.py`
- RED: `test_sharpe_uses_net_equity_returns`, `test_crypto_annualization_365`, `test_buy_hold_and_strategy_cagr_same_calendar_basis`
- Resolves: MLE-2 HIGH, MLE-6 †MEDIUM, MLE-7 †MEDIUM, PY-011 †MEDIUM
- Acceptance: `sharpe_net`과 `sharpe_gross`에 서로 다른 라벨을 붙인다. `periods_per_year`는 관측치 수로 추정한다. CAGR 함수는 하나로 통일한다.

**T6 데이터 계층**
- Files: `data/source.py`, `data/yfinance_source.py`
- RED: `test_multiindex_flatten`, `test_failure_returns_empty_df`, `test_timeout_passed`(yf를 mock으로 대체)
- Resolves: PY-002 MEDIUM, SEC-005 †MEDIUM
- Acceptance: 데이터 수집 경로는 하나다. `timeout=10`을 쓰고 최대 2회 재시도한다.

**T7 스크리너**
- Files: `domain/screener.py`
- RED: `test_screen_with_fake_source_offline`, `test_skipped_symbols_have_reason`, `test_universe_cap_enforced`
- Resolves: PY-001 MEDIUM, PY-006 MEDIUM, SEC-002 LOW, PY-008 †(`pi`), PY-010 †MEDIUM(배치 조회는 선택)
- Acceptance: streamlit을 import하지 않는다. 입력 종목은 최대 50개다. 결과 표에 `excluded` 사유 컬럼이 있다.

**T8 variants, pipeline, HMM**
- Files: `domain/variants.py`, `domain/pipeline.py`, `domain/hmm.py`
- RED: `test_run_analysis_returns_regime_analysis`, `test_variants_do_not_mutate_cfg`, `test_hmm_specific_errors_logged`(`importorskip` 사용)
- Resolves: PY-005 MEDIUM, PY-007 LOW, MLE-8 †MEDIUM(in-sample 전용 플래그)
- Acceptance: 결과는 `RegimeAnalysis` 타입이다. HMM 결과에 `in_sample=True`가 표시된다.

**T9 UI 계층**
- Files: `ui/theme.py`, `ui/components.py`, `ui/state.py`, `ui/cache.py`, `ui/tabs/*.py`
- RED: `test_components_escape_html`, `test_flow_figure_pure`
- Resolves: SEC-003 †MEDIUM, PY-009 MEDIUM, SEC-007 †LOW, MLE-8(룩어헤드 경고 문구)
- Acceptance: 모든 파일이 800줄 미만이고 중첩은 4단계 이하다. 화면에 원시 예외 메시지를 노출하지 않는다.

**T10 진입점과 배포 하드닝**
- Files: `app.py`(약 80줄), `run_dashboard.bat`, `.streamlit/config.toml`, `requirements.txt`
- RED: `test_config_binds_loopback`(toml 파싱)
- Resolves: SEC-001 MEDIUM, SEC-006 †/MLE-10 †(버전 상한 고정과 데이터 as-of 기록)
- Acceptance: 서버 주소는 `127.0.0.1`이다. 6개 탭 스모크 테스트는 `streamlit.testing.AppTest`로 한다.

## 레포트 기재용: 오케스트레이션 외 ECC 기능 (이 계획 단계까지)
- **`ecc:architect`**: 3계층 설계와 트레이드오프 표를 만들었다.
- **리뷰 에이전트 3종 감사**: `ecc:python-reviewer`가 PY-*, `ecc:security-reviewer`가 SEC-*, ML 감사가 MLE-*를 냈다. 이후 적대적 검증을 거쳐 severity를 다시 매겼다(예: MLE-2 CRITICAL→HIGH, PY-001 CRITICAL→MEDIUM).
- **`ecc:planner`**: 이 task_list를 만들었다. 수직 슬라이스로 나누고 RED 테스트를 먼저 정했다.
- **규칙 파일**: `rules/common/testing.md`(80% 커버리지, TDD, AAA 구조), `coding-style.md`(불변성, 800줄 상한), `security.md`(입력 검증, escape), `code-review.md`(severity 체계), `rules/python/*`(Protocol, frozen dataclass).
- **구현 단계 예정(아직 사용 안 함)**: `ecc:tdd-guide`(T0~T10), `ecc:code-reviewer`/`ecc:python-reviewer`(각 태스크 후), `ecc:security-reviewer`(T2, T9, T10 후). 실제로 사용한 경우에만 레포트에 적는다.

이 작업은 읽기 전용이었다. `C:/Users/Aiffel/Downloads/my-routing-agent/trading-dashboard/`의 파일은 수정하지 않았다.