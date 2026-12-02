# PRODUCT REQUIREMENTS DOCUMENT
## Renewables Advisory Lab: Phase 1
**Product:** Renewable Energy Market Value & ML Explorer  
**Version:** 1.0 | November 2026  
**Status:** Proposed  
**Estimated effort:** 20–30 hours for the core MVP

---

### 1. Executive Summary

Develop an interactive Python application that analyzes the historical wholesale market value of utility-scale solar and wind generation, then evaluates whether machine learning can predict future market value more accurately than conventional statistical approaches.

The system will start with the California Independent System Operator (CAISO), using public electricity price, renewable generation, and demand data.

**Central research question:**

> Can machine learning improve our ability to forecast the wholesale market value of renewable generation, and how could these forecasts inform renewable energy investment decisions?

The project is both a learning experiment and a proof of concept for renewable energy advisory.

### 2. Problem Statement

Renewable energy project economics depend not only on how much electricity a project generates, but also on when and where that electricity is sold.

For example:

- Solar production often concentrates around midday, when high solar supply can reduce electricity prices.
- Wind generation follows different hourly and seasonal patterns and may capture different prices.
- Battery storage can shift electricity between periods, potentially improving revenue.

Traditional financial modeling often uses hourly forecasts or simplified assumptions about electricity prices.

**Opportunity:** Investigate whether ML can identify useful relationships between renewable output, electricity demand, seasonality, and wholesale prices that improve forecasts of generation-weighted market value.

The project will test that opportunity rather than assume ML is superior.

### 3. Objectives

**Primary objectives**

1. Understand how electricity prices and renewable generation interact.
2. Calculate historical solar and wind capture prices.
3. Develop a reproducible data pipeline using public energy market information.
4. Build and evaluate multiple forecasting models.
5. Translate quantitative results into a commercially meaningful interpretation.

**Learning objectives**

- Python data processing and visualization
- Regression and ensemble ML models
- Feature engineering
- Time-series validation
- Model evaluation and explainability
- Renewable energy market fundamentals

### 4. Target Users

**Primary:** Student analyst preparing for renewable energy consulting.

**Secondary:** Renewable energy consultants, project developers, and investment analysts who want to explore historical market-value trends and understand the potential usefulness of predictive analytics.

The application is an educational research prototype, not a production-grade trading or investment decision platform.

### 5. Product Scope

| Capability | MVP | Future |
|---|---|---|
| Historical solar generation analysis | Yes | |
| Historical wind generation analysis | Yes | |
| Hourly electricity price analysis | Yes | |
| Solar and wind capture price calculation | Yes | |
| Historical trend visualizations | Yes | |
| Simple statistical forecasting baseline | Yes | |
| ML forecasting of solar capture price | Yes | |
| Wind capture-price ML forecasting | | Yes |
| Battery dispatch optimization | | Yes |
| Multi-market comparisons | | Yes |
| Project-level financial modeling | | Yes |
| AI agent integration | | Yes |

**Initial geographic scope:** CAISO, California.

**Target historical period:** 2023–2026, subject to data availability and quality checks.

**Market price benchmark:** CAISO SP15 day-ahead hourly trading-hub price.

### 6. Data Requirements

| Dataset | Variables | Source |
|---|---|---|
| Electricity prices | Hourly day-ahead prices ($/MWh) | CAISO OASIS |
| Solar production | Hourly solar generation (MWh) | CAISO |
| Wind production | Hourly wind generation (MWh) | CAISO |
| Electricity demand | Hourly system load | CAISO |
| Renewable forecasts | Available day-ahead solar and wind forecasts | CAISO |
| Calendar variables | Date, hour, weekday, month, season | Python |
| Reference values | Published solar market-value estimates | Berkeley Lab |

**Access method:** The open-source `gridstatus` Python library, supported by direct CAISO data downloads when necessary.

**Data quality requirements:**

