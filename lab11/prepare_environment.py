"""Prepare and verify an isolated local ShopKZ environment without load testing.

Default: prepare, perform functional checks, stop the owned server, retain data.
--serve: keep this verified instance running until Ctrl+C.
"""
from __future__ import annotations
import argparse
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from run_suite import terminate_owned, track_owned_tree

LAB=Path(__file__).resolve().parent
PROJECT=LAB.parent
def save(path, data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def user_db_hashes(): return {p.name:sha(p) for p in sorted(PROJECT.glob('shopkz.db*')) if p.is_file()}
def opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve',action='store_true')
    parser.add_argument('--stop',action='store_true',help='Ask the last prepared instance to stop through its own marker file.')
    parser.add_argument('--port',type=int,default=3111)
    args=parser.parse_args()
    if args.stop:
        latest=json.loads((LAB/'safe-environment.json').read_text(encoding='utf-8'))
        if latest.get('status')!='verified_running':
            print('The last verified environment is already stopped.');return
        marker=Path(latest['stop_request']).resolve()
        if not marker.is_relative_to((LAB/'environment-checks').resolve()) or marker.name!='stop.request':
            raise SystemExit('Unsafe stop marker path.')
        marker.write_text('stop',encoding='utf-8')
        print('Graceful stop requested for the prepared test environment.');return
    if not 1024<=args.port<=65535: raise SystemExit('Use a dedicated local port between 1024 and 65535.')
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',args.port))==0:
            raise SystemExit('Port occupied; refusing to reuse or terminate an existing process.')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    runtime=LAB/'runtime'/('environment-'+stamp)
    logs=LAB/'environment-checks'/stamp
    runtime.mkdir(parents=True,exist_ok=False);logs.mkdir(parents=True,exist_ok=False)
    database=runtime/'test.sqlite';fixture_path=runtime/'fixture.json';seed_path=runtime/'seed-evidence.json'
    preserved=[LAB/'environment.json',LAB/'runtime'/'seed-evidence.json',LAB/'summary.json']
    preserved += sorted((LAB/'runs').glob('*/**/requests.jsonl'))
    old_hashes={str(p.relative_to(PROJECT)):sha(p) for p in preserved if p.is_file()}
    before=user_db_hashes()
    env=os.environ.copy()
    env.update({'SHOPKZ_DB_PATH':str(database),'LAB11_FIXTURE':str(fixture_path),'LAB11_SEED_EVIDENCE':str(seed_path),
                'PORT':str(args.port),'LAB11_ACCESS_LOG':str(logs/'server-access.jsonl'),
                'SESSION_SECRET':secrets.token_urlsafe(48),'PYTHONUTF8':'1'})
    result={'kind':'isolated_environment_preparation','load_test':False,'started_utc':datetime.now(timezone.utc).isoformat(),
            'host':'127.0.0.1','port':args.port,'database':str(database),'fixture':str(fixture_path),
            'logs':str(logs),'stop_request':str(logs/'stop.request'),'checks':[],'user_database_before':before,'status':'preparing'}
    server=None
    def check(name, condition):
        result['checks'].append({'name':name,'passed':bool(condition)})
        if not condition: raise RuntimeError(name)
    base=f'http://127.0.0.1:{args.port}'
    def api(client, method, route, payload=None):
        body=None if payload is None else json.dumps(payload).encode('utf-8')
        request=urllib.request.Request(base+route,data=body,method=method,headers={'Content-Type':'application/json'})
        with client.open(request,timeout=5) as response:
            data=json.loads(response.read().decode('utf-8'))
            if response.status!=200 or not isinstance(data,dict) or 'error' in data: raise RuntimeError('Invalid API result: '+route)
            return data
    try:
        with (logs/'seed-stdout.log').open('w',encoding='utf-8') as out,(logs/'seed-stderr.log').open('w',encoding='utf-8') as err:
            subprocess.run(['node',str(LAB/'seed.cjs')],cwd=PROJECT,env=env,stdout=out,stderr=err,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        seed=json.loads(seed_path.read_text(encoding='utf-8'))
        fixture=json.loads(fixture_path.read_text(encoding='utf-8'))
        check('SQLite seed opened the explicitly selected isolated database',seed['databasePathVerified'] and Path(seed['actualDatabaseList'][0]['file']).resolve()==database.resolve())
        check('200 distinct disposable accounts were prepared before any HTTP requests',len(fixture['accounts'])==200 and len({a['email'] for a in fixture['accounts']})==200)
        result['accounts']=200;result['products']=seed['products'];result['orders_before']=seed['orders']
        with (logs/'server-stdout.log').open('w',encoding='utf-8') as out,(logs/'server-stderr.log').open('w',encoding='utf-8') as err:
            server=subprocess.Popen(['node',str(LAB/'test-server.cjs')],cwd=PROJECT,env=env,stdin=subprocess.PIPE,text=True,encoding='utf-8',stdout=out,stderr=err,
                                    creationflags=getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(subprocess,'CREATE_NO_WINDOW',0))
            track_owned_tree(server)
            ready=None
            for _ in range(100):
                if server.poll() is not None: raise RuntimeError('Owned server exited; inspect server-stderr.log')
                for line in (logs/'server-stdout.log').read_text(encoding='utf-8').splitlines():
                    try: item=json.loads(line)
                    except json.JSONDecodeError: continue
                    if item.get('event')=='ready': ready=item
                if ready:break
                time.sleep(.1)
            check('The ready listener belongs to our own loopback-only server',bool(ready) and ready['pid']==server.pid and ready['host']=='127.0.0.1' and ready['port']==args.port)
            check('Actual running server SQLite path matches the isolated database',Path(ready['databaseList'][0]['file']).resolve()==database.resolve())
            result['server_ready']=ready
            save(logs/'owned-processes.json',{'server_pid':server.pid,'preparer_pid':os.getpid(),'database':str(database)})
            a,b=opener(),opener()
            products=api(a,'GET','/api/products')['products']
            check('Real catalog is available and contains the seeded product',len(products)==seed['products'] and any(p['id']==fixture['product']['id'] for p in products))
            for client,account in [(a,fixture['accounts'][0]),(b,fixture['accounts'][1])]:
                check('Disposable customer login succeeds with a separate cookie session',api(client,'POST','/api/login',account)['user']['email']==account['email'])
            product=fixture['product']['id']
            added=api(a,'POST','/api/cart',{'productId':product,'qty':1})['items']
            check('Account A cart receives its own item',len(added)==1 and added[0]['productId']==product and added[0]['qty']==1)
            check('Account B cart remains independent and empty',api(b,'GET','/api/cart')['items']==[])
            check('The added item is removed from account A cart',api(a,'DELETE','/api/cart/'+product)['items']==[])
            check('Product stock is unchanged',api(a,'GET','/api/products/'+product)['product']['stock']==fixture['product']['stock'])
            check('Previous performance evidence and global environment metadata are preserved',all(sha(PROJECT/p)==h for p,h in old_hashes.items()))
            check('User shopkz.db and journals are unchanged',user_db_hashes()==before)
            result['status']='verified_running' if args.serve else 'verified'
            save(logs/'verification.json',result)
            save(LAB/'safe-environment.json',result)
            if args.serve:
                print(json.dumps({'ready':True,'url':base,'database':str(database),'fixture':str(fixture_path),'logs':str(logs),'stop':'Ctrl+C stops only this owned test server.'}),flush=True)
                while server.poll() is None:
                    if (logs/'stop.request').exists():break
                    time.sleep(.25)
    except BaseException as exc:
        result['error']=str(exc);result['status']='stopped_by_user' if isinstance(exc,KeyboardInterrupt) else 'failed'
        if not isinstance(exc,KeyboardInterrupt):raise
    finally:
        result['process_cleanup']=terminate_owned(server)
        result['user_database_after']=user_db_hashes()
        result['user_database_unchanged']=result['user_database_after']==before
        result['previous_evidence_preserved']=all((PROJECT/p).is_file() and sha(PROJECT/p)==h for p,h in old_hashes.items())
        result['finished_utc']=datetime.now(timezone.utc).isoformat()
        if result['status'] in ('verified','verified_running'):result['status']='verified_and_stopped'
        save(logs/'verification.json',result);save(LAB/'safe-environment.json',result)
    print(json.dumps({'status':result['status'],'checks':len(result['checks']),'database':str(database),'url':base,'user_database_unchanged':result['user_database_unchanged'],
                      'previous_evidence_preserved':result['previous_evidence_preserved'],'remaining_owned_pids':result['process_cleanup']['remaining_owned_pids']}))

if __name__=='__main__':main()
