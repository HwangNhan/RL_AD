"""Current (operational) V4 release gate. The historical gate scripts/run_rl_goal_a_v4_release_tests.py is locked and unchanged.

Module list = the historical list (imported, not copied), except tests/test_rl_goal_a_v3_worker_observability.py, which
tests the locked historical worker scripts/rl_goal_a_v3_worker.py. That worker compares the Popen PID with the PID of the
process that wrote the terminal event, so in a Windows venv (launcher + child interpreter) 5 of its tests misclassify
exits as 'unknown' and its memory guard watches only the launcher. The historical gate is still run and reported separately.
Its replacement here, tests/test_runtime_supervisor.py, covers the same situations for rladpath.runtime.supervisor.
Added: the V4 research/demo/integrity/launcher tests of the 2026-11 correction and final-fixes rounds.
The protected-file check of the historical gate runs before and after.
usage: python scripts/run_rl_goal_a_v4_ops_release_tests.py
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import run_rl_goal_a_v4_release_tests as historical  # noqa: E402  (locked; reused read-only)

REPLACED = {'test_rl_goal_a_v3_worker_observability.py': 'test_runtime_supervisor.py'}
ADDED = ('test_runtime_supervisor.py', 'test_goal_a_v4_worker_memory_tree.py', 'test_goal_a_v4_monitor_failure.py',
         'test_goal_a_v4_spawn_failure.py', 'test_goal_a_v4_learning_repro.py', 'test_goal_a_v4_learning_paths.py',
         'test_goal_a_v4_results_api.py',
         'test_goal_a_v4_demo_api.py', 'test_goal_a_v4_integrity_paths.py', 'test_run_app_check.py',
         'test_goal_a_v4_demo_fixed_h8.py', 'test_goal_a_v4_selector.py', 'test_goal_a_v4_graph_membership.py')
MODULES = tuple(name for name in historical.MODULES if name not in REPLACED) + ADDED


def main():
    historical.verify_protected()
    missing = [name for name in MODULES if not (ROOT / 'tests' / name).is_file()]
    if missing:
        raise RuntimeError('missing test modules: ' + ', '.join(missing))
    temporary = tempfile.mkdtemp(prefix='a1g_')  # short path: some fixtures nest 64-hex cache folders (Windows MAX_PATH)
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    command = [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', f'--basetemp={temporary}',
               *(str(ROOT / 'tests' / name) for name in MODULES)]
    result = subprocess.run(command, cwd=ROOT, env=env, check=False)
    historical.verify_protected()
    print(f'ops gate: {len(MODULES)} modules; replaced {REPLACED}')
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
