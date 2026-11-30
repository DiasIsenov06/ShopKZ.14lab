"""Run REAL Locust with isolated data, evidence and owned-process cleanup only."""
from __future__ import annotations
import argparse, csv, hashlib, json, math, os, platform, shutil, signal, socket, statistics, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path
import psutil

if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr,'reconfigure'): sys.stderr.reconfigure(encoding='utf-8')

LAB=Path(__file__).resolve().parent
PROJECT=LAB.parent
CRITERIA=json.loads((LAB/'criteria.json').read_text(encoding='utf-8'))
def utc(ts=None): return datetime.fromtimestamp(ts or time.time(),timezone.utc).isoformat()
def write(path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def command_version(args):
    return subprocess.check_output(args,cwd=PROJECT,text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).strip()
def metrics(rows,duration):
    values=sorted(r['response_time_ms'] for r in rows)
    def pct(p): return values[max(0,math.ceil(len(values)*p)-1)] if values else None
    errors=sum(not r['success'] for r in rows)
    return {'requests':len(rows),'errors':errors,'error_rate_pct':100*errors/len(rows) if rows else None,'mean_ms':statistics.mean(values) if values else None,'median_ms':statistics.median(values) if values else None,'p90_ms':pct(.9),'p95_ms':pct(.95),'p99_ms':pct(.99),'max_ms':max(values) if values else None,'throughput_rps':len(rows)/duration,'duration_s':duration,'observed_users_min':min((r['users'] for r in rows),default=None),'observed_users_max':max((r['users'] for r in rows),default=None)}
def read_rows(path):
    if not path.exists(): return []
    rows=[]
    for line in path.read_text(encoding='utf-8').splitlines():
        try: rows.append(json.loads(line))
        except json.JSONDecodeError: pass # Last in-progress line can be retried next watchdog sample.
    return rows
def track_owned_tree(proc):
    """Remember only this Popen root and descendants observed while it is alive.

    Keep creation times, so an exited PID later reused by Windows is never
    signalled or attributed to this run. Remembered children remain owned even
    if a launcher exits first and Windows reparents them.
    """
    state=getattr(proc,'_lab11_owned_tree',None)
    if state is None:
        try:root=psutil.Process(proc.pid);created=root.create_time()
        except psutil.NoSuchProcess:created=None
        state={'owner_runner_pid':os.getpid(),'root_pid':proc.pid,'root_create_time':created,'members':{}}
        proc._lab11_owned_tree=state
    try:
        root=psutil.Process(proc.pid)
        if root.create_time()!=state['root_create_time']:return state
        for member in [root]+root.children(recursive=True):
            try:
                if member.pid==os.getpid():continue
                created=member.create_time();old=state['members'].get(member.pid)
                if old is None:
                    state['members'][member.pid]={'process':member,'pid':member.pid,'create_time':created,'name':member.name(),'classification':'launched_root' if member.pid==proc.pid else 'observed_descendant','cpu_primed':False}
                # Never replace a remembered PID with another process identity.
            except (psutil.NoSuchProcess,psutil.AccessDenied):continue
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    return state

def live_owned_members(proc):
    state=track_owned_tree(proc);live=[]
    for item in state['members'].values():
        try:
            process=item['process']
            if process.is_running() and process.create_time()==item['create_time'] and process.status()!=psutil.STATUS_ZOMBIE:live.append(item)
        except (psutil.NoSuchProcess,psutil.AccessDenied):continue
    return live

def owned_metadata(proc):
    state=track_owned_tree(proc)
    return {key:value for key,value in state.items() if key!='members'}|{'members':[{key:item[key] for key in ('pid','create_time','name','classification')} for item in state['members'].values()]}

def process_tree_metrics(proc):
    members=live_owned_members(proc);rss=0;cpu=0;complete=bool(members);pids=[]
    for item in members:
        try:
            process=item['process'];rss+=process.memory_info().rss;pids.append(item['pid'])
            sample=process.cpu_percent(interval=None)
            if item['cpu_primed']:cpu+=sample
            else:complete=False;item['cpu_primed']=True
        except (psutil.NoSuchProcess,psutil.AccessDenied):complete=False
    return {'load_cpu_pct_one_core':cpu if complete else None,'load_rss_mib':rss/2**20,'load_cpu_sample_complete':complete,'load_process_pids':pids,'load_resource_scope':'owned_process_tree_including_windows_launcher_and_descendants'}

def terminate_owned(proc):
    if proc is None:return {'remaining_owned_pids':[],'actions':[]}
    track_owned_tree(proc)
    actions=[]
    def wait_tree(seconds):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if not live_owned_members(proc):
                try:proc.wait(timeout=.1)
                except subprocess.TimeoutExpired:pass
                return True
            time.sleep(.1)
        return not live_owned_members(proc)
    if proc.poll() is None and proc.stdin:
        try:
            proc.stdin.write('stop\n');proc.stdin.flush();actions.append('owned root stdin graceful stop')
            if wait_tree(6):return {'remaining_owned_pids':[],'actions':actions,'owned_processes':owned_metadata(proc)}
        except (OSError,ValueError):pass
    if proc.poll() is None:
        try:
            proc.send_signal(signal.CTRL_BREAK_EVENT if os.name=='nt' else signal.SIGINT)
            actions.append('owned root interrupt')
            if wait_tree(8):return {'remaining_owned_pids':[],'actions':actions,'owned_processes':owned_metadata(proc)}
        except OSError:pass
    # A Windows venv redirector can exit before its real Python child. Terminate
    # remembered descendants as well; never search all machine processes by name.
    for operation in ('terminate','kill'):
        for item in reversed(live_owned_members(proc)):
            try:
                process=item['process']
                if process.create_time()!=item['create_time']:continue
                getattr(process,operation)();actions.append(f'{operation} owned PID {item["pid"]}')
            except (psutil.NoSuchProcess,psutil.AccessDenied):continue
        if wait_tree(5):break
    try:proc.wait(timeout=.1)
    except subprocess.TimeoutExpired:pass
    return {'remaining_owned_pids':[item['pid'] for item in live_owned_members(proc)],'actions':actions,'owned_processes':owned_metadata(proc)}
def phases(kind):
    if kind in ('smoke','warmup'):return [('all',0,20,None)]
    if kind=='baseline' or kind.startswith('load'):return [('steady',30,90,1 if kind=='baseline' else int(kind[4:]))]
    if kind=='stress':return [(f'step_{u}',i*75+15,(i+1)*75,u) for i,u in enumerate((10,25,50,75,100))]
    if kind=='spike':return [('before',15,45,5),('spike',45,105,100),('recovery',110,165,5)]
    return [('endurance',20,14400,25)]
def run_one(kind,suite_dir,environment,server,server_ps):
    directory=suite_dir/kind;directory.mkdir()
    raw=directory/'requests.jsonl'
    env=environment.copy();env['LAB11_RAW_PATH']=str(raw);env['LAB11_RANDOM_SEED']='1101'
    env['LAB11_LIFECYCLE_PATH']=str(directory/'lifecycle.json');env['LAB11_STOP_PATH']=str(directory/'stop.request')
    env['LAB11_PROFILE']=kind if kind in ('stress','spike','endurance') else ''
    duration=375 if kind=='stress' else 165 if kind=='spike' else 14400 if kind=='endurance' else 20 if kind in ('smoke','warmup') else 100
    users=1 if kind in ('smoke','warmup','baseline') else int(kind[4:]) if kind.startswith('load') else None
    args=[sys.executable,'-m','locust','-f',str(LAB/'locustfile.py'),'--host',f'http://127.0.0.1:{environment["PORT"]}','--headless','--csv',str(directory/'locust'),'--csv-full-history','--html',str(directory/'locust.html'),'--stop-timeout','5','--only-summary']
    if users is not None:args+=['-u',str(users),'-r','5','-t',f'{duration}s']
    write(directory/'parameters.json',{'id':kind,'command':args,'duration_s':duration,'users':users,'profile':env['LAB11_PROFILE'],'measurement_windows':phases(kind),'criteria_sha256':digest(LAB/'criteria.json'),'request_recording':'actual Locust events.request listener; response_time is HTTP elapsed, semantic failures are counted','created_utc':utc()})
    stdout=(directory/'stdout.log').open('w',encoding='utf-8');stderr=(directory/'stderr.log').open('w',encoding='utf-8')
    proc=None;resources=[];stop_reason=None;violations=0;next_window=10;started=time.time();process_cleanup={}
    try:
        proc=subprocess.Popen(args,cwd=PROJECT,env=env,stdout=stdout,stderr=stderr,creationflags=getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(subprocess,'CREATE_NO_WINDOW',0))
        track_owned_tree(proc);server_ps.cpu_percent()
        write(directory/'pids.json',{'server_pid':server.pid,'locust_pid':proc.pid,'owner_runner_pid':os.getpid(),'generator_resource_scope':'owned_process_tree','locust_owned_tree':owned_metadata(proc)})
        while proc.poll() is None:
            time.sleep(1)
            try:
                elapsed=time.time()-started
                if server.poll() is not None:stop_reason='server exited';break
                sample={'timestamp':time.time(),'elapsed_wall_s':elapsed,'server_cpu_pct_one_core':server_ps.cpu_percent(),'server_rss_mib':server_ps.memory_info().rss/2**20,**process_tree_metrics(proc),'system_available_ram_mib':psutil.virtual_memory().available/2**20,'system_cpu_pct':psutil.cpu_percent()}
                write(directory/'pids.json',{'server_pid':server.pid,'locust_pid':proc.pid,'owner_runner_pid':os.getpid(),'generator_resource_scope':'owned_process_tree','locust_owned_tree':owned_metadata(proc)})
                resources.append(sample)
                with (directory/'resources.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(sample)+'\n')
                if server.poll() is not None:stop_reason='server exited';break
                stop=CRITERIA['stress_stop']
                if sample['server_rss_mib']>stop['server_rss_mib_over'] or sample['system_available_ram_mib']<stop['system_available_ram_mib_under']:
                    stop_reason='resource safety threshold';break
                rows=read_rows(raw) if kind in ('stress','endurance') and elapsed>=next_window+3 else []
                if rows and rows[-1]['elapsed_s']>=next_window:
                    window=[r for r in rows if next_window-10<=r['elapsed_s']<next_window]
                    m=metrics(window,10)
                    bad=m['requests']>=stop['minimum_requests_in_window'] and (m['p95_ms']>stop['p95_ms_over'] or m['error_rate_pct']>stop['error_rate_pct_over'])
                    violations=violations+1 if bad else 0
                    with (directory/'watchdog.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps({'window_end':next_window,'violation':bad,'consecutive':violations,**m})+'\n')
                    next_window+=10
                    if violations>=stop['consecutive_windows']:stop_reason='3 consecutive bad 10s stress windows';break
                if elapsed>duration+35:stop_reason='runner duration watchdog';break
            except psutil.NoSuchProcess:
                if server.poll() is not None:stop_reason='server exited'
                break
    finally:
        if proc and proc.poll() is None:
            (directory/'stop.request').write_text('stop',encoding='utf-8')
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:pass
        # Also check remembered children after a launcher has exited normally.
        process_cleanup=terminate_owned(proc)
        write(directory/'process-cleanup.json',process_cleanup)
        stdout.close();stderr.close()
    rows=read_rows(raw)
    lifecycle=json.loads((directory/'lifecycle.json').read_text(encoding='utf-8')) if (directory/'lifecycle.json').exists() else {}
    origin=statistics.median(r['timestamp']-r['elapsed_s'] for r in rows) if rows else started
    entries=[]
    for name,begin,end,target in phases(kind):
        # Only call a phase completed if its full planned window was observed.
        selected=[r for r in rows if begin<=r['elapsed_s']<end]
        item={'name':name,'users':target,'start_elapsed_s':begin,'end_elapsed_s':end,'start_utc':utc(origin+begin),'end_utc':utc(origin+end),'completed':lifecycle.get('elapsed_s',0)>=end,'includes_setup':any(r['context'].get('flow')=='setup' for r in selected),**metrics(selected,end-begin)}
        item['business_only']=metrics([r for r in selected if r['context'].get('flow')!='setup'],end-begin)
        item['target_users_observed']=target is None or (item['observed_users_min']==target and item['observed_users_max']==target)
        item['criteria_pass']=bool(item['completed'] and item['target_users_observed'] and item['requests'] and item['p95_ms']<=CRITERIA['p95_ms_max'] and item['error_rate_pct']<=CRITERIA['error_rate_pct_max'] and (target is None or item['throughput_rps']>=target*CRITERIA['throughput_rps_per_user_min']))
        entries.append(item)
    result={'id':kind,'kind':kind,'users':users,'directory':str(directory.relative_to(LAB)).replace('\\','/'),'start_utc':utc(started),'end_utc':utc(),'exit_code':proc.returncode if proc else None,'stop_reason':stop_reason,'total_requests':len(rows),'total_errors':sum(not r['success'] for r in rows),'phases':entries,'server_cpu_pct_max':max((r['server_cpu_pct_one_core'] for r in resources),default=None),'server_rss_mib_max':max((r['server_rss_mib'] for r in resources),default=None),'resources_samples':len(resources),'lifecycle':lifecycle,'generator_resource_scope':'owned_process_tree','process_cleanup':process_cleanup}
    write(directory/'result.json',result)
    print(json.dumps({'finished':kind,'exit_code':result['exit_code'],'requests':len(rows),'errors':result['total_errors'],'phases':entries},ensure_ascii=False),flush=True)
    return result
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--only',choices=['smoke','warmup','baseline','load10','load25','load50','load100','stress','spike','endurance']);parser.add_argument('--server-only',action='store_true');parser.add_argument('--port',type=int,default=3111)
    options=parser.parse_args()
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',options.port))==0:raise SystemExit('Port already occupied; refusing to reuse or terminate another server')
    suite_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    suite_dir=LAB/'runs'/suite_id;suite_dir.mkdir(parents=True)
    runtime=LAB/'runtime'/suite_id;runtime.mkdir(parents=True)
    env=os.environ.copy();env.update({'SHOPKZ_DB_PATH':str(runtime/'test.sqlite'),'LAB11_FIXTURE':str(runtime/'fixture.json'),'PORT':str(options.port),'SESSION_SECRET':'lab11-disposable-session-'+suite_id,'LAB11_ACCESS_LOG':str(suite_dir/'server-access.jsonl'),'PYTHONUTF8':'1'})
    protected={str(p.relative_to(PROJECT)):digest(p) for p in PROJECT.glob('shopkz.db*') if p.is_file()}
    write(suite_dir/'user-db-before.json',protected)
    with (suite_dir/'seed-stdout.log').open('w',encoding='utf-8') as out,(suite_dir/'seed-stderr.log').open('w',encoding='utf-8') as err:subprocess.run(['node',str(LAB/'seed.cjs')],cwd=PROJECT,env=env,stdout=out,stderr=err,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    shutil.copy2(LAB/'runtime'/'seed-evidence.json',suite_dir/'seed-evidence.json')
    cpu=platform.processor()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:cpu=winreg.QueryValueEx(key,'ProcessorNameString')[0].strip()
    except Exception:pass
    environment={'os':platform.platform(),'cpu':cpu,'logical_cpu_count':psutil.cpu_count(),'physical_cpu_count':psutil.cpu_count(logical=False),'ram_total_gib':psutil.virtual_memory().total/2**30,'ram_available_gib_before':psutil.virtual_memory().available/2**30,'node':command_version(['node','--version']),'npm':command_version(['npm.cmd','--version']),'python':platform.python_version(),'python_executable':sys.executable,'locust':command_version([sys.executable,'-m','locust','--version']),'mode':'single local Locust process, headless; single Express process; loopback HTTP; same Windows host','port':options.port,'database':str(runtime/'test.sqlite'),'criteria_sha256':digest(LAB/'criteria.json'),'source_hashes':{f:digest(PROJECT/f) for f in ['server.js','db.js','utils.js','package.json']},'suite_id':suite_id,'timestamp_utc':utc()}
    write(suite_dir/'environment.json',environment);write(LAB/'environment.json',environment)
    server=None;results=[]
    out=(suite_dir/'server-stdout.log').open('w',encoding='utf-8');err=(suite_dir/'server-stderr.log').open('w',encoding='utf-8')
    try:
        server=subprocess.Popen(['node',str(LAB/'test-server.cjs')],cwd=PROJECT,env=env,stdin=subprocess.PIPE,text=True,encoding='utf-8',stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(subprocess,'CREATE_NO_WINDOW',0))
        track_owned_tree(server)
        write(suite_dir/'owned-processes.json',{'runner':os.getpid(),'server':server.pid,'started_utc':utc(),'server_owned_tree':owned_metadata(server)})
        for _ in range(100):
            if server.poll() is not None:raise RuntimeError('Test server failed; see server-stderr.log')
            with socket.socket() as sock:
                if sock.connect_ex(('127.0.0.1',options.port))==0:break
            time.sleep(.1)
        else:raise RuntimeError('Server readiness timeout')
        print(json.dumps({'suite':suite_id,'server_pid':server.pid,'database':env['SHOPKZ_DB_PATH'],'ready':True}),flush=True)
        if options.server_only:
            print('Ctrl+C to stop only this test server',flush=True)
            while server.poll() is None:time.sleep(1)
        else:
            kinds=[options.only] if options.only else ['smoke','warmup','baseline','load10','load25','load50','load100','stress','spike']
            for kind in kinds:
                result=run_one(kind,suite_dir,env,server,psutil.Process(server.pid));results.append(result)
                write(suite_dir/'suite-results.json',{'environment':environment,'criteria':CRITERIA,'runs':results})
                if result['stop_reason'] or result['exit_code']!=0:break
    finally:
        server_cleanup=terminate_owned(server);out.close();err.close()
        after={str(p.relative_to(PROJECT)):digest(p) for p in PROJECT.glob('shopkz.db*') if p.is_file()}
        write(suite_dir/'user-db-after.json',{'hashes':after,'unchanged':after==protected})
        write(suite_dir/'cleanup.json',{'server_pid':server.pid if server else None,'server_exit_code':server.returncode if server else None,'finished_utc':utc(),'only_owned_processes_terminated':True,'server_process_cleanup':server_cleanup})
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('Stopped by user; owned processes cleaned up.',file=sys.stderr);sys.exit(130)
