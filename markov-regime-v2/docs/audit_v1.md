# v1 Audit Findings (Phase 1)

| id | 원 등급 | 검증 후 | 파일 | 내용 |
|---|---|---|---|---|
| MLE-1 | HIGH | HIGH | portfolio.py:79 | 숏 포지션 진입(OPEN) 시 수수료가 두 번 차감됨 (double fee) |
| MLE-2 | CRITICAL | HIGH | portfolio.py:152 | Sharpe는 수수료 미반영 수익률로, 나머지 지표는 수수료 반영 equity로 계산 — 지표 간 불일치 |
| MLE-3 | HIGH | LOW | regime.py:77 | 워크포워드 전이행렬 카운팅의 off-by-one — 경계 전이 1건이 영구적으로 누락 |
| MLE-4 | HIGH | MEDIUM | regime.py:14 | 초기 롤링 윈도우의 NaN 구간이 제거되지 않고 'Sideways'로 오염됨 |
| MLE-5 | MEDIUM | (미검증) | portfolio.py:180 | 'total_fees' 지표가 실제로는 수수료 총액이 아니라 거래 손익 합계를 반환 (죽은 코드) |
| MLE-6 | MEDIUM | (미검증) | portfolio.py:154 | Sharpe 연율화가 항상 sqrt(252) 고정 — 365일 거래되는 암호화폐에 부적합 |
| MLE-7 | MEDIUM | (미검증) | app.py:221 | STRATEGY VARIANTS 표의 Buy&Hold CAGR이 전략 CAGR과 다른 연율화 기준 사용 |
| MLE-8 | MEDIUM | (미검증) | app.py:230 | HMM이 전체 표본(과거+현재 전체 구간)에 fit 되어 'CURRENT HIDDEN STATE'가 시점 인과성을 위배 |
| MLE-9 | LOW | (미검증) | portfolio.py:48 | 거래 로그(win_rate/avg_trade_pnl)의 손익 계산이 실제 현금 원장과 별도 공식 사용 |
| MLE-10 | LOW | (미검증) | requirements.txt:1 | 의존성 상한 미고정 + 데이터 스냅샷 버전 부재로 재현성 취약 |
| MLE-11 | LOW | (미검증) | regime.py:101 | 테스트 부재 + regime.py 내 미사용(죽은) buy_hold 컬럼 |
| PY-001 | CRITICAL | MEDIUM | screen.py:8 | Domain/business-logic module imports and depends on streamlit |
| PY-002 | HIGH | MEDIUM | app.py:174 | Duplicated OHLC/close fetch logic between app.py and screen.py |
| PY-003 | HIGH | MEDIUM | portfolio.py:180 | `total_fees` metric is dead-code masked and computes the wrong value |
| PY-004 | HIGH | LOW | portfolio.py:33 | Simulation state machine implemented via nonlocal-mutating closures instead of returning new state |
| PY-005 | HIGH | MEDIUM | app.py:660 | Broad `except Exception` swallows all HMM errors with no logging |
| PY-006 | HIGH | MEDIUM | screen.py:51 | Silent `None` returns hide why a screened symbol was skipped |
| PY-007 | HIGH | LOW | app.py:188 | Missing/incomplete type hints on public analysis functions |
| PY-008 | MEDIUM | (미검증) | portfolio.py:38 | Dead/unused local variables (`gross_pnl`, `pi`) |
| PY-009 | HIGH | MEDIUM | app.py:240 | Monolithic module-level script mixing UI, data-fetch, and orchestration with deep nesting |
| PY-010 | MEDIUM | (미검증) | screen.py:82 | Sequential per-symbol network fetch in screener loop (N single-ticker calls) |
| PY-011 | MEDIUM | (미검증) | portfolio.py:154 | Repeated magic number for trading days/year and unexplained thresholds |
| PY-012 | HIGH | HIGH | regime.py:1 | Zero test coverage for testable pure logic |
| SEC-001 | HIGH | MEDIUM | run_dashboard.bat:12 | Streamlit server binds to all interfaces with zero authentication, confirmed reachable from LAN/WAN |
| SEC-002 | HIGH | LOW | screen.py:80 | Unbounded screener input enables remote resource-exhaustion (DoS) once the server is network-reachable |
| SEC-003 | MEDIUM | (미검증) | app.py:277 | Ticker/session values are interpolated unescaped into st.markdown(..., unsafe_allow_html=True) HTML |
| SEC-004 | MEDIUM | (미검증) | app.py:289 | No input validation/allow-list on ticker or screener universe strings |
| SEC-005 | MEDIUM | (미검증) | app.py:179 | yfinance calls have no explicit timeout, risking indefinite hangs |
| SEC-006 | MEDIUM | (미검증) | requirements.txt:1 | Dependencies are unpinned (open-ended >= constraints, no lock file or hashes) |
| SEC-007 | LOW | (미검증) | app.py:661 | Raw exception text surfaced directly to the UI |

## 상세

### MLE-1 숏 포지션 진입(OPEN) 시 수수료가 두 번 차감됨 (double fee)

