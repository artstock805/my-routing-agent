export const meta = {
  name: 'markov-v1-audit-and-plan',
  description: 'ECC agents audit Markov Regime Terminal v1 in parallel, adversarially verify HIGH+ findings, then plan v2',
  phases: [
    { title: 'Audit', detail: 'mle / python / security reviewers + architect in parallel' },
    { title: 'Verify', detail: 'adversarially re-check CRITICAL/HIGH findings per dimension' },
    { title: 'Plan', detail: 'ecc:planner synthesizes v2 task_list' },
  ],
}

const ROOT = 'C:/Users/Aiffel/Downloads/my-routing-agent/trading-dashboard'
const CTX = `Target app (v1, "before"): ${ROOT} — Streamlit "Markov Regime Terminal". Files: app.py (728 lines, UI+data fetch+analysis), regime.py (labeling, transition matrix, stationary dist, walk-forward), portfolio.py (paper-trade simulator + metrics), screen.py (multi-ticker screener), requirements.txt, run_dashboard.bat, .streamlit/config.toml. Ignore app_legacy.py and .venv. There are NO tests. READ-ONLY: do not modify any files. Write in Korean where you produce prose (titles/descriptions), keep code identifiers in English.`

const FINDINGS = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          severity: { type: 'string', enum: ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] },
          file: { type: 'string' },
          line: { type: 'integer' },
          title: { type: 'string' },
          evidence: { type: 'string', description: 'concrete code / numeric scenario proving it' },
          fix: { type: 'string' },
        },
        required: ['id', 'severity', 'file', 'title', 'evidence', 'fix'],
      },
    },
  },
  required: ['summary', 'findings'],
}

const AUDITS = [
  { key: 'mle', agentType: 'ecc:mle-reviewer', prompt: `${CTX}\n\nAudit the quantitative / backtest correctness of v1: look-ahead bias, off-by-one in walk-forward transition counting, regime labeling of the initial NaN rolling window, fee accounting (esp. short open/close — check for double fees with a numeric example), Sharpe computed from fee-less returns vs fee-inclusive equity, annualization (252 vs crypto 365), buy&hold baseline consistency, metrics like total_fees, HMM fitted on full sample, reproducibility. Give a numeric scenario as evidence for each finding. Prefix ids with MLE-.` },
  { key: 'python', agentType: 'ecc:python-reviewer', prompt: `${CTX}\n\nReview Python code quality and maintainability: module cohesion (UI mixed with domain), duplication (fetch_ohlc vs fetch_close), domain module importing streamlit, function length >50 lines, mutation/nonlocal state, type hints, magic numbers/config, error handling (broad except, silent None returns), dead code (unused variables such as gross_pnl, pi in screener), testability. Prefix ids with PY-.` },
  { key: 'security', agentType: 'ecc:security-reviewer', prompt: `${CTX}\n\nSecurity review: user-controlled ticker/universe strings interpolated into st.markdown(unsafe_allow_html=True) HTML, input validation of tickers, Streamlit server bind address/exposure (streamlit.log shows Network and External URLs), external API (yfinance) handling/timeouts/rate limits, dependency pinning, secrets. Be realistic about exploitability for a local single-user app and rate accordingly. Prefix ids with SEC-.` },
]

phase('Audit')
const archPromise = agent(`${CTX}\n\nDesign the target architecture for v2 (new folder markov-regime-v2/, v1 stays untouched for before/after comparison). Requirements: keep the same features & UI (6 tabs: OVERVIEW, TRANSITION, BACKTEST, PAPER TRADE, HMM, SCREENER; black terminal theme), but separate a pure-Python domain package (no streamlit import) from the UI; frozen dataclass configs; a PriceSource protocol so tests use fake data offline; pytest suite with >=80% coverage on the domain package. Return: layered module list with responsibility of each file, dependency direction rules, key dataclasses/function signatures, data-flow from ticker input to rendered tabs, and trade-offs you considered. Keep it concise (<700 words) and concrete.`, { label: 'ecc:architect', phase: 'Audit', agentType: 'ecc:architect' })

const VERDICTS = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          real: { type: 'boolean' },
          adjusted_severity: { type: 'string', enum: ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'NONE'] },
          reason: { type: 'string' },
        },
        required: ['id', 'real', 'adjusted_severity', 'reason'],
      },
    },
  },
  required: ['verdicts'],
}

const audited = await pipeline(
  AUDITS,
  a => agent(a.prompt, { label: a.agentType, phase: 'Audit', agentType: a.agentType, schema: FINDINGS }),
  async (res, a) => {
    if (!res) return null
    const high = res.findings.filter(f => f.severity === 'CRITICAL' || f.severity === 'HIGH')
    if (!high.length) return { key: a.key, ...res, verdicts: [] }
    const v = await agent(`${CTX}\n\nYou are an adversarial verifier. For each finding below, try to REFUTE it by reading the actual code (and computing numbers where relevant). Mark real=false if the claim is wrong or not reproducible; default to real=false when uncertain. Adjust severity if overstated.\n\n${JSON.stringify(high, null, 2)}`, { label: `verify:${a.key}`, phase: 'Verify', schema: VERDICTS })
    return { key: a.key, ...res, verdicts: v ? v.verdicts : [] }
  },
)

const arch = await archPromise
const audits = audited.filter(Boolean)

phase('Plan')
const plan = await agent(`${CTX}\n\nYou are producing the Phase-2 plan for an ECC orch-refine-code run (with defect fixes handled the orch-fix-defect way: failing regression test first). Inputs:\n\n## Architect proposal\n${arch}\n\n## Audit findings + adversarial verdicts\n${JSON.stringify(audits, null, 2)}\n\nProduce a task_list for building markov-regime-v2/ as thin, ordered, vertical slices. For each task: id, title, files, tests to write FIRST (RED), which verified finding ids it resolves, and acceptance criteria. Exclude findings the verifier marked real=false. Also list the characterization tests that pin v1 behavior which must NOT change (e.g. labeling thresholds, transition matrix normalization, stationary distribution, long-only simulation without fees). Keep it under 900 words, markdown.`, { label: 'ecc:planner', phase: 'Plan', agentType: 'ecc:planner' })

return { arch, audits, plan }