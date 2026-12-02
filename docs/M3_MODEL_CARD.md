# M3 model card

**Purpose:** Educational comparison of next-day SP15/system-solar export capture-price forecasts with simple baselines. This evaluates a narrow historical benchmark, not plant revenue or investment/trading suitability.

**Target and timing:** Daily sum(export MWh × price)/sum(export MWh), $/MWh, negative prices retained. Issue at 08:00 Pacific D−1; use target labels through D−3 only. Five-minute positive aggregate MW is integrated before hourly weighting. This preserves the M1 definition and source interval-boundary limitation.

**Models:** StandardScaler fitted within each training window followed by ridge regression (alpha selected from 1,10,100); random forest (100 trees, depth 3 or 6 selected on validation, minimum leaf 7, seed 2025). Ridge penalizes large coefficients to reduce sensitivity to a small sample. Forest averages trees that divide feature space, allowing nonlinear relationships but sometimes extrapolating seasonal changes poorly. Four delayed-label naive/seasonal baselines are required competitors. XGBoost was considered and deferred to avoid added complexity before these comparisons establish value.

**Features:** Known calendar encodings only: seasonal sine/cosine, weekday sine/cosine, weekend, delivery-day hours. Lagged price/load/output/capture candidates are saved and audited, but excluded because original publication/revision vintages are unavailable. Calendar inputs do not anticipate actual clouds, outages or congestion. Training and baseline archived labels also lack vintage certification; D−3 is a readiness assumption, not proof.

**Evaluation:** 2025 was explored in M2, so it supplies warm-up and expanding-window April–December validation, not an untouched test. Selection is locked before new January–March 2026 acquisition. Daily prequential test refits use only eligible prior labels, including earlier test outcomes once delayed. All six configurations score on the same observed dates; missing actuals are omitted without imputation. The persisted lock records choices and source/code hashes. See `reports/M3_FINDINGS.md` for actual metrics and the fixed January 15 example; `selection_lock.json` records selected settings.

**Uncertainty:** MAE, RMSE, bias, monthly and retrospective regime errors, paired seven-day block-bootstrap interval, validation-month wins. Material improvement requires ≥5% test MAE reduction, positive interval lower bound and ≥6/9 validation month wins. Meeting criteria would still not establish deployment readiness. No per-day prediction intervals are estimated.

**Interpretations:** Ridge standardized coefficients and validation permutation importance come from an August-training/September-validation snapshot. They describe model reliance, not causation; calendar features are correlated and shuffled combinations can be unnatural. They are not test-set tuning criteria.

**Limits:** One training-year seasonal cycle, one test quarter, source revision/publication uncertainty, provisional fuel interval starts, aggregate generation/hub mismatch, uncertain source negative-generation semantics, unobserved plant contracts/costs. The 2025 DST fall-back day has no complete target; new test coverage is separately reported. No live forecast is served. Reconsider the protocol with genuinely timestamped forecast/publication archives and more seasonal cycles before claiming operational skill. M4 remains separate.

**Reproducibility:** `python scripts/build_m3.py --offline` verifies and reuses the immutable selection lock and source caches. `experiment_manifest.json` records versions and hashes; exact dependencies from this environment are stored in `reports/m3_environment.txt`. This is an environment record, not a clean-environment installation guarantee.
