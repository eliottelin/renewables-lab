# Renewables Advisory Lab: Master Roadmap

Updated: 2026-12-03
Status: Phase 1 checkpoint is on GitHub. The Phase 2 investment workflow and briefing have been validated and reviewed.
Current working scope: **F4** — forecast ranges and hourly storage scenarios
Current focus: Review empirical range coverage and the solar-only dispatch replay before moving to an advanced architecture.

## How to use this tracker
- Update checkboxes only after the task's output has been tested or inspected.
- Record concise evidence in `PROGRESS_LOG.md` including commit hash, findings and blockers.
- Work on **one milestone at a time**. Task IDs are the detailed checklist within that milestone, not mandatory conversational stopping points. This workflow was explicitly requested by the student on 2026-11-26.
- Codex handles routine coding, running scripts, checks, and documentation in batches. Pause for meaningful analytical decisions, unexpected findings, or the milestone review rather than after every command.
- Keep explanations focused on concepts, assumptions, units, and interpretation. Prefer saved runnable Python files over repeated entry in the interactive prompt. Confirm validated checklist completion with the student in batches.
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
- [x] **P1-M0-T05** Initialize Git; commit the clean scaffold; create optional GitHub repository and push it (without raw data or secrets).
**Gate:** Environment runs, repo has its first commit, and you can explain what each folder is for.

### M1 — Market basics, data access and quality
- [x] **P1-M1-T01** Write a one-page glossary: ISO, LMP, hub vs node, day-ahead vs real-time, MW vs MWh, capture price, curtailment.
- [x] **P1-M1-T02** Inspect one fixed historical day of `CAISO().get_fuel_mix()` output; document schema and time intervals.
- [x] **P1-M1-T03** Inspect the same date of `CAISO().get_lmp_day_ahead_hourly()`; identify the appropriate SP15 hub location string and price column.
- [x] **P1-M1-T04** Verify definitions and compatibility of CAISO-wide fuel mix versus SP15 hub prices; document approximation and no double-counting of generation.
- [x] **P1-M1-T05** Download one full month with retries/rate-limit handling and preserve source metadata and raw files.
- [x] **P1-M1-T06** Convert 5-minute MW fuel-mix observations into correctly integrated hourly MWh; align time zones/daylight-saving boundaries with hourly prices.
- [x] **P1-M1-T07** Run validation checks: missing hours, duplicate timestamps, units, negative prices, zero generation, coverage, price outliers.
- [x] **P1-M1-T08** Expand to at least 12 months if source access and completeness permit; document absent periods; version dataset and write data dictionary.
**Validation checkpoint:** T04–T08 are checked after the validated pipeline batch, the student's metric decision, and the instruction to complete remaining M1 work. June has 720 complete generation/price hours. Calendar 2025 has 8,760 price hours and 8,758 unambiguous complete fuel hours; both fall-back 01:00 hours remain unavailable. Export capture price is the headline with signed-net sensitivity; original signed generation and negative prices remain preserved. On 2026-11-30 all 28 tests passed, both offline data rebuilds reproduced their IDs/checksums, and the exploratory notebook executed all six code cells without errors.
**Original PRD deliverables:** `notebooks/01_m1_data_review.ipynb`, `reports/m1_review.html`, four PNGs in `reports/figures/m1/`, and `docs/M1_DELIVERABLES.md` complete the exploratory notebook/initial-plot requirement. Its conditional 2023–2026 target is broader than the implemented 2025 sample, which meets the minimum one-year criterion. Original source vintages and historical fuel interval-boundary semantics remain explicitly documented limitations, not claimed verification results.
**Gate:** Hourly aligned dataset and data-quality report, reproducible for >=1 year if available.

