# Phase 2 solar valuation case

How much would a hypothetical 100 MW AC solar project earn from energy sales in southern California, and how much would a fixed-price contract change its exposure? This first pass values 25 years of operations, beginning in 2030, in constant 2025 US dollars.

## Where long-term prices come from

Phase 1 estimates tomorrow’s capture price from prior observations and available forecast inputs. Over one operating year, seasonal production and prices matter. Over a decade or more, solar and storage buildout, demand, fuel prices, transmission, and policy can change both hourly prices and the share of solar output sold in low-price hours. California’s SB 100 modeling uses alternate capacity expansion and production-cost scenarios to examine these changes. [California Energy Commission modeling approach](https://www.energy.ca.gov/sb100)

This case supplies a capture-price path for each scenario. It moves linearly from operating year 1 through year 10 and holds the year-10 price through year 25. The model also accepts a different price for every year. A diligence case would use a dated forward curve or hourly market scenarios where available, then weight prices at the project’s settlement location by the project’s hourly exported MWh. Phase 1’s historical benchmark pairs CAISO-wide exports with SP15 day-ahead prices, so it provides context for stress tests.

| Merchant scenario | Year 1 | Year 10 onward | Interpretation |
|---|---:|---:|---|
| Downside | $14.01/MWh | $8/MWh | Start at observed June 2025 SP15 solar capture and stress a further discount. |
| Base | $20/MWh | $18/MWh | Illustrate somewhat lower realized value as more production competes in the same hours. |
| Upside | $27/MWh | $34/MWh | Test higher value if demand, storage or transmission changes improve prices during export hours. |

These paths are illustrative assumptions with no assigned probabilities. Only the downside's starting anchor is a directly observed capture price. [Phase 1 historical anchors](M4_DELIVERABLES.md)

## Project assumptions

| Input | Example value | Basis |
|---|---:|---|
| Project and timing | 100 MW AC, first full year 2030, 25 operating years | Hypothetical standalone tracked PV project in southern California. The model uses a standardized 8,760 hours per year. |
| First-year pre-curtailment capacity factor | 27% | Illustrative, before modeled grid curtailment. The 2025 Annual Technology Baseline reports a 25% historical median for US utility-scale tracking projects and modeled first-year resource classes of 21.1%–33.5%. Those are different measurement bases, useful as context rather than site-level estimates. |
| Curtailment | 3% of generated MWh per year | Illustrative, applied once to generation before both revenue streams. Site-level basis and curtailment can vary together. |
| Degradation | 0.7% per year | 2025 Annual Technology Baseline assumption, applied from year 2. |
| Installed capital cost | $1,920/kW AC, or $192 million | Rounded CAISO capacity-weighted benchmark for projects reaching operation in 2025. Berkeley Lab reports a $1,690/kW AC national capacity-weighted mean. The project has no contractor or interconnection quote. |
| Fixed operating cost | $25/kW AC/year, or $2.5 million annually | Rounded teaching input near the 2025 Annual Technology Baseline estimate of $24.66/kW AC/year for 2024. |
| Offtake | Merchant, 70% PPA, or 100% PPA | Illustrative pay-as-produced PPA for 15 years at $40/MWh real. For context, Berkeley Lab’s national sample of 2025 projects put the middle half of levelized PPA prices at $27–$47/MWh. A regional quote, different contract terms or an escalation clause can change realized economics. |
| Real project discount rate | 8% | Illustrative hurdle for pre-tax, unlevered cash flows. |
| Debt | 50% of installed cost, 5% real interest, 15 years | Illustrative financing test. The loan is drawn at commercial operation and has level annual payments, with the final payment clearing the balance. |
| Equity discount rate | 10% real | Illustrative hurdle for after-tax equity cash flows. |
| Cash tax and depreciation | 25% rate and 25 years of straight-line depreciation | Illustrative simplification. Cash tax applies to positive operating cash flow after modeled depreciation and interest. A loss produces no refund or carryforward. The model assumes the full installed cost is depreciable. |

Sources for the benchmarks are the [2025 Annual Technology Baseline for utility-scale PV](https://atb.nlr.gov/electricity/2025/utility-scale_pv) and [Berkeley Lab’s 2026 Utility-Scale Solar data update](https://eta-publications.lbl.gov/sites/default/files/2026-10/utility_scale_solar_2026_edition_slides.pdf).

The project model includes energy sales, upfront installed cost, and fixed operating cost. It assumes all installed cost is paid at commercial operation and operating cash arrives at each year's end. The PPA pays on delivered energy at a constant real price. After year 15, all contracted output becomes merchant. Merchant prices can be signed.

The equity model subtracts cash taxes and scheduled loan payments from operating cash. Negative equity cash flow means the year needs an additional equity contribution under the assumed loan. The model has no credit sizing, reserve, default, or refinancing mechanism. The debt and tax inputs are teaching assumptions. The core solar model excludes tax credits, accelerated depreciation, construction draw timing, terminal and retirement cash flows, capacity and REC revenues, and specific nodal or real-time settlements. The investment screen adds an optional annual storage sensitivity.

## Reading the metrics

| Metric | Interpretation |
|---|---|
| Project NPV and IRR | Use $192M of upfront installed cost and operating cash before debt and taxes. NPV applies the 8% real project hurdle. |
| Equity NPV and IRR | Use $96M of upfront equity and cash after tax and debt service. NPV applies the 10% real equity hurdle. |
| Payback | First year cumulative undiscounted cash recovers the initial investment. Fractional years interpolate within the crossing year. |
| DSCR | Cash available after modeled taxes divided by scheduled interest plus principal. Below 1.00× means the project needs another source of cash to make that year's payment. DSCR applies only while payments are due. [SAM debt service reference](https://sam.nrel.gov/images/web_page_files/sam-help-2025-4-16.pdf#page=1144) |

An IRR is displayed for a cash-flow sequence with a single change from outflows to inflows. Multiple sign changes can make IRR ambiguous. A negative IRR can coexist with no payback.

## Run in Streamlit

Run `python scripts/run_dashboard.py` from the project root and open **Project valuation**.

1. **Start investment case**. Name the case, choose the merchant price path and contract, and decide whether to model a battery. The default is standalone 100 MW AC solar with 70% coverage under a 15-year fixed-price PPA. For a market or forecast handoff, choose **Screen this investment** after sending the price path to valuation.
2. **Review assumptions**. Enter project size, operating dates, installed cost, any incremental grid upgrades, and the contract. Open the relevant sections to edit energy, financing, or risk assumptions. Click **Run investment case** to calculate one submitted case.
3. **Review results**. **Cash flow** compares year one, the first decade and the project life. **Risks** ranks the one-way changes and shows installed cost and price together. **Storage** reconciles the incremental cash flows and compares project NPV with the same solar case on its own. **Decision and exports** provides the decision rule, diligence items, decision memo, exact input and result snapshot, and CSVs.

**Quick contract and price comparisons** provides two shortcuts.

- **Compare contracts** holds the project and merchant price path fixed while comparing merchant, partial PPA, and full PPA. Choose a preset or **Custom** to enter signed capture prices in years 1 and 10.
- **Stress-test a contract** holds the contract fixed while comparing three market price paths against lower, entered, and higher installed costs. The cost change defaults to ±20%. Read across a row to isolate the market assumption. Read down a column to isolate installed cost.
- **Review assumptions** exposes project size, installed cost, and relevant contract inputs first. Expand **Energy, operating costs and financing** for operating-life, generation, tax, and financing inputs. Press **Run valuation** to apply the edits.
- **Inspect a case** to see annual cash flow, project payback or debt coverage. For the default base-price partial PPA, the project has about 0.48× minimum debt coverage, meaning 48 cents of available cash for each dollar due in the weakest loan year. **Return metrics and downloads** includes IRR, payback, and CSVs for assumptions, case summaries, and annual cash flows. Select **Edit assumptions** to return to the submitted inputs.

### Stress tests and decision

The default risk screen stays tied to the entered base case and contract. It changes installed PV cost by ±20%, the merchant path by ±$5/MWh, incremental interconnection cost by +$10M, the first operating date by +2 years, and gross solar output by −10%. Changes to merchant prices use signed additive dollars per MWh. The PPA price and covered share stay fixed during each stress. The project NPV matrix varies installed PV cost and merchant price independently. Its interaction is the combined effect minus the sum of the two standalone effects. The unlevered model produces a zero interaction because operating cash is independent of upfront PV cost.

Incremental interconnection upgrades are added to upfront investment, along with the modeled debt and depreciation basis. Enter only costs above the installed PV assumption. The delay stress assumes the capital has already been committed at the original date and defers operating cash one period per year of delay. It recalculates delivery years and uses the delayed calendar prices when a grid or ML path was imported. Operating-year examples retain their relative price path. The delay is a project-level timing stress and supplies no delayed loan schedule. These stresses are illustrative. Berkeley Lab reports that completed CAISO solar projects studied since 2018 often took over four years between an interconnection agreement and commercial operation. That timeline describes a different quantity from the two-year delay tested here. [Berkeley Lab interconnection evidence](https://emp.lbl.gov/sites/default/files/2025-12/Queued%20Up%202025%20Edition%20-%2012.15.2025.pdf#page=44)

| Modeled result | Rule |
|---|---|
| Defer | Base project or equity NPV falls below zero. |
| Revise | Base project and equity NPV clear zero, and either base minimum DSCR falls below its hurdle or combined downside project NPV falls below zero. |
| Invest | Base project and equity NPV clear zero, debt coverage clears the entered hurdle when debt is used, and combined downside project NPV clears zero. Advance the illustrative case to diligence. |

For the 70% PPA case, a 20% increase in PV cost reduces project NPV by $38.40M. A $10M interconnection overrun reduces it by $10M. The base project NPV is −$147.43M and combined downside NPV is −$212.12M. The recommendation follows from the submitted assumptions. Diligence needs a nodal settlement curve and yield study, EPC and upgrade quotes, interconnection milestones, and executed offtake and financing terms.

### Storage sensitivity

The example adds a 20 MW, four-hour battery with 15 years of operation and 85% round-trip efficiency. The 2025 Annual Technology Baseline uses a four-hour system, a 15-year battery life with modeled augmentation, and 85% efficiency. The teaching case uses $250/kWh installed, $10/kW-year fixed O&M, 250 equivalent annual charge cycles, up to 25% of merchant solar allocated to charging, and discharge prices $45/MWh above the merchant capture price. Those inputs are editable teaching values. The ATB includes augmentation in fixed O&M and the example has no modeled replacement or augmentation. [2025 battery ATB](https://atb.nlr.gov/electricity/2025/utility-scale_battery_storage)

The charge limit is the smaller of the eligible merchant MWh and battery MW × duration in hours × annual cycles. Discharged MWh equals charged MWh × efficiency. Incremental operating cash equals discharge MWh × assumed discharge price less displaced merchant sales and battery fixed O&M. Contracted solar MWh is reserved for the PPA. The same discounting, debt and tax rules apply to the combined case. Separate hourly dispatch, interconnection headroom, grid charging, capacity revenue, and battery replacement require project evidence.

In the default case, the battery adds about $0.41M in year-one operating cash and costs $20M upfront. The combined project NPV is −$164.12M, or $16.70M lower than solar alone. The standalone historical dispatch view can help explain why spreads matter. It uses a different time horizon and cannot be annualized as the investment case's battery cash flow.

### Connect a historical capture price to payback

In **Explore the market**, use **Use capture price in valuation** when Solar and SP15 have complete observed coverage. It copies the selected window's export-weighted price, rounded to cents, into the custom year-one merchant input. The source dates use Pacific time. The source price is applied at face value as a scenario assumption in real 2025 dollars. Year 10 remains a separate assumption. The assumptions CSV records the historical period when the imported price is used.

In **Project valuation**, choose **Payback** after running the case. The first-year table multiplies the project's exported merchant MWh by its capture price and any contracted MWh by the PPA price. The project's size, capacity factor, degradation and curtailment determine its energy. In the June 2025 handoff example, 229,424.4 projected merchant MWh × $14.01/MWh yields about $3.21M in year-one sales. Subtract $2.50M of operating cost to get about $0.71M in year-one operating cash.

The chart subtracts installed cost at year zero and adds each year's operating cash. A crossing of zero is simple project payback, measured before debt, taxes and discounting. Equity payback, which includes modeled debt and taxes, appears under **Return metrics and downloads**.

Open **What would make this case pay back?** to see two thresholds. The maximum installed cost is the highest cumulative operating cash reached over the operating life. The minimum price is the smallest constant real price that brings cumulative cash to zero by any operating year. For a merchant case it applies to all exports. For a PPA case it changes only the contract price and uses the entered term and contract share. Each threshold varies one assumption at a time.

For the default 100 MW, 25-year project using Mid-case Ridge, merchant payback takes a flat price of $48.22/MWh at the entered $1,920/kW AC cost, or an installed cost of at most $505.23/kW AC along the modeled price path. With the default 15-year, 70% PPA, the corresponding thresholds are $83.30/MWh for the PPA price or $926.65/kW AC for installed cost. Setting installed cost to $900/kW AC while keeping that $40/MWh PPA gives 23.3-year project payback and project NPV of −$42.49M at the default 8% real discount rate. The app rounds maximum costs down and minimum prices up to cents for entry.

### Predict next year

Open **Try a model → Predict → Predict next year** and run the forecast. It estimates each month of the next Pacific calendar year. The capture target is the energy-weighted SP15 day-ahead price over matched hours, with at least 99% observed coverage and positive solar exports. It retains negative prices and omits unmatched hours. Ridge uses two calendar harmonics and a regularized time trend with fixed alpha 4. XGBoost uses the same inputs with 48 trees, depth 2, learning rate 0.05, minimum child weight 2, and L2 penalty 5. These settings were fixed before scoring. The seasonal baseline uses the historical median for each calendar month, with an overall median fallback.

Each fit uses eligible months strictly before issuance. The backtest uses January, April, July, and October target starts with the same lead time as the prospective forecast, at least 18 prior targets, and an elapsed 12-month test period with at least nine scored observations. Historical publication and revision vintages remain assumed. The December 3, 2026 run used 37 eligible months. The two overlapping test windows yielded 24 scored predictions across 15 distinct months. Mean absolute errors were $5.43/MWh for Ridge, $6.57/MWh for XGBoost, and $6.03/MWh for the seasonal baseline. Ridge scored lowest in both windows. The short, overlapping history makes the ranking preliminary.

The annual forecast weights each month by historical mean exports per matched hour for that calendar month, scaled to the hours in the forecast month. The December 3 run produced January–December 2027 estimates of $16.40/MWh for Ridge, $14.74/MWh for XGBoost, and $14.45/MWh for the seasonal baseline. **Use annual price in valuation** sends the selected annual estimate, rounded to cents, into the first operating year. The number is used at face value in the real-2025-dollar valuation. The year-ten assumption remains independently editable.

### Forecast project years

Open **Try a model → Predict → Forecast project years**. The Cambium 2024 paths use hourly CAISO-region end-use marginal energy costs weighted by utility-scale solar generation for each modeled year. Prices and MWh are paired by modeled hour. The model uses 8,760 hours per year, with leap-day labels removed when the viewer returns 8,784 timestamps for 8,760 modeled values. Values are scaled from 2023 to 2025 dollars using annual average CPI-U (304.702 and 321.943). These regional proxies include modeled distribution losses and Cambium's zero price floor. [Cambium methods](https://docs.nlr.gov/docs/fy25osti/93005.pdf) · [BLS annual CPI-U](https://www.bls.gov/regions/northeast/data/consumerpriceindex_us_table.htm)

Select Mid-case, Low renewable energy cost, or High demand growth. Modeled points are 2025, 2030, 2035, 2040, 2045 and 2050. The app interpolates between modeled years and holds the 2050 value after the source horizon. For example, Mid-case is $23.91/MWh in 2030 and $14.12/MWh in 2050. **Illustrative prices** keeps the editable year-one and year-ten paths. [Official Scenario Viewer](https://scenarioviewer.nlr.gov/?project=5c7bef16-7e38-4094-92ce-8b03dfa93380) · [Scenario inputs](../reports/cambium_solar_capture.csv)

Select **Use price path in valuation**, review inputs, and run. **Payback → Annual capture prices and revenue** shows each year's price, merchant MWh, sales and cumulative project cash. The same price path drives valuation for the selected project dates. Project energy uses the asset assumptions, separate from the regional hourly generation weights used to calculate the price.

Rebuild the scenario inputs with `python scripts/build_project_scenarios.py`. Use `--offline` to verify and replay the 54 saved raw inputs in `data/raw/external/cambium_2024/`. The inputs include hourly energy cost, utility PV generation, and regional busbar load. The app reads the checksummed annual and monthly tables locally.

### Run long-run ML

Open **Forecast project years → Long-run ML → Run long-run ML**. Ridge and XGBoost both fit 14 annual CAISO observations from 2012 through 2025. Their target is Berkeley Lab's real-time nodal solar energy value in real 2025 dollars, adjusted to an approximate delivered-MWh basis with the regional delivered-to-potential utility PV ratio from the same workbook. The historical predictor is delivered utility PV divided by regional load including behind-the-meter generation. Ridge fits a standardized log transform of that share with fixed alpha 1. XGBoost uses the share directly and fits 48 trees with a maximum depth of 2, a learning rate of 0.05, a minimum child weight of 2, and an L2 penalty of 5. [Berkeley Lab Utility-Scale Solar methods](https://eta-publications.lbl.gov/sites/default/files/2026-10/utility_scale_solar_2026_edition_slides.pdf#page=56) · [Extracted training inputs](../reports/long_run_ml_history.csv)

Each project-year prediction uses the selected Cambium scenario's utility PV generation divided by regional busbar load. Busbar load also includes storage charging and transmission losses, so this is an approximate match to the historical predictor. The app interpolates solar share between Cambium model years, applies both models through 2050, and holds each 2050 price afterward. The models learn one historical relationship and omit separate fuel-price, storage or congestion effects. The historical share range is about 0.3%–21.0%. In the Mid-case it reaches 32.2% in 2050. Ridge extends its fitted curve beyond that range. XGBoost holds a flat response past its highest tree split. [Cambium load definition](https://docs.nlr.gov/docs/fy25osti/93005.pdf#page=41)

| Lead | Scored years | Ridge MAE | XGBoost MAE | Last annual price MAE |
|---|---:|---:|---:|---:|
| 1 year | 7 | $10.81/MWh | $12.72/MWh | $11.87/MWh |
| 3 years | 5 | $13.23/MWh | $14.67/MWh | $17.84/MWh |
| 5 years | 3 | $10.22/MWh | $15.20/MWh | $11.55/MWh |

Each retrospective fit uses at least seven prior years. The solar-share predictor for each held-out year uses the latest observed share plus the mean of the preceding three annual changes times the horizon. This proxy evaluates performance with information from the earlier years of the reconstructed dataset. It does not recover historical publication vintages or reproduce archived Cambium inputs. The small, overlapping evaluation offers limited evidence for project-lifetime predictions.

In the Mid-case, Ridge projects $22.95/MWh in 2030 and $21.06/MWh in 2050. XGBoost projects $22.49/MWh in both years. The chart also shows Cambium's direct cost-based proxy ($23.91 and $14.12/MWh). Choose **Model for valuation**, then **Use price path in valuation** to send its annual price path to Payback. **Backtest and model assumptions** shows model errors, solar-share inputs, and extrapolation flags. Rebuild the 14 training rows from the cached source workbook with `python scripts/build_long_run_ml_history.py`.

Under **Price interval**, select **Monthly** and choose one chart year or all project years. The table and CSV show all months of the operating life and the share of each year's solar MWh in each month. The seasonal shape comes from the paired Cambium hourly values. First group hourly solar MWh and MWh × price by modeled calendar month. The source uses 8,760 modeled hours without leap day or daylight-saving adjustments. Then interpolate monthly MWh and monthly price-weighted dollars between solve years and hold the 2050 profile thereafter. For each price path, add the difference between its annual price and the solar-weighted Cambium seasonal average to every month. The result is a monthly scenario allocation with the same annual solar-weighted price, including signed monthly values. Monthly seasonality is supplied by Cambium and has no independent ML backtest. [Cambium time convention](https://docs.nlr.gov/docs/fy25osti/93005.pdf#page=29) · [Monthly source totals](../reports/cambium_solar_monthly.csv)

The dashboard and command line share the same example assumptions and cash-flow functions. Prices and costs use real 2025 dollars. The market presets are illustrative long-run paths. This view runs without the historical market cache.

## Run and check the result

```sh
python scripts/run_solar_valuation.py --annual-csv /tmp/solar-valuation.csv
python -m pytest -q tests/test_solar_valuation.py
```

The terminal compares nine combinations of merchant price paths and offtake. The optional CSV has 225 annual rows with generation, sales, operating costs, cash taxes, debt balances, and equity cash. To reconcile project NPV for one case, total the `present_value_usd` column and subtract $192M. To reconcile equity NPV, discount `equity_cash_flow_usd` at 10% from the end of each year back to commercial operation, then subtract $96M.

Try checking year one by hand. Multiply 100 MW by 8,760 hours and 27%, then reduce it by 3% for curtailment. The result is **229,424.4 MWh**. At $20/MWh the merchant case earns **$4.59 million** in energy sales. With 70% of output at $40/MWh and 30% at $20/MWh, sales rise to **$7.80 million**. Those are gross sales before the $2.5 million annual operating cost.

| Base offtake | Year-one sales | Project NPV | Equity NPV | Minimum DSCR |
|---|---:|---:|---:|---:|
| Merchant | $4.59M | −$175.31M | −$151.81M | 0.13× |
| 70% PPA | $7.80M | −$147.43M | −$127.04M | 0.48× |
| 100% PPA | $9.18M | −$135.48M | −$116.43M | 0.63× |

The 70% PPA improves project NPV by about $27.9M relative to merchant in the base case. At its lowest coverage, the project generates about 48 cents of available cash for each dollar of scheduled debt service. The next hand check is to subtract the first year's interest from its fixed loan payment to find how much principal was repaid. Then compare the last year's payment with the debt balance in the CSV. A development decision also needs realistic market and contract inputs, project costs, and the remaining sources of cash.
