"""Create and verify the Goal-A v3 source handoff without following links."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / 'A1_RL_GOAL_A_V3_READY_FOR_CLAUDE_TRAIN.zip'
INCLUDE = {'src', 'tests', 'scripts', 'configs', 'datasets', 'frontend', 'docs', 'schemas',
           'reconciliation', 'evidence', 'A3', 'outputs/review3'}
SKIP_DIRS = {'node_modules', 'dist', '__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache',
             '.git', '.runtime', 'tmp', 'temp', 'scratch', 'htmlcov', 'p3_minimal_handoff',
             'app_sessions', 'analysis_runs', 'graph_cache', 'rl_goal_a_v3_runs'}
EXCLUDED_FILES = {'.coverage', 'runner.lock'}


def is_link(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def files():
    for path in sorted(ROOT.iterdir()):
        if path.is_file() and not is_link(path) and path.suffix.lower() not in ('.zip', '.pyc', '.pyo', '.tmp', '.bak', '.log'):
            yield path
    for directory in sorted(INCLUDE):
        root = ROOT / directory
        if not root.exists() or is_link(root):
            continue
        for folder, subdirs, names in os.walk(root, followlinks=False, onerror=lambda e: (_ for _ in ()).throw(e)):
            folder = Path(folder)
            subdirs[:] = sorted(name for name in subdirs if name.lower() not in SKIP_DIRS and not is_link(folder / name)
                                and not name.lower().startswith('test_tmp'))
            for name in sorted(names):
                path = folder / name
                if is_link(path) or name in EXCLUDED_FILES or path.suffix.lower() in ('.zip', '.pyc', '.pyo', '.tmp', '.temp', '.bak', '.log'):
                    continue
                if ('q_table' in name.lower() or 'q_cache' in name.lower()) and path.suffix.lower() in ('.pkl', '.pickle', '.json'):
                    continue
                yield path


def safe_name(name):
    p = PurePosixPath(name)
    return not p.is_absolute() and '..' not in p.parts and ':' not in name and '\\' not in name


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    if ZIP.exists():
        raise FileExistsError('archive exists; refusing overwrite')
    temporary = ZIP.with_suffix('.zip.tmp')
    if temporary.exists():
        raise FileExistsError('temporary archive exists; inspect it first')
    manifest = {}
    with zipfile.ZipFile(temporary, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        for path in files():
            name = path.relative_to(ROOT).as_posix()
            if not safe_name(name):
                raise ValueError('unsafe package name: ' + name)
            data = path.read_bytes()
            archive.writestr(name, data)
            manifest[name] = {'sha256': digest(data), 'bytes': len(data)}
        archive.writestr('PACKAGE_MANIFEST_SHA256.json', json.dumps(manifest, sort_keys=True, separators=(',', ':')))
    required = ['datasets/ad_r3.jsonl', 'scripts/rl_goal_a_v3_runner.py', 'scripts/rl_goal_a_v3_report.py',
                'scripts/run_rl_goal_a_v3_pipeline_tests.py', 'tests/test_rl_goal_a_v3_runner.py',
                'outputs/review3/rl_goal_a_v3_code_completion/CODE_COMPLETION_PLAN.json',
                'outputs/review3/rl_goal_a_v3_code_completion/PHASE_B_SOURCE_LOCK.json']
    with zipfile.ZipFile(temporary) as archive:
        if archive.testzip() is not None:
            raise ValueError('archive CRC failure')
        names = archive.namelist()
        if len(names) != len(set(names)) or not all(safe_name(name) for name in names):
            raise ValueError('archive names are duplicate or unsafe')
        if not all(name in manifest for name in required):
            raise ValueError('archive is missing a required file')
        for name in required:
            if digest(archive.read(name)) != manifest[name]['sha256']:
                raise ValueError('archive content mismatch: ' + name)
    os.replace(temporary, ZIP)
    h = hashlib.sha256()
    with ZIP.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    print(json.dumps({'path': str(ZIP), 'sha256': h.hexdigest(), 'files': len(manifest), 'bytes': ZIP.stat().st_size}))


if __name__ == '__main__':
    main()
