# Renewables Advisory Lab: Master Roadmap

Updated: 2026-11-26
Status: Environment and scope verified; initial Git snapshot in progress
Current task: **P1-M0-T05** — Initialize Git and commit the clean scaffold

## How to use this tracker
- Update checkboxes only after the task's output has been tested or inspected.
- Record concise evidence in `PROGRESS_LOG.md` including commit hash, findings and blockers.
- Ask Codex to work on **one task ID at a time** and to stop before the next task.
- The final milestone of each phase is a decision gate; do not assume results in advance.
- Initial scope: CAISO, SP15 day-ahead hub price, historical solar/wind output; solar ML first. BESS is an extension.
- Price/value output is an illustrative market benchmark, **not** project-specific revenue or a causal market model.

---

## PHASE 1: Renewable Market Value & Machine Learning
**Goal:** Assess solar and wind historical capture values and test if ML improves day-ahead solar capture-price forecasts versus simple baselines.

### M0 — Development environment and project foundation
- [x] **P1-M0-T01** Verify VS Code, Python 3.11+ (3.12 recommended), Git, and Codex extension; open this folder in VS Code.
- [x] **P1-M0-T02** Create `.venv`, select it as VS Code interpreter, and install `requirements.txt`.
- [x] **P1-M0-T03** Run `python scripts/check_environment.py`; verify each required package imports.
- [x] **P1-M0-T04** Read README, PRD, AGENTS, and ROADMAP; confirm CAISO/SP15/day-ahead scope and the next-day forecast definition.
- [ ] **P1-M0-T05** Initialize Git; commit the clean scaffold; create optional GitHub repository and push it (without raw data or secrets).
**Gate:** Environment runs, repo has its first commit, and you can explain what each folder is for.

### M1 — Market basics, data access and quality
- [ ] **P1-M1-T01** Write a one-page glossary: ISO, LMP, hub vs node, day-ahead vs real-time, MW vs MWh, capture price, curtailment.
- [ ] **P1-M1-T02** Inspect one fixed historical day of `CAISO().get_fuel_mix()` output; document schema and time intervals.
- [ ] **P1-M1-T03** Inspect the same date of `CAISO().get_lmp_day_ahead_hourly()`; identify the appropriate SP15 hub location string and price column.
- [ ] **P1-M1-T04** Verify definitions and compatibility of CAISO-wide fuel mix versus SP15 hub prices; document approximation and no double-counting of generation.
- [ ] **P1-M1-T05** Download one full month with retries/rate-limit handling and preserve source metadata and raw files.
- [ ] **P1-M1-T06** Convert 5-minute MW fuel-mix observations into correctly integrated hourly MWh; align time zones/daylight-saving boundaries with hourly prices.
- [ ] **P1-M1-T07** Run validation checks: missing hours, duplicate timestamps, units, negative prices, zero generation, coverage, price outliers.
- [ ] **P1-M1-T08** Expand to at least 12 months if source access and completeness permit; document absent periods; version dataset and write data dictionary.
**Gate:** Hourly aligned dataset and data-quality report, reproducible for >=1 year if available.

### M2 — Capture price analysis and dashboard
- [ ] **P1-M2-T01** Derive and explain the generation-weighted capture-price equation with a toy hand-calculation.
- [ ] **P1-M2-T02** Implement tested daily/monthly solar and wind capture-price functions (including zero-output guards).
- [ ] **P1-M2-T03** Calculate arithmetic/time-weighted benchmark prices and capture discounts; choose a careful treatment of near-zero denominators.
- [ ] **P1-M2-T04** Plot hourly/seasonal demand, prices, solar, wind, and technology-specific capture-price trends.
- [ ] **P1-M2-T05** Explore negative-price periods, high-renewable-generation days, seasonality and sensitivity to benchmark hub choice.
- [ ] **P1-M2-T06** Compare available aggregate market-value estimates with Berkeley Lab publications; explain differences in assumptions and sample.
- [ ] **P1-M2-T07** Build a minimal Streamlit market overview and capture-value dashboard using cached validated data.
- [ ] **P1-M2-T08** Write a one-page findings memo including at least three evidence-backed observations and limitations.
**Gate:** Visualizations and capture calculations reconcile with basic independent checks.

