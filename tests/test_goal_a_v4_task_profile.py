"""Task profile for Manual task selection (contract goal-a-v4-task-profile-v1): topology only, general rules, no SID or
name hard-coded, survey and analysis unchanged. Synthetic data only."""
import ast
import hashlib
import json
from pathlib import Path

import pytest

from rladpath.api import grounded_v4_api, grounded_v4_task_profile as tp
from goal_a_v4_demo_fixtures import D, E, T, U, V, _facts, branch, chain
from test_goal_a_v4_gpo import S, make_base


def branched3():
    """Two routes that gain different principals, both of length 3: E -WriteDacl-> U -GenericAll-> T, and the same via V."""
    return _facts({E: 'User', U: 'User', V: 'User', T: 'Group'},
                  [(E, 'WriteDacl', U), (U, 'GenericAll', T), (E, 'WriteDacl', V), (V, 'GenericAll', T)])


# ------------------------------------------------------------------ rules
def test_a_single_route_task_is_a_simple_demonstration():
    p = tp.task_profile(chain(3), E, T)
    assert p['status'] == 'reachable' and p['dStar'] == 3
    assert p['routeCount'] == 1 and p['decisionPoints'] == 0 and p['complexity'] == tp.SIMPLE
    assert p['purposes'] == [tp.DEMONSTRATION] and 'only one representative route' in p['reasons'][0]
    # two action variants of the last step gain the same principals: one representative route, counted honestly
    assert p['actionRouteCount'] == 2


def test_a_branched_task_with_d_star_3_is_recommended_for_policy_and_choke_analysis():
    p = tp.task_profile(branched3(), E, T)
    assert p['dStar'] == 3 and p['routeCount'] >= 2 and p['decisionPoints'] >= 1 and p['complexity'] == tp.BRANCHED
    assert p['purposes'] == [tp.POLICY, tp.CHOKE]
    assert any('d* = 3 ≥ 3' in r for r in p['reasons']) and any('representative routes' in r and 'not a verified choke' in r for r in p['reasons'])
    assert not any('converge on 0' in r for r in p['reasons'])
    assert p['bypassRoutes'] == p['routeCount'] - 1


def test_a_branched_task_shorter_than_3_is_choke_analysis_only():
    p = tp.task_profile(branch(), E, T)
    assert p['dStar'] == 2 and p['routeCount'] >= 2
    assert tp.POLICY not in p['purposes'] and tp.CHOKE in p['purposes']


@pytest.mark.parametrize('kw,expected', [
    (dict(d_star=3, route_count=1, decisions=0, shared=2, bypass=0, families=['ACL']), (tp.SIMPLE, [tp.DEMONSTRATION])),
    (dict(d_star=3, route_count=2, decisions=1, shared=1, bypass=1, families=['ACL']), (tp.BRANCHED, [tp.POLICY, tp.CHOKE])),
    (dict(d_star=2, route_count=2, decisions=1, shared=0, bypass=1, families=['ACL']), (tp.BRANCHED, [tp.CHOKE])),
    (dict(d_star=4, route_count=3, decisions=2, shared=0, bypass=2, families=['ACL', 'GPO']), (tp.MULTI, [tp.POLICY, tp.CHOKE])),
])
def test_classification_rules(kw, expected):
    complexity, purposes, reasons = tp.classify(**kw)
    assert (complexity, purposes) == expected and len(reasons) == len(purposes)


def test_non_trainable_pairs_get_no_route_profile():
    no_path = _facts({E: 'User', U: 'User', T: 'Group'}, [(E, 'GenericAll', U)])
    assert tp.task_profile(no_path, E, T)['status'] == 'no_path_within_horizon'


def test_profile_source_reads_no_q_dp_reward_probability_or_hard_coded_identity():
    source = Path(tp.__file__).read_text(encoding='utf8')
    tree = ast.parse(source)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {'outcome_distribution', 'outcome', 'solve', 'evaluate', 'train', 'reward', 'q_table', 'decision_key',
                        'manifest', 'probability'}
    for token in ('S-1-5-21', 'RLD1', 'RLD2', 'Demo1', 'Demo2', 'ENTRY@', '1178', '1184'):
        assert token not in source, token


