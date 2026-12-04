# Forecast expansion

The goal is to improve the next-day SP15 solar capture-price tool used by the advisory toolkit. Use the same export-weighted target, signed prices, 08:00 Pacific issue time and chronological comparisons throughout. The regional capture price pairs CAISO-wide solar output with an SP15 hub price. [Current forecast protocol](M3_WEATHER_PROTOCOL.md)

## Phases

| Phase | Work | Evidence before advancing |
|---|---|---|
| **F1 · Verify the data** | Capture CAISO demand, wind and solar forecasts with receipt timestamps. Align the reports to delivery hours and preserve the original files and checksums. | Demonstrate valid hourly arithmetic, retain 23/25-hour days, and count complete dates with both responses available by 08:00 Pacific. |
| **F2 · Test net load in XGBoost** | Compare the seasonal baseline, existing XGBoost input set, and the same XGBoost fit with a small set of net-load features. Keep the model settings and test dates matched. | Have enough eligible dates for distinct chronological training and testing. Check average error and misses on oversupply days. |
| **F3 · Add market context** | Extend matched history and test regional gas prices, hydro, imports and outage indicators one group at a time. For next-year forecasts, test historical releases of EIA demand and fuel outlooks and proposed generator additions. | Use only information available at the relevant issue time. Measure the incremental improvement on the same dates and leads. |
| **F4 · Model uncertainty and hourly relationships** | Calibrate prediction ranges. For batteries, compare paired hourly price and solar scenarios that keep their timing relationship. | Check out-of-sample range coverage and width. Evaluate dispatch with information available at the time, then score it against realized prices. |
| **F5 · Compare an advanced architecture** | With sufficient aligned history, test one multi-horizon neural model such as a Temporal Fusion Transformer against the strongest simpler model. Use the same information set. | Verify the improvement across seasons, including negative-price periods, and check whether it changes a practical decision. For a plant-specific study, obtain actual plant export data and the matching settlement node. |

Keep an untouched holdout for a full seasonal cycle when coverage allows. Keep the project-year valuation on explicit scenario paths. Promote model changes into the dashboard and update the toolkit deck when the evidence supports the change.

## F1 · CAISO forecast input audit

