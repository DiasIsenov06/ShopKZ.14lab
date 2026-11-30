"""Build the Kazakh Practice 10 PDF from authored text and recorded evidence.

Usage:
    python -s lab10/tools/build_pdf.py
    python -s lab10/tools/build_pdf.py --output lab10/report.pdf

This script does not execute tests or infer passing results. A human manual
checklist remains unexecuted even when a corresponding automated test passes.
Run the required artifact-operation marker before invoking this authoring step.
"""

import argparse
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
    Table,
)


LAB_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = LAB_DIR.parent
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_X = 15 * mm
MARGIN_TOP = 19 * mm
MARGIN_BOTTOM = 17 * mm
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN_X
INK = colors.HexColor('#17342e')
GREEN = colors.HexColor('#215b4b')
MUTED = colors.HexColor('#58716a')
LINE = colors.HexColor('#d8e1dc')
SOFT = colors.HexColor('#f0f5f1')
WARNING = colors.HexColor('#fbf8ee')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def items(value):
    return value if isinstance(value, list) else []


def plain(value):
    if value is None:
        return ''
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def clean(value):
    # Use ordinary hyphens in the exported document while preserving Kazakh.
    return plain(value).replace('\u2011', '-').replace('\u2013', '-').replace('\u2014', '-')


def xml(value):
    return escape(clean(value)).replace('\n', '<br/>')


def register_fonts():
    font_dir = Path('C:/Windows/Fonts')
    for name, filename in [('Arial', 'arial.ttf'), ('Arial-Bold', 'arialbd.ttf')]:
        font_path = font_dir / filename
        if not font_path.is_file():
            raise FileNotFoundError(f'Required Kazakh-capable font missing: {font_path}')
        pdfmetrics.registerFont(TTFont(name, str(font_path)))
    pdfmetrics.registerFontFamily('Arial', normal='Arial', bold='Arial-Bold', italic='Arial', boldItalic='Arial-Bold')
    mono_path = font_dir / 'consola.ttf'
    if mono_path.is_file():
        pdfmetrics.registerFont(TTFont('Consolas', str(mono_path)))
        return 'Consolas'
    return 'Arial'


def make_styles(mono_font):
    base = getSampleStyleSheet()
    styles = {}
    definitions = {
        'Body': dict(fontName='Arial', fontSize=9.2, leading=13, textColor=INK, spaceAfter=7, wordWrap='CJK'),
        'Small': dict(fontName='Arial', fontSize=8.1, leading=11, textColor=MUTED, spaceAfter=5, wordWrap='CJK'),
        'Notice': dict(fontName='Arial', fontSize=8.8, leading=12.5, textColor=INK, backColor=WARNING, borderPadding=9, spaceBefore=5, spaceAfter=12, wordWrap='CJK'),
        'H1': dict(fontName='Arial-Bold', fontSize=17, leading=22, textColor=INK, spaceBefore=14, spaceAfter=11, keepWithNext=True, wordWrap='CJK'),
        'H2': dict(fontName='Arial-Bold', fontSize=11, leading=15, textColor=GREEN, spaceBefore=10, spaceAfter=7, keepWithNext=True, wordWrap='CJK'),
        'Cell': dict(fontName='Arial', fontSize=8.1, leading=11.1, textColor=INK, wordWrap='CJK'),
        'CellSmall': dict(fontName='Arial', fontSize=7.4, leading=10, textColor=INK, wordWrap='CJK'),
        'CellLabel': dict(fontName='Arial-Bold', fontSize=8.1, leading=11.1, textColor=GREEN, wordWrap='CJK'),
        'Header': dict(fontName='Arial-Bold', fontSize=8, leading=10.5, textColor=colors.white, wordWrap='CJK'),
        'Code': dict(fontName=mono_font, fontSize=7.1, leading=10, textColor=INK, wordWrap='CJK'),
        'CodeBlock': dict(fontName=mono_font, fontSize=7.7, leading=10.6, textColor=INK, backColor=SOFT, borderPadding=9, spaceBefore=4, spaceAfter=11, wordWrap='CJK'),
        'Caption': dict(fontName='Arial', fontSize=8.2, leading=11.4, textColor=GREEN, alignment=TA_CENTER, spaceBefore=7, spaceAfter=12, wordWrap='CJK'),
        'CoverTitle': dict(fontName='Arial-Bold', fontSize=28, leading=35, textColor=INK, spaceAfter=18, wordWrap='CJK'),
        'CoverSubtitle': dict(fontName='Arial', fontSize=16, leading=23, textColor=GREEN, spaceAfter=20, wordWrap='CJK'),
        'CoverFields': dict(fontName='Arial', fontSize=12, leading=27, textColor=INK, wordWrap='CJK'),
        'Eyebrow': dict(fontName='Arial-Bold', fontSize=10, leading=14, textColor=GREEN, spaceAfter=14, wordWrap='CJK'),
    }
    for name, options in definitions.items():
        styles[name] = ParagraphStyle(name, parent=base['Normal'], **options)
    return styles


