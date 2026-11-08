"""Run one direct worker with durable logs and hard memory/time guards."""
import csv
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from rl_goal_a_v3_worker import run_observed  # noqa: E402


def main():
    out = ROOT / 'outputs/review3/rl_goal_a_v3_worker_diagnosis_v1'
    attempt = out / ('direct_attempt_' + str(time.time_ns()))
    destinations = [out / name for name in ('direct_worker_stdout.log', 'direct_worker_stderr.log', 'process_exit_final.json', 'resource_monitor_final.csv')]
    if any(path.exists() for path in destinations):
        raise FileExistsError('direct diagnostic evidence already exists; refusing overwrite')
    with destinations[3].open('x', encoding='utf-8', newline='') as stream:
        fields = ('time', 'elapsed_seconds', 'pid', 'phase', 'rss_bytes', 'peak_rss_bytes', 'available_bytes')
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        def sample(row):
            writer.writerow(row)
            stream.flush()
        result = run_observed([sys.executable, '-u', '-X', 'faulthandler', str(ROOT / 'scripts/rl_goal_a_v3_direct_worker.py')],
                              attempt, timeout_seconds=30 * 60, memory_limit_bytes=3 * 1024 ** 3,
                              phase_dir=out, extra_env={'GOAL_A_V3_PROFILE_MEMORY': '1',
                                                        'GOAL_A_V3_DIAGNOSIS_DIR': str(out)},
                              heartbeat_callback=sample)
    shutil.copyfile(attempt / 'stdout.log', destinations[0])
    shutil.copyfile(attempt / 'stderr.log', destinations[1])
    shutil.copyfile(attempt / 'process_exit.json', destinations[2])
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['termination_source'] == 'completed' else 1


if __name__ == '__main__':
    sys.exit(main())
