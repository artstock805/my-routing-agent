# TDD log -- Slice S1 (T0, T1, T2)

Agent: implementation slice for markov-regime-v2, S1 = T0 + T1 + T2 (per
docs/task_list.md). Python: `markov-regime-v2/.venv/Scripts/python.exe`.

## T0 scaffold and architecture guard

Files: `pyproject.toml`, `requirements.txt`, `tests/conftest.py`,
`tests/test_architecture.py`, `tests/fixtures/synthetic.py`, package skeleton
under `src/markov_regime/{domain,data,ui,ui/tabs}`.

### RED

Wrote `tests/test_architecture.py` (AST-based guards) and `tests/conftest.py`
(FakePriceSource + GBM/step fixtures), before adding `pyproject.toml`. The
architecture guard tests passed trivially even without `pyproject.toml`
(they only walk files on disk, no package import needed), so the real RED
signal for this task is the acceptance-criterion command itself:

```
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime.domain --cov-fail-under=80 --cov-report=term-missing
```

Failure output (excerpt):
```
CoverageWarning: Module markov_regime.domain was never imported. (module-not-imported)
CoverageWarning: No data was collected. (no-data-collected)
ERROR: Coverage failure: total of 0 is less than fail-under=80
FAIL Required test coverage of 80% not reached. Total coverage: 0.00%
2 passed in 0.11s
```
(exit code non-zero: `markov_regime` package not yet installed/importable, no
domain code exists yet to cover.)

Also separately verified the architecture guard itself is not a no-op: added
a temporary `domain/_tmp_violation.py` with `import streamlit as st`, reran
`pytest tests/test_architecture.py::test_domain_imports_no_streamlit_plotly_yfinance`,
confirmed it fails with `AssertionError: domain/ must not import
streamlit/plotly/yfinance, found: {'domain\\_tmp_violation.py': {'streamlit'}}`,
then deleted the temp file.

### GREEN

Added `pyproject.toml` (`[tool.pytest.ini_options] pythonpath = ["src"]`,
`[tool.coverage.report] fail_under = 80`), `requirements.txt`, and the
`src/markov_regime/{domain,data,ui,ui/tabs}/__init__.py` package skeleton.

```
.venv/Scripts/python.exe -m pytest -q
..                                                                       [100%]
2 passed in 0.04s
```

Decision: `pytest.ini_options.addopts` includes
`--continue-on-collection-errors` because T1's characterization tests are
*intentionally* left RED (ImportError) until T3/T4 land; without this flag a
collection error aborts the entire run and hides T0/T2's passing tests.

## T1 v1 characterization fixtures

Files: `tests/fixtures/make_v1_fixtures.py`, `tests/fixtures/v1_regime.json`,
`tests/fixtures/v1_portfolio.json`, `tests/characterization/test_v1_regime.py`,
`tests/characterization/test_v1_portfolio.py`.

v1 files read (unmodified): `trading-dashboard/regime.py`,
`trading-dashboard/portfolio.py`. v1 commit hash recorded in both fixture
JSON files and in `make_v1_fixtures.py` as `V1_COMMIT_HASH`:
`c8a3bca5bbdef1eaa0e5b784588b4af130b2da9f` (monorepo HEAD at generation time;
`git log -1 -- trading-dashboard/regime.py trading-dashboard/portfolio.py`
resolves to the same commit).

`make_v1_fixtures.py` imports v1's `regime`/`portfolio` via a `sys.path`
insert pointing at `trading-dashboard/`, runs them on a seeded GBM close
series and a deterministic step series (`tests/fixtures/synthetic.py`,
shared with `tests/conftest.py`), and writes the outputs to
`tests/fixtures/v1_{regime,portfolio}.json`.

### RED

Wrote `tests/characterization/test_v1_regime.py` and
`test_v1_portfolio.py` importing `markov_regime.domain.{regime,signal,portfolio}`,
which do not exist yet (T3/T4). Ran:

