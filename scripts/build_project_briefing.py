"""Build the project overview in editable PowerPoint and PDF from bundled evidence."""

import argparse
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from advisory.tools.replay_case import public_example
from src.finance.grid_prices import SOURCE_URL as CAMBIUM
from src.finance.investment import InvestmentScreen, StorageAssumptions, value_investment
from src.finance.investment_report import money
from src.m4_briefing import Briefing, DARK_ORANGE, DIVIDER, GREY, INK, ORANGE, PALE_ORANGE, PANEL, PRICES, SUPPLY, WEATHER, WHITE

REPO = 'https://github.com/eliottelin/renewables-lab/blob/main/'
MARKET = REPO + 'docs/DATA_METHOD.md'
FORECAST = REPO + 'reports/M3_WEATHER_FINDINGS.md'
WIND_STORAGE = REPO + 'docs/WIND_BESS_DELIVERABLES.md'
VALUATION = REPO + 'docs/P2_SOLAR_CASE.md'
PILOT = REPO + 'reports/advisory/pilot_reference.md'
ADVISORY = REPO + 'advisory/README.md'
DASHBOARD = REPO + 'docs/DASHBOARD_GUIDE.md'


def price(value) -> str:
    return f'${float(value):,.2f}'


def arrow(deck: Briefing, left: float, right: float, y: float) -> None:
    deck.line(left, y, right, y, ORANGE, 1.8)
    deck.line(right - 5, y - 4, right, y, ORANGE, 1.8)
    deck.line(right - 5, y + 4, right, y, ORANGE, 1.8)


def overview(deck: Briefing, evidence: dict, screen: InvestmentScreen) -> None:
    deck.start()
    deck.text(44, 53, 'PROJECT BRIEFING  /  DECEMBER 2026', 13, GREY, bold=True)
    deck.lines(44, 130, 'Renewables', 'Advisory Lab', size=53, leading=60, bold=True, width=473)
    deck.rect(44, 263, 56, 4, ORANGE)
    deck.lines(44, 295, 'From CAISO market prices', 'to a solar investment decision', size=24, leading=31, width=470)
    deck.text(44, 432, 'Market analysis  ·  Project economics  ·  Advisory pilot', 16, GREY, width=475)
    deck.line(535, 116, 535, 447, ORANGE, 2)
    for top, label, value, detail in (
        (114, 'SOLAR VALUE', f'{price(evidence["prices"]["june_capture"])}/MWh', 'June 2025 SP15 solar capture'),
        (225, 'NEXT-DAY TEST', f'{price(evidence["mae"]["weather_xgb"])}/MWh', 'Weather model average error'),
        (336, 'INVESTMENT SCREEN', screen.decision, 'Illustrative 100 MW solar case'),
    ):
        deck.text(562, top, label, 12, GREY, bold=True)
        deck.text(562, top + 21, value, 39, DARK_ORANGE, bold=True, width=351)
        deck.text(564, top + 74, detail, 15, width=349)
    deck.finish([
        'Open with the developer’s question: what can the project earn for its electricity, and does that cover its costs?',
        'The lab measures wholesale capture, tests day-ahead models and runs a separate project screen with explicit assumptions.',
        'The advisory pilot takes those same calculations and turns them into an evidence-backed workflow for an analyst.',
        'June capture covers the CAISO-wide solar profile priced at the SP15 day-ahead hub.',
        f'Market method: {MARKET}', f'Forecast results: {FORECAST}', f'Investment case: {VALUATION}',
    ], 'Sources · CAISO supply and SP15 day-ahead prices · Locked October–November 2026 forecast · Phase 2 public case')


