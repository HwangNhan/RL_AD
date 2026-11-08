"""Direct diagnostic worker: execute one frozen case outside the batch runner."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import rl_goal_a_v3_runner as runner  # noqa: E402


def main():
    diagnosis = ROOT / 'outputs/review3/rl_goal_a_v3_worker_diagnosis_v1'
    runner.RUNS = diagnosis / 'direct_runtime'
    plan = runner.load_plan()
    result = runner.run_job(plan, 'smoke', 20261104, '1026')
    runner.atomic_write(diagnosis / 'direct_result.json', result)
    print('DIRECT_RESULT_COMPLETE', flush=True)


if __name__ == '__main__':
    main()