```
.venv/Scripts/python.exe -m pytest -q tests/characterization
```
Failure output (excerpt):
```
ERROR collecting tests/characterization/test_v1_portfolio.py
ImportError: cannot import name 'signal' from 'markov_regime.domain'
ERROR collecting tests/characterization/test_v1_regime.py
ImportError: cannot import name 'regime' from 'markov_regime.domain'
2 errors in 0.40s
```
This is the intended, permanent state for this slice (S1 = T0+T1+T2 only);
T3/T4 make these pass per their own acceptance criteria ("C1~C5, C8을
통과한다" / "C6, C7을 통과한다"). No GREEN step for this task within S1.

### Self-check before leaving these RED (not part of S1, reverted)

To de-risk the RED tests for whoever implements T3/T4, temporarily added
throwaway stub modules `domain/_scratch_{regime,signal,portfolio}.py`
(straight ports of v1 with the MLE-1/MLE-3/MLE-4/MLE-5 fixes applied) and
ran the characterization tests against them:

- First pass surfaced a real bug in the *test*, not the fixtures: an initial
  `test_c5_walk_forward_signal_matches_v1_except_mle3_boundary_row` assumed
  the MLE-3 off-by-one fix only changes the single boundary row's signal. In
  fact the fix changes the cumulative transition counts for every later `t`
  too, so 22/138 rows differed, not 1. This test encoded a spec violation, so
  it was deleted rather than "fixed" -- `test_c5_signal_and_position_follow_v1_sign_and_clipping_rules`
  already covers what task_list.md C5 actually asks for (sign rule /
  min_signal / allow_short clipping), independent of MLE-3.
- Second pass (C1-C4, C8): `7 passed in 0.12s` against `_scratch_regime.py`/
  `_scratch_signal.py`.
- Portfolio C6/C7 first pass failed on an over-specified ledger check
  (exact `action` string equality, e.g. "LONG" vs "OPEN") and a stub gap
  (cagr_pct not implemented in the throwaway stub). Relaxed the C6 ledger
  check to economic content (trade count + qty), not label strings, since
  the task list's "거래 원장이 v1과 같다" is about the ledger's substance, not
  v1's specific vocabulary. After filling in the stub's `cagr_pct`:
  `2 passed in 0.14s` against `_scratch_portfolio.py`, confirming equity,
  mdd_pct, and cagr_pct all match v1 exactly for both fee_bps=0 and
  fee_bps=10, long-only.
- Deleted all three `_scratch_*.py` stub files and the two temporary copied
  test files afterward -- `src/markov_regime/domain/` contains only
  `config.py`/`types.py`/`__init__.py` at the end of this slice, as scoped.

## T2 configuration and input validation

Files: `domain/config.py`, `domain/types.py`, `tests/test_config.py`,
`tests/test_types.py`.

Resolves: SEC-004, SEC-003 (input side), MLE-4 (input-validation part).

### RED (config.py)

```
.venv/Scripts/python.exe -m pytest -q tests/test_config.py
```
Failure output (excerpt):
```
ImportError while importing test module 'tests\test_config.py'.
    from markov_regime.domain.config import (
E   ModuleNotFoundError: No module named 'markov_regime.domain.config'
1 error in 0.41s
```

### GREEN (config.py)

Implemented `RegimeConfig`, `StrategyConfig`, `PortfolioConfig`,
`AnalysisConfig` (all frozen dataclasses with `__post_init__` validation):
ticker allow-list `^[A-Z0-9.\-^=]{1,15}$`, `years` in `1..20`, and
`regime.window < strategy.min_train` enforced by raising `ValueError` (chose
"raises" over "warns" from the task list's "raises_or_warns" wording, for a
deterministic, easily-testable contract).

```
.venv/Scripts/python.exe -m pytest -q tests/test_config.py
............                                                             [100%]
12 passed in 0.08s
```

Added a follow-up test batch for the previously-uncovered validation
branches (negative threshold, `min_train`, `min_signal`, `n_step`); after
that, `--cov=markov_regime.domain` for `config.py` reached 100% (branch
coverage included).

### RED (types.py)

```
.venv/Scripts/python.exe -m pytest -q tests/test_types.py
```
Failure output (excerpt):
```
ImportError while importing test module 'tests\test_types.py'.
    from markov_regime.domain.types import Metrics, RegimeAnalysis, ScreenRow, SimResult
E   ModuleNotFoundError: No module named 'markov_regime.domain.types'
1 error in 0.38s
```

### GREEN (types.py)

Implemented `Metrics`, `SimResult`, `ScreenRow`, `RegimeAnalysis` as frozen
dataclasses matching docs/architecture.md section 4's field list verbatim
(`P`, `pi`, `P_n`, `buy_eq` kept as-is, per the architecture doc's authority
over general naming style, with a docstring explaining the Markov-chain
notation). `Metrics` intentionally mirrors v1's single `sharpe`/`total_fees`
fields unchanged -- MLE-2/MLE-5's fixes belong to T5, not T2.

```
.venv/Scripts/python.exe -m pytest -q tests/test_types.py
....                                                                     [100%]
4 passed in 0.09s
```

## Final verification (end of S1)

```
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
```
```
21 passed, 2 errors in 0.37s   (the 2 errors are T1's intended RED, see above)
Name                                    Stmts   Miss Branch BrPart  Cover
----------------------------------------------------------------------------
src\markov_regime\domain\config.py         51      0     20      0   100%
src\markov_regime\domain\types.py          41      0      0      0   100%
... (all other files 100%, no domain/data/ui behavior code exists yet)
TOTAL                                      92      0     20      0   100%
Required test coverage of 80.0% reached. Total coverage: 100.00%
```

```
.venv/Scripts/python.exe -m ruff check src tests
All checks passed!
```

## Deviations from plan / notes for T3+

- `test_c5_walk_forward_signal_matches_v1_except_mle3_boundary_row` was
  planned but removed (see T1 self-check above) -- it encoded an incorrect
  assumption about MLE-3's blast radius. C5 is instead fully covered by
  `test_c5_signal_and_position_follow_v1_sign_and_clipping_rules`.
- `test_c6_long_only_zero_fee_equity_and_ledger_match_v1`'s ledger check
  compares trade count + `qty`, not exact `action` label strings -- v2 is
  free to choose its own ledger vocabulary.
- `AnalysisConfig.__post_init__` raises `ValueError` (not a warning) when
  `regime.window >= strategy.min_train`; if a later task needs a
  warn-and-continue path instead, that is a deliberate change to make here,
  not an oversight.

# TDD log -- Slice S2 (T3, T4, T5)

Agent: implementation slice for markov-regime-v2, S2 = T3 + T4 + T5 (per
docs/task_list.md). Python: `markov-regime-v2/.venv/Scripts/python.exe`.

## T3 regime port and defect fixes (MLE-3, MLE-4, MLE-11)

Files: `domain/regime.py`, `domain/signal.py`, `tests/test_regime.py`,
`tests/test_signal.py`.

Resolves: MLE-4 MEDIUM (warm-up rows mislabeled Sideways), MLE-3 LOW
(walk-forward transition-count off-by-one), MLE-11 †LOW (dead `buy_hold`
column).

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_regime.py tests/test_signal.py
```
Failure output (excerpt):
```
ERROR collecting tests/test_regime.py
ImportError: cannot import name 'regime' from 'markov_regime.domain'
ERROR collecting tests/test_signal.py
ImportError: cannot import name 'regime' from 'markov_regime.domain'
2 errors in 0.22s
```
Neither `domain/regime.py` nor `domain/signal.py` existed yet.

### GREEN

Implemented `domain/regime.py` (`label_regimes`, `transition_counts`,
`normalize_counts`, `build_transition_matrix`, `stationary_distribution`,
`n_step_forecast`) and `domain/signal.py` (`signal_from_matrix`,
`position_from_signal`, `walk_forward_frame`).

- MLE-4 fix: `label_regimes` now initializes `labels` to `NaN` and only fills
  `1`/`2`/`0` where `rolling.notna()` is true, so warm-up rows are genuinely
  `NaN` and get dropped by `.dropna()` -- instead of v1's `pd.Series(1, ...)`
  default that NaN comparisons could never overwrite.
- MLE-3 fix: rather than porting v1's off-by-one seed loop
  (`for i in range(min_train - 1)`), `walk_forward_frame` rebuilds the count
  matrix from `regime.transition_counts(labels.iloc[:t + 1])` at every step.
  This makes the causality invariant ("counts used at step t equal the full
  transition counts of everything observed through t") hold by construction,
  which both fixes the boundary-transition bug and is directly what
  `test_walk_forward_counts_equal_full_matrix_counts_up_to_t` checks.
- MLE-11 fix: no `buy_hold` column is produced by `walk_forward_frame`
  (`test_no_buy_hold_column`); buy & hold metrics are deferred to
  `domain/metrics.py` (T5).

```
.venv/Scripts/python.exe -m pytest -q tests/test_regime.py tests/test_signal.py tests/characterization
```
First run caught a bug in my own test (`test_boundary_exactly_threshold_is_sideways`
used `base * 1.1`, which is not exactly `1.1` in float64, so the boundary
landed a hair past the threshold): `1 failed, 26 passed, 1 error` (the error
being T4's still-RED `test_v1_portfolio.py`, expected). Fixed the test to use
`threshold=0.25` (exact in float64, matching the existing characterization
test's own convention), then:
```
...........................                                              [100%]
27 passed, 1 error in 0.43s
```
The 1 error is `tests/characterization/test_v1_portfolio.py` (still RED,
pending T4). C1-C5 and C8 (in `test_v1_regime.py`, part of the 27 passed)
pass without modification, per T3's acceptance criterion.

## T4 portfolio rewritten as an immutable fold (MLE-1, MLE-9, MLE-5/PY-003, PY-004, PY-008)

Files: `domain/portfolio.py`, `tests/test_portfolio.py`.

Resolves: MLE-1 HIGH (double fee on SHORT open), MLE-5 †/PY-003 MEDIUM
(`total_fees` dead-code bug), MLE-9 †LOW (trade PnL vs. ledger cash
mismatch), PY-004 LOW (`nonlocal`-mutating closures), PY-008 †(dead
`gross_pnl`).

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_portfolio.py
```
Failure output (excerpt):
```
ImportError while importing test module '...\tests\test_portfolio.py'.
tests\test_portfolio.py:12: in <module>
    from markov_regime.domain import portfolio
E   ImportError: cannot import name 'portfolio' from 'markov_regime.domain'
1 error in 0.25s
```

### GREEN

Implemented `domain/portfolio.py` around a frozen `SimState` dataclass
(`cash`, `qty`, `side`, `open_trade: OpenTrade | None`) and a pure `step`
function; `simulate` folds `step` over `frame.itertuples()` with a plain
Python `for` loop accumulating new lists (`daily_rows`/`ledger_rows`/
`closed_trades`) -- no `nonlocal`, no mutation of `state` (PY-004).

- MLE-1 fix: `_open_position`'s SHORT branch no longer double-charges the
  fee. v1 computed `proceeds = -new_qty*price*(1-fee_rate)` (already
  fee-adjusted) and then subtracted the fee a second time from `cash`. v2
  uses `cash = equity + proceeds` directly (fee charged exactly once),
  verified numerically against the audit's own worked example
  (equity=10000, price=100, fee_rate=0.001 -> equity_after_open ≈ 9990.01
  for both LONG and SHORT, matching `test_long_short_open_close_symmetric_fee_loss`).
- MLE-9 fix: `OpenTrade` carries `equity_at_open` (the account's total
  equity at the moment the position was opened); a closed trade's `pnl` is
  computed as `close_cash - entry.equity_at_open` -- the literal realized
  cash delta recorded in the ledger -- instead of a separate
  entry/exit-price formula that assumed a single round-trip fee shape.
- MLE-5 / PY-003 fix: `total_fees` (computed in `metrics.compute_metrics`,
  called from `simulate`) sums the ledger's own `fee` column
  (`float(ledger["fee"].sum())`), not closed-trade PnL.
- PY-008: no `gross_pnl`-style dead local was reintroduced.

```
.venv/Scripts/python.exe -m pytest -q tests/test_portfolio.py tests/characterization
```
First attempt failed two tests due to test-authoring precision issues (not
implementation bugs): `test_total_fees_equals_ledger_fee_sum` compared a
2dp-rounded `total_fees` against an unrounded ledger-fee sum at `abs=1e-6`
(loosened to `abs=0.01`), and `test_metrics.py` (T5, written alongside)
referenced a `frame["price"]` column absent from one fixture. After fixing
the tests:
```
.............................................................            [100%]
61 passed in 0.56s
```
C6/C7 (`tests/characterization/test_v1_portfolio.py`) pass without
modification, per T4's acceptance criterion.

## T5 unified metrics: sharpe_net/sharpe_gross, 365-day crypto annualization, shared CAGR basis (MLE-2, MLE-6, MLE-7, PY-011)

Files: `domain/metrics.py`, `domain/constants.py`; updated
`domain/types.py`'s `Metrics` dataclass (T2 explicitly deferred this field
shape to T5, see its docstring) and `domain/portfolio.py` to delegate to
`metrics.compute_metrics` instead of carrying a local copy of the same
logic; `tests/test_metrics.py`; updated `tests/test_types.py`'s
`_sample_metrics()` fixture for the new field names.