def market_value(deck: Briefing, evidence: dict) -> None:
    deck.start('Solar earns the price of its hours')
    deck.text(44, 106, 'SP15 day-ahead prices and CAISO solar exports · November 30, 2026', 18, bold=True)
    left, width = 88, 542
    hours = evidence['hours']
    step = width / len(hours)
    first_solar = next(i for i, row in enumerate(hours) if row['solar_export_mwh'] > 100)
    last_solar = max(i for i, row in enumerate(hours) if row['solar_export_mwh'] > 100)
    deck.rect(left + first_solar * step, 163, (last_solar - first_solar + 1) * step, 279, PALE_ORANGE)

    deck.text(left, 141, 'Day-ahead hub price ($/MWh)', 14, bold=True)
    for tick in (0, 25, 50):
        y = 281 - tick * 2.15
        deck.line(left, y, left + width, y, DIVIDER, .7)
        deck.text(44, y - 7, str(tick), 12, GREY, align='right', width=35)
    for i, (a, b) in enumerate(zip(hours, hours[1:])):
        x = left + (i + .5) * step
        deck.line(x, 281 - a['lmp_usd_per_mwh'] * 2.15, x + step, 281 - b['lmp_usd_per_mwh'] * 2.15, INK, 2.5)

    deck.text(left, 300, 'Solar exports (thousand MWh per hour)', 14, bold=True)
    for tick in (0, 5, 10, 15):
        y = 442 - tick * 7.5
        deck.line(left, y, left + width, y, DIVIDER, .7)
        deck.text(44, y - 7, str(tick), 12, GREY, align='right', width=35)
    for i, row in enumerate(hours):
        height = row['solar_export_mwh'] * .0075
        deck.rect(left + (i + .18) * step, 442 - height, step * .64, height, ORANGE)
    for hour in (0, 6, 12, 18, 23):
        deck.text(left + (hour + .5) * step - 21, 452, f'{hour:02d}:00', 12, GREY, align='center', width=42)
    deck.text(309, 474, 'Pacific delivery hour', 12, GREY)

    deck.rect(668, 163, 248, 279, PANEL)
    for top, label, value, color in (
        (187, 'Equal weight per hour', evidence['day_flat'], INK),
        (311, 'Weight by solar exports', evidence['day_capture'], DARK_ORANGE),
    ):
        deck.text(687, top, label, 16, bold=True, width=210)
        deck.text(687, top + 26, price(value), 44, color, bold=True, width=209)
        deck.text(690, top + 85, 'per MWh', 14, GREY)
    deck.line(687, 300, 897, 300, DIVIDER)
    deck.finish([
        'Read the top price chart first, then match its morning and midday hours to the solar bars below.',
        'The flat price gives each hour equal weight. Capture price divides the sum of hourly price times exported MWh by total exported MWh.',
        'At noon, solar delivered about 10,614 MWh against $21.66/MWh. At 7 p.m., the price was $45.99/MWh and solar exports were zero.',
        'Each five-minute MW reading is multiplied by 5/60 hours to get MWh, then intervals are summed into delivery hours. Prices retain their sign.',
        'The result is a system-profile and hub benchmark. A plant’s yield and settlement node determine its own wholesale exposure.',
        f'CAISO supply: {SUPPLY}', f'SP15 price data: {PRICES}', f'Hourly rows: {REPO}reports/m4/hourly_example.csv',
    ], 'Sources · CAISO Today’s Outlook supply and OASIS SP15 hourly day-ahead LMP · 24 Pacific delivery hours')


def forecast_test(deck: Briefing, evidence: dict) -> None:
    deck.start('Weather helped in the test')
    deck.text(44, 106, 'Average absolute daily error, $/MWh · 60 scored days', 18, bold=True)
    for i, (month, scores) in enumerate(evidence['month_mae'].items()):
        top = 155 + i * 130
        deck.text(44, top, 'October 2026' if month == '2026-10' else 'November 2026', 17, bold=True)
        for offset, model, label, color in (
            (30, 'simple', 'Simple forecast', DIVIDER), (67, 'weather_xgb', 'Weather XGBoost', ORANGE),
        ):
            y = top + offset
            value = scores[model]
            length = value * 26
            deck.text(44, y + 2, label, 14, width=141)
            deck.rect(194, y, length, 24, color)
            deck.text(204 + length, y, f'{value:.2f}', 15, bold=True, width=59)
        deck.line(44, top + 107, 615, top + 107, DIVIDER, .7)
    deck.rect(652, 153, 264, 239, PANEL)
    deck.text(670, 173, 'POOLED TEST ERROR', 12, GREY, bold=True)
    deck.text(670, 198, f'{evidence["mae"]["weather_xgb"]:.2f}', 47, DARK_ORANGE, bold=True)
    deck.text(672, 257, f'vs. {evidence["mae"]["simple"]:.2f} simple forecast', 16, width=222)
    deck.line(670, 296, 898, 296, DIVIDER)
    deck.text(670, 312, 'Paired 95% interval', 14, bold=True)
    low, high = evidence['paired_ci']
    deck.text(670, 337, f'{low:.2f} to {high:.2f} $/MWh'.replace('-', '−'), 20, width=225)
    deck.text(44, 440, 'Keep the simple forecast as a benchmark while collecting more live evidence.', 19, bold=True)
    deck.finish([
        'Forecast the next day’s solar capture price with information available at the 08:00 Pacific cutoff.',
        'The simple forecast averages the most recent eligible capture price, usually three days back, and the price seven days back.',
        'The weather model was selected before the October–November test, and both methods were scored on the same 60 observed dates.',
        'Mean absolute error is the average size of a miss. The weather model’s pooled miss was about 21% smaller, but it lost in November.',
        'The interval measures simple error minus weather error on paired days. Because it includes zero, durable improvement needs more evidence.',
        f'Results and limitations: {FORECAST}', f'Original weather inputs: {WEATHER}',
    ], 'Sources · Locked CAISO/NOAA weather experiment 3fd9413ce0c8b945 · Oct–Nov 2026 out-of-sample results')


