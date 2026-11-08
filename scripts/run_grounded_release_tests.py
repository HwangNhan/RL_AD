"""Run the active grounded-v2 release tests, and only those. Exit code 0 means every one of them passed.

    python scripts/run_grounded_release_tests.py                backend, then frontend
    python scripts/run_grounded_release_tests.py --backend      backend only
    python scripts/run_grounded_release_tests.py --frontend     frontend only (needs `npm ci` in frontend/)

The legacy V2.2 / A3 tests are not part of this profile: they are reported by the full suite (`python -m pytest tests`).
Why not plain `pytest -m grounded_release`: it would import all 225 test modules first, and pytest.ini's temp folder may be
unusable on a given machine. This command names the modules, puts scripts/ on the path and uses a fresh temp folder.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_TESTS = ['src/test/goal-a.test.tsx', 'src/test/grounded-v2.test.tsx', 'src/test/demo-mode.test.tsx', 'src/test/rl-training-evidence.test.tsx', 'src/test/choke-semantics.test.tsx']


def modules():
    sys.path.insert(0, str(ROOT / 'tests'))
    try:
        from conftest import GROUNDED_RELEASE_MODULES
    finally:
        sys.path.pop(0)
    return sorted(GROUNDED_RELEASE_MODULES)


def backend():
    names = modules()
    missing = [n for n in names if not (ROOT / 'tests' / n).is_file()]
    if missing:
        print(f'Release test modules are missing: {missing}', file=sys.stderr)
        return 2
    temp = Path(tempfile.mkdtemp(prefix='rladpath-release-'))
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8',
           'PYTHONPATH': os.pathsep.join(filter(None, [str(ROOT / 'scripts'), os.environ.get('PYTHONPATH')]))}
    command = [sys.executable, '-m', 'pytest', '-q', '-m', 'grounded_release', f'--basetemp={temp / "t"}', *(f'tests/{n}' for n in names)]
    try:
        return subprocess.run(command, cwd=ROOT, env=env, check=False).returncode
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def frontend():
    npx = shutil.which('npx')
    if not npx:
        print('npx is not available in PATH.', file=sys.stderr)
        return 2
    return subprocess.run([npx, 'vitest', 'run', *FRONTEND_TESTS], cwd=ROOT / 'frontend', check=False).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--backend', action='store_true')
    parser.add_argument('--frontend', action='store_true')
    args = parser.parse_args()
    both = args.backend == args.frontend
    codes = {}
    if both or args.backend:
        codes['backend'] = backend()
    if both or args.frontend:
        codes['frontend'] = frontend()
    print('grounded release tests:', ', '.join(f"{k} {'PASS' if v == 0 else f'FAIL (exit {v})'}" for k, v in codes.items()))
    return 0 if all(v == 0 for v in codes.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
