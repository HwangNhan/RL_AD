"""Frozen Q-learning configuration (Candidate C) and its verification.

Every later run that trains Q-learning on V2.2 must call `verify_q_freeze()` first: it re-checks the hash of the frozen
configuration, the risk freeze, the amendment, the tuning plan, the tuning and confirmation artifacts, and the sources that define
the environment and the action model.
"""
from __future__ import annotations

from pathlib import Path

from rladpath.experiment_v2 import freeze_v22, tuning_v22

ROOT = Path(__file__).resolve().parents[3]
Q_FREEZE = ROOT / 'configs/v2_2_q_config_frozen_v1.yaml'
STATUS = 'frozen_before_structural_validation'

SOURCES = {
    'environment_v22': 'src/rladpath/experiment_v2/v22.py',
    'environment_v3_base': 'src/rladpath/experiment_v2/env_v3.py',
    'action_model': 'src/rladpath/actions/action_model.py',
    'q_trainer': 'src/rladpath/training/q_trainer.py',
    'tuning_tools': 'src/rladpath/experiment_v2/tuning_v22.py',
    'pilot_tools': 'src/rladpath/experiment_v2/pilot_v22.py',
}
TRAINING_KEYS = ('episodes', 'exploration', 'alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay',
                 'reverse_episode_replay', 'reverse_replay_passes')


def verify_q_freeze(path=Q_FREEZE, root=ROOT) -> dict:
    record = tuning_v22.load_locked(path)
    problems = []
    if record['status'] != STATUS:
        problems.append('status')
    freeze = freeze_v22.verify_freeze(root=root)
    if freeze['freeze_sha256'] != record['references']['risk_freeze_sha256']:
        problems.append('risk_freeze')
    from rladpath import amendments
    amended = []
    for name, row in record['references']['files'].items():
        status, _ = amendments.check(row['path'], row['sha256'], source_root=root)  # fail-closed
        if status is None:
            problems.append(name)
        elif status != 'locked_match':
            amended.append({'file': row['path'], 'status': status})
    plan = tuning_v22.load_locked(Path(root) / record['references']['files']['tuning_plan']['path'])
    chosen = plan['candidates'][record['candidate']]
    if {k: chosen[k] for k in TRAINING_KEYS} != record['q_learning']:
        problems.append('q_learning_differs_from_the_selected_candidate')
    if problems:
        raise ValueError('Q freeze violated: ' + ', '.join(problems))
    if amended:
        record['amendment_verified'] = amended
    return record
