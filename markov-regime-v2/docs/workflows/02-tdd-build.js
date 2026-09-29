export const meta = {
  name: 'markov-v2-tdd-build',
  description: 'Build markov-regime-v2 via sequential ecc:tdd-guide slices, each reviewed by ecc:python-reviewer (+security-reviewer) and fixed',
  phases: [
    { title: 'S1 scaffold+config', detail: 'T0 T1 T2' },
    { title: 'S2 core domain', detail: 'T3 T4 T5 (defect fixes)' },
    { title: 'S3 data+screener+pipeline', detail: 'T6 T7 T8' },
    { title: 'S4 UI+hardening', detail: 'T9 T10' },
  ],
}

const V2 = 'C:/Users/Aiffel/Downloads/my-routing-agent/markov-regime-v2'
const V1 = 'C:/Users/Aiffel/Downloads/my-routing-agent/trading-dashboard'
const PY = `${V2}/.venv/Scripts/python.exe`

const COMMON = `You are implementing one slice of markov-regime-v2, a re-implementation of the Streamlit "Markov Regime Terminal" at ${V1} (v1 — READ it for behavior, NEVER modify it). Target folder: ${V2} (already contains .venv with streamlit, plotly, yfinance, pandas 3, numpy 2, hmmlearn, pytest, pytest-cov, ruff installed). Python: ${PY}. Use src layout: ${V2}/src/markov_regime/{domain,data,ui}/, tests in ${V2}/tests/.

AUTHORIZATION: this implementation task IS the user's request. The user asked (in Korean) to re-implement their Markov regime app using ECC orchestration, explicitly approved this exact task_list at GATE 1 (answer: "승인 — 전체 진행"), and then said "계속진행해줘" (continue). Earlier user remarks about writing a blog report / listing ECC features are handled LATER by the orchestrator, not by you: do NOT write or edit any report, and never touch any REPORT.md or files outside ${V2}. Your only job is the code slice below.

Rules for this run:
- Strict TDD: write the RED tests for your tasks first, run pytest and SEE them fail, then implement to GREEN, then refactor. Append to ${V2}/docs/tdd-log.md (create if missing) a section per task: "### Tn <title>", the RED command + a 3-8 line excerpt of the failure output, the GREEN command + pass summary line. Keep entries honest — paste real output.
- Frozen dataclasses, full type hints, functions < 50 lines, files < 800 lines, nesting <= 4, no print() in library code (use logging), no mutation of inputs.
- domain/ must never import streamlit, plotly or yfinance.
- Do NOT git commit, do NOT touch files outside ${V2}. Do not run the Streamlit server.
- ECC hooks (GateGuard) may ask you to state facts before your first Write/shell call — answer them briefly and retry.
- Before finishing: run \`${PY} -m pytest -q --cov=markov_regime --cov-report=term-missing\` and \`${PY} -m ruff check src tests\`, fix issues.

Handoff docs — READ ALL THREE before coding:
- ${V2}/docs/architecture.md — ecc:architect design (authoritative for module layout & signatures)
- ${V2}/docs/task_list.md — ecc:planner task_list with RED tests + acceptance criteria per task (you only do the tasks named below; earlier tasks are already done — read existing code first and build on it)
- ${V2}/docs/audit_v1.md — verified v1 findings (ids like MLE-1, PY-003, SEC-001) that the tasks resolve`

const SLICE = {
  type: 'object',
  properties: {
    tasks_done: { type: 'array', items: { type: 'string' } },
    files: { type: 'array', items: { type: 'string' } },
    tests_passed: { type: 'integer' },
    tests_failed: { type: 'integer' },
    coverage_pct: { type: 'number' },
    ruff_clean: { type: 'boolean' },
    notes: { type: 'string', description: 'decisions, deviations from plan, known gaps (Korean)' },
  },
  required: ['tasks_done', 'files', 'tests_passed', 'tests_failed', 'coverage_pct', 'ruff_clean', 'notes'],
}
const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['APPROVE', 'WARNING', 'BLOCK'] },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' }, severity: { type: 'string', enum: ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] },
          file: { type: 'string' }, line: { type: 'integer' }, title: { type: 'string' }, fix: { type: 'string' },
        },
        required: ['id', 'severity', 'file', 'title', 'fix'],
      },
    },
  },
  required: ['verdict', 'findings'],
}