- Standardize timestamps and time zones.
- Handle daylight saving time correctly.
- Identify and document missing observations.
- Align generation intervals with price intervals.
- Track source, date range, and retrieval method.
- Preserve the original data separately from processed datasets.

Historical data will be collected and validated before the forecasting scope is finalized.

### 7. Core Analytical Method

**7.1 Calculate capture price**

For each technology:

Capture Price = Σ(Hourly Generation × Hourly Electricity Price) / Σ(Hourly Generation)

Calculate daily and monthly generation-weighted average prices.

**7.2 Compare against average market prices**

Compute:

- Average wholesale electricity price
- Solar capture price
- Wind capture price
- Capture discount or premium
- Capture ratio, when the average price is sufficiently far from zero

Analyze differences by month, season, demand level, and renewable generation share.

**7.3 Identify historical patterns**

Investigate:

- Whether periods of high solar production correspond to lower market prices.
- How solar and wind capture values differ.
- Which demand and generation conditions are associated with large capture-price discounts.
- Whether these relationships change across time.

Observed associations must not be presented as proof of causation.

### 8. Machine Learning Requirements

**Prediction task:** Forecast the next day's solar capture price.

At each prediction timestamp, the model may use only information that would have been available before the forecast was issued.

**Model candidates:**

| Model | Purpose |
|---|---|
| Historical seasonal average | Simple benchmark |
| Recent-period / same-weekday average | Time-series benchmark |
| Ridge regression | Interpretable ML baseline |
| Random forest regression | Nonlinear relationships |
| XGBoost | Optional advanced model |

**Potential input features:**

- Day of week and month
- Recent historical electricity prices
- Recent solar generation and capture prices
- Lagged system demand
- Rolling averages and volatility
- Published future demand and generation forecasts, if historical publication timing can be verified

Realized future generation, prices, or demand may not be used as forecasting inputs.

**Model training:**

- Use chronological training, validation, and test periods.
- Prefer expanding-window or rolling-origin backtesting.
- Keep a final, untouched test period.
- Ensure preprocessing uses training data only.

### 9. Model Evaluation

**Primary metrics:**

- Mean Absolute Error (MAE), in $/MWh
- Root Mean Squared Error (RMSE)
- Relative improvement compared with simple baselines

**Additional analyses:**

- Accuracy by season
- Performance during low and negative-price periods
- Error during high solar-generation periods
- Model interpretability using feature importance
- Robustness to shifts in market conditions

**Critical success criterion:**

Determine whether any tested ML model provides meaningful predictive improvement over simpler methods.

No minimum performance improvement is required for the project to be considered successful. A negative finding is valid if properly evaluated and explained.

### 10. Application Requirements

Build a lightweight dashboard using Streamlit and Plotly.

**Page 1: Market Overview**

Show hourly electricity prices, solar generation, wind generation, and demand.

**Page 2: Capture Value Analysis**

Show solar and wind capture prices, capture discounts, seasonal patterns, and historical comparisons.

**Page 3: ML Forecasting**

Compare historical observed capture prices against model predictions. Display error metrics, baseline comparisons, and feature importance.

**Page 4: Commercial Implications**

Translate findings into a hypothetical renewable developer's decision context, using clearly stated assumptions and revenue sensitivities.

### 11. Technical Architecture

**Data layer:** CAISO API → Python ingestion → validated Parquet or CSV datasets.

**Analysis layer:** pandas + NumPy → capture-price calculations → feature engineering.

**Model layer:** scikit-learn → baseline and ML forecasting → evaluation results.

**Presentation layer:** Streamlit + Plotly → interactive dashboard.

**Repository:** GitHub, with documented installation, dependencies, data definitions, modeling methodology, and reproducible execution instructions.

An LLM is not required for the core analytical engine.

### 12. Milestones

**Milestone 1: Market Fundamentals & Data (5–7 hours)**

