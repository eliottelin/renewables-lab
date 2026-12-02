# Presenter brief · Five-minute solar exposure demo

Open the [PowerPoint](../reports/m4/solar_briefing.pptx) and [local dashboard](http://127.0.0.1:8501). The [PDF](../reports/m4/solar_briefing.pdf) works as a static backup. To match the figures in the deck, use the saved final test and historical data.

- **Slide 1 — Solar’s wholesale price exposure · 0:00–0:40**
  - **Frame the decision.** What price assumption should a California solar developer use to screen exposure on uncontracted energy?
  - **Orient to the two figures.** June 2025 solar capture was $14.01/MWh and the same hub's equal-hour average was $27.53. Capture price weights each hour by solar output.
- **Slide 2 — Solar produces in cheaper hours · 0:40–1:35**
  - **Read price and solar together.** On November 30, the upper line is the day-ahead SP15 price and the lower bars are CAISO-wide solar exports. The price averaged $36.28 by hour and $22.77 by solar exports.
  - **Show the concrete hours.** Around noon, the price was $21.66 and solar exported approximately 10,614 MWh. The 7 p.m. price was $45.99 and solar exports were zero.
  - **Dashboard.** In **Explore the market**, choose **Solar**, **SP15**, and **Custom dates** of November 30, 2026 to November 30, 2026. Point to the two price cards. The hourly chart labels time in UTC.
- **Slide 3 — What the price gap costs · 1:35–2:35**
  - **Walk one row.** 100 MW AC × 8,760 hours × 25% gives 219,000 MWh. At June's $14.01 capture price the illustrative gross value is $3.07 million, versus $6.03 million using the flat $27.53.
  - **Vary price and volume separately.** Read across to change price, and down to change net exports. April's negative capture price gives a negative energy value in the stress case. The historical months provide price anchors for sensitivity, not an annual forecast.
- **Slide 4 — Weather helped in one month · 2:35–3:45**
  - **Read MAE as average miss.** On 60 common dates the preselected weather XGBoost missed by $8.54/MWh on average and the simple forecast by $10.86. October improved and November worsened. The paired interval includes zero.
  - **Dashboard.** Open **Forecast results**, select **Oct–Nov 2026 (final test)**, and press **Apply dates**. Switch to November to see the reversal. Keep the same comparator when switching periods.
  - **Bridge to action.** Weather improved one sample. Keep scoring saved projections on more dates before relying on that gain.
- **Slide 5 — What to check before pricing exposure · 3:45–4:35**
  - **Prioritize project inputs.** Get hourly project exports and pricing at the settlement point. Basis is the difference between a project’s nodal price and the reference hub. Check the actual contract for which volumes and prices it covers.
  - **Connect each use.** Use the scenarios to identify a sensitivity, then confirm it with project inputs. Use the weather forecast alongside the simple baseline for monitoring.
- **Slide 6 — Which hours expose the project to downside? · 4:35–5:00**
  - **Open discussion.** Which project hours would you want to see first? Which contract term could change the downside in those hours?
  - **Optional follow-up.** Ask what evidence would justify replacing the simple forecast in routine use.
- **Slide 7 — Sources and methods · backup**
  - **Trace the numbers.** Point to the official data links and the [deliverables guide](M4_DELIVERABLES.md) for the three scenario definitions, the model evaluation, and the clean rebuild commands.