const STAGES = [
  { key: 'S1', phase: 'S1 scaffold+config', tasks: 'T0, T1, T2', security: true,
    extra: `For T1 characterization fixtures: write ${V2}/tests/fixtures/make_v1_fixtures.py that imports v1 regime.py/portfolio.py via sys.path from ${V1}, runs them on deterministic synthetic prices (seeded GBM + step series) and writes JSON fixtures. When v2 intentionally fixes a defect (warm-up labels MLE-4, boundary transition MLE-3, short double fee MLE-1, Sharpe/total_fees MLE-2/5), the characterization test must compare only the unchanged parts (e.g. feed identical labels/frames into both, compare post-warm-up labels, long-only equity) and mark intended differences explicitly with a comment referencing the finding id. Also add pyproject.toml (pytest config, ruff config, package metadata) and requirements.txt with version ranges including upper bounds.` },
  { key: 'S2', phase: 'S2 core domain', tasks: 'T3, T4, T5', security: false,
    extra: `Defect fixes here must each start with a regression test that FAILS against v1 semantics (e.g. test_long_short_open_close_symmetric_fee_loss, test_sharpe_uses_net_equity_returns, test_total_fees_equals_ledger_fee_sum, test_warmup_rows_excluded_not_sideways, walk-forward boundary transition). Annualization: infer periods_per_year = 365 if the index contains weekend bars else 252. Keep a gross (signal) Sharpe too but label it clearly.` },
  { key: 'S3', phase: 'S3 data+screener+pipeline', tasks: 'T6, T7, T8', security: false,
    extra: `YFinanceSource tests must mock yfinance (no network). Screener must accept an injected PriceSource and report skipped symbols with a reason. HMM stays optional (lazy import) and its result must carry in_sample=True.` },
  { key: 'S4', phase: 'S4 UI+hardening', tasks: 'T9, T10', security: true,
    extra: `Port ALL UI features of ${V1}/app.py with the same look (black terminal theme, orange accents, JetBrains Mono, panels, 6 tabs OVERVIEW/TRANSITION/BACKTEST/PAPER TRADE/HMM/SCREENER, sidebar MODEL SETTINGS, top bar, quote strip, status bar). Split into ui/theme.py, ui/components.py (html.escape any user-derived string), ui/charts.py (pure figure builders, unit-testable), ui/state.py, ui/cache.py, ui/tabs/*.py, and a thin ${V2}/app.py entrypoint (~80-120 lines). Show both net and gross Sharpe where v1 showed Sharpe, and an "in-sample" caution on HMM. Add a PriceSource switch via env var MARKOV_PRICE_SOURCE=fake so a streamlit.testing.v1.AppTest smoke test can render all 6 tabs offline. Also copy/adapt run_dashboard.bat (bind --server.address 127.0.0.1) and .streamlit/config.toml (add [server] address="127.0.0.1"), and write ${V2}/README.md (install/run/test, architecture summary). Coverage target >= 80% for markov_regime overall (ui included, charts/components testable).` },
]

const results = []
for (const s of STAGES) {
  phase(s.phase)
  const impl = await agent(`${COMMON}\n\n## Your slice: ${s.key} = ${s.tasks}\n${s.extra}`, { label: `tdd-guide:${s.key}`, phase: s.phase, agentType: 'ecc:tdd-guide', schema: SLICE })
  const outside = impl ? impl.files.filter(f => !f.replace(/\\/g, '/').toLowerCase().includes('markov-regime-v2')) : []
  if (!impl || impl.tests_passed === 0 || outside.length) {
    log(`${s.key}: guard tripped (tests_passed=${impl && impl.tests_passed}, outside=${outside.join(', ')}) -> abort`)
    results.push({ stage: s.key, impl, aborted: true })
    return results
  }
  const reviewers = [{ t: 'ecc:python-reviewer', focus: 'Python quality, correctness vs the task_list acceptance criteria, test quality (do the regression tests really pin the defect?), immutability, typing.' }]
  if (s.security) reviewers.push({ t: 'ecc:security-reviewer', focus: 'input validation, HTML escaping in unsafe_allow_html paths, server bind/exposure, external API handling, dependency pinning.' })
  const reviews = await parallel(reviewers.map(r => () => agent(`Review the code just produced for markov-regime-v2 slice ${s.key} (${s.tasks}) in ${V2} (read-only; v1 reference at ${V1}). Focus: ${r.focus} Only report issues in files of this slice: ${impl ? impl.files.join(', ') : '(see src/ and tests/)'}. Run ${PY} -m pytest -q to confirm the suite state. Severity per ECC code-review rules.\n\nImplementer notes: ${impl ? impl.notes : 'n/a'}`, { label: `${r.t.replace('ecc:', '')}:${s.key}`, phase: s.phase, agentType: r.t, schema: REVIEW })))
  const blocking = reviews.filter(Boolean).flatMap(r => r.findings).filter(f => f.severity === 'CRITICAL' || f.severity === 'HIGH')
  let fix = null
  if (blocking.length) {
    log(`${s.key}: ${blocking.length} CRITICAL/HIGH review findings -> fixing`)
    fix = await agent(`${COMMON}\n\n## Fix review findings for slice ${s.key}\nResolve each CRITICAL/HIGH finding below (test-first where it is a behavior defect). Append a "### ${s.key} review fixes" section to docs/tdd-log.md listing each finding id and what changed. Re-run pytest + ruff.\n\n${JSON.stringify(blocking, null, 2)}`, { label: `tdd-guide:${s.key}-fix`, phase: s.phase, agentType: 'ecc:tdd-guide', schema: SLICE })
  }
  results.push({ stage: s.key, impl, reviews: reviews.filter(Boolean), fix })
}
return results