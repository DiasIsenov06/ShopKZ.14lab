r"""Analyze actual Locust evidence and draw charts without generating any load.

PowerShell, from the project directory:
  .\lab11\.venv\Scripts\python.exe lab11\tools\analyze_results.py --suite lab11\runs\<suite-id>

If --suite is omitted, selects the newest finished evidence directory, including
an explicitly aborted suite; its incomplete status is never converted to pass.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import statistics
import sys

# PowerShell can otherwise inherit cp1251, which cannot encode Kazakh letters.
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from run_suite import metrics, read_rows  # Exact same nearest-rank computation as runner.

_matplotlib_cache = LAB / 'runtime' / '.cache' / 'matplotlib'
_matplotlib_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('MPLCONFIGDIR', str(_matplotlib_cache))
import matplotlib
matplotlib.use('Agg')
from matplotlib import dates as mdates
from matplotlib import pyplot as plt

plt.rcParams.update({
    'font.family': 'DejaVu Sans', 'font.size': 12,
    'axes.labelsize': 12, 'axes.titlesize': 14,
    'xtick.labelsize': 11, 'ytick.labelsize': 11,
    'legend.fontsize': 11,
    'axes.spines.top': False, 'axes.spines.right': False,
    'axes.grid': True, 'grid.color': '#dddddd', 'grid.linewidth': 0.6,
    'savefig.dpi': 180, 'figure.facecolor': 'white',
})

EXPECTED = ('smoke', 'warmup', 'baseline', 'load10', 'load25', 'load50', 'load100', 'stress', 'spike')
METRIC_KEYS = ('requests', 'errors', 'error_rate_pct', 'mean_ms', 'median_ms', 'p90_ms', 'p95_ms',
               'p99_ms', 'max_ms', 'throughput_rps', 'duration_s', 'observed_users_min', 'observed_users_max')


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def read_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else default


def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def fnum(value, digits=2):
    return 'өлшенбеді' if value is None else f'{value:.{digits}f}'


def flatten(run, phase):
    return {'id': run['id'], 'run_id': run['id'], 'phase': phase['name'],
            'run_exit_code': run.get('exit_code'), 'stop_reason': run.get('stop_reason'), **phase}


def run_complete(run):
    if run and run.get('id') in ('smoke', 'warmup'):
        # Locust CLI timer begins slightly before events.test_start. These are
        # functional/procedural checks, not formal steady measurement windows.
        # Preserve their raw phase.completed field instead of rounding its time.
        return bool(run.get('exit_code') == 0 and not run.get('stop_reason')
                    and run.get('total_requests', 0) > 0 and run.get('total_errors') == 0)
    return bool(run and run.get('exit_code') == 0 and not run.get('stop_reason')
                and run.get('phases') and all(phase.get('completed') for phase in run['phases']))


def target_for(run, elapsed):
    kind = run['id']
    if kind == 'stress':
        index = int(elapsed // 75)
        return (10, 25, 50, 75, 100)[index] if index < 5 else 0
    if kind == 'spike':
        return 5 if elapsed < 45 else 100 if elapsed < 105 else 5 if elapsed < 165 else 0
    return run.get('users') or (25 if kind == 'endurance' else 1)


def build_timeline(run, rows, bin_seconds=5):
    if not rows:
        return []
    lifecycle_elapsed = run.get('lifecycle', {}).get('elapsed_s')
    elapsed = lifecycle_elapsed if lifecycle_elapsed is not None else max(row['elapsed_s'] for row in rows)
    timeline = []
    buckets = defaultdict(list)
    for row in rows:
        buckets[int(row['elapsed_s'] // bin_seconds)].append(row)
    for index in range(math.ceil(elapsed / bin_seconds)):
        begin = index * bin_seconds
        end = min(begin + bin_seconds, elapsed)
        selected = buckets[index]
        selected = [row for row in selected if begin <= row['elapsed_s'] < end]
        if end <= begin:
            continue
        item = {
            'run_id': run['id'], 'window_start_s': begin, 'window_end_s': end,
            'window_completed': end == begin + bin_seconds,
            'target_users': target_for(run, begin),
            **metrics(selected, end - begin),
            'observed_users_mean': statistics.mean(row['users'] for row in selected) if selected else None,
            'observed_users_last': selected[-1]['users'] if selected else None,
            'setup_requests': sum(row.get('context', {}).get('flow') == 'setup' for row in selected),
            'business_requests': sum(row.get('context', {}).get('flow') != 'setup' for row in selected),
        }
        timeline.append(item)
    return timeline


def endpoint_statistics(run, rows):
    scopes = [('all', rows, run.get('lifecycle', {}).get('elapsed_s') or
               max((row['elapsed_s'] for row in rows), default=1))]
    scopes += [(phase['name'], [row for row in rows if phase['start_elapsed_s'] <= row['elapsed_s'] < phase['end_elapsed_s']],
                phase['end_elapsed_s'] - phase['start_elapsed_s']) for phase in run.get('phases', [])
               if phase['name'] != 'all']
    result = []
    for scope, selected, duration in scopes:
        grouped = defaultdict(list)
        for row in selected:
            grouped[(row['method'], row['name'])].append(row)
        for (method, name), requests in sorted(grouped.items()):
            result.append({'run_id': run['id'], 'scope': scope, 'method': method, 'name': name,
                           **metrics(requests, duration)})
    return result


def chart_manifest_entry(chart_id, path, source, **extra):
    return {'id': chart_id, 'path': f'charts/{path.name}', 'source': source, **extra}


def comparison_charts(load, criteria, chart_dir):
    complete = sorted((row for row in load if row.get('completed') and row.get('requests')
                       and row.get('target_users_observed', True)), key=lambda row: row['users'])
    if not complete:
        return []
    charts = []
    users = [row['users'] for row in complete]
    definitions = [
        ('p95_vs_users', 'p95_ms', 'Жауап уақыты p95, мс', 'Жүктеме және p95 жауап уақыты', criteria['p95_ms_max']),
        ('throughput_vs_users', 'throughput_rps', 'Throughput, сұраныс/с', 'Жүктеме және өткізу қабілеті', None),
        ('error_rate_vs_users', 'error_rate_pct', 'Error Rate, %', 'Жүктеме және қателер үлесі', criteria['error_rate_pct_max']),
    ]
    for chart_id, key, ylabel, title, threshold in definitions:
        values = [row[key] for row in complete]
        fig, axis = plt.subplots(figsize=(8, 4.4), layout='constrained')
        axis.plot(users, values, 'o-', color='black', linewidth=1.6, label='Нақты 60 с өлшем')
        if threshold is not None:
            axis.axhline(threshold, color='#777777', linestyle='--', label='Оқу критерийі')
        else:
            axis.plot(users, [user * criteria['throughput_rps_per_user_min'] for user in users],
                      's--', color='#777777', label='Оқу критерийі 0.7 × VU')
        for x, y in zip(users, values):
            axis.annotate(f'{y:.2f}', (x, y), xytext=(0, 7), textcoords='offset points', ha='center', fontsize=10)
        if key == 'p95_ms' and min(values) > 0 and max(threshold or 0, *values) / min(values) > 30:
            axis.set_yscale('log')
            ylabel += ' (логарифмдік шкала)'
        if key == 'error_rate_pct':
            axis.set_ylim(-0.08, max(1.2, max(values) * 1.2))
        elif key != 'p95_ms':
            axis.set_ylim(bottom=0)
        axis.set(xlabel='Бір мезгілдегі виртуалды пайдаланушылар, VU', ylabel=ylabel, title=title, xticks=users)
        axis.legend(loc='best', fontsize=11)
        path = chart_dir / f'{chart_id}.png'
        fig.savefig(path)
        plt.close(fig)
        charts.append(chart_manifest_entry(chart_id, path, 'Completed steady measurement phases; individual raw requests', users=users))
    return charts


def timeline_chart(run_id, timeline, criteria, chart_dir):
    rows = [row for row in timeline if row['run_id'] == run_id]
    if run_id == 'spike':
        rows = [row for row in rows if row['window_start_s'] < 165]
    if not rows or not any(row['requests'] for row in rows):
        return None
    elapsed = [(row['window_start_s'] + row['window_end_s']) / 2 for row in rows]
    target = [row['target_users'] for row in rows]
    observed = [row['observed_users_mean'] if row['observed_users_mean'] is not None else float('nan') for row in rows]
    p95 = [row['p95_ms'] if row['p95_ms'] is not None else float('nan') for row in rows]
    errors = [row['error_rate_pct'] if row['error_rate_pct'] is not None else float('nan') for row in rows]
    fig, axes = plt.subplots(3, 1, figsize=(9, 7.6), sharex=True, layout=None)
    fig.subplots_adjust(left=0.15, right=0.985, top=0.95, bottom=0.10, hspace=0.10)
    axes[0].step([row['window_start_s'] for row in rows], target, where='post', color='#777777', linestyle='--', label='Мақсатты VU')
    axes[0].plot(elapsed, observed, color='black', linewidth=1.3, label='Нақты VU орташа')
    axes[0].set(ylabel='VU саны', title=f'{run_id.capitalize()} жүктемесі және HTTP жауаптары')
    axes[0].legend(loc='best', fontsize=11)
    axes[1].plot(elapsed, p95, 'o-', markersize=2, color='black', label='Әр 5 с терезенің raw p95')
    axes[1].axhline(criteria['p95_ms_max'], color='#777777', linestyle='--', label='p95 оқу шегі')
    axes[1].set(ylabel='p95, мс')
    axes[1].legend(loc='best', fontsize=11)
    axes[2].plot(elapsed, errors, color='black', label='Error Rate')
    axes[2].axhline(criteria['error_rate_pct_max'], color='#777777', linestyle='--', label='Қате үлесінің оқу шегі')
    axes[2].set(ylabel='Қате үлесі, %', xlabel='Locust test_start оқиғасынан уақыт, с', ylim=(-0.08, max(1.2, max((v for v in errors if not math.isnan(v)), default=0) * 1.2)))
    axes[2].legend(loc='best', fontsize=11)
    boundaries = (75, 150, 225, 300) if run_id == 'stress' else (45, 105)
    for axis in axes:
        for boundary in boundaries:
            if boundary < rows[-1]['window_end_s']:
                axis.axvline(boundary, color='#aaaaaa', linewidth=0.7)
    path = chart_dir / f'{run_id}_timeline.png'
    fig.savefig(path)
    plt.close(fig)
    return chart_manifest_entry(f'{run_id}_timeline', path, 'Per-request raw JSONL, non-overlapping 5 second windows; setup requests retained')


def resource_chart(resources, criteria, chart_dir):
    if not resources:
        return None
    rows = sorted(resources, key=lambda row: row['timestamp'])
    times = [datetime.fromtimestamp(row['timestamp'], timezone.utc) for row in rows]
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True, layout=None)
    fig.subplots_adjust(left=0.13, right=0.985, top=0.95, bottom=0.10, hspace=0.10)
    for index, run_id in enumerate(dict.fromkeys(row['run_id'] for row in rows)):
        selected = [row for row in rows if row['run_id'] == run_id]
        selected_times = [datetime.fromtimestamp(row['timestamp'], timezone.utc) for row in selected]
        marker = 'o' if len(selected) < 5 else None
        axes[0].plot(selected_times, [row['server_cpu_pct_one_core'] for row in selected], color='black', marker=marker,
                     label='Node сервері' if index == 0 else None)
        axes[1].plot(selected_times, [row['server_rss_mib'] for row in selected], color='black', marker=marker,
                     label='Node RSS' if index == 0 else None)
        axes[2].plot(selected_times, [row['system_available_ram_mib'] / 1024 for row in selected], color='black', marker=marker,
                     label='Жүйедегі бос RAM' if index == 0 else None)
    title = 'ShopKZ сервері мен жүйе ресурстары'
    if len(rows) == 1:
        title += '\nБір ғана ресурс нүктесі бар, уақыттық үрдіс өлшенбеді'
    axes[0].set(ylabel='CPU, % бір ядроға', title=title)
    axes[0].legend(loc='best', fontsize=11)
    axes[1].set(ylabel='Процесс RAM, MiB')
    axes[1].legend(loc='best', fontsize=11)
    axes[2].axhline(criteria['stress_stop']['system_available_ram_mib_under'] / 1024, color='#777777', linestyle='--', label='Қауіпсіз тоқтату шегі')
    axes[2].set(ylabel='Бос RAM, GiB', xlabel='Нақты уақыт, UTC')
    axes[2].legend(loc='best', fontsize=11)
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter('%H:%M:%S', tz=timezone.utc))
    if len(rows) == 1:
        axes[2].set_xlim(times[0] - timedelta(seconds=3), times[0] + timedelta(seconds=3))
    first_by_run = {}
    for row in rows:
        first_by_run.setdefault(row['run_id'], row['timestamp'])
    for index, (run_id, timestamp) in enumerate(first_by_run.items()):
        x = datetime.fromtimestamp(timestamp, timezone.utc)
        for axis in axes:
            axis.axvline(x, color='#bbbbbb', linewidth=0.5)
        if run_id not in ('smoke', 'warmup'):
            axes[0].annotate(run_id, xy=(x, 1), xycoords=('data', 'axes fraction'), xytext=(2, -4 - (index % 2) * 15), textcoords='offset points', fontsize=9, va='top')
    path = chart_dir / 'resource_timeline.png'
    fig.savefig(path)
    plt.close(fig)
    return chart_manifest_entry('resource_timeline', path,
                                'Valid Node server CPU/RSS and system available RAM samples approximately once per second; CPU is percent of one logical core. Generator columns are excluded; separate runs are not joined across unobserved gaps.')


def diagnostic_latency_chart(run_map, raw_by_run, chart_dir):
    """Scatter actual requests only; never imply an unobserved load curve."""
    points = [(run_id, row) for run_id, rows in raw_by_run.items() for row in rows]
    if not points:
        return None
    fig, axis = plt.subplots(figsize=(9, 5.2), layout='constrained')
    group_styles = {
        'setup': ('^', 'black', 'Setup кіру және дайындық'),
        'browse': ('o', '#777777', 'Каталогты қарау'),
        'cart': ('s', '#aaaaaa', 'Жеке себет'),
    }
    for flow, (marker, color, label) in group_styles.items():
        selected = [(run_id, row) for run_id, row in points if row.get('context', {}).get('flow') == flow]
        if not selected:
            continue
        axis.scatter([row['elapsed_s'] for _, row in selected], [row['response_time_ms'] for _, row in selected],
                     marker=marker, color=color, s=42, label=f'{label} ({len(selected)})')
        for run_id, row in selected:
            operation_id = row['name'].split(' ', 1)[0]
            axis.annotate(operation_id, (row['elapsed_s'], row['response_time_ms']), xytext=(3, 5),
                          textcoords='offset points', fontsize=9)
    failed = [row for _, row in points if not row['success']]
    if failed:
        axis.scatter([row['elapsed_s'] for row in failed], [row['response_time_ms'] for row in failed],
                     marker='x', color='black', s=85, label=f'Қате ({len(failed)})')
    values = [row['response_time_ms'] for _, row in points]
    logarithmic = min(values) > 0 and max(values) / min(values) > 20
    if logarithmic:
        axis.set_yscale('log')
    axis.set(xlabel='Әр профильдің test_start оқиғасынан уақыт, с',
             ylabel='HTTP жауап уақыты, мс' + (' (логарифмдік шкала)' if logarithmic else ''),
             title='Нақты HTTP сұраныстарының диагностикалық үзіндісі\nАяқталмаған өлшеу baseline болып есептелмейді')
    axis.legend(loc='best', fontsize=11)
    path = chart_dir / 'request_latency_diagnostic.png'
    fig.savefig(path)
    plt.close(fig)
    return chart_manifest_entry('request_latency_diagnostic', path,
                                'Individual actual raw HTTP requests from selected suite; incomplete fragment, not baseline',
                                request_count=len(points), run_ids=list(raw_by_run),
                                caption_kz=f'Тек сақталған {len(points)} HTTP сұраныс көрсетілді. Setup пен негізгі әрекеттер белгіленді. Бұл үзінді тұрақты baseline өлшемі емес.')


def preflight_ram_chart(rows, chart_dir):
    """Observed free RAM before attempting load, not a performance test."""
    rows = [row for row in rows if 'epoch' in row and 'available_mib' in row]
    if len(rows) < 2:
        return None
    rows = sorted(rows, key=lambda row: row['epoch'])
    times = [datetime.fromtimestamp(row['epoch'], timezone.utc) for row in rows]
    fig, axis = plt.subplots(figsize=(9, 4.8), layout='constrained')
    axis.plot(times, [row['available_mib'] for row in rows], 'o-', color='black', markersize=3,
              label='Нақты бос RAM бақылауы')
    frozen = rows[-1].get('frozen_stop_mib', 1024)
    headroom = rows[-1].get('startup_headroom_mib', 1280)
    axis.axhline(frozen, color='#777777', linestyle='--', label=f'Бекітілген тоқтату шегі {frozen} MiB')
    axis.axhline(headroom, color='#444444', linestyle=':', label=f'Іске қосуға қосымша қор {headroom} MiB')
    axis.set(xlabel='Алдын ала бақылау уақыты, UTC', ylabel='Бос RAM, MiB',
             title='Жүктеме басталғанға дейінгі RAM бақылауы\nБұл график жүктемелік сынақ нәтижесі емес')
    axis.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M:%S', tz=timezone.utc))
    axis.legend(loc='best', fontsize=11)
    path = chart_dir / 'ram_preflight.png'
    fig.savefig(path)
    plt.close(fig)
    return chart_manifest_entry('ram_preflight', path, 'Actual logs/ram-preflight.jsonl observations; not load testing',
                                sample_count=len(rows), frozen_stop_mib=frozen, startup_headroom_mib=headroom,
                                caption_kz='Нақты алдын ала RAM бақылауы. 1024 MiB — өзгермеген қауіпсіздік шегі; 1280 MiB — іске қосуға арналған қосымша қор.')


def final_spike_recovery(run, rows, criteria, before):
    """Evaluate the predeclared final [135,165) window and real business flows."""
    begin, end = 135, 165
    selected = [row for row in rows if begin <= row['elapsed_s'] < end]
    calculated = metrics(selected, end - begin)
    completed = bool(run and run.get('lifecycle', {}).get('elapsed_s', 0) >= end)
    sequences = {'browse': ('10', '11', '12', '13'), 'cart': ('20', '21', '22')}
    cycles = {'browse': 0, 'cart': 0}
    progress = {}
    for row in sorted(selected, key=lambda item: item['elapsed_s']):
        if not row['success']:
            continue
        context = row.get('context', {})
        flow, email = context.get('flow'), context.get('email')
        if flow not in sequences or not email:
            continue
        sequence = sequences[flow]
        operation = row['name'].split(' ', 1)[0]
        key = (flow, email)
        position = progress.get(key, 0)
        if operation == sequence[position]:
            position += 1
            if position == len(sequence):
                cycles[flow] += 1
                position = 0
        elif operation == sequence[0]:
            position = 1
        else:
            position = 0
        progress[key] = position
    home_ok = sum(row['success'] and row['name'].startswith('10 ') for row in selected)
    target_ok = bool(selected and calculated['observed_users_min'] == 5 and calculated['observed_users_max'] == 5)
    checks = {
        'full_30s_window_observed': completed,
        'five_users_observed': target_ok,
        'p95_within_500ms': bool(selected and calculated['p95_ms'] <= criteria['p95_ms_max']),
        'error_rate_within_1pct': bool(selected and calculated['error_rate_pct'] <= criteria['error_rate_pct_max']),
        'successful_home_health_requests': home_ok,
        'complete_same_session_browse_cycles': cycles['browse'],
        'complete_same_session_cart_cycles': cycles['cart'],
    }
    recovered = bool(completed and target_ok and checks['p95_within_500ms']
                     and checks['error_rate_within_1pct'] and home_ok and cycles['browse'] and cycles['cart'])
    if completed and selected:
        statement = (f"Секіруден кейінгі соңғы [135,165) 30 с терезеде {calculated['requests']} сұраныс: "
                     f"p95 {fnum(calculated['p95_ms'])} мс, Error Rate {fnum(calculated['error_rate_pct'])}%. "
                     f"Сәтті басты бет жауаптары {home_ok}, бір сессиядағы толық қарау циклдері {cycles['browse']}, "
                     f"себет циклдері {cycles['cart']}. "
                     + ('Қалпына келудің жоспарланған HTTP және бизнес критерийлері орындалды.' if recovered
                        else 'Қалпына келудің барлық жоспарланған критерийлері орындалған жоқ.'))
    else:
        statement = 'Секіруден кейінгі соңғы [135,165) 30 с терезе толық өлшенбегендіктен, жоспар бойынша қалпына келу дәлелденген жоқ.'
    return {
        'status': 'recovered' if recovered else 'recovery_criteria_not_met' if completed else 'incomplete_final_window',
        'recovered_by_http_criteria': recovered if completed else None,
        'statement_kz': statement,
        'evaluation_window_seconds': [begin, end],
        'final_window': {'start_elapsed_s': begin, 'end_elapsed_s': end, 'completed': completed, **calculated},
        'checks': checks,
        'before_p95_ms': before.get('p95_ms') if before else None,
        'recovery_p95_ms': calculated['p95_ms'],
        'recovery_error_rate_pct': calculated['error_rate_pct'],
        'p95_recovery_to_before_ratio': calculated['p95_ms'] / before['p95_ms'] if before and before.get('p95_ms') and selected else None,
        'measurement_note': 'Raw [135,165) requests; at least one complete home/catalog/search/detail and add/read/remove sequence in the same VU session. Separate broader [110,165) statistics stay in the main spike table.',
    }


def generator_tree_summary(rows, run_map, raw_by_run):
    """Separate actual descendant-tree observer from the Windows venv launcher."""
    valid = [row for row in rows if 'aggregate_rss_mib' in row and 'run' in row]
    cpu_valid = [row for row in valid if row.get('cpu_sample_complete')
                 and row.get('aggregate_cpu_pct_one_core') is not None]
    coverage = []
    for run_id in dict.fromkeys(row['run'] for row in valid):
        selected = [row for row in valid if row['run'] == run_id]
        cpu_selected = [row for row in cpu_valid if row['run'] == run_id]
        raw = raw_by_run.get(run_id, [])
        origin = statistics.median(row['timestamp'] - row['elapsed_s'] for row in raw) if raw else None
        first = min(row['timestamp'] for row in selected)
        last = max(row['timestamp'] for row in selected)
        window_coverage = []
        for phase in run_map.get(run_id, {}).get('phases', []):
            fully_covered = False
            if origin is not None and cpu_selected:
                timestamps = sorted(row['timestamp'] for row in cpu_selected)
                begin = origin + phase['start_elapsed_s']
                end = origin + phase['end_elapsed_s']
                relevant = [timestamp for timestamp in timestamps if begin - 1.5 <= timestamp <= end + 1.5]
                fully_covered = bool(relevant and relevant[0] <= begin + 1.5 and relevant[-1] >= end - 1.5
                                     and max((b - a for a, b in zip(relevant, relevant[1:])), default=0) <= 2.5)
            window_coverage.append({'phase': phase['name'], 'full_cpu_sample_coverage': fully_covered})
        coverage.append({
            'run_id': run_id, 'samples': len(selected), 'complete_cpu_samples': len(cpu_selected),
            'first_sample_utc': datetime.fromtimestamp(first, timezone.utc).isoformat(),
            'last_sample_utc': datetime.fromtimestamp(last, timezone.utc).isoformat(),
            'first_sample_elapsed_s': first - origin if origin is not None else None,
            'last_sample_elapsed_s': last - origin if origin is not None else None,
            'cpu_pct_one_core_max': max((row['aggregate_cpu_pct_one_core'] for row in cpu_selected), default=None),
            'rss_mib_max': max(row['aggregate_rss_mib'] for row in selected),
            'window_coverage': window_coverage,
        })
    return {
        'source': 'Actual generator-process-tree.jsonl observer plus resource samples explicitly scoped to the owned process tree',
        'scope': 'Actual observed launcher and all Locust descendant processes, summed; distinct from original launcher-only load_* columns.',
        'samples': len(valid), 'complete_cpu_samples': len(cpu_valid),
        'cpu_pct_one_core_max': max((row['aggregate_cpu_pct_one_core'] for row in cpu_valid), default=None),
        'rss_mib_max': max((row['aggregate_rss_mib'] for row in valid), default=None),
        'coverage_by_run': coverage,
        'limitation': 'Incomplete initial CPU samples are excluded. Coverage is listed per run and window; the external observer began during the main baseline, while later owned-tree samples explicitly identify their process scope.',
    }


def describe_status(run_map, load, stress, spike, all_rows):
    full = all(run_complete(run_map.get(kind)) for kind in EXPECTED)
    stress_run = run_map.get('stress')
    if not stress_run:
        boundary = {'status': 'not_measured', 'statement_kz': 'Stress сынағы орындалмағандықтан, өнімділік шегі анықталмады.'}
    elif stress_run.get('stop_reason') == 'resource safety threshold':
        boundary = {'status': 'resource_limited', 'statement_kz': 'Stress сынағын компьютердің ресурс қауіпсіздігі шегі тоқтатты; бұл ShopKZ істен шыққанын дәлелдемейді.'}
    elif stress_run.get('stop_reason') and 'consecutive' in stress_run['stop_reason']:
        boundary = {'status': 'stopped_on_sustained_threshold', 'statement_kz': 'Stress сынағы қатар тұрған үш 10 секундтық терезеде қауіпсіздік шегі бұзылғанда тоқтатылды; нақты шарт watchdog журналында сақталды.'}
    elif run_complete(stress_run):
        boundary = {'status': 'failure_point_not_found_up_to_100', 'statement_kz': '10–100 VU аралығындағы шектеулі Stress сынағында қауіпсіздік шарттары бойынша істен шығу нүктесі табылған жоқ. Бұл 100 VU-дан жоғары қуаттың дәлелі емес.'}
    else:
        boundary = {'status': 'incomplete', 'statement_kz': 'Stress сынағының барлық сатылары аяқталмады; толық диапазон бойынша шек туралы қорытынды жасауға болмайды.'}
    highest_all = max((row.get('users', 0) for rows in all_rows.values() for row in rows), default=0)
    highest_stress = max((row.get('users', 0) for row in all_rows.get('stress', [])), default=0)
    boundary['highest_observed_users'] = highest_stress if stress_run else highest_all
    boundary['highest_observed_users_all_profiles'] = highest_all
    boundary['highest_observed_stress_users'] = highest_stress
    boundary['highest_completed_stress_target'] = max((phase['users'] for phase in stress if phase.get('completed')), default=None)
    if boundary['status'] == 'resource_limited':
        boundary['statement_kz'] += (f" Stress кезінде нақты ең жоғары жүктеме {highest_stress} VU болды; "
                                     f"толық аяқталған ең жоғары тұрақты саты {boundary['highest_completed_stress_target']} VU. "
                                     'Аяқталмаған сатылардың жоспарлы 60 секундқа бөлінген көрсеткіштері тұрақты өлшем ретінде қолданылмайды.')
    by_phase = {phase['phase']: phase for phase in spike}
    before, after = by_phase.get('before'), by_phase.get('recovery')
    recovery = {'status': 'not_measured', 'recovered_by_http_criteria': None, 'statement_kz': 'Spike кейін қалпына келу толық өлшенген жоқ.'}
    if after and after.get('completed') and after.get('requests'):
        recovered = bool(after.get('target_users_observed') and after.get('criteria_pass'))
        recovery.update({
            'status': 'recovered' if recovered else 'recovery_criteria_not_met',
            'recovered_by_http_criteria': recovered,
            'before_p95_ms': before.get('p95_ms') if before else None,
            'recovery_p95_ms': after.get('p95_ms'),
            'recovery_error_rate_pct': after.get('error_rate_pct'),
            'p95_recovery_to_before_ratio': after['p95_ms'] / before['p95_ms'] if before and before.get('p95_ms') else None,
            'statement_kz': 'Жүктеме 5 VU-ға түскеннен кейін қалпына келу терезесінде HTTP жауаптары белгіленген оқу критерийлеріне сәйкес келді.' if recovered else 'Жүктеме төмендегеннен кейінгі толық терезе өлшенді, бірақ қалпына келудің барлық оқу критерийлері орындалмады.',
        })
    endurance = run_map.get('endurance')
    endurance_status = 'completed_4h' if run_complete(endurance) and endurance.get('lifecycle', {}).get('elapsed_s', 0) >= 14400 else 'partial' if endurance else 'not_run'
    return {
        'full_suite_completed': full,
        'smoke_warmup_status_basis': 'Exit 0, no stop reason, at least one actual request and no HTTP/semantic errors; raw phase.completed times remain unchanged.',
        'expected_run_ids': list(EXPECTED),
        'completed_run_ids': [kind for kind in run_map if run_complete(run_map[kind])],
        'missing_run_ids': [kind for kind in EXPECTED if kind not in run_map],
        'incomplete_run_ids': [kind for kind in run_map if not run_complete(run_map[kind])],
        'performance_boundary': boundary, 'spike_recovery': recovery,
        'load100': {'executed': 'load100' in run_map, 'completed': run_complete(run_map.get('load100')), 'planned_users': 100},
        'endurance': {'status': endurance_status, 'planned_users': 25, 'planned_seconds': 14400,
                      'statement_kz': 'Төрт сағаттық Endurance жоспары дайындалды; орындалу мәртебесі нақты журналдармен бөлек көрсетілді.'},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', type=Path)
    parser.add_argument('--supplement-suite', type=Path, action='append', default=[],
                        help='Additional saved suite with distinct run IDs; repeatable. Primary environment stays primary.')
    parser.add_argument('--output-dir', type=Path, default=LAB)
    args = parser.parse_args()
    if args.suite:
        suite = args.suite.resolve()
        if not suite.exists():
            suite = LAB / 'runs' / args.suite
    else:
        candidates = [path for path in (LAB / 'runs').iterdir() if path.is_dir() and (path / 'cleanup.json').exists()
                      and ((path / 'suite-results.json').exists() or any(path.glob('*/result.json')))]
        if not candidates:
            raise SystemExit('No finished suite with actual result evidence exists; nothing was charted.')
        suite = sorted(candidates)[-1]
    if not suite.is_dir():
        raise SystemExit(f'Suite directory is unavailable: {suite}')
    suite = suite.resolve()
    source_suites = [suite]
    for requested in args.supplement_suite:
        candidate = requested.resolve()
        if not candidate.is_dir():
            candidate = (LAB / 'runs' / requested).resolve()
        if not candidate.is_dir():
            raise SystemExit(f'Supplement suite directory is unavailable: {candidate}')
        if candidate in source_suites:
            raise SystemExit(f'Duplicate suite directory: {candidate}')
        source_suites.append(candidate)
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    chart_dir = output / 'charts'
    chart_dir.mkdir(exist_ok=True)
    suite_data = read_json(suite / 'suite-results.json', {})
    environment_raw = read_json(suite / 'environment.json', suite_data.get('environment', {}))
    environment = dict(environment_raw)
    supplement = read_json(LAB / 'environment-supplement.json', {})
    augmented_environment_fields = []
    for key in ('cpu', 'physical_cpu_count', 'logical_cpu_count', 'ram_total_gib', 'instrumentation'):
        if not environment.get(key) and supplement.get(key) is not None:
            environment[key] = supplement[key]
            augmented_environment_fields.append(key)
    if 'cpu' in augmented_environment_fields:
        environment['cpu_source'] = supplement.get('cpu_source')
        environment['cpu_supplement_probe_utc'] = supplement.get('probe_utc')
    criteria = suite_data.get('criteria') or read_json(LAB / 'criteria.json')
    run_map, run_provenance = {}, {}
    suite_environments = {}
    for source_suite in source_suites:
        source_data = read_json(source_suite / 'suite-results.json', {})
        source_environment = read_json(source_suite / 'environment.json', source_data.get('environment', {}))
        source_criteria = source_data.get('criteria') or criteria
        if source_criteria != criteria:
            raise SystemExit(f'Cannot merge suites with different frozen criteria: {source_suite}')
        source_hash = source_environment.get('criteria_sha256')
        primary_hash = environment_raw.get('criteria_sha256')
        if source_hash and primary_hash and source_hash != primary_hash:
            raise SystemExit(f'Frozen criteria SHA256 differs in supplementary suite: {source_suite}')
        source_records = {run['id']: run for run in source_data.get('runs', [])}
        for path in sorted(source_suite.glob('*/result.json')):
            run = read_json(path)
            source_records[run['id']] = run
        if not source_records:
            raise SystemExit(f'No actual result records in requested suite: {source_suite}')
        suite_environments[str(source_suite)] = source_environment
        for run_id, source_run in source_records.items():
            if run_id in run_map:
                raise SystemExit(f'Duplicate run ID {run_id}; supplementary suites must contain distinct run IDs. No evidence was overwritten.')
            run = dict(source_run)
            directory_value = run.get('directory')
            actual_directory = Path(directory_value) if directory_value else source_suite / run_id
            if directory_value and not actual_directory.is_absolute():
                actual_directory = LAB / actual_directory
            if not actual_directory.is_dir():
                actual_directory = source_suite / run_id
            actual_directory = actual_directory.resolve()
            if not actual_directory.is_relative_to((LAB / 'runs').resolve()):
                raise SystemExit(f'Run evidence resolves outside lab11/runs: {actual_directory}')
            run['source_suite'] = str(source_suite)
            run['source_suite_directory'] = str(source_suite)
            run['source_environment'] = source_environment
            run_map[run_id] = run
            run_provenance[run_id] = {
                'suite_directory': str(source_suite), 'run_directory': str(actual_directory),
                'result_file': str(actual_directory / 'result.json'), 'environment': source_environment,
                'criteria_sha256': source_hash,
            }
    if not run_map:
        raise SystemExit('No actual per-run result.json exists; no numbers were invented.')
    # Exact generated filenames only: a re-analysis of an incomplete/new suite
    # must never leave charts from another suite masquerading as its evidence.
    for chart_id in ('p95_vs_users', 'throughput_vs_users', 'error_rate_vs_users',
                     'stress_timeline', 'spike_timeline', 'resource_timeline',
                     'request_latency_diagnostic', 'ram_preflight'):
        previous = chart_dir / f'{chart_id}.png'
        if previous.is_file() and not previous.is_symlink():
            previous.unlink()
    runs = sorted(run_map.values(), key=lambda run: EXPECTED.index(run['id']) if run['id'] in EXPECTED else len(EXPECTED))
    raw_by_run = {}
    endpoints, timeline, resources, malformed, owned_generator_rows = [], [], [], [], []
    for run in runs:
        directory = Path(run_provenance[run['id']]['run_directory'])
        raw_path = directory / 'requests.jsonl'
        rows = read_rows(raw_path)
        raw_by_run[run['id']] = rows
        if raw_path.exists():
            invalid = len([line for line in raw_path.read_text(encoding='utf-8').splitlines() if line.strip()]) - len(rows)
            if invalid:
                malformed.append({'run_id': run['id'], 'malformed_raw_lines': invalid})
        timeline.extend(build_timeline(run, rows))
        endpoints.extend(endpoint_statistics(run, rows))
        for row in read_rows(directory / 'resources.jsonl'):
            scope = row.get('load_resource_scope', 'Windows venv launcher only, not actual Locust descendant tree')
            resources.append({'run_id': run['id'], 'source_suite': run['source_suite'], 'load_metric_scope': scope, **row})
            if scope.startswith('owned_process_tree'):
                owned_generator_rows.append({
                    'timestamp': row['timestamp'],
                    'timestamp_utc': datetime.fromtimestamp(row['timestamp'], timezone.utc).isoformat(),
                    'run': run['id'], 'root_pid': (row.get('load_process_pids') or [None])[0],
                    'pids': row.get('load_process_pids', []), 'aggregate_rss_mib': row['load_rss_mib'],
                    'aggregate_cpu_pct_one_core': row.get('load_cpu_pct_one_core'),
                    'cpu_sample_complete': row.get('load_cpu_sample_complete', False),
                    'source': str(directory / 'resources.jsonl'),
                })
    load = [flatten(run, phase) for run in runs if run['id'] == 'baseline' or run['id'].startswith('load')
            for phase in run.get('phases', []) if phase['name'] == 'steady']
    stress = [flatten(run, phase) for run in runs if run['id'] == 'stress' for phase in run.get('phases', [])]
    spike = [flatten(run, phase) for run in runs if run['id'] == 'spike' for phase in run.get('phases', [])]
    charts = comparison_charts(load, criteria, chart_dir)
    for kind in ('stress', 'spike'):
        chart = timeline_chart(kind, timeline, criteria, chart_dir)
        if chart:
            charts.append(chart)
    chart = resource_chart(resources, criteria, chart_dir)
    if chart:
        charts.append(chart)
    status = describe_status(run_map, load, stress, spike, raw_by_run)
    if 'spike' in run_map:
        before = next((phase for phase in spike if phase['phase'] == 'before'), None)
        status['spike_recovery'] = final_spike_recovery(run_map['spike'], raw_by_run.get('spike', []), criteria, before)
    owned_run_ids = {row['run'] for row in owned_generator_rows}
    generator_rows = owned_generator_rows + [
        {**row, 'source': str(source_suite / 'generator-process-tree.jsonl')}
        for source_suite in source_suites for row in read_rows(source_suite / 'generator-process-tree.jsonl')
        if row.get('run') in run_map and row.get('run') not in owned_run_ids
    ]
    generator_rows.sort(key=lambda row: row['timestamp'])
    generator_summary = generator_tree_summary(generator_rows, run_map, raw_by_run)
    launcher_resources = [row for row in resources if not row['load_metric_scope'].startswith('owned_process_tree')]
    completed_load = [row for row in load if row.get('completed') and row.get('requests')]
    preflight_rows = read_rows(LAB / 'logs' / 'ram-preflight.jsonl')
    diagnostic_samples = []
    if not completed_load:
        chart = diagnostic_latency_chart(run_map, raw_by_run, chart_dir)
        if chart:
            charts.append(chart)
        for run_id, rows in raw_by_run.items():
            if not rows:
                continue
            end_elapsed = max(row['elapsed_s'] for row in rows)
            diagnostic_samples.append({
                'run_id': run_id, 'baseline_eligible': False, 'completed_steady_measurement': False,
                'interval_start_elapsed_s': 0, 'interval_end_elapsed_s': end_elapsed,
                'duration_basis': 'Locust test_start to the last recorded request completion, final point included; fragment only, not the intended full profile.',
                **metrics(rows, max(end_elapsed, 0.000001)),
            })
    if not status['full_suite_completed']:
        chart = preflight_ram_chart(preflight_rows, chart_dir)
        if chart:
            charts.append(chart)
    resource_stops = [run for run in runs if run.get('stop_reason') == 'resource safety threshold']
    status['resource_safety_stop_observed'] = bool(resource_stops)
    status['resource_blocked'] = bool(resource_stops and not status['full_suite_completed'])
    preflight_valid = [row for row in preflight_rows if 'epoch' in row and 'available_mib' in row]
    preflight_summary = {
        'source': 'logs/ram-preflight.jsonl', 'classification': 'Preflight observation, not a load-test measurement',
        'sample_count': len(preflight_valid),
        'available_mib_min': min((row['available_mib'] for row in preflight_valid), default=None),
        'available_mib_max': max((row['available_mib'] for row in preflight_valid), default=None),
        'frozen_stop_mib': preflight_valid[-1].get('frozen_stop_mib') if preflight_valid else None,
        'startup_headroom_mib': preflight_valid[-1].get('startup_headroom_mib') if preflight_valid else None,
    }
    load_analysis = [f"{row['users']} VU кезінде {row['requests']} сұраныс өлшенді: p95 {fnum(row['p95_ms'])} мс, Throughput {fnum(row['throughput_rps'])} сұраныс/с, Error Rate {fnum(row['error_rate_pct'])}%." for row in completed_load]
    if len(completed_load) >= 2:
        ordered = sorted(completed_load, key=lambda row: row['users'])
        first, last = ordered[0], ordered[-1]
        load_analysis.append(f"{first['users']}–{last['users']} VU аралығында p95 {fnum(first['p95_ms'])} мс-тан {fnum(last['p95_ms'])} мс-қа, ал Throughput {fnum(first['throughput_rps'])}-тен {fnum(last['throughput_rps'])} сұраныс/с-қа өзгерді. Бұл бір жергілікті серияның бақылауы.")
    if not load_analysis:
        load_analysis = ['Baseline және тұрақты жүктеме үшін толық өлшеу терезелері алынбады. Бос мәндер сәтті нәтиже ретінде түсіндірілмейді.']
    spike_analysis = [f"{row['phase']} терезесі: p95 {fnum(row.get('p95_ms'))} мс; Error Rate {fnum(row.get('error_rate_pct'))}%; толық аяқталуы {row.get('completed', False)}." for row in spike if row.get('requests')]
    spike_analysis.append(status['spike_recovery']['statement_kz'])
    bottleneck = [
        'Бұл өлшемдер кідіріс, өткізу қабілеті және процесс ресурстарының байланысын көрсетеді. SQL profiler, event-loop delay және бөлек хосттағы қайталама сынақ орындалмағандықтан, SQLite, CPU немесе Node.js дәлелденген тар орын деп жарияланбайды.',
        'Locust генераторы мен Node сервері бір компьютерде жұмыс істейді және RAM мен CPU үшін бәсекелеседі. Ресурс қауіпсіздігіне байланысты тоқтау қолданбаның өз шегіне тең емес.',
    ]
    if resources:
        bottleneck.append(f"Сервердің ең үлкен бақыланған CPU мәні {fnum(max(row['server_cpu_pct_one_core'] for row in resources))}% бір логикалық ядроға, RSS {fnum(max(row['server_rss_mib'] for row in resources))} MiB. Жүйедегі ең аз бос RAM {fnum(min(row['system_available_ram_mib'] for row in resources))} MiB.")
    limitations_kz = [
        'Сынақ loopback HTTP арқылы бір компьютерде орындалды; желілік кідіріс пен өндірістік инфрақұрылым модельденген жоқ.',
        'Locust браузердегі HTML/CSS отрисовкасын, JavaScript орындалуын және Core Web Vitals көрсеткіштерін өлшемейді.',
        'Оқу критерийлері тапсырыс берушінің ресми талаптары емес; олар өлшеулерге дейін бекітілді.',
        'Каталогтағы шағын бастапқы деректер жиыны және бір серия нәтижелері үлкен өндірістік базаға тікелей көшірілмейді.',
        'Әр деңгейдегі бір 60 секундтық терезе сенімділік интервалын немесе көпсағаттық тұрақтылықты дәлелдемейді.',
        'CPU psutil арқылы бір логикалық ядроның пайызы ретінде, RAM RSS арқылы тіркелді; мониторинг пен JSONL жазу да аздаған ресурс жұмсайды.',
        'Кіру кезіндегі bcrypt тексеруі нақты API-де қалады; setup сұраныстары бастапқы журналдарда сақталып, негізгі тұрақты өлшемдерден уақыт бойынша бөлінеді.',
        'Негізгі серияның бастапқы resources.jsonl файлдарындағы load_cpu және load_rss Windows venv launcher процесіне жатады; олар толық Locust ресурстары ретінде түсіндірілмейді. owned_process_tree деп нақты белгіленген кейінгі өлшемдер мен бөлек observer журналы ғана генератордың толық ағашының статистикасына енгізіледі.',
    ]
    if status['endurance']['status'] != 'completed_4h':
        limitations_kz.append('Төрт сағаттық Endurance орындалған жоқ; тек қайта орындалатын жоспары мен сценарийі дайындалды.')
    if malformed:
        limitations_kz.append('Кейбір JSONL жолдары толық емес немесе оқылмайды; саны source_validation бөлімінде көрсетілді.')
    if status['missing_run_ids'] or status['incomplete_run_ids']:
        limitations_kz.append('Орындалмаған немесе толық аяқталмаған профильдер status бөлімінде берілді; олар үшін сәтті нәтиже көрсетілмейді.')
    if status['resource_blocked']:
        available = min((row['system_available_ram_mib'] for row in resources), default=None)
        limitations_kz.append(f"Таңдалған серия бос RAM қауіпсіздігі бойынша тоқтатылды: ең аз тіркелген мән {fnum(available)} MiB, бекітілген шек {criteria['stress_stop']['system_available_ram_mib_under']} MiB. Бұл қолданбаның өнімділік шегін дәлелдемейді.")
    if not completed_load and diagnostic_samples:
        fragment_count = sum(item['requests'] for item in diagnostic_samples)
        limitations_kz.append(f'Сақталған {fragment_count} сұраныстың қысқа диагностикалық үзіндісі baseline емес. Оның перцентильдері тек осы шағын үлгіні сипаттайды; 10/25/50/100 VU нәтижелерін алмастырмайды.')
    if generator_summary['samples']:
        baseline_partial = any(entry['run_id'] == 'baseline' and any(not phase['full_cpu_sample_coverage'] for phase in entry['window_coverage'])
                               for entry in generator_summary['coverage_by_run'])
        limitations_kz.append('Нақты Locust процестер ағашының ресурстары бөлек observer немесе owned_process_tree ретінде белгіленген журналда өлшенді; әр профильдің қамтылуы generator_process_tree_summary бөлімінде көрсетілді.'
                              + (' Observer baseline кезінде қосылғандықтан, оның алғашқы бөлігінің CPU/RAM тарихы толық емес.' if baseline_partial else ''))
    if len(source_suites) > 1:
        limitations_kz.append('Қосымша профиль жеке оқшау сервермен және жаңа тест БД-мен бөлек серияда орындалды. Негізгі орта сипаттамасы негізгі сериядан алынды; әр профильдің өз ортасы мен нақты бастапқы каталогы run_provenance бөлімінде сақталды. Қауіпсіздікпен тоқтаған бастапқы Stress кейінгі сынақпен алмастырылмайды.')
    conclusion = ('Оқшауланған ShopKZ экземплярында барлық шектеулі HTTP профильдері нақты орындалып, бастапқы журналдар мен ресурстар сақталды. '
                  if status['full_suite_completed'] else 'Шектеулі серия толық аяқталмады; есепте нақты орындалған өлшемдер мен орындалмаған жоспарлар ажыратылды. ')
    conclusion += status['performance_boundary']['statement_kz'] + ' ' + status['spike_recovery']['statement_kz']
    summary = {
        'schema_version': 1, 'generated_at': datetime.now(timezone.utc).isoformat(),
        'suite_directory': str(suite), 'suite_directories': [str(path) for path in source_suites],
        'supplement_suites': [str(path) for path in source_suites[1:]],
        'run_provenance': run_provenance,
        'suite_environments': suite_environments,
        'environment': environment, 'criteria': criteria,
        'environment_raw': environment_raw,
        'environment_supplement': supplement,
        'environment_provenance': {'raw_suite_file': str(suite / 'environment.json'),
                                   'supplement_file': str(LAB / 'environment-supplement.json') if supplement else None,
                                   'augmented_fields': augmented_environment_fields,
                                   'note': 'Raw suite environment was not modified; supplemental RAM probe is a separate timestamp, never the run RAM baseline.'},
        'runs': runs, 'load_comparison': load, 'stress': stress, 'spike': spike,
        'endpoints': endpoints, 'charts': charts, 'status': status,
        'resource_summary': {'samples': len(resources),
                             'server_cpu_pct_max': max((row['server_cpu_pct_one_core'] for row in resources), default=None),
                             'server_rss_mib_max': max((row['server_rss_mib'] for row in resources), default=None),
                             'launcher_cpu_pct_max': max((row['load_cpu_pct_one_core'] for row in launcher_resources), default=None),
                             'launcher_rss_mib_max': max((row['load_rss_mib'] for row in launcher_resources), default=None),
                             'launcher_metrics_are_actual_locust_process_tree': False,
                             'scope_note': 'Node server and system RAM measurements are valid. Older unscoped load_* fields measure the Windows venv launcher; only explicitly owned_process_tree fields and the external observer are used for actual Locust tree statistics.',
                             'available_ram_mib_min': min((row['system_available_ram_mib'] for row in resources), default=None)},
        'source_validation': {'malformed_jsonl': malformed,
                              'raw_request_counts': {kind: len(rows) for kind, rows in raw_by_run.items()}},
        'diagnostic_samples': diagnostic_samples,
        'preflight_ram': preflight_summary,
        'generator_process_tree_summary': generator_summary,
        'load_analysis_kz': load_analysis,
        'stress_analysis_kz': [status['performance_boundary']['statement_kz']],
        'spike_analysis_kz': spike_analysis, 'bottleneck_analysis_kz': bottleneck,
        'conclusion_kz': conclusion, 'limit_statement_kz': status['performance_boundary']['statement_kz'],
        'limitations_kz': limitations_kz, 'limitations': limitations_kz,
        'methodology': 'Individual request completion timestamps, half-open phase windows [start,end), nearest-rank percentiles; throughput=completed requests/window seconds; no averaging of percentiles. Timeline uses separate raw non-overlapping 5-second bins.',
    }
    table_groups = {'load_comparison': load, 'stress': stress, 'spike': spike}
    table_rows = [{'table': table_name, **row} for table_name, rows in table_groups.items() for row in rows]
    fields = ['table', 'id', 'phase', 'users', 'start_elapsed_s', 'end_elapsed_s', 'start_utc', 'end_utc',
              'completed', 'target_users_observed', 'criteria_pass', 'includes_setup', *METRIC_KEYS]
    write_json(output / 'summary.json', summary)
    write_json(output / 'tables.json', {'schema_version': 1, 'tables': table_groups})
    write_csv(output / 'tables.csv', table_rows, fields)
    write_csv(output / 'timeline.csv', timeline, ['run_id', 'window_start_s', 'window_end_s', 'window_completed',
              'target_users', *METRIC_KEYS, 'observed_users_mean', 'observed_users_last', 'setup_requests', 'business_requests'])
    write_json(output / 'endpoint-summary.json', endpoints)
    write_csv(output / 'endpoint-summary.csv', endpoints, ['run_id', 'scope', 'method', 'name', *METRIC_KEYS])
    write_csv(output / 'resources.csv', resources, ['run_id', 'source_suite', 'timestamp', 'elapsed_wall_s', 'server_cpu_pct_one_core',
              'server_rss_mib', 'load_cpu_pct_one_core', 'load_rss_mib', 'load_metric_scope', 'system_available_ram_mib', 'system_cpu_pct'])
    generator_flat = [{**row, 'pids': ','.join(str(pid) for pid in row.get('pids', []))} for row in generator_rows]
    write_csv(output / 'generator-process-tree.csv', generator_flat,
              ['timestamp', 'timestamp_utc', 'run', 'root_pid', 'pids', 'aggregate_rss_mib',
               'aggregate_cpu_pct_one_core', 'cpu_sample_complete', 'source'])
    write_csv(output / 'preflight-ram.csv', preflight_valid, ['epoch', 'available_mib', 'frozen_stop_mib', 'startup_headroom_mib'])
    write_json(output / 'diagnostic-samples.json', diagnostic_samples)
    print(json.dumps({'suite': str(suite), 'summary': str(output / 'summary.json'),
                      'charts': [chart['path'] for chart in charts], 'status': status}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
