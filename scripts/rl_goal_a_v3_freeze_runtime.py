"""Write the immutable Phase-B executable dependency lock once."""
import json
from pathlib import Path

from rl_goal_a_v3_lock import ROOT, OUT, sha

FILES = (
    'scripts/rl_goal_a_v3_runner.py', 'scripts/rl_goal_a_v3_report.py',
    'scripts/rl_goal_a_v3_worker.py', 'scripts/rl_goal_a_v3_event_wrapper.py', 'scripts/rl_goal_a_v3_direct_worker.py',
    'scripts/run_rl_goal_a_v3_direct_diagnostic.py', 'tests/test_rl_goal_a_v3_worker_observability.py',
    'scripts/rl_goal_a_v3_lock.py', 'scripts/rl_goal_a_v3_freeze_runtime.py',
    'scripts/run_rl_goal_a_v3_pipeline_tests.py', 'scripts/package_rl_goal_a_v3.py',
    'scripts/rl_goal_a_v3_memory.py', 'scripts/rl_goal_a_v3_topology.py', 'scripts/r3_probes/goal_a_v3_memory_diagnostic.py',
    'scripts/r3_probes/goal_a_v3_memory_golden.py', 'scripts/r3_probes/goal_a_v3_memory_v2_integrity.py',
    'outputs/review3/rl_goal_a_v3_memory_v2/BASELINE_RUNNER.py', 'tests/test_goal_a_v3_memory.py',
    'tests/test_rl_goal_a_v3_runner.py', 'src/rladpath/env/reward_reference_fast_eval.py',
    'src/rladpath/env/reward_reference_exact.py', 'src/rladpath/env/reward_grounded_v2.py',
    'src/rladpath/training/state_keys.py', 'src/rladpath/training/grounded_telemetry_v2.py',
    'src/rladpath/experiment_v2/traditional_baselines_v1.py',
    'src/rladpath/experiment_v2/choke_ranking_v1.py',
)


def main():
    locked = json.loads((OUT / 'integrity_before_phase_b.json').read_text(encoding='utf-8'))
    if sha(OUT / 'CODE_COMPLETION_PLAN.json') != locked['plan_sha256']:
        raise SystemExit('plan differs from Phase-A lock')
    for name, expected in locked['phase_a_source_sha256'].items():
        if sha(ROOT / name) != expected:
            raise SystemExit('Phase-A input changed: ' + name)
    body = {'plan_sha256': locked['plan_sha256'], 'files': {name: sha(ROOT / name) for name in FILES}}
    path = OUT / 'PHASE_B_SOURCE_LOCK.json'
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(body, stream, indent=2, sort_keys=True)
        stream.write('\n')
    after = {'plan_sha256': locked['plan_sha256'], 'phase_a_source_sha256': locked['phase_a_source_sha256'],
             'phase_b_source_sha256': body['files'], 'phase_b_lock_sha256': sha(path)}
    with (OUT / 'integrity_after.json').open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(after, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print('Phase-B runtime SHA-256 lock written:', path)


if __name__ == '__main__':
    main()