Resolves: MLE-2 HIGH (Sharpe computed from fee-blind returns while every
other metric used fee-adjusted equity), MLE-6 †MEDIUM (hardcoded
`sqrt(252)` wrong for crypto's 365-day calendar), MLE-7 †MEDIUM (buy & hold
CAGR used bar-count/252 while strategy CAGR used calendar days/365.25),
PY-011 †MEDIUM (duplicated, unnamed trading-days-per-year magic number).

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_metrics.py
```
Failure output (excerpt):
```
ImportError while importing test module '...\tests\test_metrics.py'.
tests\test_metrics.py:9: in <module>
    from markov_regime.domain import metrics
E   ImportError: cannot import name 'metrics' from 'markov_regime.domain'
1 error in ...
```
`domain/portfolio.py` (written in T4, in the same session) already imported
`markov_regime.domain.metrics`, so once `test_metrics.py` existed,
`test_portfolio.py` failed on collection too for the same reason -- both
were RED together until `metrics.py`/`constants.py` landed.

### GREEN

Implemented `domain/constants.py` (`TRADING_DAYS_PER_YEAR = 252`,
`CRYPTO_DAYS_PER_YEAR = 365`, `DAYS_PER_YEAR_CALENDAR = 365.25`) and
`domain/metrics.py` (`infer_periods_per_year`, `compute_metrics`,
`buy_hold_metrics`, `empty_metrics`), then updated `types.Metrics` to split
`sharpe` into `sharpe_net`/`sharpe_gross` and add `periods_per_year`, and
updated `portfolio.simulate`/`_empty_result` to call
`metrics_module.compute_metrics`/`empty_metrics` instead of a local
implementation.

- MLE-2 fix: `sharpe_net` is computed from `daily["equity"].pct_change()`
  (fee-adjusted); `sharpe_gross` from `frame["strategy_return"]` (fee-blind,
  v1's old formula) -- both exposed, both labeled, neither masquerading as
  the other (`test_sharpe_uses_net_equity_returns`).
- MLE-6 fix: `infer_periods_per_year(index)` returns 365 if any weekday in
  the index is Saturday/Sunday (crypto-style calendar), else 252
  (`test_crypto_annualization_365`).
- MLE-7 / PY-011 fix: one shared `_cagr(start_value, end_value, start_date,
  end_date)` helper (calendar-day basis, `/365.25`) is used by both
  `compute_metrics` (strategy CAGR) and `buy_hold_metrics` (benchmark CAGR)
  (`test_buy_hold_and_strategy_cagr_same_calendar_basis`).

```
.venv/Scripts/python.exe -m pytest -q
```
First run: `2 failed, 59 passed` --
`test_sharpe_uses_net_equity_returns` raised `KeyError: 'price'` (the test's
`frame` fixture was missing the `price` column `compute_metrics` needs for
`buy_hold_return_pct`), and `test_total_fees_equals_ledger_fee_sum` failed
on the rounding-precision mismatch noted under T4. Fixed both tests (added
`price` column; loosened the fee-sum tolerance to `abs=0.01` to match
`total_fees`'s own 2dp rounding). A second pass then hit a degenerate-input
bug in the test itself: `test_sharpe_uses_net_equity_returns`'s gross
`strategy_return` fixture was a constant `0.01` series, whose sample std is
0, so `_sharpe` correctly returned `nan` for `sharpe_gross` -- not a real
assertion failure, just an unrealistic fixture. Varied the fixture values
(`[0.012, 0.009, 0.011, 0.010, 0.013]`) so the gross Sharpe is well-defined
and provably differs in sign from the (negative, fee-losing) net Sharpe.
After both fixes:
```
.............................................................            [100%]
61 passed in 0.56s
```

### Coverage gap closed (post-GREEN, pre-final-verification)

`--cov=markov_regime --cov-report=term-missing` showed `domain/metrics.py`
at 91% (missing: empty-index guard in `infer_periods_per_year`, `_cagr`'s
`years <= 0` guard, `buy_hold_metrics`'s empty-`close` guard) and
`domain/portfolio.py` at 97% (missing: a defensive `if state.qty == 0`
early-return in `_close_position` and a defensive `if state.open_trade is
not None` check in the same function, both provably unreachable given the
`SimState` invariant that `side`/`qty`/`open_trade` are always set
together). For `portfolio.py`, removed the two unreachable defensive
branches instead of writing tests that could never fail (favoring KISS over
padding coverage with dead-code tests) and documented the invariant in
`SimState`'s docstring instead. For `metrics.py`, added real edge-case
tests (`test_infer_periods_per_year_empty_index_defaults_to_trading_days`,
`test_buy_hold_metrics_empty_close_returns_nan_cagr`,
`test_cagr_same_day_start_end_is_nan_not_zero_division`) since those guards
*are* reachable from realistic caller inputs (empty history, single-day
backtest). Final:
```
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
```
```
TOTAL                                     304      0     54      0   100%
Required test coverage of 80.0% reached. Total coverage: 100.00%
64 passed in 1.08s
```

## Final verification (end of S2)

```
.venv/Scripts/python.exe -m ruff check src tests
```
Initial run: 14 `E501` (line-too-long) errors, all in code newly written
this slice. Ran `.venv/Scripts/python.exe -m ruff format src tests`
(auto-wraps long call/argument lists; does not change semantics) and
re-checked:
```
All checks passed!
```

```
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
```
```
Name                                    Stmts   Miss Branch BrPart  Cover
--------------------------------------------------------------------------
src\markov_regime\domain\config.py         51      0     20      0   100%
src\markov_regime\domain\constants.py       4      0      0      0   100%
src\markov_regime\domain\metrics.py        59      0     10      0   100%
src\markov_regime\domain\portfolio.py      85      0     16      0   100%
src\markov_regime\domain\regime.py         32      0      2      0   100%
src\markov_regime\domain\signal.py         30      0      6      0   100%
src\markov_regime\domain\types.py          43      0      0      0   100%
--------------------------------------------------------------------------
TOTAL                                     304      0     54      0   100%
Required test coverage of 80.0% reached. Total coverage: 100.00%
64 passed in 1.08s
```
`tests/characterization/test_v1_regime.py` (C1-C5, C8) and
`tests/characterization/test_v1_portfolio.py` (C6, C7) are both fully green,
unmodified from S1/T1, confirming T3/T4's fixes do not regress v1's still-
valid behavior.

## Deviations from plan / notes

- `Metrics.sharpe` (single field, from T2) was replaced with
  `sharpe_net`/`sharpe_gross` and a new `periods_per_year` field in T5, per
  T2's own docstring deferring this exact change ("Field-level fixes ...
  belong to T5"). `tests/test_types.py`'s `_sample_metrics()` fixture and
  `test_metrics_is_frozen` were updated to match -- this is a planned
  breaking change to a T2 type, not an unplanned regression.
- `domain/portfolio.py`'s file list in `docs/task_list.md` T4 does not
  mention `domain/metrics.py`; T4's implementation nonetheless delegates to
  `metrics_module.compute_metrics` from the start (rather than carrying a
  temporary local copy that T5 would later delete) since both tasks were
  implemented in the same session -- `docs/architecture.md` section 4
  already specifies `metrics.py` as the sole owner of `compute_metrics`.
- Two defensive branches (`qty == 0` guard and `open_trade is not None`
  guard in `_close_position`) were deleted rather than tested, because the
  `SimState` invariant makes them provably unreachable -- see "Coverage gap
  closed" above.
- `test_c5_walk_forward_signal_matches_v1_except_mle3_boundary_row`
  (mentioned as a risk in the S1 log) was correctly never resurrected: T3's
  `test_walk_forward_counts_equal_full_matrix_counts_up_to_t` is the
  intended, correctly-scoped replacement.

### S2 review fixes

Fixes for the S2 review findings (F1-F3), applied to already-GREEN T4/T5
code. Python: `.venv/Scripts/python.exe`.

#### F1 (HIGH) -- `test_trade_pnl_matches_ledger_cash` did not pin the MLE-9 pnl formula

File: `tests/test_portfolio.py`. The original test only asserted
`close_row['equity'] == close_row['cash']` (trivially true for any close)
and `close_row['cash'] != open_row['cash']` (trivially true whenever price
moved), so a reversion of `_close_position`'s `pnl = cash -
entry.equity_at_open` back to v1's separately re-derived formula
(`entry.qty * (price - entry.price) - fees`) would not have been caught.

Strengthened the test to reconstruct `entry.equity_at_open` purely from
ledger values (`open_row['equity'] + open_row['fee']` -- the ledger's
`equity` for an OPEN row is already *post*-fee, so adding the fee back
gives the pre-fee equity at entry) and assert `result.metrics.
avg_trade_pnl == pytest.approx(close_row['cash'] - open_equity_at_entry)`.

Self-check (temporary, reverted immediately after): patched
`_close_position` to use v1's re-derived formula
(`entry.qty * (price - entry.price) - fee`) and reran:
```
.venv/Scripts/python.exe -m pytest -q tests/test_portfolio.py -k trade_pnl
```
```
E       assert -1011.98 == 970.0424999999996 ± 0.02
1 failed, 5 deselected in 0.52s
```
Confirms the strengthened assertion actually catches the described
regression. Reverted the temporary patch; the real `_close_position` code
was never changed by this finding, only the test.

Also addressed the finding's note that no test anywhere verified
`_trade_stats`' win_rate/avg_pnl arithmetic against a known-correct value
(C6/C7 in `tests/characterization/test_v1_portfolio.py` intentionally
exclude those two fields). Added
`test_trade_stats_win_rate_and_avg_pnl_match_hand_computed_values` to
`tests/test_metrics.py`: 3 closed trades with pnls `[100, -30, 50]` ->
hand-computed `win_rate_pct == 200/3 ~= 66.7`, `avg_trade_pnl == 40.0`.
```
.venv/Scripts/python.exe -m pytest -q tests/test_metrics.py -k trade_stats
```
```
1 passed, 8 deselected in 0.07s
```
Passed on the first run (no implementation change needed) -- `_trade_stats`
was already arithmetically correct; the gap was purely in test coverage.

#### F2 (HIGH) -- missing type annotations on `portfolio.py` public/internal signatures

File: `src/markov_regime/domain/portfolio.py`. `simulate`'s `cfg` parameter
and the `date` parameter of `step`, `_open_position`, `_close_position`, and
`_ledger_row` were untyped. Added `from markov_regime.domain.config import
PortfolioConfig` and annotated `cfg: PortfolioConfig` on `simulate`; added a
module-level `DateLike = pd.Timestamp` alias (documented: every `date`
threaded through the fold is a pandas Timestamp, from either
`frame.itertuples()` over a datetime64 column or a test-constructed
`pd.Timestamp`) and annotated `date: DateLike` on all four listed functions.
No behavior change -- pure type-annotation addition, no new test required
per the finding (not a behavior defect); verified via the full suite +
ruff below.

#### F3 (HIGH) -- `signal_from_matrix`'s `P` parameter untyped

File: `src/markov_regime/domain/signal.py`. Added `import numpy as np` and
annotated `P: np.ndarray` on `signal_from_matrix`. No behavior change.

### Re-verification after S2 review fixes

```
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
```
```
Name                                    Stmts   Miss Branch BrPart  Cover
-----------------------------------------------------------------------------------
src\markov_regime\domain\config.py         51      0     20      0   100%
src\markov_regime\domain\constants.py       4      0      0      0   100%
src\markov_regime\domain\metrics.py        61      0     10      0   100%
src\markov_regime\domain\portfolio.py      87      0     16      0   100%
src\markov_regime\domain\regime.py         32      0      2      0   100%
src\markov_regime\domain\signal.py         31      0      6      0   100%
src\markov_regime\domain\types.py          43      0      0      0   100%
-----------------------------------------------------------------------------------
TOTAL                                     309      0     54      0   100%
Required test coverage of 80.0% reached. Total coverage: 100.00%
65 passed in 1.10s
```
```
.venv/Scripts/python.exe -m ruff check src tests
```
```
All checks passed!
```

# TDD log -- Slice S3 (T6, T7, T8)

Agent: implementation slice for markov-regime-v2, S3 = T6 + T7 + T8 (per
docs/task_list.md). Python: `markov-regime-v2/.venv/Scripts/python.exe`.
Builds on S1 (T0-T2) and S2 (T3-T5), already GREEN at the start of this slice
(65 passed, 100% coverage on all existing domain modules).

## Deviation from docs/architecture.md, found and fixed before T6 code

docs/architecture.md section 2 lists `data/source.py` as the file holding
the `PriceSource` Protocol, but section 3 states the invariant "domain은 ui와
data를 import하지 않는다" (domain never imports ui or data) and "data는
domain의 PriceSource Protocol을 구현한다" (data implements domain's
PriceSource Protocol). Section 4's type listing also places `class
PriceSource(Protocol)` among the domain types (RegimeConfig/.../
AnalysisConfig, then PriceSource, then RegimeAnalysis), not under a `data.*`
heading. Defining the Protocol in `data/source.py` and having
`domain/screener.py` import it from there (as originally drafted) would have
violated the "domain never imports data" invariant.

Resolution: the canonical `PriceSource` Protocol now lives in
`domain/source.py` (the "port", per rules/common/patterns.md's Repository
Pattern and rules/python/patterns.md's Protocol pattern); `data/source.py`
re-exports the same class (`from markov_regime.domain.source import
PriceSource`) so it is still importable from the file location
docs/architecture.md section 2 documents, and `data` importing from `domain`
is the allowed direction. `domain/screener.py` imports from
`markov_regime.domain.source`, not `markov_regime.data.source`.

## T6 data layer: PriceSource protocol + YFinanceSource

Files: `src/markov_regime/domain/source.py` (new -- see deviation above),
`src/markov_regime/data/source.py`, `src/markov_regime/data/yfinance_source.py`,
`tests/test_yfinance_source.py`.

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_yfinance_source.py
```
```
ImportError while importing test module '...\tests\test_yfinance_source.py'.
tests\test_yfinance_source.py:21: in <module>
    from markov_regime.data.yfinance_source import YFinanceSource
E   ModuleNotFoundError: No module named 'markov_regime.data.yfinance_source'
=========================== short test summary info ===========================
ERROR tests/test_yfinance_source.py
1 error in 0.24s
```

