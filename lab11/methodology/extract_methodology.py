"""Extract practical work 11 from the actual course PDF, without using lab10 results."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
from pypdf import PdfReader

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
# The completed archive carries its own source PDF. Preserve compatibility with
# the original workspace layout when extracting before that copy exists.
BUNDLED_SOURCE = OUT / 'downloadPdfUmkd.pdf'
SOURCE = BUNDLED_SOURCE if BUNDLED_SOURCE.is_file() else ROOT.parent / 'downloadPdfUmkd.pdf'


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def numbered(text):
    return [{'id': int(m.group(1)), 'text': m.group(2).strip()} for m in
            re.finditer(r'(?m)^\s*(\d+)\.\s*(.+?)\s*$', text)]


def main():
    reader = PdfReader(SOURCE)
    source_pages = [(i + 1, reader.pages[i].extract_text()) for i in range(49, 52)]
    raw = '\n\n'.join(f'===== PAGE {number} =====\n{text}' for number, text in source_pages)
    (OUT / 'source-pages-50-52.txt').write_text(raw, encoding='utf-8')
    start = raw.index('ПРАКТИКАЛЫҚ ЖҰМЫС №11')
    end = raw.index('ПРАКТИКАЛЫҚ ЖҰМЫС №12')
    section = raw[start:end].strip()
    (OUT / 'practice11.txt').write_text(section + '\n', encoding='utf-8')
    assignments = numbered(re.split(r'(?m)^Қорытынды\s*$', section.split('Тапсырмалар', 1)[1], maxsplit=1)[0])
    questions = numbered(section.split('Бақылау сұрақтары', 1)[1].split('Бағалау критерийлері', 1)[0])
    assert len(assignments) == len(questions) == 20
    assert all(item['text'] for item in assignments + questions)
    answers = [
        'Performance Testing — жүйенің жауап беру уақытын, өткізу қабілетін, ресурстарды пайдалануын және жүктеме кезіндегі тұрақтылығын бағалау.',
        'Load Testing — күтілетін қалыпты жүктеме кезінде жүйенің белгіленген өнімділік критерийлерін орындауын тексеру. Бұл жұмыста 10, 25 және 50 виртуалды пайдаланушы салыстырылады.',
        'Stress Testing — жүктемені біртіндеп арттырып, жүйенің деградациясын, шегін және ақаудан кейінгі мінезін зерттеу. Қауіпсіз тоқтату шарттары алдын ала бекітіледі.',
        'Spike Testing — жүктеменің күрт өсуі мен қайта төмендеуіне жүйенің реакциясын тексеру. Секіру кезіндегі қателер мен одан кейінгі қалпына келу бөлек өлшенеді.',
        'Endurance Testing — тұрақты жүктемені ұзақ уақыт ұстап, жадының өсуін, ресурс ағып кетуін және уақыт өте деградацияны анықтау. Бұл жұмыста ұзақ сынақтың орындалатын жоспары беріледі; қысқа сынақ көпсағаттық endurance болып саналмайды.',
        'Response Time — клиент сұранысты жібергеннен жауапты толық алғанға дейінгі уақыт. Locust желілік HTTP уақытын өлшейді; браузердің DOM құруы мен экранға сурет салуы бұл өлшемге кірмейді.',
        'Throughput — белгіленген уақыт аралығында аяқталған сұраныстар санының сол аралықтың секундпен алынған ұзақтығына қатынасы. Өлшем бірлігі — сұраныс/с.',
        'Concurrent User — бір мезетте белсенді виртуалды пайдаланушы. Бір пайдаланушы әрекеттер арасында ойлану үзілісін жасайды, сондықтан 50 пайдаланушы әр сәтте 50 сұраныс жүріп жатыр дегенді білдірмейді.',
        'Bottleneck — жүйенің жалпы өткізу қабілетін шектейтін ресурс немесе операция. Оны тек үлкен жауап уақытына қарап SQLite, CPU немесе Node.js деп жариялауға болмайды; қосымша өлшем мен профильдеу қажет.',
        'Error Rate — қате деп белгіленген аяқталған сұраныстар санының барлық аяқталған сұраныстар санына пайыздық қатынасы. HTTP қатесімен бірге JSON құрылымы мен бизнес-нәтиже қатесі де есептеледі.',
        'Baseline — кейінгі жүктемелермен салыстыру үшін жеңіл жүктемеде алынған бастапқы көрсеткіштер. Бұл жұмыста бір виртуалды пайдаланушының жеке өлшеу аралығы қолданылады.',
        'Load Profile — пайдаланушы санының уақыт бойынша өзгеру жоспары: өсу жылдамдығы, тұрақты кезеңдер, секіру, төмендеу және жалпы ұзақтық.',
        'Apache JMeter — HTTP және басқа протоколдарға жүктеме жасап, жауап уақыты, қателер және өткізу қабілеті статистикасын жинайтын құрал. Бұл жұмыстың негізгі іске асырылған құралы — Locust.',
        'Locust — пайдаланушы мінезін Python кодымен сипаттайтын жүктемелік тест құралы. Әр HttpUser жеке HTTP сессиясын, cookie және әрекеттер арасындағы үзілістерді сақтайды.',
        'Performance Testing өнімділік тәуекелдерін ерте табу, күтілетін жүктемеге сәйкестікті бағалау және өзгерістерден кейінгі регрессияны анықтау үшін қажет.',
        'Load Testing қалыпты күтілетін жүктемеге сәйкестікті тексереді; Stress Testing жүктемені одан әрі өсіріп, деградация шегі мен тұрақтылықты зерттейді. Тексерілген диапазонда шек табылмауы мүмкін.',
        'Негізгі метрикалар: орташа, медиана, p90, p95, p99 және ең үлкен Response Time; Throughput; аяқталған сұраныстар саны; Error Rate; белсенді пайдаланушы саны; сервердің CPU және RAM пайдалануы.',
        'Жүктеме өскенде сұраныстар ресурстарды бөліседі, кезек пайда болуы мүмкін, процессор, диск, БД немесе желі күтуі ұзаруы мүмкін. Нақты себепті метрикалармен растау керек; бір компьютерде генератор да сервермен ресурстарға таласады.',
        'Бірдей сценарий мен деректерде жүктеме сатыларын салыстырып, уақыт бойынша latency, throughput, errors және CPU/RAM өзгерістерін қарайды. Болжамды тар орынды SQL, event-loop немесе CPU профилімен тексереді; тек расталған себепке шағын түзету жасайды.',
        'Нәтиже алдын ала бекітілген p95, Error Rate және Throughput критерийлерімен салыстырылады. Өлшеу аралығы, пайдаланушы саны, орта, қате саны және шектеулер көрсетіледі; орындалмаған тест тек жоспар ретінде белгіленеді.'
    ]
    for question, answer in zip(questions, answers):
        question['answer_kz'] = answer
    data = {
        'source_file': SOURCE.name,
        'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        'total_pages': len(reader.pages),
        'pages': [50, 51, 52],
        'extracted_at_utc': datetime.now(timezone.utc).isoformat(),
        'extraction': 'Fresh extraction from the actual PDF with pypdf; no load results copied from lab10.',
        'title': 'Performance және Load Testing',
        'assignments': assignments,
        'control_questions': questions,
        'suggested_literature': ['Apache JMeter Documentation', 'Locust Documentation', 'ISTQB Performance Testing', 'Humble J., Farley D. Continuous Delivery', 'Forsgren N. et al. Accelerate']
    }
    write_json(OUT / 'practice11.json', data)
    print(json.dumps({'pages': data['pages'], 'assignments': len(assignments), 'questions': len(questions), 'sha256': data['source_sha256']}))


if __name__ == '__main__':
    main()
