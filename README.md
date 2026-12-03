# Renewables Advisory Lab

A learning-first project on what solar and wind generation earns in the wholesale market, how well it can be forecast, and what that means for a developer evaluating a project.

## Phase 1 results

- **Market value** — Compare flat wholesale prices with solar and wind capture prices, which weight each hour by exported MWh. This study combines CAISO-wide solar and wind output with SP15 day-ahead hub prices as a regional benchmark. See the [market findings](reports/M2_FINDINGS.md) and [dashboard guide](docs/DASHBOARD_GUIDE.md).
- **Next-day forecasts** — In the locked October–November 2026 test, weather-informed XGBoost averaged $8.54/MWh in absolute error, versus $10.86/MWh for the simple forecast over 60 days. The paired interval included zero, and the model lost to the baseline in November. The simple forecast averages the latest eligible capture price (usually three days back) and the price seven days back. See the [forecast evidence](reports/M3_WEATHER_FINDINGS.md) and [training lab](docs/TRAINING_LAB.md).
- **Wind and batteries** — Forecast wind capture prices or compare three battery dispatch strategies on historical hourly hub prices. See the [wind and battery guide](docs/WIND_BESS_DELIVERABLES.md).
- **Developer briefing** — Walk through the market exposure of an illustrative 100 MW solar project. Start with the [PDF](reports/m4/solar_briefing.pdf), [editable PowerPoint](reports/m4/solar_briefing.pptx), and [five-minute presenter brief](docs/M4_PRESENTER_BRIEF.md).

## Phase 2 investment screen

Open **Project valuation → Start investment case** to define the solar asset, contract and price path, then run project and equity cash flow. Review one- and two-way risks, compare optional storage and export a decision memo, case snapshot and annual schedules. The 100 MW example illustrates how a PPA improves debt coverage and how equipment and interconnection costs affect the decision. [Case walkthrough](docs/P2_SOLAR_CASE.md#run-in-streamlit) · [Python API](docs/P2_INVESTMENT_API.md) · [Committee briefing](reports/phase2/investment_briefing.pdf) · [Roadmap](ROADMAP.md)

## Phase 3 advisory pilot

Open the repository in Codex and start with the [advisory toolkit](advisory/README.md). The pilot includes two public briefs, a role chart, seven skills, runnable market and investment tools, and a public source register.

## Run the dashboard

From the project root with Python 3.11 or newer:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ml.txt
python scripts/check_environment.py
python scripts/run_dashboard.py
```

Open [the local dashboard](http://127.0.0.1:8501). On macOS, XGBoost may require Homebrew's `libomp`. Windows PowerShell uses `.venv\Scripts\Activate.ps1`. A tested [macOS arm64 dependency lock](requirements-m4-macos-arm64.lock.txt) is available for exact Phase 1 reproduction.

Use **Explore the market** to see generation, prices and capture value. Use **Forecast results** for saved out-of-sample comparisons, or **Try a model** to choose a model and fit history before running a forecast. Today's date determines the requested next-day forecast in Pacific time. Market views use local caches, and the next-day workflow can request recent data from CAISO and NOAA when run. Read the [dashboard guide](docs/DASHBOARD_GUIDE.md) and [live forecast method](docs/LIVE_FORECAST.md) for the controls and data cutoffs.

## Data and reproduction

The working cache lives in `data/raw/` and `data/processed/`. The verified local archive preserves the original files, including historical weather and acquisition metadata for exact replay. Git carries the source, tests, methodologies and selected evidence. The bundled advisory examples and project valuation run without the archive. Historical market views and model retraining use the processed cache. See the [data archive and restore instructions](docs/DATA_ARCHIVE.md).

To inspect the project from a code-only checkout, open the [static market review](reports/m2_review.html) or [forecast review](reports/m3_weather_review.html) in a browser. The briefing can also be regenerated from its bundled evidence with no network or dataset restoration:

```sh
python -m pip install python-pptx==1.0.2 reportlab==5.1.3
python scripts/build_m4.py --evidence reports/m4/evidence.json --output-dir /tmp/renewables-m4-review
LOKY_MAX_CPU_COUNT=1 python -m pytest -q
```

The tests identify integration cases that require the full cache. For offline model rebuilds, source acquisition, and experiment checksums, follow the [reproduction guide](docs/M4_DELIVERABLES.md). The [data method](docs/DATA_METHOD.md) explains the conversion from five-minute MW to hourly MWh, Pacific time alignment, missing DST hours, and signed-price rules.

## Project layout

| Path | Contents |
|---|---|
| `app.py`, `src/` | Dashboard, data preparation, market value, and forecast/dispatch models |
| `src/finance/` | Annual project energy, revenue, and cash-flow model |
| `scripts/`, `tests/` | Build and run commands, plus automated validation |
| `notebooks/`, `reports/` | Executed market exploration, evidence, and briefing |
| `docs/` | Requirements, source methods, and model cards |
| `ROADMAP.md`, `PROGRESS_LOG.md` | Milestone tracker and validation history |
