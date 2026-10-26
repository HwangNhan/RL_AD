"""Amendment A1_reliability_v1: fail-closed verification, and the B2/B3 behaviour it allows."""
import copy
import hashlib
import shutil
from pathlib import Path
from time import perf_counter

import pytest
import yaml

from rladpath import amendments
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import auto_analysis, auto_task_selection as sel, v22
from rladpath.experiment_v2.fixtures_v22 import alert_switch

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'configs/amendments/A1_reliability_v1/amendment.yaml'
GT_PATH = 'src/rladpath/evaluation/choke_point_ground_truth.py'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def entry(path):
    return next(row for row in yaml.safe_load(MANIFEST.read_text(encoding='utf-8'))['files'] if row['path'] == path)


@pytest.fixture
def tree(tmp_path):
    """A private copy of the amendment and of one amended source, so tampering never touches the repository."""
    target = tmp_path / 'configs/amendments/A1_reliability_v1'
    shutil.copytree(MANIFEST.parent, target)
    (tmp_path / GT_PATH).parent.mkdir(parents=True)
    shutil.copy2(ROOT / GT_PATH, tmp_path / GT_PATH)
    return tmp_path


def test_the_manifest_is_intact_and_declares_no_scientific_change():
    manifest = yaml.safe_load(MANIFEST.read_text(encoding='utf-8'))
    assert manifest['manifest_sha256'] == amendments.manifest_hash(manifest)
    assert manifest['scientific_change'] is False
    for row in manifest['files']:
        assert sha(MANIFEST.parent / row['legacy_copy']) == row['old_sha256'], 'original bytes must be kept'
        # A later revision may have moved the file on; the current bytes only have to be accepted by SOME amendment.
        assert amendments.check(row['path'], row['old_sha256'], ROOT)[0] is not None


def test_the_amended_source_is_accepted_only_as_amendment_verified(tree):
    row = entry(GT_PATH)
    status, _ = amendments.check(GT_PATH, row['old_sha256'], tree)
    assert status == 'amendment_verified:A1_reliability_v1'


def test_any_other_change_to_the_source_fails_closed(tree):
    row = entry(GT_PATH)
    (tree / GT_PATH).write_text((tree / GT_PATH).read_text(encoding='utf-8') + '\n# drift\n', encoding='utf-8')
    status, reason = amendments.check(GT_PATH, row['old_sha256'], tree)
    assert status is None and 'no matching amendment' in reason


def test_a_tampered_manifest_fails_closed(tree):
    path = tree / 'configs/amendments/A1_reliability_v1/amendment.yaml'
    manifest = yaml.safe_load(path.read_text(encoding='utf-8'))
    manifest['scientific_change'] = True
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding='utf-8')
    status, reason = amendments.check(GT_PATH, entry(GT_PATH)['old_sha256'], tree)
    assert status is None and 'manifest hash broken' in reason


def test_an_altered_legacy_copy_fails_closed(tree):
    legacy = tree / 'configs/amendments/A1_reliability_v1' / entry(GT_PATH)['legacy_copy']
    legacy.write_text('altered', encoding='utf-8')
    status, reason = amendments.check(GT_PATH, entry(GT_PATH)['old_sha256'], tree)
    assert status is None and 'legacy copy' in reason


def test_the_legacy_bytes_still_verify_as_locked(tree):
    """The original source remains what the locked configs describe."""
    row = entry(GT_PATH)
    shutil.copy2(tree / 'configs/amendments/A1_reliability_v1' / row['legacy_copy'], tree / GT_PATH)
    assert amendments.check(GT_PATH, row['old_sha256'], tree) == ('locked_match', None)


# ------------------------------------------------------------------------------------------------ B2 deadline


def fixture_env():
    fx = alert_switch()
    return AttackPathEnv(fx['graph'], fx['actions'], fx['entry'], fx['target'], fx['horizon'], 'OBJECT_CONTROL',
                         action_model_version='a3-capabilities-v2')


def test_without_a_deadline_enumeration_and_labels_are_unchanged():
    env = fixture_env()
    assert gt.enumerate_minimal_paths(env) == gt.enumerate_minimal_paths(env, deadline=perf_counter() + 600)
    plain, bounded = gt.label_task(env), gt.label_task(env, deadline=perf_counter() + 600)
    assert [(r['identity']['key'], r['label'], r['counterfactual']) for r in plain['candidates']] == \
           [(r['identity']['key'], r['label'], r['counterfactual']) for r in bounded['candidates']]
    assert plain['ground_truth_status'] == bounded['ground_truth_status'] == 'complete'


def test_a_deadline_inside_canonicalisation_is_inconclusive_never_unreachable(monkeypatch):
    env = fixture_env()
    calls = {'n': 0}
    real = gt._succeeds

    def slow(env_, actions):
        calls['n'] += 1
        return real(env_, actions)
    monkeypatch.setattr(gt, '_succeeds', slow)
    result = gt.enumerate_minimal_paths(env, deadline=perf_counter() - 1)
    assert result['status'] == 'inconclusive_timeout' and result['paths'] == []


