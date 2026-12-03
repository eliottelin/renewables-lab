"""Render the same editable briefing layout to PowerPoint and PDF."""

from decimal import Decimal
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Pt
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

WIDTH, HEIGHT = 960, 540
INK = '#393A3C'
GREY = '#676767'
DIVIDER = '#D6D6D6'
PANEL = '#F2F2F2'
ORANGE = '#FF6A39'
DARK_ORANGE = '#A93613'
PALE_ORANGE = '#FFF1EB'
WHITE = '#FFFFFF'

SUPPLY = 'https://www.caiso.com/todays-outlook/supply'
PRICES = 'https://www.caiso.com/systems-applications/portals-applications/open-access-same-time-information-system-oasis'
WEATHER = 'https://registry.opendata.aws/noaa-hrrr-pds/'
BERKELEY = 'https://emp.lbl.gov/utility-scale-solar'


class Briefing:
    def __init__(self, output: Path, *, stem='solar_briefing',
                 title='Solar’s wholesale price exposure', subject='Renewables Advisory Lab | Phase 1'):
        self.presentation = Presentation()
        self.presentation.slide_width = Pt(WIDTH)
        self.presentation.slide_height = Pt(HEIGHT)
        self.presentation.core_properties.title = title
        self.presentation.core_properties.subject = subject
        self.presentation.core_properties.author = 'Renewables Advisory Lab'
        self.pdf = Canvas(str(output / f'{stem}.pdf'), pagesize=(WIDTH, HEIGHT), invariant=True)
        self.pdf.setTitle(title)
        self.output = output
        self.stem = stem

    @staticmethod
    def rgb(color):
        return RGBColor.from_string(color.removeprefix('#'))

    def start(self, title=None, background=WHITE):
        self.slide = self.presentation.slides.add_slide(self.presentation.slide_layouts[6])
        self.slide.background.fill.solid()
        self.slide.background.fill.fore_color.rgb = self.rgb(background)
        self.pdf.setFillColor(background)
        self.pdf.rect(0, 0, WIDTH, HEIGHT, stroke=0, fill=1)
        if title:
            self.text(44, 33, title, 35, bold=True)
            self.rect(44, 87, 50, 4, ORANGE)

    def text(self, x, top, content, size=18, color=INK, *, bold=False,
             align='left', width=None, link=None):
        """Single-line native text, checked against its intended space."""
        font = 'Helvetica-Bold' if bold else 'Helvetica'
        measured = stringWidth(content, font, size)
        if width is None:
            width = min(WIDTH-x-1, measured+size*.9)
        if measured > width or x < 0 or x+width > WIDTH or top+size*1.5 > HEIGHT:
            raise ValueError(f'Slide text exceeds its box: {content}')
        box = self.slide.shapes.add_textbox(Pt(x), Pt(top), Pt(width), Pt(size*1.45))
        frame = box.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Pt(0)
        frame.vertical_anchor = MSO_ANCHOR.TOP
        frame.word_wrap = False
        paragraph = frame.paragraphs[0]
        paragraph.alignment = {'left': PP_ALIGN.LEFT, 'center': PP_ALIGN.CENTER, 'right': PP_ALIGN.RIGHT}[align]
        run = paragraph.add_run()
        run.text = content
        run.font.name = 'Arial'
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = self.rgb(color)
        if link:
            run.hyperlink.address = link
            run.font.color.rgb = self.rgb(color)
            run.font.underline = True
        left = x + {'left': 0, 'center': (width-measured)/2, 'right': width-measured}[align]
        self.pdf.setFont(font, size)
        self.pdf.setFillColor(color)
        self.pdf.drawString(left, HEIGHT-top-size, content)
        if link:
            self.pdf.linkURL(link, (left, HEIGHT-top-size-3, left+measured, HEIGHT-top+2))

    def lines(self, x, y, *content, size=18, leading=25, **style):
        for row, line in enumerate(content):
            self.text(x, y+row*leading, line, size, **style)

    def rect(self, x, y, width, height, color):
        if width <= 0 or height <= 0:
            return
        shape = self.slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x), Pt(y), Pt(width), Pt(height))
        shape.fill.solid()
        shape.fill.fore_color.rgb = self.rgb(color)
        shape.line.fill.background()
        self.pdf.setFillColor(color)
        self.pdf.rect(x, HEIGHT-y-height, width, height, stroke=0, fill=1)

    def line(self, x1, y1, x2, y2, color=DIVIDER, weight=1):
        connector = self.slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(x1), Pt(y1), Pt(x2), Pt(y2))
        connector.line.color.rgb = self.rgb(color)
        connector.line.width = Pt(weight)
        self.pdf.setStrokeColor(color)
        self.pdf.setLineWidth(weight)
        self.pdf.line(x1, HEIGHT-y1, x2, HEIGHT-y2)

    def finish(self, notes, source=None, dark=False):
        page = len(self.presentation.slides)
        if source:
            self.text(44, 508, source, 10, GREY, width=830)
        self.text(874, 508, f'{page:02d}', 10, WHITE if dark else GREY, width=42, align='right')
        self.slide.notes_slide.notes_text_frame.text = '\n'.join(
            '• ' + note for note in notes
        )
        self.pdf.showPage()

    def save(self):
        self.presentation.save(self.output / f'{self.stem}.pptx')
        self.pdf.save()


