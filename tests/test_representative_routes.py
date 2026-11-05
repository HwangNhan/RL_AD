"""GD10.1/10.2: representative subsequence-minimal routes (`representative_routes_v1`).

The route enumerator of record lists every first-goal action SEQUENCE, so independent actions taken in every order multiply the work: k side steps cost
k! orderings although they all lead to the same state. Two orderings are merged here only when swapping the two adjacent actions provably changes
nothing that is observable: the successor state, the goal outcome, the cost/risk the transition reports, the dependencies each step consumes, and which
actions stay applicable. GD10.2 canonicalises as a stream and persists classes instead of raw member paths; it must still retain a longer route when
that route has no successful proper subsequence. Everything below runs on synthetic graphs; no dataset is involved.
"""
import json
import random

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import resumable_routes as rr
from rladpath.experiment_v2.fixtures_v22 import build_graph
from test_resumable_routes import TASK, finish, merge_graph
from test_resumable_search import env_for, layered


def side_steps(k, names=None):
    """Entry controls k nodes that each control the target: any one of them is a route, the others are orderable noise."""
    names = names or [f'S{i}' for i in range(k)]
    nodes = {'ENTRY': 'User', 'GOAL': 'User', **{n: 'User' for n in names}}
    edges = [('ENTRY', n, 'ACLCapability', 'GenericAll') for n in names] + [(n, 'GOAL', 'ACLCapability', 'GenericAll') for n in names]
    graph, actions = build_graph(nodes, edges)
    return graph, actions, 'ENTRY', 'GOAL'


def representative(tmp_path, graph, actions, entry, target, name='rep', horizon=8, **kw):
    return rr.ResumableRoutes(env_for(graph, actions, entry, target, horizon), tmp_path / name, task=TASK, **kw)


def frozen(graph, actions, entry, target, horizon=8):
    return gt.enumerate_minimal_paths(env_for(graph, actions, entry, target, horizon), {'max_states': 10 ** 6, 'max_seconds': 120.0, 'max_raw_paths': 10 ** 6})


# ------------------------------------------------------------------------------------- 1. independent orderings are merged
def test_independent_orderings_are_merged_and_the_routes_are_the_enumerators(tmp_path):
    graph, actions, entry, target = side_steps(4)
    expected = frozen(graph, actions, entry, target)
    assert expected['status'] == 'complete_reachable' and expected['raw_path_count'] > 100
    found = finish(representative(tmp_path, graph, actions, entry, target), states=10 ** 6)
    assert found['routes'] == expected['paths']
    assert found['reduced_path_count'] < expected['raw_path_count'] / 3, (found['reduced_path_count'], expected['raw_path_count'])
    assert found['counters']['expanded'] < expected['counters']['expanded']


@pytest.mark.parametrize('k', [3, 5])
def test_the_work_grows_with_the_classes_not_with_the_orderings(tmp_path, k):
    graph, actions, entry, target = side_steps(k)
    found = finish(representative(tmp_path, graph, actions, entry, target, name=f'k{k}'), states=10 ** 6)
    assert found['reduced_path_count'] <= (2 ** k) * (k + 1), found['reduced_path_count']


# ------------------------------------------------------------------------------------- 2/3. dependent orderings are never merged
def test_orderings_that_differ_in_the_dependencies_they_consume_are_not_merged(tmp_path, monkeypatch):
    graph, actions, entry, target = side_steps(3)
    plain = representative(tmp_path, graph, actions, entry, target, name='plain')
    action_ids = plain.sliced.get_available_actions(plain.env.initial_state())[:2]
    assert plain._commute(plain._frame((), plain.env.initial_state(), 0), *action_ids)
    original = gt._step_dependencies

    def order_sensitive(graph_, action, state):
        found = original(graph_, action, state)
        controlled = len(getattr(state, 'controlled_principals', state))
        return found + [gt.candidate_identity('observed_relation', f'seen{controlled}', action['target'], 'MemberOf')]
    monkeypatch.setattr(gt, '_step_dependencies', order_sensitive)
    sensitive = representative(tmp_path, graph, actions, entry, target, name='sensitive')
    assert not sensitive._commute(sensitive._frame((), sensitive.env.initial_state(), 0), *action_ids)


def test_orderings_that_differ_in_cost_or_risk_are_not_merged(tmp_path):
    graph, actions, entry, target = side_steps(3)
    engine = representative(tmp_path, graph, actions, entry, target, name='risky')
    calls = {'n': 0}

    def order_dependent(terminated, truncated, valid, dead_end, reached, action=None):
        calls['n'] += 1
        return float(calls['n'] % 7)                                  # the same action costs a different amount depending on when it is taken
    engine.sliced.compute_reward = order_dependent
    action_ids = engine.sliced.get_available_actions(engine.env.initial_state())[:2]
    assert not engine._commute(engine._frame((), engine.env.initial_state(), 0), *action_ids)


# ------------------------------------------------------------------------------------- 4. replay, and equality with the enumerator
def test_every_representative_replays_to_the_goal(tmp_path):
    graph, actions, entry, target = side_steps(4)
    found = finish(representative(tmp_path, graph, actions, entry, target), states=10 ** 6)
    env = env_for(graph, actions, entry, target)
    assert found['routes'] and all(gt._succeeds(env, r['actions']) for r in found['representative_routes'])


