# Renewables Advisory Lab — presenter brief

Use this with the [editable PowerPoint](../reports/project/renewables_advisory_lab.pptx) or [slide PDF](../reports/project/renewables_advisory_lab.pdf). Allow about six minutes for slides 1–9. Keep slide 10 open for questions about sources.

## The 30-second version

> I built a lab that takes California electricity-market data and turns it into a solar investment screen. First I measured what solar would earn at the hours it actually produces. Then I tested whether machine learning could forecast that price better, and the results were promising but mixed. I linked those prices to a project cash-flow model so you can see what changes payback and risk. The advisory pilot packages that analysis so someone else can rerun the case and check the evidence.

## Speaking outline

- **01 · Renewables Advisory Lab**
  - **Start with the decision.** “If I’m evaluating a new solar project, what price is it likely to earn, and is that enough to cover the project’s costs?”
  - **Introduce the path.** Measure market value, test forecasts, model the project, then make the work easy for another analyst to review.

- **02 · Solar earns the price of its hours**
  - **Read the two charts together.** On November 30, the top chart shows what SP15 electricity cost each hour. The bars show when CAISO solar had electricity to sell. At noon it exported about 10,614 MWh at $21.66/MWh. At 7 p.m. there was zero solar export at $45.99/MWh.
  - **Explain the two prices.** The flat price averages all 24 hours equally and comes to $36.28/MWh. Capture price gives more weight to hours with more exports and comes to $22.77/MWh. Think of it as total wholesale value divided by total MWh sold.
  - **Connect to the project.** A developer can use the regional benchmark to screen market exposure, then refine it with the plant's expected hourly output and its settlement-node prices.

- **03 · Weather helped in the test**
  - **Explain the comparison.** The simple forecast averages the latest eligible capture price, usually three days back, and the price seven days back. Weather XGBoost also uses published NOAA forecast inputs. Both are scored on the same 60 days.
  - **Give the result and its limit.** The average miss was $8.54/MWh with weather and $10.86 for the simple forecast. Weather won in October and lost in November. The uncertainty range for the improvement includes zero, so keep the simple benchmark and collect more forward results.

- **04 · Match the horizon to the decision**
  - **Tomorrow is for monitoring.** Choose solar or wind and see a next-day estimate using available inputs.
  - **Next year is for a planning input.** Monthly Ridge ML and a seasonal baseline provide two estimates. The export-weighted annual number can feed year one of the valuation.
  - **Project years are for testing an investment.** Compare Cambium scenarios, scenario-conditioned Ridge or XGBoost, and your own price assumptions. The monthly view gives a sense of seasonality. The valuation takes one price per operating year.

- **05 · From solar output to cash**
  - **Follow the energy.** A 100 MW AC project produces about 229,424 MWh it can sell in year one after modeled curtailment. MW is how much power it can deliver at a moment. MWh is how much energy it delivers over time.
  - **Follow the money.** The power purchase agreement (PPA) pays $40/MWh for 70% of exports for 15 years. The other 30% earns the assumed $20/MWh in year one. Together that's $7.80M in sales and $5.30M after fixed operating cost, before debt and taxes.
  - **Set up the decision.** Cash has to recover $192M upfront. The yearly cash-flow schedule shows when, if ever, cumulative cash pays that back.

- **06 · The base case points to defer**
  - **Translate the metrics.** Net present value (NPV) measures what future cash is worth upfront after subtracting the investment. The project is at −$147.43M using an 8% real hurdle. Debt coverage of 0.48× means that in the weakest year, about 48 cents are available for each dollar due on the loan.
  - **Point to the lever.** The largest one-way downside is a 20% installed-cost increase, which cuts NPV by another $38.40M. Verify the actual equipment, construction and grid-upgrade quotes first. The modeled defer decision applies to these inputs.

- **07 · Storage adds cash and upfront cost**
  - **Explain why a battery might help.** It moves a portion of uncontracted solar output from lower-value hours to higher-value hours. The example charges 17,207 MWh and sells 14,626 MWh after losses.
  - **Compare the two effects.** The battery provides $0.41M more first-year operating cash and adds $20M of installed cost. At the entered spread and cost, it lowers project NPV by $16.70M. Actual storage diligence would use hourly dispatch and check any additional revenue the project can earn.

- **08 · A case the next analyst can replay**
  - **Walk through one handoff.** Give Codex the public brief, use the market or finance skill, and replay the case with the Python tool. It recomputes the same outputs you see in the dashboard and records them as a case JSON, CSVs and a memo.
  - **Explain what the reviewer checks.** Tie important numbers to the cash-flow table and sources. If an input changes, rerun the model and explain the effect. The pilot still needs the manual and general-purpose AI comparisons to measure time saved and quality.

- **09 · What would make this case investable?**
  - **Show the link in the dashboard.** Open **Explore the market → Solar → SP15 → June 2025**. Contrast $14.01/MWh capture with $27.53/MWh flat. Choose **Use capture price in valuation**, run the case and open **Payback**. Show the cash effect of the imported year-one price or a different installed cost.
  - **Keep the cases straight.** The demo imports $14.01/MWh. The deck's base case starts at $20/MWh. To show the base case on a clean checkout, open **Project valuation → Start investment case**, choose **Base** and **Partial PPA**, then run it.
  - **Close with one question.** “Which input would you verify first before deciding whether to invest?” Follow up by asking what evidence would change their answer.

- **10 · Sources and methods**
  - **Use as backup.** The links go to the source data, the test results, the case assumptions and the pilot files.

## Likely questions

| If someone asks | Short answer |
|---|---|
| Can capture price be negative? | Yes. If enough solar is exported during negative-price hours, the weighted average can be negative. April 2025 in the lab is −$4.55/MWh. Separate contracts or credits can change a real plant's total receipts. |
| Did machine learning work? | The weather model improved the pooled score in the 60-day test. The month-to-month result and uncertainty leave the simple forecast as a useful benchmark. |
| What does the software actually do? | It carries a selected price assumption into a 20–30-year cash-flow schedule. You can change the contract, cost or battery assumptions and see what happens to payback and risk. |
| Why is the sample project so far from paying back? | In this scenario, the cash from selling energy is small relative to the installed cost. Net yield per MW, offtake and installed cost are worth checking. The simplified case excludes credits and other potential revenue streams, so add project-specific evidence before drawing a real investment conclusion. |
| What is the AI doing in Phase 3? | It helps organize the brief, sources and review. Python calculates the investment results. Measuring whether the toolkit improves the analyst's work is the next experiment. |

For the demo controls, see the [dashboard guide](DASHBOARD_GUIDE.md). For the two public cases, see the [advisory examples](../advisory/examples/briefs.md).