# ------------------------------------------------------------------ endpoint
def _survey_env(tmp_path, monkeypatch, facts):
    monkeypatch.setattr(grounded_v4_api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(grounded_v4_api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(grounded_v4_api, 'facts_from_sharphound', lambda loaded: facts)
    monkeypatch.setattr(grounded_v4_api, '_facts', lambda loaded: (facts, []))
    monkeypatch.setattr(grounded_v4_api, '_source_digest', lambda: 'b' * 64)


def test_endpoint_profiles_every_reachable_pair_ranks_them_and_flags_mid_route_starts(tmp_path, monkeypatch):
    _survey_env(tmp_path, monkeypatch, branched3())
    survey = grounded_v4_api.task_survey('a' * 64)
    value = grounded_v4_api.task_profiles('a' * 64)
    reachable = [p for p in survey['pairs'] if p['status'] == 'reachable']
    assert value['usesQTableOrOutcomes'] is False and value['summary']['profiled'] == len(reachable) and value['summary']['complete']
    # selector v2 (goal-a-v4-topology-selector-v2) owns the recommendation; the survey (selector v1) itself is unchanged
    rt = value['recommendation']['recommendedTask']
    assert value['recommended']['entry'] == rt['entry'] and value['recommended']['profile'] == rt['selectorProfile']
    assert value['recommendation']['selectorContract'] == 'goal-a-v4-topology-selector-v2'
    rows = {(r['entry'], r['target']): r for r in value['profiles']}
    top = rows[(value['ranking'][0]['entry'], value['ranking'][0]['target'])]
    assert top['entry'] == E and tp.POLICY in top['purposes']
    # U is gained along E's route to T: U as a start sits in the middle of that route (measured, not named)
    assert rows[(U, T)]['intermediateOf'] == ['ENTRY@LAB'] and tp.DEMONSTRATION in rows[(U, T)]['purposes']
    assert rows[(E, T)]['intermediateOf'] == []
    # cached and identical on the second call; the survey file is untouched
    assert grounded_v4_api.task_profiles('a' * 64) == value
    assert grounded_v4_api.task_survey('a' * 64) == survey


def test_endpoint_marks_pairs_beyond_the_time_budget_as_not_profiled_and_does_not_cache(tmp_path, monkeypatch):
    _survey_env(tmp_path, monkeypatch, branched3())
    monkeypatch.setattr(grounded_v4_api, 'PROFILE_BUDGET_SECONDS', -1)
    value = grounded_v4_api.task_profiles('a' * 64)
    assert value['summary']['complete'] is False and all(r['status'] == 'not_profiled' for r in value['profiles'])
    assert not list((tmp_path / 'surveys').rglob('task-profiles/*.json'))


# ------------------------------------------------------------------ Automatic and Manual: same analysis request
def test_automatic_and_manual_selection_of_the_same_task_share_one_analysis_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(grounded_v4_api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(grounded_v4_api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(grounded_v4_api, 'facts_from_sharphound', lambda loaded: make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api, '_source_digest', lambda: 'b' * 64)
    monkeypatch.setattr(grounded_v4_api, '_WORKERS', {})
    spawned = []
    monkeypatch.setattr(grounded_v4_api, '_spawn_worker', lambda directory: spawned.append(directory.name))
    requests = []
    for mode in ('auto', 'manual'):
        res = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                     selectionMode=mode, selectionProfile='ACL_PROFILE',
                                                                     selectorVersion='goal-a-v4-topology-selector-v1'))
        requests.append(json.loads((tmp_path / 'jobs' / res['analysisId'] / 'request.json').read_text()))
        grounded_v4_api._WORKERS.clear()
        for d in (tmp_path / 'jobs').iterdir():   # let the second start through the busy guard (no worker runs here)
            grounded_v4_api._write_json(d / 'result.json', {'status': 'complete'})
            grounded_v4_api._write_json(d / 'result.sha256.json', {'sha256': grounded_v4_api._object_digest({'status': 'complete'})})
    analysis = ('dataset_id', 'entry', 'target', 'cache_key', 'config_sha256', 'source_sha256', 'manifest_seed', 'q_seed',
                'episodes', 'horizon', 'demo_contract_version', 'methods', 'selection_profile', 'selector_version')
    assert {k: requests[0][k] for k in analysis} == {k: requests[1][k] for k in analysis}
    assert (requests[0]['selection_mode'], requests[1]['selection_mode']) == ('auto', 'manual')   # provenance only