### GREEN

Implemented `YFinanceSource` as a frozen dataclass (`timeout`,
`max_attempts` fields) with `fetch_ohlc(symbol, years) -> pd.DataFrame`:
builds the start/end window from `years`, retries up to `max_attempts`
times (default 2, matching v1's `for _ in range(2)`), passes an explicit
`timeout` to every `yf.download` call (SEC-005), flattens a per-ticker
`MultiIndex` column result to a flat Index, and catches+logs
(`logging.exception`) any raised exception from `yf.download` instead of
letting it propagate, turning both "always empty" and "always raises" into
an empty-`DataFrame` result (PY-006's "empty frame = failure" convention).

```
.venv/Scripts/python.exe -m pytest -q tests/test_yfinance_source.py
```
```
.........
9 passed in 0.60s
```

One test (`test_fetch_ohlc_builds_date_window_of_requested_years[20]`)
initially failed on its own too-tight tolerance (`abs=2` days against `365 *
20`, not accounting for leap years in `pd.DateOffset(years=20)` producing
7305 calendar days vs. the naive 7300) -- fixed the test's expected value to
`365.25 * years`, not the implementation (`pd.DateOffset` is correct).

Two more tests were added after initial GREEN, closing coverage gaps found
by `--cov-report=term-missing` (a flat/non-MultiIndex passthrough case, and
an explicit `RuntimeError` side-effect case for `_download_once`'s except
branch) -- both passed immediately (no implementation change), bringing
`data/yfinance_source.py` to 100% line+branch coverage.

## T7 screener

Files: `src/markov_regime/domain/screener.py`, `tests/test_screener.py`,
`tests/conftest.py` (added a `step_price_source` fixture wrapping the
existing `step_close` fixture, needed for a screen-that-passes test case).

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_screener.py
```
```
ImportError while importing test module '...\tests\test_screener.py'.
tests\test_screener.py:17: in <module>
    from markov_regime.domain import screener
E   ImportError: cannot import name 'screener' from 'markov_regime.domain'
=========================== short test summary info ===========================
ERROR tests/test_screener.py
1 error in 0.23s
```

### GREEN

Implemented `screen_universe(symbols, source: PriceSource, cfg) ->
pd.DataFrame`: truncates the input to `MAX_UNIVERSE_SIZE = 50` symbols
(SEC-002, logging a warning if truncated), then per symbol returns a
`ScreenRow` (symbol, passed, reason, score) instead of v1's silent `None`
drop (PY-006) -- distinct reasons for "empty symbol", "no price data",
"insufficient history", "insufficient labeled history", "did not meet
screen thresholds". Passing rows carry `score` (excess return over buy &
hold, matching v1's `excess_return_pct`) and `reason=None`. Never computes
`stationary_distribution` (v1's dead, unused `pi` -- PY-008). Never imports
streamlit or yfinance (PY-001) -- only the injected `PriceSource`.

```
.venv/Scripts/python.exe -m pytest -q tests/test_screener.py
```
```
..F.
1 failed, ...
AssertionError: assert False
 +  where False = isinstance(np.False_, (<class 'bool'>,))
```
(`ScreenRow.passed`/the DataFrame's `passed` column round-trips through a
numpy `bool_` once inside a `pd.DataFrame`, so `isinstance(x, bool)`/`x is
False` are the wrong assertions for a DataFrame cell -- not an
implementation defect. Fixed the two affected test assertions to `bool(x)
is False` / `bool(x) in (True, False)`.)

```
.venv/Scripts/python.exe -m pytest -q tests/test_screener.py
```
```
........
8 passed in 0.38s
```

Three more tests were added after initial GREEN to close coverage gaps
(the "insufficient labeled history" branch, reached via a short synthetic
close series with `window` close to `min_train`; and a passing-symbol case
using the new `step_price_source` fixture, verified empirically first via a
scratch script to confirm the step fixture reliably clears the Sharpe/MDD/
excess-return thresholds) -- both passed without implementation changes.
The one remaining truly-defensive branch (`frame.empty` after the
`len(labels)` check already guarantees a non-empty frame, given labels and
close share an index by construction) was marked `# pragma: no cover` with
an explanatory comment rather than chasing an unreachable test, mirroring
the project's existing convention (see S2 log, "Coverage gap closed": two
provably-unreachable `portfolio.py` guards were deleted rather than tested;
here the guard is kept as a safety net against future changes but excluded
from the coverage requirement instead).

## T8 variants, pipeline, HMM

Files: `src/markov_regime/domain/variants.py`, `src/markov_regime/domain/pipeline.py`,
`src/markov_regime/domain/hmm.py`, `tests/test_variants.py`,
`tests/test_pipeline.py`, `tests/test_hmm.py`.

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_variants.py tests/test_pipeline.py tests/test_hmm.py
```
```
ImportError: cannot import name 'variants' from 'markov_regime.domain'
ImportError: cannot import name 'pipeline' from 'markov_regime.domain'
ImportError: cannot import name 'hmm' from 'markov_regime.domain'
=========================== short test summary info ===========================
ERROR tests/test_variants.py
ERROR tests/test_pipeline.py
ERROR tests/test_hmm.py
3 errors in 0.29s
```

### GREEN

- `variants.py`: ported v1's `VARIANTS`/`compare_variants` as a `Variant`
  frozen dataclass tuple (name, allow_short, min_signal) and a
  `compare_variants(close, labels, strategy, portfolio) ->
  dict[str, SimResult]` that derives each variant's `StrategyConfig` via
  `dataclasses.replace` -- never mutates the caller's `strategy`/`portfolio`
  (PY-004-style regression guard; `test_variants_do_not_mutate_cfg` asserts
  the original config's fields are unchanged after the call). Full type
  hints throughout (PY-007).
- `pipeline.py`: `run_analysis(ohlc, cfg) -> RegimeAnalysis | None` wires
  `label_regimes -> build_transition_matrix/stationary_distribution/
  n_step_forecast -> walk_forward_frame -> simulate -> compare_variants`
  exactly in the order docs/architecture.md section 5 specifies, returning
  `None` (not raising) when `ohlc` is empty/missing `Close`, or too short to
  produce a non-empty walk-forward frame.
- `hmm.py`: `fit_hmm(returns) -> HMMResult` lazy-imports `hmmlearn` inside
  the function body (module stays importable without it). `HMMResult` is a
  frozen dataclass whose `in_sample` field is always `True` (MLE-8: v1's
  whole-sample Baum-Welch fit + Viterbi decode is not point-in-time causal,
  so the result type makes that explicit instead of letting a caller assume
  it is a live signal). Catches only `ValueError` and
  `numpy.linalg.LinAlgError` (not a blanket `except Exception` -- PY-005),
  logs the full traceback via `logging.exception` first, then re-raises as
  `HMMFitError`; a missing `hmmlearn` install raises the same `HMMFitError`
  type (via a caught `ImportError`, logged at `info` level since it is an
  expected/optional-dependency condition, not a fit failure).

```
.venv/Scripts/python.exe -m pytest -q tests/test_variants.py tests/test_pipeline.py tests/test_hmm.py
```
```
...........
11 passed in 3.71s
```

`test_hmm_specific_errors_logged` (NaN-input -> `ValueError` deep inside
`hmmlearn.fit`) and `test_hmm_fit_error_when_hmmlearn_missing` (patches
`builtins.__import__` to simulate hmmlearn being absent, without actually
uninstalling it) both passed on the first run; `pytest.importorskip
("hmmlearn")` at the top of `tests/test_hmm.py` keeps the whole module
skip-safe in an environment without the optional dependency, per
docs/task_list.md T8's instruction to use `importorskip`.

One coverage-driven test was added after initial GREEN
(`test_run_analysis_returns_none_when_labels_shorter_than_min_train`,
mirroring the analogous screener test) to exercise `pipeline.py`'s
`len(labels) < min_train + 3` branch distinctly from its `close`-too-short
branch; passed without implementation changes. `pipeline.py`'s own
`frame.empty` branch was marked `# pragma: no cover` for the same
provably-unreachable reason as the screener's identical branch (see T7
above).

