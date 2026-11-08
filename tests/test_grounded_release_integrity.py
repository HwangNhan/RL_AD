"""grounded_release_hardening_v1: the frozen grounded-v2 files are enforced by SHA-256, not only compared with each other.

Tampering always happens on a COPY under tmp_path. The real configs and evidence are only read.
"""
from __future__ import annotations

import ast
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from rladpath.api import grounded_v2_api as gapi
from rladpath.experiment_v2 import grounded_analysis_v1 as ga
from rladpath.experiment_v2 import grounded_q_cache_v1 as qcache
from rladpath.experiment_v2 import grounded_release_lock as lock
from rladpath.paths import CODE_ROOT
from rladpath.training import grounded_q_trainer_v2 as gq
from test_upload_workflow import live_client

CODE = 'GROUNDED_CONFIG_INTEGRITY_MISMATCH'
EVIDENCE_MANIFEST_REL = 'outputs/review3/rl_final_integration_v1/FINAL_EVIDENCE_MANIFEST.json'
MAIN_BENCHMARK = 'outputs/reward_reference_v2_grounded/baseline_alignment_v1/main_benchmark.csv'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def copy(root, rel):
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(CODE_ROOT / rel, target)
    return target


@pytest.fixture
def tree(tmp_path):
    """A private copy of the three frozen config files."""
    root = tmp_path / 'tree'
    for rel in (ga.FINAL_PLAN, ga.C5_FREEZE, ga.REWARD_PROFILE):
        copy(root, rel)
    return root


@pytest.fixture
def evidence_tree(tmp_path):
    """A private copy of the evidence manifest, every file it lists, and the figures."""
    root = tmp_path / 'evidence'
    copy(root, EVIDENCE_MANIFEST_REL)
    for record in json.loads((CODE_ROOT / EVIDENCE_MANIFEST_REL).read_text(encoding='utf-8'))['files']:
        copy(root, record['path'])
    for rel in lock.EXPECTED_FIGURES:
        copy(root, rel)
    return root


@pytest.fixture
def client():
    with live_client() as c:
        yield c


def use_evidence_tree(monkeypatch, root):
    monkeypatch.setattr(gapi, 'CODE_ROOT', root)
    monkeypatch.setattr(gapi, 'EVIDENCE_DIR', root / 'outputs/review3/rl_final_integration_v1')
    monkeypatch.setattr(gapi, 'EVIDENCE_MANIFEST', root / EVIDENCE_MANIFEST_REL)


def add_comment(path):
    """Same values, different bytes: the value comparison alone cannot see this."""
    path.write_bytes(path.read_bytes() + b'\n# tampered, values unchanged\n')


# ---- the allowlist itself ---------------------------------------------------------------------------------------------------------
def test_allowlist_matches_its_recorded_sources():
    """The expected hashes come from the locked manifests, not from whatever is on disk now."""
    evidence = {f['path']: f['sha256'] for f in json.loads((CODE_ROOT / EVIDENCE_MANIFEST_REL).read_text(encoding='utf-8'))['files']}
    candidate = json.loads((CODE_ROOT / 'outputs/review3/final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json').read_text(encoding='utf-8'))
    assert set(lock.EXPECTED_CONFIG) == {ga.FINAL_PLAN, ga.C5_FREEZE, ga.REWARD_PROFILE}
    for rel, expected in lock.EXPECTED_CONFIG.items():
        assert evidence[rel] == expected
    assert candidate['evidence_manifest']['path'] == EVIDENCE_MANIFEST_REL
    assert candidate['evidence_manifest']['sha256'] == lock.EXPECTED_EVIDENCE_MANIFEST_SHA256
    recorded = {f['path']: f['sha256'] for f in candidate['figures']}
    assert lock.EXPECTED_FIGURES and all(recorded[rel] == expected for rel, expected in lock.EXPECTED_FIGURES.items())


def test_correct_files_pass_and_the_config_still_loads():
    assert lock.config_mismatches() == []
    lock.verify_config()
    config = ga.frozen_config()
    assert config['episodes'] == 50000 and set(config['files']) == set(lock.EXPECTED_CONFIG)


