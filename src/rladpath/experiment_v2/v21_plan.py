"""Locked generation plan for V2.1: seeds and every file that influences the generated data or its screening.

The plan is written once (status locked_before_generation). `verify_plan` recomputes every hash and refuses any seed that
is not listed, so a generator run cannot silently use another seed, preset, converter or gate.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
PLAN = ROOT / 'configs/v2_1_generation_plan.yaml'

TRACKED = {
    'generator_wrapper': 'scripts/generate_adsynth_candidate.py',
    'generator_source_audit': 'scripts/audit_adsynth_source.py',
    'converter': 'scripts/convert_adsynth_to_sharphound.py',
    'importer': 'src/rladpath/data/snapshot_importer.py',
    'intake': 'src/rladpath/api/intake.py',
    'action_model': 'src/rladpath/actions/action_model.py',
    'adaptive_gate': 'src/rladpath/experiment_v2/adaptive_gate.py',
    'v2_environment': 'src/rladpath/experiment_v2/env_v3.py',
    'risk_table': 'configs/v2_action_risk.yaml',
    'risk_table_a3': 'configs/v2_action_risk_a3.yaml',
    'v2_config': 'configs/v2.yaml',
}
FORBIDDEN_SEEDS = (2026102411,)


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def plan_hash(plan: dict) -> str:
    body = {k: v for k, v in plan.items() if k != 'plan_sha256'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def file_hashes(root=ROOT) -> dict:
    return {name: sha256_file(Path(root) / rel) for name, rel in TRACKED.items()}


def build_plan(adsynth_source, adsynth_fingerprint, preset_path, development, holdout, root=ROOT, tracked=None,
               plan_version='v2_1-generation-plan-v1', purpose=None, forbidden=None, extra=None) -> dict:
    tracked = tracked or TRACKED
    plan = {
        'plan_version': plan_version, 'status': 'locked_before_generation',
        'purpose': purpose or 'Development graphs for V2.1 with the adaptive-opportunity gate; holdout seeds stay unused until '
                              'the task gate, reward/risk and Q-learning hyperparameters are locked.',
        'adsynth': {'source_path': str(adsynth_source), 'source_fingerprint_sha256': adsynth_fingerprint,
                    'preset': 'adsynth/experiment_params/vul_1k.json', 'preset_sha256': sha256_file(preset_path),
                    'only_fields_changed': ['seed', 'graph_name']},
        'profile': 'vul_1k', 'development_seeds': list(development), 'holdout_candidate_seeds': list(holdout),
        'forbidden_seeds': list(FORBIDDEN_SEEDS if forbidden is None else forbidden),
        'rules': ['generate only the development seeds in the listed order', 'holdout seeds are not generated in this phase',
                  'no seed is skipped, added or replaced after results are seen',
                  'no Q-learning, no risk-table change, no official run in this phase'],
        'tracked_files': {name: {'path': rel, 'sha256': sha256_file(Path(root) / rel)} for name, rel in tracked.items()},
    }
    if extra:
        plan.update(extra)
    plan['plan_sha256'] = plan_hash(plan)
    return plan


def write_plan(plan: dict, path=PLAN):
    path = Path(path)
    if path.exists():
        raise FileExistsError(f'{path} already exists; a locked plan is never rewritten')
    path.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True), encoding='utf-8')


def load_plan(path=PLAN) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def verify_plan(path=PLAN, root=ROOT, adsynth_fingerprint=None, seed=None, phase='development') -> dict:
    """Raise ValueError unless the plan hash, tracked files, (optionally) ADSynth fingerprint and seed all match."""
    plan = load_plan(path)
    problems = []
    if plan_hash(plan) != plan.get('plan_sha256'):
        problems.append('plan_sha256')
    from rladpath import amendments
    amended = []
    for name, row in plan['tracked_files'].items():
        status, _ = amendments.check(row['path'], row['sha256'], source_root=root)  # fail-closed
        if status is None:
            problems.append(name)
        elif status != 'locked_match':
            amended.append({'file': row['path'], 'status': status})
    if adsynth_fingerprint is not None and adsynth_fingerprint != plan['adsynth']['source_fingerprint_sha256']:
        problems.append('adsynth_source_fingerprint')
    if seed is not None:
        allowed = plan['development_seeds'] if phase == 'development' else plan['holdout_candidate_seeds']
        if seed in plan['forbidden_seeds'] or seed not in allowed:
            problems.append(f'seed_{seed}_not_allowed_in_{phase}')
    if problems:
        raise ValueError('Generation plan violated: ' + ', '.join(problems))
    if amended:
        plan['amendment_verified'] = amended
    return plan
