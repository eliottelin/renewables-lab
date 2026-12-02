# M3 forecast protocol — fixed before new holdout retrieval

The target is the **next delivery day's SP15 solar export-only daily capture price**, in $/MWh, using the agreed positive-part aggregate-output proxy. Signed-net value remains a historical sensitivity, not a second forecasting target.

## Forecast timing and input eligibility

- Issue at **08:00 America/Los_Angeles on D−1** for delivery date D. Construct the local clock time before timezone localization; adding eight elapsed hours across a DST transition would be wrong.
- Historical target labels may enter training/baselines only for delivery dates **D−3 or earlier**. This gives approximately 32 hours between the latest eligible day's end and issuance (31/33 around DST). This is an explicit readiness assumption for archived labels, not verified historical publication vintages.
- Accepted ML features: target-date day-of-year sine/cosine, weekday sine/cosine, weekend indicator, and known physical hours in that delivery day. They are deterministic calendar information.
- Create/audit three-day lag candidates for capture price, flat price, solar output and load, and a trailing seven-day capture mean ending at D−3. Exclude them from headline ML because original publication times and revisions cannot be established. Same-day/future actual prices, output and load are never model features.
- All models/baselines use the same delayed archived-label information boundary. Calendar-only exogenous features reduce an availability risk; they do **not** make this an end-to-end certified point-in-time backtest. Revised historical labels remain a limitation.

CAISO's [day-ahead overview](https://www.caiso.com/Documents/Presentation-Existing-Day-Ahead-Market-Overview.pdf) describes a 10:00 market close and approximately 13:00 publication. The [2025 tariff](https://www.caiso.com/documents/conformed-tariff-as-of-nov-24-2025.pdf) also describes day-ahead publication by 13:00. The earlier issuance avoids using that delivery day's cleared prices. Neither document proves publication vintages for our historical inputs.

## Splits, selection, and test handling

2025 was already explored in M1/M2 and is **not** presented as an untouched test set. Warm-up is January–March 2025. Daily expanding-window validation runs **April 1–December 31, 2025**, with one monthly reporting fold for each of those nine months. Every fit uses eligible past labels only; preprocessing is fitted inside each training window.

Choose ridge alpha from **1, 10, 100** and random-forest depth from **3, 6**, with 100 trees, minimum leaf size 7, fixed seed 2025, and one compute thread. Choose a baseline and ML champion by validation MAE only. Four baselines: latest eligible capture, seven-calendar-day persistence, mean of the last seven available eligible targets, and mean of the last eight eligible same-weekday targets. Missing lag-seven targets fall back to latest eligible capture; no future interpolation.

Save an immutable selection lock before retrieving the new **January 1–March 31, 2026** holdout. The lock contains the protocol, candidates, selected settings, validation hashes, input version, code hash and UTC lock time. Subsequent builds reuse/verify it, not retune against test results. XGBoost is deferred: two model families and a small dataset are sufficient for this experiment before adding complexity.

The test is **prequential**: settings/selection remain frozen, but the models refit daily and may consume earlier test outcomes once those dates pass the same D−3 embargo. This models sequential updating; it does not mean training once and withholding all test outcomes forever. No later test date is used to fit an earlier forecast. Daily dates with unavailable actual targets are forecast but omitted from every model's error score on a common mask; missing outcomes are never zero-filled.

## Metrics, interpretations, and decision rule

Report MAE, RMSE and signed bias in $/MWh, sample counts, monthly folds, seasons, negative-target days, days with any negative hourly price, and high-output days. Retrospective regime labels use actual outcomes solely for error diagnosis, never prediction. The high-output threshold for test diagnostics comes from pre-test training data.

The predeclared material-improvement check requires at least **5% test MAE reduction** versus the validation-selected baseline, a positive lower bound for a paired **seven-calendar-day circular block-bootstrap 95% interval** on mean absolute-error reduction, and improvement in at least **six of nine** validation months. These are research reporting criteria, not statistical proof of deployment suitability. One full training-year cycle and one held-out quarter cannot establish broad repeatability.

Permutation importance and standardized ridge coefficients use a validation-only snapshot trained through **August 29, 2025** and evaluated on September. Importance measures model reliance, not causal effects. Correlated calendar encodings and shuffled combinations limit interpretation. Bootstrap intervals describe average comparative error, not per-day prediction intervals.

All model settings and this decision rule are fixed before first 2026 holdout retrieval. A completed experiment can find no ML improvement. M3 does not produce a live November 2026 forecast, a trading decision, or actual project revenue.
