# Dashboard quick guide

Start from the project folder with `.venv/bin/python scripts/run_dashboard.py` and open http://127.0.0.1:8501.

| View | What you can do |
|---|---|
| **Try a model** | Choose **Predict tomorrow** or **Compare forecasts**, then **Solar** or **Wind**. Follow the steps and press Run when the setup is ready. |
| **Forecast results** | Browse saved comparisons. Select dates, press **Apply dates**, and toggle chart lines with the legend or picker. Earlier studies are under **Archived experiments**. |
| **Explore the market** | Use sidebar filters to explore generation and prices. Cached SP15 history spans October 2023–November 2026. Other hubs and demand have narrower coverage. |
| **Battery scenarios** | Compare fixed hours, predicted-price dispatch and a hindsight ceiling. Change power, duration, efficiency, wear and price spreads. |

Try **Compare forecasts**, choose XGBoost and Ridge with past values, select October 25–November 5, 2026, and set 365 training days. The preview shows the training window and 11 common evaluation days. Press **Run comparison**, then **Compare training sizes** to see what happened to average error as more training days were included. The November 1 daylight-saving gap remains missing. [Training lab](TRAINING_LAB.md)

Solar capture price is the SP15 hourly price averaged using exported CAISO solar energy as weights. Five-minute MW converts to MWh using MW × 5/60 hours. Negative prices stay in the average. This is an illustrative market benchmark for CAISO-wide output.

For tomorrow, the result includes the forecast date, generation time, actual-data cutoff, and each model’s input status. [Tomorrow forecast](LIVE_FORECAST.md)

[Wind and battery guide](WIND_BESS_DELIVERABLES.md)
