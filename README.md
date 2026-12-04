# Renewables Advisory Lab

Renewables Advisory Lab packages Codex roles, skills, public data and Python tools to turn renewable development briefs into reviewable investment cases. It connects capture-price forecasts to an energy and finance model so analysts can test how prices, contracts and costs affect cash flow and payback.

**Capture price** is the average wholesale price weighted by exported MWh. The market study combines CAISO-wide output with hub prices, typically SP15 day-ahead prices. Use it as a regional benchmark for generation timing.

## Start here

| I want to | Open |
|---|---|
| Present the advisory toolkit | [Slide PDF](reports/project/renewables_advisory_lab.pdf) · [Editable PowerPoint](reports/project/renewables_advisory_lab.pptx) · [Presenter brief](docs/PROJECT_PRESENTER_BRIEF.md) |
| See what the market analysis found | [Market review](reports/m2_review.html) or [findings memo](reports/M2_FINDINGS.md) |
| Compare forecast accuracy | [F5 model comparison](reports/f5/forecast_errors.png) · [Weather study](reports/m3_weather_review.html) |
| Walk through a solar investment | [Committee briefing](reports/phase2/investment_briefing.pdf) or [presenter notes](docs/P2_PRESENTER_BRIEF.md) |
| Try an advisory case in Codex | [Advisory pilot](advisory/README.md) and [two public briefs](advisory/examples/briefs.md) |

Open the HTML reviews in a browser. The reviews, briefings, and bundled advisory examples use files included in Git.

## Run locally

From the project root with Python 3.11 or newer:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ml.txt
python scripts/check_environment.py
python scripts/run_dashboard.py
```

Open [localhost:8501](http://127.0.0.1:8501). On macOS, XGBoost may require Homebrew's `libomp`. For Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

- **Project valuation → Start investment case** runs from a fresh checkout. Set the solar capacity, contract and merchant price path, then inspect annual cash flow, payback, debt coverage and sensitivities. [Investment walkthrough](docs/P2_SOLAR_CASE.md#run-in-streamlit)
- **Try a model → Predict → Forecast project years** compares bundled price scenarios and can send an annual price path to valuation. Next-day and next-year model fitting use processed history. [Dashboard guide](docs/DASHBOARD_GUIDE.md)
- **Explore the market**, **Forecast results**, and **Battery scenarios** use validated local data. **Predict → Tomorrow** can refresh recent inputs from CAISO and NOAA. [Data requirements and rebuild links](docs/DATA_CACHE.md)

Try the advisory tools after installing the requirements. Both examples work from a fresh checkout.

```sh
python -m advisory.tools.market_brief --example
python -m advisory.tools.replay_case --example
```

## What the project found

- **Market value.** Solar output tends to coincide with lower SP15 prices. The market review shows how the timing of exports changes the average price earned, including during negative-price hours. [Market brief](reports/m4/solar_briefing.pdf)
- **Day-ahead forecasting.** Weather-informed XGBoost averaged $8.54/MWh in absolute error versus $10.86/MWh for the simple forecast over 60 test days. The paired uncertainty interval included zero, and XGBoost lost to the baseline in November. [Forecast evidence](reports/M3_WEATHER_FINDINGS.md)
- **Investment screening.** The 100 MW case shows how contract coverage, equipment and interconnection costs, and optional storage affect value. The model supports merchant, partial PPA, and full PPA cases. [Example assumptions](docs/P2_SOLAR_CASE.md) · [Python API](docs/P2_INVESTMENT_API.md)
- **Advisory pilot.** Six role briefs, seven skills, and two Python tools support market and investment reviews. The independent manual and LLM benchmarks are pending. [Pilot results](reports/advisory/pilot_reference.md)

## Develop and test

```sh
LOKY_MAX_CPU_COUNT=1 python -m pytest -q
```

The suite covers market and forecast calculations, project economics, app flows, and advisory case replay. Tests that require local histories skip when the relevant files are unavailable. The [briefing build guide](docs/M4_DELIVERABLES.md#reproduce-the-briefing) explains how to regenerate slides from bundled evidence.

To rebuild the advisory toolkit slides, install `python-pptx` and `reportlab`, then run `python scripts/build_project_briefing.py`. The build uses the bundled forecast evidence.

| Path | Contents |
|---|---|
| `app.py`, `src/` | Dashboard navigation, market data, forecasts, and dispatch |
| `src/finance/` | Deterministic solar and solar-plus-storage cash flows |
| `advisory/` | Codex workspace, role briefs, skills, public sources, and tools |
| `scripts/`, `tests/` | Build commands and regression tests |
| `notebooks/`, `reports/`, `docs/` | Analysis, public exhibits, and methods |

[Roadmap](ROADMAP.md) · [Progress log](PROGRESS_LOG.md) · [Agent instructions](AGENTS.md)
