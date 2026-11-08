"""Write immutable before/after hashes for the memory-v2 work."""
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_goal_a_v3_memory_v2'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def main(label):
    if label not in ('before', 'after'):
        raise ValueError('before or after required')
    OUT.mkdir(parents=True, exist_ok=True)
    paths = list((ROOT / 'src/rladpath/env/goal_a_v3').glob('*.py'))
    paths += list((ROOT / 'tests').glob('test_goal_a_v3_*.py'))
    paths += [ROOT / name for name in (
        'datasets/ad_r3.jsonl', 'datasets/ad_r3_params.json',
        'outputs/review3/rl_goal_a_v3_code_completion/CODE_COMPLETION_PLAN.json',
        'outputs/review3/rl_goal_a_v3_code_completion/PHASE_B_SOURCE_LOCK.json',
        'outputs/review3/rl_goal_a_v3_final/RESOURCE_AMENDMENT_1.md',
        'scripts/rl_goal_a_v3_runner.py', 'scripts/rl_goal_a_v3_report.py',
        'scripts/rl_goal_a_v3_memory.py', 'tests/test_rl_goal_a_v3_runner.py')]
    result = {'captured_at_utc': datetime.now(timezone.utc).isoformat(),
              'files': {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(paths)}}
    with (OUT / f'integrity_{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print('INTEGRITY_SNAPSHOT', label, len(result['files']))


if __name__ == '__main__':
    main(sys.argv[1])