def dollars(value):
    return f'−${abs(value):,.2f}' if value < 0 else f'${value:,.2f}'


def millions(value):
    return f'{dollars(value / Decimal(1_000_000))}M'


def build_deck(output, evidence, scenarios):
    deck = Briefing(output)
    base = scenarios[Decimal('.25')]
    capture = base['june_capture']
    flat = base['june_flat']
    downside = base['april_capture']
    basis = 'CAISO solar export profile and SP15 day-ahead prices'
    gap = flat.price_usd_mwh - capture.price_usd_mwh
    value_gap = flat.gross_energy_value_usd - capture.gross_energy_value_usd
    mae = evidence['mae']
    months = evidence['month_mae']
    low, high = evidence['paired_ci']

    deck.start()
    deck.text(44, 51, 'RENEWABLES ADVISORY LAB  /  PHASE 1', 13, GREY, bold=True)
    deck.lines(44, 153, 'Solar’s wholesale', 'price exposure', size=46, leading=53, bold=True, width=485)
    deck.rect(44, 275, 59, 4, ORANGE)
    deck.lines(44, 314, 'Use capture prices to screen exposure.', 'Keep a simple forecast as the benchmark.',
               size=21, leading=31, width=490)
    deck.line(552, 135, 552, 422, ORANGE, 2)
    deck.text(587, 139, 'June 2025 · SP15 · $/MWh', 17, GREY)
    for y, label, value, color in [
        (197, 'Solar capture price', capture.price_usd_mwh, DARK_ORANGE),
        (312, 'Flat hub average', flat.price_usd_mwh, INK),
    ]:
        deck.text(587, y, dollars(value), 53, color, bold=True)
        deck.text(590, y+69, label, 17)
    deck.finish([
        'Decision: how should a developer screen the price exposure on uncontracted solar output?',
        'Capture price is the average hub price per MWh exported by the solar profile.',
        f'June’s solar capture price was {dollars(capture.price_usd_mwh)} versus {dollars(flat.price_usd_mwh)} for the flat hub average.',
        'Use the price gap to size diligence. The case represents CAISO-wide solar and an SP15 benchmark.',
    ], f'Source: CAISO supply and OASIS · June 2025 · Renewables Lab market analysis {evidence["market_id"]}')

    deck.start('Solar produces in cheaper hours')
    deck.text(44, 105, 'November 30, 2026 · same SP15 day-ahead prices', 18, bold=True)
    plot_left, plot_width = 96, 558
    prices = [row['lmp_usd_per_mwh'] for row in evidence['hours']]
    exports = [row['solar_export_mwh']/1000 for row in evidence['hours']]
    interval = plot_width / len(prices)
    price_min = min(0, (int(min(prices))//20)*20)
    price_max = (int(max(prices))//20+1)*20
    energy_max = (int(max(exports))//5+1)*5
    solar_start = next(i for i, v in enumerate(exports) if v > 0.1)
    solar_end = max(i for i, v in enumerate(exports) if v > 0.1)
    deck.rect(plot_left + interval*solar_start, 151, interval*(solar_end-solar_start+1), 291, PALE_ORANGE)
    to_price_y = lambda v: 286-(v-price_min)/(price_max-price_min)*120
    to_export_y = lambda v: 442-v/energy_max*100
    for y, name, max_width in [(137, 'Hub price ($/MWh)', 280), (315, 'Solar export (thousand MWh per hour)', 370)]:
        deck.text(plot_left, y, name, 14, bold=True, width=max_width)
    for tick in range(price_min, price_max+1, 20):
        y = to_price_y(tick)
        deck.line(plot_left, y, plot_left+plot_width, y, weight=.7)
        deck.text(45, y-6, str(tick), 11, GREY, width=41, align='right')
    for index, (left, right) in enumerate(zip(prices, prices[1:])):
        x = plot_left+(index+.5)*interval
        deck.line(x, to_price_y(left), x+interval, to_price_y(right), INK, 2)
    for tick in range(0, energy_max+1, 5):
        y = to_export_y(tick)
        deck.line(plot_left, y, plot_left+plot_width, y, weight=.7)
        deck.text(45, y-6, str(tick), 11, GREY, width=41, align='right')
    for i, energy in enumerate(exports):
        y = to_export_y(energy)
        deck.rect(plot_left+(i+.17)*interval, y, interval*.66, 442-y, ORANGE)
    for h in (0, 6, 12, 18, 23):
        deck.text(plot_left+(h+.5)*interval-18, 450, f'{h:02d}:00', 11, GREY, width=36, align='center')
    deck.text(320, 469, 'Pacific delivery hour', 11, GREY)
    deck.line(698, 157, 698, 442, ORANGE, 2)
    for top, value, label, color in [
        (176, evidence['day_flat'], 'Equal weight per hour', INK),
        (304, evidence['day_capture'], 'Weight by solar exports', DARK_ORANGE),
    ]:
        deck.text(724, top, f'${value:.2f}', 42, color, bold=True)
        deck.text(725, top+54, label, 16, width=188)
    deck.finish([
        'Both figures average the same 24 prices. The weights account for the difference.',
        'At noon, the price was $21.66/MWh and CAISO-wide solar delivered about 10,614 MWh.',
        'At 7 p.m. the price was $45.99/MWh and observed solar exports were zero.',
        'Solar capture therefore fell below the hourly average. A plant’s own generation and nodal prices would give a different estimate.',
    ], 'Source: CAISO Today’s Outlook supply and OASIS SP15 hourly day-ahead LMP · Nov 30, 2026')

    deck.start('What the price gap costs')
    deck.text(44, 106, f'{capture.capacity_mw_ac:,g} MW AC solar · annualized gross wholesale energy value', 19, bold=True)
    x_positions = (44, 195, 347, 536, 725)
    widths = (151, 152, 189, 189, 191)
    headings = ['Net cap. factor', 'Annual export', 'Apr solar capture', 'Jun solar capture', 'Jun flat average']
    units = ['%', 'MWh', dollars(downside.price_usd_mwh)+'/MWh', dollars(capture.price_usd_mwh)+'/MWh',
             dollars(flat.price_usd_mwh)+'/MWh']
    deck.rect(44, 151, 872, 60, PANEL)
    for x, width, name, unit in zip(x_positions, widths, headings, units):
        deck.text(x, 160, name, 15, bold=True, align='center', width=width)
        deck.text(x, 183, unit, 13, GREY, align='center', width=width)
    for i, (factor, row) in enumerate(scenarios.items()):
        top = 212+i*58
        if factor == Decimal('.25'):
            deck.rect(44, top, 872, 57, PALE_ORANGE)
        row_text = [f'{factor:.0%}', f"{row['june_capture'].annual_export_mwh:,.0f}",
                    *(millions(row[name].gross_energy_value_usd) for name in ('april_capture', 'june_capture', 'june_flat'))]
        for x, width, value in zip(x_positions, widths, row_text):
            deck.text(x, top+14, value, 21, bold=(factor == Decimal('.25')), width=width, align='center')
        deck.line(44, top+57, 916, top+57, weight=.8)
    deck.text(46, 411, millions(value_gap), 34, DARK_ORANGE, bold=True)
    deck.text(251, 420, 'higher using June’s flat price at the same 25% export factor', 16, width=656)
    deck.text(46, 464, 'Monthly prices are stress anchors applied to annual energy. Figures are illustrative.', 13, GREY)
    deck.finish([
        'Net export capacity factor is annual delivered MWh divided by AC nameplate MW times 8,760 hours.',
        f'The 25% case exports {capture.annual_export_mwh:,.0f} MWh. Multiply those MWh by each price to isolate the price effect.',
        f'The June price gap is {dollars(gap)}/MWh, or {millions(value_gap)} at the assumed export volume.',
        'The negative April anchor illustrates signed gross energy value. It is one observed month, with no assumed annual probability.',
        'Actual plant receipts would depend on its hourly profile, settlement points and contract. Costs and non-energy revenues sit outside this screen.',
    ], f'Source: CAISO / Renewables Lab April and June 2025 monthly values · scenario inputs shown above')

    deck.start('Weather helped in one month')
    deck.text(44, 107, f'Average absolute miss ($/MWh) · Oct–Nov 2026 · {evidence["scored_days"]} common days',
              18, bold=True)
    categories = [
        ('Simple forecast', 'simple', INK),
        ('XGBoost · past values', 'past_xgb', '#BDBDBD'),
        ('XGBoost · hourly inputs', 'hourly_xgb', '#BDBDBD'),
        ('XGBoost · daily weather', 'weather_xgb', ORANGE),
    ]
    for i, (name, key, color) in enumerate(categories):
        top = 169+i*53
        deck.text(44, top+3, name, 15, bold=(key=='weather_xgb'), width=209)
        size = mae[key]*30
        deck.rect(255, top, size, 26, color)
        deck.text(266+size, top+2, f'{mae[key]:.2f}', 16, bold=True, width=61)
    deck.line(665, 154, 665, 400, ORANGE, 2)
    deck.text(692, 150, f'{evidence["mae_reduction_pct"]:.0f}% lower', 35, DARK_ORANGE, bold=True)
    deck.text(694, 196, 'pooled error vs. simple', 15, width=200)
    deck.line(693, 232, 915, 232)
    deck.text(694, 242, 'Month', 14, bold=True)
    deck.text(771, 242, 'Weather', 14, bold=True)
    deck.text(864, 242, 'Simple', 14, bold=True)
    for y, label, month in [(279, 'Oct', '2026-10'), (322, 'Nov', '2026-11')]:
        deck.text(694, y, label, 17)
        deck.text(778, y, f'{months[month]["weather_xgb"]:.2f}', 17,
                  DARK_ORANGE if label == 'Oct' else INK, bold=(label=='Oct'))
        deck.text(871, y, f'{months[month]["simple"]:.2f}', 17, bold=(label=='Nov'))
    ci = f'{low:+.2f} to {high:+.2f}'.replace('-', '−')
    deck.lines(44, 419, f'95% interval for error reduction: {ci} $/MWh.',
               'The evidence supports continued testing alongside the simple forecast.',
               size=16, leading=26)
    deck.finish([
        'Evaluate daily solar capture forecasts on the same 60 observed days. Lower average absolute error is better.',
        'The simple forecast averages the latest eligible capture price and the value seven days earlier, with the latest as fallback.',
        'The preselected daily weather model improved the pooled mean, then fell behind the baseline in November.',
        'The seven-day paired block-bootstrap interval includes zero. Two months and archived actual-data publication assumptions limit inference.',
        'Weather inputs came from the original 12 UTC HRRR forecast, with publication checked against 08:00 Pacific on the day before delivery.',
    ], f'Source: locked M3 weather experiment {evidence["model_experiment_id"]} · Oct–Nov 2026 · NOAA HRRR')

    deck.start('What to check before pricing exposure')
    deck.text(44, 106, 'Decision for a solar developer with uncontracted output', 18, bold=True)
    columns = [44, 274, 591]
    for x, header in zip(columns, ('Question', 'Use the evidence', 'Diligence before a decision')):
        deck.text(x, 160, header, 15, DARK_ORANGE, bold=True, width=325)
    checks = [
        ('How much value does', 'production timing capture?', 'Start with solar-weighted prices', 'and a low-price stress case.',
         'Match site-level hourly exports', 'to nodal and hub settlement prices.'),
        ('What exposure remains', 'under an offtake contract?', 'Vary export volume and price', 'to see which assumption dominates.',
         'Check contracted volume, pricing,', 'negative-price terms and basis.'),
        ('Is weather ML useful', 'for day-ahead monitoring?', 'Track the simple benchmark', 'alongside weather XGBoost.',
         'Save forecasts at issuance and', 'compare errors across seasons.'),
    ]
    for i, check in enumerate(checks):
        top = 192+i*92
        deck.line(44, top, 916, top)
        deck.lines(columns[0], top+17, *check[:2], size=16, leading=23, width=217, bold=True)
        deck.lines(columns[1], top+17, *check[2:4], size=16, leading=23, width=309)
        deck.lines(columns[2], top+17, *check[4:], size=16, leading=23, width=325)
    deck.line(44, 468, 916, 468)
    deck.finish([
        'This is a screening sequence, with contract and investment conclusions dependent on project inputs.',
        'Start with the hourly site profile. Get an estimate of curtailment and use the price series at the settlement point.',
        'Basis is the difference between the price at the project’s node and the reference hub. Read the actual offtake terms.',
        'If commercial coverage or the downside cannot be assessed, defer the decision until those inputs are available.',
        'For ML, use the saved simple forecast as the comparator and score a prospective record over further seasons.',
    ], 'Evidence: Renewables Lab M2–M4 · External context: Berkeley Lab, U.S. Utility-Scale Solar, 2026 edition')

    deck.start(background=INK)
    deck.rect(44, 177, 64, 4, ORANGE)
    deck.lines(44, 215, 'Which hours expose', 'the project to downside?', size=48, leading=57, color=WHITE,
               bold=True, width=820)
    deck.text(47, 365, 'Start with the project’s hourly output and settlement price.', 20, WHITE, width=845)
    deck.finish([
        'Invite the audience to name the hours or months they would examine first.',
        'Ask what hourly field or contract term would change the screen most.',
        'Open the dashboard and follow the five-minute presenter brief if using the live demonstration.',
    ], dark=True)

    deck.start('Sources and methods')
    reference_groups = [
        (125, 'Slides 1–3  /  Historical market evidence', [('CAISO Today’s Outlook supply', SUPPLY), ('CAISO OASIS market data', PRICES)],
         'Project files: M2_FINDINGS.md, DATA_METHOD.md, and M4 hourly_example.csv.'),
        (242, 'Slide 4  /  Forecasting evidence', [('NOAA HRRR original forecast archive', WEATHER)],
         'Project files: M3_WEATHER_PROTOCOL.md and M3_WEATHER_FINDINGS.md.'),
        (351, 'Slide 5  /  Commercial diligence context', [('Berkeley Lab · U.S. Utility-Scale Solar, 2026 edition', BERKELEY)],
         'Scenario assumptions and project definitions: docs/M4_DELIVERABLES.md.'),
    ]
    for y, name, links, local in reference_groups:
        deck.text(44, y, name, 19, bold=True)
        for i, (label, url) in enumerate(links):
            deck.text(45+i*332, y+37, label, 16, DARK_ORANGE, link=url)
        deck.text(45, y+69, local, 14, GREY)
        deck.line(44, y+105, 916, y+105, weight=.8)
    deck.finish(['Use these links for the original data and the context cited on the preceding slides.',
                 'The deliverables guide lists the exact artifact IDs and offline rebuild commands.'])
    deck.save()
