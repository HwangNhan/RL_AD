"""choke_semantics_alignment_v1: occupancy, policy P(goal), reachability and removal impact are different quantities.

Probabilities here are small hand-set fixtures. No research data is read and no Q-table is trained.
"""
from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path
from time import perf_counter

import networkx as nx
import pytest

from rladpath.api import grounded_v2_api as gapi
from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.experiment_v2 import choke_ranking_v1 as cr
from rladpath.experiment_v2 import choke_semantics_v1 as cs
from rladpath.experiment_v2 import grounded_analysis_v1 as ga
from rladpath.experiment_v2 import unified_v22 as uv


def edge(i, s, t, capability='GenericAll'):
    return {'id': i, 'type': 'CONTROL_OBJECT', 'capability': capability, 'source': s, 'target': t}


def world(edges, entry='N0', target='G', horizon=4, risk=(0.05, 0.05), table=None):
    actions = {e['id']: e for e in edges}
    graph = nx.MultiDiGraph()
    for e in edges:
        for node in (e['source'], e['target']):
            graph.add_node(node, type='User', name=node)
        graph.add_edge(e['source'], e['target'], relation=e['capability'])
    graph.add_node(entry, type='User', name=entry)
    graph.add_node(target, type='User', name=target)
    manifest = gt2.explicit_manifest(actions, {a: (table or {}).get(a, risk) for a in actions}, scope={'fixture': 'choke_semantics'})
    return gt2.GroundedEnv(graph, actions, entry, target, horizon, manifest), graph, actions, manifest


def chain(length, horizon, risk=(0.05, 0.05)):
    nodes = [f'N{i}' for i in range(length)] + ['G']
    return world([edge(f'a{i}', nodes[i], nodes[i + 1]) for i in range(length)], horizon=horizon, risk=risk)


def first_legal(env):
    return lambda state: (env.legal_actions(state) or [None])[0]


# 1 ------------------------------------------------------------------------------------------------------------------------------
def test_last_edge_of_a_chain_is_required_while_occupancy_ranks_it_out_of_the_top_3():
    env, graph, actions, manifest = chain(4, 4)
    required = cs.required_edges(env)
    assert required['status'] == 'complete' and set(required['required']) == {'a0', 'a1', 'a2', 'a3'}
    occupancy = cr.policy_occupancy(env, first_legal(env))
    assert occupancy['a0'] > occupancy['a1'] > occupancy['a2'] > occupancy['a3'] > 0
    top3, padded = cr.rank_edges(occupancy, sorted(actions), 3, lambda a: env.get_action_params(a).edge_key)
    assert top3 == ['a0', 'a1', 'a2'] and padded == 0
    assert cs.goal_reachability(env, ['a3'])['status'] == cs.UNREACHABLE
    assert cs.goal_reachability(env, top3)['status'] == cs.UNREACHABLE    # here too, because all four are required


def test_a_top_3_can_leave_a_route_while_the_excluded_edge_is_the_required_one():
    """The shape of the ALICE task: top-3 removal keeps a route, removing the final edge does not."""
    env, _, _, _ = world([edge('s', 'N0', 'X'), edge('x', 'N0', 'M'), edge('y', 'X', 'M'), edge('z', 'M', 'L'), edge('w', 'L', 'G')], horizon=4)
    assert cs.goal_reachability(env, ['s', 'x'])['status'] == cs.UNREACHABLE
    assert cs.goal_reachability(env, ['s', 'y'])['status'] == cs.REACHABLE
    assert cs.goal_reachability(env, ['w'])['status'] == cs.UNREACHABLE


# 2 ------------------------------------------------------------------------------------------------------------------------------
def test_removing_one_of_two_routes_is_not_unreachable():
    env, _, _, _ = world([edge('a', 'N0', 'A'), edge('b', 'A', 'G'), edge('c', 'N0', 'C'), edge('d', 'C', 'G')], horizon=2)
    after = cs.goal_reachability(env, ['a'])
    assert after['status'] == cs.REACHABLE and after['witness_actions'] == ['c', 'd'] and after['removed_action_ids'] == ['a']
    assert after['horizon'] == 2 and after['semantics_version'] == cs.SEMANTICS_VERSION
    assert cs.required_edges(env)['required'] == []
    assert cs.goal_reachability(env, ['a', 'c'])['status'] == cs.UNREACHABLE