**근거**: open_position()의 숏 분기: `proceeds = -new_qty * price * (1 - fee_rate)` 는 이미 수수료가 순차감된 실수령액인데, 바로 다음 줄에서 `cash = equity + proceeds - (-new_qty * price * fee_rate)` 로 수수료를 한 번 더 빼서 실질적으로 2×fee_rate가 적용됨. 롱 분기는 `cash = equity - new_qty*price*(1+fee_rate)` 로 단일 수수료만 적용되어 대칭이 깨짐.
수치 예시: equity=$10,000, price=$100, fee_rate=0.001(10bps).
Q = 10000/(100*1.001) = 99.9001주.
proceeds = 99.9001*100*0.999 = 9980.02
fee(중복 차감) = 99.9001*100*0.001 = 9.99
cash = 10000+9980.02-9.99 = 19970.03
같은 가격에서 재평가한 equity_now = 19970.03 + (-99.9001*100) = 9980.02
→ 정상적으로 수수료 1회만 반영했다면 equity_now ≈ 9990.01(롱 진입과 동일하게 fee 1회 손실)이어야 하는데, 실제로는 9980.02로 정확히 수수료 1회분($9.99)이 추가로 더 빠짐. CLOSE(청산) 쪽은 `cash -= (-qty)*price*(1+fee_rate)` 로 단일 수수료라 문제 없음 — 버그는 SHORT OPEN에만 존재.
이 버그는 screen.py의 스크리너(Long/Short 유니버스 스캔)와 app.py의 Variant A/C(Long/Short) 비교에도 그대로 전파되어, 숏 성과를 실제보다 체계적으로 저평가함.

**수정안**: 숏 진입 시 총 수령액(gross proceeds)과 수수료를 한 번만 계산하도록 수정: `cash = equity + Q*price - Q*price*fee_rate` (또는 `equity + Q*price*(1-fee_rate)`) 형태로, proceeds 계산과 fee 차감을 중복 적용하지 않도록 리팩터링. 롱/숏 대칭성을 검증하는 유닛테스트(동일 notional, 동일 fee_rate로 즉시 청산 시 손실이 동일해야 함)를 추가.

### MLE-2 Sharpe는 수수료 미반영 수익률로, 나머지 지표는 수수료 반영 equity로 계산 — 지표 간 불일치

**근거**: `strat_rets = frame["strategy_return"].dropna(); sharpe = strat_rets.mean()/strat_rets.std(ddof=1)*sqrt(252)`.
여기서 `frame["strategy_return"]`는 regime.py의 `walk_forward_frame()`에서 `strat_ret = pos * daily_ret.iloc[t+1]`로 계산된, 수수료·슬리피지가 전혀 반영되지 않은 이론적 시그널 수익률임(portfolio.simulate 결과 equity와 무관).
반면 total_return_pct, cagr_pct, mdd_pct, final_equity는 전부 portfolio.simulate가 만든 fee 반영 daily['equity'] 시리즈에서 계산됨.
수치 시나리오: fee_bps=50(0.5%), 레짐이 자주 뒤집혀 연 200회 왕복 거래가 발생한다고 가정. 왕복당 진입+청산 수수료 합 ≈1%이면 연간 수수료 drag ≈ 200%(notional 대비 누적) 수준까지 커져 CAGR/total_return은 크게 마이너스로 나올 수 있는데, Sharpe는 수수료가 빠진 raw daily return으로만 계산되므로 예컨대 'Sharpe 0.8' 같은 준수한 값이 'CAGR −40%' 바로 옆에 표시될 수 있음 — 리스크조정 수익률과 실현 손익이 완전히 괴리된 대시보드가 나옴.

**수정안**: Sharpe도 fee 반영 equity 곡선의 일별 수익률(`daily['equity'].pct_change()`)로 계산하도록 통일. strategy_return(총량 기준, 무비용) 버전과 fee-adjusted 버전을 둘 다 노출하려면 라벨을 명확히 구분(예: 'Sharpe (gross)' vs 'Sharpe (net of fees)').

### MLE-3 워크포워드 전이행렬 카운팅의 off-by-one — 경계 전이 1건이 영구적으로 누락

**근거**: 초기화 루프: `for i in range(min_train - 1): counts[labels[i], labels[i+1]] += 1` → i=0..min_train-2, 즉 인덱스 1..min_train-1에서 끝나는 전이만 집계됨.
메인 루프는 t=min_train부터 시작하며, 각 반복 끝에서 `counts[labels[t], labels[t+1]] += 1` (인덱스 t+1에서 끝나는 전이)을 추가함.
t=min_train 반복에서 추가되는 전이는 '끝나는 인덱스 min_train+1' 짜리이고, 초기화에서 이미 커버된 것은 '끝나는 인덱스 ≤ min_train-1'까지임. 따라서 '끝나는 인덱스 = min_train' 인 전이, 즉 (labels[min_train-1] → labels[min_train])은 초기화에도, 이후 어떤 루프 반복에서도 절대 counts에 더해지지 않음.
예시(min_train=3): 초기화는 (labels[0]→labels[1]), (labels[1]→labels[2])만 집계. 루프 t=3에서 P_3을 저 두 건으로만 계산한 뒤, counts[labels[3],labels[4]]를 추가함 — (labels[2]→labels[3]) 전이는 영원히 카운트되지 않음.
영향은 워크포워드 전체 기간에서 단 1건 누락이라 표본이 클수록 미미하지만, 워크포워드용 전이행렬이 '그 시점까지 실제로 관측된 전이 전부'라는 설계 의도와 어긋나는 명백한 인덱싱 버그.

