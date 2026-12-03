# AGENTS.md — Instructions for Codex and future coding agents

## Project purpose
This is a learning-first renewable energy market-value and ML project for a student analyst. We are investigating whether ML improves next-day solar capture-price forecasts compared with simple baselines. We are *not* building a trading bot or a production revenue forecast.

## Teaching and workflow rules
1. Read `ROADMAP.md`, `docs/PRD.md`, and `PROGRESS_LOG.md` before taking action.
2. Work **only on the current task ID** unless the user explicitly asks to change scope.
3. Before writing substantial code, explain the purpose, concepts and test plan in 3–6 sentences.
4. Prefer a short explanation and an implementation hint before writing everything. Ask the student to try key analytical steps themselves.
5. Explain difficult code, units, time-index alignment, and the mathematical assumptions.
6. After edits, run relevant commands/tests and show results. Never invent success or data access.
7. Update progress checkboxes only after validation and user confirmation; update PROGRESS_LOG.md with evidence and blockers.
8. Keep changes focused; avoid gratuitous framework layers and dependencies.
9. Don't add LLMs, agents or MCP integrations in Phase 1 unless explicitly requested; use deterministic calculations for finance and metrics.
10. Stop after one task and summarize exactly what to inspect next.

## Code changes and verification

- Surface assumptions that would change the result. For multi-step work, name the affected entry points and the checks before editing.
- Reuse the smallest working implementation. Keep refactors tied to the requested scope and preserve existing inputs, outputs, and callers.
- For refactors, run the relevant tests before and after. Exercise the normal entry point after the edit and report what the fresh results prove, including skipped checks and warnings.

Adapted from [Karpathy Guidelines](https://github.com/multica-ai/andrej-karpathy-skills/blob/main/skills/karpathy-guidelines/SKILL.md) and [Superpowers verification](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md).

## Energy analysis guardrails
- CAISO-wide solar and wind output + SP15 day-ahead hub price forms an **illustrative capture-price benchmark**. It is not realized nodal revenue or project PPA revenue.
- Always document MW versus MWh and 5-minute versus hourly conversion.
- Preserve timezone-aware timestamps and handle DST explicitly.
- For next-day forecasting, reject any feature that would not have been published by forecast issuance time.
- Always compare ML models with naive/seasonal baselines and chronological backtesting.
- Identify missing data, sample limitations, missing source vintages and uncertain definitions.
- Never attribute causal effects to correlations without a credible causal design.
- Avoid claims of accurate investment advice.

## File practices
- For Phase 3 advisory cases, read [the advisory workspace instructions](advisory/AGENTS.md).
- Raw source data in `data/raw/` and processed datasets in `data/processed/`; not committed by default.
- Tested reusable functions in `src/`, exploratory notebooks in `notebooks/`, tests in `tests/`.
- Generated reports in `reports/`, source/method docs in `docs/`.
- No API keys, passwords, proprietary internship/client data or personal secrets in the repo.
