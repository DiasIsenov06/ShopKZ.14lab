"""Create and validate the deliverable ZIP without dependencies or user data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
EXCLUDED_DIRS = {'node_modules', '.git', '.aws', '.codex', '.agents', '__pycache__',
                 'browser-cache', 'npm-cache', 'pip-cache', 'python-packages',
                 'offline-restore', 'verification', 'coverage', 'tmp', 'pdf-qa'}
EXCLUDED_FILES = {'tests/system/system-results.json',
                  'lab10/source-before/user-db-hashes.json'}

def safe_file(file):
    relative = file.relative_to(ROOT).as_posix()
    name = file.name.lower()
    return (relative not in EXCLUDED_FILES and not file.is_symlink()
            and not name.endswith(('.db', '.db-wal', '.db-shm', '.sqlite', '.sqlite3', '.pem', '.key', '.pfx', '.pyc'))
            and not (name.startswith('.env') and name != '.env.example')
            and (not name.endswith('.zip') or relative.startswith('lab10/runs/')))

def files():
    result = []
    for directory, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(name for name in dirs if name not in EXCLUDED_DIRS)
        for name in sorted(names):
            file = Path(directory) / name
            if safe_file(file):
                result.append(file)
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT.parent / 'ShopKZ_Lab10_Complete.zip')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f'Will not overwrite an existing archive: {output}')
    manifest = ROOT / 'lab10/archive-manifest.json'
    entries = []
    for file in files():
        if file == manifest:
            continue
        entries.append({'path': file.relative_to(ROOT).as_posix(), 'bytes': file.stat().st_size,
                        'sha256': hashlib.sha256(file.read_bytes()).hexdigest()})
    manifest.write_text(json.dumps({'root': 'ShopKZ_Lab10', 'exclusions': sorted(EXCLUDED_DIRS),
                                   'note': 'Manifest lists content hashes excluding its own hash.', 'files': entries},
                                  ensure_ascii=False, indent=2), encoding='utf-8')
    included = files()
    with ZipFile(output, 'x', compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for file in included:
            archive.write(file, 'ShopKZ_Lab10/' + file.relative_to(ROOT).as_posix())
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('ZIP CRC validation failed')
        for name in archive.namelist():
            relative = name.removeprefix('ShopKZ_Lab10/')
            if '..' in Path(relative).parts or not safe_file(ROOT / relative):
                raise RuntimeError(f'Forbidden archive entry: {name}')
        required = ['package.json', 'server.js', 'playwright.config.js', 'lab10/report.html',
                    'lab10/report.pdf', 'lab10/README.md', 'lab10/results-summary.json', 'lab10/test-cases.csv']
        for name in required:
            if 'ShopKZ_Lab10/' + name not in archive.namelist():
                raise RuntimeError(f'Missing deliverable: {name}')
    result = {'path': str(output), 'entries': len(included), 'bytes': output.stat().st_size,
              'sha256': hashlib.sha256(output.read_bytes()).hexdigest(), 'crc': 'passed',
              'excludedUserDatabaseAndSecrets': True}
    (ROOT / 'lab10/archive-validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