# 3 ------------------------------------------------------------------------------------------------------------------------------
def counterexample():
    nodes = [f'N{i}' for i in range(8)] + ['G']
    risky = [edge(f'r{i}', nodes[i], nodes[i + 1]) for i in range(8)]
    safe = [edge(f's{i}', 'N0', f'D{i}') for i in range(8)]   # no risk: spending one step on these makes the 8-step route impossible
    table = {**{f'r{i}': (0.2, 0.2) for i in range(8)}, **{f's{i}': (0.0, 0.0) for i in range(8)}}
    return world([*risky, *safe], horizon=8, table=table)


def test_dp_can_have_zero_goal_probability_while_a_route_exists():
    env, _, _, _ = counterexample()
    dp = ev.solve(env)
    assert dp['choose'](env.initial_state()).startswith('s')
    assert ev.evaluate(env, dp['choose'])['p_goal'] == 0.0
    reach = cs.goal_reachability(env)
    assert reach['status'] == cs.REACHABLE and len(reach['witness_actions']) == 8


# 4 ------------------------------------------------------------------------------------------------------------------------------
def test_a_route_longer_than_h_is_unreachable_only_within_h():
    env, graph, actions, manifest = chain(5, 4)
    within = cs.goal_reachability(env)
    assert within['status'] == cs.UNREACHABLE and within['horizon'] == 4
    longer = cs.with_horizon(env, graph, actions, manifest, 5)
    assert cs.goal_reachability(longer)['status'] == cs.REACHABLE and env.max_steps == 4
    rows = cs.removal_semantics(env, graph, actions, manifest, [], (5,))
    assert [(r['horizon'], r['structural']['status']) for r in rows] == [(4, cs.UNREACHABLE), (5, cs.REACHABLE)]


# 5 ------------------------------------------------------------------------------------------------------------------------------
def test_a_start_that_is_already_the_goal_takes_no_action():
    env, _, _, _ = world([edge('a', 'G', 'X')], entry='G', target='G', horizon=2)
    result = cs.goal_reachability(env)
    assert result['status'] == cs.REACHABLE and result['witness_actions'] == [] and result['already_goal'] is True and result['explored_state_count'] == 0


# 6 ------------------------------------------------------------------------------------------------------------------------------
def test_zero_success_probability_separates_structure_from_positive_probability():
    env, _, _, _ = chain(2, 2)
    # The registered manifest never allows ps = 0 (ps is at least 0.6), so the edge is forced here to exercise the branch.
    env._params['a1'] = env._params['a1']._replace(success_probability=0.0, failure_probability=1.0, detection_probability=0.0)
    assert cs.goal_reachability(env)['status'] == cs.REACHABLE
    positive = cs.goal_reachability(env, positive_probability=True)
    assert positive['status'] == cs.UNREACHABLE and positive['requires_positive_success_probability'] is True


# 7 ------------------------------------------------------------------------------------------------------------------------------
def test_parallel_edges_with_the_same_endpoints_are_removed_one_by_one():
    env, _, actions, _ = world([edge('p1', 'N0', 'G', 'GenericAll'), edge('p2', 'N0', 'G', 'WriteDacl')], horizon=1)
    assert cs.goal_reachability(env, ['p1'])['status'] == cs.REACHABLE
    assert cs.goal_reachability(env, ['p1', 'p2'])['status'] == cs.UNREACHABLE
    assert env.get_action_params('p1').edge_key != env.get_action_params('p2').edge_key
    identity = {'kind': 'transition_dependency', 'source': 'N0', 'target': 'G', 'capability': 'GenericAll', 'key': 'k'}
    groups = uv.removal_groups([{'identity': identity, 'label': 'hard_terminal_transition'}], actions)
    assert groups == [{'key': 'k', 'action_ids': ['p1']}]
    assert uv.removal_groups([{'identity': identity, 'label': 'not_choke_point'}], actions) == []