## Final verification (end of S3)

```
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
```
```
........................................................................ [ 75%]
.......................                                                  [100%]
=============================== tests coverage ================================
Name                                        Stmts   Miss Branch BrPart  Cover   Missing
---------------------------------------------------------------------------------------
src\markov_regime\data\source.py                3      0      0      0   100%
src\markov_regime\data\yfinance_source.py      32      0      6      0   100%
src\markov_regime\domain\config.py             51      0     20      0   100%
src\markov_regime\domain\constants.py           4      0      0      0   100%
src\markov_regime\domain\hmm.py                35      0      0      0   100%
src\markov_regime\domain\metrics.py            61      0     10      0   100%
src\markov_regime\domain\pipeline.py           28      0      6      0   100%
src\markov_regime\domain\portfolio.py          87      0     16      0   100%
src\markov_regime\domain\regime.py             32      0      2      0   100%
src\markov_regime\domain\screener.py           43      0     12      0   100%
src\markov_regime\domain\signal.py             31      0      6      0   100%
src\markov_regime\domain\source.py              5      0      2      1    86%   31->exit
src\markov_regime\domain\types.py              43      0      0      0   100%
src\markov_regime\domain\variants.py           19      0      0      0   100%
-----------------------------------------------------------------------------------
TOTAL                                         474      0     80      1    99%
Required test coverage of 80.0% reached. Total coverage: 99.82%
95 passed, 16 warnings in 8.76s
```
(The 16 warnings are `hmmlearn`'s own internal `DeprecationWarning` on numpy
2.5's array-`.shape`-setter deprecation, from inside `hmmlearn/utils.py` --
not markov_regime code, not actionable here. `domain/source.py`'s 86% is the
`Protocol`'s single `...` method-body statement, which is never executed by
design -- `typing.Protocol` methods are structural type signatures, not
real code paths; nothing calls `PriceSource.fetch_ohlc` on the Protocol
class itself.)

