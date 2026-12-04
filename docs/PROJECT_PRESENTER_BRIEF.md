# Renewables Advisory Toolkit — presenter brief

Use this with the [editable PowerPoint](../reports/project/renewables_advisory_lab.pptx) or [slide PDF](../reports/project/renewables_advisory_lab.pdf). Present slides 1–8 in about five minutes. Use slide 9 for source questions.

## The 30-second version

> I built an advisory toolkit for renewable development. It gives Codex a set of analyst roles, reusable skills, public data references, and Python tools. You start with a brief, choose the expertise you need, and run the analysis. One of the tools predicts the price solar can capture in the market and feeds a price assumption into a project model for energy, cash flow, and payback. The toolkit saves the case and its evidence so another analyst can replay it and check the work.

## Speaking outline

- **01 · An advisory toolkit for renewable development**
  - **Lead with what you built.** A way for an analyst to take a renewables brief from question to a reviewed case. The package includes roles, skills, public data references and runnable tools.
  - **Show how the two modeling tools connect.** One estimates the market price earned by solar output. The other uses a selected price along with project inputs to model the development case.

- **02 · Inside the advisory workspace**
  - **Open the folder.** Start at `advisory/AGENTS.md`. It tells Codex where to find the brief and how to route the work.
  - **Explain three terms.** A role says who is responsible. A skill gives the method and checks. A tool runs a calculation. Find example briefs under `examples/` and the public-data register under `references/`.

- **03 · Who owns the work**
  - **Point to the analyst first.** The human analyst frames the decision and approves material changes. The case lead coordinates the work.
  - **Follow the branches.** Market works on prices, finance on cash flow, development on permits and interconnection, and presentation on the final memo or deck. The independent reviewer checks the packet and sends findings to the lead.
  - **Explain how it runs today.** These roles are reusable instructions an analyst can assign in Codex. A separate thread can review the saved evidence.

- **04 · Seven skills guide the work**
  - **Show how skills combine.** For a solar investment screen, use market analysis for the price basis, financial modeling for the case, permitting research for delivery risks, and investment diligence for the review.
  - **Show how the work leaves the toolkit.** Analyst communication and MBB slides help turn the approved analysis into a clear deliverable. Create advisory capability helps add and test another skill, role, or tool.

- **05 · A brief becomes a reviewed case**
  - **Use the public solar example.** Ask which inputs a developer should verify before deciding whether to advance a solar project. Give the lead the date, project assumptions and decision question.
  - **Walk through the handoffs.** Assign the work, choose the price input, run the project model, then show the reviewer the assumptions and sources. If a grid-upgrade quote changes, record the evidence, get approval and rerun. Deliver the case, schedules and decision memo together.

- **06 · Tools that do the analysis**
  - **Show the interactive tools.** Use Streamlit to explore market history, compare capture-price forecasts, and run a solar or solar-plus-storage case.
  - **Show the repeatable commands.** `market_brief` calculates a dated benchmark. `forecast_brief` identifies the live model and historical leader. `replay_case` reruns the valuation from saved inputs.
  - **Point to the source register.** It lists CAISO and NOAA for market and weather inputs, Berkeley Lab and Cambium for benchmarks and scenarios, and sources to consult for permits or interconnection.
  - **Show the market-data connection.** In a trusted Codex session started from the advisory folder, sign in to Grid Status. An analyst can then look up a market series and record its original publisher and date in the case. [Setup](../advisory/README.md#grid-status-mcp)
  - **Explain how the model is evaluated.** The comparison tests dated CAISO outage reports, EIA outlooks, and planned California solar additions on matched forecast dates. The separate net-load test collects forecasts that can be verified by the original cutoff. [Forecast expansion](FORECAST_EXPANSION.md)
  - **Show how the toolkit tests uncertainty.** It checks how often actual prices fall inside the forecast range and replays solar-only battery schedules across hourly price and generation scenarios. [F4 experiment](FORECAST_EXPANSION.md#f4--forecast-ranges-and-storage-decisions)
  - **Compare the leading forecasts.** Predict runs the CNN/XGBoost blend experimentally alongside daily weather XGBoost. The blend had the lowest error in the offline replay. Open the dashboard for an hourly example. [F5 comparison](FORECAST_EXPANSION.md#f5-model-comparison-extension)

- **07 · From a price forecast to project cash flow**
  - **Define capture price in one sentence.** It averages electricity prices, giving more weight to hours when solar exports more energy. The lab pairs CAISO-wide solar output with SP15 hub prices for a regional benchmark.
  - **Explain the handoff.** The analyst can send the annual next-year estimate into year one, or use an annual project-year scenario. Multiply the merchant price by uncontracted MWh, add contract sales, and combine that with costs and financing to calculate cash flow and payback.
  - **Use the one result.** Over 60 scored next-day forecasts, the weather XGBoost model missed by $8.54/MWh on average versus $10.94/MWh for past-values XGBoost. Weather helped in this short test. The project-year paths are for scenario analysis.
  - **Distinguish the F5 replay.** The CNN/XGBoost blend ranked first on 333 scored days at $6.36/MWh. Daily weather XGBoost remains the live benchmark. In the optional dashboard demo, move the training sliders to explain how the two models reach different forecasts that the blend averages. [Training replay](FORECAST_EXPANSION.md#watch-the-models-learn)

- **08 · Start with one brief**
  - **Demo the replay.** Open [the public example](../advisory/examples/briefs.md#california-investment-screen). From the repo root and with the virtual environment active, run `python -m advisory.tools.replay_case --example --output-dir /tmp/advisory-demo`. Use a new directory for each run.
  - **Show what someone can check.** Open `investment_case.json` beside `investment_cash_flows.csv`. Point to the input, the year it affects, and the memo that explains the case. Ask which assumption the listener would verify before using the memo.

- **09 · Sources and materials**
  - **Keep as backup.** The links lead to the toolkit, data register, model evidence and case instructions.

## Likely questions

| If someone asks | Short answer |
|---|---|
| What makes the toolkit useful to an analyst? | It gives you a starting process, executable tools and a trail from each conclusion back to the source and case inputs. You can pick up someone else's work and rerun it. |
| What does Codex do versus Python? | Codex organizes the brief, finds relevant methods and drafts the explanation. Python runs the numerical model. The human analyst approves the important assumptions and reviews the result. |
| How does a forecast affect payback? | A higher merchant capture price raises the revenue from uncontracted sales at the same export volume. That changes the cash available to recover the installed cost. Contracts, costs and delivery assumptions also matter. |
| What has been validated? | The forecasting and financial tools run, and the same investment case can be replayed from its saved inputs. The comparison of analyst time and output quality with and without the toolkit is a planned pilot evaluation. |

To show the price handoff live, open **Try a model → Predict → Forecast project years**, select a scenario, and use **Use price path in valuation**. Show that the price path becomes an input in the case assumptions before discussing outputs. [Dashboard guide](DASHBOARD_GUIDE.md)