### M2 — Capture price analysis and dashboard
- [x] **P1-M2-T01** Derive and explain the generation-weighted capture-price equation with a toy hand-calculation.
- [x] **P1-M2-T02** Implement tested daily/monthly solar and wind capture-price functions (including zero-output guards).
- [x] **P1-M2-T03** Calculate arithmetic/time-weighted benchmark prices and capture discounts; choose a careful treatment of near-zero denominators.
- [x] **P1-M2-T04** Plot hourly/seasonal demand, prices, solar, wind, and technology-specific capture-price trends.
- [x] **P1-M2-T05** Explore negative-price periods, high-renewable-generation days, seasonality and sensitivity to benchmark hub choice.
- [x] **P1-M2-T06** Compare available aggregate market-value estimates with Berkeley Lab publications; explain differences in assumptions and sample.
- [x] **P1-M2-T07** Build a minimal Streamlit market overview and capture-value dashboard using cached validated data.
- [x] **P1-M2-T08** Write a one-page findings memo including at least three evidence-backed observations and limitations.
**Delivery / validation:** Student requested full M2 completion after M1 and the metric decision. `docs/M2_DELIVERABLES.md` maps the cached-data dashboard, `reports/m2_review.html`, six figures, `reports/M2_FINDINGS.md`, reproducible tables/manifests, and source comparison. 44 tests passed, including dashboard filters/negative and incomplete periods; an actual localhost server health check passed. Offline rebuilds reproduced input and output hashes. All SP15/NP15/ZP26 price hours are present; fuel and load retain two unavailable fall-back hours. Percentage ratios require a benchmark above $1/MWh; negative prices remain in all value calculations. Completion records the validated implementation; it does not claim that the student has already reviewed new deliverables.
**Gate:** Visualizations and capture calculations reconcile with basic independent checks.

### M3 — Solar ML forecasting experiment
- [x] **P1-M3-T01** Define exact forecast issuance time, next-day target, feature availability, data frequency, and benchmark; write leakage rules.
- [x] **P1-M3-T02** Create features available *before* issuance: calendar, lagged prices, lagged load/output, rolling statistics; audit every feature.
- [x] **P1-M3-T03** Create seasonal and naive lagged forecasting baselines; report MAE/RMSE by chronological period.
- [x] **P1-M3-T04** Fit ridge or ordinary linear regression; explain coefficients and regularization.
- [x] **P1-M3-T05** Fit random forest and compare with simpler baselines.
- [x] **P1-M3-T06** Optionally fit XGBoost if added complexity is justified; tune using only training/validation windows.
- [x] **P1-M3-T07** Use rolling-origin / expanding-window backtesting and untouched final test period; confirm no leakage.
- [x] **P1-M3-T08** Analyze model errors by season, high-output days, negative-price regimes, and distribution shifts.
- [x] **P1-M3-T09** Add predictions, benchmarks, evaluation results, and trustworthy feature interpretations to the dashboard.
- [x] **P1-M3-T10** Conclude whether ML improvement is material, repeatable, or absent; document uncertainty.
**Delivery / validation (2026-12-01):** Student explicitly requested full M3 completion. See `docs/M3_DELIVERABLES.md`, `reports/m3_review.html`, `reports/M3_FINDINGS.md`, and the dashboard's Forecast experiment tab. 2025 warm-up/validation selected ridge alpha 100, forest depth 6, the forest ML champion and trailing-seven baseline; immutable lock `d3960bcbc84cbd3e` preceded all new 2026 holdout acquisition. January–March 2026 has 2,159 complete hourly observations and 90 scored daily targets; validation scores 274 of 275 dates because of the known November 2 gap. Forest test MAE $9.93/MWh versus $10.62 baseline (6.5% reduction), but paired 95% interval [−2.83, 4.36] $/MWh crosses zero; reliable improvement is not established. Latest-value baseline scored $9.45 and forest lost March. All 57 tests passed; offline replay reproduced experiment `e2dd8c1bb043b1f1` and all nine output hashes. T02 includes constructed/audited lagged candidates, explicitly excluded from primary ML for missing publication vintages; calendar inputs only. T06 is completed as an optional-method decision: XGBoost deliberately deferred, not fitted. Archived training-label readiness remains an assumption, so the experiment is not certified point in time. Completion records the authorized, validated implementation, not a claim of student review. M4 remains untouched.
**Gate:** Out-of-sample comparison against simple baselines, not just a good-looking prediction graph.