The public OASIS API provides hourly demand and wind/solar forecasts. The default pairs **two-day-ahead demand** (`SLD_FCST`, `2DA`) with **day-ahead renewable forecasts** (`SLD_REN_FCST`, `DAM`) for the same delivery day. Earlier demand is a candidate for the morning cutoff. Use `--demand-market DAM` to audit the day-ahead demand alternative. [CAISO API examples](https://www.caiso.com/documents/oasis-frequently-asked-questions.pdf#page=2)

- Take demand from `CA ISO-TAC`, and sum solar and wind separately across `NP15`, `SP15`, and `ZP26`. Keep other balancing-area rows outside that scope. Subtract solar and wind MW from demand MW to produce a signed **net-load proxy**. It is a forecast of power, while capture price uses energy delivered in MWh.
- Join by UTC start and end timestamps on the requested Pacific delivery day. Require every hourly interval and reject duplicates, missing values and invalid components.
- OASIS archives returned complete forecasts with delivery timestamps and request-time filenames. For the tested historical date, XML headers also used the current download time. Mark a capture `eligible` only when both source responses were received by the existing 08:00 Pacific cutoff. A complete later download has status `unverified_at_cutoff`. Missing or invalid data has status `unavailable`.
- A local capture is evidence that the returned version was available by the receipt time. The archive download time and an HTTP `Last-Modified` header do not establish earlier availability in this audit. Day-ahead demand and renewables may follow different release schedules. For a backtest using prospective records, choose the latest complete capture available by each cutoff and record its age.

### Run the collector

Use the project virtual environment. With no date argument the command samples tomorrow, using Pacific calendar dates. Run it before 08:00 Pacific to capture evidence for the existing issue time. If a report is unavailable, a later run saves a separate capture.

```sh
.venv/bin/python scripts/fetch_net_load_inputs.py
.venv/bin/python scripts/fetch_net_load_inputs.py --date 2025-04-15 --date 2025-11-02
.venv/bin/python scripts/fetch_net_load_inputs.py --date 2025-04-15 --offline
```

| Local output | Contents |
|---|---|
| `data/raw/caiso/net_load/<day>/<market>/<capture>/` | Forecast ZIPs and SHA-256 request sidecars with receipt times. |
| `data/processed/net_load_audit/<day>/<market>/<capture>/audit.json` | Cutoff, matched hours, eligibility status, source records and processing errors. |
| `hourly.parquet` beside the audit | Validated demand, wind, solar and net load in MW, plus the `eligible_at_cutoff` flag. |

Offline mode replays the original receipts. The app continues to use the existing tested models while the net-load audit is underway.

### Initial samples

The first 2DA-demand captures paired in full for April 15, 2025 (24 hours), the November 2, 2025 fall-back day (25 hours), and December 4, 2026 (24 hours). These three captures were received after their issue cutoffs. They validate the source fields and time alignment.

The December 5, 2026 sample contained 24 complete hours. Both responses arrived shortly after noon Pacific on December 3, ahead of the December 4 cutoff. Offline replay retained the timestamps and reproduced the eligibility result. This is one eligible delivery day. The F2 comparison needs a dated archive with auditable earlier versions or more prospective captures and their realized outcomes.

## F2 · Matched net-load backtest

1. Select the latest complete 2DA-demand and DAM-renewables capture received before or at each 08:00 Pacific cutoff. Verify the hourly file against the audit and retain its source reference. Join by Pacific delivery date to the validated SP15 and solar outcomes.
2. Compare the existing recent-plus-weekly baseline, the fixed past-values XGBoost model, and the same XGBoost model with three forecast features. Use daily mean net load, daily minimum net load and net load weighted by forecast solar output. Each delivery interval is one physical hour, including the repeated fall-back hour, so this last feature is weighted by forecast solar MWh while the resulting net load stays in MW.
3. Fit both XGBoost models on identical dates within the last 730 calendar days, using observed capture prices through D−3. Require 120 matched training dates and at least 30 paired evaluation dates before reporting scores. These are minimums for a preliminary result. Flag low-net-load days using the bottom quartile of the solar-weighted feature in each training window. Compare MAE, RMSE and bias across the same dates, with a separate score for that subset.

The control uses the existing calendar and lagged inputs. This tests whether CAISO forecast net load adds value to that input set. A later comparison against the weather XGBoost model also needs matched, cutoff-verified NOAA inputs. The existing caveat about historical revisions to lagged actuals applies to both models. Grid Status lists a publication-time field for its DAM renewables dataset. Its open-source CAISO reader derives a scheduled 07:00 local time for this report, so confirm how the hosted field was populated before using it as evidence of what actually arrived before cutoff. [Grid Status dataset](https://www.gridstatus.io/datasets/caiso_renewables_forecast_dam/api-code) · [CAISO reader implementation](https://opensource.gridstatus.io/en/latest/_modules/gridstatus/caiso/caiso.html#CAISO.get_renewables_forecast_dam)

Run from the repository root. The command reads local forecast audits and validated market data. It prints the coverage, source manifest hashes, and, when the sample qualifies, paired predictions and scores in $/MWh. `insufficient_data` means the coverage check ran successfully and found too few dates to score.

```sh
.venv/bin/python scripts/run_net_load_backtest.py --output data/processed/net_load_backtest.json
```

As of December 3, 2026, four cached audits yielded one verified forecast date and zero dates with a matched observed capture price. The scoring path has been exercised on synthetic data. The real run reports coverage only. As prospective delivery days finish, build their validated market data with `scripts/build_dataset.py` using a Pacific start date and an exclusive end date, then rerun the comparison.

### Grid Status publication-time archive

The December 4, 2026 probe used Grid Status’s stored `publish_time_utc` as the availability evidence. For operating day November 13, the 08:00 Pacific cutoff is **November 12 at 16:00 UTC**.

| Series | Grid Status dataset | Area | Stored publication time, Pacific |
|---|---|---|---|
| Two-day load | `caiso_load_forecast_2_day` | `CA ISO-TAC` | November 11 at 09:10 |
| Day-ahead load | `caiso_load_forecast_day_ahead` | `CA ISO-TAC` | November 12 at 09:10, after cutoff |
| Solar and wind | `caiso_renewables_forecast_dam` | `CAISO` | November 12 at 07:00 |

The renewable query returned eight forecast versions per hour on November 13, including the most recent eligible one. The same selection produced complete grids on January 2, 2025 (24 hours) and November 1, 2026 (25 hours). The latter retained both 01:00 Pacific intervals and has incomplete observed solar data in the market archive. The three sample dates yielded two matched capture-price outcomes and no F2 scores. Grid Status is checking how closely its publication timestamps track when CAISO actually made each version available. [Grid Status MCP documentation](https://docs.gridstatus.io/developers/ai-agents/mcp-server)

For each dataset query, set the delivery start and exclusive end to the UTC equivalents of consecutive Pacific midnights. Filter load to `tac_area_name = CA ISO-TAC` and renewables to `location = CAISO`. Keep every returned version and save each full MCP result as one JSONL record with the submitted query fields under `args` and the response under `result`. The importer applies the cutoff per hour, takes the newest eligible version, and rejects truncated batches or conflicting values with the same timestamp. It computes the signed net-load proxy in MW from the three component forecasts. Store provider responses and sample outputs in the ignored data directories.

```sh
.venv/bin/python scripts/run_net_load_backtest.py \
  --gridstatus data/raw/gridstatus_net_load/samples.jsonl \
  --output data/processed/gridstatus_net_load/sample_backtest.json
```

The existing OAuth connection supports dataset queries. Its tool list did not expose SQL, and both bulk-export requests returned a plan restriction. All 22 larger trial queries reported truncation at 240–243 rows each. The next data requirement is a complete export or SQL access for the historical range. With that history, use the same importer and keep provider publication evidence distinct from the direct OASIS receipt audit.

## F3 · Market context

The next-day experiment compares the existing recent-plus-weekly baseline and weather XGBoost with three otherwise identical XGBoost variants. Each adds one feature group. Every model uses the same forecast dates, and the XGBoost variants use the same training dates, hyperparameters and weekly refits. The most recent training outcome is at least three delivery days before the refit date. Archived outcomes can still contain revisions. January–September and October–November 2026 are two retrospective windows previously used in the weather study. [Weather study](M3_WEATHER_PROTOCOL.md)

| Input | What entered the model | Availability evidence |
|---|---|---|
| SP15 thermal outages | Mean scheduled thermal outage MW across all hours of the delivery day. | Fifty named CAISO `AGGR_OUTAGE_SCH` editions sampled every 14 days. `REPORT_DATE` is the published report date. The reader uses reports dated before the issue day, permits report ages of 2–15 days from delivery, and uses the newest complete hourly version in the sampled set. The midnight GMT conversion identifies the report day, so the test conservatively does not infer an hour of publication from it. |
| Hydro outlook | Monthly California and Northwest conventional hydropower generation outlook in TWh, used as context for each day in the month. | Original EIA STEO archive editions `HVEPGEN_CA` and `HVEPGEN_NW`, selected by the latest release strictly before the issue date. |
| Gas outlook | Monthly Henry Hub spot price outlook in dollars per thousand cubic feet, used as a national gas benchmark. | EIA STEO `NGHHMCF` from the same vintage rule. |
| Regional gas and CAISO imports | Candidate sources are audited. | The sampled CAISO `PRC_FUEL` file has gas delivery dates and no original release timestamp. EIA republishes the ICE historical gas data biweekly. CAISO's day-ahead import schedule is a market result published after the 08:00 issue time. A historical version available before the cutoff is still needed for each candidate. |

An outage figure in MW measures capacity expected to be unavailable. The daily mean gives each real delivery hour equal weight, including both fall-back hours when present. The hydro outlook in TWh measures energy over a month. The SP15 solar capture target is weighted by exported solar MWh and remains in $/MWh. [CAISO OASIS specification](https://www.caiso.com/documents/oasis-interfacespecification_v5_1_1clean_fall2017release.pdf#page=39) · [CAISO market operations manual](https://www.caiso.com/documents/business-practice-manual-market-operations-dame.pdf#page=81) · [EIA outlook release archive](https://www.eia.gov/outlooks/steo/outlook.php) · [EIA wholesale market archives](https://www.eia.gov/electricity/wholesale/)

### Next-day result

| Model | Mean absolute error ($/MWh) | Reduction versus weather XGBoost ($/MWh) |
|---|---:|---:|
| Recent + weekly baseline | 9.70 | |
| Weather XGBoost | 6.88 | |
| Weather + Henry Hub outlook | 6.76 | 0.12 |
| Weather + SP15 thermal outages | 6.80 | 0.08 |
| Weather + California/Northwest hydro outlook | 6.89 | −0.01 |

All rows cover the same 333 days from January through November 2026. The Henry Hub addition lowered MAE by 1.8%, with a paired seven-day block-bootstrap 95% interval from −$0.03 to +$0.26/MWh for the reduction. The outage improvement also has an interval spanning zero. The October–November comparison alone gives a larger Henry Hub reduction of $0.35/MWh. The broader retrospective result gives more context for interpreting that shorter period. Keep weather XGBoost as the existing option pending fresh confirmation.

### Next-year horizon

The June and September 2025 issue months produce 24 predictions covering 15 distinct delivery months. All models use the same training and evaluation months. The Ridge variants use the same regularization and scale any new inputs on the training months alone. Each training example uses the edition available at the same forecast lead as its evaluation target.

| Model | Monthly MAE ($/MWh) |
|---|---:|
| Calendar Ridge | 5.42 |
| Ridge + planned California solar additions | 5.65 |
| Seasonal baseline | 6.03 |
| Ridge + EIA demand and gas outlook | 8.85 |
| Ridge + EIA outlook and planned solar additions | 11.99 |

Calendar Ridge performed best in both windows. Planned additions raised MAE by $0.23/MWh relative to calendar Ridge and by $3.13/MWh when added to the EIA demand and gas model. The windows overlap, and a planned project can be delayed or canceled. Treat the scores as retrospective evidence for model selection with this sample.

#### Planned solar additions

Use Table 6.5 from 36 dated *Electric Power Monthly* back issues. Each issue contains the proposed generator list published from Forms EIA-860 and EIA-860M. The test uses the California rows classified as photovoltaic (`SUN`, `PV`) and sums **nameplate MW** scheduled from the forecast issue month through the month before delivery. For the June 2025 forecast, the May issue listed 17.5 MW scheduled in June. That is the feature value for the July 2025 capture-price forecast. It measures proposed capacity across California, which is a broader area than the CAISO system in the price benchmark. [EIA archive](https://www.eia.gov/electricity/monthly/backissues.php) · [Example Table 6.5](https://www.eia.gov/electricity/monthly/current_month/january2025.pdf#page=164)

Select the newest dated issue available before each forecast. The availability bound is the latest of the named issue’s month-end, the archive’s HTTP modification date, and the table’s file date inside the archive. That rule excludes the November 2024 archive from a December 1 forecast because the ZIP is dated December 2. It uses publisher-supplied date evidence and can miss an earlier release of the same table. The cache retains the unmodified table from each ZIP and records the checksums and date evidence for both files.

### Reproduce the comparison

Run from the repository root after the weather backtest outputs are available. The first run downloads the CAISO and EIA releases. The offline run replays the cached editions. Both write the paired prediction CSVs and `summary.json` under `data/processed/f3_market_context/`. The JSON includes input sources and checksums, monthly and negative-price-day scores, and paired error intervals.

```sh
.venv/bin/python scripts/run_market_context.py
.venv/bin/python scripts/run_market_context.py --offline
```

Use `--planned-additions` to run the version with planned solar. It writes to `data/processed/f3_planned_additions/` and includes the issue and available date of the planned table in the monthly predictions. The first run downloads the archived Table 6.5 inputs. Add `--offline` to use the local copies.

```sh
.venv/bin/python scripts/run_market_context.py --planned-additions --offline
```

## F4 · Forecast ranges and storage decisions

### Next-day capture-price ranges

Replay the saved, chronological weather XGBoost and recent-plus-weekly forecasts for October–November 2026. For each model, use the same dates for the fixed and rolling ranges. The half-width is an upper quantile of earlier absolute forecast errors. For a nominal level `p` and `n` eligible errors, take the sorted error at rank `ceil((n + 1) × p)`. Add and subtract that error from the signed point forecast. The fixed range freezes its error sample before the first evaluation issue. The rolling range uses the latest 90 available forecast errors at each issue, including earlier evaluation errors once their delivery dates are at least three days old. The observed rate is a check on this sample. Dependent errors and changing market conditions limit what it says about future coverage. [Time-series conformal forecasting](https://arxiv.org/abs/2202.07282)

| Range | Nominal | Observed coverage | Mean full width ($/MWh) |
|---|---:|---:|---:|
| Weather XGBoost, fixed | 80% | 40/60 (67%) | 20.50 |
| Weather XGBoost, rolling | 80% | 46/60 (77%) | 25.16 |
| Weather XGBoost, fixed | 90% | 50/60 (83%) | 28.96 |
| Weather XGBoost, rolling | 90% | 54/60 (90%) | 35.40 |
| Recent + weekly, rolling | 90% | 57/60 (95%) | 58.02 |

Rolling recalibration widened the weather range and captured four more observations at the 90% level. It also had a better 90% interval score than the rolling simple baseline, 44.84 versus 60.90. The interval score rewards narrow ranges and penalizes a miss in proportion to its distance from the band. Below-range and above-range misses and monthly results are in `summary.json`. [Interval scoring rule](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf#page=13)

### Solar-only battery replay

Add 28 recent, complete hourly error paths from the saved hourly XGBoost forecast to each delivery day's predicted SP15 prices and solar exports. All donor outcomes are eligible by D−3. Each paired scenario takes both 24-hour error paths from the same donor date. The independent comparison uses every combination of those same price and solar trajectories, preserving the separate distributions and each trajectory's hourly structure. The replay scores the 60 complete 24-hour Pacific delivery days. November 1 had a 25-hour clock day and incomplete solar observations. Signed prices stay in the replay. [Related work on preserving hourly dependence](https://arxiv.org/abs/2204.10154)

The example uses a 20 MW / 80 MWh battery, 85% round-trip efficiency, one daily cycle and $5/MWh of discharged-energy wear. Scale the regional solar profile to a stylized 100 MW plant, with a 25 MW sensitivity for tighter solar availability. The scale uses the 99th percentile of positive hourly solar exports available before evaluation, and each hour's generation is clipped to the chosen plant limit. The optimizer chooses from six-hour charge windows starting at 07:00, 09:00 or 11:00 and four-hour discharge windows starting at 14:00, 16:00, 18:00 or 20:00 Pacific. It allows nonoverlapping windows and an idle option. Each day starts and ends empty.

Choose windows before delivery based on expected incremental energy margin. During replay the battery can charge only from that hour's available solar and can discharge only energy in storage. Score against the observed prices without changing the windows. The margin below is the value above solar-only exports after modeled wear. The hindsight row uses realized prices and solar to pick from the same windows and serves as a ceiling within this policy menu. This illustrative SP15 replay omits interconnection limits shared by the solar and battery, market imbalance charges, and project costs.

| Battery policy | Margin with 100 MW solar | Margin with 25 MW solar |
|---|---:|---:|
| Point forecast | $124,646 | $124,404 |
| Independent scenarios | $127,278 | $126,647 |
| Paired scenarios | $127,278 | $126,526 |
| Hindsight windows | $131,713 | $130,513 |

The paired and independent policies picked identical windows in the 100 MW case, where the battery reached full charge on all 60 days. In the 25 MW sensitivity, both reached full charge on 50 days. Keeping price and solar paired changed the windows on two days and lowered total margin by $120 versus independent scenarios. Scenario averaging improved modeled margin versus the point policy in both cases. The replay gives little evidence of extra value from pairing for these two configurations. It uses the same October–November outcomes already inspected in the weather study.

### View and reproduce F4

Run the study from the repository root with the validated M3 weather outputs in `data/processed/m3_weather_v1/`. The command uses those cached files and writes to `data/processed/f4_uncertainty/`.

```sh
.venv/bin/python scripts/run_forecast_uncertainty.py
```

Open `forecast_uncertainty.png` for the price bands and cumulative battery margin. Inspect `capture_intervals.csv` to see which days missed the range. `storage_daily.csv` shows the chosen windows for both plant sizes. `storage_hourly.csv` shows available solar, battery charge and discharge, stored MWh, and realized settlement for each hour. `summary.json` records the coverage, scores, and skipped dates.

## F5 · Multi-horizon neural forecast

F5 compares a compact temporal convolutional network with the saved simple forecast, saved daily weather XGBoost, and an hourly XGBoost control fit on exactly the same hours and inputs as the network. The network predicts the hourly SP15 price and solar exports jointly, with an auxiliary loss for daily solar capture price. Convolutions use neighboring hours of the weather forecast issued for the whole delivery day. Both hourly models use only issued weather, known calendar features and delayed market observations from the existing hourly study. [Weather input protocol](M3_WEATHER_PROTOCOL.md) · [Temporal convolution study](https://arxiv.org/abs/1803.01271)

Use the saved weekly refit cutoffs, the same D−3 label delay and up to 730 days of training history starting in 2025. The chronological comparison covers January–November 2026, with October–November reported separately. These dates were already inspected in earlier phases. This is a retrospective model comparison. Use the January–November MAE against daily weather XGBoost as the primary test. Look for at least a 5% reduction with a positive lower bound on the paired seven-day bootstrap interval and lower MAE in both October and November before considering a fresh prospective comparison.

Use a CPU-only model with 16 channels and three residual convolution layers with kernel size 3 and dilation 1, 2, and 4. Fix the seed at 2025 and fit for 25 epochs with AdamW, learning rate 0.002, weight decay 0.01 and 32 delivery days per batch. Fit imputation and scaling within each weekly training window. Average the hourly Huber losses after scaling the targets and add a daily capture-price Huber term with weight 0.5. Pack the issued features on the exact 23-, 24- or 25-hour UTC delivery grid, mask the unused positions, and retain both fall-back hours. Constrain solar predictions to nonnegative exports with zero output for known nighttime intervals. Prices remain signed. Calculate daily capture from the predicted hourly price and predicted solar MWh.

The source pipeline multiplies five-minute CAISO solar generation in MW by 5/60 hours to get MWh, then sums exported MWh into the matching UTC hour. Weight signed hourly SP15 day-ahead prices by those exports to obtain an illustrative regional benchmark in $/MWh. The data represent CAISO-wide solar exports and a hub price. The existing weather archive checks when HRRR runs were available. The replay uses D−3 as an assumed outcome availability lag for price and generation because original release and revision histories are incomplete.

### Results

Mean absolute error is the average dollar-per-MWh miss per day. Lower is better.

| Forecast | Jan–Nov 2026 · 333 days | Oct–Nov 2026 · 60 days |
|---|---:|---:|
| Recent + weekly blend | $9.70 | $10.86 |
| Daily weather XGBoost | $6.81 | $8.54 |
| Hourly weather XGBoost | $8.03 | $9.91 |
| Temporal CNN | $6.60 | $8.32 |

The CNN reduced daily capture error by $0.21/MWh (3.1%) versus daily weather XGBoost over January–November. The paired 95% bootstrap interval for that reduction was −$0.50 to +$0.92/MWh. It had lower error in six of eleven months, including November ($8.01 versus $9.94), and higher error in October ($8.62 versus $7.24). It missed all three criteria for advancing. Daily weather XGBoost remains the selected model.

The CNN improved on the hourly XGBoost control by $1.43/MWh for daily capture over January–November. The paired 95% interval was +$0.69 to +$2.19/MWh. Across 7,991 scored hours, the CNN had lower error for hourly price ($7.30 versus $8.10/MWh) and regional hourly solar exports (803 versus 814 MWh). The models shared inputs and training observations. The CNN used neighboring hours and an extra daily capture objective, so this compares the two forecasting approaches as a whole. October–November solar export errors were higher for the CNN (840 versus 755 MWh).

On the 123 days with at least one negative SP15 price, the CNN's daily capture error was $5.00/MWh versus $5.84 for daily weather XGBoost. For a developer screening days for closer review, flagging a forecast capture price below $0/MWh identified 60 of 91 negative-capture days with the CNN and 59 with daily weather XGBoost. The CNN produced five false alerts versus four. All four models missed both negative-capture days in October–November. Storage dispatch and project valuation were outside this replay.

There were 49 weekly refits, with 360–690 complete training days each. All four models returned 334 daily forecasts. November 1 was excluded from scoring because the solar observations were incomplete, and the two hourly models still forecast all 25 delivery hours. The replay reused dates already examined in earlier phases. Prospective results with fresh delivery dates would be needed to establish a dependable gain.

### View and reproduce F5

From the repository root, use the validated M3 weather outputs in `data/processed/m3_weather_v1/`. PyTorch is an optional dependency for this offline study. The runner uses one CPU thread for PyTorch, and the data and UI dependencies are already in the project environment.

```sh
.venv/bin/python -m pip install torch==2.15.0
.venv/bin/python scripts/run_neural_forecast.py
```

Open `data/processed/f5_neural/forecast_errors.png` for the two period comparisons. `daily_predictions.csv` contains the forecast, actual and cutoff for every model and date. `hourly_predictions.csv` contains the two models' SP15 price ($/MWh) and exported solar energy (MWh) for every delivery hour. `summary.json` contains monthly and negative-price scores, alert results, and bootstrap intervals. Use `--output PATH` to write a separate replay.

### F5 model comparison extension

Compare the original four forecasts with a bidirectional GRU, an attention-based Transformer encoder and a fixed equal blend of the temporal CNN and daily weather XGBoost. The GRU uses eight hidden units in each direction. The Transformer uses 16 channels, two attention heads and a 32-unit feedforward layer. Calendar and clock features identify hours. Both models mask nonexistent delivery hours and use the same training dates, loss, seed, inputs and fixed 25 epochs as the CNN. No weights are estimated for the blend. Rank by daily capture MAE on the common January–November dates and show October–November, monthly and negative-hour results. Use the original advancement criteria against daily weather XGBoost for each candidate. Individual bootstrap intervals describe a retrospective comparison across several candidates. A model that passes earns prospective testing on fresh dates. [GRU paper](https://arxiv.org/abs/1406.1078) · [Transformer paper](https://arxiv.org/abs/1706.03762) · [Day-ahead forecasting benchmark](https://arxiv.org/abs/2008.08004)

Run the models first. Publish the scorecard and matched daily and hourly predictions for the dashboard. Show the live recommendation and best offline score separately, allow any tested model in its applicable chart, and include an hourly example with observed curves. Use the same scorecard for the advisory tool and deck so model names, dates and selection reasons agree.

```mermaid
flowchart LR
    A["Issued weather, calendar and lagged observations"] --> B["Temporal CNN, bidirectional GRU or Transformer"]
    B --> C["Price and solar exports for each delivery hour"]
    C --> D["Weight hourly prices by predicted export MWh"]
    A --> E["Daily weather XGBoost"]
    D -->|CNN estimate| F["Average the CNN and daily XGBoost capture estimates"]
    E --> F
```

| F5 rank | Model | Jan–Nov MAE · 333 days | Oct–Nov MAE · 60 days |
|---:|---|---:|---:|
| 1 | CNN + daily XGBoost | $6.36 | $8.12 |
| 2 | Temporal CNN | $6.60 | $8.32 |
| 3 | Bidirectional GRU | $6.78 | $8.98 |
| 4 | Daily weather XGBoost | $6.81 | $8.54 |
| 5 | Hourly Transformer | $6.85 | $8.72 |
| 6 | Hourly weather XGBoost | $8.03 | $9.91 |
| 7 | Recent + weekly blend | $9.70 | $10.86 |

Daily capture MAE is in $/MWh. The fixed blend reduced the full-period MAE by 6.6% versus daily weather XGBoost. Its paired 95% improvement interval was +$0.06 to +$0.83/MWh. It had higher error in October ($7.41 versus $7.24/MWh) and lower error in November ($8.88 versus $9.94/MWh). The blend cleared the average-error and interval criteria, and missed the requirement to win in both months. All other candidates missed at least one criterion. Daily weather XGBoost remains the live default. The blend leads the retrospective comparison and is the strongest candidate to revisit on fresh dates.

Across the 123 days with at least one negative SP15 hour, the GRU had the lowest capture-price error at $4.95/MWh. The blend had $5.13/MWh error and flagged 61 of the 91 days with negative daily capture, with one false alert. The live default caught 59 with four false alerts. The GRU caught 68 with 11 false alerts. These are different trade-offs for screening. All seven models missed both negative-capture days in October–November.

Open **Forecast results → Solar → Advanced models (F5)** for the ranking, forecast lines and hourly detail. For example, on June 1 the CNN predicted −$1.51/MWh and daily XGBoost predicted $8.08/MWh. The blend put the estimate at $3.28/MWh and the observed capture price was $2.02/MWh. Compare hourly price and export curves to see why the CNN estimate aims at a different value from a daily model. The blend averages the two daily estimates, so it has no hourly curve of its own.

The [comparison chart](../reports/f5/forecast_errors.png) and [scorecard](../reports/f5/summary.json) are bundled with the report predictions. Refit the experiment from the project root with the original validated weather artifacts and optional PyTorch install. The dashboard and advisory tool can read the bundled results without refitting.

```sh
.venv/bin/python scripts/run_neural_forecast.py --extended --output reports/f5
.venv/bin/python -m advisory.tools.forecast_brief --date 2026-06-01
```

### Watch the models learn

Open **Forecast results → Solar → Advanced models (F5) → Show training replay**. One CNN epoch is one pass through the component model's training data. Each XGBoost round adds a tree to the forecast. The sliders select saved checkpoints from the first October weekly refit, with 635 training days through September 28 and seven replay days from October 1–7, 2026. The two models use their original eligible data and issued inputs. Each chart shows daily capture-price MAE in $/MWh. The blend gives each daily forecast a fixed 50% weight. [XGBoost staged predictions](https://xgboost.readthedocs.io/en/stable/prediction.html#staged-prediction)

For that week, the CNN's replay error went from $19.67/MWh after one epoch to $5.35/MWh after 25. XGBoost went from $25.06/MWh with one tree to $6.56/MWh with 200. The final blend averaged $5.23/MWh on the same seven days. Look at both curves as you move the sliders. Training error measures fit to days the model has seen, while the replay curve measures forecasts for later days. This week illustrates the learning process. The 333-day comparison remains the basis for the F5 ranking.

The dashboard reads the bundled checkpoints, so the sliders respond without retraining. To reproduce them with the validated weather archive and optional PyTorch dependency, run `.venv/bin/python scripts/build_f5_learning.py`. The builder verifies both final forecasts and their blend against the archived F5 predictions.

### Run the models in Predict

In **Try a model → Predict → Tomorrow → Solar**, run the experimental CNN/daily XGBoost blend alongside the weather XGBoost reference and simple benchmark. Choose the number of calendar days used for training. The models use eligible NOAA weather published by 08:00 Pacific and market observations through D−3. The forecast runner stores the fitted input snapshots and the CNN’s hourly price and exported MWh. The equal-weight blend combines two daily estimates. If issued weather is unavailable, the result identifies the past-values XGBoost fallback. If only the hourly CNN is unavailable, the result identifies the weather XGBoost estimate. Use **Compare forecasts** to fit and score the same choices over a user-selected historical split within the issued hourly archive.

The wind replay fits wind exports directly. It preserves signed SP15 prices and overnight wind generation. It uses past prices, wind exports and calendar features. In the January–November 2026 replay, Ridge had the lowest wind MAE at $7.72/MWh across 332 scored dates. The wind CNN/XGBoost blend scored $8.37/MWh and the simple benchmark scored $8.65/MWh. Ridge’s paired improvement interval versus the simple benchmark crossed zero. **Predict → Wind** and the wind advisory command preselect Ridge. The wind CNN and blend remain available to run and compare. [Wind replay scores](../reports/f5_wind/summary.json)

**Battery scenarios** can choose saved hourly SP15 forecasts for historical dispatch. It orders the models by hourly SP15 error and settles the schedule against observed prices. **Predict next year** ranks its monthly models on its own available backtest. **Forecast project years** uses project-year scenarios and long-run models, since a next-day capture forecast addresses a different target.

```sh
.venv/bin/python -m pip install torch==2.15.0
.venv/bin/python -m advisory.tools.forecast_brief --live
.venv/bin/python -m advisory.tools.forecast_brief --technology wind --live
```
