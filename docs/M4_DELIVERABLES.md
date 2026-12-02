# M4 · Solar wholesale exposure

**Decision:** How should a solar developer screen the wholesale energy value of uncontracted output before setting a revenue assumption?

Use solar-weighted prices and vary export volume and capture price. At project diligence, replace the system proxy with the project's hourly export profile, the relevant settlement prices and the actual offtake or hedge terms. Keep the simple forecast in day-ahead monitoring while collecting more weather-model evidence.

| Open | Use it for |
|---|---|
| [PowerPoint briefing](../reports/m4/solar_briefing.pptx) · [PDF](../reports/m4/solar_briefing.pdf) | Seven slides with editable PowerPoint exhibits, speaking notes and grouped sources. |
| [Five-minute presenter brief](M4_PRESENTER_BRIEF.md) | Slide-by-slide talking points and a dashboard demo route. |
| [Scenario values](../reports/m4/scenario_values.csv) | Nine sensitivities. Filter by export factor to compare prices at the same energy. |
| [November 30 hourly example](../reports/m4/hourly_example.csv) | Recalculate an equal-hour price and a solar-weighted price from the same 24 hours. |
| [Model card](M4_MODEL_CARD.md) · [Retrospective](M4_RETROSPECTIVE.md) | Forecast evidence, what has been learned, and open questions. |

## Scenario math

The illustrative project is **100 MW AC**. Use **8,760 hours** for a standardized non-leap scenario year and net export capacity factors of **20%, 25%, and 30%**. Net export capacity factor is export MWh divided by rated AC MW times annual hours. It represents energy delivered after any losses or curtailment reflected in the chosen assumption. No extra loss deduction is applied.

```text
annual net export (MWh) = AC capacity (MW) × 8,760 hours × net export capacity factor
gross wholesale energy value ($) = annual net export (MWh) × price ($/MWh)
```

| Net export capacity factor | Annual export | April solar capture −$4.55/MWh | June solar capture $14.01/MWh | June flat hub average $27.53/MWh |
|---|---:|---:|---:|---:|
| 20% | 175,200 MWh | −$0.80M | $2.45M | $4.82M |
| 25% | 219,000 MWh | −$1.00M | $3.07M | $6.03M |
| 30% | 262,800 MWh | −$1.20M | $3.68M | $7.23M |

April and June 2025 are observed complete months. We round their SP15 prices to cents before using them as scenario assumptions. The April value illustrates a negative price regime, June's capture price shows a positive solar-weighted case, and June's flat average isolates the effect of weighting. Each price is held constant for an illustrative annualization. No likelihood or expected annual price is assigned. At 25%, a $1/MWh move changes gross energy value by $219,000. The June weights produce a $2,960,880 gap at the same export volume.

The benchmark pairs **CAISO-wide solar exports** with **SP15 day-ahead hub prices**. Project receipts depend on hourly production, dispatch and curtailment, nodal basis, real-time deviations and settlement, contract terms, and other revenue streams. The table measures gross energy value. It excludes those separate settlement adjustments, contract payments, costs, financing and taxes.

## Reproduce the briefing

Use Python 3.14.6 on macOS arm64 for the verified environment. The [dependency lock](../requirements-m4-macos-arm64.lock.txt) pins direct and transitive Python packages. The tested machine also uses Homebrew `libomp` 23.1.6 for XGBoost. A different platform or package version may give different bytes. Start in the project root:

```bash
python3.14 -m venv .venv-m4
.venv-m4/bin/python -m pip install -r requirements-m4-macos-arm64.lock.txt
.venv-m4/bin/python -m pip check
```

With the local data cache:

```bash
.venv-m4/bin/python scripts/build_m4.py
.venv-m4/bin/python scripts/run_dashboard.py
LOKY_MAX_CPU_COUNT=1 .venv-m4/bin/python -m pytest -q
```

To regenerate the briefing and scenarios in a checkout with no raw cache, use the bundled [evidence snapshot](../reports/m4/evidence.json). The snapshot includes project analysis IDs, the 24 example hours and the reported forecast scores. This path reproduces the briefing and scenario arithmetic from saved evidence:

```bash
.venv-m4/bin/python scripts/build_m4.py \
  --evidence reports/m4/evidence.json --output-dir /tmp/renewables-m4-review
```

Add `--capacity-mw 75` to rebuild a 75 MW scenario matrix. The historical prices and forecast metrics stay tied to their source evidence. Write to a new output directory for alternative cases.

### Clean environment rebuild evidence

A newly installed environment reproduced M2 analysis `1bcd9ff95bad93c3` and M3 weather experiment `3fd9413ce0c8b945` in a separate working copy. The rebuild used copies of the processed caches and read the existing raw cache in offline mode:

```bash
.venv-m4/bin/python scripts/build_m2.py
LOKY_MAX_CPU_COUNT=1 .venv-m4/bin/python scripts/build_m3_weather.py --stage all --offline
.venv-m4/bin/python scripts/build_m4.py
```

All seven M2 data-output hashes and eight M3 model-output hashes matched. The M3 command reused the locked development results, rebuilt weather inputs and the final target from cached sources, refit the final-test models, and regenerated scores. Raw cache files and original retrieval timestamps are local and ignored by Git. A fresh download can reflect source revisions and cannot recreate the original acquisition timestamps. Retain the lock and the original cache when reproducing the historical evidence. See the [M2 guide](M2_DELIVERABLES.md) and [M3 weather guide](M3_WEATHER_DELIVERABLES.md) for inputs and acquisition commands.

## Data dictionary

| Field | Unit and definition |
|---|---|
| `capacity_mw_ac` | Nameplate AC MW of illustrative solar project. |
| `net_capacity_factor` | Fraction of maximum annual AC energy delivered as net export. |
| `annual_export_mwh` | MW × 8,760 h × factor. |
| `price_assumption` | `april_capture`, `june_capture`, or `june_flat`. |
| `price_usd_mwh` | Signed USD/MWh applied to all annual export in that scenario. |
| `gross_energy_value_usd` | Signed gross wholesale energy value before other settlement items and costs. |
| `hour_pt` | Pacific local start hour on November 30, 2026, a 24-hour delivery day. |
| `lmp_usd_per_mwh` | Reported total hourly SP15 day-ahead locational marginal price. |
| `solar_export_mwh` | Sum of positive reported aggregate solar MW × 5/60 hours within each hour. |
| `mae`, `month_mae`, `paired_ci` | Pooled or monthly mean absolute daily forecast error in $/MWh. `paired_ci` is a 95% interval for the paired MAE improvement on common dates. |

See the [M2 data dictionary](M2_DATA_DICTIONARY.md), [M3 data dictionary](M3_DATA_DICTIONARY.md), and [weather protocol](M3_WEATHER_PROTOCOL.md) for the underlying source, timestamp, and quality rules.

## Citation register

| Slides | Evidence and source |
|---|---|
| 1–3 | CAISO-wide positive solar output and SP15 day-ahead LMP, aligned in the [project data method](DATA_METHOD.md). See [CAISO Today’s Outlook supply](https://www.caiso.com/todays-outlook/supply), [CAISO OASIS](https://www.caiso.com/systems-applications/portals-applications/open-access-same-time-information-system-oasis), and the [M2 memo](../reports/M2_FINDINGS.md). |
| 4 | Locked Oct–Nov 2026 scores and paired bootstrap results. See [M3 findings](../reports/M3_WEATHER_FINDINGS.md) and [NOAA HRRR archive](https://registry.opendata.aws/noaa-hrrr-pds/). |
| 5 | Scenario and forecast implications rely on the results above. [Berkeley Lab Utility-Scale Solar 2026](https://emp.lbl.gov/utility-scale-solar) provides independent project-level context with its own valuation conventions. |
| Design | The user-supplied local reference `docs/references/mbb-slides.zip` informed the alignment, white and charcoal layout, orange accent and short exhibit-led copy. |

The project artifacts and demo are local. The repository currently has no Git remote configured.