### M3 extension — More history and additional forecasting methods
Student authorized this extension on 2026-12-01 before M4; original M3's inspected January–March 2026 results become development data in this separate experiment. Preserve the original lock/results and use a fresh April–September 2026 final test. See `docs/M3_EXTENDED_PROTOCOL.md`.
- [x] **P1-M3-T11** Research established price/solar forecasting methods and freeze the expanded information sets, search and fresh-test rules.
- [x] **P1-M3-T12** Expand accessible history, preserve missingness/DST, and construct audited delayed-history features under an explicit archived-readiness assumption.
- [x] **P1-M3-T13** Compare fixed baselines, calendar controls, penalized autoregression, forests, histogram boosting, XGBoost, SVR and a fixed ensemble; test history/input effects on matched development dates.
- [x] **P1-M3-T14** Lock choices before fresh-test acquisition, evaluate common dates chronologically, and report uncertainty/regimes rather than searching until a model wins.
- [x] **P1-M3-T15** Deliver the extended report/dashboard/model card, reproducibility evidence, actual findings and a realistic briefing example; stop before M4.

- [x] **P1-M3-T16** Simplify dashboard navigation and explanations, include XGBoost on comparison charts, and add on-demand historical fitting with causal feature masking and saved-prediction parity checks. Preserve frozen experiment choices and scores.

**Extended validation / delivery (2026-12-01):** Student requested the expanded M3 experiment before M4. Added October 2023–December 2024 history: 913 combined development dates / 906 usable targets, with seven missing dates preserved. Compared 31 fixed configurations plus one three-family ensemble on 454 observed development dates; ridge alpha 100 / 730-day window and a latest/weekly blend were selected before new test retrieval. Lock `fd8d6a4c2366bbc4` at 16:44:44 UTC precedes first new source retrieval at 16:45:02 UTC. Fresh April–September 2026: all 4,392 solar/price hours and 183 daily targets. Locked ridge MAE 9.123603 versus baseline 9.119578 $/MWh (−0.04% reduction), 13/15 development and 3/6 test monthly wins, paired 95% interval [−1.40, 1.41] $/MWh: criteria not met. XGBoost's locked family representative has the lowest observed test MAE 8.369203 (8.2% reduction), but its exploratory unadjusted interval [−0.67, 2.30] crosses zero and it was not the preselected overall winner. No replacement champion or reliable superiority claim. All 66 tests passed; full offline replay reproduced experiment `bfd93c246409ae6a` and all nine data-output hashes. Static report's 11 artifact hashes/six images verified; dashboard health HTTP 200 checked. Price QA reconciles total LMP with four components including separate GHG after May 2026; no target or frozen model changes. Original M3 remains intact. See `docs/M3_EXTENDED_DELIVERABLES.md`, `reports/m3_extended_review.html`, `reports/M3_EXTENDED_FINDINGS.md`, and the **Expanded ML study** dashboard tab. T11–T15 completion records the authorized validated implementation, not student review. Archived-readiness caveats remain; M4 pending.

**Dashboard follow-up validation (2026-12-01):** User requested interactive ML visualization, XGBoost chart visibility and a simpler UI. Three main views now separate Forecast results, Try a model and Explore the market. XGBoost is plotted by default with selectable model lines and optional cumulative-error view; static prediction/monthly plots also include it. Replay fits frozen configurations only on button press, masks later actuals before feature construction, and verifies saved-prediction parity. It remains a historical learning exercise, not a live tomorrow service. Market-only filters/custom-date errors do not block forecast views. Details and methods are folded by default; metric help and `docs/DASHBOARD_GUIDE.md` explain interpretation. All 75 tests passed; actual desktop Chrome rendering/button fit verified. Both experiment IDs and all nine extended data-output hashes are unchanged; regenerated report hashes verified. Technical completion does not imply student review. M4 remains pending.

