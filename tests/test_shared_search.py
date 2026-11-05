"""GD9.1: one traversal per entry instead of one per (entry, target). For the OBJECT_CONTROL goal the transition model does not depend on the target (the target
only decides when the search may stop), so a single layer-by-layer traversal from the entry, watching every target of the group, answers all of them. The
sharing is accepted only because it is compared, pair by pair, with the independent exact search on small, cyclic, branching and random graphs."""
import json
import random

import pytest

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2 import shared_search as sh
from rladpath.experiment_v2.fixtures_v22 import build_graph
from test_resumable_search import ACTION_MODEL, env_for, layered

TASK = {'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL}


def pair(index, entry, target, horizon=6, goal='OBJECT_CONTROL'):
    return {'digest': f'{index:04d}', 'entry': entry, 'target': target, 'goal_mode': goal, 'horizon': horizon}


def independent(tmp_path, graph, actions, p, name):
    env = AttackPathEnv(graph, actions, p['entry'], p['target'], p['horizon'], p['goal_mode'], action_model_version=ACTION_MODEL)
    return rs.ResumableSearch(env, tmp_path / name, task=TASK).run(10 ** 6, 60)


def shared(tmp_path, graph, actions, pairs, name='sh', states=10 ** 6):
    return sh.analyse_pairs(graph, actions, pairs, tmp_path / name, task=TASK, max_states=states, max_seconds=60)


def random_case(rng, n):
    nodes = {f'N{i}': rng.choice(['User', 'User', 'Group', 'Computer']) for i in range(n)}
    edges = [(f'N{a}', f'N{b}', rng.choice(['ACLCapability', 'MemberOf']), 'GenericAll') for a in range(n) for b in range(n) if a != b and rng.random() < 0.2]
    edges = [(s, t, r, w) if r == 'ACLCapability' else (s, t, r) for s, t, r, w in edges]
    return build_graph(nodes, edges)


def test_shared_and_independent_exact_search_agree_pair_by_pair_on_seeded_random_graphs(tmp_path):
    rng = random.Random(910011)
    reachable = unreachable = 0
    for case in range(25):
        n = rng.randint(5, 9)
        graph, actions = random_case(rng, n)
        pairs = [pair(i, 'N0', f'N{t}', rng.randint(2, 6)) for i, t in enumerate(range(1, n))]
        verdicts = shared(tmp_path, graph, actions, pairs, name=f's{case}', states=rng.choice([3, 10 ** 6]))
        for p in pairs:
            exact = independent(tmp_path, graph, actions, p, f'i{case}_{p["digest"]}')['status']
            want = 'reachable' if exact == 'complete_reachable' else 'unreachable'
            assert verdicts[p['digest']]['verdict'] == want, (case, p, verdicts[p['digest']], exact)
            reachable += want == 'reachable'
            unreachable += want == 'unreachable'
    assert reachable and unreachable


def test_many_targets_reachable_through_one_traversal(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    pairs = [pair(i, entry, t) for i, t in enumerate(['L1_0', 'L1_1', 'L2_2', 'T'])]
    out = shared(tmp_path, graph, actions, pairs)
    assert all(out[p['digest']]['verdict'] == 'reachable' for p in pairs)
    assert out[pairs[0]['digest']]['depth'] == 1 and out[pairs[3]['digest']]['depth'] == 3
    assert {v['traversal'] for v in out.values()} == {out[pairs[0]['digest']]['traversal']}          # one shared traversal


def test_many_targets_unreachable_are_proven_only_by_an_exhausted_frontier_or_a_covered_horizon(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    pairs = [pair(0, 'L1_0', 'L0_0'), pair(1, 'L2_0', 'L0_1'), pair(2, entry, 'T', 2)]
    out = shared(tmp_path, graph, actions, pairs)
    assert [out[p['digest']]['verdict'] for p in pairs] == ['unreachable'] * 3
    assert all(out[p['digest']]['reason'] == 'shared_entry_traversal_exhausted_within_horizon' for p in pairs)
    for p in pairs:
        assert independent(tmp_path, graph, actions, p, f'u{p["digest"]}')['status'] == 'complete_unreachable'


def test_a_graph_with_cycles_terminates_and_agrees(tmp_path):
    nodes = {n: 'User' for n in 'ABCDT'}
    edges = [(a, b, 'ACLCapability', 'GenericAll') for a, b in (('A', 'B'), ('B', 'C'), ('C', 'A'), ('B', 'A'), ('C', 'B'), ('C', 'D'), ('D', 'T'))]
    graph, actions = build_graph(nodes, edges)
    pairs = [pair(0, 'A', 'T', 6), pair(1, 'A', 'T', 3), pair(2, 'A', 'D', 3), pair(3, 'A', 'B', 1)]
    out = shared(tmp_path, graph, actions, pairs)
    assert [out[p['digest']]['verdict'] for p in pairs] == ['reachable', 'unreachable', 'reachable', 'reachable']
    for p in pairs:
        want = 'reachable' if independent(tmp_path, graph, actions, p, f'c{p["digest"]}')['status'] == 'complete_reachable' else 'unreachable'
        assert out[p['digest']]['verdict'] == want


def test_different_horizons_share_one_traversal_and_each_pair_keeps_its_own_horizon(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    pairs = [pair(0, entry, 'T', 2), pair(1, entry, 'T', 3), pair(2, entry, 'T', 9)]
    out = shared(tmp_path, graph, actions, pairs)
    assert [out[p['digest']]['verdict'] for p in pairs] == ['unreachable', 'reachable', 'reachable']


def test_a_goal_mode_whose_predicate_or_transitions_depend_on_the_target_is_never_shared(tmp_path):
    graph, actions, entry, _ = layered(2, 2)
    pairs = [pair(0, entry, 'T', 6, 'OBJECT_CONTROL'), pair(1, entry, 'T', 6, 'TGS_ACQUIRED'), pair(2, entry, 'T', 6, 'PRIVILEGE_REACHED')]
    groups, excluded = sh.group_pairs(pairs)
    assert [p['digest'] for p in groups[entry]] == ['0000']
    assert {p['digest']: reason for p, reason in excluded} == {'0001': 'goal_mode_not_shareable', '0002': 'goal_mode_not_shareable'}
    out = shared(tmp_path, graph, actions, pairs)
    assert out['0001']['verdict'] is None and out['0001']['reason'] == 'goal_mode_not_shareable' and out['0001']['shared'] is False
    assert out['0000']['shared'] is True


def test_every_pair_keeps_a_record_with_a_reason_code_and_nothing_is_dropped(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    pairs = [pair(i, entry if i % 2 == 0 else 'L1_0', t, 4) for i, t in enumerate(['L1_1', 'T', 'L2_0', 'L0_2', 'L2_1', 'L1_2'])] + [pair(9, entry, 'T', 4, 'TGS_ACQUIRED')]
    out = shared(tmp_path, graph, actions, pairs)
    assert set(out) == {p['digest'] for p in pairs}
    assert all(v['reason'] and v['reason'] == v['reason'].lower() and ' ' not in v['reason'] for v in out.values())


def test_display_names_never_change_the_grouping_or_the_verdicts(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    pairs = [pair(i, entry, t) for i, t in enumerate(['L1_0', 'T', 'L2_1'])]
    before = shared(tmp_path, graph, actions, pairs, name='a')
    for node in graph.nodes:
        graph.nodes[node]['name'] = 'DOMAIN ADMINS@TIER0' if node == 'T' else 'administrator'
    after = shared(tmp_path, graph, actions, pairs, name='b')
    assert {k: (v['verdict'], v['reason'], v['depth']) for k, v in before.items()} == {k: (v['verdict'], v['reason'], v['depth']) for k, v in after.items()}


def test_sharing_pays_off_when_the_independent_searches_overlap_and_the_numbers_are_measured_not_assumed(tmp_path):
    """Five deep targets, none reachable within the horizon: every independent search must exhaust (almost) the same region, the shared one does it once.
    (When targets are shallow and each independent search stops after a few states, sharing is NOT cheaper -- the benchmark reports that case too.)"""
    graph, actions, entry, _ = layered(5, 3)
    pairs = [pair(i, entry, t, 3) for i, t in enumerate(['L4_0', 'L4_1', 'L4_2', 'L3_0', 'T'])]
    pairs[3] = pair(3, entry, 'T', 3)
    out = sh.analyse_pairs(graph, actions, pairs, tmp_path / 'sh', task=TASK, max_states=10 ** 6, max_seconds=60)
    shared_states = next(iter(out.values()))['traversal_states']
    independent_states = sum(independent(tmp_path, graph, actions, p, f'i{p["digest"]}')['cumulative_states'] for p in pairs)
    assert all(v['verdict'] == 'unreachable' for v in out.values())
    assert shared_states < independent_states, (shared_states, independent_states)
    assert next(iter(out.values()))['traversals_avoided'] == len(pairs) - 1


def test_a_group_stops_as_soon_as_every_pair_is_settled(tmp_path):
    graph, actions, entry, _ = layered(4, 3)
    pairs = [pair(0, entry, 'L1_0', 6), pair(1, entry, 'L1_1', 6)]
    search = sh.SharedEntrySearch(graph, actions, entry, pairs, tmp_path / 'e', task=TASK)
    while not search.finished():
        search.run_slice(2, 60)
    assert not search.engine.head['terminal'] and all(v['verdict'] == 'reachable' for v in search.verdicts().values())


def test_a_target_found_early_is_final_before_the_traversal_ends_and_an_unfinished_one_stays_unknown(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    pairs = [pair(0, entry, 'L1_0', 6), pair(1, entry, 'T', 6)]
    search = sh.SharedEntrySearch(graph, actions, entry, pairs, tmp_path / 'sh', task=TASK)
    search.run_slice(2, 60)
    partial = search.verdicts()
    assert partial['0000']['verdict'] == 'reachable' and partial['0001']['verdict'] is None and partial['0001']['reason'] == 'shared_traversal_not_finished'
    while not search.finished():
        search.run_slice(5, 60)
    assert search.verdicts()['0001']['verdict'] == 'reachable'


def test_a_restart_continues_the_shared_traversal_and_gives_the_same_verdicts(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    pairs = [pair(i, entry, t, 6) for i, t in enumerate(['L1_0', 'L2_2', 'T', 'L0_1'])]
    whole = shared(tmp_path, graph, actions, pairs, name='whole')
    first = sh.SharedEntrySearch(graph, actions, entry, pairs, tmp_path / 'parts', task=TASK)
    first.run_slice(3, 60)
    second = sh.SharedEntrySearch(graph, actions, entry, pairs, tmp_path / 'parts', task=TASK)
    assert second.engine.resumed and second.engine.head['cumulative_states'] == 3
    while not second.finished():
        second.run_slice(4, 60)
    assert {k: v['verdict'] for k, v in second.verdicts().items()} == {k: v['verdict'] for k, v in whole.items()}


def test_a_checkpoint_of_another_target_set_is_refused(tmp_path):
    graph, actions, entry, _ = layered(3, 3)
    sh.SharedEntrySearch(graph, actions, entry, [pair(0, entry, 'T')], tmp_path / 'x', task=TASK).run_slice(2, 60)
    with pytest.raises(rs.SearchError) as raised:
        sh.SharedEntrySearch(graph, actions, entry, [pair(0, entry, 'L1_0')], tmp_path / 'x', task=TASK)
    assert raised.value.code == 'fingerprint_mismatch'


def test_the_module_never_reads_a_learned_quantity_or_a_name():
    from pathlib import Path
    source = Path(sh.__file__).read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', "get('name')", 'startswith(', 'pickle', 'eval(', 'exec('):
        assert word not in source, word