def forecast_horizons(deck: Briefing) -> None:
    deck.start('Match the horizon to the decision')
    for x, heading in ((58, 'HORIZON'), (275, 'INPUT'), (653, 'DECISION')):
        deck.text(x, 118, heading, 12, GREY, bold=True)
    for i, (horizon, inputs, decision, callout) in enumerate((
        ('Tomorrow', ('Recent market history', 'and eligible NOAA forecasts'), ('Monitor near-term', 'solar or wind exposure'), 'Daily update'),
        ('Next year', ('Monthly Ridge ML and', 'a same-month baseline'), ('Set a first-year', 'solar price assumption'), '12 monthly estimates'),
        ('Project life', ('Cambium scenarios, Ridge, XGBoost', 'or an editable price path'), ('Stress-test annual', 'revenue and payback'), '20–30 operating years'),
    )):
        y = 145 + i * 105
        deck.rect(44, y, 872, 93, PALE_ORANGE if i == 2 else PANEL)
        deck.text(58, y + 16, horizon, 23, bold=True, width=195)
        deck.text(58, y + 54, callout, 13, GREY, width=190)
        deck.lines(275, y + 17, *inputs, size=17, leading=24, width=332)
        deck.lines(653, y + 17, *decision, size=17, leading=24, width=245)
    deck.text(44, 472, 'Project valuation uses an annual price path for the selected operating years.', 16, bold=True)
    deck.finish([
        'Start with the decision. A next-day forecast and a 25-year project scenario answer different questions.',
        'Tomorrow uses eligible recent inputs. The wind workflow uses its own past-values models. Solar weather forecasts require the original weather run.',
        'Next year fits a monthly Ridge model and a same-month seasonal median. The export-weighted annual result can prefill year one.',
        'Project years compares direct Cambium scenarios with Ridge and XGBoost trained on a small annual history. ML paths are conditional on assumed future solar shares.',
        'The monthly display adds modeled seasonality. The financial model still uses the selected annual values.',
        f'Dashboard walkthrough: {DASHBOARD}', f'Cambium 2024 scenario data: {CAMBIUM}', f'Price methods: {VALUATION}',
    ], 'Sources · Renewables Lab dashboard and Phase 2 case methods · Cambium 2024 scenario data')