### M3 follow-up — Requested forecasting improvements
- [x] **P1-M3-T17** Fix the actual running-server error and reduce text/callouts; make XGBoost reliably visible.
- [x] **P1-M3-T18** Add original, timestamp-audited weather forecasts without hindsight/reanalysis substitution.
- [x] **P1-M3-T19** Predict hourly price and solar output, combine using forecast-only weights, and compare daily controls.
- [x] **P1-M3-T20** Freeze choices before fresh October–November 2026 acquisition; evaluate common dates and report results/limits before M4.

**Weather/hourly validation (2026-12-01):** Completed the explicitly requested T17–T20 batch; technical completion does not imply student review. Reproduced stale UI import on the existing server, repaired it and verified both XGBoost traces. Original NOAA HRRR source publication timestamps precede issuance. Locked daily Weather XGBoost before fresh October–November acquisition: 61 forecasts / 60 observed daily targets. MAE 8.541563 versus baseline 10.861906 $/MWh (21.4% point reduction), paired interval [−1.17, 5.80], wins one of two months; dependable superiority unproven. Hourly XGBoost MAE 10.015289; no-weather daily XGBoost 10.940661. All 87 tests passed; offline evaluation reproduced experiment `3fd9413ce0c8b945` and all eight output hashes. Five report artifacts and both prior studies verified unchanged. See `docs/M3_WEATHER_DELIVERABLES.md` and `docs/DASHBOARD_GUIDE.md`. Actual-input vintage and limited test-span caveats remain; M4 pending.

- [x] **P1-M3-T21** Add an experimental tomorrow forecast checked on page load, timestamped input/forecast snapshots, explicit missing-weather fallback and a simple comparator. Validate date rollover, causal inputs and caching; preserve historical experiments.

**Live follow-up validation:** 94 tests passed; prospective December 2 forecast generated December 1 at 16:25 Pacific, past-values XGBoost $16.99/MWh versus simple $15.89, using actual history through November 29. NOAA weather metadata returned HTTP 404; fallback is labeled and weather retried after 15 minutes on the next page load. This is an experimental live record with daily refits, not a new accuracy claim. Details: `docs/LIVE_FORECAST.md`. M4 remains pending.

- [x] **P1-M3-T22** Expand available dates, make historical date/model/history controls update forecasts automatically, simplify views/archives, and add chronological training-size/error visualizations without changing saved experiments.

**Flexible dates / training validation:** 101 tests passed. Market SP15 dates span validated cached October 2023–November 2026, with missing hours preserved; other hubs and demand retain narrower coverage. Historical forecasts use all eligible cached dates with a 120-target warmup and configurable six-month/one-year/two-year/all-history fits. Saved result dates update graph and MAE cards. Training experiment plots training versus later 28-day MAE with a common baseline/evaluation grid, training-only preprocessing, progress and prediction comparison. Optional archive controls remove older results from the default view. Existing-server browser verified historical fit and training curves. All three frozen studies/M4 reference preserved. These are exploratory refits, not new confirmation; see `docs/TRAINING_LAB.md`.

- [x] **P1-M3-T23** Review guided forecast paths, explicit date submission, shared chronological training and evaluation, and the training-size chart. Student acknowledged the guided flow.
- [x] **P1-M3-T24** Review clearer saved forecast periods and the native NOAA fallback for tomorrow’s weather forecasts. Validated and closed with the student’s M3 signoff.

**Line controls follow-up:** All four updated forecast lines are selected by default; use **Lines on chart** or click legend labels to hide/show them. Double-click a legend label to isolate a line.

### M4 — Consulting synthesis and reproducibility
- [x] **P1-M4-T01** Select a developer-relevant decision (e.g., capture-value exposure) and state what this dataset can and cannot support.
- [x] **P1-M4-T02** Create transparent *illustrative* production/revenue sensitivity scenarios; distinguish wholesale value from project revenue.
- [x] **P1-M4-T03** Assemble a concise presentation: question, evidence, model comparison, commercial implications, limits/next steps. Use `docs/references/mbb-slides.zip` as the student-provided slide reference; five slides is a starting guideline, not a hard limit. Add slides when they improve clarity.
- [x] **P1-M4-T04** Add reproducibility commands, data dictionary, dependency lock, tests, charts, citation register and model card to the repository.
- [x] **P1-M4-T05** Rebuild from a clean environment (or document any access limits) and present a 5-minute demo.
- [x] **P1-M4-T06** Write a retrospective: what ML helped with, where it did not, and what you personally learned.
**Gate:** Credible executive demo and reproducible project with a defensible negative result allowed.