class ReportBuilder:
    def __init__(self, content, summary, styles):
        self.content = content
        self.summary = summary
        self.styles = styles
        self.story = []
        self.included_screenshots = []

    def p(self, value, style='Body'):
        return Paragraph(xml(value), self.styles[style])

    def paragraphs(self, values, style='Body'):
        values = values if isinstance(values, list) else [values]
        self.story.extend(self.p(value, style) for value in values if plain(value))

    def heading(self, text, level=1):
        self.story.append(self.p(text, 'H1' if level == 1 else 'H2'))

    def numbered(self, values):
        for number, value in enumerate(items(values), 1):
            self.story.append(self.p(f'{number}. {plain(value)}'))

    def table(self, headers, rows, fractions=None, small=False):
        if not rows:
            return self.p('Нақты дерек тіркелмеген.', 'Notice')
        fractions = fractions or [1 / len(headers)] * len(headers)
        if not math.isclose(sum(fractions), 1.0, abs_tol=0.001):
            raise ValueError('Table column widths must sum to 1')
        cell_style = 'CellSmall' if small else 'Cell'
        data = [[self.p(header, 'Header') for header in headers]]
        for row in rows:
            data.append([cell if isinstance(cell, Paragraph) else self.p(cell, cell_style) for cell in row])
        result = LongTable(data, colWidths=[CONTENT_WIDTH * part for part in fractions], repeatRows=1, hAlign='LEFT', splitByRow=1, splitInRow=0)
        result.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), GREEN),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f7f9f7')]),
            ('GRID', (0, 0), (-1, -1), 0.4, LINE),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 7),
            ('RIGHTPADDING', (0, 0), (-1, -1), 7),
            ('TOPPADDING', (0, 0), (-1, 0), 7),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 7),
            ('TOPPADDING', (0, 1), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
        ]))
        result.spaceAfter = 11
        return result

    def key_values(self, values):
        return self.table(['Өріс', 'Мазмұны'], [[self.p(key, 'CellLabel'), value] for key, value in values], [.25, .75])

    @staticmethod
    def references(value):
        if isinstance(value, list):
            return '\n'.join(ReportBuilder.references(part) for part in value)
        if isinstance(value, dict):
            for key in ['path', 'log', 'json', 'report', 'url']:
                if value.get(key):
                    return plain(value[key])
        return plain(value) or 'Тіркелмеген'

    def manual_note(self):
        return self.p('Адамның қолмен тексеруі орындалмаған. Чек-листтің фактілік нәтижесі мен статусы сол күйінде сақталады. Автоматты нәтиже адамның қолмен орындаған тексеруі ретінде берілмейді.', 'Notice')

    def cover(self):
        self.story.append(HRFlowable(width=CONTENT_WIDTH, thickness=5, color=GREEN, spaceAfter=22))
        self.paragraphs('ПРАКТИКАЛЫҚ ЖҰМЫС / БАҒДАРЛАМАЛЫҚ ҚАМТАМАСЫЗ ЕТУДІ ТЕСТІЛЕУ', 'Eyebrow')
        self.story.append(Spacer(1, 55))
        self.paragraphs('SHOPKZ / №10', 'Eyebrow')
        self.paragraphs(self.content.get('title'), 'CoverTitle')
        self.paragraphs(self.content.get('subtitle'), 'CoverSubtitle')
        self.story.append(Spacer(1, 35))
        self.paragraphs('\n'.join(items(self.content.get('titleFields'))), 'CoverFields')
        self.story.append(Spacer(1, 70))
        self.story.append(HRFlowable(width=CONTENT_WIDTH, thickness=0.7, color=LINE, spaceAfter=12))
        self.paragraphs(f"Жоба: ShopKZ интернет-дүкені\nҚұрастырылған уақыт: {plain(self.summary.get('generatedAt')) or 'Тіркелмеген'}\nНегіз: downloadPdfUmkd.pdf, 48-50-беттер", 'Small')
        self.story.append(PageBreak())

    def contents(self):
        self.heading('Мазмұны')
        sections = [
            '1. Тақырып, мақсат, ShopKZ және орта',
            '2. UI элементтері және орнықты locator',
            '3. Қолмен орындалатын 26 тест-кейс',
            '4. Автоматтандырылған тесттердің құрылымы',
            '5. Нақты іске қосу нәтижелері',
            '6. Responsive және cross-browser нәтижелері',
            '7. Скриншоттар және көрінетін күйдің дәлелі',
            '8. Failed Test, түзету, retest және regression',
            '9. Manual және automated UI testing салыстыру',
            '10. Әдістемедегі 20 тапсырманың сәйкестігі',
            '11. 20 бақылау сұрағына жауап',
            '12. Қорытынды және қалған шектеулер',
            '13. Пайдаланылған дереккөздер',
        ]
        self.paragraphs(sections)
        self.story.append(Spacer(1, 14))
        self.story.append(self.manual_note())
        self.story.append(PageBreak())

    def scope(self):
        self.heading('1. Тақырып, мақсат, ShopKZ және орта')
        self.paragraphs(self.content.get('sourceLimitation'), 'Notice')
        self.paragraphs(items(self.content.get('introduction')))
        self.heading('Нақты тіркелген орта', 2)
        self.story.append(self.table(['Параметр', 'Мән'], list((self.summary.get('environment') or {}).items()), [.25, .75]))

    def elements(self):
        self.heading('2. UI элементтері және орнықты locator')
        elements = items(self.content.get('elements'))
        self.paragraphs(f'Бастапқы кодтағы {len(elements)} нақты UI элементі. Интерфейстегі орыс тіліндегі атаулар өзгеріссіз сақталған.')
        rows = [[entry.get('id'), entry.get('name'), entry.get('purpose'), entry.get('state'), self.p(entry.get('locator'), 'Code')] for entry in elements]
        self.story.append(self.table(['ID', 'Элемент', 'Мақсаты', 'Бет / күй', 'Locator'], rows, [.08, .15, .19, .15, .43], small=True))
        self.paragraphs(self.content.get('locatorNote'), 'Small')

    def manual_cases(self):
        cases = items(self.content.get('cases'))
        self.heading(f'3. Қолмен орындалатын {len(cases)} тест-кейс')
        self.story.append(self.manual_note())
        self.paragraphs('Толық тасымалданатын кестелер: lab10/test-cases.csv және lab10/test-cases.json.', 'Small')
        case_results = self.summary.get('caseResults') or {}
        for entry in cases:
            observation = case_results.get(entry.get('id')) or case_results.get(entry.get('automation'))
            if isinstance(observation, dict):
                observation_text = ': '.join(plain(observation.get(key)) for key in ['status', 'details'] if observation.get(key))
                if observation.get('evidence'):
                    observation_text += '\n' + self.references(observation['evidence'])
            else:
                observation_text = plain(observation) or 'Жеке автоматты қорытынды берілмеген; нақты іске қосу нәтижесін қараңыз.'
            steps = '\n'.join(f'{index}. {plain(step)}' for index, step in enumerate(items(entry.get('steps')), 1))
            table = self.key_values([
                ('Алдын ала шарттар', entry.get('preconditions')),
                ('Деректер', entry.get('data')),
                ('Қадамдар', steps),
                ('Күтілетін нәтиже', entry.get('expected')),
                ('Адамның фактілік нәтижесі', entry.get('actual') or 'Адам орындамаған.'),
                ('Адам тексеруінің статусы', entry.get('status') or 'Орындалмаған'),
                ('Автоматтандыруға сәйкестік', entry.get('automation')),
                ('Автоматты бақылау (бөлек)', observation_text),
            ])
            self.story.append(KeepTogether([self.p(f"{entry.get('id')}. {entry.get('title')}", 'H2'), table]))

    def automation(self):
        self.heading('4. Автоматтандырылған тесттердің құрылымы')
        self.paragraphs(items(self.content.get('automationDesign')))
        for key, title in [('login', 'Login: қысқа мысал'), ('search', 'Search: қысқа мысал')]:
            self.heading(title, 2)
            self.paragraphs((self.content.get('examples') or {}).get(key), 'CodeBlock')
        self.paragraphs('Толық орындалатын сценарийлер: tests/e2e. Қайта іске қосу командалары: lab10/README.md.', 'Small')

    def results(self):
        self.heading('5. Нақты іске қосу нәтижелері')
        self.paragraphs('Тек осы жұмыс үшін орындалған жаңа тексерулер берілген. Алғашқы failed, retest және regression сандары біріктіріліп, бір сәтті жиынтық ретінде көрсетілмейді. Skipped немесе іске қосылмаған тест passed болып саналмайды.')
        self.heading('Командалық тексерулер', 2)
        rows = []
        for entry in items(self.summary.get('commands')):
            duration = entry.get('durationMs')
            duration_text = f'{duration / 1000:.2f} s' if isinstance(duration, (float, int)) else 'Тіркелмеген'
            rows.append([entry.get('label'), self.p(entry.get('command'), 'Code'), f"EXIT {entry['exitCode']}" if entry.get('exitCode') is not None else 'Тіркелмеген', duration_text, self.references(entry.get('log'))])
        self.story.append(self.table(['Кезең', 'Команда', 'Exit', 'Уақыт', 'Журнал'], rows, [.15, .33, .08, .09, .35], small=True))
        self.heading('Playwright іске қосулары', 2)
        rows = []
        for run in items(self.summary.get('runs')):
            stats = run.get('stats') or {}
            rows.append([run.get('id'), run.get('phase'), stats.get('passed'), stats.get('failed'), stats.get('skipped'), self.references(run.get('report')) + '\n' + self.references(run.get('json'))])
        self.story.append(self.table(['Run', 'Кезең', 'Passed', 'Failed', 'Skipped', 'HTML / JSON дәлелі'], rows, [.13, .17, .10, .10, .10, .40], small=True))

    def compatibility(self):
        self.heading('6. Responsive және cross-browser нәтижелері')
        self.paragraphs('Қозғалтқыш пен брендтік браузер ажыратылады. Chromium іске қосуы Google Chrome не Microsoft Edge іске қосуы деп саналмайды. WebKit нақты Safari құрылғыларындағы толық тексеруді алмастырмайды. Қолда бар браузерлер мен орта шектеулері төменде нақты жазылады.')
        rows = []
        for run in items(self.summary.get('runs')):
            for project in items(run.get('projects')):
                rows.append([run.get('id'), project.get('name'), project.get('engine') or project.get('name'), project.get('passed'), project.get('failed'), project.get('skipped')])
        for project in items(self.summary.get('projects')):
            rows.append([project.get('run') or '-', project.get('name'), project.get('engine') or project.get('name'), project.get('passed'), project.get('failed'), project.get('skipped')])
        self.story.append(self.table(['Run', 'Жоба', 'Қозғалтқыш', 'Passed', 'Failed', 'Skipped'], rows, [.17, .22, .22, .13, .13, .13], small=True))
        self.heading('Responsive: 360, 390, 768, 1024, 1440 px', 2)
        self.paragraphs('Көлденең скроллмен бірге іздеу, батырмалар, кіру/тіркелу формалары, себет және мобильді сүзгі әрекеттері тексеріледі.')
        rows = [[entry.get('width'), entry.get('engine') or entry.get('project'), entry.get('status'), entry.get('details'), self.references(entry.get('evidence'))] for entry in items(self.summary.get('responsive'))]
        self.story.append(self.table(['Ені, px', 'Қозғалтқыш', 'Статус', 'Нақты байқау', 'Дәлел'], rows, [.08, .16, .13, .34, .29], small=True))

    @staticmethod
    def resolve_evidence(raw_path):
        path = Path(plain(raw_path))
        if path.is_absolute():
            return path
        normalized = plain(raw_path).replace('\\', '/')
        return PROJECT_DIR / normalized if normalized.startswith('lab10/') else LAB_DIR / normalized

    def screenshots(self):
        self.heading('7. Скриншоттар және көрінетін күйдің дәлелі')
        self.paragraphs('Жаңа автоматты сценарийлерден алынған суреттер. Кадрлар қиылмайды, пропорциясы сақталады. Скриншот жеке өзі бүкіл сценарийдің өткенін дәлелдемейді; оны JSON/HTML нәтижесімен бірге қарау керек.')
        screenshots = items(self.summary.get('screenshots'))
        if not screenshots:
            self.paragraphs('Жаңа скриншоттар тіркелмеген.', 'Notice')
        for index, entry in enumerate(screenshots, 1):
            image_path = self.resolve_evidence(entry.get('path'))
            caption = entry.get('caption') or entry.get('path') or f'Screenshot {index}'
            if not image_path.is_file():
                self.paragraphs(f'{index}-сурет. {caption}\nФайл қолжетімсіз; сурет дәлел ретінде көрсетілмейді.', 'Notice')
                continue
            with PILImage.open(image_path) as picture:
                width, height = picture.size
            blank_failure = entry.get('runId') == '01-before'
            scale = min(CONTENT_WIDTH / width, (100 if blank_failure else 380) / height)
            figure = Image(str(image_path), width=width * scale, height=height * scale)
            figure.hAlign = 'CENTER'
            if blank_failure:
                figure = Table([[figure]], colWidths=[CONTENT_WIDTH], style=TableStyle([
                    ('BOX', (0, 0), (-1, -1), 0.6, LINE),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('TOPPADDING', (0, 0), (-1, -1), 8),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ]))
            self.story.append(KeepTogether([Spacer(1, 8), figure, self.p(f'{index}-сурет. {caption}\n{entry.get("path")}', 'Caption')]))
            self.included_screenshots.append(str(image_path))

    def failures(self):
        self.heading('8. Failed Test, түзету, retest және regression')
        defects = items(self.summary.get('defects'))
        if not defects:
            self.paragraphs('Summary ішінде нақты ақау тіркелмеген. Бұл барлық тексеру өткенін білдірмейді; іске қосу нәтижесін бөлек қараңыз.', 'Notice')
        for entry in defects:
            self.heading(f"{entry.get('id')}. {entry.get('title')}", 2)
            steps = entry.get('steps')
            if isinstance(steps, list):
                steps = '\n'.join(f'{index}. {plain(step)}' for index, step in enumerate(steps, 1))
            self.story.append(self.key_values([
                ('Санаты / маңыздылығы', f"{plain(entry.get('type'))} / {plain(entry.get('severity'))}"),
                ('Қайталау қадамдары', steps),
                ('Күтілетін нәтиже', entry.get('expected')),
                ('Нақты нәтиже (дейін)', entry.get('actual')),
                ('Себеп', entry.get('cause')),
                ('Түзету', entry.get('fix') or entry.get('resolution')),
                ('Өзгерген файлдар', self.references(entry.get('files'))),
                ('Дейінгі дәлел', self.references(entry.get('before'))),
                ('Кейінгі дәлел / retest', self.references(entry.get('after'))),
                ('Статус', entry.get('status')),
            ]))
        self.heading('Талдаудың жалпы тәртібі', 2)
        self.numbered(self.content.get('failureAnalysisProcedure'))

    def comparison(self):
        self.heading('9. Manual және automated UI testing салыстыру')
        self.story.append(self.manual_note())
        rows = [[entry.get('scenario'), entry.get('manual'), entry.get('automated'), entry.get('difference')] for entry in items(self.content.get('comparison'))]
        self.story.append(self.table(['Сценарий', 'Адамның қолмен тексеруі', 'Автоматтандыру', 'Айырмашылығы'], rows, [.15, .27, .29, .29], small=True))
        self.paragraphs(self.content.get('comparisonNote'))

    def mapping(self):
        self.heading('10. Әдістемедегі 20 тапсырманың сәйкестігі')
        self.paragraphs(self.content.get('tasksTitle'), 'Small')
        self.paragraphs('Нөмірлер әдістеменің нақты ретімен берілген. Файлдың бар болуы тесттің өткенін білдірмейді; passed/failed қорытындысы жаңа іске қосу журналынан алынады.')
        rows = [[entry.get('id'), entry.get('requirement'), entry.get('evidence')] for entry in items(self.content.get('tasks'))]
        self.story.append(self.table(['№', 'Әдістемедегі тапсырма', 'Файл / тексеру / есеп бөлімі'], rows, [.06, .39, .55]))

    def questions(self):
        self.heading('11. 20 бақылау сұрағына жауап')
        self.paragraphs(self.content.get('questionsTitle'), 'Small')
        for entry in items(self.content.get('questions')):
            self.story.append(KeepTogether([self.p(f"{entry.get('id')}. {entry.get('question')}", 'H2'), self.p(entry.get('answer'))]))

    def conclusion(self):
        self.heading('12. Қорытынды және қалған шектеулер')
        self.paragraphs(items(self.content.get('conclusions')))
        self.heading('Нақты шектеулер', 2)
        limitations = items(self.summary.get('limitations'))
        self.numbered(limitations or ['Қосымша шектеулер тіркелмеген; адамның қолмен тексеруі орындалмаған күйінде қалады.'])
        self.heading('Өзгертілген файлдар', 2)
        self.paragraphs(items(self.summary.get('changedFiles')), 'Code')
        self.paragraphs('Қайта іске қосу: lab10/README.md. Қорғауға қысқа түсіндіру: lab10/DEFENSE_RU.txt.', 'Small')

    def sources(self):
        self.heading('13. Пайдаланылған дереккөздер')
        rows = [[entry.get('title'), self.p(entry.get('url') or entry.get('path'), 'Code'), entry.get('note')] for entry in items(self.content.get('sources'))]
        self.story.append(self.table(['Дереккөз', 'Файл / орын', 'Қолданылуы'], rows, [.22, .39, .39], small=True))
        for source in items(self.summary.get('sources')):
            self.paragraphs(f"{plain(source.get('title'))}: {plain(source.get('url'))}\n{plain(source.get('note'))}", 'Small')
        self.paragraphs('Әдістеме мәтіні: lab10/methodical-text.txt. Нақты орындалу дәлелдері: lab10/logs және lab10/runs ішіндегі жаңа журналдар, JSON/HTML есептері, screenshot және trace.', 'Small')

    def build_story(self):
        for method in [self.cover, self.contents, self.scope, self.elements, self.manual_cases, self.automation, self.results, self.compatibility, self.screenshots, self.failures, self.comparison, self.mapping, self.questions, self.conclusion, self.sources]:
            method()
        return self.story


