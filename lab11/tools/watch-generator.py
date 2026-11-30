"""Read-only process-tree observation for an already-running Locust suite.

Windows venv python.exe can be a redirector whose child does the actual work.
This observer sums the live launcher and its descendants; it never signals any
application or load process. First CPU samples are explicitly marked incomplete.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

import psutil


def utc():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--suite', type=Path, required=True)
    parser.add_argument('--max-seconds', type=int, default=1800)
    options = parser.parse_args()
    suite = options.suite.resolve()
    owned = json.loads((suite / 'owned-processes.json').read_text(encoding='utf-8'))
    runner = psutil.Process(owned['runner'])
    runner_created = runner.create_time()
    own_pid = os.getpid()
    output = suite / 'generator-process-tree.jsonl'
    audit_path = suite / 'generator-process-tree-audit.json'
    if output.exists() or audit_path.exists():
        raise SystemExit('Refusing to overwrite prior process-tree observation evidence')
    audit = {
        'kind': 'read_only_auxiliary_process_tree_observer',
        'observer_pid': own_pid,
        'suite_runner_pid': runner.pid,
        'started_utc': utc(),
        'interval_seconds': 1,
        'max_seconds': options.max_seconds,
        'output': str(output),
        'processes_signalled': 0,
        'method': 'Sum RSS and psutil non-blocking one-core CPU percent over each live Locust launcher and recursive descendants. Exclude observer. First CPU sample per process is incomplete.',
        'limitation': 'Observation begins after the suite started; earlier launcher-only generator metrics cannot be interpreted as full Locust process CPU/RSS. Server-process metrics are unaffected.',
        'samples': 0,
        'runs_observed': [],
    }
    write_json(audit_path, audit)
    cache = {}
    run_coverage = {}
    deadline = time.monotonic() + options.max_seconds
    stop_reason = 'maximum observer duration'
    print(json.dumps({'observer_pid': own_pid, 'output': str(output), 'started_utc': audit['started_utc']}), flush=True)
    try:
        with output.open('w', encoding='utf-8', buffering=1) as stream:
            while time.monotonic() < deadline:
                if (suite / 'cleanup.json').exists():
                    stop_reason = 'suite cleanup recorded'
                    break
                try:
                    if not runner.is_running() or runner.create_time() != runner_created:
                        stop_reason = 'suite runner exited'
                        break
                except psutil.NoSuchProcess:
                    stop_reason = 'suite runner exited'
                    break

                for pid_file in sorted(suite.glob('*/pids.json')):
                    try:
                        metadata = json.loads(pid_file.read_text(encoding='utf-8'))
                        if metadata.get('owner_runner_pid') != runner.pid:
                            continue
                        root = psutil.Process(metadata['locust_pid'])
                        if root.create_time() < runner_created:
                            continue  # An older, unrelated process must not be attributed.
                        members = [root] + root.children(recursive=True)
                        excluded = {own_pid}
                        details = []
                        for process in members:
                            if process.pid in excluded:
                                continue
                            try:
                                key = (process.pid, process.create_time())
                                was_warmed = key in cache
                                persistent = cache.setdefault(key, process)
                                cpu = persistent.cpu_percent(interval=None)
                                details.append({
                                    'pid': process.pid,
                                    'parent_pid': process.ppid(),
                                    'name': process.name(),
                                    'rss_mib': process.memory_info().rss / 2**20,
                                    'cpu_pct_one_core': cpu if was_warmed else None,
                                    'cpu_sample_complete': was_warmed,
                                })
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                continue
                        if not details:
                            continue
                        now = utc()
                        run = pid_file.parent.name
                        sample = {
                            'timestamp': time.time(),
                            'timestamp_utc': now,
                            'run': run,
                            'root_pid': root.pid,
                            'pids': [item['pid'] for item in details],
                            'aggregate_rss_mib': sum(item['rss_mib'] for item in details),
                            'aggregate_cpu_pct_one_core': sum(item['cpu_pct_one_core'] or 0 for item in details) if all(item['cpu_sample_complete'] for item in details) else None,
                            'cpu_sample_complete': all(item['cpu_sample_complete'] for item in details),
                            'processes': details,
                        }
                        stream.write(json.dumps(sample, ensure_ascii=False) + '\n')
                        audit['samples'] += 1
                        coverage = run_coverage.setdefault(run, {'first_utc': now, 'last_utc': now, 'samples': 0})
                        coverage['last_utc'] = now
                        coverage['samples'] += 1
                    except (FileNotFoundError, json.JSONDecodeError, psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
                time.sleep(1)
    except KeyboardInterrupt:
        stop_reason = 'observer interrupted; no application process signalled'
    finally:
        audit['finished_utc'] = utc()
        audit['stop_reason'] = stop_reason
        audit['runs_observed'] = run_coverage
        write_json(audit_path, audit)
        print(json.dumps(audit, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