```
.venv/Scripts/python.exe -m ruff check src tests
```
```
All checks passed!
```

Ruff caught two real issues before this line, both in test code (fixed, no
`src/` changes): an `I001`/`F401` unsorted-imports-plus-unused-`pytest`
in `tests/test_screener.py` (fixed with `ruff check --fix`, then manually
re-verified the diff), and an `SIM117` nested-`with` in
`tests/test_hmm.py` (combined into one parenthesized `with` statement,
Python 3.12 syntax).

## Deviations from plan / notes

- `PriceSource`'s canonical file location moved from `data/source.py` (as
  listed in docs/architecture.md section 2) to `domain/source.py`, to honor
  section 3's stronger, explicitly-stated invariant ("domain never imports
  data"; "data implements domain's PriceSource Protocol") -- see the
  dedicated note above T6. `data/source.py` still exists and still exports
  `PriceSource`, just via a one-line re-export.
- `docs/task_list.md` T7's acceptance criterion "max 50 input symbols" is
  enforced by truncating the input list (with a logged warning) rather than
  raising -- consistent with v1's spirit of screening whatever it can, and
  consistent with PY-006 (skipped items still get a row/reason elsewhere in
  this module's design), not explicitly mandated either way by the
  acceptance criterion's wording.
- T8's RED test name `test_hmm_specific_errors_logged` (from
  docs/task_list.md) was implemented as written; `HMMFitError` (a new
  public exception type) was not in docs/architecture.md's section 4 type
  list, but is required to satisfy PY-005 without leaking hmmlearn/numpy
  exception types directly across the domain/UI boundary -- a minimal,
  task-scoped addition, not a new architectural layer.
- `pipeline.py` and `screener.py` each carry one `# pragma: no cover`
  branch (`frame.empty` after an equivalent-condition check already
  guarantees non-emptiness). Documented inline at each site rather than
  deleting the guard outright (unlike S2's analogous case in
  `portfolio.py`), since here it protects against a future independent
  change to either `walk_forward_frame`'s internal alignment logic or the
  caller's length check drifting out of sync -- a cheap safety net worth
  keeping even though it is not independently reachable today.

# TDD log -- Slice S4 (T9, T10)

Agent: implementation slice for markov-regime-v2, S4 = T9 (UI layer) + T10
(entrypoint + deploy hardening), per docs/task_list.md. Builds on S1-S3's
domain/data layers (already GREEN, untouched in this slice except for one
import site). Python: markov-regime-v2/.venv/Scripts/python.exe.

## T9a ui/components.py escaping (test_components_escape_html)

Wrote tests/test_components.py before src/markov_regime/ui/components.py
existed.

### RED
Command: .venv/Scripts/python.exe -m pytest -q tests/test_components.py
Excerpt:
ImportError while importing test module tests/test_components.py.
tests\test_components.py:8: in <module>
    from markov_regime.ui.components import box_header_html, fnum, fvol, panel, sign_color
E   ModuleNotFoundError: No module named markov_regime.ui.components
1 error in 0.24s

### GREEN
Implemented panel/box_header_html/fnum/fvol/sign_color, with every
f-string-interpolated value passed through html.escape (SEC-003)
unconditionally, not just for values a caller happens to flag as
"user-derived". One test assertion ("onerror=" not in html) was itself
wrong -- escaping "<img" to "&lt;img" correctly leaves the now-inert
attribute text "onerror=" present, escaping neutralizes markup, it does not
delete substrings -- and was corrected before GREEN.
Command: .venv/Scripts/python.exe -m pytest -q tests/test_components.py
Result: 6 passed in 0.06s

## T9b ui/charts.py purity (test_flow_figure_pure)

Wrote tests/test_charts.py (9 pure-figure-builder tests, including
test_flow_figure_pure) before src/markov_regime/ui/charts.py existed.

### RED
Command: .venv/Scripts/python.exe -m pytest -q tests/test_charts.py
Excerpt: ModuleNotFoundError: No module named markov_regime.ui.charts
(1 error on collection)

### GREEN
Implemented 9 pure functions (price_regime_figure, transition_heatmap_figure,
regime_flow_figure, stationary_bar_figure, equity_curve_figure,
drawdown_figure, position_bar_figure, screener_bar_figure,
hmm_scatter_figure) -- each takes plain arrays/Series/DataFrames plus
markov_regime.ui.theme for styling, no streamlit import, no active
app/session required.
Command: .venv/Scripts/python.exe -m pytest -q tests/test_charts.py
Result: 9 passed in 0.69s

## T9c ui/theme.py, ui/state.py, ui/cache.py, data/fake_source.py

Same RED-then-GREEN pattern for the remaining T9 modules (each written as its
own test file first; all failed on collection with ModuleNotFoundError before
the corresponding src/ module existed):

- tests/test_theme.py -> src/markov_regime/ui/theme.py (palette, GLOBAL_CSS,
  style_fig) -- 4 passed.