**수정안**: 초기화 루프를 `for i in range(min_train)`(즉 i=0..min_train-1, 끝나는 인덱스 1..min_train)로 바꾸거나, 메인 루프 시작 전에 (labels[min_train-1], labels[min_train]) 전이를 한 번 더 추가. 작은 합성 시퀀스로 `build_transition_matrix` 대비 워크포워드 누적 카운트가 일치하는지 확인하는 회귀 테스트 추가.

### MLE-4 초기 롤링 윈도우의 NaN 구간이 제거되지 않고 'Sideways'로 오염됨

**근거**: `labels = pd.Series(1, index=close.index, dtype=int)` 로 전부 1(Sideways)로 초기화한 뒤, `labels[rolling > threshold] = 2`, `labels[rolling < -threshold] = 0` 만 적용하고 `.dropna()`를 호출함. 하지만 rolling이 NaN인 구간(`close.pct_change(window)`의 첫 window개 행)은 `NaN > threshold`/`NaN < -threshold` 비교가 항상 False이므로 라벨이 절대 바뀌지 않고 1(int)로 남음 — 즉 labels Series에는 애초에 NaN이 존재하지 않아 `.dropna()`는 아무 일도 하지 않는 죽은 코드임. 결과적으로 실제 모멘텀 정보가 전혀 없는 초기 window일이 '조용히' Sideways로 라벨링되어 전이행렬 학습(및 walk_forward_frame의 초기 카운트 시드)에 그대로 섞여 들어감.
수치 시나리오: UI 슬라이더 허용 범위상 window=120, min_train=100 설정이 가능함. 이 경우 pct_change(120)은 첫 120행이 NaN이 되어, min_train=100으로 시드되는 초기 전이 카운트(i=0..98)가 '전부' 가짜 Sideways 라벨로만 채워짐 → 첫 P_t(t=100)는 [[0,0,0],[0,1,0],[0,0,0]] 처럼 Sideways-to-Sideways 외에는 전혀 관측치가 없는 퇴화 행렬이 되어, 실제 시장 상태와 무관한 시그널을 만들어냄.

**수정안**: `rolling = close.pct_change(window)` 이후 `valid = rolling.notna()`로 마스크를 만들고, `labels = pd.Series(index=close.index, dtype=float)` 로 초기화하여 NaN 구간을 실제 NaN으로 유지한 뒤 `labels[valid & (rolling>threshold)] = 2` 등으로 채우고 마지막에 `.dropna().astype(int)` 하도록 수정. window 크기와 min_train 크기의 관계에 대한 입력 검증(경고)도 추가.

### MLE-5 'total_fees' 지표가 실제로는 수수료 총액이 아니라 거래 손익 합계를 반환 (죽은 코드)

**근거**: `"total_fees": round(float(daily.get("equity", pd.Series([initial_cash])).iloc[0] if False else sum(t["pnl"] for t in closed_trades)), 2)` — `if False else` 때문에 첫 분기는 절대 실행되지 않고 항상 `sum(t["pnl"] for t in closed_trades)`, 즉 왕복거래 손익의 합이 반환됨. 예: closed_trades pnl이 [+100, -50, +30]이면 total_fees=80으로 표시되는데, 이는 '수수료 비용'이 아니라 순손익 합계이며 실제 지불된 수수료 총액(개별 fee 필드들의 합)과는 전혀 다른 값임. 현재 app.py/screen.py UI에서 직접 노출되지는 않지만, 디버깅 잔재(`if False`)가 그대로 남아 있어 추후 이 필드를 신뢰하고 노출하면 바로 오도된 정보가 됨.

**수정안**: 실제 수수료 총액을 원하면 `ledger_rows`의 `fee` 컬럼 합(`sum(r['fee'] for r in ledger_rows)`)으로 재계산하고, 죽은 `if False else` 분기를 제거.

### MLE-6 Sharpe 연율화가 항상 sqrt(252) 고정 — 365일 거래되는 암호화폐에 부적합

**근거**: `sharpe = strat_rets.mean()/strat_rets.std(ddof=1)*np.sqrt(252)` 로 자산 종류와 무관하게 252 고정. 그러나 BTC-USD/ETH-USD는 yfinance에서 주말 포함 연 365개의 일봉이 나오는 자산이며 app.py 티커 placeholder와 screen.py DEFAULT_UNIVERSE에 명시적으로 포함되어 있음. 같은 파일의 CAGR 계산은 `years=(end_date-start_date).days/365.25`로 캘린더 일수를 쓰는데, Sharpe만 트레이딩일 252로 고정되어 있어 같은 함수 내에서 연율화 기준이 서로 다름.
수치 예시: 일별 mean=0.001, std=0.02라면 daily Sharpe=0.05. 올바른 크립토 연율화(×sqrt(365)=19.10) → 0.955. 코드가 실제로 쓰는 ×sqrt(252)=15.87 → 0.794. 약 17% 과소평가되어, 스크리너의 `MIN_SHARPE=0.5` 컷오프 근처에 있는 크립토 종목이 부당하게 탈락할 수 있음.

