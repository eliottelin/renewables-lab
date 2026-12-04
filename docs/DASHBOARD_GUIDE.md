# Dashboard quick guide

Start from the project folder with `.venv/bin/python scripts/run_dashboard.py` and open http://127.0.0.1:8501.

Historical views use validated local tables. **Predict → Tomorrow** can refresh recent CAISO and NOAA inputs on a forecast run. [Dashboard data and cache](DATA_CACHE.md)

| View | What you can do |
|---|---|
| **Try a model** | Under **Predict**, choose **Tomorrow** for day-ahead solar or wind, **Predict next year** for monthly solar prices, or **Forecast project years** for long-run solar scenarios. **Compare forecasts** scores models on observed dates. |
| **Forecast results** | Open **Solar → Advanced models (F5)** to rank models, compare forecasts with actuals, and inspect an hourly delivery day. Open **Weather study** for the earlier comparison and archives. |
| **Explore the market** | Use sidebar filters to explore generation and prices. Cached SP15 history spans October 2023–November 2026. Other hubs and demand have narrower coverage. |
| **Battery scenarios** | Compare fixed hours, predicted-price dispatch and a hindsight ceiling. Change power, duration, efficiency, wear and price spreads. |
| **Project valuation** | Define a solar investment case, run project and equity cash flows, test risks and storage, then export the decision and evidence. |

For the Phase 2 demo, open **Project valuation → Start investment case**. Keep the Base merchant path and Partial PPA, select **Review assumptions**, then **Run investment case**. Read cash flow at one year, ten years and over the project life. Open **Risks** to see the biggest downside and **Decision and exports** to download the conclusion and its inputs. Rerun with **Compare solar with solar plus battery** to see incremental storage value. The quick tools still compare three contracts or stress one on market prices and installed cost. [Phase 2 guide](P2_SOLAR_CASE.md#run-in-streamlit)

To connect market evidence to project cash flow, open **Explore the market**, choose **Solar**, **SP15**, and a complete period such as **June 2025**. Click **Use capture price in valuation** to fill the year-one merchant price in a custom valuation. Run the case and choose **Payback** to see how projected MWh and the applied sales prices turn into cash that can recover the installed cost.

For next year, open **Try a model → Predict → Predict next year → Run next-year forecast**. Compare the monthly Ridge, XGBoost and seasonal curves, plus the backtest errors on the same months. Choose a method and **Use annual price in valuation** to carry its export-weighted annual price into project year one.

Open **Try a model → Predict → Forecast project years → Long-run ML** and run the models to compare Ridge, XGBoost, and the Cambium benchmark. Pick a grid scenario, first operating year, and operating life. Use **Price interval → Monthly** to see the modeled seasonal pattern and download every project month. Choose **Model for valuation**, then **Use price path in valuation** to apply its annual prices. After running the valuation, open **Payback → What would make this case pay back?** to check the installed-cost and sales-price thresholds. The **Cambium grid scenarios** option uses the direct Cambium benchmark, and **Illustrative prices** keeps editable year-one and year-ten assumptions.

Under **Try a model**, use **Predict → Tomorrow → Solar** to run the experimental CNN/XGBoost blend, the live weather XGBoost benchmark, or both. The app identifies which models ran and which forecast it used if inputs were missing. Use **Compare forecasts** to test the same choices on an earlier date range with a training window ending at least three days before it begins. For **Wind**, Ridge is preselected based on the wind replay. The independently trained wind CNN and blend are available in the model picker. [Forecast models and cutoffs](FORECAST_EXPANSION.md#run-the-models-in-predict)

In **Forecast results → Solar → Advanced models (F5)**, compare model errors by period, select forecast lines to compare with observed capture, or choose a delivery date to see predictions for hourly SP15 prices and solar exports. The live weather benchmark and lowest-error replay model are identified separately. [F5 model comparison](FORECAST_EXPANSION.md#f5-model-comparison-extension)

Turn on **Show training replay** to compare capture-price error as the CNN makes more passes through its training data and as XGBoost adds trees. Move either slider to see that checkpoint's forecasts against actuals for October 1–7, 2026. The blend averages the two selected forecasts. The curves use one archived refit, with the original model settings at 25 epochs and 200 trees. [F5 learning replay](FORECAST_EXPANSION.md#watch-the-models-learn)

Solar capture price is the SP15 hourly price averaged using exported CAISO solar energy as weights. Five-minute MW converts to MWh using MW × 5/60 hours. Negative prices stay in the average. This is an illustrative market benchmark for CAISO-wide output.

For tomorrow, the result includes the forecast date, generation time, actual-data cutoff, and each model’s input status. [Tomorrow forecast](LIVE_FORECAST.md)

[Wind and battery guide](WIND_BESS_DELIVERABLES.md)