**M4 delivered:** [Seven-slide briefing and presenter notes](reports/m4/solar_briefing.pptx), [five-minute presenter brief](docs/M4_PRESENTER_BRIEF.md), and [reproduction and data guide](docs/M4_DELIVERABLES.md). The 100 MW scenario uses April and June SP15 prices to stress annual export value. At 25% net export capacity factor, June solar capture implies $3.07M versus $6.03M at the flat price, on the same 219,000 MWh. In the separate forecast test, weather XGBoost improved pooled MAE, with a confidence interval spanning zero and a loss in November. The clean environment reproduced the M2 and M3 experiment IDs and all 15 model/data output hashes. The cached dashboard demo and 110 tests passed. The student approved M4 before requesting the extensions.

### M5 — Optional extension: wind forecasting
- [x] **P1-M5-T01** Specify wind next-day capture-price target and test whether solar features/assumptions transfer.
- [x] **P1-M5-T02** Build wind-specific lagged/forecast features and simple baselines.
- [x] **P1-M5-T03** Train/evaluate models with identical chronological safeguards.
- [x] **P1-M5-T04** Compare accuracy, seasonality and market-value drivers of solar versus wind.
- [x] **P1-M5-T05** Add a concise technology-comparison recommendation and limitations.
**Gate:** Comparable wind results or a clear reason to postpone them.

**Completed:** Wind is available for tomorrow forecasts, historical comparisons and saved results. Over 60 common October–November 2026 dates, the matched past-values wind Ridge MAE was $7.38/MWh vs $9.55 for its simple benchmark. Wind XGBoost scored $8.98. The two-month test is retrospective. Seasonal capture, monthly errors and paired intervals are in [the wind and battery guide](docs/WIND_BESS_DELIVERABLES.md).

### M6 — Optional extension: BESS dispatch economics
- [x] **P1-M6-T01** Define battery parameters: MW, MWh, SOC, duration, efficiency, cycling and price benchmark.
- [x] **P1-M6-T02** Build a tested simple rule-based dispatch strategy and energy-arbitrage gross-margin calculation.
- [x] **P1-M6-T03** Implement constrained optimization with no look-ahead for prospective dispatch decisions.
- [x] **P1-M6-T04** Compare rule-based, predicted-price and perfect-foresight dispatch as distinct scenarios.
- [x] **P1-M6-T05** Stress-test degradation assumptions, efficiencies, price spreads and omitted revenue streams.
- [x] **P1-M6-T06** Present when storage improves value and distinguish arbitrage from full project profitability.
**Gate:** Transparent sensitivity analysis, no invented market revenues or claim of real-world optimality.

**Completed:** The battery dashboard and reproducible sensitivity report use the same power, energy, round-trip efficiency, cycling and wear limits across fixed, predicted-price and perfect-foresight schedules. Seven-day reference margins after assumed wear were $11,460, $13,923 and $14,427 respectively. Both extensions passed Streamlit checks and the full 117-test suite. The student confirmed both milestone checklists on December 2.

---

## PHASE 2: Renewable Project Economics & Scenario Modeling
**Goal:** Link market insights to an auditable, project-level decision framework. This is a separate model from the Phase 1 hub-based price proxy.

**Horizon decision:** Keep the next-day experiment as the operational benchmark. Use annual merchant capture prices over the operating life for valuation, combining Phase 1 historical anchors with explicit market scenarios or supplied forward curves. Compare the first operating year, the first decade and the full project life.

