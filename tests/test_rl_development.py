"""`/api/rl-development/current`: read-only, faithful to the artifacts, and honest when one is missing."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from rladpath import rl_development as dev

ROOT = Path(__file__).resolve().parents[1]
ALL_SOURCES = sorted({rel for *_, paths in dev.STAGES for rel in paths})
pytestmark = pytest.mark.skipif(not (ROOT / dev.V2_2_VERDICT).is_file(), reason='V2.2 verdict not present')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(payload, stage_id):
    return next(s for s in payload['stages'] if s['id'] == stage_id)


def test_every_stage_loads_from_the_real_artifacts():
    payload = dev.build(ROOT)
    assert payload['contract'] == dev.CONTRACT and payload['read_only'] is True
    assert payload['available_stages'] == payload['stage_count'] == len(dev.STAGES)
    assert [s['order'] for s in payload['stages']] == list(range(1, len(dev.STAGES) + 1))


def test_v2_2_is_final_and_v2_3_is_not_promoted():
    payload = dev.build(ROOT)
    verdict = json.loads((ROOT / dev.V2_2_VERDICT).read_text(encoding='utf-8'))
    assert payload['final_family'] == 'V2.2'
    assert payload['final_candidate'] == verdict['q_configuration']['candidate']
    v23 = stage(payload, 'v2_3_confirmation')['data']
    assert v23['status'] == 'v2_3_confirmation_failed' and v23['promotion_status'] == 'not_promoted'
    assert v23['review2_primary'] == 'v2_2_unified'
    assert stage(payload, 'v2_3_confirmation')['outcome'] == 'not_promoted'


def test_cluster_q_over_dp_matches_the_official_verdict():
    payload = dev.build(ROOT)
    verdict = json.loads((ROOT / dev.V2_2_VERDICT).read_text(encoding='utf-8'))['policy_value']
    rows = stage(payload, 'v2_2_confirmation')['data']['clusters'] + stage(payload, 'v2_2_extension')['data']['clusters']
    assert {r['cluster'] for r in rows} == set(verdict)
    for row in rows:
        assert row['mean_q_over_dp'] == pytest.approx(verdict[row['cluster']]['mean_q_over_dp'], abs=1e-12)
        assert row['gate_pass'] == verdict[row['cluster']]['gate_pass']
        assert row['mean_q_over_dp'] <= 1.0, 'exact DP is the oracle; Q/DP may never exceed 1'


def test_win_tie_loss_uses_the_unified_tie_rule():
    seeds = [{'q_minus_static': 1.0}, {'q_minus_static': 0.0}, {'q_minus_static': 5e-10}, {'q_minus_static': -2.0}]
    assert dev.win_tie_loss(seeds, 'q_minus_static') == {'win': 1, 'tie': 2, 'loss': 1, 'seeds': 4}
    assert dev.win_tie_loss([{}], 'q_minus_static') is None, 'no stored difference must be null, never 0/0/0'


def test_extension_reports_the_t4_t6_shortfall_instead_of_hiding_it():
    rows = {r['cluster']: r for r in stage(dev.build(ROOT), 'v2_2_extension')['data']['clusters']}
    assert rows['t4_three_routes']['gate_pass'] is False
    assert rows['t6_nested_switch']['gate_pass'] is False
    assert rows['t4_three_routes']['win_tie_loss']['replanning_dijkstra']['win'] == 0


def test_integrity_of_the_declared_artifacts_is_checked():
    payload = dev.build(ROOT)
    final = stage(payload, 'v2_2_final')['data']['artifact_integrity']
    assert final and all(row['match'] for row in final.values())
    assert all(row['match'] for row in stage(payload, 'v2_3_confirmation')['data']['artifact_integrity'])
    assert stage(payload, 'v2_2_risk_freeze')['data']['verified'] is True


def test_building_the_page_never_writes(tmp_path):
    """Run against a private copy and prove the file set and every byte are unchanged."""
    for rel in ALL_SOURCES + ['configs/v2_2_action_risk.yaml']:
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    before = {p.relative_to(tmp_path).as_posix(): sha(p) for p in tmp_path.rglob('*') if p.is_file()}
    dev.build(tmp_path)
    after = {p.relative_to(tmp_path).as_posix(): sha(p) for p in tmp_path.rglob('*') if p.is_file()}
    assert after == before


def test_a_missing_artifact_is_reported_missing_not_zero(tmp_path):
    for rel in ALL_SOURCES:
        if rel == dev.V2_3_CONFIRMATION:
            continue
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    payload = dev.build(tmp_path)
    missing = stage(payload, 'v2_3_confirmation')
    assert missing['status'] == 'missing' and missing['data'] is None and missing['error']
    assert stage(payload, 'v2_2_confirmation')['status'] == 'available', 'one gap must not break the others'
    assert payload['available_stages'] == payload['stage_count'] - 1


def test_the_endpoint_is_read_only_and_never_spawns(monkeypatch):
    from rladpath.api import service

    def refuse(*args, **kwargs):
        raise AssertionError('the development page must never start a process')
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    before = {rel: sha(ROOT / rel) for rel in ALL_SOURCES}
    first = service.get_rl_development_current()
    second = service.get_rl_development_current()
    assert first['contract'] == dev.CONTRACT
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True), \
        'two reads of unchanged artifacts must be identical'
    assert {rel: sha(ROOT / rel) for rel in ALL_SOURCES} == before
    methods = [m for r in service.app.routes if getattr(r, 'path', None) == '/api/rl-development/current'
               for m in r.methods]
    assert methods == ['GET'], f'the development endpoint must be GET only, got {methods}'
