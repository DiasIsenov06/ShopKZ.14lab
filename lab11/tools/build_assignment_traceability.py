"""Connect all 20 exact course assignments to concrete, existing evidence files."""
from pathlib import Path
from datetime import datetime, timezone
import csv
import json

LAB = Path(__file__).resolve().parents[1]
PROJECT = LAB.parent
MAIN = 'lab11/runs/20261109T134528Z'
SPIKE = 'lab11/runs/20261109T140051Z/spike'


def main():
    source = json.loads((LAB / 'methodology/practice11.json').read_text(encoding='utf-8'))
    done = 'Орындалды'
    specs = [
        (1, done, ['2'], ['server.js', 'db.js'], 'Нысан — lab10 түзетулері сақталған ShopKZ HTTP интерфейсі мен REST API.'),
        (2, done, ['4'], ['lab11/criteria.json', 'lab11/plans.json'], 'Оқу жорамалдары сынаққа дейін бекітілді: p95 ≤500 мс, Error Rate ≤1%, Throughput ≥0.7 сұраныс/с/VU. Ресми тапсырыс беруші SLA емес.'),
        (3, done, ['7'], [f'{MAIN}/baseline/result.json', f'{MAIN}/baseline/requests.jsonl'], '1 VU; жеке [30,90) 60 с терезе. Прогрев пен бастапқы login негізгі baseline өлшеміне кірмейді.'),
        (4, done, ['7', '7 2'], ['lab11/tables.csv', 'lab11/throughput-verification.json'], 'Throughput = нақты терезедегі аяқталған сұраныс саны / терезе ұзақтығы; өлшем бірлігі сұраныс/с.'),
        (5, done, ['7'], [f'{MAIN}/load10/result.json', f'{MAIN}/load10/requests.jsonl'], '10 VU, 60 с толық тұрақты терезе; бірдей сценарий, үзілістер және оқшауланған аккаунттар.'),
        (6, done, ['7'], [f'{MAIN}/load25/result.json', f'{MAIN}/load25/requests.jsonl'], '25 VU, 60 с толық тұрақты терезе; бастапқы сұраныс уақыттары сақталған.'),
        (7, done, ['7'], [f'{MAIN}/load50/result.json', f'{MAIN}/load50/requests.jsonl'], '50 VU, 60 с толық тұрақты терезе; HTTP және мағыналық қателер бірге тексерілді.'),
        (8, 'Жоспар дайын және жеке load100 іске қосуы орындалды', ['8'], ['lab11/plans.json', f'{MAIN}/load100/parameters.json', f'{MAIN}/load100/result.json'], '100 VU тұрақты load жеке орындалды: 7380 сұраныс, p95 11.44 мс, 123.00 сұраныс/с, 0 қате. Stress 100 VU сатысына жеткен жоқ.'),
        (9, done, ['7'], ['lab11/tables.csv', 'lab11/summary.json', 'lab11/charts/throughput_vs_users.png'], 'Салыстырмалы load: 10, 25, 50 және қосымша 100 VU; әр негізгі терезе 60 с. Жалпы серияның stress бөлігі толық аяқталмады.'),
        (10, 'Іске қосылды; RAM қауіпсіздігі бойынша толық аяқталмай тоқтады', ['9'], [f'{MAIN}/stress/result.json', f'{MAIN}/stress/resources.jsonl', f'{MAIN}/stress/watchdog.jsonl'], 'Ең жоғары бақыланған stress жүктемесі 75 VU; толық тұрақты сатылар 10/25/50 VU. Бос RAM 994 MiB болып, бекітілген 1024 MiB шегінен төмендеді. Қолданбаның істен шығу шегі дәлелденген жоқ.'),
        (11, done, ['10'], [f'{SPIKE}/result.json', f'{SPIKE}/requests.jsonl', 'lab11/charts/spike_timeline.png'], 'Spike бөлек жаңа тест БД және сервермен орындалды: 5→100→5 VU. Соңғы [135,165) 30 с аралықта HTTP және бизнес бойынша қалпына келу расталды.'),
        (12, 'Жоспар дайын; көпсағаттық сынақ орындалмаған', ['11'], ['lab11/plans.json', 'lab11/locustfile.py', 'lab11/README_RU.md'], '25 VU және 4 сағатқа қайталанатын endurance жоспары мен сценарийі бар. Қысқа сынақ көпсағаттық endurance нәтижесі ретінде көрсетілмейді.'),
        (13, done, ['5'], ['lab11/locustfile.py', 'lab11/requirements.txt', 'lab11/environment.json'], 'Нақты Python Locust 2.47.0 қолданылды; самописный генератор Locust ретінде көрсетілген жоқ.'),
        (14, done, ['5 1', '6'], ['lab11/virtual-users-verification.json', 'lab11/locustfile.py', f'{MAIN}/load100/parameters.json'], 'VU және spawn rate параметрлері нақты командамен расталады. Тұрақты профильдерде -r 5, -t 100s; мақсат пен нақты белсенді VU саны ажыратылады.'),
        (15, done, ['7'], ['lab11/response-time-verification.json', 'lab11/tables.csv', 'lab11/charts/p95_vs_users.png'], 'Орташа, медиана, p90/p95/p99 және максимум жеке аяқталған HTTP сұраныстарынан есептелді; әр іске қосудың p95 мәндері орташаланбады.'),
        (16, done, ['7 1'], ['lab11/error-rate-verification.json', 'lab11/tables.csv', 'lab11/charts/error_rate_vs_users.png'], 'Error Rate = қате аяқталған сұраныс / барлық аяқталған сұраныс ×100%. Нөл қате әр нақты терезенің өз сұраныс санына қатысты; орындалмаған кезең үшін 0% табыс жарияланбайды.'),
        (17, done, ['7 2'], ['lab11/throughput-verification.json', 'lab11/tables.csv', 'lab11/charts/throughput_vs_users.png'], 'RPS барлық деңгейде бірдей 60 с тұрақты терезелермен салыстырылды. 100 VU RPS / baseline RPS = 99.73; бұл максимал сыйымдылықтың дәлелі емес.'),
        (18, 'Баяу операция расталды; түпкі себеп толық оқшауланбаған', ['14', '14 1'], ['lab11/bottleneck-analysis.json', 'lab11/bottleneck-independent-review.json', 'lab11/charts/bottleneck_latency.png'], '95 жаңа login 37 мс ішінде басталып, login p95 5965.42 мс болды. Синхронды bcrypt пен CPU көтерілуі себеп туралы болжамды қолдайды; SQLite не жалпы CPU шегі профильсіз дәлелденген деп жарияланбайды.'),
        (19, done, ['12', '12 1'], ['lab11/charts/p95_vs_users.png', 'lab11/charts/throughput_vs_users.png', 'lab11/charts/error_rate_vs_users.png', 'lab11/charts/stress_timeline.png', 'lab11/charts/spike_timeline.png', 'lab11/charts/resource_timeline.png', 'lab11/timeline.csv', 'lab11/resources.csv'], 'Алты міндетті график нақты сақталған деректерден жасалды. CPU/RSS уақыттық өлшемдері бар; генератордың бастапқы launcher өлшемі толық Locust процесі ретінде түсіндірілмейді.'),
        (20, done, ['16', '17'], ['lab11/ShopKZ_Lab11_Report_KZ.docx', 'lab11/report.html', 'lab11/ShopKZ_Lab11_Report_KZ.pdf'], 'Қорытынды есеп кестелерді, графиктерді, скриншоттарды, 20 тапсырма мен 20 бақылау сұрағын қамтиды. Нақты орындалу, толық аяқталмаған stress және endurance жоспары бөлек белгіленген.'),
    ]
    assert [entry[0] for entry in specs] == list(range(1, 21))
    tasks = {entry['id']: entry['text'] for entry in source['assignments']}
    assignments = [dict(id=number, task_kz=tasks[number], status_kz=status,
                        report_sections=sections, evidence_files=files, note_kz=note)
                   for number, status, sections, files, note in specs]
    missing = sorted({file for entry in assignments for file in entry['evidence_files']
                      if not (PROJECT / file).is_file()})
    assert not missing, f'Concrete evidence files missing: {missing}'
    data = {'schema_version': 1, 'generated_utc': datetime.now(timezone.utc).isoformat(),
            'project_path_basis': 'All evidence_files are concrete files relative to the project directory containing package.json.',
            'methodology_source': 'lab11/methodology/practice11.json',
            'assignments': assignments}
    (LAB / 'assignment-traceability.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    fields = ['id', 'task_kz', 'status_kz', 'report_sections', 'evidence_files', 'note_kz']
    with (LAB / 'assignment-traceability.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for entry in assignments:
            writer.writerow(entry | {'report_sections': ' | '.join(entry['report_sections']),
                                     'evidence_files': ' | '.join(entry['evidence_files'])})
    verification = {'verified_utc': datetime.now(timezone.utc).isoformat(),
                    'assignments': len(assignments), 'ids_exactly_1_to_20': True,
                    'task_texts_equal_methodology': all(entry['task_kz'] == tasks[entry['id']] for entry in assignments),
                    'unique_concrete_evidence_files': len({file for entry in assignments for file in entry['evidence_files']}),
                    'all_evidence_paths_are_files': not missing, 'missing_files': missing,
                    'csv_encoding': 'UTF-8 with BOM for Windows spreadsheet compatibility',
                    'passed': not missing}
    (LAB / 'assignment-traceability-verification.json').write_text(json.dumps(verification, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(verification, ensure_ascii=False))


if __name__ == '__main__':
    main()