# 8 ------------------------------------------------------------------------------------------------------------------------------
def test_limits_are_inconclusive_and_never_unreachable():
    env, _, _, _ = chain(3, 3)
    late = cs.goal_reachability(env, deadline=perf_counter() - 1)
    assert late['status'] == cs.INCONCLUSIVE and late['reason'] == 'time_limit' and late['witness_actions'] is None
    small = cs.goal_reachability(env, max_states=1)
    assert small['status'] == cs.INCONCLUSIVE and small['reason'] == 'state_limit'


def test_required_edges_with_a_limit_do_not_claim_anything():
    env, _, _, _ = chain(3, 3)
    result = cs.required_edges(env, deadline=perf_counter() - 1)
    assert result['status'] == cs.INCONCLUSIVE and result['required'] == []


# 9 and 10 -----------------------------------------------------------------------------------------------------------------------
def legacy_result():
    task = {'entry': 'E', 'target': 'T', 'goal_mode': 'OBJECT_CONTROL', 'entryName': 'E', 'targetName': 'T', 'dStar': 1, 'horizon': 2}
    edge_view = {'actionId': 'a1', 'type': 'CONTROL_OBJECT', 'sourceName': 'E', 'targetName': 'T', 'padding': False}
    old = {'top3': [edge_view], 'padded': 0, 'delta_V': 1.0, 'delta_P_goal': 1.0, 'alternative_edge_coverage': 1.0, 'goal_unreachable_after': True}
    methods = {m: {'label': m, 'route': {'steps': [edge_view]}, 'cache': {'status': 'hit'}} for m in gapi.METHOD_KEYS}
    return {'methods': methods, 'comparison': {'rows': [], 'strengths': [], 'limitations': []},
            'choke_points': {'k': 3, 'status': 'complete', 'note': 'n', 'methods': {m: dict(old) for m in gapi.METHOD_KEYS}},
            'metadata': {'task': task, 'datasetId': 'D', 'datasetSha256': 'x', 'manifest': {'seed': 1}, 'seed': 1, 'seedSource': 'derived', 'config': {'sha256': 'c', 'episodes': 1}}}


def test_an_old_result_is_not_upgraded_from_goal_probability():
    result = legacy_result()
    markdown = gapi.export_md({'result': result})
    table = gapi.export_csv(result)
    assert 'Chưa kiểm chứng theo định nghĩa mới' in markdown and 'unreachable' not in markdown
    assert 'NOT_VERIFIED_NEW_DEFINITION' in table
    assert 'Nút thắt quan trọng nhất' not in markdown


@pytest.fixture(scope='module')
def analysed(tmp_path_factory):
    # No training in this file: an empty Q-table makes q_chooser pick the smallest legal action, enough to test the labels.
    patch = pytest.MonkeyPatch()
    patch.setattr(ga, 'train_or_load', lambda *args, **kwargs: ({}, {'key': 'k', 'status': 'stubbed_no_training', 'corrupt_reason': None}))
    env, graph, actions, _ = chain(4, 4)
    request = {'entry': 'N0', 'target': 'G', 'goalMode': 'OBJECT_CONTROL', 'datasetId': 'fixture', 'datasetSha256': 'f' * 64, 'evidenceHorizon': 8,
               'verifyRemovals': [{'key': 'last', 'action_ids': ['a3']}, {'key': 'first', 'action_ids': ['a0']}]}
    try:
        yield ga.analyze(graph, actions, request, cache_dir=tmp_path_factory.mktemp('q_cache'))
    finally:
        patch.undo()


def test_analysis_states_each_quantity_with_its_horizon(analysed):
    choke = analysed['choke_points']
    assert choke['semantics_version'] == cs.SEMANTICS_VERSION and choke['occupancy_unit'] == cs.OCCUPANCY_UNIT and choke['occupancy_horizon'] == 5
    for method in gapi.METHOD_KEYS:
        row = choke['methods'][method]
        assert [r['horizon'] for r in row['goal_reachability_after_removal']] == [5, 8]
        assert all(isinstance(edge_row.get('occupancy'), float) for edge_row in row['top3'])
        assert row['dp_policy_goal_probability_zero'] == row['goal_unreachable_after']
    assert [r['horizon'] for r in choke['required_edges']] == [5, 8]
    assert {c['key'] for c in choke['removal_checks']} == {'last', 'first'}
    assert all(r['structural']['status'] == cs.UNREACHABLE for c in choke['removal_checks'] for r in c['semantics'])
    assert 'goal_unreachable_after' in choke['deprecated_fields']
    json.dumps(analysed)