def project_cash(deck: Briefing, screen: InvestmentScreen) -> None:
    deck.start('From solar output to cash')
    asset = screen.case.project
    ppa = screen.case.ppa
    assert ppa is not None
    year = screen.base.finance.project.annual[0]
    deck.text(44, 107, f'{asset.capacity_mw_ac:g} MW AC solar · Year one ({year.calendar_year}) · Real 2025 USD', 18, bold=True)
    cells = (
        ('Energy sold', f'{year.exports_mwh:,.0f} MWh', ('Annual output after', 'modeled curtailment')),
        ('Energy sales', money(screen.base.annual_sales_usd[0]),
         (f'{money(year.ppa_revenue_usd)} contracted', f'{money(year.merchant_revenue_usd)} merchant')),
        ('Operating cash', money(year.operating_cash_flow_usd), (f'After {money(year.fixed_opex_usd)} fixed cost', 'Before debt and taxes')),
    )
    for i, (label, value, details) in enumerate(cells):
        x = 44 + i * 298
        deck.rect(x, 153, 276, 171, PALE_ORANGE if i == 2 else PANEL)
        deck.text(x + 16, 171, label, 16, GREY, bold=True)
        deck.text(x + 16, 202, value, 31, DARK_ORANGE if i == 2 else INK, bold=True, width=244)
        deck.lines(x + 16, 254, *details, size=15, leading=23, width=244)
        if i < 2:
            arrow(deck, x + 279, x + 294, 234)
    upfront_cost = screen.base.finance.project.upfront_capex_usd
    deck.line(44, 355, 916, 355, DIVIDER)
    deck.text(44, 376, 'Sales prices', 16, bold=True)
    deck.lines(44, 403, f'{ppa.export_share:.0%} at ${ppa.real_price_usd_per_mwh:g}/MWh under contract',
               f'{1 - ppa.export_share:.0%} at ${year.merchant_capture_price_usd_per_mwh:g}/MWh in the market', size=16, leading=25, width=410)
    deck.line(473, 372, 473, 465, DIVIDER)
    deck.text(503, 376, 'Initial investment', 16, bold=True)
    deck.lines(503, 403, f'{money(upfront_cost)} upfront installed cost',
               f'{asset.operating_years} years of modeled operations', size=16, leading=25, width=411)
    deck.finish([
        'Start with 100 MW AC of capacity, 8,760 hours, a 27% capacity factor and 3% modeled curtailment.',
        'Capacity factor compares actual annual production with running at full capacity all year. Curtailment reduces energy delivered.',
        'The power purchase agreement pays a fixed price for 70% of exported energy for 15 years. The remaining energy earns the modeled market price.',
        'Operating cash is energy sales after operating costs. Payback asks when cumulative operating cash recovers the installed cost.',
        'The $20/MWh merchant input is the illustrative base scenario. The observed June price is an alternative year-one input.',
        f'Case assumptions and cash-flow definitions: {VALUATION}',
    ], 'Source · Renewables Lab Phase 2 deterministic case · 100 MW AC · 25 operating years from 2030')


def investment_decision(deck: Briefing, screen: InvestmentScreen) -> None:
    deck.start('The base case points to defer')
    deck.text(44, 106, 'One change at a time · Impact on project net present value', 18, bold=True)
    finance = screen.base.finance
    base = finance.project_returns.npv_usd
    coverage = finance.equity.minimum_dscr
    assert coverage is not None
    stresses = sorted((row for row in screen.sensitivities if row.project_npv_usd < base), key=lambda row: row.project_npv_usd)
    for i, stress in enumerate(stresses):
        top = 155 + i * 56
        change = stress.project_npv_usd - base
        deck.text(44, top + 2, stress.name, 15, bold=i == 0, width=191)
        deck.text(44, top + 24, stress.assumption, 12, GREY, width=191)
        length = min(282, float(-change / Decimal(1_000_000)) * 7)
        deck.rect(242, top + 5, length, 22, ORANGE if i == 0 else DIVIDER)
        deck.text(251 + length, top + 5, money(change), 15, DARK_ORANGE if i == 0 else INK, bold=True, width=100)
    deck.rect(650, 155, 266, 275, PANEL)
    deck.text(669, 173, 'BASE CASE', 12, GREY, bold=True)
    deck.text(669, 198, money(base), 35, DARK_ORANGE, bold=True, width=229)
    deck.text(670, 247, 'Project NPV', 16)
    deck.line(669, 282, 896, 282, DIVIDER)
    deck.text(669, 300, f'{coverage:.2f}×', 37, bold=True, width=229)
    deck.lines(670, 349, 'Minimum debt coverage', '1.00× covers the scheduled payment', size=13, leading=22, width=231)
    deck.text(44, 462, 'First diligence priority · Firm installed-cost and grid-upgrade estimates', 17, bold=True)
    deck.finish([
        'Net present value discounts future operating cash to today’s dollars and subtracts the upfront cost. The case uses an 8% real project hurdle.',
        'The project’s modeled cash does not clear that hurdle. At its weakest point, the project produces $0.48 of available cash per $1 of scheduled debt service.',
        'The largest one-way downside is the 20% increase in installed PV cost. The model also tests interconnection, output, schedule and merchant price.',
        f'The combined downside is {money(screen.combined_downside.npv_usd)} project NPV. These are sensitivities under entered assumptions.',
        'Start diligence with installed-cost and grid-upgrade quotes, then verify site yield, nodal prices, offtake and financing terms.',
        f'Risk results and decision criteria: {VALUATION}#stress-tests-and-decision',
    ], 'Source · Phase 2 base merchant path and 70% PPA · One-way stresses vs. base · Real 2025 USD')