### M1 — Define representative investment case
- [x] **P2-M1-T01** Choose a hypothetical solar asset, optionally paired with storage; specify market, size, COD, and timeframe.
- [x] **P2-M1-T02** Build assumption register: CAPEX, OPEX, generation, degradation, PPA/merchant exposure, curtailment, financing and tax simplifications.
- [x] **P2-M1-T03** Research public benchmark sources and cite dates, ranges, and limitations for each assumption.
- [x] **P2-M1-T04** Write explicit boundary between illustrative SP15 benchmark and actual nodal realized prices.

**For review:** [100 MW CAISO solar case and assumption register](docs/P2_SOLAR_CASE.md). The guided form links asset, offtake, operating dates and price path to the annual model. Public benchmark sources and teaching assumptions are identified in the case register.

**Gate:** Auditable assumptions and documented model scope.

### M2 — Financial and energy model
- [x] **P2-M2-T01** Build annual/optional hourly production and revenue schedule for 20–30 years.
- [x] **P2-M2-T02** Implement revenue cases: fixed-price PPA, merchant, and hybrid; account for capture-value assumptions.
- [x] **P2-M2-T03** Model CAPEX, OPEX, simple financing and cash flows with transparent tax simplifications.
- [x] **P2-M2-T04** Compute NPV, IRR, payback, and DSCR only where applicable; independently check formula signs and units.
- [x] **P2-M2-T05** Add tests and reconcile against hand calculations and known example cases.

