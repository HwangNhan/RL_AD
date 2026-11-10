"""Selector contract goal-a-v4-topology-selector-v2: Automatic recommendation ranked only by pre-training topology features and
bound to the resource gate (first ranked candidate that passes it). Synthetic data only; no name or SID is special-cased."""
import ast
import json
from pathlib import Path

from rladpath.api import grounded_v4_api as api
from rladpath.api import grounded_v4_recommender as rec
from rladpath.api import grounded_v4_resource_gate as rg
from goal_a_v4_demo_fixtures import D, E, T, U, V, _facts


def row(entry, *, routes=1, first=1, branch=0, bypass=0, shared=0, techniques=1, d=3, actions=4, priv=1, intermediate=False,
        states=10, lower=False, status='reachable', target=T, profile_status='reachable'):
    return {'entry': entry, 'entryName': entry.rsplit('-', 1)[-1], 'target': target, 'targetName': 'GOAL', 'status': status,
            'profile': {'status': profile_status, 'dStar': d, 'modeledActions': actions, 'routeCount': routes,
                        'distinctFirstActionCount': first, 'decisionPoints': branch, 'bypassRoutes': bypass,
                        'sharedActions': [{'id': str(i)} for i in range(shared)], 'actionTypes': [f't{i}' for i in range(techniques)],
                        'initialPrivilegeCount': priv, 'intermediateOf': ['X'] if intermediate else [],
                        'estimatedStateCount': states, 'estimatedActionCount': actions, 'countsAreLowerBounds': lower,
                        'selectorProfiles': ['FULL_PROFILE']}}


def ok_gate(r):
    return {'status': rg.OK, 'trainable': True, 'stage': 'full_profile_universe', 'observedStates': 10, 'observedActions': 4,
            'resourceGateContract': rg.RESOURCE_GATE_CONTRACT}


def gate_by(results):
    return lambda r: results.get(r['entry'], ok_gate(r))


def too_big(r):
    return {'status': rg.EXCEEDED, 'trainable': False, 'stage': 'full_profile_universe', 'observedStatesLowerBound': 99999,
            'observedActions': 900, 'resourceGateContract': rg.RESOURCE_GATE_CONTRACT}


def test_contract_and_branched_beats_single_route():
    out = rec.recommend([row('a-1', routes=1, d=5, actions=9), row('b-2', routes=2, first=2, branch=1, bypass=1, shared=1)], ok_gate)
    assert rec.SELECTOR_CONTRACT == 'goal-a-v4-topology-selector-v2' and out['selectorContract'] == rec.SELECTOR_CONTRACT
    assert out['status'] == 'RECOMMENDED' and out['recommendedTask']['entry'] == 'b-2'
    assert out['recommendedTask']['lexicographicRank'] == 1 and out['recommendedTask']['recommendationReasons']
    assert [a['entry'] for a in out['alternatives']] == ['a-1']


def test_low_privilege_start_beats_an_intermediate_start():
    same = dict(routes=2, first=2, branch=1, bypass=1, shared=1)
    out = rec.recommend([row('a-1', intermediate=True, priv=1, **same), row('b-2', intermediate=False, priv=3, **same)], ok_gate)
    assert out['recommendedTask']['entry'] == 'b-2'
    out = rec.recommend([row('a-1', priv=4, **same), row('b-2', priv=1, **same)], ok_gate)
    assert out['recommendedTask']['entry'] == 'b-2'


def test_a_too_large_top_candidate_is_rejected_and_the_next_one_is_chosen():
    rows = [row('a-1', routes=3, first=2, branch=2, bypass=2, shared=1), row('b-2', routes=2, first=2, branch=1, bypass=1, shared=1)]
    out = rec.recommend(rows, gate_by({'a-1': too_big(None)}))
    assert out['recommendedTask']['entry'] == 'b-2' and out['recommendedTask']['resourceStatus'] == rg.OK
    rejected = {r['entry']: r for r in out['rejected']}
    assert rejected['a-1']['resourceStatus'] == rg.EXCEEDED and 'resource' in rejected['a-1']['reason']