def test_config_hash_is_unchanged_so_existing_cache_keys_stay_valid():
    """Enforcement adds a gate; it does not alter what the cache key is computed from."""
    config = ga.frozen_config()
    assert config['files'] == lock.EXPECTED_CONFIG


# ---- tampering --------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize('rel', [ga.C5_FREEZE, ga.FINAL_PLAN, ga.REWARD_PROFILE])
def test_any_tampered_config_file_is_blocked(tree, rel):
    add_comment(tree / rel)
    with pytest.raises(ga.AnalysisError) as caught:
        ga.frozen_config(tree)
    error = caught.value
    assert error.code == CODE and error.status == 409
    assert [m['file'] for m in error.details['mismatches']] == [rel]
    mismatch = error.details['mismatches'][0]
    assert mismatch['expected'] == lock.EXPECTED_CONFIG[rel] and mismatch['actual'] == sha(tree / rel)
    assert rel in error.message and mismatch['expected'] in error.message and mismatch['actual'] in error.message


def test_plan_and_freeze_changed_together_with_equal_values_are_still_blocked(tree):
    """The hole the audit reported: changing both consistently passed the old value comparison."""
    for rel in (ga.FINAL_PLAN, ga.C5_FREEZE):
        p = tree / rel
        p.write_text(p.read_text(encoding='utf-8').replace('episodes: 50000', 'episodes: 60000'), encoding='utf-8')
        assert b'60000' in p.read_bytes(), 'fixture must really change the episode count'
    with pytest.raises(ga.AnalysisError) as caught:
        ga.frozen_config(tree)
    assert caught.value.code == CODE
    assert {m['file'] for m in caught.value.details['mismatches']} == {ga.FINAL_PLAN, ga.C5_FREEZE}


def test_missing_config_file_is_blocked(tree):
    (tree / ga.REWARD_PROFILE).unlink()
    with pytest.raises(ga.AnalysisError) as caught:
        ga.frozen_config(tree)
    assert caught.value.code == CODE and caught.value.details['mismatches'][0]['actual'] is None


def test_mismatch_never_exposes_an_absolute_path(tree):
    add_comment(tree / ga.C5_FREEZE)
    with pytest.raises(ga.AnalysisError) as caught:
        ga.frozen_config(tree)
    text = json.dumps({'message': caught.value.message, **caught.value.details})
    assert str(tree) not in text and str(tree).replace('\\', '\\\\') not in text and str(CODE_ROOT) not in text


# ---- the gate sits before training and before the Q cache ---------------------------------------------------------------------------
def forbidden(*_a, **_k):
    raise AssertionError('must not be reached while the config hash is wrong')


def test_analysis_with_a_wrong_config_hash_reads_no_cache_and_trains_nothing(tree, tmp_path, monkeypatch):
    from rladpath.env import grounded_fixture_v2 as fx
    add_comment(tree / ga.C5_FREEZE)
    monkeypatch.setattr(qcache, 'load', forbidden)
    monkeypatch.setattr(qcache, 'save', forbidden)
    monkeypatch.setattr(gq, 'train', forbidden)
    request = {'entry': 'E', 'target': 'T', 'datasetSha256': 'ab' * 32, 'datasetId': 'FX'}
    with pytest.raises(ga.AnalysisError) as caught:
        ga.analyze(fx.graph(), fx.actions(), request, cache_dir=tmp_path / 'cache', root=tree)
    assert caught.value.code == CODE
    assert not (tmp_path / 'cache').exists()


def test_config_changed_after_the_first_check_still_blocks_cache_and_training(tree, tmp_path, monkeypatch):
    """train_or_load checks again, right before it would read the cache or start a long training."""
    monkeypatch.setattr(qcache, 'load', forbidden)
    monkeypatch.setattr(gq, 'train', forbidden)
    add_comment(tree / ga.FINAL_PLAN)
    with pytest.raises(ga.AnalysisError) as caught:
        ga.train_or_load(None, {'hp': {}, 'episodes': 1}, 'k' * 64, 7, tmp_path / 'cache', {}, lambda *a, **k: None, root=tree)
    assert caught.value.code == CODE