**For review:** The annual schedule now compares merchant, partial PPA and full PPA cases with level-payment debt, simplified cash taxes and project/equity return metrics. [Run the financial model](docs/P2_SOLAR_CASE.md#run-and-check-the-result).

**Gate:** Reproducible financial outputs, not merely visual dashboards.

### M3 — Stress-testing and decisions
- [x] **P2-M3-T01** Define market, project-cost, interconnection, timing and performance scenarios.
- [x] **P2-M3-T02** Run one-way, two-way, and optional Monte Carlo sensitivities.
- [x] **P2-M3-T03** Rank material assumptions by impact on NPV/IRR and show interaction effects.
- [x] **P2-M3-T04** Test implications of adding storage, with transparent cost/revenue boundaries.
- [x] **P2-M3-T05** Recommend invest, revise, or defer under explicit criteria; explain missing diligence.
**Gate:** A recommendation demonstrably follows from sensitivity results.

**For review:** [Risk scenarios and decision](docs/P2_SOLAR_CASE.md#stress-tests-and-decision). The app ranks the price, cost, interconnection, timing and generation sensitivities, tests price and cost together, and compares optional storage against the same solar case. The default base and downside cases support a modeled defer decision.

### M4 — Commercial deliverable and Phase 3 interface
- [x] **P2-M4-T01** Add Project valuation to the existing Streamlit app alongside the energy views, with editable scenarios and downloadable assumption/result tables.
  - Available for review in **Project valuation**. Compare contracts or run a price-by-cost sensitivity, then inspect cash flow, payback thresholds and loan coverage. **Predict next year** compares Ridge, XGBoost and a seasonal baseline and passes an annual price into year one. **Forecast project years** compares Ridge, XGBoost and Cambium with annual and monthly views, and carries a selected annual path into valuation. The market view can also pass a complete SP15 solar window as a year-one price scenario. [Walkthrough](docs/P2_SOLAR_CASE.md#run-in-streamlit)
- [x] **P2-M4-T02** Make a five-slide investment committee-style briefing with supporting source notes.
- [x] **P2-M4-T03** Package key calculations as well-tested Python functions callable by future AI agents.
- [x] **P2-M4-T04** Document APIs, input validation, allowed parameter ranges and error handling.

**For review:** [Committee PDF](reports/phase2/investment_briefing.pdf) · [Editable slides](reports/phase2/investment_briefing.pptx) · [Presenter brief](docs/P2_PRESENTER_BRIEF.md) · [Investment API and input validation](docs/P2_INVESTMENT_API.md).

**Gate:** Human-auditable model ready for programmatic reuse.

**Validation checkpoint:** The student accepted the delivered Phase 2 scope. The annual model, deterministic sensitivities, investment flow, exports and seven-slide briefing were verified. Optional hourly project cash flows and Monte Carlo sensitivity remain extensions.

---

## PHASE 3: Agentic Renewables Advisory Workflow
**Goal:** Test whether grounded AI agents improve research, analytical workflow and decision communication without obscuring uncertainty or bypassing human review.

**Toolkit pilot:** The student approved the setup with six agent role briefs, seven skills including MBB slides, runnable market and investment tools, and a dated public source register. The case briefs and reference results support M1 evaluation. [Advisory pilot](advisory/README.md) · [Toolkit design](docs/P3_ADVISORY_TOOLKIT.md)

**Toolkit overview:** The [slides](reports/project/renewables_advisory_lab.pdf) and [presenter brief](docs/PROJECT_PRESENTER_BRIEF.md) show how the roles, skills and tools turn a brief into a reviewed investment case. The workflow comparisons remain open.

### M1 — Workflow and evaluation design
- [x] **P3-M1-T01** Map a real public-data-only advisory workflow from client brief to decision memo.
- [ ] **P3-M1-T02** Define benchmark cases, expected outputs, factual rubric, analyst time, token/API cost, and failure conditions.
- [ ] **P3-M1-T03** Run baseline workflow manually and with one general-purpose LLM; retain outputs.
- [ ] **P3-M1-T04** Design approval gates, citation requirements, prohibited unsupported claims and data-security restrictions.
**Gate:** Measurable baseline and evaluation protocol before creating agents.

### M2 — Reusable skills, tools and references
- [x] **P3-M2-T01** Create a `market-analysis` skill with instructions, examples, valid input/output schema and methods.
- [x] **P3-M2-T02** Create a `financial-modeling` skill backed by Phase 2 deterministic calculations.
- [ ] **P3-M2-T03** Create `permitting-research` and `investment-diligence` skills with source verification and human review requirements.
- [x] **P3-M2-T04** Expose validated data/model functions via simple callable tools; add MCP only if it improves integration.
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

## Forecast expansion

The student requested a staged expansion of the forecasting tool. [Phase gates and collector](docs/FORECAST_EXPANSION.md)

- [ ] **F1** Collect and audit CAISO demand and renewables forecasts. The collector and alignment are implemented and one complete prospective capture is eligible. Original pre-cutoff archive versions remain unverified in the sampled files.
- [ ] **F2** Compare matched XGBoost backtests with and without forecast net load. Three Grid Status samples passed the stored publication-time audit, and two have observed capture prices. A complete historical export or SQL access is needed for scoring. [F2 archive check](docs/FORECAST_EXPANSION.md#grid-status-publication-time-archive)
- [ ] **F3** Extend coverage and test dated gas, hydro, import and outage inputs. Tested 333 matched next-day forecasts and two 12-month issue windows using archived CAISO outages, EIA outlooks and planned California solar additions. Regional gas and CAISO imports still need publication-vintage evidence. [Results and commands](docs/FORECAST_EXPANSION.md#f3--market-context)
- [ ] **F4** Calibrate prediction ranges and compare paired hourly scenarios for storage. Replayed 60 matched days and checked coverage, width and storage margin for two solar-to-battery sizes. [Results and command](docs/FORECAST_EXPANSION.md#f4--forecast-ranges-and-storage-decisions)
- [ ] **F5** Compare multi-horizon models. The solar CNN/XGBoost blend led the 333-day replay and runs experimentally in Predict and the advisory tool. Ridge led the separate 332-day wind replay. Battery dispatch ranks the hourly price forecasts, and longer horizons use their own model evidence. [Results and commands](docs/FORECAST_EXPANSION.md#run-the-models-in-predict)

## Current next action

Review the F5 forecasts and confirm the roadmap entry. Use the daily weather XGBoost forecast as a reference for the experimental solar blend. Reserve fresh delivery dates for prospective confirmation and keep collecting cutoff-verified net-load forecasts and observed capture prices for F2.

For the advisory pilot, run the manual and general-purpose LLM baselines on the [two public briefs](advisory/examples/briefs.md) and compare with the [verified reference answers](reports/advisory/pilot_reference.md).