### M3 — Solar ML forecasting experiment
- [ ] **P1-M3-T01** Define exact forecast issuance time, next-day target, feature availability, data frequency, and benchmark; write leakage rules.
- [ ] **P1-M3-T02** Create features available *before* issuance: calendar, lagged prices, lagged load/output, rolling statistics; audit every feature.
- [ ] **P1-M3-T03** Create seasonal and naive lagged forecasting baselines; report MAE/RMSE by chronological period.
- [ ] **P1-M3-T04** Fit ridge or ordinary linear regression; explain coefficients and regularization.
- [ ] **P1-M3-T05** Fit random forest and compare with simpler baselines.
- [ ] **P1-M3-T06** Optionally fit XGBoost if added complexity is justified; tune using only training/validation windows.
- [ ] **P1-M3-T07** Use rolling-origin / expanding-window backtesting and untouched final test period; confirm no leakage.
- [ ] **P1-M3-T08** Analyze model errors by season, high-output days, negative-price regimes, and distribution shifts.
- [ ] **P1-M3-T09** Add predictions, benchmarks, evaluation results, and trustworthy feature interpretations to the dashboard.
- [ ] **P1-M3-T10** Conclude whether ML improvement is material, repeatable, or absent; document uncertainty.
**Gate:** Out-of-sample comparison against simple baselines, not just a good-looking prediction graph.

### M4 — Consulting synthesis and reproducibility
- [ ] **P1-M4-T01** Select a developer-relevant decision (e.g., capture-value exposure) and state what this dataset can and cannot support.
- [ ] **P1-M4-T02** Create transparent *illustrative* production/revenue sensitivity scenarios; distinguish wholesale value from project revenue.
- [ ] **P1-M4-T03** Assemble five-slide presentation: question, evidence, model comparison, commercial implications, limits/next steps.
- [ ] **P1-M4-T04** Add reproducibility commands, data dictionary, dependency lock, tests, charts, citation register and model card to the repository.
- [ ] **P1-M4-T05** Rebuild from a clean environment (or document any access limits) and present a 5-minute demo.
- [ ] **P1-M4-T06** Write a retrospective: what ML helped with, where it did not, and what you personally learned.
**Gate:** Credible executive demo and reproducible project with a defensible negative result allowed.

### M5 — Optional extension: wind forecasting
- [ ] **P1-M5-T01** Specify wind next-day capture-price target and test whether solar features/assumptions transfer.
- [ ] **P1-M5-T02** Build wind-specific lagged/forecast features and simple baselines.
- [ ] **P1-M5-T03** Train/evaluate models with identical chronological safeguards.
- [ ] **P1-M5-T04** Compare accuracy, seasonality and market-value drivers of solar versus wind.
- [ ] **P1-M5-T05** Add a concise technology-comparison recommendation and limitations.
**Gate:** Comparable wind results or a clear reason to postpone them.

### M6 — Optional extension: BESS dispatch economics
- [ ] **P1-M6-T01** Define battery parameters: MW, MWh, SOC, duration, efficiency, cycling and price benchmark.
- [ ] **P1-M6-T02** Build a tested simple rule-based dispatch strategy and energy-arbitrage gross-margin calculation.
- [ ] **P1-M6-T03** Implement constrained optimization with no look-ahead for prospective dispatch decisions.
- [ ] **P1-M6-T04** Compare rule-based, predicted-price and perfect-foresight dispatch as distinct scenarios.
- [ ] **P1-M6-T05** Stress-test degradation assumptions, efficiencies, price spreads and omitted revenue streams.
- [ ] **P1-M6-T06** Present when storage improves value and distinguish arbitrage from full project profitability.
**Gate:** Transparent sensitivity analysis, no invented market revenues or claim of real-world optimality.

---

## PHASE 2: Renewable Project Economics & Scenario Modeling
**Goal:** Link market insights to an auditable, project-level decision framework. This is a separate model from the Phase 1 hub-based price proxy.

### M1 — Define representative investment case
- [ ] **P2-M1-T01** Choose a hypothetical solar asset, optionally paired with storage; specify market, size, COD, and timeframe.
- [ ] **P2-M1-T02** Build assumption register: CAPEX, OPEX, generation, degradation, PPA/merchant exposure, curtailment, financing and tax simplifications.
- [ ] **P2-M1-T03** Research public benchmark sources and cite dates, ranges, and limitations for each assumption.
- [ ] **P2-M1-T04** Write explicit boundary between illustrative SP15 benchmark and actual nodal realized prices.
**Gate:** Auditable assumptions and documented model scope.

### M2 — Financial and energy model
- [ ] **P2-M2-T01** Build annual/optional hourly production and revenue schedule for 20–30 years.
- [ ] **P2-M2-T02** Implement revenue cases: fixed-price PPA, merchant, and hybrid; account for capture-value assumptions.
- [ ] **P2-M2-T03** Model CAPEX, OPEX, simple financing and cash flows with transparent tax simplifications.
- [ ] **P2-M2-T04** Compute NPV, IRR, payback, and DSCR only where applicable; independently check formula signs and units.
- [ ] **P2-M2-T05** Add tests and reconcile against hand calculations and known example cases.
**Gate:** Reproducible financial outputs, not merely visual dashboards.