def test_config_changed_between_cache_miss_and_training_blocks_training(tree, tmp_path, monkeypatch):
    def miss_then_tamper(_cache_dir, _key, expected_provenance=None):
        add_comment(tree / ga.C5_FREEZE)
        return None
    monkeypatch.setattr(qcache, 'load', miss_then_tamper)
    monkeypatch.setattr(gq, 'train', forbidden)
    with pytest.raises(ga.AnalysisError) as caught:
        ga.train_or_load(None, {'hp': {}, 'episodes': 1}, 'k' * 64, 7, tmp_path / 'cache', {}, lambda *a, **k: None, root=tree)
    assert caught.value.code == CODE


def test_worker_records_the_mismatch_as_a_terminal_error(tree, tmp_path, monkeypatch):
    from rladpath.env import grounded_fixture_v2 as fx
    add_comment(tree / ga.C5_FREEZE)
    monkeypatch.setattr(ga, 'CODE_ROOT', tree)
    monkeypatch.setattr(ga, 'load_graph', lambda *_a: ({}, fx.graph(), fx.actions()))
    request = tmp_path / 'request.json'
    request.write_text(json.dumps({'analysisId': 'a' * 32, 'entry': 'E', 'target': 'T', 'datasetSha256': 'ab' * 32, 'configPath': 'x', 'root': 'x',
                                   'cacheDir': str(tmp_path / 'cache')}), encoding='utf-8')
    assert ga.main([str(request), str(tmp_path)]) == 2
    error = json.loads((tmp_path / 'error.json').read_text(encoding='utf-8'))
    assert error['code'] == CODE and error['status'] == 409 and error['mismatches'][0]['file'] == ga.C5_FREEZE


# ---- API --------------------------------------------------------------------------------------------------------------------------
def test_start_analysis_is_refused_before_any_worker_starts(client, tree, monkeypatch, tmp_path):
    add_comment(tree / ga.FINAL_PLAN)
    monkeypatch.setattr(gapi, 'CODE_ROOT', tree)
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path / 'runs')
    monkeypatch.setattr(gapi.subprocess, 'Popen', forbidden)
    r = client.post('/api/analysis/grounded-v2', json={'datasetId': 'does-not-matter', 'entry': 'E', 'target': 'T'})
    assert r.status_code == 409
    detail = r.json()['detail']
    assert detail['code'] == CODE and detail['mismatches'][0]['file'] == ga.FINAL_PLAN
    assert detail['mismatches'][0]['expected'] == lock.EXPECTED_CONFIG[ga.FINAL_PLAN]
    assert detail['mismatches'][0]['actual'] == sha(tree / ga.FINAL_PLAN)
    assert str(tree) not in r.text and not (tmp_path / 'runs').exists()


def test_failed_job_status_carries_the_mismatch_details(tmp_path, monkeypatch):
    monkeypatch.setattr(gapi, 'ANALYSES_DIR', tmp_path)
    monkeypatch.setattr(gapi, 'PROCS', {})
    aid = 'a' * 32
    d = tmp_path / aid
    d.mkdir()
    (d / 'request.json').write_text(json.dumps({'analysisId': aid}), encoding='utf-8')
    mismatch = {'file': ga.C5_FREEZE, 'expected': 'e' * 64, 'actual': 'f' * 64}
    (d / 'error.json').write_text(json.dumps({'code': CODE, 'message': 'm', 'status': 409, 'mismatches': [mismatch]}), encoding='utf-8')
    row = gapi.status(aid)
    assert row['status'] == 'failed' and row['error']['code'] == CODE and row['error']['mismatches'] == [mismatch]


def test_correct_evidence_is_served(client, evidence_tree, monkeypatch):
    use_evidence_tree(monkeypatch, evidence_tree)
    assert client.get('/api/research/rl-final-results').status_code == 200


