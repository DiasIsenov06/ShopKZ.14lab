"""Read-only forensic analysis of existing Locust and process evidence."""
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

LAB=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LAB))
from run_suite import metrics

suite=LAB/'runs'/'20261109T140051Z'
raw=[json.loads(x) for x in (suite/'spike'/'requests.jsonl').read_text(encoding='utf-8').splitlines()]
origin=statistics.median(x['timestamp']-x['elapsed_s'] for x in raw)
resources=[json.loads(x) for x in (suite/'spike'/'resources.jsonl').read_text(encoding='utf-8').splitlines()]
access=[json.loads(x) for x in (suite/'server-access.jsonl').read_text(encoding='utf-8').splitlines()]
def quantiles(values):
    return metrics([{'response_time_ms':x,'success':True,'users':0} for x in values],1)
windows=[]
for label,begin,end in [('before',15,45),('initial_burst',45,55),('later_high_load',60,100),('final_recovery',135,165)]:
    selected=[r for r in raw if begin<=r['elapsed_s']<end]
    sampled=[r for r in resources if begin<=r['timestamp']-origin<end]
    grouped=defaultdict(list)
    for row in selected:grouped[row['name']].append(row)
    endpoints=[]
    for name,rows in grouped.items():
        endpoints.append({'name':name,**metrics(rows,end-begin),'over_500ms':sum(x['response_time_ms']>500 for x in rows),'over_2000ms':sum(x['response_time_ms']>2000 for x in rows)})
    windows.append({'name':label,'start_elapsed_s':begin,'end_elapsed_s':end,**metrics(selected,end-begin),
        'server_cpu_pct_one_core_max':max((x['server_cpu_pct_one_core'] for x in sampled),default=None),
        'server_cpu_pct_one_core_mean':statistics.mean(x['server_cpu_pct_one_core'] for x in sampled) if sampled else None,
        'generator_cpu_pct_one_core_max':max((x['load_cpu_pct_one_core'] for x in sampled if x.get('load_cpu_pct_one_core') is not None),default=None),
        'endpoints':sorted(endpoints,key=lambda x:x['p95_ms'],reverse=True)})
burst=[r for r in raw if 45<=r['elapsed_s']<105]
long=[r for r in burst if r['response_time_ms']>500]
auth=[r for r in burst if r['name'].startswith('01 ')]
server_auth=[]
for row in access:
    epoch=datetime.fromisoformat(row['at'].replace('Z','+00:00')).timestamp()
    if row['url']=='/api/login' and 45<=epoch-origin<105:server_auth.append(row['ms'])
out={
    'task':18,'verified_utc':datetime.now(timezone.utc).isoformat(),'new_load_runs':False,
    'source_files':['runs/20261109T140051Z/spike/requests.jsonl','runs/20261109T140051Z/spike/resources.jsonl','runs/20261109T140051Z/server-access.jsonl','server.js'],
    'method':'Quantiles from individual raw response times; align process samples to Locust test_start using request timestamps minus elapsed_s. Handler access timings and client timings measure different boundaries and are not subtracted as exact queue time.',
    'windows':windows,
    'high_phase_login':metrics(auth,60),
    'high_phase_over_500ms':{'requests':len(long),'by_endpoint':dict(Counter(r['name'] for r in long))},
    'server_login_handler_timings':{'requests':len(server_auth),'quantiles_ms':{k:v for k,v in quantiles(server_auth).items() if k in ('mean_ms','median_ms','p90_ms','p95_ms','p99_ms','max_ms')}},
    'confirmed_observation':'The short authentication burst has a large HTTP latency tail; steady browsing/cart at100VU and post-spike recovery have much lower latency. The latency hotspot is localized to the mass-login interval.',
    'root_cause_hypothesis':'Synchronous bcrypt.compareSync in the login route is consistent with serial CPU work and request queuing during the burst. No CPU profile or event-loop delay trace was collected; do not label it the sole proven root cause.',
    'not_proven':['SQLite saturation','CPU as the only limiting resource','memory leak','global maximum capacity'],
    'stress_resource_limit':'RAM fell below1024MiB on the shared computer; this is an environment safety stop, not an HTTP application failure.',
    'implementation_decision':'No production change: steady criteria passed, the measured hotspot is transient, and the sole root cause was not isolated. Recommend controlled profiling and a separate comparable experiment before choosing an optimization.'
}
(LAB/'bottleneck-analysis.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
pending_path=LAB/'pending-report-updates.json'
pending=json.loads(pending_path.read_text(encoding='utf-8'))
pending['pending_report_sections']=sorted(set(pending.get('pending_report_sections',[])+[18]))
pending['evidence_files']=list(dict.fromkeys(pending.get('evidence_files',[])+['bottleneck-analysis.json']))
pending['final_docx_pdf_archive_rebuild_pending']=True
pending['updated_utc']=out['verified_utc']
pending_path.write_text(json.dumps(pending,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'high_phase_login':out['high_phase_login'],'long':out['high_phase_over_500ms'],'server_auth':out['server_login_handler_timings'],'windows':[{k:v for k,v in w.items() if k!='endpoints'} for w in windows]}))