**수정안**: 자산의 실제 연간 거래일수(주식/ETF=252, 크립토=365)를 파라미터화하거나, `daily_ret`의 실측 연간 관측치 수(`len(strat_rets)/years`)로 동적으로 sqrt 계수를 계산.

### MLE-7 STRATEGY VARIANTS 표의 Buy&Hold CAGR이 전략 CAGR과 다른 연율화 기준 사용

**근거**: `compare_variants()`의 Buy&Hold 행: `yrs = len(buy_eq) / 252` 로 '봉 개수/252'를 연수로 사용. 반면 같은 표에 나란히 표시되는 전략(A~D) CAGR은 portfolio.compute_metrics의 `years=(end_date-start_date).days/365.25`(캘린더 기준)를 사용. 두 CAGR이 서로 다른 '연수' 정의로 계산되어 나란히 비교됨.
수치 예시: BTC-USD 2개년 데이터, 총수익률 +100%(2배)라고 가정. 실제 캘린더 2년 CAGR = 2^(1/2)-1=41.4%. 그러나 크립토 일봉은 연 365개이므로 len(buy_eq)≈730 → yrs=730/252=2.897 → 표시되는 Buy&Hold CAGR = 2^(1/2.897)-1≈27.0%. 동일한 실수익률인데 Buy&Hold 행만 27.0%, 같은 표의 전략 CAGR 행은 41.4%대의 정확한 캘린더 기준으로 표시되어 전략이 실제보다 유리하게 보이는 착시가 발생.

**수정안**: compare_variants의 Buy&Hold CAGR도 `(end_date-start_date).days/365.25`로 통일해서 계산하거나, 공통 유틸 함수 하나로 CAGR 연율화 로직을 추출해 모든 곳에서 재사용.

### MLE-8 HMM이 전체 표본(과거+현재 전체 구간)에 fit 되어 'CURRENT HIDDEN STATE'가 시점 인과성을 위배

**근거**: `fit_hmm(returns_list)`는 `rets = res["close"].pct_change().dropna()` 전체(선택한 기간 전체)로 `hmm.GaussianHMM(...).fit(X)` 후 `model.predict(X)`(Viterbi, 전체 시퀀스에 대한 사후 스무딩)를 수행하고, 그 결과의 마지막 값(`hidden[-1]`)을 'CURRENT HIDDEN STATE'로 표시함. Baum-Welch로 추정한 상태 평균/분산과 Viterbi 디코딩은 전체 구간의 미래(당시 시점 이후의) 데이터까지 함께 사용해 산출되므로, 과거 특정 날짜의 히든 스테이트가 그 이후 데이터에 의해 바뀔 수 있음 — 실시간 트레이딩에서는 얻을 수 없는 정보.
예: 데이터 기간 슬라이더를 1년→5년으로 늘리면, 동일한 과거 날짜(예: 1년 전 특정일)에 대한 히든 스테이트 라벨이 fit에 사용된 표본 범위가 달라졌다는 이유만으로 바뀔 수 있음 — 이는 그 라벨이 시점 인과적(point-in-time causal)이지 않다는 직접적 증거.
현재는 walk_forward_frame/portfolio.simulate와 분리된 'HMM' 탭 전용 시각화라 백테스트 성과 수치를 직접 오염시키지는 않지만, 화면에는 'Baum-Welch는 국소최적점에 수렴할 수 있다'는 경고만 있고 '전체 구간을 봐야 나오는 값이라 실시간 재현 불가'라는 룩어헤드 경고는 없음.

**수정안**: HMM도 워크포워드 방식(예: 매 시점까지의 데이터로만 재fit하거나 최소한 in-sample 전용임을 명확히 라벨링)으로 바꾸거나, UI에 '이 히든 스테이트는 전체 구간을 사용한 사후분석이며 실시간 시그널로 사용할 수 없다'는 경고를 명시. HMM을 실제 포지션 결정에 연결할 계획이 있다면 반드시 워크포워드로 재설계.

### MLE-9 거래 로그(win_rate/avg_trade_pnl)의 손익 계산이 실제 현금 원장과 별도 공식 사용

**근거**: `close_position()` 내부에서 `closed_trades`에 기록하는 `trade_pnl`은 진입가·청산가·수량으로부터 '진입 수수료 1회 + 청산 수수료 1회'만 가정한 이상적 공식(`units*(entry_price-price) - (units*entry_price+units*price)*fee_rate`)으로 별도 계산됨. 반면 실제 cash/equity는 MLE-1의 이중수수료 버그가 반영된 값으로 갱신됨. 따라서 숏 비중이 큰 전략에서는 'Round Trips' 패널의 win_rate_pct/avg_trade_pnl(이상적 단일수수료 기준)과 equity 곡선에서 나온 total_return/Sharpe(이중수수료 반영)가 서로 모순되게 보일 수 있음.

