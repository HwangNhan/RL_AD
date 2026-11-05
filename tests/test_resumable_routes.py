"""GD9.1: route enumeration that continues across slices. The enumerator of record (`choke_point_ground_truth.enumerate_minimal_paths`, hash-locked and
not edited) is a one-shot recursive DFS followed by a canonicalisation pass; the resumable version keeps its explicit stack, its dead-state set, the raw
paths and the canonicalisation cursor on disk and must produce exactly the same routes."""
import json
import random

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import resumable_routes as rr
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2.fixtures_v22 import build_graph
from test_resumable_search import ACTION_MODEL, Crash, env_for, layered

TASK = {'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL}


def routes(tmp_path, graph, actions, entry, target, name='r', horizon=8, **kw):
    return rr.ResumableRoutes(env_for(graph, actions, entry, target, horizon), tmp_path / name, task=TASK, **kw)


def finish(engine, states=4, seconds=60):
    out = engine.run_slice(states, seconds)
    while out['status'] == 'paused_for_next_slice':
        out = engine.run_slice(states, seconds)
    return out


def merge_graph():
    """Two parallel routes that merge: A->B1->C->T and A->B2->C->T, plus a longer A->D->E->C."""
    nodes = {n: 'User' for n in ('A', 'B1', 'B2', 'C', 'D', 'E', 'T')}
    edges = [('A', 'B1', 'ACLCapability', 'GenericAll'), ('A', 'B2', 'ACLCapability', 'GenericAll'), ('B1', 'C', 'ACLCapability', 'GenericAll'),
             ('B2', 'C', 'ACLCapability', 'GenericAll'), ('C', 'T', 'ACLCapability', 'GenericAll'), ('A', 'D', 'ACLCapability', 'GenericWrite'),
             ('D', 'E', 'ACLCapability', 'GenericAll'), ('E', 'C', 'ACLCapability', 'GenericAll')]
    graph, actions = build_graph(nodes, edges)
    return graph, actions, 'A', 'T'


def test_the_result_equals_the_exact_enumerator_on_a_branching_fixture_whatever_the_slice_size(tmp_path):
    graph, actions, entry, target = merge_graph()
    expected = gt.enumerate_minimal_paths(env_for(graph, actions, entry, target), {'max_states': 10 ** 6, 'max_seconds': 60.0})
    assert expected['status'] == 'complete_reachable' and len(expected['paths']) >= 2
    for size in (1, 3, 10 ** 6):
        found = finish(routes(tmp_path, graph, actions, entry, target, name=f's{size}'), states=size)
        assert found['status'] == 'complete_reachable' and found['routes'] == expected['paths'], size
        assert found['routes_complete'] is True and found['route_count'] == len(expected['paths'])


def test_the_result_equals_the_exact_enumerator_on_seeded_random_graphs(tmp_path):
    rng = random.Random(7771)
    seen = set()
    for case in range(30):
        n = rng.randint(4, 8)
        nodes = {f'N{i}': rng.choice(['User', 'User', 'Group', 'Computer']) for i in range(n)}
        edges = [(f'N{a}', f'N{b}', rng.choice(['ACLCapability', 'MemberOf']), 'GenericAll') for a in range(n) for b in range(n) if a != b and rng.random() < 0.22]
        edges = [(s, t, r, w) if r == 'ACLCapability' else (s, t, r) for s, t, r, w in edges]
        graph, actions = build_graph(nodes, edges)
        env = env_for(graph, actions, 'N0', f'N{n - 1}', rng.randint(2, 6))
        expected = gt.enumerate_minimal_paths(env, {'max_states': 10 ** 6, 'max_seconds': 60.0})
        if expected['status'] not in ('complete_reachable', 'complete_unreachable'):
            continue
        found = finish(rr.ResumableRoutes(env, tmp_path / f'c{case}', task=TASK), states=rng.choice([4, 50]))
        assert found['status'] == expected['status'] and found['routes'] == expected['paths'], case
        seen.add(expected['status'])
    assert seen == {'complete_reachable', 'complete_unreachable'}


def test_slices_and_a_process_restart_expand_exactly_the_states_an_uninterrupted_run_expands_in_the_same_order(tmp_path):
    """The enumerator legitimately re-enters a state that led to a goal (it must list every route); what resuming must never add is a re-enumeration of
    the work of an earlier slice. So the full sequence of expansions across slices and a restart equals the uninterrupted sequence."""
    graph, actions, entry, target = merge_graph()
    whole = []
    finish(routes(tmp_path, graph, actions, entry, target, name='whole', on_expand=whole.append), states=10 ** 6)
    parts = []
    first = routes(tmp_path, graph, actions, entry, target, name='parts', on_expand=parts.append)
    assert first.run_slice(2, 60)['status'] == 'paused_for_next_slice'
    second = routes(tmp_path, graph, actions, entry, target, name='parts', on_expand=parts.append)       # a new process
    assert second.resumed and second.head['cumulative_states'] == 2
    finish(second, states=2)
    assert parts == whole and len(whole) > 4


def test_a_dead_state_closed_in_an_earlier_slice_is_never_entered_again(tmp_path):
    graph, actions, entry, target = layered(2, 3, connect_target=False)
    entered = []
    engine = routes(tmp_path, graph, actions, entry, target, horizon=graph.graph['short_horizon'], on_expand=entered.append)
    finish(engine, states=6)
    dead = set(engine.dead)
    assert dead, 'the fixture must contain states that lead nowhere'
    counts = {key: entered.count(key) for key in set(entered)}
    assert all(counts[key] == 1 for key in dead if key in counts), 'a state known to lead nowhere was expanded a second time'


def test_every_route_found_in_a_later_slice_replays_on_the_full_environment(tmp_path):
    graph, actions, entry, target = merge_graph()
    found = finish(routes(tmp_path, graph, actions, entry, target), states=2)
    env = env_for(graph, actions, entry, target)
    assert found['routes'] and all(gt._succeeds(env, r['actions']) for r in found['routes'])


def test_duplicates_are_dropped_stably_and_the_order_is_the_enumerators(tmp_path):
    graph, actions, entry, target = merge_graph()
    a = finish(routes(tmp_path, graph, actions, entry, target, name='a'), states=1)
    b = finish(routes(tmp_path, graph, actions, entry, target, name='b'), states=10 ** 6)
    assert [r['actions'] for r in a['routes']] == [r['actions'] for r in b['routes']]
    assert len({tuple(r['actions']) for r in a['routes']}) == len(a['routes'])


def test_a_route_count_is_a_total_only_when_the_enumeration_is_complete(tmp_path):
    graph, actions, entry, target = layered(3, 3)
    engine = routes(tmp_path, graph, actions, entry, target)
    partial = engine.run_slice(3, 60)
    assert partial['status'] == 'paused_for_next_slice'
    assert partial['route_count'] is None and partial['routes_complete'] is False and partial['routes'] is None
    assert partial['claims'] == {'reachable': None, 'routes_complete': False}
    assert partial['reduced_paths_so_far'] >= 0 and partial['raw_paths_so_far'] is None             # progress is visible, but it is not a total (and never a raw count)


def test_minimality_is_claimed_only_by_the_subsequence_check_and_a_witness_is_never_minimal(tmp_path):
    graph, actions, entry, target = merge_graph()
    found = finish(routes(tmp_path, graph, actions, entry, target))
    env = env_for(graph, actions, entry, target)
    assert found['minimality'] == {'proven': True, 'method': 'subsequence_check', 'scope': 'each returned route'}
    assert all(gt.is_subsequence_minimal(env, r['actions']) for r in found['routes'])
    witness = rs.ResumableSearch(env, tmp_path / 'w', task=TASK).run(10 ** 6, 60)['route']
    assert witness['minimality_proven'] is False


def test_a_crash_and_a_restart_keep_the_stack_the_dead_set_and_the_raw_paths(tmp_path):
    graph, actions, entry, target = merge_graph()
    dying = routes(tmp_path, graph, actions, entry, target, hooks={'after_head_replace': lambda: (_ for _ in ()).throw(Crash())})
    with pytest.raises(Crash):
        dying.run_slice(3, 60)
    survivor = routes(tmp_path, graph, actions, entry, target)
    assert survivor.resumed and survivor.head['cumulative_states'] == 3 and survivor.head['committed_slices'] == [1]
    expected = gt.enumerate_minimal_paths(env_for(graph, actions, entry, target), {'max_states': 10 ** 6, 'max_seconds': 60.0})
    assert finish(survivor)['routes'] == expected['paths']


def test_corruption_a_different_task_and_an_old_engine_are_refused(tmp_path):
    graph, actions, entry, target = merge_graph()
    routes(tmp_path, graph, actions, entry, target).run_slice(2, 60)
    head = tmp_path / 'r' / 'head.json'
    head.write_bytes(head.read_bytes()[:40])
    with pytest.raises(rs.SearchError) as raised:
        routes(tmp_path, graph, actions, entry, target)
    assert raised.value.code == 'checkpoint_corrupt'
    routes(tmp_path, graph, actions, entry, target, name='o').run_slice(2, 60)
    with pytest.raises(rs.SearchError) as other:
        routes(tmp_path, graph, actions, entry, 'E', name='o')
    assert other.value.code == 'fingerprint_mismatch'


def test_the_limits_of_a_slice_never_decide_a_route_count_and_resource_errors_conclude_nothing(tmp_path):
    graph, actions, entry, target = merge_graph()
    err = routes(tmp_path, graph, actions, entry, target, resources={'free_bytes': lambda: 1}).run_slice(5, 60)
    assert err['status'] == 'resource_error' and err['code'] == 'insufficient_disk' and err['route_count'] is None and err['routes_complete'] is False


def test_the_module_never_reads_a_learned_quantity():
    from pathlib import Path
    source = Path(rr.__file__).read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', 'pickle', 'eval(', 'exec('):
        assert word not in source, word
