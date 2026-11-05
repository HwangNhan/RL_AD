"""rl_release_uat_v1: hash snapshot / comparison (read-only on everything it hashes).

    python scripts/r3_probes/rl_release_uat_integrity.py before
    python scripts/r3_probes/rl_release_uat_integrity.py after
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'outputs/review3/rl_final_integration_v1'
OUT = OLD / 'release_uat_v1'
GROUNDED = ['src/rladpath/api/grounded_v2_api.py', 'src/rladpath/experiment_v2/grounded_analysis_v1.py', 'src/rladpath/experiment_v2/grounded_q_cache_v1.py',
            'src/rladpath/api/service.py', 'src/rladpath/experiment_v2/traditional_baselines_v1.py', 'src/rladpath/training/grounded_q_trainer_v2.py',
            'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py',
            'src/rladpath/env/reward_grounded_v2.py', 'configs/grounded_v2_c5_freeze.yaml', 'configs/reward_profile_rigaki_goel_v1.yaml',
            'tests/test_grounded_v2_integration.py']
FRONTEND = ['frontend/src/services/grounded-v2.ts', 'frontend/src/components/grounded/GroundedResultView.tsx', 'frontend/src/pages/GroundedAnalysisPage.tsx',
            'frontend/src/pages/RlFinalResultsPage.tsx', 'frontend/src/App.tsx', 'frontend/src/components/layout/Layout.tsx', 'frontend/src/test/grounded-v2.test.tsx',
            'frontend/src/test/fixtures/grounded_v2_acl.json', 'frontend/src/test/fixtures/rl_final_results.json']
# must never change in this stage, whatever is fixed or retired
FROZEN_GROUPS = ('evidence', 'old_locked', 'c5_baseline_core', 'thesis_tables_figures', 'thesis_docs')
CORE = ['src/rladpath/experiment_v2/traditional_baselines_v1.py', 'src/rladpath/training/grounded_q_trainer_v2.py', 'src/rladpath/env/grounded_transition_v2.py',
        'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py', 'src/rladpath/env/reward_grounded_v2.py',
        'configs/grounded_v2_c5_freeze.yaml', 'configs/reward_profile_rigaki_goel_v1.yaml']


def sha(rel):
    p = ROOT / rel
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def snapshot():
    manifest = json.loads((OLD / 'FINAL_EVIDENCE_MANIFEST.json').read_text(encoding='utf-8'))
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    tf = sorted(p.relative_to(ROOT).as_posix() for d in ('tables', 'figures') for p in (OLD / d).rglob('*') if p.is_file())
    docs = ['outputs/review3/R3_FINAL_RL_RESULTS_ALIGNED.md', 'outputs/review3/R3_FINAL_RL_RESULTS.md',
            *(p.relative_to(ROOT).as_posix() for p in sorted(OLD.glob('*')) if p.is_file() and p.name.startswith(('THESIS', 'FINAL_EVIDENCE')))]
    a3 = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / 'A3').rglob('*.zip'))
    return {'evidence': {f['path']: sha(f['path']) for f in manifest['files']},
            'evidence_manifest_records': {f['path']: f['sha256'] for f in manifest['files']},
            'old_locked': {p: sha(p) for p in smoke['locked_dependencies']}, 'old_locked_records': dict(smoke['locked_dependencies']),
            'c5_baseline_core': {p: sha(p) for p in CORE}, 'grounded_source': {p: sha(p) for p in GROUNDED}, 'grounded_frontend': {p: sha(p) for p in FRONTEND},
            'thesis_tables_figures': {p: sha(p) for p in tf}, 'thesis_docs': {p: sha(p) for p in docs}, 'a3_raw_zips': {p: sha(p) for p in a3}}


def before():
    OUT.mkdir(parents=True, exist_ok=True)
    s = snapshot()
    s['taken'] = time.strftime('%Y-%m-%d %H:%M:%S %z')
    s['evidence_match_manifest'] = s['evidence'] == s['evidence_manifest_records']
    s['old_locked_match_records'] = s['old_locked'] == s['old_locked_records']
    (OUT / 'integrity_before.json').write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding='utf-8')
    print({k: len(s[k]) for k in s if isinstance(s[k], dict)}, s['evidence_match_manifest'], s['old_locked_match_records'])


def after():
    b = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
    s = snapshot()
    report = {'taken': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'before_taken': b['taken'], 'groups': {}}
    for g in ('evidence', 'old_locked', 'c5_baseline_core', 'thesis_tables_figures', 'thesis_docs', 'a3_raw_zips', 'grounded_source', 'grounded_frontend'):
        changed = sorted(p for p in set(b[g]) | set(s[g]) if b[g].get(p) != s[g].get(p))
        report['groups'][g] = {'files': len(s[g]), 'unchanged': not changed, 'changed': changed}
    report['frozen_groups_unchanged'] = all(report['groups'][g]['unchanged'] for g in FROZEN_GROUPS)
    report['a3_raw_zips_unchanged'] = report['groups']['a3_raw_zips']['unchanged']
    report['now'] = {g: s[g] for g in ('grounded_source', 'grounded_frontend')}
    (OUT / 'integrity_after.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({g: {k: v for k, v in r.items() if k != 'files'} for g, r in report['groups'].items()}, ensure_ascii=False, indent=0))
    print('frozen unchanged:', report['frozen_groups_unchanged'])


if __name__ == '__main__':
    {'before': before, 'after': after}[sys.argv[1]]()
