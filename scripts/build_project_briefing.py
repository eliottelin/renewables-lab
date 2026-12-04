"""Build the advisory toolkit walkthrough in editable PowerPoint and PDF."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.m4_briefing import Briefing, DARK_ORANGE, DIVIDER, GREY, INK, ORANGE, PALE_ORANGE, PANEL, PRICES, WEATHER, WHITE
from src.f5_results import LABELS, LIVE_MODEL, load_summary

REPO = 'https://github.com/eliottelin/renewables-lab/blob/main/'
TOOLKIT = REPO + 'advisory/README.md'
DESIGN = REPO + 'docs/P3_ADVISORY_TOOLKIT.md'
BRIEFS = REPO + 'advisory/examples/briefs.md'
DATA = REPO + 'advisory/references/data_sources.md'
GRID_STATUS = 'https://docs.gridstatus.io/developers/ai-agents/mcp-server'
OUTLOOK = 'https://www.eia.gov/outlooks/steo/outlook.php'
CAPACITY_ARCHIVE = 'https://www.eia.gov/electricity/monthly/backissues.php'
FORECAST = REPO + 'reports/M3_WEATHER_FINDINGS.md'
UNCERTAINTY = REPO + 'docs/FORECAST_EXPANSION.md#f4--forecast-ranges-and-storage-decisions'
NEURAL_REPLAY = REPO + 'docs/FORECAST_EXPANSION.md#f5-model-comparison-extension'
DASHBOARD = REPO + 'docs/DASHBOARD_GUIDE.md'
INVESTMENT = REPO + 'docs/P2_INVESTMENT_API.md'


def arrow(deck: Briefing, start: float, end: float, y: float) -> None:
    wing = end - 5 if start < end else end + 5
    deck.line(start, y, end, y, ORANGE, 1.8)
    deck.line(wing, y - 4, end, y, ORANGE, 1.8)
    deck.line(wing, y + 4, end, y, ORANGE, 1.8)


def cover(deck: Briefing) -> None:
    deck.start()
    deck.text(44, 66, 'RENEWABLES ADVISORY LAB', 14, GREY, bold=True)
    deck.lines(44, 154, 'An advisory toolkit', 'for renewable', 'development', size=42, leading=49, bold=True, width=486)
    deck.rect(44, 311, 56, 4, ORANGE)
    deck.lines(44, 346, 'Codex roles and skills connect market', 'forecasts to project economics.', size=21, leading=29, width=485)
    deck.text(44, 445, 'Six role briefs  ·  Seven skills  ·  Runnable tools', 15, GREY, width=480)
    deck.line(570, 125, 570, 440, ORANGE, 2)
    for y, title, detail in (
        (126, 'Start with a brief', 'Define the decision and the inputs.'),
        (235, 'Run the analysis', 'Forecast prices and model the project.'),
        (344, 'Hand off a reviewed case', 'Save the evidence, assumptions and memo.'),
    ):
        deck.text(600, y, title, 22, bold=True, width=315)
        deck.text(600, y + 36, detail, 16, GREY, width=315)
        if y < 344:
            deck.line(600, y + 78, 915, y + 78, DIVIDER)
    deck.finish([
        'I built an advisory toolkit for renewable development. It packages role briefs, reusable skills, public data references and tools an analyst can run in Codex or through Python and Streamlit.',
        'The tools include ML forecasts of capture prices and a linked energy and finance model for solar development with optional storage.',
        'The workflow takes a defined question, produces a case another analyst can replay, and gives a reviewer enough evidence to check it.',
        f'Toolkit index: {TOOLKIT}',
    ])


def workspace(deck: Briefing) -> None:
    deck.start('Inside the advisory workspace')
    deck.rect(44, 116, 872, 75, INK)
    deck.text(60, 134, 'advisory/AGENTS.md', 23, WHITE, bold=True, width=329)
    deck.text(393, 140, 'Start here for case instructions and routing.', 17, WHITE, width=492)
    for i, (label, path, detail) in enumerate((
        ('Roles', 'agents/<role>/AGENT.md', 'Who owns each part of the work'),
        ('Skills', '.agents/skills/<name>/SKILL.md', 'How to perform recurring tasks'),
        ('Tools', 'tools/', 'Python commands that run the calculations'),
        ('Inputs', 'references/  ·  examples/', 'Public source register and starting briefs'),
    )):
        x = 44 + i % 2 * 446
        y = 211 + i // 2 * 120
        deck.rect(x, y, 426, 104, PANEL)
        deck.text(x + 16, y + 12, label, 20, bold=True)
        deck.text(x + 16, y + 42, path, 16, DARK_ORANGE, width=393)
        deck.text(x + 16, y + 71, detail, 15, width=393)
    deck.text(44, 461, 'Working data stays in data/. Reviewable case runs go in reports/advisory/.', 16, bold=True)
    deck.finish([
        'Open the repo in Codex, point the session to advisory/AGENTS.md and attach or link the brief.',
        'The agents folder defines responsibilities. The .agents/skills folder holds reusable instructions Codex can discover from the advisory workspace.',
        'The tools folder contains executable market and investment commands. References identify sources and examples give a starting case.',
        'Working inputs use data/raw/advisory and data/processed/advisory. The design keeps a separate report run for each case version.',
        f'Toolkit index: {TOOLKIT}', f'Folder and case design: {DESIGN}',
    ], 'Sources · Advisory toolkit README and workflow design')


def org_chart(deck: Briefing) -> None:
    deck.start('Who owns the work')
    deck.text(44, 106, 'The analyst sets the question and approves material changes.', 18, bold=True)

    # Draw the reporting lines before laying down the editable role cards.
    for x1, y1, x2, y2 in (
        (480, 202, 480, 224), (357, 224, 782, 224), (357, 224, 357, 249), (782, 224, 782, 249),
        (357, 318, 357, 349), (118, 349, 595, 349),
        (118, 349, 118, 368), (277, 349, 277, 368), (436, 349, 436, 368), (595, 349, 595, 368),
    ):
        deck.line(x1, y1, x2, y2, GREY, 1.25)
    deck.rect(349, 143, 262, 59, INK)
    deck.text(349, 155, 'Human analyst', 20, WHITE, bold=True, align='center', width=262)
    deck.text(349, 181, 'Brief and approval', 13, WHITE, align='center', width=262)
    for x, w, title, description, fill in (
        (231, 252, 'Case lead', 'Scopes the work and assembles inputs', PALE_ORANGE),
        (649, 266, 'Independent reviewer', 'Checks numbers, assumptions and sources', PANEL),
    ):
        deck.rect(x, 249, w, 69, fill)
        deck.text(x, 260, title, 20, bold=True, align='center', width=w)
        deck.text(x, 289, description, 13, align='center', width=w)
    for i, (title, lines) in enumerate((
        ('Market analyst', ('Prices and', 'generation')),
        ('Finance analyst', ('Cash flow and', 'sensitivities')),
        ('Development analyst', ('Permits and', 'interconnection')),
        ('Presentation lead', ('Decision memo', 'and slides')),
    )):
        x = 44 + i * 159
        deck.rect(x, 368, 148, 81, PANEL)
        deck.text(x, 380, title, 13, bold=True, align='center', width=148)
        deck.lines(x, 402, *lines, size=13, leading=17, align='center', width=148)
    deck.text(493, 264, 'Review findings', 12, GREY, align='center', width=146)
    arrow(deck, 641, 490, 289)
    deck.text(44, 470, 'Pick the relevant roles for each brief. A separate thread can handle review.', 16, bold=True)
    deck.finish([
        'The human analyst sets the decision, approves assumptions and owns delivery.',
        'The case lead selects the specialists the brief needs. Market sets price basis. Finance runs the case. Development checks schedule and permitting. Presentation prepares the memo or deck.',
        'The independent reviewer traces findings to the saved case and sources. The case lead revises the packet and asks the analyst to approve material input changes.',
        'These are six role briefs. The pilot can use them in Codex threads, with handoffs initiated by the analyst.',
        f'Role chart and files: {TOOLKIT}#roles',
    ], 'Source · Advisory toolkit role briefs')


def skill_catalog(deck: Briefing) -> None:
    deck.start('Seven skills guide the work')
    for x, heading, skills in (
        (44, 'ANALYZE A CASE', (
            ('Market analysis', 'Select and explain a price benchmark.'),
            ('Financial modeling', 'Run and interpret solar or storage cases.'),
            ('Permitting research', 'Verify siting, permits and grid status.'),
            ('Investment diligence', 'Check evidence and the decision drivers.'),
        )),
        (490, 'COMMUNICATE AND EXTEND', (
            ('Analyst communication', 'Make a draft concise and evidence-led.'),
            ('MBB slides', 'Build editable exhibits and speaking notes.'),
            ('Create advisory capability', 'Add and test a role, skill or tool.'),
        )),
    ):
        deck.text(x, 122, heading, 13, GREY, bold=True)
        for index, (name, purpose) in enumerate(skills):
            y = 151 + index * 80
            deck.rect(x, y, 426, 67, PALE_ORANGE if name == 'MBB slides' else PANEL)
            deck.text(x + 14, y + 10, name, 18, bold=True, width=398)
            deck.text(x + 14, y + 37, purpose, 15, width=398)
    deck.finish([
        'A skill tells Codex which method to use, what inputs it needs, and how to check the output.',
        'An investment case might start with market analysis and financial modeling, then use investment diligence to flag assumptions that need evidence.',
        'For a memo or a deck, use analyst communication or MBB slides. The extension skill organizes additions around a concrete example request and validation.',
        f'Skill catalog and instructions: {TOOLKIT}#skills',
    ], 'Source · Advisory toolkit skills and role routing')


def workflow(deck: Briefing) -> None:
    deck.start('A brief becomes a reviewed case')
    deck.rect(44, 112, 872, 77, PALE_ORANGE)
    deck.text(59, 124, 'ILLUSTRATIVE BRIEF', 12, DARK_ORANGE, bold=True)
    deck.text(59, 148, 'Screen a California solar project and identify the assumptions to verify.', 18, bold=True)
    for i, (title, detail) in enumerate((
        ('Frame', ('Decision, site,', 'date and scope')),
        ('Assign', ('Market, finance', 'and diligence')),
        ('Run', ('Price path and', 'project cash flow')),
        ('Review', ('Sources, inputs', 'and calculations')),
        ('Deliver', ('Memo, schedules', 'and case file')),
    )):
        x = 44 + i * 177
        deck.rect(x, 226, 164, 118, PALE_ORANGE if title == 'Run' else PANEL)
        deck.text(x + 13, 242, title, 20, bold=True, width=138)
        deck.lines(x + 13, 279, *detail, size=15, leading=22, width=138)
        if i < 4:
            arrow(deck, x + 165, x + 175, 275)
    deck.line(44, 383, 916, 383, DIVIDER)
    deck.text(44, 408, 'If a key input changes', 18, bold=True)
    deck.lines(44, 440, 'Record the new evidence, get analyst approval and rerun the same case.', size=17, width=872)
    deck.finish([
        'Start with a concrete public-data question and choose what the deliverable needs to show, such as how merchant price and permitting timing affect a solar case.',
        'The lead chooses market, finance and diligence tasks. The market input goes into valuation together with project assumptions.',
        'The reviewer checks price basis, source dates, units and cash-flow math. If the analyst approves a different input, save the revision and rerun it.',
        'Hand over the decision memo with the exact case inputs, schedules and sources so another analyst can reproduce it.',
        f'Public starting briefs: {BRIEFS}', f'Case review loop: {DESIGN}#how-the-analyst-works',
    ], 'Sources · Public investment screen brief and advisory workflow design')


def tool_catalog(deck: Briefing, replay_leader: str) -> None:
    deck.start('Tools that do the analysis')
    for x, label in ((58, 'TOOL'), (340, 'WHAT IT PRODUCES'), (730, 'ENTRY POINT')):
        deck.text(x, 115, label, 12, GREY, bold=True)
    for i, (name, output, entry) in enumerate((
        ('ML capture-price forecasts', 'Ranked solar forecasts and wind estimates', 'Streamlit and Python'),
        ('Energy and finance model', 'Solar and storage cash flows, payback, risks', 'Streamlit and Python'),
        ('Market brief', 'Dated capture benchmark, coverage and sources', 'market_brief.py'),
        ('Case replay', 'Recomputed results from a saved case', 'replay_case.py'),
        ('Forecast input tests', 'Dated inputs and matched model comparisons', 'Python CLI'),
        ('Grid Status MCP', 'Market data lookup in Codex', 'Advisory folder'),
    )):
        y = 138 + i * 43
        deck.rect(44, y, 872, 39, PALE_ORANGE if i < 2 else PANEL)
        deck.text(58, y + 8, name, 17, bold=True, width=267)
        deck.text(340, y + 11, output, 15, width=376)
        deck.text(730, y + 11, entry, 14, GREY, width=174)
    deck.text(44, 413, 'Public evidence', 18, bold=True)
    for x, title, detail in (
        (44, 'CAISO, NOAA and EIA', 'Grid, weather and energy outlooks'),
        (340, 'Berkeley Lab and Cambium', 'Benchmarks and modeled scenarios'),
        (644, 'Grid operator and local agencies', 'Queue and permitting records'),
    ):
        deck.line(x, 440, x + 266, 440, DIVIDER)
        deck.text(x, 449, title, 15, bold=True, width=268)
        deck.text(x, 474, detail, 13, GREY, width=268)
    deck.finish([
        'The Streamlit app is the interactive entry point for hourly market data, capture-price models, battery scenarios and project valuation.',
        'The market CLI returns a benchmark and provenance as JSON. The case replay CLI calls the same Python valuation engine as Streamlit.',
        'The forecast input tests compare models on matched dates using archived CAISO outage schedules, EIA outlooks and planned California solar capacity. The separate net-load test needs more forecasts verified by the cutoff.',
        'The toolkit checks next-day price range coverage and replays solar-only battery schedules under hourly price and generation scenarios.',
        f'The advisory forecast tool runs {LABELS[replay_leader]} experimentally alongside the established {LABELS[LIVE_MODEL]} forecast.',
        'In Forecast results, show the strongest solar capture forecasts and open a day to see how hourly price and solar produce the daily estimate.',
        'Grid Status MCP lets the analyst look up market data from Codex after sign-in. Check the publisher, units and date and record them in the case.',
        'CAISO supplies market and generation data. NOAA supplies weather forecasts. Berkeley Lab, ATB and Cambium give benchmark and scenario context.',
        'For a named project the development analyst checks local permitting records and verifies the queue entry with the grid operator.',
        f'Dashboard: {DASHBOARD}', f'Tool commands: {TOOLKIT}#tools', f'Public source register: {DATA}',
        f'EIA outlook archive: {OUTLOOK}', f'EIA planned capacity editions: {CAPACITY_ARCHIVE}',
        f'Forecast ranges and storage replay: {UNCERTAINTY}',
        f'F5 model comparison: {NEURAL_REPLAY}', f'Forecast advisory command: {TOOLKIT}#tools',
    ], 'Sources · Dashboard guide, investment API and advisory data register')


def linked_models(deck: Briefing, evidence: dict, f5: dict) -> None:
    deck.start('From a price forecast to project cash flow')
    deck.text(44, 106, 'The forecast supplies a price assumption. The project case supplies energy and costs.', 17, bold=True)
    for i, (label, detail) in enumerate((
        ('Predict capture', ('ML estimates the price', 'weighted by exports.')),
        ('Choose a price path', ('Next-year estimate or', 'project-year scenarios.')),
        ('Define the asset', ('Enter yield, contracts,', 'costs and financing.')),
        ('Run the valuation', ('Generate annual cash', 'flow and payback.')),
    )):
        x = 44 + i * 222
        deck.rect(x, 147, 206, 117, PALE_ORANGE if i in (0, 3) else PANEL)
        deck.text(x + 13, 163, label, 17, bold=True, width=180)
        deck.lines(x + 13, 204, *detail, size=14, leading=20, width=180)
        if i < 3:
            arrow(deck, x + 207, x + 219, 205)
    deck.line(44, 294, 916, 294, DIVIDER)
    deck.line(454, 321, 454, 468, DIVIDER)
    deck.text(44, 326, 'How the price enters the case', 18, bold=True)
    deck.lines(44, 367, 'Merchant price × uncontracted MWh', 'gives merchant energy sales.', size=17, leading=23, width=386)
    leader = f5['comparison'][0]['model']
    replay_score = next(row for row in f5['periods']['jan_nov']['daily_scores'] if row['model'] == leader)
    deck.rect(44, 414, 385, 78, PALE_ORANGE)
    deck.text(56, 421, f'F5 replay leader · {LABELS[leader]}', 16, bold=True, width=362)
    deck.text(56, 448, f"${replay_score['mae']:.2f}/MWh average error across {replay_score['n']} days", 14, width=362)
    deck.text(56, 470, f'Live benchmark · {LABELS[LIVE_MODEL]}', 12, GREY, width=362)
    deck.text(480, 325, 'Weather helped in the next-day test', 18, bold=True, width=436)
    deck.text(480, 355, 'Average absolute error ($/MWh) · 60 scored days', 13, GREY, width=436)
    for y, label, model, color in (
        (390, 'Past-values XGBoost', 'past_xgb', DIVIDER), (437, 'Weather XGBoost', 'weather_xgb', ORANGE),
    ):
        score = evidence['mae'][model]
        length = score * 14
        deck.text(480, y + 1, label, 13, width=142)
        deck.rect(631, y, length, 21, color)
        deck.text(641 + length, y - 1, f'{score:.2f}', 16, bold=True, width=64)
    deck.finish([
        'Capture price weights hourly wholesale prices by exported energy. The lab uses a CAISO-wide export profile and SP15 hub prices as a regional benchmark.',
        'Use the next-year annual estimate for year one or send the entire selected project-year price path to valuation. The next-day experiment demonstrates the forecasting tool.',
        'The project case uses asset yield, contract share and terms, installed and operating costs, and financing. Multiplying the market price by merchant MWh gives the uncontracted sales revenue.',
        'In the same 60 scored days, the weather XGBoost model averaged $8.54/MWh error versus $10.94 for past-values XGBoost. This was a short test.',
        f'{LABELS[leader]} led the separate F5 retrospective comparison across {replay_score["n"]} days. '
        f'Predict runs the blend experimentally alongside {LABELS[LIVE_MODEL]}.',
        f'Forecast studies: {FORECAST} and {NEURAL_REPLAY}',
        f'Project handoff: {DASHBOARD}', f'Finance API: {INVESTMENT}',
    ], 'Sources · F5 replay · Locked Oct–Nov 2026 weather experiment · Project valuation dashboard')


def close(deck: Briefing) -> None:
    deck.start(background=INK)
    deck.text(44, 78, 'TOOLKIT WALKTHROUGH', 13, WHITE, bold=True)
    deck.lines(44, 158, 'Start with', 'one brief', size=47, leading=52, color=WHITE, bold=True, width=390)
    deck.rect(44, 280, 55, 4, ORANGE)
    deck.lines(44, 316, 'Open the public solar case.', 'Run it. Review it. Explain it.', size=21, leading=29, color=WHITE, width=388)
    deck.line(446, 132, 446, 442, ORANGE, 2)
    deck.text(474, 132, 'What the analyst takes away', 22, WHITE, bold=True, width=438)
    for y, name, purpose in (
        (187, 'investment_case.json', 'Exact inputs and saved results'),
        (247, 'investment_cash_flows.csv', 'Annual energy, sales and cash'),
        (307, 'investment_sensitivities.csv', 'What changes when assumptions move'),
        (367, 'investment_memo.md', 'Decision and diligence questions'),
    ):
        deck.text(474, y, name, 17, WHITE, bold=True, width=438)
        deck.text(474, y + 26, purpose, 14, WHITE, width=438)
    deck.finish([
        'Open advisory/examples/briefs.md, select the public solar brief, and point Codex to advisory/AGENTS.md.',
        'Run the bundled valuation with python -m advisory.tools.replay_case --example --output-dir /tmp/advisory-demo. Use a new output directory for each run.',
        'Open the case JSON and cash-flow CSV side by side. Show where an assumption appears and where its effect can be found. Ask which assumption the listener would verify first.',
        'Independent manual and general-purpose LLM comparisons are the planned benchmark for the toolkit.',
        f'Examples: {BRIEFS}', f'Run commands: {TOOLKIT}#tools',
    ], dark=True)


def sources(deck: Briefing) -> None:
    deck.start('Sources and materials')
    for i, (pages, topic, links) in enumerate((
        ('01–04', 'Toolkit structure', (('Toolkit index', TOOLKIT), ('Design and review loop', DESIGN))),
        ('05, 08', 'Case walkthrough', (('Public starting briefs', BRIEFS), ('Investment API', INVESTMENT))),
        ('06–07', 'Models and tools', (('Dashboard guide', DASHBOARD), ('Weather test', FORECAST), ('Source register', DATA))),
        ('06–07', 'Public inputs', (('CAISO OASIS', PRICES), ('NOAA HRRR', WEATHER), ('Grid Status MCP', GRID_STATUS))),
    )):
        y = 133 + i * 79
        deck.rect(44, y, 872, 64, PANEL)
        deck.text(57, y + 18, pages, 18, DARK_ORANGE, bold=True, width=78)
        deck.text(148, y + 18, topic, 17, bold=True, width=177)
        for x, (name, url) in zip((343, 544, 740), links):
            deck.text(x, y + 20, name, 14, DARK_ORANGE, link=url)
    deck.finish(['Use the links to show a role brief, run the example, or discuss the weather experiment in more depth.'])


def build(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    evidence = json.loads((ROOT / 'reports/m4/evidence.json').read_text())
    f5 = load_summary(ROOT)
    replay_leader = f5['comparison'][0]['model']
    deck = Briefing(output, stem='renewables_advisory_lab', title='An advisory toolkit for renewable development',
                    subject='Codex workflow, roles, skills and modeling tools')
    cover(deck)
    workspace(deck)
    org_chart(deck)
    skill_catalog(deck)
    workflow(deck)
    tool_catalog(deck, replay_leader)
    linked_models(deck, evidence, f5)
    close(deck)
    sources(deck)
    deck.save()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'reports' / 'project')
    build(parser.parse_args().output)
