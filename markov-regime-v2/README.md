# Markov Regime Terminal v2

A layered re-implementation of the Streamlit "Markov Regime Terminal"
(`../trading-dashboard/app.py`, kept read-only as the behavioral reference).
Same black-terminal look (orange accents, JetBrains Mono, panel layout, 6
tabs), split into a `domain` / `data` / `ui` layering with unit-tested pure
logic and an offline-testable UI.

See `docs/architecture.md` (design), `docs/task_list.md` (task breakdown),
`docs/audit_v1.md` (v1 findings this rewrite resolves), and
`docs/tdd-log.md` (RED/GREEN log for every task) for the full history.

## Install

```
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install -e ".[hmm,dev]"
```

(The shipped `.venv` already has everything installed.)

## Run

```
run_dashboard.bat
```

or directly:

```
.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Binds to `127.0.0.1` only (see `.streamlit/config.toml`'s `[server]`
section) -- v1 bound to all interfaces with no authentication and was
confirmed reachable from LAN/WAN (`docs/audit_v1.md` SEC-001).

### Offline mode (no network / no yfinance)

Set `MARKOV_PRICE_SOURCE=fake` to serve every ticker from a deterministic,
seeded synthetic price generator (`src/markov_regime/data/fake_source.py`)
instead of real yfinance data -- useful for demos, CI, or working without
network access. This is exactly what the automated 6-tab smoke test
(`tests/test_app_smoke.py`) uses:

```
set MARKOV_PRICE_SOURCE=fake
.venv\Scripts\python.exe -m streamlit run app.py
```

## Test

```
.venv\Scripts\python.exe -m pytest -q --cov=markov_regime --cov-report=term-missing
.venv\Scripts\python.exe -m ruff check src tests app.py
```

Coverage is enforced at 80%+ (`pyproject.toml`'s `--cov-fail-under=80`);
current actual coverage is ~98%. Tests are layered:

- **Unit** (`tests/test_*.py`): one file per `domain`/`data`/`ui` module,
  offline/deterministic (`tests/conftest.py`'s `FakePriceSource` + seeded
  GBM/step price fixtures).
- **Characterization** (`tests/characterization/`): v1's `regime.py`/
  `portfolio.py` outputs on synthetic prices, pinned as fixtures
  (`tests/fixtures/v1_*.json`) and compared against v2 to confirm intended
  parity (and intended, audited differences -- e.g. `total_fees`).
- **Architecture guard** (`tests/test_architecture.py`): AST-based checks
  that `domain/` never imports `streamlit`/`plotly`/`yfinance`, and that
  `ui/tabs/*` modules never import each other.
- **End-to-end / smoke** (`tests/test_app_smoke.py`): `streamlit.testing.v1.AppTest`
  drives the real `app.py` offline (`MARKOV_PRICE_SOURCE=fake`), rendering
  all 6 tabs, clicking RUN, toggling the HMM checkbox, and running the
  screener -- with no network access and no mocking of `domain`/`ui` code.

## Architecture summary

```
src/markov_regime/
  domain/    pure Python: numpy/pandas only, no streamlit/plotly/yfinance
    config.py      frozen AnalysisConfig/RegimeConfig/StrategyConfig/PortfolioConfig
    types.py       frozen result dataclasses (RegimeAnalysis, SimResult, Metrics, ScreenRow)
    regime.py      label_regimes, transition matrix, stationary distribution, n-step forecast
    signal.py      signal_from_matrix, position_from_signal, walk_forward_frame
    portfolio.py   simulate() -- immutable SimState fold, no nonlocal mutation
    metrics.py     compute_metrics (net/gross Sharpe, unified CAGR/annualization)
    variants.py    compare_variants (4 strategy presets, dataclasses.replace, no mutation)
    screener.py    screen_universe(symbols, source: PriceSource, cfg) -- reasoned pass/fail
    hmm.py         fit_hmm (hmmlearn is a lazy, optional import) -- always in_sample=True
    pipeline.py    run_analysis(): wires the above into one RegimeAnalysis
    source.py      PriceSource Protocol (the port data/ implements)
  data/
    yfinance_source.py  YFinanceSource -- single fetch/retry/flatten/timeout path
    fake_source.py      FakePriceSource -- deterministic offline data (MARKOV_PRICE_SOURCE=fake)
  ui/                          # streamlit/plotly live only here
    theme.py       palette, global CSS, style_fig
    components.py  panel/box/fnum/fvol/quote_strip_html/... (html.escape everywhere)
    charts.py      pure Plotly figure builders (no streamlit import; unit-tested directly)
    state.py       SidebarInputs -> AnalysisConfig (ConfigValidationError, never a raw exception)
    cache.py       st.cache_data adapters + the MARKOV_PRICE_SOURCE switch
    tabs/          6 independent renderers (overview/transition/backtest/paper_trade/hmm/screener)
app.py             ~90-line assembly-only entrypoint
```

Dependency direction is one-way: `ui -> domain.pipeline -> domain.*`, and
`data` implements `domain`'s `PriceSource` Protocol. `domain` never imports
`ui` or `data`; enforced mechanically by `tests/test_architecture.py`, not
just by convention.

### Defects fixed vs. v1 (see `docs/audit_v1.md` for full detail)

- **MLE-1** (HIGH): short-position entries charged the trading fee twice;
  fixed in `domain/portfolio.py`'s `_open_position`.
- **MLE-2** (HIGH): Sharpe was computed from fee-blind returns while every
  other metric used fee-adjusted equity; `domain/metrics.py` now reports
  both `sharpe_net` and `sharpe_gross`, shown side by side in the UI.
- **MLE-3/MLE-4**: an off-by-one in the walk-forward transition-count seed,
  and NaN warm-up rows silently mislabeled as Sideways; both fixed in
  `domain/regime.py`/`domain/signal.py`.
- **PY-001/PY-004/PY-009**: `screen.py` importing `streamlit` directly,
  `portfolio.simulate`'s `nonlocal`-mutating closures, and `app.py`'s
  728-line untestable monolith are replaced by an injected `PriceSource`
  Protocol, an immutable `SimState` fold, and this layered `domain/data/ui`
  split.
- **SEC-001**: `run_dashboard.bat`/`.streamlit/config.toml` now bind
  `127.0.0.1` only (v1 was confirmed reachable from LAN/WAN).
- **SEC-002/SEC-003**: the screener universe is capped
  (`domain.screener.MAX_UNIVERSE_SIZE = 50`), and every user-derived string
  reaching HTML is `html.escape`-d in `ui/components.py`.
- **MLE-8**: the HMM tab always shows an explicit in-sample/look-ahead
  caution (`domain.hmm.HMMResult.in_sample` is always `True`), since a
  whole-range Baum-Welch/Viterbi fit is not a point-in-time signal.
