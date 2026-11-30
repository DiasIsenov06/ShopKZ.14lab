"""Create the complete Kazakh Word report with every real PNG attachment.

Run with the authoritative bundled Python after the required DOCX marker.
This builder does not execute tests or claim that Word rendering occurred.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import textwrap
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image, ImageStat
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from lxml import etree

LAB = Path(__file__).resolve().parents[1]
PROJECT = LAB.parent
FONT = 'Arial'
BLACK = RGBColor(0, 0, 0)
BLUE = '203864'
GRAY = 'D9D9D9'
PALE = 'F2F4F7'
BODY_WIDTH = 7.0
MANIFEST_VERSION = 1


def read(name):
    return json.loads((LAB / name).read_text(encoding='utf-8-sig'))


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def text(value):
    if value is None:
        return ''
    if isinstance(value, list):
        return '\n'.join(text(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def font(run, size=None, bold=None, family=FONT):
    run.font.name = family
    run.font.color.rgb = BLACK
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn('w:rFonts'))
    if rfonts is None:
        rfonts = OxmlElement('w:rFonts')
        rpr.insert(0, rfonts)
    for key in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
        rfonts.set(qn('w:' + key), family)
    lang = rpr.find(qn('w:lang'))
    if lang is None:
        lang = OxmlElement('w:lang')
        rpr.append(lang)
    lang.set(qn('w:val'), 'kk-KZ')
    return run


def row_no_split(row):
    trpr = row._tr.get_or_add_trPr()
    value = OxmlElement('w:cantSplit')
    trpr.append(value)


def cell_fill(cell, color):
    tcpr = cell._tc.get_or_add_tcPr()
    fill = OxmlElement('w:shd')
    fill.set(qn('w:fill'), color)
    tcpr.append(fill)


def set_cell_margins(cell):
    tcpr = cell._tc.get_or_add_tcPr()
    margins = OxmlElement('w:tcMar')
    for edge, twips in [('top', 85), ('left', 100), ('bottom', 85), ('right', 100)]:
        element = OxmlElement('w:' + edge)
        element.set(qn('w:w'), str(twips))
        element.set(qn('w:type'), 'dxa')
        margins.append(element)
    tcpr.append(margins)


def borders(table):
    props = table._tbl.tblPr
    value = props.find(qn('w:tblBorders'))
    if value is not None:
        props.remove(value)
    value = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        item = OxmlElement('w:' + edge)
        item.set(qn('w:val'), 'single')
        item.set(qn('w:sz'), '5')
        item.set(qn('w:color'), GRAY)
        value.append(item)
    props.append(value)


def add_page_field(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(paragraph.add_run('Бет '), 9)
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'), 'PAGE')
    run = OxmlElement('w:r')
    rpr = OxmlElement('w:rPr')
    size = OxmlElement('w:sz')
    size.set(qn('w:val'), '18')
    rpr.append(size)
    run.append(rpr)
    contents = OxmlElement('w:t')
    contents.text = '1'
    run.append(contents)
    field.append(run)
    paragraph._p.append(field)


def picture_border(inline):
    sppr = inline._inline.xpath('.//pic:spPr')[0]
    line = OxmlElement('a:ln')
    line.set('w', '12700')
    fill = OxmlElement('a:solidFill')
    color = OxmlElement('a:srgbClr')
    color.set('val', GRAY)
    fill.append(color)
    line.append(fill)
    sppr.append(line)


class Builder:
    def __init__(self, c, teacher, summary, screenshots):
        self.c, self.t, self.s, self.m = c, teacher, summary, screenshots
        self.doc = Document()
        self.parts = []
        self.assets = LAB / 'word-assets'
        self.assets.mkdir(exist_ok=True)
        self.setup()

    def setup(self):
        section = self.doc.sections[0]
        section.page_width, section.page_height = Inches(8.5), Inches(11)
        section.top_margin = section.bottom_margin = Inches(.75)
        section.left_margin = section.right_margin = Inches(.75)
        section.header_distance = section.footer_distance = Inches(.3)
        for name in ['Normal', 'Body Text', 'Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Heading 3', 'Caption', 'List Bullet', 'List Number']:
            style = self.doc.styles[name]
            style.font.name = FONT
            style.font.color.rgb = BLACK
            size = {'Title': 26, 'Subtitle': 15, 'Heading 1': 16, 'Heading 2': 12, 'Heading 3': 11, 'Caption': 9}.get(name, 11)
            style.font.size = Pt(size)
            style.paragraph_format.line_spacing = 1.12
            style.paragraph_format.space_after = Pt(6)
            if name.startswith('Heading'):
                style.font.bold = True
                style.paragraph_format.space_before = Pt(14)
                style.paragraph_format.keep_with_next = True
            rpr = style.element.get_or_add_rPr()
            rfonts = rpr.find(qn('w:rFonts'))
            if rfonts is None:
                rfonts = OxmlElement('w:rFonts')
                rpr.append(rfonts)
            for key in ('ascii', 'hAnsi', 'cs', 'eastAsia'):
                rfonts.set(qn('w:' + key), FONT)
            ppr = style.element.find(qn('w:pPr'))
            if ppr is not None:
                for old in list(ppr.findall(qn('w:pBdr'))):
                    ppr.remove(old)
        normal = self.doc.styles['Normal']
        normal.paragraph_format.widow_control = True
        self.doc.core_properties.title = 'ShopKZ интернет дүкенін тестілеу Практикалық жұмыс 10'
        self.doc.core_properties.subject = 'Web-қосымшаларды тестілеу'
        self.doc.core_properties.author = ''
        self.doc.core_properties.keywords = 'ShopKZ, Playwright, UI, API, практикалық жұмыс 10'
        self.doc.core_properties.comments = ''
        settings = self.doc.settings.element
        update = OxmlElement('w:updateFields')
        update.set(qn('w:val'), 'true')
        settings.append(update)
        add_page_field(section.footer.paragraphs[0])

    def p(self, value='', style=None, bold=False, size=None, keep=False, align=None):
        p = self.doc.add_paragraph(style=style)
        font(p.add_run(text(value)), size, bold)
        p.paragraph_format.keep_with_next = keep
        p.paragraph_format.widow_control = True
        if align is not None:
            p.alignment = align
        return p

    def lead(self, label, value):
        p = self.doc.add_paragraph()
        font(p.add_run(label + ' '), bold=True)
        font(p.add_run(text(value)))
        p.paragraph_format.widow_control = True
        return p

    def h(self, value, level=1):
        p = self.doc.add_paragraph(text(value), style='Heading ' + str(level))
        for run in p.runs:
            font(run, bold=True)
        return p

    def table(self, heads, rows, widths, size=9.5, centered=None):
        assert abs(sum(widths) - BODY_WIDTH) < .03
        table = self.doc.add_table(rows=1, cols=len(heads))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for index, width in enumerate(widths):
            table.columns[index].width = Inches(width)
        repeat = OxmlElement('w:tblHeader')
        repeat.set(qn('w:val'), 'true')
        table.rows[0]._tr.get_or_add_trPr().append(repeat)
        for ri, values in enumerate([heads] + rows):
            row = table.rows[0] if ri == 0 else table.add_row()
            row_no_split(row)
            for ci, value in enumerate(values):
                cell = row.cells[ci]
                cell.width = Inches(widths[ci])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                set_cell_margins(cell)
                cell_fill(cell, BLUE if ri == 0 else (PALE if ri % 2 == 0 else 'FFFFFF'))
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.08
                p.paragraph_format.keep_with_next = False
                if ci in (centered or []):
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = font(p.add_run(text(value)), size, ri == 0)
                if ri == 0:
                    r.font.color.rgb = RGBColor(255, 255, 255)
        borders(table)
        self.p('', size=2)
        return table

    def code(self, value):
        for line in text(value).splitlines():
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(.1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.05
            font(p.add_run(line), 8.5, family='Consolas')
        self.p('', size=3)

    def cover(self):
        self.p('БАҒДАРЛАМАЛЫҚ ҚАМТАМАСЫЗ ЕТУДІ ТЕСТІЛЕУ', bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        self.p('\n\n')
        self.p('ShopKZ интернет дүкенін тестілеу', 'Title', align=WD_ALIGN_PARAGRAPH.CENTER)
        self.p('Практикалық жұмыс 10', 'Subtitle', align=WD_ALIGN_PARAGRAPH.CENTER)
        self.p('Web-қосымшаларды тестілеу', align=WD_ALIGN_PARAGRAPH.CENTER)
        self.p('\n\n')
        for field in self.t['titleFields']:
            self.p(field['label'] + ' __________________________________')
        self.p('\n')
        self.p('Нақты іске қосулар 2026 жылғы 2 қарашада орындалды', size=10)
        self.p('Node.js 24.11.0  Express  SQLite  Playwright 1.63.0', size=10)
        self.doc.add_page_break()

    def overview(self):
        self.h('1 Жұмыстың мақсаты және тексеру объектісі')
        self.p(self.t['purpose'])
        for value in self.t['objectDescription']:
            self.p(value)
        for value in self.t['outcome']:
            self.p(value)
        self.h('Тестілеу ортасы', 2)
        self.table(['Параметр', 'Нақты орта'], [[x['tool'], x['value']] for x in self.t['environment']], [2.0, 5.0])
        self.p('Әдістеме: downloadPdfUmkd.pdf, практикалық жұмыс №10, PDF 48-50-беттер. Төмендегі барлық сандар жаңа журналдар мен JSON нәтижелеріне сүйенеді.')
        self.h('Тестілеу шекарасы', 2)
        self.p('UI тесті нақты браузерде HTML, CSS және JavaScript-пен әрекеттеседі. API тесті HTTP сұрауын тікелей жібереді; оның нәтижесі браузерлік UI тексеруі болып саналмайды. Бұл жұмыста Microsoft Edge нақты іске қосылды. Playwright Chromium, Firefox және WebKit бинарлары орнатылмағандықтан осы үш жоба интерфейсті тексере алмады.')
        self.p('Адамның қолмен тексеруі орындалмаған. Барлық 26 manual кейс Орындалмаған күйінде берілген. Автоматтандыру нәтижелері бұл статусты алмастырмайды.')

    def elements(self):
        self.h('2 UI элементтері және тұрақты locator')
        self.p(self.t['locatorExplanation'])
        self.table(['ID және элемент', 'Мақсат және интерфейс күйі', 'Locator'], [[x['id'] + '\n' + x['name'], x['purpose'] + '\n' + x['state'], x['locator']] for x in self.c['elements']], [1.25, 2.0, 3.75], 9)

    def automation(self):
        self.h('3 Пайдаланушы сценарийлері және автоматтандыру')
        self.table(['Сценарий', 'Тексерілетін әрекет', 'Тест ID'], [[x['name'], x['checks'], x['tests']] for x in self.t['scenarios']], [1.3, 4.2, 1.5])
        for value in self.t['architecture']:
            self.p(value)
        self.h('Login мысалы', 2)
        self.code(self.c['examples']['login'])
        self.h('Search мысалы', 2)
        self.code(self.c['examples']['search'])
        self.h('Оқшаулау және деректерді сақтау', 2)
        self.p('Әр іске қосуға жаңа run-id, әр браузер жобасына жеке SQLite БД мен порт берілді. Өзгеріс жасайтын тест UUID email-мен өз пайдаланушысын құрады. Бір worker қойма қалдығына жарыс жағдайын болдырмайды. Екінші checkout бірінші сценарий жасаған аккаунтқа тәуелді емес.')
        self.p('Жұмыс БД файлының, WAL және SHM файлдарының тест алдындағы және тесттен кейінгі SHA-256 мәндері бірдей болды. Дәлел: lab10/logs/user-db-preservation.json. 3000 портындағы негізгі қолданба тест сервері ретінде қолданылған жоқ.')

    def results(self):
        self.h('4 Нақты іске қосу нәтижелері')
        rows = [[x['check'], '-' if x['passed'] is None else x['passed'], '-' if x['failed'] is None else x['failed'], '-' if x['skipped'] is None else x['skipped'], x['status']] for x in self.t['results']]
        self.table(['Тексеру', 'Passed', 'Failed', 'Skipped', 'Түсіндірме'], rows, [2.5, .6, .6, .65, 2.65], 9.5, [1, 2, 3])
        self.p(self.t['resultsNote'])
        self.table(['Іске қосу', 'Мақсат', 'Passed Failed Skipped', 'Нақты түсіндірме'], [[x['runId'], x['purpose'], f"{x['passed']} / {x['failed']} / {x['skipped']}", x['note']] for x in self.t['phases']], [1.1, 1.4, 1.2, 3.3], 9.5, [2])
        self.h('Responsive және браузер үйлесімділігі', 2)
        self.p('Ендер: 360, 390, 768, 1024 және 1440 px. ' + self.t['responsive']['actual'])
        self.p(self.t['responsive']['limitation'])
        self.p('Үш сұралған қозғалтқыштағы 78 failed жазбаның бәрі browser launch кезеңінде пайда болды. Бұл сценарийлердің UI денесі орындалған жоқ. Нақты Edge нәтижесі Chromium, Firefox және WebKit үшін үш бөлек сәтті нәтиже болып саналмайды.')

    def defects(self):
        self.h('5 Нақты қателерді талдау және түзету')
        for item in self.t['defects']:
            original = next(x for x in self.s['defects'] if x['id'] == item['id'])
            self.h(item['id'].replace('-', ' ') + ' ' + {'APP-01':'Себет саны', 'APP-02':'Төлем әдісі', 'APP-03':'Карта мерзімі', 'APP-04':'Қойма қалдығы', 'APP-05':'Тауар бағасы', 'APP-06':'Браузер тарихы'}[item['id']], 2)
            self.lead('Маңыздылығы', item['severity'])
            self.p(item['problem'])
            self.lead('Қайталау қадамдары', text(original.get('steps', [])))
            self.lead('Күтілетін нәтиже', original.get('expected', ''))
            self.lead('Нақты нәтиже түзетуге дейін', original.get('actual', ''))
            self.lead('Себеп', item['cause'])
            self.lead('Түзету', item['fix'])
            self.lead('Өзгертілген файл', item['files'])
            self.lead('Retest және regression', item['tests'] + '. Түзетілген орындардың 02-retest тексеруі және 03-regression-all қолжетімді Edge/API тексерулері өтті.')
            self.lead('Дәлел', 'runs/01-before/results.json; runs/02-retest/results.json; runs/03-regression-all/results.json')
        self.h('Тест locator қатесі', 2)
        self.p(self.t['analysisNote'])
        self.h('Орта қателері', 2)
        self.p('npm ci алдымен Windows-та іске қосылған сервер ұстаған better_sqlite3.node модулінің құлпына байланысты EPERM қатесімен тоқтады. Сервер тоқтатылғаннан кейінгі әрекет желілік EACCES және ETIMEDOUT шектеулеріне жетті. Тәуелділіктер жергілікті RAR-дан қалпына келтірілді; бұл npm ci сәтті болды деп көрсетілмейді.')
        self.p('Chromium, Firefox және WebKit жүктемелері connect EACCES қатесімен аяқталды. Бинарлар болмағандықтан толық Playwright іске қосуында әр қозғалтқышқа 26, барлығы 78 launch қатесі тіркелді. Орнатылған Edge headless режимде бөлек тексерілді.')
        self.p('Windows-та стандартты webServer процестерін аяқтау күтіліп қалды. Тек тест серверіне run-id және PID сәйкестігі енгізіліп, global-teardown тек өз процесін тоқтататындай түзетілді. Кейінгі retest пен regression таза аяқталды.')

    def tasks(self):
        self.h('6 Әдістемедегі жиырма тапсырма')
        self.table(['№', 'Тапсырма', 'Статус', 'Файл немесе дәлел'], [[x['id'], x['requirement'], x['status'], x['evidence']] for x in self.t['tasks']], [.35, 2.15, 1.15, 3.35], 9, [0])

    def comparison(self):
        self.h('7 Manual және automated тексеру салыстыру')
        self.table(['Бірдей сценарий', 'Адамның қолмен тексеруі', 'Автоматты нәтиже'], [[x['scenario'], x['manual'], x['automated']] for x in self.t['manualComparison']], [1.3, 2.9, 2.8], 9.5)
        self.p(self.t['manualComparisonNote'])
        self.h('Қалған тексерулер', 2)
        for value in self.t['pending']:
            self.p(value)
        self.p('Қайта іске қосу бойынша орысша нұсқаулық lab10/HOW_TO_RUN_REMAINING_RU.html ішінде сақталған. node lab10/tools/run-remaining.cjs браузерлерді орнатып, қалған үш жобаны жаңа run-id-пен іске қосуға арналған. Бұл болашақ әрекеттің күтілетін нәтижесі нақты орындалған нәтиже ретінде берілмейді.')
        self.h('Қорытынды', 2)
        for value in self.t['conclusion']:
            self.p(value)

    def manual_cases(self):
        self.doc.add_page_break()
        self.h('Қосымша А Қолмен тексеру тест кейстері')
        self.p('Төменде адам өзі орындайтын 26 кейс берілген. Олардың нақты нәтижесі мен статусы өзгертілмейді. Автоматтандыруда сәйкес сценарийдің өтуі адамның manual кейсін Passed деп белгілеуге негіз болмайды.')
        for case in self.c['cases']:
            self.h(case['id'].replace('-', ' ') + ' ' + case['title'].replace(':', ' '), 2)
            self.lead('Кейс идентификаторы', case['id'])
            self.lead('Алғышарттар', case['preconditions'])
            self.lead('Деректер', case['data'])
            self.lead('Қадамдар', '\n'.join(f'{i}. {v}' for i, v in enumerate(case['steps'], 1)))
            self.lead('Күтілетін нәтиже', case['expected'])
            self.lead('Адам тексеруінің нақты нәтижесі', case['actual'])
            self.lead('Адам тексеруінің статусы', case['status'])
            self.lead('Қатысты автоматтандыру', case['automation'])
            observation = self.s.get('caseResults', {}).get(case['id'])
            if observation:
                self.lead('Бөлек автоматты бақылау', text(observation.get('details') or observation.get('status')) if isinstance(observation, dict) else observation)

    def questions(self):
        self.doc.add_page_break()
        self.h('Қосымша Ә Жиырма бақылау сұрағына жауап')
        self.p('Сұрақтар downloadPdfUmkd.pdf әдістемесінің практикалық жұмыс №10 бөлігінен, PDF 49-50-беттерден алынған. Нөмірлері мен мазмұны сақталған.')
        for item in self.c['questions']:
            self.h(str(item['id']) + ' ' + item['question'].replace('?', '').replace(':', ''), 2)
            self.p(item['answer'])

    def sources(self):
        self.h('Дереккөздер')
        for source in self.c['sources']:
            self.lead(source.get('title', ''), source.get('url') or source.get('path') or '')
            if source.get('note'):
                self.p(source['note'], size=10)
        self.p('Нақты тест дәлелдері: lab10/logs, lab10/runs және lab10/results-summary.json. Скриншоттардың түпнұсқа файлдары мен SHA-256: lab10/word-screenshots.json. Барлық screenshot-тың төмендегі қосымшада бар екені word-build.json арқылы тексеріледі.')

    def prepare_image(self, image):
        source = (LAB / image['path']).resolve()
        if not source.is_relative_to(LAB.resolve()) or not source.is_file():
            raise ValueError('Invalid screenshot path: ' + image['path'])
        original_hash = sha(source)
        if original_hash.lower() != image['sha256'].lower():
            raise ValueError('Screenshot SHA-256 mismatch: ' + image['id'])
        picture = Image.open(source).convert('RGB')
        width, height = picture.size
        if [width, height] != [image['width'], image['height']]:
            raise ValueError('Screenshot geometry mismatch: ' + image['id'])
        limit = 1100 if width >= 1000 else 900
        bounds = [(0, height)]
        if image.get('longCapture') or height > 1500 or height / width > 3.0:
            bounds = [(y, min(y + limit, height)) for y in range(0, height, limit)]
        parts = []
        for index, (y0, y1) in enumerate(bounds, 1):
            if len(bounds) == 1:
                target = source
            else:
                target = self.assets / f"{image['id']}-part-{index:02d}.png"
                picture.crop((0, y0, width, y1)).save(target)
            parts.append({'path': target, 'index': index, 'count': len(bounds), 'bounds': [0, y0, width, y1], 'width': width, 'height': y1-y0, 'sha256': sha(target)})
        if bounds[0][0] != 0 or bounds[-1][1] != height or any(bounds[i][1] != bounds[i+1][0] for i in range(len(bounds)-1)):
            raise ValueError('Screenshot rows were omitted')
        if sha(source) != original_hash:
            raise ValueError('Original screenshot was modified')
        blank = all(low >= 245 and high >= 245 for low, high in picture.getextrema())
        return parts, blank

    def screenshots(self):
        self.doc.add_page_break()
        self.h('Қосымша Б Барлық нақты скриншоттар')
        counts = self.m['counts']
        self.p(f"Төрт нақты Playwright іске қосуында {counts['attachmentRecords']} PNG тіркемесі сақталған. Олардың {counts['uniqueImages']} суреті SHA-256 бойынша бірегей; {counts['exactDuplicateAttachments']} бірдей тіркеме жеке қайта басылмайды, бірақ тест байланыстары сақталған. Төменде барлық 59 бірегей түпнұсқаның толық көрінісі берілген.")
        self.p('Ұзын толық бет кадрлары оқуға ыңғайлы болуы үшін жоғарғыдан төменге ретімен бөлінді. Әр бөлікте түпнұсқаның барлық көлденең ені сақталады, жолдар арасындағы үзіліс те, жоғалту да жоқ. Бұл тек Word-та көрсету тәсілі; түпнұсқа PNG файлдары өзгертілмеді. Кадрдың өзі сценарийдің Passed болғанын дәлелдемейді; run-id, test ID және бастапқы JSON нәтижесі бірге беріледі.')
        index_rows = [[x['id'], x['primary']['runId'], x['primary']['testId'], x['primary']['status'], x['labelKk']] for x in self.m['images']]
        self.table(['Сурет ID', 'Іске қосу', 'Тест ID', 'Статус', 'Көрсетілетін күй'], index_rows, [1.0, 1.15, .95, .65, 3.25], 8.5, [3])
        for entry in self.m['images']:
            parts, blank = self.prepare_image(entry)
            primary = entry['primary']
            associations = entry.get('associations', [primary])
            for part in parts:
                self.doc.add_page_break()
                part_label = f"  {part['index']} / {part['count']} бөлік" if part['count'] > 1 else ''
                self.p(entry['id'] + part_label + '  ' + entry['labelKk'], bold=True, size=11, keep=True)
                self.p(f"Іске қосу {primary['runId']}   Тест {primary['testId']}   Статус {primary['status']}   Браузер Microsoft Edge", size=9, keep=True)
                paragraph = self.doc.add_paragraph()
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.paragraph_format.space_before = Pt(2)
                paragraph.paragraph_format.space_after = Pt(5)
                paragraph.paragraph_format.keep_with_next = True
                display_width = 2.8 if part['width'] <= 540 else (5.5 if part['width'] < 1000 else 6.4)
                display_height = part['height'] / part['width'] * display_width
                if blank:
                    display_width = 4.8
                    display_height = part['height'] / part['width'] * display_width
                if display_height > 6.7:
                    display_width *= 6.7 / display_height
                    display_height = 6.7
                inline = paragraph.add_run().add_picture(str(part['path']), width=Inches(display_width), height=Inches(display_height))
                inline._inline.docPr.set('descr', f"{entry['id']} {part['index']}/{part['count']} {entry['labelKk']}; {primary['runId']} {primary['testId']} {primary['status']}; {entry['path']}")
                inline._inline.docPr.set('title', entry['id'] + ' ' + entry['labelKk'])
                if blank:
                    picture_border(inline)
                if blank:
                    explanation = 'Ақ кадр түзетуге дейінгі about:blank күйін көрсетеді. Back әрекеті тауар бетіне қайтармаған; бұл сақталған нақты failed screenshot.'
                elif part['count'] > 1:
                    explanation = f"{entry['labelKk']}. Түпнұсқа суреттің {part['bounds'][1]}-{part['bounds'][3]-1} аралығындағы пиксель жолдары. Бөліктер жоғарыдан төменге реттелген."
                else:
                    explanation = entry['labelKk'] + '. Кадрдағы интерфейс күйі осы тесттің бастапқы JSON нәтижесімен байланыстырылған.'
                self.p(explanation, style='Caption')
                source_p = self.p('Түпнұсқа ' + entry['path'], size=7.5)
                source_p.paragraph_format.space_after = Pt(3)
                if len(associations) > 1:
                    refs = '; '.join(f"{x['runId']} {x['testId']} {x['status']}" for x in associations)
                    self.p('Бірдей SHA-256 тіркемелерінің байланысы ' + refs, size=8)
                self.parts.append({'id': entry['id'], 'source': entry['path'], 'sourceSha256': entry['sha256'], 'part': part['index'], 'parts': part['count'], 'pixelBounds': part['bounds'], 'embeddedAsset': str(part['path'].relative_to(LAB)).replace('\\', '/'), 'embeddedAssetSha256': part['sha256'], 'runId': primary['runId'], 'testId': primary['testId'], 'status': primary['status'], 'displayInches': [round(display_width, 4), round(display_height, 4)], 'blankFailureFrame': blank, 'associations': associations})

    def build(self):
        for method in [self.cover, self.overview, self.elements, self.automation, self.results, self.defects, self.tasks, self.comparison, self.manual_cases, self.questions, self.sources, self.screenshots]:
            method()
        return self.doc


def remove_unknown_page_count(output):
    with ZipFile(output) as archive:
        data = {item.filename: archive.read(item.filename) for item in archive.infolist()}
    if 'docProps/app.xml' in data:
        xml = etree.fromstring(data['docProps/app.xml'])
        for node in list(xml):
            if etree.QName(node).localname in ('Pages', 'Words', 'Characters', 'CharactersWithSpaces', 'Lines', 'Paragraphs'):
                xml.remove(node)
        data['docProps/app.xml'] = etree.tostring(xml, xml_declaration=True, encoding='UTF-8', standalone=True)
    with ZipFile(output, 'w', compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, value in data.items():
            archive.writestr(name, value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=LAB / 'ShopKZ_Lab10_KZ_All_Screenshots.docx')
    args = parser.parse_args()
    c, teacher, summary, manifest = read('content.json'), read('teacher-content.json'), read('results-summary.json'), read('word-screenshots.json')
    assert len(c['elements']) == 25 and len(c['cases']) == 26 and len(c['questions']) == 20 and len(teacher['tasks']) == 20
    assert manifest['counts']['uniqueImages'] == len(manifest['images']) == 59
    assert manifest['counts']['attachmentRecords'] == sum(len(x['associations']) for x in manifest['images']) == 64
    assert len({x['sha256'] for x in manifest['images']}) == 59
    assert all(x['status'] == 'Орындалмаған' for x in c['cases'])
    final = next(x for x in summary['runs'] if x['id'] == '03-regression-all')
    assert final['stats']['passed'] == 38 and final['stats']['failed'] == 78 and final['stats']['environmentFailed'] == 78
    builder = Builder(c, teacher, summary, manifest)
    document = builder.build()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(output)
    remove_unknown_page_count(output)
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        xml = etree.fromstring(archive.read('word/document.xml'))
        ns = {'a':'http://schemas.openxmlformats.org/drawingml/2006/main', 'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        embedded = xml.xpath('//a:blip[@r:embed]', namespaces={**ns, 'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'})
        linked = xml.xpath('//a:blip[@r:link]', namespaces={**ns, 'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'})
        assert len(embedded) == len(builder.parts) and not linked
        body_text = '\n'.join(xml.xpath('//w:t/text()', namespaces=ns))
        for entry in manifest['images']:
            assert entry['id'] in body_text
        assert all(x['id'] in body_text for x in c['cases'])
        for entry in c['questions']:
            assert entry['question'].replace('?', '').replace(':', '') in body_text
        native_media = [x for x in archive.namelist() if x.startswith('word/media/')]
    result = {'schemaVersion': MANIFEST_VERSION, 'generatedAt': datetime.now(timezone.utc).isoformat(), 'path': str(output), 'bytes': output.stat().st_size, 'sha256': sha(output), 'language':'kk-KZ', 'pageSize':'Letter', 'bodyFont':'Arial 11pt', 'pageCount':None, 'rendered':False, 'renderNote':'DOCX authored and structurally checked; page layout must be rendered separately.', 'uniqueOriginalScreenshots':59, 'sourceAttachmentRecords':64, 'exactDuplicateAttachmentRecords':5, 'embeddedPictureParts':len(builder.parts), 'embeddedMediaFiles':len(native_media), 'allOriginalHashesVerified':True, 'allOriginalsUnchanged':True, 'longCaptureRowsFullyCovered':True, 'externalImageLinks':0, 'uiElements':25, 'manualCases':26, 'methodicalTasks':20, 'controlQuestions':20, 'manualHumanStatus':'Орындалмаған', 'parts':builder.parts}
    assert set(x['id'] for x in builder.parts) == set(x['id'] for x in manifest['images'])
    (LAB / 'word-build.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k != 'parts'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
