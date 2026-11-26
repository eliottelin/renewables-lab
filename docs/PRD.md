# Phase 1 PRD: Renewable Market Value & ML Explorer

**Objective:** Determine whether machine learning improves next-day forecasts of CAISO solar capture prices relative to simple historical/seasonal baselines, and explain implications for renewable advisory.

**Data:** CAISO historical actual fuel mix (solar/wind), day-ahead SP15 hub hourly LMPs, and available demand and forecast data; public publications from Berkeley Lab for context. Start one fixed day, then a month, then at least a year when source availability permits.

**Method:** Calculate capture price = sum(hourly MWh * $/MWh)/sum(hourly MWh). Explain how to integrate CAISO 5-minute MW fuel mix to hourly MWh, align against hourly prices, and handle DST/quality flags. SP15 + system fuel mix is a proxy, not realized project revenue.

**ML target:** Next-day solar daily capture price, with an explicitly defined prediction issuance time. Features must be genuinely knowable by that time. Evaluate seasonal/lagged baselines versus ridge regression and random forest; XGBoost is optional. Use chronological backtesting and hold-out testing; report MAE/RMSE and error slices.

**App:** Streamlit pages for market overview, capture-value analysis, forecasting comparison, and commercial implications.

**Outputs:** GitHub repo, validated dataset and dictionary, tested calculations, dashboard, model card/evaluation memo, five-slide executive presentation, and a reflection on where ML did or did not add value.

**Out of scope in core MVP:** battery arbitrage and dispatch, wind ML, nodal project revenue, full developer DCF, live trading, LLM agents, private datasets.

**Success condition:** A well-tested, reproducible comparison with limitations; improvement over baseline is not required.