**수정안**: MLE-1을 고치면 자연히 두 값이 수렴하지만, 그 전까지는 trade_pnl도 실제 open/close 시점에 실현된 fee 금액(ledger에 이미 기록된 fee 값)을 직접 참조해서 계산하도록 변경해 이중 정의를 없앨 것.

### MLE-10 의존성 상한 미고정 + 데이터 스냅샷 버전 부재로 재현성 취약

**근거**: `streamlit>=1.40`, `yfinance>=1.7`, `pandas>=2.0` 등 전부 하한만 지정되어 있고 lockfile이 없음. 또한 `fetch_ohlc`/`fetch_close`는 `st.cache_data(ttl=1800~3600)`만으로 캐시되며 데이터 as-of/버전 식별자를 결과에 남기지 않음. yfinance는 조정종가(auto_adjust)를 소급 수정하는 경우가 있어, 같은 티커·같은 파라미터로 캐시 TTL 경과 후 재실행하면 이전 실행과 다른 백테스트 수치가 나올 수 있는데 이를 감지/기록할 방법이 없음.

**수정안**: requirements에 상한 버전 또는 lockfile(예: pip-compile) 추가. 백테스트 결과 dict에 데이터 조회 시각과 yfinance 버전을 함께 기록해 재현성 있는 리포트를 남길 것.

### MLE-11 테스트 부재 + regime.py 내 미사용(죽은) buy_hold 컬럼

**근거**: 저장소에 tests가 전혀 없음(pytest 등 미확인). `walk_forward_frame()`이 만드는 `df["buy_hold"]` 컬럼은 grep 결과 어디에서도 읽히지 않는 죽은 코드(app.py/portfolio.py는 각자 별도로 buy&hold를 재계산함). 이번 감사에서 발견된 MLE-1(이중수수료), MLE-3(off-by-one), MLE-4(NaN 라벨 오염), MLE-5(total_fees 죽은 코드)는 모두 합성 시계열 10~20행짜리 골든넘버 유닛테스트 하나면 즉시 잡혔을 종류의 버그들임.

**수정안**: regime.py/portfolio.py/screen.py에 대해 소규모 합성 데이터 기반 pytest 스위트를 도입(전이행렬 카운트, 롱/숏 대칭 수수료, NaN 라벨 처리, 표시 지표 정의를 각각 검증). 미사용 `buy_hold` 컬럼 제거.

### PY-001 Domain/business-logic module imports and depends on streamlit

**근거**: Line 8: `import streamlit as st`; line 32: `@st.cache_data(ttl=1800, show_spinner=False)` decorating `fetch_close`. `screen.py` otherwise contains pure analysis logic (`analyse_symbol`, `screen_universe`) that calls `regime.py` and `portfolio.py`, but the module cannot be imported or unit-tested outside a running Streamlit app/session because of this coupling. Contrast with `regime.py` and `portfolio.py`, which are correctly UI-agnostic.

**수정안**: Move the `st.cache_data` caching concern into `app.py` (the UI layer) and keep `screen.py` as a pure, framework-agnostic module: `fetch_close(symbol, years) -> pd.Series | None` with no streamlit import. Wrap the cached version in app.py, e.g. `cached_fetch_close = st.cache_data(ttl=1800)(fetch_close)`, or use a plain in-memory/functools.lru_cache in the domain layer instead.

### PY-002 Duplicated OHLC/close fetch logic between app.py and screen.py

**근거**: app.py:174-185 `fetch_ohlc(sym, yrs)` and screen.py:33-45 `fetch_close(symbol, years)` both build the same `end`/`start` window with `pd.Timestamp.today().normalize()` / `pd.DateOffset(years=...)`, call `yf.download(..., progress=False, auto_adjust=True)` in a 2-attempt retry loop, and flatten a `MultiIndex` column result identically — only the return shape (DataFrame vs. Series) differs.

**수정안**: Extract a single `fetch_ohlc(symbol, years) -> pd.DataFrame` helper into a shared, streamlit-free `data.py` module; have `screen.py`'s close-only need call `fetch_ohlc(...)["Close"].dropna()`. Cache once at the call site in app.py.

### PY-003 `total_fees` metric is dead-code masked and computes the wrong value

**근거**: Lines 180-182:
`"total_fees": round(float(daily.get("equity", pd.Series([initial_cash])).iloc[0] if False else sum(t["pnl"] for t in closed_trades)), 2),`
The `if False else` ternary means the `daily.get(...)` branch is unreachable dead code, and the branch that always executes sums **trade PnL**, not fees. The actual per-trade fees are already tracked in `ledger_rows`/`open_trade` (`fee` field) but are never aggregated here — the reported `total_fees` metric is simply wrong (it duplicates/shadows P&L math).

