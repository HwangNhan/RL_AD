"""Freeze the Phase-A input hashes and the registered v3 run scope once."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/review3/rl_goal_a_v3_code_completion'
REGISTERED = ROOT / 'outputs/review3/proposal_alignment_final_v1/plan.yaml'
DATASET = 'datasets/ad_r3.jsonl'
PROTECTED = [
    'src/rladpath/actions/action_model.py', 'src/rladpath/actions/scaled_catalog.py',
    'src/rladpath/data/neo4j_jsonl.py', 'src/rladpath/domain/state.py',
    'src/rladpath/env/attack_path_env.py', 'src/rladpath/graph/capability_graph.py',
    'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/grounded_transition_v2.py',
    'src/rladpath/training/q_trainer_counted.py',
]


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def phase_a_files():
    files = list((ROOT / 'src/rladpath/env/goal_a_v3').glob('*.py'))
    files += list((ROOT / 'tests').glob('test_goal_a_v3_*.py'))
    files += [ROOT / p for p in PROTECTED + [DATASET, 'datasets/ad_r3_params.json',
              'configs/grounded_v2_c5_freeze.yaml', 'scripts/run_rl_goal_a_v3_release_tests.py',
              'outputs/review3/rl_goal_a_v3_code_completion/SPEC_AMENDMENT_VOLUNTARY_STOP_V2.md',
              'outputs/review3/proposal_alignment_final_v1/plan.yaml']]
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(files)}


def write_once(path, body):
    with path.open('x', encoding='utf-8', newline='\n') as handle:
        handle.write(json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    targets = [OUT / p for p in ('CODE_COMPLETION_PLAN.json', 'TEST_MANIFEST.json', 'integrity_before_phase_b.json')]
    if any(p.exists() for p in targets):
        raise SystemExit('Phase B lock already exists; never overwrite')
    registered = yaml.safe_load(REGISTERED.read_text(encoding='utf-8'))
    entries, groups = registered['tasks']['entries'], registered['tasks']['groups']
    if len(entries) != 41 or len(groups) != 10 or len(set(map(str, entries))) != 41:
        raise SystemExit('registered task scope invalid')
    source = phase_a_files()
    plan = {'schema': 'goal-a-v3-code-completion-plan-v1', 'phase_a_source_sha256': source,
            'entries': list(map(str, entries)), 'groups': groups, 'target': registered['goal_semantics']['target'],
            'full_manifest_seeds': [20261111, 20261112, 20261113], 'q_seeds': [101, 102, 103, 104, 105],
            'smoke_entries': ['1026', '1119'], 'smoke_manifest_seeds': [20261104, 20261105, 20261106],
            'smoke_q_seed': 1, 'episodes': 50000, 'hp': registered['c5_config']['hyper_parameters'],
            'workers_default': 8, 'max_horizon_search': 8, 'choke_budget': 3,
            'dataset_sha256': source[DATASET]}
    write_once(targets[0], plan)
    write_once(targets[1], {'tests': {p: h for p, h in source.items() if p.startswith('tests/')},
                            'release_test_sha256': source['scripts/run_rl_goal_a_v3_release_tests.py'],
                            'phase_a_v3_tests_passed': 35, 'related_regression_passed': 41})
    write_once(targets[2], {'phase_a_source_sha256': source, 'plan_sha256': sha(targets[0])})
    print('Phase A input hashes and run scope frozen; plan SHA256:', sha(targets[0]))


if __name__ == '__main__':
    main()