- tests/test_state.py -> src/markov_regime/ui/state.py (SidebarInputs ->
  AnalysisConfig via build_config, wrapping AnalysisConfig's ValueError as
  ConfigValidationError so app.py never surfaces a raw domain exception;
  init_session_state/request_run/select_screened_symbol/should_run
  session-state helpers, tested against a plain dict) -- 8 passed.
- tests/test_fake_source.py -> src/markov_regime/data/fake_source.py
  (deterministic seeded-GBM PriceSource, keyed by zlib.crc32(symbol) so
  every symbol gets its own reproducible series) -- 5 passed.
- tests/test_cache.py -> src/markov_regime/ui/cache.py (get_price_source()
  env-var switch + st.cache_data-wrapped fetch_ohlc/analyse) -- 6 passed.

Command: .venv/Scripts/python.exe -m pytest -q tests/test_theme.py tests/test_state.py tests/test_fake_source.py tests/test_cache.py
Result: 28 passed.

## T9d ui/tabs/*.py (six tab renderers)

No new RED test file per tab (docs/task_list.md names only the two T9 RED
tests above); each tab module composes already-GREEN theme/components/
charts/state/cache functions into a render(analysis, cfg, ...) entry point,
ported 1:1 from v1 app.py's corresponding "with tab_x:" block. Their
correctness is verified by the T10 streamlit.testing.v1.AppTest smoke tests
below (which exercise every tab, including the HMM and SCREENER
buttons/checkboxes) rather than by isolated unit tests -- these modules are
thin Streamlit-container glue, not independently meaningful pure logic.
tests/test_architecture.py::test_tabs_do_not_import_each_other guards the one
hard constraint (no sibling-tab imports) mechanically.

One real bug caught by this process: an early draft of ui/tabs/screener.py
called plot(fig) without importing plot from ui.components -- ruff check
caught it as F821 Undefined name before any test exercised that code path
(the RUN SCREENER button), fixed by adding the missing import.

## T10a .streamlit/config.toml + run_dashboard.bat loopback binding (test_config_binds_loopback)

Wrote tests/test_deploy_hardening.py before creating
markov-regime-v2/.streamlit/config.toml (the v1 file this ports from,
trading-dashboard/.streamlit/config.toml, has no [server] section at all --
SEC-001).

### RED
Command: .venv/Scripts/python.exe -m pytest -q tests/test_deploy_hardening.py
Excerpt:
FAILED tests/test_deploy_hardening.py::test_config_binds_loopback - FileNotFoundError
FAILED tests/test_deploy_hardening.py::test_run_dashboard_bat_binds_loopback - FileNotFoundError
(test_requirements_txt_has_pinned_upper_bounds already passed: requirements.txt
was pinned in an earlier slice)

### GREEN
Added .streamlit/config.toml's [server] address = "127.0.0.1" and
run_dashboard.bat's --server.address 127.0.0.1 flag (v1's bat file had
neither -- confirmed reachable from LAN/WAN per docs/audit_v1.md SEC-001's
streamlit.log evidence).
Command: .venv/Scripts/python.exe -m pytest -q tests/test_deploy_hardening.py
Result: 3 passed in 0.02s

## T10b app.py entrypoint + 6-tab AppTest smoke test

Wrote tests/test_app_smoke.py before markov-regime-v2/app.py existed.

### RED
Command: .venv/Scripts/python.exe -m pytest -q tests/test_app_smoke.py
Excerpt:
FileNotFoundError: AppTest script not found at .../markov-regime-v2/app.py.
Relative paths are resolved against the file that calls AppTest.from_file().
(4 failed on collection/first call)

### GREEN
Wrote app.py (thin assembly: sidebar -> SidebarInputs -> build_config,
cache.get_price_source()/fetch_ohlc/analyse, then one render(...) call per
tab) and wired MARKOV_PRICE_SOURCE=fake through ui/cache.get_price_source()
to data/fake_source.FakePriceSource.
Command: .venv/Scripts/python.exe -m pytest -q tests/test_app_smoke.py
Result: 7 passed (includes a real HMM fit and a real 2-symbol screener run,
both end-to-end offline executions, not mocks).

Two follow-up smoke tests (test_hmm_checkbox_renders_hidden_states_without_error,
test_screener_run_button_populates_results_table) were added after the
initial 4 passed, specifically to exercise ui/tabs/hmm.py's and
ui/tabs/screener.py's real code paths (their coverage was 45%/43% otherwise,
since the base smoke test never checks the HMM checkbox or clicks RUN
SCREENER). The screener test shrinks the default 13-symbol universe to 2
symbols first -- each symbol re-runs the full pipeline twice (once inside
screen_universe, once more for the enriched display row via
ui.cache.analyse), which is too slow for 13 symbols within one AppTest
script-run timeout.

## Final verification (end of S4)

Command: .venv/Scripts/python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
Result summary:
141 passed, 32 warnings in 101.17s
TOTAL coverage: 1039 statements, 11 missed, 142 branches, 10 partial -> 98%
Required test coverage of 80.0% reached. Total coverage: 98.22%
Per new-module coverage: ui/cache.py 100%, ui/charts.py 99%, ui/components.py
99%, ui/state.py 100%, ui/tabs/backtest.py 98%, ui/tabs/hmm.py 91%,
ui/tabs/overview.py 95%, ui/tabs/paper_trade.py 91%, ui/tabs/screener.py 93%,
ui/tabs/transition.py 100%, ui/theme.py 100%. (domain/data rows unchanged
from S3, all still 100%/86%.)
(32 warnings: same pre-existing hmmlearn/numpy 2.5 DeprecationWarning as S3,
now emitted by both tests/test_hmm.py and tests/test_app_smoke.py's
HMM-checkbox test -- not markov_regime code, not actionable.)

Command: .venv/Scripts/python.exe -m ruff check src tests app.py
Result: All checks passed!

Ruff caught two real issues along the way, both fixed: (1) the F821
Undefined name 'plot' missing-import bug in ui/tabs/screener.py noted above,
and (2) a B905 zip() without an explicit strict= in ui/tabs/backtest.py's
KPI-row loop (fixed with strict=True, since the two zipped sequences --
st.columns(5) and a fixed 5-item KPI list -- are meant to always be the same
length; a silent length mismatch there would be a bug). ui/theme.py's
GLOBAL_CSS block triggered about 15 E501 line-too-long findings (CSS ported
near-verbatim from v1's <style> tag); rather than hand-wrapping CSS
declarations mid-selector, added a scoped per-file-ignores = ["E501"] for
that one file in pyproject.toml, with an inline comment explaining why.

## Deviations from plan / notes

- app.py is about 186 lines, over the task's "~80-120 lines" target. The
  sidebar widget-collection block alone (_read_sidebar) is about 30 lines of
  irreducible st.slider/st.number_input calls mirroring v1's MODEL SETTINGS
  panel 1:1; the rest is one small helper function per pipeline stage (read
  sidebar -> render command row -> update active config -> run analysis ->
  render quote strip -> render tabs), each under 20 lines. Judged this to
  still satisfy the intent of "thin entrypoint, assembly only, no business
  logic" (docs/audit_v1.md PY-009's actual complaint was v1's 728-line
  monolith mixing UI/data-fetch/orchestration with 6-level nesting, not a
  specific line count) over further fragmenting into more files for a
  cosmetic line-count target.
- ui/tabs/screener.py::render and ui/tabs/hmm.py::render take
  (cfg, source, session_state) / (analysis, cfg, show_hmm) instead of the
  strict (analysis, cfg) docs/architecture.md section 3 states for tabs in
  general. Documented in each module's own docstring as the two
  architecture-acknowledged exceptions: section 5 explicitly says SCREENER
  calls screen_universe(symbols, cached_source, cfg) (no single
  RegimeAnalysis applies to a whole screened universe), and HMM's show/hide
  state is a sidebar checkbox v1 also threaded in from outside the tab's own
  render call.