**수정안**: Delete the dead `if False` branch and compute real fees, e.g. `"total_fees": round(float(ledger["fee"].sum()) if not ledger.empty else 0.0, 2)` (pass `ledger` into `compute_metrics`, or accumulate a running `total_fee` alongside `cash`/`qty` in `simulate`).

### PY-004 Simulation state machine implemented via nonlocal-mutating closures instead of returning new state

**근거**: `simulate()` (16-132) declares `cash`, `qty`, `side`, `open_trade` as enclosing-scope mutables and the nested functions `close_position` (line 33: `nonlocal cash, qty, side, open_trade`) and `open_position` (line 71: same) mutate them in place across a 100+ line function body. This directly contradicts the project's immutability standard ('ALWAYS create new objects, NEVER mutate existing ones') and makes the step logic impossible to unit test in isolation from the surrounding loop.

**수정안**: Model state as an immutable `@dataclass(frozen=True) class SimState: cash: float; qty: float; side: int; open_trade: dict | None` and make `close_position`/`open_position` pure functions `(state, price, date) -> tuple[SimState, LedgerRow | None]`, threading the returned state through the `for _, row in frame.iterrows()` loop explicitly instead of via `nonlocal`.

### PY-005 Broad `except Exception` swallows all HMM errors with no logging

**근거**: Lines 658-661:
`except ImportError: st.info(...)`
`except Exception as e: st.warning(f"HMM 분석 중 오류: {e}")`
Any failure in `fit_hmm` (numerical instability, bad input shape, hmmlearn internal bug) is caught by the blanket `except Exception`, shown only as a one-line UI toast, and never logged — root cause is unrecoverable for debugging/production monitoring.

**수정안**: Catch specific, expected exceptions (e.g. `ValueError`, `np.linalg.LinAlgError`) and use `logging.exception("HMM fit failed for %s", A['ticker'])` before showing the user-facing `st.warning`, so the stack trace is preserved server-side.

### PY-006 Silent `None` returns hide why a screened symbol was skipped

**근거**: `fetch_close` (line 45) returns `None` after 2 failed download attempts with no diagnostic; `analyse_symbol` returns `None` at lines 52, 55, and 60 for 'not enough data', 'not enough labels', and 'empty walk-forward frame' respectively, with no distinguishing information. `screen_universe` (lines 83-90) then just drops the symbol from `rows` — a user screening 13 tickers has no way to tell whether a missing symbol failed due to an invalid ticker, insufficient history, or a data-provider outage.

**수정안**: Return a small result/error type (e.g. `Result[ScreenRow, str]` or a dataclass with an optional `error: str | None` field) instead of bare `None`, and surface skipped symbols with their reason in the SCREENER tab (e.g., an 'excluded' expander) plus `logging.warning` server-side.

### PY-007 Missing/incomplete type hints on public analysis functions

**근거**: app.py: `analyse(close_list, idx_list, sym, window, threshold, min_train, cash, fee, allow_short=False, min_signal=0.0)` (line 189) has zero parameter or return annotations and returns an untyped `dict`; `compare_variants(close, labels, min_train, cash, fee, buy_eq)` (line 211) and `fit_hmm(returns_list)` (line 230) are likewise fully untyped. screen.py: `fetch_close(symbol: str, years: int)` (line 33) has no return type; `analyse_symbol(...)` (line 48) and `screen_universe(...)` (line 80) have no annotations at all. portfolio.py: `simulate(...)` (line 16) and `compute_metrics(daily, closed_trades, frame, initial_cash)` (line 135) have no return type and `closed_trades` is untyped.

**수정안**: Add full signatures, e.g. `def analyse(...) -> dict[str, Any]:` at minimum, but preferably introduce a `TypedDict`/`@dataclass` for the analysis result (`AnalysisResult`) and screener row (`ScreenRow`) so callers get structural typing instead of stringly-keyed dicts; annotate `closed_trades: list[dict[str, Any]]` and add `-> pd.Series | None` to `fetch_close`.

### PY-008 Dead/unused local variables (`gross_pnl`, `pi`)

**근거**: portfolio.py line 38: `gross_pnl = qty * price if side > 0 else -qty * price  # not actual pnl; settlement below` is assigned but never read anywhere in `close_position` — the author's own comment admits it is not the real PnL. screen.py line 57 in `analyse_symbol`: `pi = stationary_distribution(P)` is computed (an eigen-decomposition, non-trivial cost) but `pi` is never referenced afterward and is not included in the returned dict.

**수정안**: Delete `gross_pnl` entirely in portfolio.py. In screen.py, either remove the `stationary_distribution(P)` call (saving an eigendecomposition per screened symbol) or add its value to the returned row if it was intended to be surfaced (e.g., `"stationary_bull_pct"`).

### PY-009 Monolithic module-level script mixing UI, data-fetch, and orchestration with deep nesting

**근거**: From line ~240 to 727 (~490 lines), app.py executes tab rendering as bare module-level statements rather than functions — e.g. the TRANSITION tab's flow diagram (lines 500-530) nests `with tab_mx:` → `with c3:` → `with box(...):` → `for i in range(3):` → `for j in range(3):` → `if i == j or P[i, j] < 0.001: continue`, i.e. 6 levels deep. None of this is callable/testable in isolation; a bug in one tab's rendering can only be found by running the full Streamlit app.

