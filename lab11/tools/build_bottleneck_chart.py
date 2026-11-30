r"""Draw task 19's additional diagnostic from saved task 18 evidence only.

Run: .\lab11\.venv\Scripts\python.exe lab11\tools\build_bottleneck_chart.py
No HTTP requests or document/archive authoring are performed.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sys

LAB = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
CACHE = LAB / 'runtime' / '.cache' / 'matplotlib'
CACHE.mkdir(parents=True, exist_ok=True)
os.environ.setdefault('MPLCONFIGDIR', str(CACHE))
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from PIL import Image

REQUIRED = ('p95_vs_users', 'throughput_vs_users', 'error_rate_vs_users',
            'stress_timeline', 'spike_timeline', 'resource_timeline')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def build_bottleneck_chart(output_dir=LAB):
    output = Path(output_dir).resolve()
    summary_path = output / 'summary.json'
    summary_hash_before = sha(summary_path)
    summary = read(summary_path)
    source_path = LAB / 'bottleneck-analysis.json'
    data = read(source_path)
    windows = {row['name']: row for row in data['windows']}
    names = ('before', 'initial_burst', 'later_high_load', 'final_recovery')
    selected = [windows[name] for name in names]
    login = data['high_phase_login']
    endpoint_counts = data['high_phase_over_500ms']['by_endpoint']
    login_count = endpoint_counts['01 POST /api/login [setup]']
    setup_count = endpoint_counts['02 DELETE /api/cart/:id [setup]']
    business_count = sum(count for name, count in endpoint_counts.items()
                         if not name.startswith(('01 ', '02 ')))
    assert login_count + setup_count + business_count == data['high_phase_over_500ms']['requests']

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 14,
                         'axes.labelsize': 14, 'axes.titlesize': 14,
                         'xtick.labelsize': 13, 'ytick.labelsize': 13,
                         'axes.spines.top': False, 'axes.spines.right': False,
                         'text.color': 'black', 'axes.labelcolor': 'black',
                         'savefig.dpi': 180, 'figure.facecolor': 'white'})
    fig, axes = plt.subplots(2, 1, figsize=(10, 8), layout=None)
    fig.subplots_adjust(left=0.24, right=0.975, top=0.94, bottom=0.15, hspace=0.77)
    labels = [f"{title}\n[{row['start_elapsed_s']},{row['end_elapsed_s']}), {row['duration_s']} с\nN = {row['requests']}"
              for title, row in zip(('Секіруге дейін', 'Алғашқы секіру', 'Кейінгі 100 VU', 'Қалпына келу'), selected)]
    bars = axes[0].bar(range(4), [row['p95_ms'] for row in selected],
                       color='white', edgecolor='black', linewidth=1.3, width=0.62)
    for bar, hatch, row in zip(bars, ('', '///', '..', '\\\\'), selected):
        bar.set_hatch(hatch)
        axes[0].text(bar.get_x() + bar.get_width()/2, row['p95_ms']*1.20,
                     f"{row['p95_ms']:.2f}", ha='center', fontsize=13)
    axes[0].set_yscale('log')
    axes[0].set_ylim(1, 15000)
    axes[0].axhline(500, color='#777777', linestyle='--', label='500 мс оқу шегі')
    axes[0].set_xticks(range(4), labels)
    axes[0].set(ylabel='p95, мс\nлогарифмдік шкала',
                title='а  Әр бөлек уақыт терезесінің p95 мәні')
    axes[0].grid(axis='y', color='#dddddd', linewidth=0.6)
    axes[0].set_axisbelow(True)
    axes[0].legend(loc='upper left', fontsize=13)

    counts = [login_count, setup_count, business_count]
    axes[1].barh([2, 1, 0], counts, color='white', edgecolor='black', hatch='//', height=0.52)
    axes[1].set_yticks([2, 1, 0], ['Кіру\nPOST /api/login', 'Дайындық\nDELETE /api/cart/:id', 'Негізгі бизнес\nәрекеттері'])
    for y, count in zip([2, 1, 0], counts):
        axes[1].text(count + 2, y, str(count), va='center', fontsize=13)
    axes[1].set_xlim(0, max(counts) + 16)
    axes[1].set_ylim(-1.1, 2.65)
    axes[1].set(xlabel='500 мс-тан баяу HTTP сұраныстарының саны',
                title='ә  Секірудің [45,105) терезесіндегі баяу сұраныстар')
    axes[1].grid(axis='x', color='#dddddd', linewidth=0.6)
    axes[1].set_axisbelow(True)
    axes[1].text(0.98, 0.02,
                 f"Кіру маршруты бөлек есептелді\nN = {login['requests']}; p95 = {login['p95_ms']:.2f} мс",
                 transform=axes[1].transAxes, ha='right', va='bottom', fontsize=13,
                 bbox={'facecolor': 'white', 'edgecolor': '#888888', 'pad': 5})
    fig.text(0.12, 0.015,
             'Терезелердің ұзақтығы мен сұраныс құрамы әртүрлі; p95 мәндері біріктірілмейді.\n'
             'Кіру маршрутының көрсеткіші тек өзінің 95 сұранысын сипаттайды. Жаңа жүктеме іске қосылған жоқ.',
             ha='left', va='bottom', fontsize=11)
    chart_dir = output / 'charts'
    chart_dir.mkdir(parents=True, exist_ok=True)
    image_path = chart_dir / 'bottleneck_latency.png'
    fig.savefig(image_path)
    plt.close(fig)

    entry = {
        'id': 'bottleneck_latency', 'path': 'charts/bottleneck_latency.png',
        'source': 'bottleneck-analysis.json, task 18; actual saved spike windows and login endpoint; no new load',
        'caption_kz': 'Жаппай кіру аралығындағы кідіріс және баяу сұраныстардың құрамы. Уақыт терезелері мен кіру endpoint p95 көрсеткіштері бөлек есептелген.',
        'windows_seconds': [[row['start_elapsed_s'], row['end_elapsed_s']] for row in selected],
        'source_sha256': sha(source_path),
    }
    manifest_path = chart_dir / 'manifest.json'
    existing = read(manifest_path) if manifest_path.exists() else summary['charts']
    if isinstance(existing, dict):
        existing = existing.get('charts', existing.get('figures', []))
    manifest = [dict(item) for item in existing if item.get('id') != 'bottleneck_latency']
    # Refresh metadata for the seven original chart IDs without losing entries.
    by_id = {item['id']: item for item in summary['charts']}
    manifest = [by_id.get(item['id'], item) for item in manifest]
    present = {item['id'] for item in manifest}
    manifest += [item for item in summary['charts'] if item['id'] not in present]
    manifest.append(entry)
    save(manifest_path, manifest)

    images = []
    for item in manifest:
        path = output / item['path']
        with Image.open(path) as raster:
            width, height = raster.size
            raster.verify()
        assert width >= 1200 and height >= 700, f'Image too small: {path}'
        images.append({'id': item['id'], 'path': item['path'], 'sha256': sha(path),
                       'width_px': width, 'height_px': height, 'png_decode': 'passed'})
    assert set(REQUIRED).issubset({item['id'] for item in images}), 'Required performance charts are missing'

    exact_load_data = []
    phase_sources = []
    for row in summary['load_comparison']:
        result_path = Path(summary['run_provenance'][row['id']]['result_file'])
        result = read(result_path)
        phase = next(item for item in result['phases'] if item['name'] == 'steady')
        for key in ('requests', 'errors', 'mean_ms', 'median_ms', 'p90_ms', 'p95_ms', 'p99_ms', 'max_ms', 'throughput_rps'):
            assert math.isclose(row[key], phase[key], abs_tol=1e-10, rel_tol=1e-12), (row['id'], key)
        assert math.isclose(row['throughput_rps'], row['requests']/row['duration_s'], rel_tol=1e-12)
        exact_load_data.append({key: row[key] for key in
                               ('id', 'users', 'start_elapsed_s', 'end_elapsed_s', 'requests', 'errors', 'error_rate_pct',
                                'mean_ms', 'median_ms', 'p90_ms', 'p95_ms', 'p99_ms', 'max_ms', 'throughput_rps')})
        phase_sources.append({'path': str(result_path), 'sha256': sha(result_path)})
    assert [row['users'] for row in exact_load_data] == [1, 10, 25, 50, 100]
    assert sha(summary_path) == summary_hash_before, 'Measured summary was unexpectedly modified'
    sources = [{'path': 'summary.json', 'sha256': summary_hash_before},
               {'path': 'bottleneck-analysis.json', 'sha256': sha(source_path)}, *phase_sources]
    for relative in data['source_files']:
        source = LAB / relative
        if not source.exists():
            source = LAB.parent / relative
        sources.append({'path': relative, 'resolved_path': str(source), 'sha256': sha(source)})
    verification = {
        'task': 19, 'verified_utc': datetime.now(timezone.utc).isoformat(), 'new_load_runs': False,
        'application_code_changed': False, 'measured_summary_unchanged': True,
        'all_six_required_charts_present': True, 'chart_count': len(images), 'images': images,
        'sources': sources, 'exact_load_data': exact_load_data,
        'load_validation': 'Matches original completed steady result.json values; throughput checked as requests/60 seconds. No percentiles were pooled or averaged.',
        'diagnostic_data': {
            'windows': [{key: row[key] for key in ('name', 'start_elapsed_s', 'end_elapsed_s', 'requests', 'p95_ms')} for row in selected],
            'over_500ms_interval_seconds': [45, 105],
            'over_500ms_counts': {'login': login_count, 'setup_delete': setup_count, 'business': business_count},
            'login_endpoint': {'requests': login['requests'], 'p95_ms': login['p95_ms'], 'interval_seconds': [45, 105]},
        },
        'boundary': summary['status']['performance_boundary'],
        'visual_review': {'completed': False, 'note': 'PNG decoding and dimensions passed; manual visual inspection is recorded after viewing.'},
    }
    save(output / 'performance-charts-verification.json', verification)
    return entry


if __name__ == '__main__':
    entry = build_bottleneck_chart()
    print(json.dumps({'chart': entry['path'], 'manifest': 'lab11/charts/manifest.json',
                      'verification': 'lab11/performance-charts-verification.json'}, ensure_ascii=False))
