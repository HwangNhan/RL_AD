"""Protected source fingerprints must still match.

This file used to test a `label_task(deadline=...)` parameter. That change edited
src/rladpath/evaluation/choke_point_ground_truth.py, which configs/evaluation/choke_point_predictor_frozen_v1.json
fingerprints, so it was reverted to the recorded bytes. The test now guards against any such silent drift: every
source file a protected config records together with a SHA-256 must still hash to that value.
"""
import hashlib
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PROTECTED_CONFIGS = ['configs/evaluation/choke_point_predictor_frozen_v1.json', 'configs/v2_1_generation_plan.yaml',
                     'configs/v2_2_generation_plan.yaml', 'configs/v2_2_q_config_frozen_v1.yaml',
                     'configs/v2_2_risk_freeze.yaml', 'configs/v2_2_structural_extension_plan_v1.yaml',
                     'configs/v2_3_tuning_plan_v1.yaml']


def recorded_source_hashes(node, found):
    """(source path, recorded sha256) pairs, whether stored as {path: sha} or {path: ..., sha256: ...}."""
    if isinstance(node, dict):
        path = next((v for v in node.values() if isinstance(v, str) and v.startswith('src/rladpath/')), None)
        digest = next((v for k, v in node.items() if 'sha' in str(k).lower() and isinstance(v, str) and len(v) == 64), None)
        if path and digest:
            found.add((path, digest))
        for key, value in node.items():
            if isinstance(key, str) and key.startswith('src/rladpath/') and isinstance(value, str) and len(value) == 64:
                found.add((key, value))
            recorded_source_hashes(value, found)
    elif isinstance(node, list):
        for value in node:
            recorded_source_hashes(value, found)
    return found


def pairs():
    rows = []
    for rel in PROTECTED_CONFIGS:
        config = ROOT / rel
        if not config.is_file():
            continue
        text = config.read_text(encoding='utf-8-sig')
        data = json.loads(text) if config.suffix == '.json' else yaml.safe_load(text)
        rows += [(rel, path, digest) for path, digest in sorted(recorded_source_hashes(data, set()))]
    return rows


PAIRS = pairs()


def test_the_guard_actually_found_fingerprints():
    assert len(PAIRS) >= 10, 'the fingerprint scan found too few entries to be meaningful'
    assert any(path.endswith('choke_point_ground_truth.py') for _, path, _ in PAIRS)


@pytest.mark.parametrize('config,path,recorded', PAIRS, ids=[f'{c.split("/")[-1]}::{p.split("/")[-1]}' for c, p, _ in PAIRS])
def test_protected_source_still_matches_its_recorded_hash(config, path, recorded):
    """Either the locked bytes, or an approved amendment that pairs exactly (locked hash -> current hash) and keeps
    the original bytes. The locked config itself is never re-recorded."""
    from rladpath import amendments
    status, reason = amendments.check(path, recorded, ROOT)
    assert status is not None, f'{path} no longer matches {config} and no amendment covers it: {reason}'