**수정안**: Extract each tab into a `render_overview_tab(res, A, df, ...) -> None` style function taking explicit data arguments (no reliance on module globals `df`, `A`, `res`), reducing nesting via early returns/helper functions (e.g. a `_regime_flow_figure(P) -> go.Figure` pure function), and keep app.py's top level to sidebar-input collection + `render_x_tab(...)` calls.

### PY-010 Sequential per-symbol network fetch in screener loop (N single-ticker calls)

**근거**: `screen_universe` (lines 82-90) loops over `universe` and calls `analyse_symbol` → `fetch_close` once per ticker, each doing its own `yf.download(symbol, ...)` network round-trip. `yfinance` supports batched multi-ticker downloads (`yf.download(["SPY","QQQ",...], ...)`), so for the 13-ticker `DEFAULT_UNIVERSE` this is 13 sequential HTTP calls where one batched call (or a `ThreadPoolExecutor`) would suffice — the analogous pattern to an N+1 query.

**수정안**: Batch-download all symbols in `universe` in one `yf.download(universe, ...)` call (or fetch concurrently with `concurrent.futures.ThreadPoolExecutor`), then slice per-symbol closes from the resulting frame before running the per-symbol regime/backtest analysis.

### PY-011 Repeated magic number for trading days/year and unexplained thresholds

**근거**: `np.sqrt(252)` appears in portfolio.py:154 (Sharpe annualization) and again in app.py:224 (`Buy & Hold` Sharpe in `compare_variants`) and `df.tail(252)` at app.py:446 for the 52-week window — the trading-days-per-year constant is duplicated across two files with no shared name. Similarly, `P[i, j] < 0.001` (app.py:505, edge-hiding cutoff) and `excess_return_pct / 50.0` (screen.py:102, score weighting) are unexplained magic constants.

**수정안**: Define `TRADING_DAYS_PER_YEAR = 252` once (e.g. in a shared `constants.py` or `regime.py`) and import it everywhere annualization is computed; name the flow-diagram edge cutoff (`MIN_EDGE_PROB_TO_DRAW = 0.001`) and the screener score weight (`EXCESS_RETURN_SCORE_DIVISOR = 50.0`) as module-level constants with a comment on their rationale.

### PY-012 Zero test coverage for testable pure logic

**근거**: `find . -iname "*test*"` (excluding `.venv`) returns no matches anywhere in the project. `regime.py` (label_regimes, build_transition_matrix, stationary_distribution, walk_forward_frame) and `portfolio.py` (simulate, compute_metrics) are largely pure, deterministic, numeric functions with no Streamlit dependency — ideal unit-test candidates — yet have 0% coverage against the project's 80% minimum requirement.

**수정안**: Add `pytest` unit tests for `regime.py` (e.g. verify `build_transition_matrix` rows sum to 1, `stationary_distribution` satisfies `pi @ P == pi`, `walk_forward_frame` never leaks future data) and `portfolio.py` (`simulate` on synthetic price/position sequences with known expected equity/PnL), targeting the 80% coverage bar before adding further features.

### SEC-001 Streamlit server binds to all interfaces with zero authentication, confirmed reachable from LAN/WAN

**근거**: run_dashboard.bat launches with `streamlit run app.py --server.headless true --server.port 8501` and never sets `--server.address 127.0.0.1`. `.streamlit/config.toml` has no `[server]` section either, so the default (bind-all) address is used. The included `streamlit.log` proves this is not theoretical: it shows `Network URL: http://192.168.0.78:8501` and `External URL: http://58.238.160.91:8501` — i.e. the app was reachable from other devices on the LAN and was advertising a public IP. There is no login, token, or IP allow-list anywhere in app.py/screen.py, so any LAN device (and potentially the internet, if the router NATs/forwards the port) can drive the app: run analyses, trigger yfinance egress, and view whatever ticker/portfolio data the operator is looking at.

**수정안**: Bind to loopback for a single-user local tool: run with `--server.address 127.0.0.1` (set this in run_dashboard.bat and/or `[server] address = "127.0.0.1"` in .streamlit/config.toml). If LAN/remote access is genuinely needed, put it behind a reverse proxy that enforces authentication (e.g., basic auth / OAuth) and TLS, and do not rely on Streamlit's own listener being exposed directly.

### SEC-002 Unbounded screener input enables remote resource-exhaustion (DoS) once the server is network-reachable

**근거**: `screen_universe(universe, ...)` (app.py line 666-676 passes `universe_text.replace(" ", "").split(",")` with no length/count cap) synchronously calls `analyse_symbol` → `yf.download` for every comma-separated token, for up to 20 years of daily history (years slider max is 20, app.py line 260), with no upper bound on how many tickers can be submitted and no per-request or overall time budget. Combined with SEC-001 (server reachable off-box, no auth), any remote user who can reach port 8501 can paste a very large comma-separated string and force the host to perform a large number of blocking outbound HTTP calls and CPU-bound backtests, tying up the single-threaded Streamlit script run and generating heavy outbound network traffic — a low-cost, high-impact availability attack against the host.