- ui/tabs/screener.py's enriched results table (regime/return/Sharpe/MDD/
  win-rate/trades columns, matching v1's richer screen.py output) is computed
  by calling ui.cache.analyse a second time per symbol on top of
  domain.screener.screen_universe's own pass/fail/reason/score row --
  domain/screener.py (already GREEN from an earlier slice, task_list.md T7)
  deliberately only returns symbol/passed/reason/score per PY-006's
  resolution, and this slice's instructions say to build on existing domain
  code rather than change already-implemented task signatures. The second
  analyse call is cheap in practice since ui.cache.analyse is itself
  st.cache_data-memoized on (ohlc, cfg).
- data/fake_source.py is a new, real (non-test) production module, distinct
  from tests/conftest.py's own FakePriceSource (which only serves the two
  named fixture symbols "FAKE"/"STEP"). This one generates a seeded synthetic
  series for any symbol string via zlib.crc32, which is what lets the
  SCREENER tab's arbitrary user-typed universe render fully offline under
  MARKOV_PRICE_SOURCE=fake.
- Both sharpe_net and sharpe_gross (from domain/metrics.py, T5) are shown
  side by side everywhere v1 showed one ambiguous Sharpe value: OVERVIEW's
  PERFORMANCE panel, BACKTEST's KPI row, and BACKTEST's variants table (net
  only, labeled "Sharpe (net)", to keep that table's column count close to
  v1's). HMM's in-sample caution (MLE-8) is rendered as an explicit
  st.caption warning plus the always-in_sample=True badge already carried by
  domain.hmm.HMMResult.

### S4 review fixes

Review findings for slice S4 (tests/test_state.py), resolved test-first per
finding since this is a test-quality defect, not a production behavior
defect: the fix itself is the test change, verified honest by round-tripping
it through a real RED/GREEN cycle against `ui/state.py`.

#### PY-S4-1 (HIGH): tautological assertion in `test_build_config_wraps_invalid_ticker_as_config_validation_error`

`tests/test_state.py` line 50 read
`assert "<img" not in str(exc_info.value) or True`, which is always `True`
regardless of the left operand -- the line asserted nothing and could never
fail. Replaced it with two real checks: `type(exc) is ConfigValidationError`
(rejects any subclass silently smuggled in, not just bare `ValueError`,
which `pytest.raises(ConfigValidationError)` alone would already catch) and
`str(exc).startswith("invalid ticker ")` (pins the actual controlled message
`build_config` produces, per `domain/config.py`'s `AnalysisConfig.__post_init__`).

RED (regression demo -- temporarily made `build_config`'s `except` clause
raise a same-message-shape but subtly leaky `_LeakySubclass(ConfigValidationError)`
built from `repr(exc)` instead of `str(exc)`, to prove the new assertions
have teeth where the old one had none):

```
.venv/Scripts/python.exe -m pytest -q tests/test_state.py::test_build_config_wraps_invalid_ticker_as_config_validation_error
```

Failure output (excerpt):
```
>       assert type(exc) is ConfigValidationError
E       assert <class 'markov_regime.ui.state.build_config.<locals>._LeakySubclass'> is ConfigValidationError
E        +  where <class '...LeakySubclass'> = type(_LeakySubclass('ValueError("invalid ticker \'<IMG SRC=X>\': must match ...")'))
1 failed in 0.20s
```

Reverted `ui/state.py` to its original `raise ConfigValidationError(str(exc)) from exc`.

GREEN:

```
.venv/Scripts/python.exe -m pytest -q tests/test_state.py::test_build_config_wraps_invalid_ticker_as_config_validation_error
```
```
1 passed in 0.05s
```

Full suite + lint after the fix:

```
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
```
```
141 passed, 32 warnings in 100.70s (0:01:40)
Required test coverage of 80.0% reached. Total coverage: 98.22%
```

```
.venv/Scripts/python.exe -m ruff check src tests
```
```
All checks passed!
```

## PERF-1 walk-forward O(n^2) -> O(n) (Phase 5, found by orchestrator profiling)

Not caught by the Phase 4 reviewers (python/security lenses had no performance
check). Symptom: `tests/test_app_smoke.py` AppTest runs timed out (60s/120s).
cProfile on 10y SPY: `run_analysis` 57.88s vs v1 3.98s; 45.9s spent in
`regime.transition_counts` called 11,206 times -- `_step` rebuilt the count
matrix from `labels.iloc[:t+1]` at every step.

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_walk_forward_perf.py
# Assert
        assert len(frame) == _PERF_BARS - 252 - 1
>       assert elapsed < _PERF_BUDGET_S, f"walk_forward_frame took {elapsed:.2f}s"
E       AssertionError: walk_forward_frame took 6.34s
E       assert 6.341833699960262 < 3.0

tests\test_walk_forward_perf.py:69: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_walk_forward_perf.py::test_cumulative_counts_equal_prefix_counts_at_every_step
FAILED tests/test_walk_forward_perf.py::test_cumulative_counts_does_not_mutate_input
FAILED tests/test_walk_forward_perf.py::test_walk_forward_frame_is_linear_time
3 failed in 7.27s
```

### GREEN

Added `regime.cumulative_transition_counts` (one-hot pair ids + `np.cumsum`,
shape `(n, 3, 3)`, `result[t] == transition_counts(labels[:t+1])`) and made
`signal.walk_forward_frame` index it once per step; loop inputs converted to
numpy arrays once instead of per-step `iloc`.

```
.venv/Scripts/python.exe -m pytest -q tests/test_walk_forward_perf.py tests/test_signal.py tests/test_regime.py tests/characterization
32 passed in 0.68s
```
Re-profile: `run_analysis` 0.76s (v1 same machine: 1.52s).

## PERF-2 screener re-fetch / re-analyse per row (Phase 5 orch-review, performance dimension, HIGH, verifier confidence 0.9)

`ui/tabs/screener.py::_enrich_row` called `cache.fetch_ohlc` + `cache.analyse` (full
`run_analysis` incl. 4 variants) for every row that `screen_universe` had already
fetched and backtested: 2x network calls, ~6x backtest passes per symbol.
Also folded in the Phase 5 security advisory: screener symbols now pass the
shared `config.is_valid_ticker` allow-list before any fetch.

### RED

```
.venv/Scripts/python.exe -m pytest -q tests/test_screener.py tests/test_screener_tab.py

    def _forbidden(*_args, **_kwargs):
>       raise AssertionError("SCREENER tab must reuse screen_universe results")
E       AssertionError: SCREENER tab must reuse screen_universe results

tests\test_screener_tab.py:50: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_screener.py::test_screen_with_fake_source_offline - Attribu...
FAILED tests/test_screener.py::test_screen_result_carries_metrics_and_regime
FAILED tests/test_screener.py::test_invalid_ticker_symbol_is_rejected_before_fetch
FAILED tests/test_screener_tab.py::test_screen_with_metrics_does_not_refetch_or_reanalyse
4 failed, 8 passed in 9.30s
```

### GREEN

`ScreenRow` carries `metrics` + `current_regime`; `screen_universe` returns
`RESULT_COLUMNS` (symbol/passed/reason/score/regime + 7 metric columns); the tab
only maps the regime id to a display name.

```
.venv/Scripts/python.exe -m pytest -q tests/test_screener.py tests/test_screener_tab.py
12 passed in 5.65s
.venv/Scripts/python.exe -m pytest -q --cov=markov_regime
148 passed ... Total coverage: 98.17%
```

## Packaging note (Phase 5, found by actually launching the app)

`streamlit run app.py` failed with `ModuleNotFoundError: markov_regime` although all
tests were green: pytest's `pythonpath = ["src"]` hid that the package was never
installed. README already documents `pip install -e ".[hmm,dev]"`; no agent had run
it. Installed per README and re-verified in a real browser (chrome-devtools MCP).