### M3 — Stress-testing and decisions
- [ ] **P2-M3-T01** Define market, project-cost, interconnection, timing and performance scenarios.
- [ ] **P2-M3-T02** Run one-way, two-way, and optional Monte Carlo sensitivities.
- [ ] **P2-M3-T03** Rank material assumptions by impact on NPV/IRR and show interaction effects.
- [ ] **P2-M3-T04** Test implications of adding storage, with transparent cost/revenue boundaries.
- [ ] **P2-M3-T05** Recommend invest, revise, or defer under explicit criteria; explain missing diligence.
**Gate:** A recommendation demonstrably follows from sensitivity results.

### M4 — Commercial deliverable and Phase 3 interface
- [ ] **P2-M4-T01** Add a scenario dashboard and downloadable assumption/result tables.
- [ ] **P2-M4-T02** Make a five-slide investment committee-style briefing with supporting source notes.
- [ ] **P2-M4-T03** Package key calculations as well-tested Python functions callable by future AI agents.
- [ ] **P2-M4-T04** Document APIs, input validation, allowed parameter ranges and error handling.
**Gate:** Human-auditable model ready for programmatic reuse.

---

## PHASE 3: Agentic Renewables Advisory Workflow
**Goal:** Test whether grounded AI agents improve research, analytical workflow and decision communication without obscuring uncertainty or bypassing human review.

### M1 — Workflow and evaluation design
- [ ] **P3-M1-T01** Map a real public-data-only advisory workflow from client brief to decision memo.
- [ ] **P3-M1-T02** Define benchmark cases, expected outputs, factual rubric, analyst time, token/API cost, and failure conditions.
- [ ] **P3-M1-T03** Run baseline workflow manually and with one general-purpose LLM; retain outputs.
- [ ] **P3-M1-T04** Design approval gates, citation requirements, prohibited unsupported claims and data-security restrictions.
**Gate:** Measurable baseline and evaluation protocol before creating agents.

### M2 — Reusable skills, tools and references
- [ ] **P3-M2-T01** Create a `market-analysis` skill with instructions, examples, valid input/output schema and methods.
- [ ] **P3-M2-T02** Create a `financial-modeling` skill backed by Phase 2 deterministic calculations.
- [ ] **P3-M2-T03** Create `permitting-research` and `investment-diligence` skills with source verification and human review requirements.
- [ ] **P3-M2-T04** Expose validated data/model functions via simple callable tools; add MCP only if it improves integration.
- [ ] **P3-M2-T05** Curate and version references, example outputs, test fixtures and source-access constraints.
**Gate:** Each tool/skill runs and passes tests independently, without a multi-agent system.

### M3 — Orchestration and critical review
- [ ] **P3-M3-T01** Build single-agent workflow invoking tools/skills for one tightly scoped public-data case.
- [ ] **P3-M3-T02** Measure its quality, latency, cost and correction burden against manual and vanilla-LLM baselines.
- [ ] **P3-M3-T03** Only if warranted, add specialized market, development and finance agents with narrowly defined roles.
- [ ] **P3-M3-T04** Add independent reviewer that checks numerical consistency, provenance, assumptions and uncertainty.
- [ ] **P3-M3-T05** Support iterative revision after detected errors; prohibit silent rewrites of underlying facts.
**Gate:** Multi-agent architecture retained only if evaluation shows enough incremental value.

### M4 — Advisory pilot, demo and handoff
- [ ] **P3-M4-T01** Run several publicly documented sample cases; blind-score outputs against the rubric.
- [ ] **P3-M4-T02** Analyze error modes: hallucinated citations, stale policies, incorrect arithmetic, false precision, workflow brittleness.
- [ ] **P3-M4-T03** Compare manual vs one-model vs tools/skills vs multi-agent outputs on quality, time and cost.
- [ ] **P3-M4-T04** Produce a concise recommendation for where AI is and is not useful in renewable advisory workflows.
- [ ] **P3-M4-T05** Package a safe public-data demo, architecture diagram, README, tests and maintenance instructions.
- [ ] **P3-M4-T06** Present final combined project: predictive market analysis + project economics + evidence-backed AI workflow.
**Gate:** Demonstrated incremental workflow value, or a defensible finding that simpler approaches are better.

---

## Current next action
**P1-M0-T05** — Initialize the local repository, verify that the virtual environment, datasets, and credentials are excluded, and commit the clean scaffold. Inspect the commit and confirm completion before checking off this task. GitHub hosting is optional.