**수정안**: Cap the number of tickers accepted per screener run (e.g., 25-50) and reject/truncate with a clear warning when exceeded; add a wall-clock budget for the whole screening pass; keep the network binding fix from SEC-001 as the primary control since this is only remotely triggerable due to that exposure.

### SEC-003 Ticker/session values are interpolated unescaped into st.markdown(..., unsafe_allow_html=True) HTML

**근거**: `ss["ticker_input"]` is free-text (`h2.text_input("티커", key="ticker_input", ...)`, no charset/length validation) and flows into `active_sym = ss.get("active", {}).get("ticker", ss["ticker_input"]).upper()`, which is then embedded directly into raw HTML rendered with `unsafe_allow_html=True` at multiple sites, e.g. line 279-284 (top bar `<span class="o">{active_sym}</span>`), line 288 (`h1.markdown(f'<div class="mt-title">...{active_sym}</div>', unsafe_allow_html=True)`), and the quote strip at lines 329-338 using `A["ticker"]`. `.upper()` does not strip HTML metacharacters, so a value like `<img src=x onerror=alert(1)>` typed into the ticker box (or selected via the screener's `screen_sel` → `_analyse_screened` path, app.py line 252-254) is rendered as live markup/script in that browser session. Exploitability is limited today (it is the same session/user typing the payload — effectively self-XSS, since there is no URL query-param prefill of the ticker), but it becomes materially worse once combined with SEC-001's network exposure (other LAN users load the same unauthenticated instance and could be socially engineered into pasting a crafted ticker, or a shared/screen-recorded session could execute injected script).

**수정안**: HTML-escape all interpolated user-controlled values before embedding (e.g., `html.escape(active_sym)`), or restrict the ticker/universe fields to a strict allow-list regex (e.g., `^[A-Z0-9.\-]{1,15}$`) before they are used anywhere, including in HTML templates.

### SEC-004 No input validation/allow-list on ticker or screener universe strings

**근거**: `params = dict(ticker=ss["ticker_input"].strip().upper(), ...)` (line 296) and `screen.py` `analyse_symbol`/`screen_universe` accept and forward arbitrary strings straight to `yf.download(sym, ...)` and into HTML (see SEC-003) with only `.strip()`/`.upper()` applied — no format check, no length cap, no character allow-list. This is the root cause enabling SEC-002 and SEC-003, and also means malformed/oversized tickers are sent to the external yfinance/Yahoo Finance API without a sanity check.

**수정안**: Validate ticker strings against a conservative allow-list (letters, digits, `.`, `-`, max ~15 chars) at the point of entry (both the single-ticker box and the screener textarea) before they are used for network calls, caching keys, or HTML rendering.

### SEC-005 yfinance calls have no explicit timeout, risking indefinite hangs

**근거**: `fetch_ohlc` (app.py line 174-185) and `fetch_close` (screen.py line 32-45) call `yf.download(sym, start=..., end=..., progress=False, auto_adjust=True)` with a 2-attempt retry loop but no `timeout=` parameter and no overall deadline. If Yahoo Finance is slow or unresponsive, the blocking call can stall the Streamlit script run for a long time (bounded only by underlying OS/socket defaults, which can be very long), degrading availability — this compounds SEC-002's DoS surface once the app is reachable off-box.

**수정안**: Pass an explicit timeout to yfinance (e.g., `yf.download(..., timeout=10)` or configure the underlying `requests`/`curl_cffi` session with a short timeout) and fail fast with a user-facing error rather than retrying indefinitely.

### SEC-006 Dependencies are unpinned (open-ended >= constraints, no lock file or hashes)

**근거**: All seven dependencies use `>=` with no upper bound (`streamlit>=1.40`, `plotly>=5.20`, `yfinance>=1.7`, `pandas>=2.0`, `numpy>=1.26`, `scikit-learn>=1.4`, `hmmlearn>=0.3`), and there is no lock file (`requirements.lock`, `poetry.lock`, `pip-compile` output) or hash pinning. A fresh `pip install -r requirements.txt` can silently pull in a newer, unvetted, or (in a supply-chain-compromise scenario) malicious release of any of these packages, and reproducibility across machines/time is not guaranteed.

**수정안**: Pin exact versions (or generate a hash-locked file via `pip-compile --generate-hashes`) and update deliberately with `npm audit`/`pip-audit` style review, rather than floating on `>=`.

### SEC-007 Raw exception text surfaced directly to the UI

**근거**: `except Exception as e: st.warning(f"HMM 분석 중 오류: {e}")` renders the raw Python exception message to any viewer. In a single-operator local session this is low risk, but once the instance is network-reachable (SEC-001) it becomes minor information disclosure (library versions, internal state, stack-adjacent details) to any remote viewer.

**수정안**: Log the full exception server-side (e.g., via `logging`) and show a generic, non-technical error message in the UI.
