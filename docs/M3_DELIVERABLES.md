# M3 deliverables and walkthrough

M3 asks whether machine learning predicts tomorrow's solar capture price better than a simple historical average. It adds a reproducible historical forecast experiment, not a live forecast service. The target remains the agreed **export-only** SP15/system-solar benchmark; signed-net value remains an M2 sensitivity.

## Open these first

| Deliverable | Where | How to use it |
|---|---|---|
| Portable visual review | `reports/m3_review.html` | Open in a browser; six embedded plots and scores need no server. |
| Findings and realistic example | `reports/M3_FINDINGS.md` | Read the conclusion, then the January 15 scenario and limits. |
| Interactive dashboard | `app.py`, **Forecast results → Earlier experiment** | Compare actual, selected ML and baseline; choose a 2026 test month. The 2025 sidebar applies to market tabs only. |
| Protocol and timing rules | `docs/M3_PROTOCOL.md` | Explains issuance, delayed labels, feature eligibility, selection and uncertainty. |
| Model card | `docs/M3_MODEL_CARD.md` | Intended use, model assumptions and limitations. |
| Dataset/metric definitions | `docs/M3_DATA_DICTIONARY.md` | Interpret CSV columns, units and provenance. |
| Reusable code | `src/forecasting.py` | Feature audit, expanding fits, baselines, selection lock and scoring. |
| Figures | `reports/figures/m3/` | Six standalone PNGs for inspection. |
| Machine-readable experiment | `data/processed/m3_2025_2026/` | Daily predictions, scores, monthly/regime errors, interpretations, lock and checksummed manifest. Local data are ignored by Git. |
| New test source data | `data/raw/caiso/`, `data/processed/2026-01-01_2026-04-01/` | Cached original files/metadata and hourly integrated holdout, using the M1 pipeline. |

From the project folder:

```bash
.venv/bin/python -m pip install -r requirements-ml.txt
.venv/bin/python scripts/run_dashboard.py
```

Open **http://127.0.0.1:8501** and open **Forecast results → Earlier experiment**. Ctrl+C stops the local server. Existing running servers should reload; restart the command if needed.

Rebuild from existing local caches without downloading or changing model selection:

```bash
.venv/bin/python scripts/build_m3.py --offline
.venv/bin/python -m pytest -q
```

The default build verifies/reuses the selection lock, reprocesses cached 2026 source data, evaluates frozen settings, then regenerates the report. `--stage report` rebuilds only presentation. First-time source acquisition uses `--stage select`, then `--stage fetch`, then `--stage evaluate`, then `--stage report`; the selection stage must precede new holdout retrieval. A clean checkout without ignored source caches needs M1/M2 inputs first. Never delete the lock to retune after seeing test results.

## How to look at it

1. Read the findings' baseline and ML **test MAE** first. Lower means smaller average absolute error in $/MWh. A negative “MAE reduction” means ML performed worse.
2. Look at RMSE and signed bias, then the monthly chart. A seasonal average may follow the general curve while missing individual weather/price changes.
3. Inspect negative-price and high-output error slices with **n**, not errors alone. Slices overlap; they are retrospective diagnostics.
4. Read the uncertainty interval as uncertainty about **average error improvement**, not tomorrow's price range. A range spanning zero does not establish a reliable improvement.
5. Inspect validation feature importance as model behavior. It does not identify a causal driver of prices.

The report/dashboard use January 15, 2026 as a fixed historical briefing example: forecast issued January 14 at 08:00 Pacific, labels through January 12, then compared with the subsequently observed capture price. The actual predictions and misses are printed in the findings. An analyst could use this to assess whether a more complicated model improves a market-value briefing before relying on it. The experiment does not estimate a specific plant's settlement or justify a trade.

For a learning check, predict what a negative error-reduction percentage means before reading the conclusion. Then find a month where the headline model's performance changes relative to the baseline and compare the sample counts.
