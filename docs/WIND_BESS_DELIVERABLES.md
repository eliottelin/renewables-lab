# Wind forecasts and battery scenarios

| Dashboard view | What to try |
|---|---|
| **Try a model** | Choose **Predict → Tomorrow** or **Compare forecasts**, then choose **Wind**. Select XGBoost, Ridge or random forest with past values, and set the training window. |
| **Forecast results → Wind** | Compare the wind forecasts with the matched solar controls and a simple forecast. Toggle lines and download dated predictions. |
| **Explore the market → Wind** | Inspect generation and historical capture values with the existing hub and date filters. |
| **Battery scenarios** | Choose dates, MW, stored duration and efficiency. Expand **Cycling, wear and price spreads** for sensitivities. Press **Run battery scenario**, then choose a day and schedule to inspect. |

Start `.venv/bin/python scripts/run_dashboard.py` from the project root. To regenerate [the results](../reports/wind_bess/) from the checksummed local market cache:

```bash
LOKY_MAX_CPU_COUNT=1 .venv/bin/python scripts/build_wind_bess.py
LOKY_MAX_CPU_COUNT=1 .venv/bin/python -m pytest -q
```

## Wind capture and forecasting

The target is SP15 day-ahead prices weighted by positive reported **CAISO-wide wind exports**. Integrate each positive five-minute wind MW reading with MW × 5/60 hours to obtain MWh. Align those exports with SP15 hourly prices in UTC and assign Pacific delivery dates. Retain negative prices and require complete hourly coverage and positive total export to compute a daily capture price. The result is a hub-based benchmark for the CAISO wind profile.

Calendar, wind-generation, capture-price, and hub-price history use labels through three days before delivery. The Ridge and XGBoost comparison holds feature definitions and settings fixed across technologies. The wind fit substitutes wind for solar outcomes and output lags. It uses the same simple forecast, a blend of the latest eligible capture and the capture from seven days before delivery. Wind-specific issued weather and demand forecasts are candidates for a future comparison.

The fixed retrospective comparison uses weekly refits on up to 730 calendar days for both technologies over October–November 2026. One missing November 1 target was excluded from all scores. The date range was available from the previous study, so this comparison is useful as a matched retrospective exercise. It does not establish prospective accuracy.

| Average absolute miss ($/MWh), 60 common dates | Solar | Wind |
|---|---:|---:|
| Simple forecast | 10.86 | 9.55 |
| Past-values XGBoost | 10.42 | 8.98 |
| Past-values Ridge | 10.10 | 7.38 |

Wind Ridge's 22.7% lower pooled MAE is encouraging. It improved both months, with an exploratory paired seven-day block-bootstrap interval of **+$0.14 to +$4.82/MWh** for the mean error reduction. The same-family solar comparison saw a smaller gain. Keep wind Ridge alongside the simple forecast and score more issued forecasts before relying on the gain.

Generation timing matters for both technologies. The same spring 2025 SP15 prices produced **−$0.99/MWh for solar** and **$22.74/MWh for wind**, versus a **$21.55/MWh** flat benchmark. Summer wind capture was **$35.71/MWh**, versus **$23.00/MWh** for solar. Fall estimates remain incomplete because of the daylight-saving data gap. These differences describe observed generation profiles and prices. Actual plants have different siting, nodal basis, and contract exposure.

Data: [scores](../reports/wind_bess/capture_scores.csv), [monthly MAE](../reports/wind_bess/monthly_mae.csv), [paired intervals](../reports/wind_bess/capture_paired_intervals.csv), [seasonal capture](../reports/wind_bess/seasonal_capture_2025.csv), and [predictions](../reports/wind_bess/capture_predictions.csv).

## Battery energy arbitrage

The default scenario uses **20 MW** at the grid connection, **80 MWh of usable stored energy**, **85% round-trip efficiency**, and one full-equivalent cycle per day. Stored duration is capacity divided by power. The discharge-side loss reduces energy sold by a fully charged battery. Charging and discharging each use the square root of round-trip efficiency. The battery starts and ends each Pacific delivery day empty.

With grid charge and discharge in MWh, the hourly change in stored energy is:

```text
change in stored MWh = charging MWh × charge efficiency − discharged MWh ÷ discharge efficiency
gross energy margin = (discharged MWh − charged MWh) × realized $/MWh
energy margin after wear = gross energy margin − discharged MWh × assumed wear cost
```

The same power, storage, daily cycling, and wear assumptions apply to the three scenarios. The optimizer prevents simultaneous charging and discharging even when prices are negative. A full-equivalent cycle is one battery capacity of energy drawn out of storage, before discharge losses. Each interval represents one physical UTC hour, so repeated Pacific clock hours remain separate.

- **Fixed hours.** Charge between 10 a.m. and 4 p.m., and discharge between 5 p.m. and 11 p.m. Pacific. The schedule is calculated without seeing prices.
- **Predicted prices.** Blend matching Pacific hourly prices from three and seven days earlier. If one is absent, use the other. Optimize on that predicted price curve, then score the unchanged dispatch against the historical SP15 settlement proxy.
- **Perfect foresight.** Optimize on the price series used to score the day. This gives a hindsight ceiling for the same model and constraints. All three strategies use the same days with complete required prices.

Over **June 1–7, 2025**, with **$5/MWh discharged** of assumed wear:

| Strategy | Gross arbitrage | After assumed wear |
|---|---:|---:|
| Fixed hours | $14,042 | $11,460 |
| Predicted prices | $16,505 | $13,923 |
| Perfect foresight | $17,008 | $14,427 |

For the predicted-price schedule, a 0.5× within-day price spread lowered the after-wear margin to **$4,347**. Raising wear to $15/MWh lowered it to **$8,760**. The multiplier scales hourly deviations from each day's price mean. The forecast and settlement series use their own respective means, which keeps realized prices out of the planning inputs. These are seven-day cases. Storage adds gross wholesale value when the spread covers losses and wear. Project profitability also depends on capital and operating costs, market participation, availability, and revenue from services outside this standalone energy scenario. Co-located solar/wind dispatch and plant-level settlement require additional inputs.

Inspect the [hourly case](../reports/wind_bess/battery_hourly_example.csv) and [sensitivity table](../reports/wind_bess/battery_sensitivities.csv). The hourly table includes grid charge and discharge, ending stored MWh, signed purchase cost and sales, gross arbitrage, wear, and net energy margin in dollars.

Sources: [CAISO Today’s Outlook supply](https://www.caiso.com/todays-outlook/supply), [CAISO OASIS market data](https://www.caiso.com/systems-applications/portals-applications/open-access-same-time-information-system-oasis), and [EIA energy storage overview](https://www.eia.gov/energyexplained/electricity/energy-storage-for-electricity-generation.php).
