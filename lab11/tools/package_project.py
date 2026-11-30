"""Package source, Lab 10 and Lab 11 evidence without databases/dependencies/secrets.

Run only after all test/report processes have finished writing their outputs.
No input file is modified or deleted. Existing output requires --overwrite.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone
from zipfile import ZIP_DEFLATED, ZipFile


PROJECT = Path(__file__).resolve().parents[2]
LAB = PROJECT / 'lab11'
DEFAULT_OUTPUT = PROJECT.parent / 'ShopKZ_Lab11_Complete.zip'
EXCLUDED_DIRS = {
    'node_modules', '.venv', 'venv', 'env', '__pycache__', '.pytest_cache',
    '.mypy_cache', '.ruff_cache', '.cache', '.git', '.aws', '.codex',
    'browser-cache', 'npm-cache', 'offline-restore', '.npm', '.next',
}
GENERATED_META = {'lab11/archive-manifest.json', 'lab11/archive-validation.json'}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def exclusion(path: Path) -> str | None:
    relative = path.relative_to(PROJECT)
    parts = relative.parts
    lower_parts = tuple(p.lower() for p in parts)
    name = path.name.lower()
    if any(part in EXCLUDED_DIRS or part.startswith('.venv') for part in lower_parts):
        return 'dependency, environment, cache or private configuration directory'
    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        return 'symlink or junction'
    if relative.as_posix() in GENERATED_META:
        return 'generated archive metadata handled separately'
    if name.startswith('.env') and name not in ('.env.example', '.env.sample', '.env.template'):
        return 'environment secrets'
    if name in ('id_rsa', 'id_ed25519', '.npmrc', '.pypirc', 'credentials', 'credentials.json', 'secrets.json'):
        return 'credential file'
    if name.endswith(('.pem', '.key', '.p12', '.pfx', '.pyc', '.pyo')):
        return 'private key or bytecode'
    if name.endswith(('.db', '.sqlite', '.sqlite3', '.db-wal', '.db-shm', '.sqlite-wal', '.sqlite-shm', '.sqlite3-wal', '.sqlite3-shm', '.db-journal', '.sqlite-journal', '.sqlite3-journal')):
        return 'SQLite database or journal (user and disposable test data excluded)'
    if name.endswith(('.zip', '.7z', '.tar', '.tar.gz', '.tgz', '.partial')):
        return 'nested archive or incomplete archive'
    if name == 'fixture.json' and lower_parts[:2] == ('lab11', 'runtime'):
        return 'regenerable disposable account fixture'
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--overwrite', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not args.overwrite:
        parser.error(f'Output exists: {output}; pass --overwrite to replace this generated archive.')
    if output.suffix.lower() != '.zip':
        parser.error('Output must end in .zip')
    if output == PROJECT or output.is_relative_to(PROJECT / 'node_modules'):
        parser.error('Invalid output location')

    included = []
    excluded = []
    # Avoid descending into dependency trees, while preserving all source-before
    # text and all Lab 10 screenshots/reports/results.
    pending = [PROJECT]
    while pending:
        directory = pending.pop()
        for path in sorted(directory.iterdir(), key=lambda item: item.name.casefold()):
            relative = path.relative_to(PROJECT).as_posix()
            if path.resolve() == output:
                excluded.append({'path': relative, 'reason': 'output archive'})
                continue
            reason = exclusion(path)
            if reason:
                excluded.append({'path': relative + ('/' if path.is_dir() else ''), 'reason': reason})
            elif path.is_dir():
                pending.append(path)
            elif path.is_file():
                included.append({'path': relative, 'bytes': path.stat().st_size, 'sha256': sha256(path)})
    included.sort(key=lambda row: row['path'])
    manifest = {
        'createdAt': datetime.now(timezone.utc).isoformat(),
        'project': PROJECT.name,
        'archive': output.name,
        'includedFileCountWithoutManifest': len(included),
        'includedBytesWithoutManifest': sum(row['bytes'] for row in included),
        'files': included,
        'excluded': excluded,
        'notes': [
            'The manifest itself is included without a recursive self-hash.',
            'archive-validation.json is written after final ZIP verification and is external to this ZIP.',
            'Disposable fixtures and all SQLite files can be regenerated with lab11/seed.cjs.',
        ],
    }
    manifest_path = LAB / 'archive-manifest.json'
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix('.zip.partial')
    if partial.exists():
        parser.error(f'Incomplete archive already exists: {partial}; inspect or rename it before retrying.')
    with ZipFile(partial, 'w', compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for row in included:
            archive.write(PROJECT / row['path'], f'{PROJECT.name}/{row["path"]}')
        archive.write(manifest_path, f'{PROJECT.name}/lab11/archive-manifest.json')
    with ZipFile(partial) as archive:
        bad = archive.testzip()
        names = archive.namelist()
        forbidden = []
        for archive_name in names:
            relative = Path(*archive_name.split('/')[1:])
            reason = exclusion(PROJECT / relative)
            if reason and relative.as_posix() != 'lab11/archive-manifest.json':
                forbidden.append({'path': archive_name, 'reason': reason})
        if bad or forbidden or len(names) != len(included) + 1:
            raise RuntimeError(f'Archive verification failed: crc={bad}, forbidden={forbidden}')
    partial.replace(output)
    validation = {
        'validatedAt': datetime.now(timezone.utc).isoformat(),
        'archive': str(output),
        'bytes': output.stat().st_size,
        'sha256': sha256(output),
        'fileCount': len(names),
        'crcCheck': 'passed',
        'forbiddenEntries': [],
        'lab10Preserved': any('/lab10/' in name for name in names),
        'lab11Preserved': any('/lab11/' in name for name in names),
        'excludesDatabasesDependenciesAndSecrets': True,
    }
    (LAB / 'archive-validation.json').write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