def storage_economics(deck: Briefing, screen: InvestmentScreen) -> None:
    deck.start('Storage adds cash and upfront cost')
    assumption = StorageAssumptions()
    hybrid = value_investment(replace(screen.case, storage=assumption))
    year = hybrid.storage_years[0]
    npv_delta = hybrid.finance.project_returns.npv_usd - screen.base.finance.project_returns.npv_usd
    deck.text(44, 106, f'{assumption.power_mw:g} MW / {assumption.charge_capacity_mwh:g} MWh battery · Year-one energy and cash', 18, bold=True)
    for x, label, value, detail in (
        (44, 'Merchant solar into battery', year.charged_mwh, 'Diverted from market sales'),
        (354, 'Electricity sold later', year.discharged_mwh, f'{assumption.efficiency:.0%} of charged energy'),
    ):
        deck.rect(x, 154, 282, 149, PANEL)
        deck.text(x + 15, 171, label, 15, bold=True, width=251)
        deck.text(x + 15, 204, f'{value:,.0f} MWh', 32, bold=True, width=251)
        deck.text(x + 15, 259, detail, 14, GREY, width=251)
    arrow(deck, 330, 350, 224)
    deck.rect(668, 154, 248, 149, PALE_ORANGE)
    deck.text(683, 171, 'YEAR-ONE OPERATING CASH', 12, GREY, bold=True)
    deck.text(683, 204, '+' + money(year.incremental_cash_usd), 34, DARK_ORANGE, bold=True, width=218)
    deck.text(683, 259, 'Increment vs. solar only', 14, width=218)
    deck.line(44, 350, 916, 350, DIVIDER)
    deck.text(44, 372, money(assumption.capex_usd), 35, bold=True)
    deck.text(45, 425, 'Added installed cost', 17)
    deck.line(425, 369, 425, 456, DIVIDER)
    deck.text(464, 372, money(npv_delta), 35, DARK_ORANGE, bold=True)
    deck.text(465, 425, 'Change in project NPV vs. solar only', 17)
    deck.finish([
        'A battery can save some merchant solar energy for higher-priced hours. Capacity in MW is power. Capacity in MWh measures stored energy.',
        'In this annual sensitivity, it charges about 17,207 MWh and sells about 14,626 MWh after round-trip energy losses.',
        'Incremental operating cash counts later sales, gives up the original merchant sale on charged energy, and subtracts storage operating costs.',
        'The year-one benefit is positive. Over the project, the assumed battery cost lowers NPV by $16.70M. An actual case needs hourly dispatch and revenue diligence.',
        'The dashboard also has a standalone hourly battery dispatch exercise. This exhibit uses the annual project sensitivity.',
        f'Storage economics and boundaries: {VALUATION}#storage-sensitivity', f'Hourly dispatch example: {WIND_STORAGE}',
    ], 'Source · Phase 2 optional storage sensitivity · Year-one energy and cash · Real 2025 USD')


def advisory_workflow(deck: Briefing) -> None:
    deck.start('A case the next analyst can replay')
    deck.text(44, 106, 'The pilot uses the same public 100 MW investment case.', 18, bold=True)
    for i, (label, detail, file) in enumerate((
        ('Set the brief', ('State the decision,', 'case and as-of date.'), 'examples/briefs.md'),
        ('Assign the work', ('Select skills and', 'analyst roles.'), 'agents/  ·  .agents/skills/'),
        ('Run the case', ('Recompute cash flows', 'and risk checks.'), 'tools/replay_case.py'),
        ('Review the result', ('Reconcile claims,', 'then write the memo.'), 'case JSON  ·  CSVs  ·  memo'),
    )):
        x = 44 + i * 222
        deck.rect(x, 150, 206, 159, PALE_ORANGE if i == 2 else PANEL)
        deck.text(x + 13, 166, label, 18, bold=True, width=179)
        deck.lines(x + 13, 206, *detail, size=15, leading=22, width=179)
        deck.text(x + 13, 276, file, 12, GREY, width=181)
        if i < 3:
            arrow(deck, x + 207, x + 219, 228)
    deck.line(44, 346, 916, 346, DIVIDER)
    deck.text(44, 368, 'WHAT EXISTS TODAY', 12, GREY, bold=True)
    deck.lines(44, 394, '6 role briefs, 7 skills and 2 callable tools', 'Public sources and worked outputs', size=18, leading=27, width=405)
    deck.line(455, 368, 455, 464, DIVIDER)
    deck.text(479, 368, 'WHAT TO MEASURE NEXT', 12, GREY, bold=True)
    deck.lines(479, 394, 'Accuracy, citations, time and cost', 'Manual and general-purpose LLM baselines pending', size=17, leading=27, width=436)
    deck.finish([
        'Use the case lead to translate a question into a public-data brief. Role briefs live in agents/, reusable instructions in .agents/skills/ and public sources in references/.',
        'Replay the saved case through Python. The investment tool uses the dashboard’s valuation engine and produces the assumptions, schedules and decision memo.',
        'A reviewer traces claims to the case, checks units and sources, and sends material assumption changes back for analyst approval.',
        'The deliverable today is a toolkit pilot and reference outputs. Compare the same briefs manually, with a general-purpose LLM, and with the toolkit to assess value.',
        f'Toolkit and role chart: {ADVISORY}', f'Public reference answers: {PILOT}',
    ], 'Sources · Advisory toolkit index and public pilot reference results · Phase 3 evaluation pending')


