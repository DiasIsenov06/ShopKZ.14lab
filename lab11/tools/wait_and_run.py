"""Wait for startup RAM headroom; never lower the frozen 1 GiB stop criterion."""
import json, subprocess, sys, time
from pathlib import Path
import psutil
lab=Path(__file__).resolve().parents[1]
deadline=time.monotonic()+600
with (lab/'logs'/'ram-preflight.jsonl').open('a',encoding='utf-8') as log:
    while True:
        available=psutil.virtual_memory().available/2**20
        row={'epoch':time.time(),'available_mib':available,'startup_headroom_mib':1280,'frozen_stop_mib':1024}
        log.write(json.dumps(row)+'\n');log.flush();print(json.dumps(row),flush=True)
        if available>=1280:
            raise SystemExit(subprocess.call([sys.executable,str(lab/'run_suite.py')],cwd=lab.parent))
        if time.monotonic()>=deadline:
            print('No safe startup memory headroom within 10 minutes; no additional load launched.',flush=True)
            raise SystemExit(2)
        time.sleep(15)
