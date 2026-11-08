"""Run the focused Goal-A v3 release gate and protected-file integrity checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
V2_FILES = (
    'src/rladpath/actions/action_model.py', 'src/rladpath/actions/scaled_catalog.py',
    'src/rladpath/data/neo4j_jsonl.py', 'src/rladpath/domain/state.py',
    'src/rladpath/env/attack_path_env.py', 'src/rladpath/graph/capability_graph.py',
    'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/grounded_transition_v2.py',
    'src/rladpath/training/q_trainer_counted.py',
)
TESTS = (
    'tests/test_goal_a_v3_predicate.py', 'tests/test_goal_a_v3_semantics.py',
    'tests/test_goal_a_v3_reachability.py', 'tests/test_goal_a_v3_stop_slicing.py',
    'tests/test_goal_a_v3_integration.py', 'tests/test_goal_domain_admin_v1.py',
    'tests/test_q_trainer_counted.py',
)


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def main():
    reference = json.loads((ROOT / 'outputs/review3/rl_goal_a_action_model_v3_final/integrity_before.json').read_text(encoding='utf-8'))
    bad = [p for p in V2_FILES if sha(p) != reference['source'][p]]
    if sha('datasets/ad_r3.jsonl') != 'bc93fb0573651e6b1f9aad45d98e9be7cc7ea716a65d2a361d4a1be028d14aed':
        bad.append('datasets/ad_r3.jsonl')
    amendment = 'outputs/review3/rl_goal_a_v3_code_completion/SPEC_AMENDMENT_VOLUNTARY_STOP_V2.md'
    if sha(amendment) != '5af16acb1357549c784f7aa7c22e41b91c086b552a19a03aed839d9a6301631c':
        bad.append(amendment)
    if bad:
        raise SystemExit('integrity failure: ' + ', '.join(bad))
    sources = list((ROOT / 'src/rladpath/env/goal_a_v3').glob('*.py')) + [ROOT / p for p in TESTS[:5]]
    for path in sources:
        compile(path.read_bytes(), str(path), 'exec')
    with tempfile.TemporaryDirectory(prefix='goal_a_v3_release_') as temporary:
        result = subprocess.run([sys.executable, '-B', '-m', 'pytest', *TESTS, '-q',
                                 '--basetemp', str(Path(temporary) / 'pytest')], cwd=ROOT, check=False)
    if result.returncode:
        raise SystemExit(result.returncode)
    print('Goal-A v3 focused release gate and protected-file hashes: PASS')


if __name__ == '__main__':
    main()