def test_changed_evidence_file_returns_409_with_details(client, evidence_tree, monkeypatch):
    use_evidence_tree(monkeypatch, evidence_tree)
    add_comment(evidence_tree / MAIN_BENCHMARK)
    r = client.get('/api/research/rl-final-results')
    assert r.status_code == 409
    detail = r.json()['detail']
    assert detail['code'] == 'evidence_changed'
    assert detail['mismatches'][0]['file'] == MAIN_BENCHMARK and detail['mismatches'][0]['actual'] == sha(evidence_tree / MAIN_BENCHMARK)
    assert str(evidence_tree) not in r.text


def test_evidence_file_the_page_does_not_read_is_checked_too(client, evidence_tree, monkeypatch):
    """Every one of the 26 manifest files, including the frozen config."""
    use_evidence_tree(monkeypatch, evidence_tree)
    add_comment(evidence_tree / ga.C5_FREEZE)
    r = client.get('/api/research/rl-final-results')
    assert r.status_code == 409 and r.json()['detail']['mismatches'][0]['file'] == ga.C5_FREEZE


def test_evidence_and_manifest_changed_together_are_still_blocked(client, evidence_tree, monkeypatch):
    """A manifest rewritten to agree with a changed file must not pass: the manifest's own hash is pinned."""
    use_evidence_tree(monkeypatch, evidence_tree)
    add_comment(evidence_tree / MAIN_BENCHMARK)
    path = evidence_tree / EVIDENCE_MANIFEST_REL
    manifest = json.loads(path.read_text(encoding='utf-8'))
    for record in manifest['files']:
        if record['path'] == MAIN_BENCHMARK:
            record['sha256'] = sha(evidence_tree / MAIN_BENCHMARK)
    path.write_text(json.dumps(manifest), encoding='utf-8')
    r = client.get('/api/research/rl-final-results')
    assert r.status_code == 409
    assert r.json()['detail']['mismatches'][0]['file'] == EVIDENCE_MANIFEST_REL


def test_missing_evidence_file_returns_409_not_a_server_error(client, evidence_tree, monkeypatch):
    use_evidence_tree(monkeypatch, evidence_tree)
    (evidence_tree / MAIN_BENCHMARK).unlink()
    r = client.get('/api/research/rl-final-results')
    assert r.status_code == 409 and r.json()['detail']['mismatches'][0]['actual'] is None


def test_changed_figure_is_refused(client, evidence_tree, monkeypatch):
    use_evidence_tree(monkeypatch, evidence_tree)
    rel = next(r for r in lock.EXPECTED_FIGURES if r.endswith('.svg'))   # the test client decodes bodies as text
    name = Path(rel).name
    assert client.get(f'/api/research/rl-final-results/figures/{name}').status_code == 200
    add_comment(evidence_tree / rel)
    r = client.get(f'/api/research/rl-final-results/figures/{name}')
    assert r.status_code == 409 and r.json()['detail']['code'] == 'evidence_changed'


# ---- nothing rewrites a hash --------------------------------------------------------------------------------------------------------
def test_a_failed_check_writes_nothing(tree):
    lock_source = Path(lock.__file__)
    before = lock_source.read_bytes()
    add_comment(tree / ga.C5_FREEZE)
    listing = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in tree.rglob('*') if p.is_file()}
    with pytest.raises(ga.AnalysisError):
        ga.frozen_config(tree)
    assert lock_source.read_bytes() == before
    assert {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in tree.rglob('*') if p.is_file()} == listing


def test_the_lock_module_has_no_way_to_write():
    tree = ast.parse(Path(lock.__file__).read_text(encoding='utf-8'))
    calls = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, 'id', '') for n in ast.walk(tree) if isinstance(n, ast.Call)}
    assert not calls & {'write_text', 'write_bytes', 'open', 'replace', 'rename', 'unlink', 'dump', 'mkdir', 'touch'}
    assert 'read_bytes' in calls