def test_the_classes_equal_the_enumerators_on_seeded_random_graphs(tmp_path):
    rng = random.Random(20261028)
    compared = 0
    for case in range(40):
        n = rng.randint(4, 8)
        nodes = {f'N{i}': rng.choice(['User', 'User', 'Group', 'Computer']) for i in range(n)}
        edges = [(f'N{a}', f'N{b}', rng.choice(['ACLCapability', 'MemberOf']), 'GenericAll') for a in range(n) for b in range(n) if a != b and rng.random() < 0.3]
        edges = [(s, t, r, w) if r == 'ACLCapability' else (s, t, r) for s, t, r, w in edges]
        graph, actions = build_graph(nodes, edges)
        horizon = rng.randint(2, 6)
        expected = frozen(graph, actions, 'N0', f'N{n - 1}', horizon)
        if expected['status'] not in ('complete_reachable', 'complete_unreachable'):
            continue
        found = finish(representative(tmp_path, graph, actions, 'N0', f'N{n - 1}', name=f'c{case}', horizon=horizon), states=rng.choice([3, 50]))
        assert found['status'] == expected['status'] and found['routes'] == expected['paths'], case
        assert found['reduced_path_count'] <= expected['raw_path_count'], case
        compared += 1
    assert compared >= 20


def test_the_result_does_not_depend_on_display_names(tmp_path):
    graph, actions, entry, target = side_steps(4)
    renamed = side_steps(4, names=['Zeta', 'Alpha', 'Mid', 'Beta'])
    a = finish(representative(tmp_path, graph, actions, entry, target, name='a'), states=10 ** 6)
    b = finish(representative(tmp_path, *renamed, name='b'), states=10 ** 6)
    assert (a['route_count'], a['reduced_path_count'], a['status']) == (b['route_count'], b['reduced_path_count'], b['status'])


# ------------------------------------------------------------------------------------- 5. the raw count stays null
def test_the_raw_count_is_null_and_never_filled_with_a_representative_number(tmp_path):
    graph, actions, entry, target = merge_graph()
    engine = representative(tmp_path, graph, actions, entry, target)
    partial = engine.run_slice(2, 60)
    assert partial['status'] == 'paused_for_next_slice'
    for key in ('raw_route_count', 'representative_route_count', 'representative_routes', 'route_count', 'routes'):
        assert partial[key] is None, key
    assert partial['raw_route_enumeration_complete'] is False and partial['route_coverage'] == 'partial'
    assert partial['equivalence_contract_version'] == 'representative_routes_v1'
    done = finish(engine, states=10 ** 6)
    assert done['raw_route_count'] is None and done['raw_route_enumeration_complete'] is False
    assert done['representative_route_count'] == done['route_count'] == len(done['routes']) and done['route_coverage'] == 'representative_complete'
    assert done['equivalence_contract_version'] == 'representative_routes_v1'


def test_the_raw_enumeration_mode_still_reports_a_true_raw_count(tmp_path):
    graph, actions, entry, target = merge_graph()
    expected = frozen(graph, actions, entry, target)
    done = finish(representative(tmp_path, graph, actions, entry, target, reduction='raw'), states=10 ** 6)
    assert done['raw_route_count'] == expected['raw_path_count'] and done['raw_route_enumeration_complete'] is True
    assert done['routes'] == expected['paths']


# ------------------------------------------------------------------------------------- 13. old artifacts
def test_a_checkpoint_written_by_the_raw_engine_is_still_readable_and_finishes_as_raw(tmp_path):
    graph, actions, entry, target = merge_graph()
    old = representative(tmp_path, graph, actions, entry, target, name='old', reduction='raw')
    assert old.head['engine_version'] == 'resumable-routes-v1'
    assert old.run_slice(3, 60)['status'] == 'paused_for_next_slice'
    reopened = representative(tmp_path, graph, actions, entry, target, name='old')               # a new process; no reduction argument
    assert reopened.resumed and reopened.head['engine_version'] == 'resumable-routes-v1'
    done = finish(reopened, states=10 ** 6)
    assert done['routes'] == frozen(graph, actions, entry, target)['paths'] and done['raw_route_enumeration_complete'] is True


def test_the_abandoned_shortest_only_v3_checkpoint_is_refused_not_silently_reinterpreted(tmp_path):
    graph, actions, entry, target = merge_graph()
    engine = representative(tmp_path, graph, actions, entry, target, name='v3')
    engine.run_slice(1, 60)
    head_path = tmp_path / 'v3' / 'head.json'
    head, _ = rr.rs.read_sealed(head_path)
    rr.rs.write_sealed(head_path, {**head, 'engine_version': rr.SHORTEST_ONLY_ENGINE_VERSION})
    with pytest.raises(rr.rs.SearchError) as error:
        representative(tmp_path, graph, actions, entry, target, name='v3')
    assert error.value.code == 'checkpoint_upgrade_required'


def test_resuming_a_representative_checkpoint_in_slices_gives_the_same_routes(tmp_path):
    graph, actions, entry, target = side_steps(4)
    whole = finish(representative(tmp_path, graph, actions, entry, target, name='whole'), states=10 ** 6)
    first = representative(tmp_path, graph, actions, entry, target, name='parts')
    assert first.run_slice(5, 60)['status'] == 'paused_for_next_slice'
    parts = finish(representative(tmp_path, graph, actions, entry, target, name='parts'), states=7)
    assert parts['routes'] == whole['routes'] and parts['reduced_path_count'] == whole['reduced_path_count']