def decorate_page(canvas, doc):
    canvas.saveState()
    if doc.page > 1:
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(MARGIN_X, PAGE_HEIGHT - 13 * mm, PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 13 * mm)
        canvas.setFont('Arial', 7.6)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN_X, PAGE_HEIGHT - 10.5 * mm, 'ShopKZ / №10 практикалық жұмыс / Web-қосымшаларды тестілеу')
    canvas.setStrokeColor(LINE)
    canvas.line(MARGIN_X, 12.7 * mm, PAGE_WIDTH - MARGIN_X, 12.7 * mm)
    canvas.setFont('Arial', 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN_X, 8.8 * mm, 'Нақты автоматты нәтижелер және бөлек қолмен тексеру чек-листі')
    canvas.drawRightString(PAGE_WIDTH - MARGIN_X, 8.8 * mm, str(doc.page))
    canvas.restoreState()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=LAB_DIR / 'report.pdf')
    args = parser.parse_args()
    content = read_json(LAB_DIR / 'content.json')
    summary_path = LAB_DIR / 'results-summary.json'
    if not summary_path.is_file():
        raise FileNotFoundError('results-summary.json is required; do not publish a PDF with invented or pending results.')
    summary = read_json(summary_path)
    for key, expected_count in [('elements', 25), ('cases', 26), ('tasks', 20), ('questions', 20)]:
        actual_count = len(items(content.get(key)))
        if actual_count != expected_count:
            raise ValueError(f'{key}: expected {expected_count}, got {actual_count}')
    mono_font = register_fonts()
    report = ReportBuilder(content, summary, make_styles(mono_font))
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(output), pagesize=A4, rightMargin=MARGIN_X, leftMargin=MARGIN_X, topMargin=MARGIN_TOP, bottomMargin=MARGIN_BOTTOM, title=clean(content.get('title')), author='ShopKZ / Практикалық жұмыс №10', subject='Web-қосымшаларды тестілеу', pageCompression=1)
    document.build(report.build_story(), onFirstPage=decorate_page, onLaterPages=decorate_page)
    from pypdf import PdfReader
    reader = PdfReader(str(output))
    print(json.dumps({'pdf': str(output), 'pages': len(reader.pages), 'elements': len(content['elements']), 'manualCases': len(content['cases']), 'tasks': len(content['tasks']), 'questions': len(content['questions']), 'runs': len(items(summary.get('runs'))), 'screenshotsIncluded': len(report.included_screenshots), 'bytes': output.stat().st_size}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
