"""Config lock for experiment V2: the lock covers configs/v2.yaml and the content of the action-risk tables."""
from __future__ import annotations

import hashlib
from pathlib import Path

from rladpath.experiment_v2.context import ROOT
from rladpath.experiment_v2.data import config_hash

LOCK_EXCLUDED = ('status', 'config_sha256')
# The action-risk tables are inputs of every result, so a change in them must break verification
# just like a change in configs/v2.yaml.
LOCKED_FILES = ('configs/v2_action_risk.yaml', 'configs/v2_action_risk_a3.yaml')


class LockError(SystemExit):
    """Raised (as SystemExit, so CLIs stop) when the locked configuration does not verify."""


def file_hashes(root=ROOT, names=LOCKED_FILES):
    return {name: hashlib.sha256((Path(root) / name).read_bytes()).hexdigest() for name in names}


def locked_hash(cfg):
    return config_hash({k: v for k, v in cfg.items() if k not in LOCK_EXCLUDED})


def verify_lock(cfg, root=ROOT, names=LOCKED_FILES):
    """The config must be locked, its own hash must match, and the covered table files must be byte-identical."""
    if cfg.get('status') != 'locked' or cfg.get('config_sha256') != locked_hash(cfg):
        raise LockError('configs/v2.yaml is not locked or was modified after locking; run `lock` after review')
    recorded = cfg.get('locked_files')
    if not isinstance(recorded, dict) or set(recorded) != set(names):
        raise LockError('the lock does not cover the action-risk tables; run `relock` with a reason')
    changed = [n for n, digest in file_hashes(root, names).items() if recorded[n] != digest]
    if changed:
        raise LockError(f'locked files changed after locking: {changed}')
    return cfg['config_sha256']
