"""Build the Kazakh Lab 11 report from the actual recorded evidence.

Run with the bundled artifact Python. This script never executes load tests.
The HTML and Word outputs share a single content model. A separate fresh Word
COM instance exports the actual Word layout to PDF for visual verification.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
from zipfile import ZipFile

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

LAB = Path(__file__).resolve().parents[1]
FONT = 'Arial'
BLACK = RGBColor(0, 0, 0)


def read_json(path, default=None):
    path = Path(path)
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else default


def get(obj, *keys, default=None):
    if not isinstance(obj, dict):
        return default
    for key in keys:
        if key in obj and obj[key] is not None:
            return obj[key]
    return default


def scalar(value):
    if value is None:
        return 'Тіркелмеген'
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def fmt(value, digits=2):
    if value is None:
        return '-'
    try:
        return f'{float(value):,.{digits}f}'.replace(',', ' ')
    except (ValueError, TypeError):
        return scalar(value)


def metric(row, key):
    aliases = {
        'users': ('users', 'target_users', 'target', 'vu'),
        'requests': ('requests', 'request_count', 'count', 'n'),
        'errors': ('errors', 'failures', 'failure_count'),
        'error_rate_pct': ('error_rate_pct', 'error_rate', 'error_pct'),
        'mean_ms': ('mean_ms', 'avg_ms', 'average_ms', 'mean_response_time_ms'),
        'median_ms': ('median_ms', 'p50_ms', 'median_response_time_ms'),
        'p90_ms': ('p90_ms', 'p90'), 'p95_ms': ('p95_ms', 'p95'),
        'p99_ms': ('p99_ms', 'p99'), 'max_ms': ('max_ms', 'maximum_ms', 'max'),
        'throughput_rps': ('throughput_rps', 'rps', 'throughput'),
        'duration_s': ('duration_s', 'measurement_s', 'seconds'),
    }
    value = get(row, *aliases.get(key, (key,)))
    if value is None and isinstance(row, dict):
        for sub in ('stats', 'metrics', 'aggregate', 'steady'):
            value = get(get(row, sub, default={}), *aliases.get(key, (key,)))
            if value is not None:
                break
    return value


def strip_internal(obj):
    if isinstance(obj, dict):
        return {k: strip_internal(v) for k, v in obj.items()
                if not any(s in k.lower() for s in ('password', 'secret', 'token'))}
    if isinstance(obj, list):
        return [strip_internal(v) for v in obj]
    return obj


def load_rows(summary):
    rows = get(summary, 'load_comparison', 'load_results', default=[])
    if rows:
        return [row for row in rows if row.get('completed') is True]
    rows = []
    for run in summary.get('runs', []):
        if get(run, 'kind', 'profile') in ('baseline', 'load'):
            phases = get(run, 'phases', default=[])
            rows.extend([row for row in (phases or [run]) if row.get('completed') is True])
    return rows


def phase_rows(summary, kind):
    direct = get(summary, kind, default=[])
    if isinstance(direct, list):
        return [row for row in direct if row.get('completed') is True]
    if isinstance(direct, dict):
        return [row for row in get(direct, 'phases', default=[]) if row.get('completed') is True]
    return [p for r in summary.get('runs', [])
            if get(r, 'kind', 'profile') == kind for p in get(r, 'phases', default=[]) if p.get('completed') is True]


def blocks_from_evidence(summary):
    method = read_json(LAB / 'methodology' / 'practice11.json', {})
    criteria = get(summary, 'criteria', default={}) or read_json(LAB / 'criteria.json', {})
    environment = get(summary, 'environment', default={}) or read_json(LAB / 'environment.json', {})
    plans = read_json(LAB / 'plans.json', {})
    endurance_plan=get(plans,'endurance',default={})
    endurance_hours=get(endurance_plan,'measurement_seconds',default=14400)/3600
    endurance_label=fmt(endurance_hours,0)
    rows = load_rows(summary)
    stress = phase_rows(summary, 'stress')
    spike = phase_rows(summary, 'spike')
    blocks = []

    def heading(title, level=1): blocks.append({'type': 'heading', 'text': title, 'level': level})
    def p(text): blocks.append({'type': 'p', 'text': str(text).replace('толық аяқталуы True','толық аяқталды').replace('толық аяқталуы False','толық аяқталмады')})
    def code(text): blocks.append({'type':'code','text':text})
    def table(caption, headers, values, widths=None):
        blocks.append({'type': 'table', 'caption': caption, 'headers': headers,
                       'rows': [[scalar(c) for c in r] for r in values], 'widths': widths})
    def figure(path, caption, text='', screenshot=False):
        if Path(path).exists():
            blocks.append({'type': 'figure', 'path': str(Path(path).relative_to(LAB)),
                           'caption': caption, 'text': text, 'screenshot': screenshot})

    heading('1 Тақырып және мақсат')
    p('Практикалық жұмыс 11. Performance және Load Testing. Зерттеу нысаны — ShopKZ интернет дүкенінің HTTP интерфейсі және REST API. Мақсат — бастапқы жауап уақытын өлшеу, қалыпты және өзгермелі жүктемелерді салыстыру, қателерді есептеу және жүйенің тексерілген диапазондағы тұрақтылығын бағалау.')
    p('Есеп нақты Locust іске қосуларының бастапқы CSV және JSONL деректеріне сүйенеді. Ұзақ endurance сынағы жеке жоспар ретінде берілген. Орындаушы, топ және оқытушы туралы мәліметтер титул парағында толтырылады.')
    initial100=next((row for row in rows if metric(row,'users')==100),None)
    if initial100:
        p('Мен тұрақты 100 VU кезеңінде p95 '+fmt(metric(initial100,'p95_ms'))+' мс, '+fmt(metric(initial100,'throughput_rps'))+' сұраныс/с және '+fmt(metric(initial100,'errors'),0)+' қате тіркедім. Stress сынағында компьютердің бос RAM шегі іске қосылды, сондықтан қолданбаның істен шығу нүктесі дәлелденген жоқ. Spike және қалпына келу бөлек өлшенді; endurance төрт сағаттық жоспар күйінде қалды.')

    heading('2 ShopKZ және сынақ ортасы')
    p('ShopKZ Node.js және Express серверінен, better-sqlite3 арқылы қосылатын SQLite деректер қорынан және HTML CSS JavaScript интерфейсінен тұрады. Зерттеу lab10 түзетулері бар ShopKZ_Modern нұсқасында орындалды. Дизайн және қолданбаның негізгі қызметтері сақталды.')
    p('Нақты API маршруттары мен БД сызбасы сценарий жазылғанға дейін тексерілді. Өнімдер, пікірлер, пайдаланушылар және әр пайдаланушыға тиесілі себет кестелері ескерілді. Тапсырыс жасау жүктемеге кірмейді, сондықтан қордағы тауар қалдығы азаймайды.')
    env_labels = {'os':'ОЖ','platform':'ОЖ','cpu':'CPU моделі','cpu_model':'CPU моделі', 'logical_cpus':'Логикалық CPU',
                  'physical_cpus':'Физикалық CPU','ram_total_gb':'Жалпы RAM ГБ','ram_available_gb':'Қолжетімді RAM ГБ',
                  'node':'Node.js','npm':'npm','python':'Python','locust':'Locust','mode':'Іске қосу режимі',
                  'host':'Нысана мекенжайы','port':'Тест порты','timezone':'Уақыт белдеуі', 'node_version':'Node.js',
                  'npm_version':'npm','python_version':'Python','locust_version':'Locust',
                  'logical_cpu_count':'Логикалық CPU саны','physical_cpu_count':'Физикалық CPU саны',
                  'ram_total_gib':'Жалпы RAM GiB','ram_available_gib_before':'Бастапқы қолжетімді RAM GiB'}
    env_rows=[]
    for key,label in env_labels.items():
        if key not in environment:continue
        value=environment[key]
        if key in ('locust','locust_version'):
            match=re.search(r'(?:locust\s+)?(\d+\.\d+(?:\.\d+)?)',str(value))
            value=match.group(1) if match else value
        if key=='mode':value='Бір жергілікті headless Locust процесі және бір Express процесі бір Windows компьютерінде HTTP loopback арқылы'
        if isinstance(value,float):value=fmt(value,3)
        env_rows.append([label,scalar(value) if value not in ('',None) else 'Тіркелмеген'])
    table('1 кесте Сынақ ортасының тіркелген параметрлері', ['Параметр','Мән'], env_rows, [2.1,4.9])
    p('Сервер мен Locust бір компьютерде орындалады. Генератор, мониторинг және сервер CPU мен RAM ресурстарын бөліседі. Нәтиже осы жергілікті орта мен шағын оқу деректеріне қатысты; интернет кідірісін немесе өндірістік орналастыруды сипаттамайды.')
    p('Сервер жеке loopback портында іске қосылады. SHOPKZ_DB_PATH lab11/runtime ішіндегі бөлек SQLite файлына беріледі; seed дәлелі PRAGMA database_list арқылы нақты ашылған файлды тіркейді. Пайдаланушының shopkz.db файлы сынақ нысаны ретінде пайдаланылмайды. Журналдар мен процесс сәйкестендіргіштері lab11 ішінде сақталады.')

    heading('3 Тестілеу түрлері мен метрикалар')
    table('2 кесте Өнімділік сынақтарының айырмашылығы', ['Түрі','Мақсаты','Осы жұмыста'], [
        ['Performance','Жауап уақытын, өткізу қабілетін және ресурстарды бағалау','Барлық өлшемдерді біріктіретін жалпы ұғым'],
        ['Load','Күтілетін қалыпты жүктемені тексеру','10 25 және 50 виртуалды пайдаланушы'],
        ['Stress','Жүктемені сатылы өсіріп деградацияны іздеу','10 → 25 → 50 → 75 → 100 профилі'],
        ['Spike','Жүктеменің күрт өсуіне және түсуіне реакция','5 → 100 → 5 профилі'],
        ['Endurance','Ұзақ жұмыстағы деградация мен жады өсуін іздеу',endurance_label+' сағаттық қайталанатын жоспар']
    ], [1.1,2.9,3.0])
    p('Response Time — HTTP сұранысын жіберуден жауап денесін толық алғанға дейінгі уақыт. Locust браузердің DOM құруын, JavaScript орындауын немесе экранға сурет салуын өлшемейді. Интерфейс скриншоты HTTP жүктемесінің қосымша дәлелі ғана; ол браузер өнімділігінің метрикасы емес.')
    p('p95 — өлшеу аралығындағы жауаптардың кемінде 95 пайызы аспайтын уақыт. Медиана — p50. Орташа мән ұзақ жауаптарға сезімтал, ал p99 сирек ұзақ жауаптарды көрсетеді. Throughput = аяқталған сұраныстар саны / өлшеу ұзақтығы. Error Rate = қате сұраныстар / барлық аяқталған сұраныстар × 100%.')
    p(get(summary, 'calculation_method_kz', default='Перцентильдер әр нақты өлшеу аралығына кіретін бастапқы request JSONL уақыттарынан есептеледі. Әртүрлі іске қосулардың p95 мәндері орташаға келтірілмейді. Өлшеуге кіретін аралықтар кестеде көрсетіледі; прогрев пен ramp-up негізгі тұрақты өлшемнен бөлек сақталады.'))
    p('Перцентиль тәсілі — nearest rank: жауап уақыттары өсу ретімен сұрыпталады, p95 үшін 0.95 × сұраныс саны көбейтіндісі жоғары бүтін санға дөңгелектеліп, сол реттік мән алынады. Сол тәсіл p90 және p99 үшін қолданылады. Медиана ортасындағы мәннен, ал сұраныс саны жұп болса екі ортаңғы мәннің арифметикалық ортасынан алынады. Throughput дәл көрсетілген жартылай ашық [басталу, аяқталу) аралығының ұзақтығына бөлінеді. Сұраныс аралыққа оның аяқталған уақыты бойынша кіреді.')

    heading('4 Өнімділік критерийлері')
    p('Жобада тапсырыс беруші бекіткен өнімділік SLA табылған жоқ. Төмендегі шектер сынақтарға дейін белгіленген оқу жорамалдары болып табылады. Олар клиенттің ресми талабы ретінде берілмейді және нәтижеге қарай кейін өзгертілмейді.')
    crows=[['Критерийдің түрі','Сынаққа дейін бекітілген оқу жорамалдары'],
           ['Тұрақты кезеңдегі p95',fmt(get(criteria,'p95_ms_max',default=500),0)+' мс немесе аз'],
           ['Тұрақты кезеңдегі Error Rate',fmt(get(criteria,'error_rate_pct_max',default=1),0)+'% немесе аз'],
           ['Күтілетін ең төменгі RPS','Әр VU үшін 0.7 сұраныс/с; 10 VU: 7; 25 VU: 17.5; 50 VU: 35; 100 VU: 70'],
           ['Latency бойынша тоқтату','Үш қатар 10 секундтық терезеде p95 > 2000 мс'],
           ['Қателер бойынша тоқтату','Үш қатар 10 секундтық терезеде Error Rate > 5%'],
           ['Ресурс бойынша тоқтату','Қолжетімді RAM < 1 GiB немесе сервер RSS > 1 GiB болса бірден тоқтату']]
    minimum_window=get(get(criteria,'stress_stop',default={}), 'minimum_requests_in_window')
    if minimum_window:crows.append(['Latency терезесінің ең аз үлгісі',scalar(minimum_window)+' сұраныс'])
    table('3 кесте Алдын ала бекітілген оқу критерийлері', ['Критерий','Шек немесе ереже'], crows, [2.3,4.7])
    p(get(criteria,'rationale_kz', default='Жергілікті оқу дүкенінің әдеттегі әрекетінде p95 500 мс шегі пайдаланушыға анық кідірісті шектеуге арналған. Қателердің 1% шегі бизнес әрекеттердің сенімділігін бақылайды. Пайдаланушыға шаққандағы 0.7 сұраныс/с күтуі сценарийдегі ойлану үзілістері мен төрт HTTP әрекеттен туындайды; бұл нөлдік үзілістегі максимал RPS емес.'))
    p('Стресс қауіпсіздігі қалыпты критерийден бөлек бағаланады. Тұрақты деградация, RAM тапшылығы, сервердің жоғалуы немесе белгіленген ресурс шегі асқанда профиль тоқтатылады. Бір реттік ұзақ login мен тұрақты жүктемедегі ұзақ жауаптар бөлек талданады.')
    p('RAM және сервер процесінің қолжетімділігі барлық іске қосуда бақыланады. Үш қатар терезедегі latency және қате бойынша автоматты тоқтату stress және endurance профильдеріне қолданылады. CPU RSS және қолжетімді RAM шамамен әр секундта жиналады; бұл мониторингтің де аз ресурстық шығыны бар. Әр HTTP сұранысы жеке JSONL жазбасында сақталады.')

    heading('5 Locust сценарийлері және деректерді оқшаулау')
    p('Мен алдымен server.js және db.js файлдарын оқып, өнімдер, іздеу, кіру және себет маршруттарын нақтыладым. Содан кейін негізгі сценарийді locustfile.py файлына жазып, жауаптың HTTP кодын ғана емес, JSON өрістерін және бизнес нәтижесін тексеретін шарттар қостым.')
    p('Негізгі құрал — Python Locust. Әр HttpUser жеке HTTP сессиясын және cookie сақтайды. Тест аккаунттары алдын ала seed арқылы жасалады; тіркеу мен пароль хешін жасау негізгі жүктемеден шығарылған. Әр виртуалды пайдаланушы жеке аккаунт алады және басқа пайдаланушының себетін өзгертпейді.')
    p('Мен seed.cjs арқылы 200 бөлек тест аккаунтын алдын ала дайындадым. Серверді 127.0.0.1 мекенжайының 3111 портында ашып, SHOPKZ_DB_PATH мәнін lab11/runtime ішіндегі осы серияға арналған test.sqlite файлына бердім. PRAGMA database_list нәтижесінен нақты ашылған файлды салыстырдым. Аккаунттарды бөлу және екі тәуелсіз себетті тексеру арқылы пайдаланушылардың бір себетті бөліспейтініне көз жеткіздім.')
    table('4 кесте Нақты маршруттар және мағыналық тексеру', ['Ағын','HTTP әрекеті','Тексеру'], [
        ['Каталог','GET /','HTML және ShopKZ бетінің белгісі'],
        ['Каталог','GET /api/products','JSON products массиві және өнім өрістері'],
        ['Іздеу','GET /api/products?search=...','Нәтиже бос емес және атау іздеу сөзін қамтиды'],
        ['Өнім','GET /api/products/:id','product.id дұрыс және reviews массиві бар'],
        ['Кіру','POST /api/login','user.email бөлінген аккаунтқа сәйкес'],
        ['Себетке қосу','POST /api/cart','Қосылған productId және qty бар'],
        ['Себетті оқу','GET /api/cart','Пайдаланушының қосқан өнімі бар'],
        ['Себеттен өшіру','DELETE /api/cart/:productId','Өшірілген өнім items ішінде жоқ']
    ], [1.1,2.9,3.0])
    p('Каталог ағыны мен себет ағынының салмақтары 4:1. Әр әрекет арасында 0.3–0.8 с, тапсырмалар арасында 1–2 с ойлану үзілісі бар. Бұл параметрлер барлық салыстырылатын деңгейде бірдей. HTTP 200 жауаптағы error өрісі, қате JSON немесе күтілетін бизнес нәтиженің болмауы Locust failure ретінде тіркеледі.')
    p('Кіру нақты /api/login арқылы орындалады, сондықтан bcrypt.compareSync құны сақталады. Алдын ала аккаунт дайындау login тексеру құнын алып тастамайды. Кіру сұраныстары ramp-up кезінде және жеке маршрут статистикасында көрінеді; тұрақты кезеңмен араластырмай түсіндіріледі.')
    heading('5 1 14 тапсырма Virtual Users баптау',2)
    p('Мен Virtual Users баптауын Locust HttpUser класы арқылы орындадым. Әр виртуалды пайдаланушыға жеке HTTP клиент сессиясы, cookie және алдын ала дайындалған 200 аккаунт пулынан бірегей аккаунт бөлдім. Пайдаланушы сол аккаунтпен кіріп, өзінің себетіне өнім қосады, оқиды және өшіреді. Осылайша әр VU жеке себетті пайдаланады.')
    p('Мен тұрақты профильдерге 1 10 25 50 және 100 VU нысана санын бердім. Locust --users немесе -u параметрі белсенді виртуалды пайдаланушылар санын белгілейді. Бұл сұраныс/с мәні емес: нақты RPS қолданушы үзілістеріне, сценарий әрекеттеріне және сервер жауабының уақытына байланысты өлшенеді.')
    table('Қосымша кесте 14 тапсырма үшін Virtual Users параметрлері',['Профиль','-u VU','-r VU/с','-t с','Есептік көтерілу с'],[
        ['Baseline','1','5','100','0.2'],['Load 10','10','5','100','2'],
        ['Load 25','25','5','100','5'],['Load 50','50','5','100','10'],
        ['Load 100','100','5','100','20']
    ],[1.3,1.0,1.2,1.0,2.5])
    p('Кестедегі көтерілу уақыты VU санын өсу жылдамдығына бөлу арқылы шамамен есептелді. Бұл нақты login аяқталу уақыты емес: жоспарлаушы мен bcrypt тексеруі әсер етеді. Мен барлық тұрақты профильдің негізгі нәтижесін [30,90) аралығындағы 60 секундтан алдым. 100 VU тексеруінің нақты параметрлері runs/'+get(environment,'suite_id',default='серия')+'/load100/parameters.json файлында сақталған.')
    code('100 VU профилінің нақты Locust параметрлері:\n-u 100 -r 5 -t 100s\n--host http://127.0.0.1:3111')
    p('Мен каталог пен себет тапсырмаларының салмақтарын 4:1 етіп орнаттым. Әр әрекет арасында 0.3–0.8 с, тапсырмалар арасында 1–2 с үзіліс бердім. Бұл үзілістер виртуалды пайдаланушының ойлану уақытын модельдейді және барлық салыстырылатын тұрақты деңгейде бірдей қалды.')
    p('Stress үшін VU санын LoadTestShape басқарды: жоспар 10 → 25 → 50 → 75 → 100, ал нақты ең жоғары деңгей RAM қорғанысы тоқтатқанға дейін 75 VU болды. Spike үшін 5 → 100 → 5 профилін, секіру сәтінде 100 VU/с өсу жылдамдығын қолдандым. Endurance үшін 25 VU бар төрт сағаттық профильді жоспарладым; ұзақ сынақты орындаған жоқпын. Бұл параметрлер бұрынғы нақты өлшемдерге жатады, осы бөлімді қосу үшін жаңа жүктеме іске қосылмады.')
    p('VU баптауының дәлелі ретінде нақты Locust параметрлері, requests.jsonl ішіндегі белсенді пайдаланушы саны мен аккаунт бөлінуі тексерілді. Қосымша тексеру нәтижесі virtual-users-verification.json файлында сақталады. Негізгі тұрақты терезелердегі нақты VU минимум және максимумдары 6 бөлімде көрсетілген.')
    vu_proof=read_json(LAB/'virtual-users-verification.json',{})
    verified_profiles=get(vu_proof,'profiles',default=[])
    if verified_profiles and all(item.get('unique_account_per_vu_verified') and item.get('steady_target_verified') for item in verified_profiles):
        p('Мен сақталған нақты HTTP журналдарынан baseline және load10 load25 load50 load100 профильдерін қайта оқыдым. Сәтті кірген бірегей аккаунттар саны тиісінше 1 10 25 50 және 100 болды. [30,90) терезесіндегі белсенді VU саны әр профильдің нысанасына дәл сәйкес келді. Бұл тексеру бұрынғы деректерді оқумен орындалды; жаңа сұраныстар жіберілген жоқ.')
    functional=read_json(LAB/'logs'/'api-functional-verification.json',{})
    functional_checks=get(functional,'checks',default=[])
    if functional_checks:
        passed=sum(bool(check.get('passed')) for check in functional_checks)
        p('Бөлек функционалдық тексеру: '+str(passed)+' / '+str(len(functional_checks))+' тексеріс өтті. Каталогтың 12 өнімі, AirBeat іздеуі, тауар дерегі, екі тәуелсіз аккаунттың себеті және тауар қалдықтарының сақталуы тексерілді. Бұл функционалдық smoke; ол baseline немесе тұрақты жүктемелік нәтиже ретінде есептелмейді. Дәлел: logs/api-functional-verification.json.')
    isolation=read_json(LAB/'logs'/'isolation-verification.json',{})
    if isolation.get('userDatabaseUnchanged'):
        p('Оқшаулау қорғанысы үшін тест БД жолы жоқ және пайдаланушы БД-сына бағытталған іске қосулардың қабылданбайтыны тексерілді. shopkz.db және оның WAL SHM файлдарының хештері өзгермеген. Дәлел: logs/isolation-verification.json.')

    heading('6 Іске қосулар және өлшеу аралықтары')
    heading('Мен толық серияны қалай іске қостым',2)
    p('Мен PowerShell терезесінде жоба түбірінен төмендегі нақты команданы орындадым. wait_and_run.py алдымен бос RAM кемінде 1280 MiB болғанын күтті, содан кейін run_suite.py файлын қосымша профиль жалаушаларынсыз іске қосты. 1280 MiB — бастауға арналған қор; сынаққа дейін бекітілген тоқтату шегі 1024 MiB күйінде қалды.')
    code('.\\lab11\\.venv\\Scripts\\python.exe lab11\\tools\\wait_and_run.py')
    p('Мен серия барысын full-suite-orchestrator.log және әр іске қосудың stdout stderr журналдары арқылы бақыладым. Runner алдымен smoke пен прогревті, одан кейін baseline 10 25 50 100 VU stress және spike профильдерін кезекпен орындауға бапталды. Нақты аяқталған және аяқталмаған қадамдар төмендегі мәртебелермен ажыратылады. Әр профильдің нақты Locust аргументтері тиісті parameters.json файлында сақталды.')
    status=get(summary,'status',default={})
    if status:
        p('Толық жиынтықтың мәртебесі: '+('барлық жоспарланған қысқа іске қосулар аяқталды' if status.get('full_suite_completed') else 'толық жиынтық аяқталмаған немесе шектеумен аяқталған')+'. Әр нақты өлшем төменде бөлек көрсетілген.')
    run_rows=[]
    for run in summary.get('runs',[]):
        run_rows.append([get(run,'id','name',default='-'), get(run,'kind','profile',default='-'),
                         get(run,'users','target_users',default='—'),
                         get(run,'start_utc','started_at_utc','started_at',default='-'),
                         get(run,'end_utc','ended_at_utc','finished_at',default='-'),
                         get(run,'exit_code','returncode',default='-')])
    table('5 кесте Нақты іске қосулар журналы UTC', ['Іске қосу','Түрі','VU','Басталуы','Аяқталуы','Exit'],run_rows,[1.0,.65,.45,2.15,2.15,.6])
    for run in summary.get('runs',[]):
        reason=get(run,'stop_reason','abort_reason','error','reason')
        if reason:
            translated={'resource safety threshold':'ресурстық қауіпсіздік шегі бойынша тоқтатылды',
                        'server exited':'сервер процесі аяқталды','timeout':'уақыт шегі аяқталды'}.get(scalar(reason),scalar(reason))
            p('Аяқтау ескертуі '+get(run,'id','name',default='іске қосу')+': '+translated+'.')
            count=get(run,'total_requests');errors=get(run,'total_errors')
            if count is not None:p('Осы тоқтатылған әрекетте '+fmt(count,0)+' аяқталған HTTP сұранысы және '+fmt(errors,0)+' қате тіркелді. Бұл ішінара диагностика толық baseline немесе тұрақты load өлшемі ретінде қолданылмайды; жоспарлы интервалдың аяқталмауы сәтті нәтиже емес.')
    diagnostics=[]
    for run in summary.get('runs',[]):
        if not get(run,'stop_reason','abort_reason'):continue
        for phase in get(run,'phases',default=[]):
            if not phase.get('completed') and phase.get('requests') and phase.get('includes_setup'):
                diagnostics.append([get(run,'id','name',default='-'),fmt(metric(phase,'requests'),0),
                                    fmt(metric(phase,'mean_ms')),fmt(metric(phase,'median_ms')),
                                    fmt(metric(phase,'p95_ms')),fmt(metric(phase,'max_ms'))])
    if diagnostics:
        table('Қосымша кесте Аяқталмаған сынақтың HTTP диагностикалық үзіндісі',['Әрекет','Үлгі саны','Орташа мс','Медиана мс','p95 мс','Ең үлкен мс'],diagnostics,[1,.75,1.2,1.2,1.2,1.3])
        p('Бұл кесте тек аяқталып үлгерген сұраныстар жиынын сипаттайды; setup және login да қамтылуы мүмкін. Жоспарлы толық интервал орындалмағандықтан, оның ұзақтығына бөлінген RPS берілмейді және оқу жүктемесі критерийінің орындалуы бағаланбайды.')
    chosen_suite=Path(get(summary,'suite_directory',default=LAB/'runs'/'unknown')).resolve()
    for old_result in sorted((LAB/'runs').glob('*/smoke/result.json')):
        if old_result.parent.parent.resolve()==chosen_suite:continue
        old=read_json(old_result,{})
        if old.get('stop_reason')=='resource safety threshold':
            p('Негізгі серияға дейінгі бөлек smoke әрекеті RAM қауіпсіздік шегіне байланысты тоқтады: '+fmt(old.get('total_requests'),0)+' аяқталған сұраныс, '+fmt(old.get('total_errors'),0)+' HTTP не мағыналық қате. Мен оны baseline деп қабылдамадым. Кейінгі негізгі серияға осы үзіндінің перцентильдерін қоспадым. Бастапқы дәлел бөлек сақталған: '+old_result.relative_to(LAB).as_posix()+'.')
    p('Smoke сценарийдің орындалуын, мағыналық тексерулерді және аккаунттар оқшаулануын тексеруге арналған. Прогрев кэш пен бастапқы ресурстарды қыздырады. Baseline және load тұрақты кезеңдерінің нәтижелері осы екі дайындық кезеңінен бөлек есептеледі.')
    p('Мен smoke және прогрев үшін 1 VU бар 20 секундтық қысқа профильді қолдандым. Smoke-та маршруттар мен JSON тексерулерінің қате бермегенін және процестің қалыпты аяқталғанын қарадым. Бұл қысқа дайындық кезеңдерін 60 секундтық тұрақты baseline өлшемімен араластырмадым.')
    if rows:
        table('Қосымша кесте Тұрақты профильдердің жоспарлы уақыт параметрлері',['VU','Өсу VU/с','Есептік көтерілу с','Жалпы уақыт с','Өлшем с'],[[fmt(metric(row,'users'),0),'5',fmt(metric(row,'users')/5),'100','60'] for row in rows],[.6,1.1,1.9,1.9,1.5])
        p('Есептік көтерілу нысана VU санын өсу жылдамдығына бөлу арқылы көрсетілген. Нақты іске қосуда scheduler мен login уақыты әсер етеді; тұрақты өлшем барлық деңгейде бірдей [30,90) аралығында жүргізілді. Тіркелген нақты VU минимум және максимумдары төменде берілген.')
    interval_rows=[]
    for row in rows:
        interval_rows.append([get(row,'run_id','id','name',default='-'),fmt(metric(row,'users'),0),
                              get(row,'start_utc','measurement_start_utc',default='-'),
                              get(row,'end_utc','measurement_end_utc',default='-'),fmt(metric(row,'duration_s'))])
    table('6 кесте Baseline және load есептеу аралықтары UTC', ['Сынақ','VU','Басталуы','Аяқталуы','Ұзақтығы с'],interval_rows,[1,.45,2.4,2.4,.75])
    for row in rows:
        low=get(row,'observed_users_min');high=get(row,'observed_users_max')
        if low is not None and high is not None:
            p('Тіркелген белсенді пайдаланушылар '+get(row,'run_id','id','name',default='өлшем')+': ең азы '+fmt(low,0)+', ең көбі '+fmt(high,0)+'. Нысана саны '+fmt(metric(row,'users'),0)+' VU.')

    heading('7 15 тапсырма Response Time тіркеу және тұрақты load нәтижелері')
    heading('Мен baseline және 10 25 50 пайдаланушыны қалай тексердім',2)
    if any(metric(row,'users')==1 for row in rows):
        p('Мен baseline үшін бір виртуалды пайдаланушыны таңдадым. Runner Locust-ты 100 секундқа іске қосып, алғашқы 30 секундты дайындауға қалдырды. Негізгі есепке [30,90) аралығындағы 60 секундта аяқталған сұраныстарды ғана енгіздім. Осылайша login және бастапқы көтерілу негізгі салыстыруға әсер етпейді.')
    else:p('Мен baseline үшін бір виртуалды пайдаланушысы бар 100 секундтық профильді дайындадым және [30,90) өлшеу аралығын белгіледім. Соңғы деректерде толық baseline терезесі алынбағандықтан, бұл параметрлерді орындалған өлшем ретінде көрсетпедім.')
    p('Мен 10 25 және 50 пайдаланушыны бірінен кейін бірін, бірдей сценариймен және үзілістермен тексеруді тапсырдым. Әр профильде өсу жылдамдығы 5 VU/с, жалпы уақыт 100 с, салыстыру терезесі [30,90) болды. Бастапқы requests.jsonl және Locust CSV файлдарынан сұраныс саны мен қателерді оқып, p95 және RPS мәндерін нақты терезе бойынша қайта есептедім. Төмендегі кестеге тек толық аяқталған терезелер кірді.')
    for vu in (1,10,25,50):
        matching=[row for row in rows if metric(row,'users')==vu]
        if matching:
            row=matching[0]
            p('Мен '+fmt(vu,0)+' VU өлшемінде '+fmt(metric(row,'requests'),0)+' аяқталған сұраныс тіркедім. Нақты p95 '+fmt(metric(row,'p95_ms'))+' мс, өткізу қабілеті '+fmt(metric(row,'throughput_rps'))+' сұраныс/с, қате саны '+fmt(metric(row,'errors'),0)+'. Осы мәндерді алдын ала бекітілген критерийлермен салыстырдым.')
        else:p(str(vu)+' VU үшін сценарий мен өлшеу терезесін дайындадым, бірақ толық жарамды терезе соңғы деректерде тіркелмеді; оны орындалған тұрақты нәтиже деп көрсетпедім.')
    p('Мен әр толық HTTP жауабының Response Time мәнін Locust арқылы миллисекундпен response_time_ms өрісіне тіркедім. Кестелерде [30,90) тұрақты аралықтың орташа мәні, медианасы, p90 p95 p99 және максимумы берілген. Перцентильдер бастапқы сұраныстардан nearest rank әдісімен есептелді; p95 орташаланған жоқ. Браузердің сурет салуы бұл өлшемге кірмейді. Бес профильдің бастапқы уақыттары қорытындымен дәл сәйкес екені response-time-verification.json файлында тексерілді.')
    table('7 кесте Тұрақты кезеңдердің негізгі нәтижелері', ['VU','Сұраныс','Қате','Error %','RPS','Орташа мс','p95 мс'], [
        [fmt(metric(r,'users'),0),fmt(metric(r,'requests'),0),fmt(metric(r,'errors'),0),fmt(metric(r,'error_rate_pct'),3),
         fmt(metric(r,'throughput_rps')),fmt(metric(r,'mean_ms')),fmt(metric(r,'p95_ms'))] for r in rows
    ], [.5,.95,.6,.85,.85,1.15,1.1])
    table('8 кесте Response Time таралуы миллисекундпен', ['VU','Медиана мс','p90 мс','p95 мс','p99 мс','Ең үлкен мс'], [
        [fmt(metric(r,'users'),0),fmt(metric(r,'median_ms')),fmt(metric(r,'p90_ms')),fmt(metric(r,'p95_ms')),
         fmt(metric(r,'p99_ms')),fmt(metric(r,'max_ms'))] for r in rows
    ], [.5,1.3,1.2,1.2,1.2,1.6])
    heading('7 1 16 тапсырма Error Rate есептеу',2)
    p('Мен Error Rate көрсеткішін қате сұраныстар санын барлық аяқталған сұраныстар санына бөліп, 100-ге көбейту арқылы есептедім. Формула: Error Rate = қате сұраныстар / барлық аяқталған сұраныстар × 100%. HTTP қатесімен бірге JSON құрылымы мен бизнес нәтижесінің қатесі де failure болып есептеледі; HTTP 200 жауабындағы мағыналық қате де осы санға кіреді.')
    if rows:
        calculations=[]
        for row in rows:
            if metric(row,'requests'):
                calculations.append(fmt(metric(row,'users'),0)+' VU: '+fmt(metric(row,'errors'),0)+' / '+fmt(metric(row,'requests'),0)+' × 100 = '+fmt(metric(row,'error_rate_pct'))+'%')
        p('Мен [30,90) тұрақты өлшеу аралығы үшін мына нақты есептеулерді тіркедім: '+'; '.join(calculations)+'. Бастапқы requests.jsonl файлдарынан қайта есептеу error-rate-verification.json дәлелінде сақталды; 7 кестедегі қате саны мен Error % бағандары осы нәтижені көрсетеді.')
    p('RAM қауіпсіздік шегімен тоқтау сынақтың жеке мәртебесінде сақталды; Error Rate аяқталған HTTP және бизнес тексерулердің қателерін сипаттайды. Нөл байқалған қате тек өлшенген сұраныстарға қатысты. Stress сатыларының аяқталуы мен endurance орындалуы бөлек бағаланады; олардың мәртебесін 0.00% мәнінен шығарған жоқпын.')
    heading('7 2 17 тапсырма Throughput салыстыру',2)
    p('Мен Throughput көрсеткішін [30,90) аралығында аяқталған сұраныстар санын 60 секундқа бөлу арқылы салыстырдым. Нақты нәтижелер: baseline 74 / 60 = 1.233333 сұраныс/с; 10 VU — 737 / 60 = 12.283333; 25 VU — 1843 / 60 = 30.716667; 50 VU — 3700 / 60 = 61.666667; 100 VU — 7380 / 60 = 123.000000 сұраныс/с. Осы мәндер 7 кестеде дөңгелектеліп, Throughput графигінде салыстырылды; бастапқы деректермен тексеру throughput-verification.json файлында сақталды.')
    p('Мен 10 VU-дан 100 VU-ға өскенде пайдаланушы саны 10 есе, ал Throughput шамамен 10.01 есе өскенін анықтадым. Бір пайдаланушылық baseline-мен салыстырғанда 100 VU деңгейінде өсім шамамен 99.73 есе болды. Әр VU-ға шаққандағы қарқын шамамен 1.23 сұраныс/с болып сақталды. Бұл бірдей сценарий мен үзілістерде тексерілген диапазондағы өткізу қабілетінің пайдаланушы санына шамалас өскенін көрсетеді.')
    p('Мен Throughput-ты қате үлесімен және жауап уақытымен бірге бағаладым: осы тұрақты терезелерде қате саны 0 және p95 500 мс оқу шегінен төмен болды. Пайдаланушыда ойлану үзілісі бар жабық модель қолданылғандықтан, 123 сұраныс/с қолданбаның абсолютті максимал сыйымдылығы деп қабылданбайды. Әр деңгейдегі бір 60 секундтық өлшем өндірістік қуатқа кепілдік бермейді.')
    for row in rows:
        vu=metric(row,'users')
        if isinstance(vu,(int,float)) and all(metric(row,k) is not None for k in ('p95_ms','error_rate_pct','throughput_rps')):
            decisions=[('p95',metric(row,'p95_ms')<=get(criteria,'p95_ms_max',default=500)),
                       ('Error Rate',metric(row,'error_rate_pct')<=get(criteria,'error_rate_pct_max',default=1)),
                       ('Throughput',metric(row,'throughput_rps')>=vu*get(criteria,'throughput_rps_per_user_min',default=.7))]
            p(fmt(vu,0)+' VU критерийлерімен салыстыру: '+', '.join(name+' — '+('орындалды' if passed else 'орындалмады') for name,passed in decisions)+'.')
    for text in get(summary,'load_analysis_kz',default=[]):p(text)
    if not rows:p('Өлшем дерегі қолжетімсіз. Бұл бөлім орындалған сынақ ретінде бағаланбайды; lab11/logs қателерін қараңыз.')

    heading('8 100 пайдаланушыға арналған жоспар және нақты мәртебе')
    p('Жоспар: жеке тест серверін және 200 дайын аккаунтты қолдану; алдымен smoke пен прогрев; 5 пайдаланушы/с жылдамдықпен 100 VU-ға көтерілу; кемінде 60 с тұрақты кезең; бірдей 4:1 сценарийі мен үзілістер; p95 Error Rate Throughput CPU RSS және қолжетімді RAM жинау. Қауіпсіздік шегі іске қосуға дейін тексеріледі.')
    hundred=[r for r in rows if metric(r,'users')==100]
    stress100=[r for r in stress if metric(r,'users')==100]
    if hundred or stress100:
        p('Нақты мәртебе: 100 пайдаланушы деңгейі төмендегі деректерде орындалған. Бұл нәтиже жоспардан бөлек көрсетілді; тұрақты load және stress сатысының аралықтары өзара араластырылмайды.')
        table('9 кесте 100 VU деңгейінің нақты нәтижесі',['Кезең','Сұраныс','Қате %','RPS','p95 мс','Ұзақтығы с'],[[get(r,'name','phase','id',default='100 VU'),fmt(metric(r,'requests'),0),fmt(metric(r,'error_rate_pct'),3),fmt(metric(r,'throughput_rps')),fmt(metric(r,'p95_ms')),fmt(metric(r,'duration_s'))] for r in hundred+stress100],[1.4,1.0,1.0,1.0,1.2,1.4])
    else:p('Нақты мәртебе: 100 VU нәтижесі summary.json ішінде тіркелмеген. Сондықтан бұл деңгей осы есепте орындалған деп белгіленбейді.')
    heading('Мен 100 пайдаланушы тексеруін қалай орындадым',2)
    if hundred:
        row=hundred[0]
        p('Мен толық серияны іске қосқаннан кейін runner 100 пайдаланушы үшін жеке load100 профилін орындады. Ол сол 200 аккаунт пулынан әр VU-ға бөлек аккаунт бөліп, Locust-ты 100 VU, 5 VU/с өсу жылдамдығы және 100 с жалпы уақытпен қосты. Мен негізгі статистикаға [30,90) аралығын алдым. Нақты команданың барлық аргументтері '+get(row,'directory',default='runs/'+get(environment,'suite_id',default='серия')+'/load100')+'/parameters.json ішінде бар.')
        code('Locust параметрлері: -u 100 -r 5 -t 100s\nНысана: http://127.0.0.1:3111\nНегізгі өлшем: [30,90) секунд')
        p('Мен 100 VU кезінде бас беттің HTML жауабын, каталог пен іздеудің JSON деректерін, өнім сәйкестігін және әр аккаунттың себет әрекеттерін мағыналық тексерулер арқылы бақыладым. requests.jsonl CSV және ресурстық журналдарды оқып, '+fmt(metric(row,'requests'),0)+' сұраныс, '+fmt(metric(row,'errors'),0)+' қате, p95 '+fmt(metric(row,'p95_ms'))+' мс және '+fmt(metric(row,'throughput_rps'))+' сұраныс/с нәтижесін алдым. Соңынан Locust есебінің экранын дәлел ретінде сақтадым.')
    else:
        p('Мен 100 VU профилін сол оқшауланған орта мен алдын ала дайын аккаунттарға жоспарладым. Толық load100 терезесі тіркелмегендіктен, оны сәтті орындалды деп жазбадым. Stress ішінде толық 100 VU сатысы болса, оның мәртебесін жоғарыда бөлек көрсеттім.')

    heading('9 Stress сынағы')
    if any(get(run,'id')=='stress' for run in summary.get('runs',[])):
        p('Мен stress профилінде LAB11_PROFILE=stress параметрін беріп, VU санын уақыт бойынша өзгертуді Locust LoadTestShape класына тапсырдым. Бірдей қолданушы ағынын сақтап, 10 25 50 75 және 100 VU сатылары жоспарланған профильді іске қостым. Толық аяқталған сатылардың жеке аралықтарын салыстырдым. Қауіпсіздік watchdog журналы арқылы қатар тұрған терезелер мен RAM шегін бақыладым. Нақты орындалу төмендегі толық саты деректерімен анықталады.')
    else:p('Мен stress үшін LAB11_PROFILE=stress және Locust LoadTestShape негізіндегі сатылы профильді дайындадым. Соңғы серияда stress іске қосуы тіркелмегендіктен, төмендегі сипаттаманы жоспар ретінде қалдырдым.')
    stress_plan=get(plans,'stress',default={})
    p('Профиль 10 → 25 → 50 → 75 → 100 пайдаланушы сатыларынан тұрады. Жоспардың нақты параметрлері plans.json және locustfile.py ішінде берілген. Әр сатыдағы тұрақты интервал бастапқы өсу бөлігінен бөлек талданады. Жалпы профильдің уақыты шектелген.')
    if stress_plan:
        p('Жоспарлы жалпы уақыт '+fmt(get(stress_plan,'max_planned_seconds'),0)+' с. Әр сатының алғашқы 15 секунды тұрақты өлшемнен шығарылады; келесі 60 секунд есептеледі. Өсу жылдамдығы 5 VU/с.')
    table('10 кесте Stress сатыларының нәтижелері',['Кезең','VU','Сұраныс','Error %','RPS','p95 мс','Ұзақтығы с'],[[get(r,'name','phase',default='саты'),fmt(metric(r,'users'),0),fmt(metric(r,'requests'),0),fmt(metric(r,'error_rate_pct'),3),fmt(metric(r,'throughput_rps')),fmt(metric(r,'p95_ms')),fmt(metric(r,'duration_s'))] for r in stress],[1,.45,1,.9,.9,1.05,1.1])
    if not stress:p('Нақты мәртебе: толық stress өлшеу сатысы тіркелмеген. Жоспар мен сценарий дайын болғанымен, бұл бөлім сәтті орындалған stress нәтижесі болып саналмайды.')
    for row in stress:p('Stress '+get(row,'name','phase',default='саты')+' нақты аралығы UTC: ['+get(row,'start_utc',default='тіркелмеген')+', '+get(row,'end_utc',default='тіркелмеген')+').')
    for text in get(summary,'stress_analysis_kz',default=[]):
        if text!=get(summary,'limit_statement_kz'):p(text)
    boundary=get(get(summary,'status',default={}), 'performance_boundary',default={})
    if boundary.get('status')=='resource_limited':
        reached=get(boundary,'highest_observed_users',default='тіркелмеген')
        completed_target=get(boundary,'highest_completed_stress_target',default='тіркелмеген')
        p('Мен stress кезінде RAM қауіпсіздік шегі іске қосылғанын тіркедім. Ең жоғары бақыланған жүктеме '+scalar(reached)+' VU, ал толық аяқталған ең жоғары тұрақты саты '+scalar(completed_target)+' VU болды. Қалған сатыларды толық өлшенді деп көрсетпедім. Бұл компьютердегі қолжетімді RAM шектеуі; ол ShopKZ қолданбасының істен шығу нүктесі анықталды дегенді білдірмейді.')
        stress_run=next((run for run in summary.get('runs',[]) if run.get('id')=='stress'),{})
        origin=Path(get(stress_run,'source_suite_directory',default=chosen_suite))
        lifecycle=read_json(origin/'stress'/'lifecycle.json',{})
        if lifecycle.get('elapsed_s') is not None:p('Нақты stress өмірлік циклінің ұзақтығы '+fmt(lifecycle['elapsed_s'],3)+' с болды. 75 VU сатысы толық аяқталмады; 100 VU stress сатысына жеткен жоқпын. 100 VU тұрақты load сынағының жоғарыдағы нәтижесі жеке орындалған өлшем болып қалады.')
    if boundary.get('status')!='resource_limited':p(get(summary,'limit_statement_kz',default='Жүктеме шегі туралы қорытынды тек нақты орындалған диапазонға қатысты жасалады. Деградация анықталмаса, тексерілген диапазонда ақау нүктесі табылмады деп жазылады; бұл шексіз өнімділікке дәлел емес.'))

    heading('10 Spike сынағы және қалпына келу')
    if any(get(run,'id')=='spike' for run in summary.get('runs',[])):
        if boundary.get('status')=='resource_limited':
            p('Негізгі серия stress кезінде ресурстық шартпен тоқтағаннан кейін мен spike сынағын бөлек командамен іске қостым. Runner жаңа оқшауланған БД және жаңа жергілікті сервер экземплярын дайындады. Бұл іске қосу негізгі load нәтижелерімен біріктіріліп орташаланған жоқ; оның деректері жеке папкада қалды.')
            code('.\\lab11\\.venv\\Scripts\\python.exe lab11\\run_suite.py --only spike')
        p('Мен spike профилінде LAB11_PROFILE=spike параметрін қолдандым. LoadTestShape арқылы жүктемені 5 VU-дан 100 VU-ға жылдам көтеріп, кейін 5 VU-ға қайтаруды тапсырдым. Сұраныстарды уақыт белгісіне қарай before spike recovery аралықтарына бөлдім; соңғы 30 секундта HTTP және толық бизнес циклдерінің қайта орындалуын бөлек бағаладым. Толық кезең болмаса, қалпына келді деген қорытынды жасамадым.')
    else:p('Мен spike үшін LAB11_PROFILE=spike және 5 → 100 → 5 профилін дайындадым. Соңғы деректерде іске қосу тіркелмегендіктен, секіру мен қалпына келуді орындалған нәтиже деп жазбадым.')
    p('Профиль аз жүктемеден басталып, 100 VU-ға күрт өседі және қайта 5 VU-ға түседі. Секірудің басындағы кіру толқыны мен тұрақты жоғары жүктеме бірдей әсер емес. Секіру алдындағы, секіру кезіндегі және төмендегеннен кейінгі интервалдар бөлек есептеледі.')
    p('Жоспарлы уақыт 165 с: алғашқы 5 VU кезеңі 45 с; 100 VU кезеңі 60 с; соңғы 5 VU кезеңі 60 с. Секіру кезіндегі өсу жылдамдығы 100 VU/с. Өлшеу аралықтары: before [15,45), spike [45,105), recovery [110,165). Соңғы 30 секунд [135,165) қалпына келуді қосымша бағалауға арналған.')
    table('11 кесте Spike кезеңдерінің нәтижелері',['Кезең','VU','Сұраныс','Қате','Error %','RPS','p95 мс'],[[get(r,'name','phase',default='кезең'),fmt(metric(r,'users'),0),fmt(metric(r,'requests'),0),fmt(metric(r,'errors'),0),fmt(metric(r,'error_rate_pct'),3),fmt(metric(r,'throughput_rps')),fmt(metric(r,'p95_ms'))] for r in spike],[1.25,.45,1,.65,.9,.9,1.05])
    if not spike:p('Нақты мәртебе: толық spike кезеңі тіркелмеген. Қалпына келу туралы қорытынды жасауға жарамды толық интервал жоқ.')
    if spike:
        table('Қосымша кесте Spike жауаптарының таралуы',['Кезең','Медиана мс','p90 мс','p95 мс','p99 мс','Ең үлкен мс'],[[get(r,'name','phase',default='кезең'),fmt(metric(r,'median_ms')),fmt(metric(r,'p90_ms')),fmt(metric(r,'p95_ms')),fmt(metric(r,'p99_ms')),fmt(metric(r,'max_ms'))] for r in spike],[1.3,1.2,1.1,1.1,1.1,1.2])
        p('Секіру кезіндегі p95 барлық сирек ұзақ жауапты қамтымайды. Сондықтан p99 және максимум бөлек берілген; алғашқы login толқыны уақыт графигінде және бастапқы маршрут статистикасында да тексеріледі.')
    for row in spike:p('Spike '+get(row,'name','phase',default='кезең')+' нақты аралығы UTC: ['+get(row,'start_utc',default='тіркелмеген')+', '+get(row,'end_utc',default='тіркелмеген')+').')
    recovery = get(summary,'recovery',default={})
    if recovery:p('Қалпына келу бақылауы: '+scalar(recovery))
    for text in get(summary,'spike_analysis_kz',default=[]):p(text)
    jump=next((row for row in spike if get(row,'name','phase')=='spike'),None)
    if jump:
        p('Мен секіру аралығында p95 '+fmt(metric(jump,'p95_ms'))+' мс болғанымен, p99 '+fmt(metric(jump,'p99_ms'))+' мс және максимум '+fmt(metric(jump,'max_ms'))+' мс-қа жеткенін байқадым. Орташа уақыт '+fmt(metric(jump,'mean_ms'))+' мс. Бұл қысқа мерзімді ұзақ жауаптар болғанын көрсетеді; барлық сұраныс бірдей жылдам өтті деп қорытынды жасамадым. Осы аралықта setup және login толқыны бар, бақыланған VU саны 5-тен 100-ге өсті.')
    resources=[]
    for run in summary.get('runs',[]):
        if get(run,'resources_samples') is not None:
            resources.append([get(run,'id','name',default='-'),fmt(get(run,'server_cpu_pct_max')),
                              fmt(get(run,'server_rss_mib_max')),fmt(get(run,'resources_samples'),0)])
    if resources:
        table('Қосымша кесте Сервер процесінің ресурстық бақылауы',['Іске қосу','CPU ең көбі %','RSS ең көбі MiB','Үлгі саны'],resources,[1.5,1.8,1.8,1.9])
        p('Бұл мәндер тек қолжетімді мониторинг үлгілерінің максимумдары. CPU пайызын бөлек ядроға қатысты түсіндіру қажет; RSS — процесс жадысының резидент бөлігі. Қысқа немесе тоқтатылған іске қосуда аз үлгі ресурстық шек туралы қорытынды жасауға жеткіліксіз.')

    heading('11 Endurance сынағының орындалатын жоспары')
    p('Мен endurance үшін 25 пайдаланушысы бар төрт сағаттық профильді жоспарлап, сценарийге қостым. Ұзақ тұрақты жүктемеде RSS уақыт трендін және әр терезедегі p95 Error Rate RPS өзгерісін тексеруді белгіледім. Осы жұмыс барысында көпсағаттық профильді нақты орындаған жоқпын, сондықтан бұл бөлімнің мәртебесі — жоспар.')
    p('Мәртебе: жоспар дайын, көпсағаттық сынақ бұл жұмыста орындалған жоқ. Жоспарлы жүктеме — 25 VU, ұзақтығы — '+endurance_label+' сағат. Дәл сол сценарий, жеке аккаунттар және оқшауланған БД пайдаланылады. Негізгі команда README_RU.md ішінде берілген.')
    p(get(endurance_plan,'status_note_kz',default='Ұзақ сынақ жоспары нақты орындалған қысқа сынақтардан бөлек көрсетілді.'))
    p('Сервер CPU RSS қолжетімді RAM және белсенді VU тұрақты аралықпен жазылады; уақыт терезелерінде p95 RPS және Error Rate есептеледі. Алғашқы және соңғы тұрақты аралықтар салыстырылады. RAM өсуі бір рет секірумен емес, уақыт трендімен бағаланады. Нақты sampling және терезе ұзақтығы plans.json ішінде сақталған.')
    p(get(endurance_plan,'acceptance_kz',default='Тұрақты жүктемедегі p95 ≤ 500 мс, қате үлесі ≤ 1%, RPS ≥ 17.5 және RSS тұрақты тренді талап етіледі; ықтимал жады ағып кетуі қосымша профильдеумен расталады.'))
    p('Тоқтату: сервер жоғалса; қолжетімді RAM 1 GiB-тан азайса; сервер RSS 1 GiB-тан асса; үш қатар 10 секундтық терезеде p95 2000 мс-тан не Error Rate 5%-дан асса. Тек сынақ жасаған процестер тоқтатылады.')

    heading('12 Графиктер және оларды түсіндіру')
    heading('12 1 19 тапсырма Өнімділік графиктерін құру',2)
    p('Мен графиктерді осы жұмыста сақталған нақты CSV және JSONL деректерінен құрдым. Әр тұрақты деңгейдің p95 мәнін жеке бастапқы сұраныстардан nearest rank тәсілімен, Throughput мәнін сұраныс саны мен нақты уақыттан, Error Rate мәнін қате үлесінен алдым. Жеке іске қосулардың перцентильдерін орташалаған жоқпын. Графиктердің дереккөздері мен файлдары performance-charts-verification.json дәлелінде тексеріледі.')
    p('Мен алты негізгі графикті дайындадым: p95 және VU — кідіріс өзгерісін; Throughput және VU — өткізу қабілетінің өсуін; Error Rate және VU — қателер үлесін көрсетеді. Stress және spike уақыт графиктерінде жүктеме мен жауап уақытын қатар қойдым. CPU және RAM графигінде сервер процесі мен жүйенің қолжетімді жадысын уақыт бойынша бердім. Stress суреті нақты тоқтаған жерінде аяқталады; орындалмаған 100 VU stress сатысына өлшем нүктесін қоспадым.')
    p('Қосымша RAM preflight суреті сынақ алдындағы бос жадыны көрсетеді және жүктемелік нәтиже болып саналмайды. Bottleneck диагностикасының бөлек графигі 18 тапсырмадағы кіру толқыны мен кейінгі аралықтарды салыстырады. Бұл зерттеу үшін кейін қаралған терезелер; негізгі қабылдау аралықтары мен критерийлер өзгертілмеді. Барлық суреттердің мағынасы төмендегі жеке қолтаңбаларда түсіндірілді.')
    caption_map={
        'p95_vs_users':'Тұрақты жүктемедегі p95 жауап уақыты және пайдаланушы саны',
        'throughput_vs_users':'Тұрақты жүктемедегі өткізу қабілеті және пайдаланушы саны',
        'error_rate_vs_users':'Тұрақты жүктемедегі қате үлесі және пайдаланушы саны',
        'stress_timeline':'Stress кезінде жүктеме мен жауап уақытының өзгеруі',
        'spike_timeline':'Spike кезінде жүктеме мен жауап уақытының өзгеруі',
        'resources_timeline':'Сервер CPU және RSS жадысының уақыт бойынша өзгеруі',
        'resource_timeline':'Сервер CPU RSS және қолжетімді RAM уақыт бойынша',
        'bottleneck_latency':'Кіру толқынының жауап уақыты және кейінгі қалпына келу диагностикасы',
    }
    chart_expl={
        'p95_vs_users':'Әр нүкте жеке тұрақты аралықтың бастапқы сұраныстарынан есептелген. Y осі логарифмдік шкалада берілген және суретте белгіленген. Критерий сызығы алдын ала белгіленген шекті көрсетеді; нүктелердің арасындағы сызық өлшенбеген деңгейге кепілдік бермейді.',
        'throughput_vs_users':'Үзілістері бар жабық модельде VU өскенде аяқталған сұраныстар саны өседі. Бұл график нөлдік үзілістегі максимал өткізу қабілетін өлшемейді.',
        'error_rate_vs_users':'Нөл пайыз — тек өлшенген сұраныстар жиынында семантикалық және HTTP қате тіркелмегенін білдіреді. Аз үлгі сирек қателердің жоқтығын дәлелдемейді.',
        'stress_timeline':'Сатылы жүктеме мен уақыт терезелерінің p95 мәндері бірге берілген. Өсу басындағы login құны тұрақты сатының нәтижесінен бөлек қаралады.',
        'spike_timeline':'Жүктеменің күрт өсуі және төмендеуі кезіндегі latency өзгерісі қалпына келу уақытын бағалауға мүмкіндік береді. Жеке терезелердің p95 мәндері жалпы p95 ретінде орташаланбайды.',
        'resources_timeline':'CPU бір процесс ядросының пайызымен және RSS нақты физикалық резидент жадымен берілген. Мониторингтің өз шығыны бар; ортақ компьютердегі басқа процестер де нәтиже береді.'
        ,'resource_timeline':'CPU бір логикалық ядроның пайызы ретінде, процесс жады RSS MiB арқылы берілген. Қолжетімді RAM жүйеге қатысты; қауіпсіздік шегімен салыстыру компьютердегі бос ресурс тапшылығын көрсетеді, бірақ қолданбаның тар орнын дәлелдемейді.'
        ,'bottleneck_latency':'Сурет сақталған spike сұраныстарынан есептелген диагностикалық салыстыруды көрсетеді. [45,55) бастапқы кіру толқыны мен [60,100) кейінгі 100 VU аралығы зерттеу үшін бөлек қаралды; негізгі spike [45,105) статистикасы сақталды. 500 мс-тан ұзақ жауаптар саны баяу жауаптарды сипаттайды; HTTP және мағыналық Error Rate 0% күйінде қалды. Login операциясының ұзақ уақыты байқалды, ал түбір себептің нақты үлестері профильдеумен оқшауланбаған.'
    }
    manifest=read_json(LAB/'charts'/'manifest.json',get(summary,'charts',default=[]))
    if isinstance(manifest,dict):manifest=get(manifest,'charts','figures',default=[])
    charts=[]
    for item in manifest:
        item={'path':item} if isinstance(item,str) else item
        path=Path(item.get('path',''))
        if not path.is_absolute():path=LAB/path
        if not path.exists():path=LAB/'charts'/Path(item.get('path','')).name
        charts.append((path,item.get('caption_kz',item.get('caption'))))
    if not charts:charts=[(path,None) for path in sorted((LAB/'charts').glob('*.png'))]
    for n,(path,cap) in enumerate(charts,1):
        key=path.stem
        if key=='resource_timeline':
            resource_rows=get(read_json(LAB/'resource-summary.json',{}),'rows',default=[])
            if resource_rows:
                status_labels={'completed':'Аяқталды','resource_stop':'Ресурс шегі'}
                table('Қосымша кесте Әр толық іске қосу кезіндегі ресурстардың шеткі мәндері',
                      ['Іске қосу','CPU max % бір ядро','RSS max MiB','Бос RAM min MiB','Мәртебе'],
                      [[row['profile'],fmt(row['server_cpu_pct_one_core_max']),fmt(row['server_rss_mib_max']),
                        fmt(row['available_ram_mib_min']),status_labels.get(row['status'],row['status'])]
                       for row in resource_rows],[1.0,1.2,1.2,1.4,2.2])
                p('Бұл кесте бүкіл іске қосу кезеңінің шеткі мәндерін қамтиды: дайындық, ramp-up, login және аяқтау да кіреді. Олар тұрақты [30,90) терезенің орташа ресурстық мәндері емес. CPU бір логикалық ядроға қатысты; RSS сервер процесіне, ал бос RAM бүкіл жүйеге қатысты. Негізгі серия мен бөлек spike әртүрлі оқшауланған сервер процестерінде орындалды. Дереккөздер resource-summary.json файлында көрсетілген.')
        figure(path,f'{n} сурет '+(cap or caption_map.get(key,key.replace('_',' '))), chart_expl.get(key,'График бастапқы іске қосу деректерінен құрылған; осьтер мен уақыт аралықтары суретте көрсетілген.'))

    heading('13 Нақты іске қосулардың скриншоттары')
    p('Төмендегі суреттер осы жұмыс барысында алынған. Скриншоттар бастапқы CSV JSONL және журналдардың орнына жүрмейді; олар интерфейсті және нәтиже экрандарын оқуға көмектеседі. lab10 суреттері бұл жұмыстың жүктемелік дәлелі ретінде пайдаланылмайды.')
    p('Locust HTML экраны бүкіл іске қосудың жинақталған статистикасын көрсетеді: оған ramp-up және login сұраныстары да кіреді. Ал осы есептегі baseline және load кестелері тек [30,90) аралығындағы 60 секундты қамтиды. Сондықтан экрандағы жалпы сұраныс саны мен перцентильдер негізгі тұрақты кестемен бірдей болуы міндетті емес; бұл екі түрлі нақты есептеу аралығы.')
    smanifest=read_json(LAB/'screenshots'/'manifest.json',[])
    if isinstance(smanifest,dict):smanifest=get(smanifest,'screenshots','figures',default=[])
    shots=[]
    for item in smanifest:
        item={'path':item} if isinstance(item,str) else item
        path=Path(item.get('path',''))
        if not path.is_absolute():path=LAB/path
        if not path.exists():path=LAB/'screenshots'/Path(item.get('path','')).name
        shots.append((path,item.get('caption_kz',item.get('caption'))))
    if not shots:shots=[(path,None) for path in sorted((LAB/'screenshots').glob('*.png'))]
    for n,(path,cap) in enumerate(shots,len(charts)+1):
        figure(path,f'{n} сурет '+(cap or path.stem.replace('_',' ')),screenshot=True)

    heading('14 Тар орындарды талдау')
    analysis=get(summary,'bottleneck_analysis_kz','analysis_kz',default=[])
    if isinstance(analysis,str):analysis=[analysis]
    for text in analysis:p(text)
    if not analysis:
        p('Бақылау мен себеп туралы жорамал бөлінеді. Кідіріс өсуі өздігінен SQLite CPU немесе Node.js тар орын екенін дәлелдемейді. Тар орынға сенімді қорытынды жасау үшін уақыттық корреляция, процесс ресурстары және профильдеу қажет.')
    p('Кодты қарау login ішінде bcrypt.compareSync синхронды тексеруін және каталогта өнімдер үшін пікір сұраныстары орындалатынын көрсетеді. Бұлар қосымша профильдеуге үміткерлер. Осы кодтық белгілердің өзі нақты шектеуші ресурс дәлелі емес. Каталог деректерінің шағын көлемі өндірістік көлемге экстраполяция жасауға мүмкіндік бермейді.')
    p(get(summary,'change_statement_kz',default='ShopKZ қолданба файлдары мен бұрынғы түзетулері сақталды. Осы жұмыста жүктеме сценарийі, оқшаулау қорғанысы, мониторинг және есеп құралдары қосылды. Өнімділікке қатысты расталған шағын өнім ақауы анықталмағандықтан, қолданбаға оңтайландыру енгізілмеді.'))
    heading('14 1 18 тапсырма Bottleneck талдауы',2)
    p('Мен сақталған spike сұраныстарын, сервер журналын және Node CPU өлшемдерін уақыт бойынша салыстырып, расталған баяу операцияны жаппай кіру кезеңінен таптым. 5 VU-дан 100 VU-ға өткенде қосылған 95 аккаунттың login сұраныстары шамамен 37 мс ішінде басталған. Осы 95 сұраныстың орташа уақыты 3996.70 мс, медианасы 4449.68 мс, p95 5965.42 мс, максимумы 5971.39 мс болды. 94 login жауабы 2 секундтан ұзақ күтті; HTTP не мағыналық қате тіркелген жоқ.')
    forensic=read_json(LAB/'bottleneck-analysis.json',{})
    diagnostic_labels={'before':'Секіруге дейін','initial_burst':'Бастапқы кіру толқыны','later_high_load':'Кейінгі тұрақты 100 VU','final_recovery':'Соңғы қалпына келу'}
    diagnostic_rows=[]
    for window in get(forensic,'windows',default=[]):
        diagnostic_rows.append([diagnostic_labels.get(window['name'],window['name']),
                                '['+fmt(window['start_elapsed_s'],0)+','+fmt(window['end_elapsed_s'],0)+')',
                                fmt(window['requests'],0),fmt(window['p95_ms']),fmt(window['errors'],0)])
    if diagnostic_rows:table('Қосымша кесте Кіру толқынын локализациялау үшін диагностикалық аралықтар',['Аралық','Секунд','Сұраныс','p95 мс','Қате'],diagnostic_rows,[2.2,1.2,1.2,1.3,1.1])
    p('Бұл қосымша диагностикалық аралықтарды себепті зерттеу үшін кейін қарадым. Негізгі spike [45,105) және тұрақты load [30,90) аралықтары мен алдын ала бекітілген критерийлер өзгерген жоқ. [45,55) кезеңіндегі сервер CPU орташа 68.09%, максимум 101.50% бір логикалық ядроға қатысты болды. Кейінгі [60,100) кезеңінде 4943 сұраныстың p95 мәні 10.16 мс-қа, ал соңғы 30 секундта 6.81 мс-қа түсті.')
    p('Секіру аралығындағы 500 мс-тан ұзақ 170 жауаптың 94-і login, 71-і бастапқы setup DELETE, ал 5-еуі негізгі бизнес әрекеттері болды: басты бет 2, каталог 1, тауар 1 және себетке қосу 1. Мен мұны жаппай авторизация кезеңіндегі ортақ күту белгісі ретінде тіркедім. Бұл бақылау қолданбаның жалпы сыйымдылық шегі немесе SQLite тар орны дәлелденді деген қорытынды емес.')
    p('Кодтағы bcrypt.compareSync синхронды пароль тексеруі мен CPU өсуінің қатар келуі авторизация кезіндегі CPU жұмысы және кезек күтуі туралы күшті болжамды қолдайды. CPU профилі, event-loop delay және бақыланатын A/B салыстыруы болмағандықтан, нақты себептердің үлесі оқшауланбаған. Клиент пен сервер таймерлерінің шекарасы әртүрлі, ортақ request ID жоқ; олардың перцентильдерін азайтып, дәл кезек уақытын немесе таза bcrypt уақытын есептеген жоқпын.')
    p('Мен расталмаған шағын түзету енгізбедім: тұрақты критерийлер орындалды, ал bcryptjs async compare сол JavaScript CPU жұмысын автоматты түрде параллель етпейді. Келесі қадам ретінде login профилін және event-loop өлшемін жинап, негізделген өзгерісті дәл сол сценариймен салыстыруды ұсындым. Дәлелдер bottleneck-analysis.json және bottleneck-independent-review.json файлдарында сақталды; жаңа жүктеме іске қосылған жоқ.')

    heading('15 Ұсыныстар және шектеулер')
    for text in get(summary,'recommendations_kz',default=[
        'Келесі кезеңде жүктеме генераторын бөлек компьютерге шығарып, сервер ресурстарымен бәсекені азайту және production тәрізді ортада сол сценарийді қайталау.',
        'Өнімдер мен пікірлер көлемін басқарылатын fixture арқылы арттырып, SQL және event loop профилін жинау; оңтайландыруды дәлелденген әсеріне қарай таңдау.',
        'Көпсағаттық endurance жоспарын жеке уақытта орындап, RSS трендін және ұзақ уақыттағы latency өзгерісін тексеру.',
        'Нақты браузердегі rendering пен Web Vitals үшін бөлек браузер өнімділік өлшемін жүргізу.'
    ]):p(text)
    for text in get(summary,'limitations_kz',default=[
        'Бір жергілікті компьютер, бір сервер процесі және SQLite оқу деректері қолданылды. Тест интернет, желі кідірісі, өндірістік деректер көлемі немесе көлденең масштабтауды қамтымайды.',
        'Негізгі әрекеттерде пайдаланушы үзілістері бар; бұл абсолютті максимал RPS тесті емес. Бір реттік қысқа іске қосулар кездейсоқ фондық жүктемеге сезімтал.',
        'Тұрақты өлшемдер прогрев пен ramp-up әсерінен бөлек берілді. Кіру толқыны spike кезінде жеке әсер етеді. Көпсағаттық endurance орындалған жоқ.',
        'Нөл қате тек нақты өлшенген сұраныстарға қатысты. Шағын үлгіде сирек ақаулар байқалмауы мүмкін.'
    ]):p(text)
    p('Windows venv іске қосуында Python launcher жеке процесс болып шықты. Алғашқы load_cpu және load_rss бастапқы өрістері осы launcher-ді ғана сипаттайды. Бұл есепте сервердің нақты Node CPU және RSS көрсеткіштері қолданылды. Нақты Locust процесс ағашының кейінгі бөлек бақылауының қамтуы audit файлында көрсетілген; ол baseline аралығын ішінара ғана қамтиды. Бұл өлшеу инфрақұрылымының түзетуі, қолданба өнімділігін өзгерту емес.')
    render_status=read_json(LAB/'word-render-status.json',{})
    if render_status.get('status')=='failed':p('Word нұсқасының автоматты бетке түрленуі осы ортада орындалмады; DOCX құрылымы тексерілді, ал PDF сол мазмұннан жеке жасалып, беттері қаралды. Word-та нақты беттелу қосымша тексеруді қажет етеді.')

    heading('16 20 тапсырма Қорытынды есеп')
    if initial100:
        p('Мен ShopKZ жобасының оқшауланған жергілікті экземплярында Locust арқылы нақты HTTP сынақтарын орындап, нәтижелерін кестелермен, графиктермен және скриншоттармен қорытындыладым. Бірдей 60 секундтық тұрақты аралықта 100 VU үшін '+fmt(metric(initial100,'requests'),0)+' сұраныс, '+fmt(metric(initial100,'throughput_rps'))+' сұраныс/с, p95 '+fmt(metric(initial100,'p95_ms'))+' мс және '+fmt(metric(initial100,'errors'),0)+' қате тіркедім. 1 10 25 50 және 100 VU тұрақты деңгейлері алдын ала бекітілген оқу критерийлеріне сәйкес келді.')
        p('Мен stress кезінде ең жоғары 75 VU-ға жеттім, бірақ қолжетімді RAM 994 MiB болғанда қорғаныс сынақты тоқтатты; 100 VU stress сатысы аяқталған жоқ және қолданбаның істен шығу шегі дәлелденбеді. Spike кезіндегі 95 жаңа login сұранысының p95 мәні 5965.42 мс болды: кіру толқыны баяу операция ретінде расталды, ал bcrypt түбір себеп ретінде жеке профильмен оқшауланбады. Соңғы 30 секундта 183 сұраныстың p95 мәні 6.81 мс болып, HTTP және бизнес критерийлері бойынша қалпына келу расталды. Төрт сағаттық endurance жоспарын дайындадым; оны орындалған ұзақ сынақ ретінде көрсетпедім. Бастапқы деректер, шектеулер және 20 тапсырманың мәртебесі осы қорытынды есепте сақталды.')
    else:
        conclusion=get(summary,'conclusion_kz',[])
        if isinstance(conclusion,str):conclusion=[conclusion]
        for text in conclusion:p(text)
        if not conclusion:p('Қорытынды кестелердегі нақты өлшемдер мен алдын ала бекітілген критерийлер арқылы бағаланады. Тек сценарий файлының болуы оның сәтті орындалғанын білдірмейді. Әр тесттің мәртебесі журналмен және бастапқы деректермен дәлелденеді.')

    heading('17 Барлық 20 тапсырманың файлдар мен есеп бөлімдеріне сәйкестігі')
    p('Мен әр тапсырманың нақты мәртебесін есеп бөлімімен және тексеруге болатын файлдармен байланыстырдым. Төмендегі жолдар package.json орналасқан ShopKZ_Modern жоба түбірінен есептеледі. Әр файл жеке жолда берілген. Толық сәйкестік assignment-traceability.json және assignment-traceability.csv файлдарында да сақталды. Негізгі нәтижелер 7 8 10 11 кестелерде, ресурстар қосымша кестелерде, ал көрнекі салыстырулар 12 бөлімдегі сегіз графикте берілген.')
    traceability=read_json(LAB/'assignment-traceability.json',{})
    assignments=get(traceability,'assignments',default=[])
    expected={item['id']:item['text'] for item in method.get('assignments',[])}
    if len(assignments)!=20 or {item['id'] for item in assignments}!=set(range(1,21)):
        raise ValueError('assignment-traceability.json must contain all 20 assignments exactly once.')
    for item in assignments:
        if item['task_kz']!=expected.get(item['id']):raise ValueError('Traceability task text differs from the original methodology.')
        for evidence_file in item['evidence_files']:
            target=(LAB.parent/evidence_file).resolve()
            if not target.is_relative_to(LAB.parent.resolve()) or not target.is_file():
                raise ValueError('Traceability evidence must be an existing concrete project file: '+evidence_file)
    table('12 кесте 20 тапсырманың мәртебесі есеп бөлімі және нақты файлдары',
          ['№','Әдістемедегі тапсырма','Мәртебе','Есеп бөлімі','Нақты файлдар'],
          [[item['id'],item['task_kz'],item['status_kz'],'\n'.join(item['report_sections']),
            '\n'.join(item['evidence_files'])] for item in assignments],[.3,1.65,.85,1.1,3.1])

    heading('18 Бақылау сұрақтарына жауаптар')
    p('Сұрақтар downloadPdfUmkd.pdf әдістемесінің 50–52 беттеріндегі 11 жұмыстан алынды. Түпнұсқа бөлім lab11/methodology ішінде сақталған.')
    for question in method.get('control_questions',[]):
        heading(str(question['id'])+' '+question['text'].rstrip('?'),2)
        p(question.get('answer_kz','Жауап тіркелмеген.'))

    heading('19 Пайдаланылған дереккөздер және материалдар')
    p('1. downloadPdfUmkd.pdf. Практикалық жұмыс 11, PDF беттері 50–52. SHA256 '+get(method,'source_sha256',default='тіркелмеген')+'. Нақты PDF-тен pypdf арқылы жаңа мәтін алынған.')
    p('2. ShopKZ_Modern server.js db.js utils.js және package.json. Нақты маршруттар, SHOPKZ_DB_PATH және сессия механизмі.')
    p('3. Locust ресми құжаттамасы: https://docs.locust.io/ — HttpUser, tasks, wait_time, LoadTestShape, CSV және HTML есептері.')
    sources=read_json(LAB/'methodology'/'sources.json',{})
    for source in get(sources,'sources',default=[]):
        if source.get('url'):p(source['title']+'. '+source['url']+'. '+source.get('usage_kz',''))
    p('4. lab11/locustfile.py және seed.cjs — орындалатын сценарий мен оқшауланған деректерді дайындау.')
    p('5. lab11/runs — бастапқы Locust CSV JSONL stdout stderr сервер және ресурстық журналдар; lab11/summary.json — осы деректердің есептелген қорытындысы.')
    p('6. lab11/README_RU.md — орнату, қайталау және процестерді тоқтату; lab11/DEFENSE_RU.md — қорғауға арналған түсіндірме.')
    if plans:p('Endurance және 100 VU қайталану параметрлері lab11/plans.json файлында да сақталған.')
    return blocks


def write_html(blocks):
    esc=html.escape
    body=['<section class="cover"><p>ПРАКТИКАЛЫҚ ЖҰМЫС 11</p><h1>ShopKZ өнімділігін және жүктемесін сынау</h1><p>Performance және Load Testing</p><p>Орындаушы __________________________________</p><p>Тобы _______________________________________</p><p>Оқытушы ____________________________________</p><p>2026</p></section>']
    for b in blocks:
        if b['type']=='heading':body.append(f'<h{b["level"]+1}>{esc(b["text"])}</h{b["level"]+1}>')
        elif b['type']=='p':body.append('<p>'+esc(b['text'])+'</p>')
        elif b['type']=='code':body.append('<pre><code>'+esc(b['text'])+'</code></pre>')
        elif b['type']=='table':
            body.append('<figure class="table"><figcaption>'+esc(b['caption'])+'</figcaption><table><thead><tr>'+''.join('<th>'+esc(h)+'</th>' for h in b['headers'])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(c).replace('\n','<br>')+'</td>' for c in r)+'</tr>' for r in b['rows'])+'</tbody></table></figure>')
        elif b['type']=='figure':
            body.append('<figure class="image '+('screenshot' if b['screenshot'] else '')+'"><img src="'+esc(b['path'].replace('\\','/'))+'" alt="'+esc(b['caption'])+'"><figcaption>'+esc(b['caption'])+'</figcaption></figure>')
            if b['text']:body.append('<p>'+esc(b['text'])+'</p>')
    (LAB/'report.html').write_text('''<!doctype html><html lang="kk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ShopKZ практикалық жұмыс 11</title><style>
    *{box-sizing:border-box}body{max-width:1100px;margin:auto;padding:40px;color:#000;background:#fff;font:17px/1.55 Arial,sans-serif}h1{font-size:34px}h2{margin-top:2.2em;font-size:26px}h3{font-size:20px;margin-top:1.5em}p{margin:.7em 0}pre{font-size:14px;white-space:pre-wrap;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border:1px solid #aaa;padding:9px;text-align:left;overflow-wrap:anywhere}th{background:#eee}figure{margin:1.6em 0}figure img{display:block;max-width:100%;height:auto;margin:auto}figcaption{font-size:15px;font-weight:bold;margin:9px 0}.cover{padding:70px 15px 110px;text-align:center}.cover h1{max-width:700px;margin:45px auto}.cover p{margin:30px} @media print{body{max-width:none;padding:0;font-size:11pt;line-height:1.3}h2,h3{break-after:avoid}figure{break-inside:avoid}.cover{break-after:page}table{font-size:9pt}thead{display:table-header-group}.screenshot{break-before:page} .image img{max-height:8in;object-fit:contain}} </style></head><body>'''+''.join(body)+'</body></html>',encoding='utf-8')


def set_cell(cell, text, bold=False, center=False, size=9):
    cell.text=''
    p=cell.paragraphs[0]
    p.paragraph_format.space_after=Pt(3)
    p.paragraph_format.space_before=Pt(3)
    p.paragraph_format.line_spacing=1.05
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    r=p.add_run(text);r.bold=bold;r.font.name=FONT;r.font.size=Pt(size);r.font.color.rgb=BLACK
    cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
    tcpr=cell._tc.get_or_add_tcPr()
    mar=OxmlElement('w:tcMar')
    for side in ('top','left','bottom','right'):
        el=OxmlElement('w:'+side);el.set(qn('w:w'),'90');el.set(qn('w:type'),'dxa');mar.append(el)
    tcpr.append(mar)


def write_docx(blocks):
    doc=Document()
    section=doc.sections[0]
    section.page_width=Inches(8.5);section.page_height=Inches(11)
    section.top_margin=Inches(.65);section.bottom_margin=Inches(.65)
    section.left_margin=Inches(.75);section.right_margin=Inches(.75)
    for name in ('Normal','Title','Subtitle','Heading 1','Heading 2','Caption'):
        style=doc.styles[name];style.font.name=FONT;style.font.color.rgb=BLACK
        style.font.size=Pt(11 if name=='Normal' else {'Title':25,'Subtitle':15,'Heading 1':15,'Heading 2':12,'Caption':10}[name])
        style.paragraph_format.space_after=Pt(7)
        if name in ('Heading 1','Heading 2'):style.paragraph_format.keep_with_next=True
    doc.styles['Normal'].paragraph_format.line_spacing=1.13
    p=doc.add_paragraph('ПРАКТИКАЛЫҚ ЖҰМЫС 11');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before=Inches(1.1)
    p=doc.add_paragraph('ShopKZ өнімділігін және жүктемесін сынау','Title');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p=doc.add_paragraph('Performance және Load Testing','Subtitle');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    for text in ('Орындаушы __________________________________','Тобы _______________________________________','Оқытушы ____________________________________'):
        p=doc.add_paragraph(text);p.paragraph_format.space_before=Pt(22)
    p=doc.add_paragraph('2026');p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_before=Inches(1)
    doc.add_page_break()
    for b in blocks:
        if b['type']=='heading':doc.add_heading(b['text'],level=b['level'])
        elif b['type']=='p':doc.add_paragraph(b['text'])
        elif b['type']=='code':
            p=doc.add_paragraph();p.paragraph_format.space_after=Pt(9)
            r=p.add_run(b['text']);r.font.name='Consolas';r.font.size=Pt(9);r.font.color.rgb=BLACK
        elif b['type']=='table':
            cap=doc.add_paragraph(b['caption'],'Caption');cap.paragraph_format.keep_with_next=True
            table=doc.add_table(rows=1,cols=len(b['headers']));table.alignment=WD_TABLE_ALIGNMENT.CENTER
            table.autofit=False
            widths=b.get('widths') or [7/len(b['headers'])]*len(b['headers'])
            for col,w in zip(table.columns,widths):col.width=Inches(w)
            borders=OxmlElement('w:tblBorders')
            for edge in ('top','left','bottom','right','insideH','insideV'):
                el=OxmlElement('w:'+edge);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'4');el.set(qn('w:color'),'D9D9D9');borders.append(el)
            table._tbl.tblPr.append(borders)
            for i,h in enumerate(b['headers']):
                table.rows[0].cells[i].width=Inches(widths[i])
                set_cell(table.rows[0].cells[i],h,bold=True,size=9)
                shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E7E7E7');table.rows[0].cells[i]._tc.get_or_add_tcPr().append(shade)
            repeat=OxmlElement('w:tblHeader');repeat.set(qn('w:val'),'true');table.rows[0]._tr.get_or_add_trPr().append(repeat)
            for row in b['rows']:
                cells=table.add_row().cells
                for i,text in enumerate(row):
                    cells[i].width=Inches(widths[i]);set_cell(cells[i],text,center=bool(re.fullmatch(r'[\d .,%-]+',text)),size=9)
                cant=OxmlElement('w:cantSplit');table.rows[-1]._tr.get_or_add_trPr().append(cant)
            doc.add_paragraph().paragraph_format.space_after=Pt(2)
        elif b['type']=='figure':
            if b['screenshot']:doc.add_page_break()
            image=Image.open(LAB/b['path'])
            width=min(7.0,7.8*image.width/image.height)
            p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.keep_with_next=True
            p.add_run().add_picture(str(LAB/b['path']),width=Inches(width))
            cap=doc.add_paragraph(b['caption'],'Caption');cap.alignment=WD_ALIGN_PARAGRAPH.CENTER
            if b['text']:doc.add_paragraph(b['text'])
    footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
    run=footer.add_run();fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');run._r.addnext(fld)
    doc.core_properties.title='ShopKZ өнімділігін және жүктемесін сынау'
    doc.core_properties.subject='Практикалық жұмыс 11 Performance және Load Testing'
    doc.core_properties.author=''
    output=LAB/'ShopKZ_Lab11_Report_KZ.docx';doc.save(output)
    with ZipFile(output) as archive:
        raw=archive.read('word/document.xml').decode('utf-8')
        checks={'paragraphs':len(doc.paragraphs),'tables':len(doc.tables),
                'embedded_images':len([n for n in archive.namelist() if n.startswith('word/media/')]),
                'zip_integrity':archive.testzip() is None,'contains_kazakh':'жүктем' in raw,
                'source':'summary.json','generated_at_utc':datetime.now(timezone.utc).isoformat()}
    (LAB/'docx-structure-verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')


def write_defense(summary):
    rows=load_rows(summary)
    stress=phase_rows(summary,'stress')
    spike=phase_rows(summary,'spike')
    lines=['# Защита практической работы №11 ShopKZ','',
           'Цель — проверить реальное поведение локального ShopKZ при нескольких уровнях HTTP нагрузки. Основной инструмент — Locust на Python. Скрипт создаёт настоящие HTTP запросы к отдельному экземпляру приложения; браузерную отрисовку он не измеряет.','',
           '## Как устроена проверка','',
           'Виртуальный пользователь — независимая HTTP сессия с cookie и личным заранее подготовленным аккаунтом. Между действиями есть паузы. Поэтому 50 пользователей не означают 50 одновременно исполняемых запросов в каждую миллисекунду.','',
           'Основной поток: главная страница → каталог → поиск → товар. Дополнительный: вход → добавление в личную корзину → просмотр → удаление. Потоки выбираются с весами 4:1. Заказы не создаются, остатки не расходуются.','',
           'HTTP 200 сам по себе не означает успех: проверяются JSON, нужные поля, соответствие поиска и факт изменения корзины. Учётная запись каждого пользователя отдельная. Пользовательская shopkz.db не участвует: проверенный SHOPKZ_DB_PATH указывает на lab11/runtime.','',
           '## Задание 14 Как я настроил Virtual Users','',
           'Я создал пользователей Locust через HttpUser: у каждого своя HTTP сессия, cookie, заранее выделенный уникальный аккаунт и личная корзина. Я подготовил 200 аккаунтов до нагрузки. Для устойчивых уровней я задавал -u 1/10/25/50/100, -r 5 и -t 100s; основной интервал сравнения — [30,90), то есть 60 секунд. Расчётный разгон составляет примерно 0.2/2/5/10/20 секунд; это время набора пользователей, а не гарантия времени завершения входа.','',
           'Параметр --users задаёт целевое число виртуальных пользователей, а не RPS. Я сохранил веса потоков 4:1, паузы между действиями 0.3–0.8 с и между задачами 1–2 с. Поэтому Throughput я измерял отдельно по фактически завершённым запросам.','',
           'В stress число VU менял LoadTestShape по плану 10→25→50→75→100; фактически достигнуты 75 VU до остановки по RAM. В spike я использовал 5→100→5 и скорость скачка 100 VU/с. Endurance на 25 VU остаётся четырёхчасовым планом. Новые измерения для добавления этого объяснения не запускались. Доказательство настройки — исходные parameters.json, requests.jsonl и virtual-users-verification.json.','',
           '## Как я выполнил серию и проверку 100 пользователей','',
           'Я прочитал реальные маршруты в server.js и применение SHOPKZ_DB_PATH в db.js, затем подготовил 200 тестовых аккаунтов и отдельную SQLite БД. Я запустил из корня проекта фактическую полную серию этой командой:','',
           '```powershell','.\\lab11\\.venv\\Scripts\\python.exe lab11\\tools\\wait_and_run.py','```','',
           'Помощник дождался стартового запаса свободной RAM 1280 MiB и запустил run_suite.py без дополнительных флагов. В процессе действовал прежний стоп-порог 1024 MiB. План серии включал smoke, прогрев, baseline, 10, 25, 50, 100, stress и spike. Фактически завершённые этапы и отдельный повторный запуск указаны ниже. Это автоматические HTTP проверки; отрисовка браузера в метрику не входит.','',
           '## Метрики простыми словами','',
           '- Response Time — сколько клиент ждал полного HTTP ответа. Среднее чувствительно к отдельным долгим ответам. В задании 15 я зафиксировал response_time_ms каждого запроса в JSONL; таблицы 7 и 8 показывают среднее, медиану, p90/p95/p99 и максимум за [30,90). Проверка response-time-verification.json подтвердила точное совпадение исходных данных с отчётом.',
           '- Медиана — половина ответов быстрее этого значения. p95 — минимум 95% ответов укладываются в это время. p99 показывает более редкий длинный хвост.',
           '- Throughput — завершённые запросы, делённые на длительность выбранного интервала в секундах. Единица — запросов/с. В задании 17 я сравнил N/60: 1.233333 / 12.283333 / 30.716667 / 61.666667 / 123 запросов/с для 1/10/25/50/100 VU. Рост от 10 до 100 VU составил 10.01 раза при десятикратном росте пользователей; относительно baseline — 99.73 раза. На одного VU приходится около 1.23 запроса/с. Сценарий содержит паузы, поэтому 123 RPS — измеренный темп, а не доказанный максимум мощности. Доказательство — throughput-verification.json.',
           '- Error Rate — доля HTTP и смысловых ошибок среди всех завершённых запросов. В задании 16 я вычислил errors / requests × 100% для [30,90): 0/74, 0/737, 0/1843, 0/3700 и 0/7380 дают 0.00% на уровнях 1/10/25/50/100 VU. Ошибка бизнеса при HTTP 200 тоже считается failure. Защитная остановка по RAM отражается отдельно; ноль HTTP ошибок не подтверждает завершение stress или выполнение endurance. Доказательство — error-rate-verification.json.',
           '- CPU и RSS — процессорное время и физическая резидентная память процесса сервера. Генератор и сервер работают на одном ПК и конкурируют за ресурсы.','',
           '## Чем отличаются тесты','',
           '- Baseline: 1 пользователь, отдельный измеряемый интервал после прогрева.',
           '- Load: одинаковый сценарий при 10, 25 и 50 пользователях, сравнение устойчивых периодов.',
           '- Stress: ступенчатое увеличение до 100, поиск деградации с заранее заданными условиями остановки.',
           '- Spike: низкая нагрузка → резкий скачок → низкая, отдельная оценка скачка и восстановления.',
           '- Endurance: тот же сценарий под нагрузкой длительное время. Подготовлен план на 4 часа; многочасовой запуск не выполнялся.','',
           'Учебные критерии заданы до измерений: p95 ≤ 500 мс, Error Rate ≤ 1%, Throughput ≥ 0.7 запроса/с на пользователя. Они обоснованы сценарными паузами и задачей локального учебного HTTP сервера; это не SLA заказчика. Безопасность: свободная RAM не ниже 1 GiB, RSS сервера не выше 1 GiB; в stress/endurance три подряд 10-секундных окна с p95 > 2000 мс либо ошибками > 5% останавливают нагрузку.','',
           '## Реальные устойчивые результаты','',
           '| VU | Запросы | Ошибки | RPS | Среднее мс | p95 мс |',
           '|---:|---:|---:|---:|---:|---:|']
    for r in rows:lines.append('| '+' | '.join([fmt(metric(r,'users'),0),fmt(metric(r,'requests'),0),fmt(metric(r,'errors'),0),fmt(metric(r,'throughput_rps')),fmt(metric(r,'mean_ms')),fmt(metric(r,'p95_ms'))])+' |')
    hundred=[row for row in rows if metric(row,'users')==100]
    if hundred:
        row=hundred[0]
        lines.extend(['','В выполненной общей серии runner запустил Locust с параметрами -u 100 -r 5 -t 100s, адресом http://127.0.0.1:3111 и личной сессией каждого VU. Полная исходная команда есть в runs/'+get(get(summary,'environment',default={}), 'suite_id',default='<suite-id>')+'/load100/parameters.json.','',
                      'Для сравнения я взял только завершённые запросы за [30,90), то есть 60 секунд. Я проверял не только коды HTTP, но и каталог, поиск, товар и результат работы личной корзины. Я получил '+fmt(metric(row,'requests'),0)+' запросов, '+fmt(metric(row,'errors'),0)+' ошибок, p95 '+fmt(metric(row,'p95_ms'))+' мс и '+fmt(metric(row,'throughput_rps'))+' запросов/с.','',
                      'На защите я показываю таблицу 100 VU, исходные CSV/JSONL, resources.jsonl и скриншот настоящего Locust HTML. HTML показывает все 100 секунд с ramp-up/login, поэтому его общая статистика отличается от отчётного устойчивого интервала 60 секунд.'])
    else:lines.extend(['','Профиль 100 VU я подготовил, но полного устойчивого результата в выбранной серии нет. Поэтому я не называю его успешно выполненным.'])
    if not rows:lines.extend(['','Полные устойчивые интервалы baseline/load не получены. Пустая таблица не означает нулевую задержку или успешное прохождение.'])
    lines.extend(['','## Фактические stress и spike',''])
    if stress:
        high=max(stress,key=lambda row:metric(row,'users') or 0)
        lines.append('Наивысшая полностью измеренная ступень stress: '+fmt(metric(high,'users'),0)+' VU; p95 '+fmt(metric(high,'p95_ms'))+' мс, RPS '+fmt(metric(high,'throughput_rps'))+', ошибок '+fmt(metric(high,'errors'),0)+'.')
    else:lines.append('Полная измеренная ступень stress отсутствует; сценарий подготовлен, точка отказа не измерена.')
    boundary=get(get(summary,'status',default={}), 'performance_boundary',default={})
    if boundary.get('status')=='resource_limited':
        lines.extend(['','Stress достиг '+scalar(get(boundary,'highest_observed_users'))+' VU, полностью измеренная наивысшая ступень — '+scalar(get(boundary,'highest_completed_stress_target'))+' VU. Свободная RAM пересекла заранее заданный порог, и я сохранил защитную остановку. Это ограничение компьютера, а не доказанная точка отказа ShopKZ.','',
                      'После остановки основной серии я отдельно запустил spike на новом изолированном экземпляре и новой тестовой БД этой фактической командой:','',
                      '```powershell','.\\lab11\\.venv\\Scripts\\python.exe lab11\\run_suite.py --only spike','```',''])
    if spike:
        lines.extend(['','| Период spike | p95 мс | p99 мс | Максимум мс | Ошибки | RPS |','|---|---:|---:|---:|---:|---:|'])
        for row in spike:lines.append('| '+' | '.join([get(row,'name','phase',default='-'),fmt(metric(row,'p95_ms')),fmt(metric(row,'p99_ms')),fmt(metric(row,'max_ms')),fmt(metric(row,'errors'),0),fmt(metric(row,'throughput_rps'))])+' |')
    else:lines.append('Полный период spike отсутствует; восстановление после скачка не измерено.')
    lines.extend(['','Все числа взяты из lab11/summary.json, рассчитанного из исходных запросов. p95 отдельных запусков не усредняется. Интервалы и исходные CSV/JSONL доступны в lab11/runs.','',
                  '## Как читать таблицы отчёта','',
                  'Таблица 1 описывает компьютер и версии инструментов. Таблица 2 показывает отличие видов тестирования. Таблица 3 содержит учебные критерии, установленные до запуска. Это не требования заказчика. Таблица 4 связывает каждое действие с реальным маршрутом и смысловой проверкой.','',
                  'Таблица 5 — журнал фактически запущенных процессов и коды завершения. Таблица 6 — точные интервалы, по которым считались baseline и load. Таблица 7 сравнивает количество запросов, ошибки, RPS, среднее и p95. Таблица 8 показывает распределение задержек, включая p99 и максимум.','',
                  'Таблица 9 отдельно показывает фактический статус 100 пользователей. Таблица 10 относится к ступеням stress, таблица 11 — к периодам spike. Таблица 12 содержит точные тексты всех 20 заданий, статус каждого, раздел отчёта и конкретные существующие файлы относительно корня ShopKZ_Modern. Её можно открыть отдельно как assignment-traceability.csv. Endurance — только план, его нельзя выдавать за выполненный четырёхчасовой тест.','',
                  '## Как объяснить графики','',
                  'p95 от числа пользователей показывает хвост задержек на устойчивых интервалах. Throughput от числа пользователей показывает, сколько запросов завершалось в секунду с заданными паузами. Error Rate от числа пользователей показывает долю HTTP и смысловых сбоев.','',
                  'Временные графики stress/spike показывают профиль VU и задержки по окнам времени. По ним видно, совпадает ли ухудшение со скачком. CPU/RAM графики помогают сопоставить задержки с ресурсами, но сами по себе не доказывают причину. Скриншоты подтверждают текущие экраны и отчёты; численные доказательства — исходные данные и журналы.','',
                  'В задании 19 я построил графики по сохранённым CSV/JSONL. Основные шесть — p95/RPS/Error Rate от числа VU, stress/spike во времени и CPU/RAM. Дополнительный RAM preflight показывает условия перед стартом, а не результат нагрузки. bottleneck_latency отдельно сравнивает диагностические окна волны входа и последующего восстановления; исходные критерии и интервалы приёмки не менялись. Файлы и источники перечислены в performance-charts-verification.json.','',
                  '## Что можно и нельзя утверждать',''])
    boundary=get(get(summary,'status',default={}), 'performance_boundary',default={})
    boundary_text={
        'not_measured':'Stress не выполнен; предел производительности не измерен.',
        'resource_limited':'Stress остановлен из-за ресурсного ограничения компьютера. Это не доказывает отказ ShopKZ.',
        'stopped_on_sustained_threshold':'Stress остановлен при устойчивом превышении заранее заданного условия. Конкретная причина есть в watchdog журнале.',
        'failure_point_not_found_up_to_100':'В проверенном диапазоне 10–100 VU точка отказа по условиям безопасности не найдена. Нельзя переносить вывод на нагрузку выше 100 VU.',
        'incomplete':'Все ступени stress не завершены, вывод о пределе по полному диапазону делать нельзя.'
    }.get(get(boundary,'status'))
    if boundary_text:lines.extend([boundary_text,''])
    recovery=get(get(summary,'status',default={}), 'spike_recovery',default={})
    if recovery.get('recovered_by_http_criteria') is True:
        lines.extend(['После снижения нагрузки измеренный период восстановления соответствует HTTP критериям. Это вывод об HTTP, а не о скорости отрисовки браузера.',''])
    elif recovery.get('recovered_by_http_criteria') is False:
        lines.extend(['После снижения нагрузки полное окно измерено, но все критерии восстановления не выполнены.',''])
    lines.extend(['Если предел в проверенном диапазоне не найден, правильный вывод: «Точка отказа в проверенном диапазоне не найдена». Нельзя говорить, что магазин выдержит любое количество пользователей. Если spike вызвал временные задержки, это нужно назвать отдельно от устойчивой нагрузки.','',
                  'Синхронный bcrypt.compareSync при входе и запросы к отзывам при выдаче каталога — кандидаты для профилирования. Нельзя без подтверждения объявлять SQLite, Node.js или CPU доказанным узким местом.','',
                  'В задании 18 я локализовал подтверждённую медленную операцию: массовый вход в начале spike. 95 новых login стартовали примерно за 37 мс; p95 входа 5965.42 мс, максимум 5971.39 мс, 94 ответа дольше 2 секунд. В диагностическом окне [45,55) общий p95 был 4453.03 мс; позже в [60,100) при 100 VU он снизился до 10.16 мс. Ошибок не было. Эти дополнительные окна использованы для расследования; первоначальные интервалы и критерии не менялись.','',
                  'CPU сервера во время волны достигал 101.5% одного логического ядра. Синхронный bcrypt согласуется с наблюдением, но без профиля и A/B проверки я не выдаю его за единственную доказанную первопричину. Время серверного finish callback нельзя вычитать из клиентских перцентилей как точное время очереди или самого bcrypt. Код приложения не менялся. Доказательства: bottleneck-analysis.json и bottleneck-independent-review.json.','',
                  'Измерения локальные, на одном компьютере и небольших учебных данных. Они не включают интернет и браузерную отрисовку. Для следующего этапа нужны отдельный генератор, больше управляемых данных, профилирование и четырёхчасовой endurance по подготовленному плану.','',
                  '## Порядок показа на защите','',
                  '1. Открыть report.html или Word, назвать объект, критерии и изоляцию БД.',
                  '2. Показать locustfile.py: реальные маршруты, независимые аккаунты, паузы и проверку бизнес результатов.',
                  '3. Объяснить таблицы baseline/load и три сравнительных графика.',
                  '4. Показать stress/spike, конкретный проверенный максимум и восстановление.',
                  '5. Открыть исходный CSV/JSONL и журнал одного запуска; отделить результат от плана endurance.',
                  '6. Назвать ограничения, обоснованные рекомендации и ответить на контрольные вопросы из раздела 18.',''])
    (LAB/'DEFENSE_RU.md').write_text('\n'.join(lines),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--summary',type=Path,default=LAB/'summary.json')
    parser.add_argument('--only-html',action='store_true')
    args=parser.parse_args()
    summary=read_json(args.summary)
    if not summary:raise SystemExit('Actual summary.json is required; no placeholder report is produced.')
    blocks=blocks_from_evidence(summary)
    write_html(blocks)
    if not args.only_html:write_docx(blocks)
    write_defense(summary)
    (LAB/'report-content.json').write_text(json.dumps(blocks,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'html':str(LAB/'report.html'),'docx':str(LAB/'ShopKZ_Lab11_Report_KZ.docx'),
                      'blocks':len(blocks),'tables':sum(b['type']=='table' for b in blocks),
                      'figures':sum(b['type']=='figure' for b in blocks)},ensure_ascii=False))


if __name__=='__main__':main()
