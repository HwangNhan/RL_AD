"""grounded_release_hardening_v1 integrity snapshot. Read-only except for its own output JSON.

python scripts/r3_probes/grounded_hardening_integrity.py before|after

FROZEN groups may not change at all. SOURCE groups are expected to change only where the stage's change plan says so;
`after` lists every changed path so that the list can be compared with the plan.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/grounded_release_hardening_v1'
RI = ROOT / 'outputs/review3/rl_final_integration_v1'
G = ROOT / 'outputs/reward_reference_v2_grounded'
ACTIVE_CONFIG = ['configs/grounded_v2_c5_freeze.yaml', 'outputs/reward_reference_v2_grounded/final_evaluation_v1/plan.yaml',
                 'configs/reward_profile_rigaki_goel_v1.yaml', 'configs/reward_profile_rigaki_goel_v1_pilot.yaml']
RL_CORE = ['src/rladpath/env/reward_grounded_v2.py', 'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/grounded_exact_eval_v2.py',
           'src/rladpath/env/grounded_fixture_v2.py', 'src/rladpath/training/grounded_q_trainer_v2.py', 'src/rladpath/training/q_trainer_counted.py',
           'src/rladpath/experiment_v2/traditional_baselines_v1.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py',
           'src/rladpath/experiment_v2/grounded_q_cache_v1.py', 'src/rladpath/experiment_v2/grounded_static_baselines.py']
APP_MODULES = ['src/rladpath/api/grounded_v2_api.py', 'src/rladpath/experiment_v2/grounded_analysis_v1.py', 'src/rladpath/api/process_identity.py']
FROZEN = ('evidence', 'old_locked', 'final_evaluation_v1', 'baseline_alignment_v1', 'active_config', 'rl_core', 'tables_figures',
          'history_reports', 'final_submission_v1', 'final_delivery_v1', 'a3_raw_zips')
SOURCE = ('app_modules', 'source_backend', 'source_frontend', 'tests', 'readme')


def sha(rel):
    path = ROOT / rel
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def rels(paths):
    skip = {'__pycache__', 'node_modules'}
    return sorted(p.relative_to(ROOT).as_posix() for p in paths if p.is_file() and not skip & set(p.parts) and p.suffix != '.pyc')


def snapshot():
    manifest = json.loads((RI / 'FINAL_EVIDENCE_MANIFEST.json').read_text(encoding='utf-8'))
    smoke = yaml.safe_load((G / 'plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    groups = {
        'evidence': [f['path'] for f in manifest['files']],
        'old_locked': list(smoke['locked_dependencies']),
        'final_evaluation_v1': rels((G / 'final_evaluation_v1').rglob('*')),
        'baseline_alignment_v1': rels((G / 'baseline_alignment_v1').rglob('*')),
        'active_config': ACTIVE_CONFIG,
        'rl_core': RL_CORE,
        'tables_figures': rels([*(RI / 'tables').iterdir(), *(RI / 'figures').iterdir(), RI / 'FINAL_EVIDENCE_MANIFEST.json']),
        'history_reports': ['outputs/review3/R3_LOG.md', 'outputs/review3/R3_FINAL_RL_RESULTS_ALIGNED.md', 'outputs/review3/R3_FINAL_RL_RESULTS.md',
                            *rels(RI.iterdir()), *rels((RI / 'release_uat_v1').iterdir())],
        'final_submission_v1': rels((ROOT / 'outputs/review3/final_submission_v1').iterdir()),
        'final_delivery_v1': rels((ROOT / 'outputs/review3/final_delivery_v1').iterdir()),
        'a3_raw_zips': rels((ROOT / 'A3').rglob('*.zip')),
        'app_modules': APP_MODULES,
        'source_backend': [*rels((ROOT / 'src').rglob('*')), 'run_app.py', 'pytest.ini'],
        'source_frontend': rels((ROOT / 'frontend/src').rglob('*')),
        'tests': rels((ROOT / 'tests').glob('*.py')),
        'readme': ['README.md'],
    }
    return {g: {p: sha(p) for p in sorted(set(ps))} for g, ps in groups.items()}, manifest, smoke


def main(mode):
    OUT.mkdir(parents=True, exist_ok=True)
    snap, manifest, smoke = snapshot()
    now = time.strftime('%Y-%m-%d %H:%M:%S %z')
    flags = {'evidence_match_manifest': all(snap['evidence'][f['path']] == f['sha256'] for f in manifest['files']),
             'old_locked_match_records': all(snap['old_locked'][p] == h for p, h in smoke['locked_dependencies'].items())}
    if mode == 'before':
        (OUT / 'integrity_before.json').write_text(json.dumps({'taken': now, **flags, **snap}, indent=1, ensure_ascii=False), encoding='utf-8')
        print({g: len(v) for g, v in snap.items()}, flags)
        return 0 if all(flags.values()) else 1
    before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
    result = {'taken': now, 'before_taken': before['taken'], **flags, 'groups': {}}
    for group in (*FROZEN, *SOURCE):
        changed = sorted(p for p in set(before[group]) | set(snap[group]) if before[group].get(p) != snap[group].get(p))
        result['groups'][group] = {'files': len(snap[group]), 'frozen': group in FROZEN, 'unchanged': not changed, 'changed': changed}
    result['all_frozen_unchanged'] = all(result['groups'][g]['unchanged'] for g in FROZEN)
    (OUT / 'integrity_after.json').write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding='utf-8')
    print({g: (r['files'], r['unchanged'], len(r['changed'])) for g, r in result['groups'].items()})
    print({k: result[k] for k in ('evidence_match_manifest', 'old_locked_match_records', 'all_frozen_unchanged')})
    return 0 if result['all_frozen_unchanged'] and all(flags.values()) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