def demo_and_sources(deck: Briefing) -> None:
    deck.start(background=INK)
    deck.text(44, 62, 'LIVE WALKTHROUGH', 13, WHITE, bold=True)
    deck.lines(44, 143, 'What would make', 'this case investable?', size=42, leading=51, color=WHITE, bold=True, width=490)
    deck.rect(44, 263, 55, 4, ORANGE)
    deck.lines(44, 303, 'Start with the price the project earns.', 'Then test the cost it must recover.', size=19, leading=29, color=WHITE, width=490)
    deck.line(555, 108, 555, 424, ORANGE, 2)
    for y, label, detail in (
        (120, 'Explore the market', 'Show June 2025 solar vs. flat SP15.'),
        (225, 'Use capture price in valuation', 'Carry the observed price into year one.'),
        (330, 'Open Payback', 'See the cash impact and test installed cost.'),
    ):
        deck.text(582, y, label, 21, WHITE, bold=True, width=333)
        deck.text(582, y + 36, detail, 15, WHITE, width=333)
    deck.finish([
        'If the cache is available, open Explore the market, choose Solar and SP15, and select June 2025. Explain $14.01/MWh versus the $27.53/MWh flat price.',
        'Click Use capture price in valuation. Run the case and open Payback. This imports a historical benchmark as an alternative year-one assumption.',
        'To reproduce the deck’s 100 MW base case, instead start a fresh investment case with the Base merchant path and Partial PPA in Project valuation.',
        'Ask what additional evidence might change the decision. Follow up with which assumption they would verify first.',
        f'Dashboard walkthrough: {DASHBOARD}',
    ], dark=True)

    deck.start('Sources and methods')
    for i, (slides, topic, links) in enumerate((
        ('01–02', 'Market value', (('CAISO supply', SUPPLY), ('CAISO OASIS prices', PRICES), ('Capture method', MARKET))),
        ('03–04', 'Forecasts', (('Locked test results', FORECAST), ('NOAA HRRR', WEATHER), ('Cambium scenarios', CAMBIUM))),
        ('05–07', 'Project appraisal', (('Assumptions and cash flow', VALUATION), ('Battery methods', WIND_STORAGE))),
        ('08–09', 'Advisory and demo', (('Toolkit', ADVISORY), ('Pilot reference runs', PILOT), ('Dashboard guide', DASHBOARD))),
    )):
        y = 133 + i * 79
        deck.rect(44, y, 872, 64, PANEL)
        deck.text(57, y + 18, slides, 18, DARK_ORANGE, bold=True, width=76)
        deck.text(141, y + 18, topic, 17, bold=True, width=182)
        for x, (name, url) in zip((334, 554, 738), links):
            deck.text(x, y + 20, name, 14, DARK_ORANGE, link=url)
    deck.finish(['Use the live links for data, methods and case assumptions when questions go beyond the main storyline.'])


def build(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    evidence = json.loads((ROOT / 'reports/m4/evidence.json').read_text())
    screen = public_example()
    deck = Briefing(output, stem='renewables_advisory_lab', title='Renewables Advisory Lab',
                    subject='Market evidence, project economics and advisory workflow')
    overview(deck, evidence, screen)
    market_value(deck, evidence)
    forecast_test(deck, evidence)
    forecast_horizons(deck)
    project_cash(deck, screen)
    investment_decision(deck, screen)
    storage_economics(deck, screen)
    advisory_workflow(deck)
    demo_and_sources(deck)
    deck.save()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'reports' / 'project')
    build(parser.parse_args().output)
