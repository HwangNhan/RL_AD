"""Freeze of the V2.2 risk model, environment formula, reward and transition semantics before any Q-learning is trained.

The freeze records hashes of the files and config sections that define the MDP. Q-learning hyperparameters are deliberately
NOT part of it (they stay in development). `verify_freeze` raises if anything that defines the MDP has changed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
FREEZE = ROOT / 'configs/v2_2_risk_freeze.yaml'
STATUS = 'frozen_before_q_training'

FILES = {
    'risk_table': 'configs/v2_2_action_risk.yaml',
    'environment_v22': 'src/rladpath/experiment_v2/v22.py',
    'environment_v3_base': 'src/rladpath/experiment_v2/env_v3.py',
    'security_aware_env': 'src/rladpath/env/security_aware_env.py',
    'attack_path_env': 'src/rladpath/env/attack_path_env.py',
    'ad_state': 'src/rladpath/domain/state.py',
    'security_state': 'src/rladpath/domain/security_state.py',
    'action_model': 'src/rladpath/actions/action_model.py',
    'adaptive_gate': 'src/rladpath/experiment_v2/adaptive_gate.py',
}
CONFIG_SECTIONS = ('env', 'reward', 'baselines', 'gate')   # sections of configs/v2_2.yaml that define the MDP and the baselines
FORMULA = 'p_detect(a, l) = clip(base_detection(a) * (1 + alert_sensitivity(a) * l), 0, p_max); block when alert >= alert_threshold'


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def section_hash(config: dict) -> str:
    body = {k: config[k] for k in CONFIG_SECTIONS}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def freeze_hash(record: dict) -> str:
    body = {k: v for k, v in record.items() if k != 'freeze_sha256'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def build_freeze(config_path, evidence: dict, root=ROOT) -> dict:
    config = yaml.safe_load(Path(config_path).read_text(encoding='utf-8'))
    record = {
        'risk_model_status': STATUS, 'version': 'v2-2-freeze-1', 'calibrated': False,
        'formula': FORMULA, 'p_max': yaml.safe_load((Path(root) / FILES['risk_table']).read_text(encoding='utf-8'))['p_max'],
        'frozen_files': {name: {'path': rel, 'sha256': sha256_file(Path(root) / rel)} for name, rel in FILES.items()},
        'config_sections': {'file': 'configs/v2_2.yaml', 'sections': list(CONFIG_SECTIONS), 'sha256': section_hash(config)},
        'evidence': evidence,
        'not_frozen': ['q_learning hyperparameters (development)', 'task list / holdout', 'official evaluation settings'],
        'rule': 'No change to risk, reward, transition or baseline semantics after this point. A change needs a new version.'}
    record['freeze_sha256'] = freeze_hash(record)
    return record


def write_freeze(record: dict, path=FREEZE):
    if Path(path).exists():
        raise FileExistsError(f'{path} already exists; a freeze is never rewritten')
    Path(path).write_text(yaml.safe_dump(record, sort_keys=False), encoding='utf-8')


def verify_freeze(path=FREEZE, root=ROOT) -> dict:
    record = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    problems = []
    if record.get('risk_model_status') != STATUS:
        problems.append('risk_model_status')
    if freeze_hash(record) != record.get('freeze_sha256'):
        problems.append('freeze_sha256')
    from rladpath import amendments
    amended = []
    for name, row in record['frozen_files'].items():
        status, _ = amendments.check(row['path'], row['sha256'], source_root=root)  # fail-closed
        if status is None:
            problems.append(name)
        elif status != 'locked_match':
            amended.append({'file': row['path'], 'status': status})
    config = yaml.safe_load((Path(root) / record['config_sections']['file']).read_text(encoding='utf-8'))
    if section_hash(config) != record['config_sections']['sha256']:
        problems.append('config_sections')
    if problems:
        raise ValueError('V2.2 risk freeze violated: ' + ', '.join(problems))
    if amended:
        record['amendment_verified'] = amended  # not part of freeze_hash; the locked file itself is unchanged
    return record