- Learn basic wholesale power-market pricing concepts.
- Retrieve a sample month of data.
- Test data availability and timestamp alignment.
- Expand to the historical dataset.
- Produce initial generation and price visualizations.

*Deliverable:* Validated dataset and exploratory notebook.

**Milestone 2: Market-Value Analysis (5–7 hours)**

- Calculate solar and wind capture prices.
- Compare market-value trends.
- Investigate seasonal and hourly patterns.
- Form preliminary hypotheses.

*Deliverable:* Historical market-value dashboard.

**Milestone 3: Machine Learning (7–10 hours)**

- Establish forecasting baselines.
- Train regression and tree-based models.
- Evaluate using chronological backtesting.
- Compare errors and inspect model behavior.

*Deliverable:* Reproducible ML comparison.

**Milestone 4: Consulting Interpretation (3–6 hours)**

- Translate results into a business question.
- Document model limitations.
- Develop a 5-slide executive presentation.
- Prepare a live dashboard demonstration.

*Deliverable:* Final project and executive summary.

### 13. Acceptance Criteria

The MVP is complete when:

- [ ] At least one year of aligned hourly renewable generation and price data has been validated.
- [ ] Solar and wind capture values can be calculated reproducibly.
- [ ] Historical capture prices and market conditions can be visualized.
- [ ] A baseline and at least two ML models have been evaluated.
- [ ] The evaluation uses time-based validation without future-information leakage.
- [ ] Results clearly indicate whether ML improved forecasting.
- [ ] All sources and important assumptions are documented.
- [ ] A dashboard and executive presentation communicate the findings.

### 14. Risks and Limitations

**Market-value approximation:** CAISO-wide generation paired with SP15 hub prices is a representative analytical benchmark, not the realized revenue of a particular solar or wind facility. Nodal prices, curtailment, contracts, and settlement arrangements can materially change project economics.

**Data quality:** Historical archives may contain incomplete periods, methodology changes, or unavailable forecast vintages.

**Forecast leakage:** Features not available at the prediction timestamp can create misleading apparent accuracy.

**External validity:** Results from CAISO should not automatically be generalized to ERCOT or other markets.

**Financial interpretation:** Wholesale capture prices are not equivalent to PPA revenues, net cash flow, or project IRR.

### 15. Future Development

**Phase 1.1: Wind ML**

Extend the forecasting framework to wind capture prices, comparing market-value drivers and prediction accuracy across technologies.

**Phase 1.2: Battery Storage**

Introduce a dispatch model that evaluates energy-arbitrage revenue using forecast versus observed electricity prices, accounting for round-trip efficiency, power, energy capacity, and operational constraints.

**Phase 2: Commercial Modeling**

Integrate outputs with a project-level financial model to evaluate revenue sensitivity and investment implications.

**Phase 3: Agentic Advisory**

Make the models callable by specialized AI agents that can research market conditions, run scenarios, check assumptions, and develop evidence-backed recommendations.

### 16. Final Deliverables

1. Public GitHub repository with reproducible code and instructions.
2. Interactive Streamlit dashboard.
3. Model evaluation report with baseline comparisons.
4. Five-slide executive presentation.
5. Short reflection addressing: *Where does ML add value in renewable energy market analysis, and where does it not?*

---

### Reference Data and Documentation

- [CAISO Today's Outlook](https://www.caiso.com/todays-outlook)
- [CAISO Supply Data](https://www.caiso.com/todays-outlook/supply)
- [Gridstatus Python Documentation](https://opensource.gridstatus.io/en/stable/)
- [Berkeley Lab Utility-Scale Solar Data](https://emp.lbl.gov/utility-scale-solar)
- [Berkeley Lab Solar + Storage Research](https://emp.lbl.gov/utility-scale-storage/)
- [EIA Generator Data](https://www.eia.gov/electricity/data/eia860/)

**Decision:** Proceed with a solar-first MVP, include wind in historical analysis, and postpone storage optimization until the market-value model is complete.