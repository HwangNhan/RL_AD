"""Shared loading helpers for experiment V2 (config, prepared snapshot, task environment)."""
from __future__ import annotations

from pathlib import Path

import yaml

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2.action_table import resolve_all
from rladpath.experiment_v2.data import load_model, prepare_snapshot
from rladpath.experiment_v2.env_v3 import SecurityAwareEnvV3

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / 'configs/v2.yaml'


def read_config(path=CONFIG):
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def prepared(cfg, which):
    entry = cfg['data'][which]
    info = prepare_snapshot(ROOT / entry['raw'], entry['name'], ROOT / cfg['data']['output_root'])
    if info['raw_sha256'] != entry['sha256']:
        raise SystemExit(f"{entry['raw']} does not have the declared hash")
    graph, actions, highvalue = load_model(info)
    return info, graph, actions, highvalue


def build_env(cfg, table, graph, actions, task, env_override=None, detection_scale=1.0):
    """Shared task context: dependency slice (target-derived) for every method, then the V3 environment."""
    mode = task.get('goal_mode', 'OBJECT_CONTROL')
    sliced = gt.dependency_slice(graph, actions, task['target'], mode)
    security = resolve_all(table, sliced, detection_scale)
    return SecurityAwareEnvV3(graph, sliced, task['entry'], task['target'], task['horizon'], security, goal_mode=mode,
                              v3={**cfg['env'], **(env_override or {})}, reward_config=dict(cfg['reward']))