def test_a_lower_bound_candidate_is_never_auto_run_without_a_passing_gate():
    rows = [row('a-1', routes=3, first=2, branch=2, bypass=1, shared=1, lower=True)]
    unknown = lambda r: {'status': rg.UNKNOWN, 'trainable': False, 'stage': 'cancelled', 'resourceGateContract': rg.RESOURCE_GATE_CONTRACT}
    out = rec.recommend(rows, unknown)
    assert out['status'] == 'NO_RECOMMENDABLE_TASK' and out['recommendedTask'] is None
    assert out['rejected'][0]['resourceStatus'] == rg.UNKNOWN


def test_a_lower_bound_already_over_the_budget_is_rejected_without_running_the_gate():
    calls = []
    big = row('a-1', routes=3, first=2, branch=2, bypass=1, shared=1, lower=True, states=10**6)
    small = row('b-2')
    out = rec.recommend([big, small], lambda r: calls.append(r['entry']) or ok_gate(r))
    assert calls == ['b-2'] and out['recommendedTask']['entry'] == 'b-2'
    assert out['rejected'][0]['stage'] == 'topology_lower_bound'


def test_deterministic_tie_break_by_stable_task_identity_whatever_the_input_order():
    rows = [row(f'{D}-{n}') for n in (1300, 1100, 1200)]
    first = rec.recommend(rows, ok_gate)['recommendedTask']['entry']
    assert first == rec.recommend(list(reversed(rows)), ok_gate)['recommendedTask']['entry'] == f'{D}-1100'


def test_non_trainable_pairs_are_never_candidates():
    rows = [row('n-1', status='no_path_within_horizon'), row('g-2', status='goal_already_satisfied'),
            row('i-3', status='inconclusive'), row('z-4', actions=0, profile_status='reachable', d=0)]
    out = rec.recommend(rows, ok_gate)
    assert out['status'] == 'NO_RECOMMENDABLE_TASK' and out['recommendedTask'] is None and out['alternatives'] == []


def test_one_reachable_task_is_chosen_and_none_gives_no_recommendable_task():
    assert rec.recommend([row('a-1')], ok_gate)['recommendedTask']['entry'] == 'a-1'
    assert rec.recommend([], ok_gate)['status'] == 'NO_RECOMMENDABLE_TASK'


def test_post_training_fields_are_ignored():
    a, b = row('a-1', routes=2, first=2, branch=1, bypass=1, shared=1), row('b-2')
    poisoned = [{**b, 'metrics': {'q': {'return': 99}}, 'pGoal': 1.0, 'qReturn': 99, 'verifiedChokes': ['x']}, a]
    assert rec.recommend(poisoned, ok_gate)['recommendedTask']['entry'] == 'a-1'


def test_recommender_source_reads_no_post_training_metric_and_hard_codes_no_identity():
    source = Path(rec.__file__).read_text(encoding='utf8')
    tree = ast.parse(source)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    strings = ' '.join(n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    assert not names & {'q_table', 'solve', 'evaluate', 'train', 'metrics', 'q_sha256'}
    for word in ('pGoal', 'p_goal', 'qReturn', 'p_detected', 'choke_verification'):
        assert word not in strings
    for token in ('S-1-5-21', 'RLD1', 'RLD2', 'DUNG', 'ENTRY@'):
        assert token not in source


# ------------------------------------------------------------------ endpoint: survey -> profiles -> gate -> recommendation
def test_endpoint_recommends_the_branched_low_privilege_start_and_records_the_gate(tmp_path, monkeypatch):
    facts = _facts({E: 'User', U: 'User', V: 'User', T: 'Group'},
                   [(E, 'WriteDacl', U), (U, 'GenericAll', T), (E, 'WriteDacl', V), (V, 'GenericAll', T)])
    monkeypatch.setattr(api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(api, '_facts', lambda loaded: (facts, []))
    monkeypatch.setattr(api, 'facts_from_sharphound', lambda loaded: facts)
    monkeypatch.setattr(api, '_source_digest', lambda: 'b' * 64)
    value = api.task_profiles('a' * 64)
    r = value['recommendation']
    assert r['selectorContract'] == rec.SELECTOR_CONTRACT and r['resourceGateContract'] == rg.RESOURCE_GATE_CONTRACT
    assert r['status'] == 'RECOMMENDED' and r['recommendedTask']['entry'] == E          # U and V are mid-route starts
    assert r['recommendedTask']['resourceStatus'] == rg.OK and r['recommendedTask']['resourceEstimate']['observedStates'] > 0
    assert json.loads(json.dumps(r)) == r
