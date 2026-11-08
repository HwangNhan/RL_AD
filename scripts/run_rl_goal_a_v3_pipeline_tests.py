"""Run the frozen Phase-A release gate plus offline Phase-B runner tests."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/run_rl_goal_a_v3_release_tests.py')], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory(prefix='goal_a_v3_pipeline_') as temp:
        subprocess.run([sys.executable, '-B', '-m', 'pytest', 'tests/test_rl_goal_a_v3_runner.py',
                        'tests/test_goal_a_v3_memory.py', 'tests/test_rl_goal_a_v3_worker_observability.py', '-q',
                        '--basetemp', str(Path(temp) / 'pytest')], cwd=ROOT, check=True)


if __name__ == '__main__':
    main()