def test_exports_carry_the_same_numbers_labels_and_horizon_as_the_api(analysed):
    markdown = gapi.export_md({'result': analysed})
    table = gapi.export_csv(analysed)
    choke = analysed['choke_points']
    assert 'Cạnh được chính sách sử dụng nhiều nhất (horizon 5)' in markdown and 'Tác động khi loại bỏ cạnh' in markdown
    assert 'trong 5 bước: unreachable' in markdown and 'trong 8 bước: unreachable' in markdown
    assert 'Cạnh bắt buộc để tới mục tiêu trong phạm vi 5 bước của mô hình này' in markdown
    for method in gapi.METHOD_KEYS:
        for row in choke['methods'][method]['top3']:
            assert gapi._fmt(row['occupancy']) in markdown and gapi._fmt(row['occupancy']) in table
    assert 'Choke point top-3' not in markdown and 'policy_usage_top1' in table and 'removal_impact' in table


# 11 -----------------------------------------------------------------------------------------------------------------------------
class RetryEnv:
    """A small model that allows a retry after failure, which the registered environment does not."""

    def initial_state(self):
        return ('s', 2)

    def legal_actions(self, state):
        return ['a'] if state[1] > 0 and state[0] == 's' else []

    def decision_key(self, state):
        return state

    def outcome_distribution(self, state, action):
        return [(0.5, 'success'), (0.5, 'failure')]

    def outcome(self, state, action, kind):
        if kind == 'success':
            return ('done', state[1] - 1), 0.0, True, {}
        return ('s', state[1] - 1), 0.0, state[1] - 1 <= 0, {}


def test_occupancy_and_attempt_probability_differ_when_a_retry_is_possible():
    stats = cs.edge_attempt_statistics(RetryEnv(), lambda state: 'a')
    assert stats['status'] == 'complete' and stats['repeat_possible'] is True
    assert stats['edges']['a']['expected_attempts'] == pytest.approx(1.5)
    assert stats['edges']['a']['attempt_probability'] == pytest.approx(1.0)


def test_the_registered_environment_gives_the_two_equal_numbers_on_a_fixture():
    env, _, _, _ = chain(3, 4)
    stats = cs.edge_attempt_statistics(env, first_legal(env))
    assert stats['repeat_possible'] is False
    occupancy = cr.policy_occupancy(env, first_legal(env))
    for action, row in stats['edges'].items():
        assert row['attempt_probability'] == pytest.approx(row['expected_attempts']) and row['expected_attempts'] == pytest.approx(occupancy[action])


# boundaries ---------------------------------------------------------------------------------------------------------------------
def test_reachability_reads_no_policy_result_and_the_trainer_and_ranking_do_not_import_it():
    source = ast.parse(inspect.getsource(cs.goal_reachability))
    names = {n.attr for n in ast.walk(source) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(source) if isinstance(n, ast.Name)}
    assert not names & {'p_goal', 'evaluate', 'solve', 'value'}
    root = Path(__file__).resolve().parents[1] / 'src/rladpath'
    for rel in ('training/grounded_q_trainer_v2.py', 'training/q_trainer_counted.py', 'experiment_v2/choke_ranking_v1.py', 'env/grounded_transition_v2.py'):
        assert 'choke_semantics' not in (root / rel).read_text(encoding='utf-8'), rel


def test_no_active_code_builds_a_reachability_verdict_from_goal_probability():
    root = Path(__file__).resolve().parents[1] / 'src/rladpath'
    source = (root / 'experiment_v2/grounded_analysis_v1.py').read_text(encoding='utf-8')
    lines = [line for line in source.splitlines() if "== 0.0" in line and 'p_goal' in line]
    assert all('dp_policy_goal_probability_zero' in line or 'deprecated' in line for line in lines), lines