def test_a_deadline_inside_the_counterfactual_loop_makes_the_whole_label_inconclusive(monkeypatch):
    env = fixture_env()
    real = gt.enumerate_minimal_paths
    seen = {'n': 0}

    def first_then_late(env_, limits=None, use_slice=True, deadline=None):
        seen['n'] += 1
        if seen['n'] == 1:
            return real(env_, limits, use_slice=use_slice)
        return real(env_, limits, use_slice=use_slice, deadline=perf_counter() - 1)  # removal runs out of time
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', first_then_late)
    label = gt.label_task(env, deadline=perf_counter() + 600)
    assert label['ground_truth_status'] == 'inconclusive'
    unfinished = [r for r in label['candidates'] if r['label'] == 'inconclusive']
    assert unfinished
    for row in unfinished:
        assert 'success_path_reduction' not in row['counterfactual'] and row['counterfactual']['paths_after_removal'] is None


# ------------------------------------------------------------------------------------------------ B3 reuse


def gate_for(fx):
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    return cfg, table, p_max, auto_analysis.build_gate(cfg, table, p_max, fx['graph'], fx['actions'], 'fx')


def count_enumerations(monkeypatch):
    real, calls = gt.enumerate_minimal_paths, {'n': 0}

    def spy(*args, **kwargs):
        calls['n'] += 1
        return real(*args, **kwargs)
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', spy)
    return calls


def test_the_gate_does_not_enumerate_again_after_the_selector(monkeypatch):
    fx = alert_switch()
    _, _, _, gate = gate_for(fx)
    calls = count_enumerations(monkeypatch)
    candidate = {'entry': fx['entry'], 'target': fx['target'], 'goal_mode': 'OBJECT_CONTROL', 'horizon': fx['horizon']}
    row = sel.survey(fx['graph'], fx['actions'], candidate, budgets=sel.DEFAULT_BUDGETS, gate=gate)
    assert calls['n'] == 1, 'selector enumerates once; the gate must reuse it'
    assert row['_audit']['enumeration_reused'] is True


def test_reuse_and_recompute_give_the_same_gate_audit():
    fx = alert_switch()
    cfg, table, p_max, _ = gate_for(fx)
    task = {'entry': fx['entry'], 'target': fx['target'], 'horizon': fx['horizon'], 'goal_mode': 'OBJECT_CONTROL',
            'task_id': 't'}
    env = fixture_env()
    found = gt.enumerate_minimal_paths(env, {'max_states': 20000, 'max_seconds': 8.0}, use_slice=True)
    found['identity'] = {'graph_fingerprint': gt.graph_fingerprint(env.G),
                         'catalog_fingerprint': gt.catalog_fingerprint(env.actions_dict),
                         'entry': fx['entry'], 'target': fx['target'], 'horizon': fx['horizon'],
                         'goal_mode': 'OBJECT_CONTROL'}
    reused = v22.audit_task22(cfg, table, p_max, fx['graph'], fx['actions'], task, 'fx', enumeration=found)
    recomputed = v22.audit_task22(cfg, table, p_max, fx['graph'], fx['actions'], task, 'fx')
    assert reused.pop('enumeration_reused') is True and recomputed.pop('enumeration_reused') is False
    assert reused == recomputed


@pytest.mark.parametrize('field', ['graph_fingerprint', 'catalog_fingerprint', 'entry', 'target', 'horizon', 'goal_mode'])
def test_an_identity_mismatch_or_partial_enumeration_is_recomputed(monkeypatch, field):
    fx = alert_switch()
    cfg, table, p_max, _ = gate_for(fx)
    task = {'entry': fx['entry'], 'target': fx['target'], 'horizon': fx['horizon'], 'goal_mode': 'OBJECT_CONTROL'}
    env = fixture_env()
    found = gt.enumerate_minimal_paths(env, use_slice=True)
    found['identity'] = {'graph_fingerprint': gt.graph_fingerprint(env.G),
                         'catalog_fingerprint': gt.catalog_fingerprint(env.actions_dict),
                         'entry': fx['entry'], 'target': fx['target'], 'horizon': fx['horizon'],
                         'goal_mode': 'OBJECT_CONTROL'}
    wrong = copy.deepcopy(found)
    wrong['identity'][field] = 'other' if field != 'horizon' else 99
    assert v22.audit_task22(cfg, table, p_max, fx['graph'], fx['actions'], task, 'fx',
                            enumeration=wrong)['enumeration_reused'] is False
    partial = copy.deepcopy(found)
    partial['status'] = 'inconclusive_timeout'
    assert v22.audit_task22(cfg, table, p_max, fx['graph'], fx['actions'], task, 'fx',
                            enumeration=partial)['enumeration_reused'] is False


def test_an_expired_shared_deadline_leaves_the_gate_incomplete_not_ineligible():
    fx = alert_switch()
    cfg, table, p_max, _ = gate_for(fx)
    task = {'entry': fx['entry'], 'target': fx['target'], 'horizon': fx['horizon'], 'goal_mode': 'OBJECT_CONTROL'}
    row = v22.audit_task22(cfg, table, p_max, fx['graph'], fx['actions'], task, 'fx', deadline=perf_counter() - 1)
    assert row['eligible_primary'] is False and row['eligible_secondary'] is False
    assert row['enumeration_status'] == 'inconclusive_timeout' or str(row['rejection_reason']).startswith('deadline_reached')
