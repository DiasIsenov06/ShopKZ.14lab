"""Real process-safety integration checks; run only after measured load stops.

Creates its own idle Python process trees and an independent control process.
It never enumerates or signals unrelated machine processes. Fixture mode is
internal and uses the same file, so no generated executable code is needed.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import psutil

LAB = Path(__file__).resolve().parents[1]
FLAGS = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def utc():
    return datetime.now(timezone.utc).isoformat()


def identity(process):
    return {'pid': process.pid, 'create_time': process.create_time(), 'name': process.name()}


def alive(item):
    try:
        process = psutil.Process(item['pid'])
        return (process.create_time() == item['create_time'] and process.is_running()
                and process.status() != psutil.STATUS_ZOMBIE)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


def tree_snapshot(proc):
    try:
        root = psutil.Process(proc.pid)
        return [identity(item) for item in [root] + root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def emergency_cleanup(identities):
    """Independent finalizer for explicitly captured test-created identities."""
    for item in reversed(identities):
        if alive(item):
            process = psutil.Process(item['pid'])
            if process.create_time() == item['create_time']:
                try:
                    process.kill()
                except psutil.NoSuchProcess:
                    pass
    deadline = time.monotonic() + 3
    while any(alive(item) for item in identities) and time.monotonic() < deadline:
        time.sleep(.05)


def fixture(role, mode, directory):
    directory.mkdir(parents=True, exist_ok=True)
    # The forced tree survives a console interrupt, exercising bounded fallback.
    if mode == 'forced':
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if hasattr(signal, 'SIGBREAK'):
            signal.signal(signal.SIGBREAK, signal.SIG_IGN)
    child = None
    next_role = {'parent': 'child', 'child': 'grandchild'}.get(role)
    if next_role:
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), '--fixture-role', next_role,
             '--fixture-mode', mode, '--fixture-directory', str(directory)],
            stdin=subprocess.PIPE if mode == 'graceful' else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8', creationflags=FLAGS)
    record = identity(psutil.Process(os.getpid())) | {'role': role, 'mode': mode, 'parent_pid': os.getppid()}
    (directory / f'{role}-ready.json').write_text(json.dumps(record), encoding='utf-8')
    if mode == 'forced':
        while True:
            time.sleep(.25)
    else:
        for line in sys.stdin:
            if line.strip() == 'stop':
                break
        if child and child.poll() is None:
            child.stdin.write('stop\n')
            child.stdin.flush()
            child.wait(timeout=3)


def start_fixture(role, mode, directory):
    return subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), '--fixture-role', role,
         '--fixture-mode', mode, '--fixture-directory', str(directory)],
        stdin=subprocess.PIPE if mode == 'graceful' else subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        text=True, encoding='utf-8', creationflags=FLAGS)


def wait_ready(proc, directory, roles):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise AssertionError(f'Fixture launcher exited unexpectedly: {proc.returncode}')
        if all((directory / f'{role}-ready.json').exists() for role in roles):
            try:
                return [json.loads((directory / f'{role}-ready.json').read_text(encoding='utf-8')) for role in roles]
            except json.JSONDecodeError:
                pass
        time.sleep(.05)
    raise AssertionError('Test-created fixture tree did not become ready')


def main():
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = LAB / 'runtime' / f'process-cleanup-verify-{timestamp}'
    directory.mkdir(parents=True)
    output = LAB / 'logs' / 'process-cleanup-verification.json'
    if output.exists():
        raise SystemExit('Refusing to overwrite prior process-cleanup verification evidence')
    output.parent.mkdir(parents=True, exist_ok=True)
    result = {
        'kind': 'real_owned_process_cleanup_integration', 'started_utc': utc(),
        'runtime': str(directory), 'load_test': False, 'application_started': False,
        'criteria_or_load_windows_changed': False, 'cases': [], 'passed': False,
    }
    spec = importlib.util.spec_from_file_location('lab11_runner_cleanup_check', LAB / 'run_suite.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    control = None
    control_identities = []
    all_created = []
    roots = []
    try:
        control_dir = directory / 'independent-control'
        control = start_fixture('control', 'forced', control_dir)
        roots.append(control)
        all_created.extend(tree_snapshot(control))
        control_ready = wait_ready(control, control_dir, ['control'])
        control_identities = tree_snapshot(control)
        all_created.extend(control_identities)
        result['control_processes'] = control_identities

        for mode in ('graceful', 'forced'):
            case_dir = directory / mode
            proc = start_fixture('parent', mode, case_dir)
            roots.append(proc)
            all_created.extend(tree_snapshot(proc))
            ready = wait_ready(proc, case_dir, ['parent', 'child', 'grandchild'])
            created = tree_snapshot(proc)
            all_created.extend(created)
            case = {'mode': mode, 'created_identities': created, 'fixture_ready_identities': ready}
            result['cases'].append(case)
            assert len(ready) == 3 and all(alive(item) for item in ready)
            assert all(item['pid'] not in {entry['pid'] for entry in control_identities} for item in created)
            runner.track_owned_tree(proc)
            remembered = runner.owned_metadata(proc)
            case['owner_metadata'] = remembered
            assert remembered['owner_runner_pid'] == os.getpid()
            assert {item['pid'] for item in ready}.issubset({item['pid'] for item in remembered['members']})

            started = time.monotonic()
            cleanup = runner.terminate_owned(proc)
            case['cleanup_elapsed_seconds'] = time.monotonic() - started
            case['cleanup_result'] = cleanup
            case['remaining_created_identities'] = [item for item in created if alive(item)]
            case['control_still_alive'] = all(alive(item) for item in control_ready)
            assert not case['remaining_created_identities'], 'Owned fixture descendants survived cleanup'
            assert not cleanup['remaining_owned_pids'], 'Cleanup reported surviving owned processes'
            assert case['control_still_alive'], 'Independent test-created control process was affected'
            if mode == 'graceful':
                assert 'owned root stdin graceful stop' in cleanup['actions']
                assert not any(action.startswith(('terminate ', 'kill ')) for action in cleanup['actions']), 'Graceful fixture required forced termination'
            else:
                assert any(action.startswith(('terminate ', 'kill ')) for action in cleanup['actions']), 'Forced fallback was not exercised'
                if os.name == 'nt':
                    assert case['cleanup_elapsed_seconds'] <= 9.5, 'Windows fallback exceeded the bounded nine-second budget plus scheduling tolerance'
            case['passed'] = True
            print(json.dumps({'case': mode, 'passed': True, 'elapsed_seconds': case['cleanup_elapsed_seconds'], 'created_processes': len(created)}), flush=True)
        result['passed'] = True
    except Exception as error:
        result['error'] = repr(error)
        raise
    finally:
        # Only independently captured identities created by this test are eligible.
        # Readiness/assertion failures must not leave a still-starting fixture tree.
        for proc in roots:
            if proc.poll() is None:
                all_created.extend(tree_snapshot(proc))
        all_created = list({(item['pid'], item['create_time']): item for item in all_created}.values())
        emergency_cleanup(all_created)
        for proc in roots:
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        result['control_finally_stopped'] = not any(alive(item) for item in control_identities)
        result['remaining_test_created_processes'] = [item for item in all_created if alive(item)]
        result['finished_utc'] = utc()
        if result['remaining_test_created_processes']:
            result['passed'] = False
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'passed': result['passed'], 'evidence': str(output)}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixture-role', choices=('parent', 'child', 'grandchild', 'control'))
    parser.add_argument('--fixture-mode', choices=('graceful', 'forced'))
    parser.add_argument('--fixture-directory', type=Path)
    arguments = parser.parse_args()
    if arguments.fixture_role:
        fixture(arguments.fixture_role, arguments.fixture_mode, arguments.fixture_directory)
    else:
        main()
