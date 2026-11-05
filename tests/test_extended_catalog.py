"""R3: extended ACE rights (ReadLAPSPassword on a computer, AllExtendedRights on a user) and the catalogue-aware counterfactual used by choke analysis.
Synthetic fixtures only."""
import pytest

from rladpath.actions import action_model
from rladpath.actions import scaled_catalog as sc
from rladpath.data import neo4j_jsonl as nj
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import candidate_analysis as ca
from rladpath.graph.capability_graph import build_multigraph
from test_neo4j_jsonl import DOMAIN, node, rel, write
from test_scaled_catalog import random_graph

TASK = {'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': 'a3-capabilities-v2'}


def lab(tmp_path, with_laps=True, name='x.jsonl'):
    rows = [node(0, ['Domain'], 'LAB.LOCAL', DOMAIN), node(1, ['User'], 'alice', f'{DOMAIN}-1001'), node(2, ['Computer'], 'ws1', f'{DOMAIN}-2001'),
            node(3, ['User'], 'bob', f'{DOMAIN}-1002'), node(4, ['Group'], 'Domain Admins', f'{DOMAIN}-512'), node(5, ['OU'], 'Staff', f'{DOMAIN}-OU1')]
    rows += [rel(1, 'HasSession', 2, ['Computer'], 3, ['User']), rel(2, 'AllExtendedRights', 3, ['User'], 1, ['User']),
             rel(3, 'GenericAll', 3, ['User'], 4, ['Group']), rel(4, 'AddSelf', 1, ['User'], 5, ['OU'])]
    if with_laps:
        rows.append(rel(0, 'ReadLAPSPassword', 1, ['User'], 2, ['Computer']))
    data, report = nj.convert(write(tmp_path, rows, name))
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    counts = sc.add_extended_edges(graph, report['extended_aces'])
    return graph, report, counts


def test_only_the_stated_right_and_object_pairs_become_actions(tmp_path):
    graph, report, counts = lab(tmp_path)
    assert {(a['right'], a['object_type']) for a in report['extended_aces']} == {('ReadLAPSPassword', 'computers'), ('AllExtendedRights', 'users'), ('AddSelf', 'ous')}
    extended = {(a['capability'], a['source'], a['target']) for a in sc.build(graph, extended=True).values() if a['capability'] in ('ReadLAPSPassword', 'AllExtendedRights', 'AddSelf')}
    assert extended == {('ReadLAPSPassword', f'{DOMAIN}-1001', f'{DOMAIN}-2001'), ('AllExtendedRights', f'{DOMAIN}-1002', f'{DOMAIN}-1001')}
    assert not any(a['capability'] in ('ReadLAPSPassword', 'AllExtendedRights') for a in action_model.build_action_candidates(graph).values())
    assert sc.build(graph) == {k: v for k, v in sc.build(graph, extended=True).items() if v['capability'] not in ('ReadLAPSPassword', 'AllExtendedRights')}


def test_laps_opens_a_route_that_did_not_exist_and_the_simulator_replays_it(tmp_path):
    graph, _, _ = lab(tmp_path)
    plain, extended = sc.build(graph), sc.build(graph, extended=True)
    for actions, expected in ((plain, False), (extended, True)):
        env = AttackPathEnv(graph, actions, f'{DOMAIN}-1001', f'{DOMAIN}-512', 6, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
        found = gt.enumerate_minimal_paths(env, {'max_states': 10 ** 5, 'max_seconds': 30.0})
        assert (found['status'] == 'complete_reachable') is expected, found['status']
        if expected:
            assert all(gt._succeeds(env, p['actions']) for p in found['paths'])


def test_a_counterfactual_can_revoke_an_extended_right(tmp_path):
    graph, _, _ = lab(tmp_path)
    env = AttackPathEnv(graph, sc.build(graph, extended=True), f'{DOMAIN}-1001', f'{DOMAIN}-512', 6, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    laps = next(a for a in env.actions_dict.values() if a['capability'] == 'ReadLAPSPassword')
    clone = sc.counterfactual(env, {'kind': 'action', 'action': laps}, extended=True)
    assert not any(a['capability'] == 'ReadLAPSPassword' for a in clone.actions_dict.values())
    assert gt.enumerate_minimal_paths(clone, {'max_states': 10 ** 5, 'max_seconds': 30.0})['status'] == 'complete_unreachable'


@pytest.mark.parametrize('seed', range(4))
def test_the_scaled_counterfactual_equals_the_locked_one_minus_the_pairs(seed):
    graph = random_graph(seed)
    full = action_model.build_action_candidates(graph)
    users = [n for n, d in graph.nodes(data=True) if d['type'] == 'User']
    env = AttackPathEnv(graph, full, users[0], users[-1], 6, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    for action in [a for a in full.values() if a['type'] == 'CONTROL_OBJECT'][:3]:
        identity = gt._step_dependencies(graph, action, env.initial_state())[0]
        locked = gt.counterfactual_env(env, identity)
        scaled = sc.counterfactual(env, gt._change(identity))
        assert scaled.actions_dict == {k: v for k, v in locked.actions_dict.items() if not sc.is_pair_kerberoast(v)}


def test_choke_labels_with_the_scaled_catalogue_equal_the_locked_labeller(tmp_path):
    graph, _, _ = lab(tmp_path, name='c.jsonl')
    extended = sc.build(graph, extended=True)
    pair = {'entry': f'{DOMAIN}-1001', 'target': f'{DOMAIN}-512', 'horizon': 6, 'goal_mode': 'OBJECT_CONTROL'}
    analysis = ca.CandidateAnalysis(graph, extended, pair, tmp_path / 'ca', task=TASK, catalog='scaled_extended_v1',
                                    counterfactual=lambda env, identity: sc.counterfactual(env, gt._change(identity), extended=True))
    out = analysis.run_slice(1000, 60)
    while not out['terminal']:
        out = analysis.run_slice(1000, 60)
    assert out['candidate_analysis_complete'] is True and out['reachable'] is True and out['hard_choke_point_count'] >= 1
    original = sc.security.build_action_candidates
    sc.security.build_action_candidates = lambda g: sc.build(g, extended=True)
    try:
        env = AttackPathEnv(graph, extended, pair['entry'], pair['target'], 6, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
        locked = gt.label_task(env, max_states=10 ** 5, max_seconds=60.0)
    finally:
        sc.security.build_action_candidates = original
    assert [(c['identity']['key'], c['label']) for c in out['choke_label']['candidates']] == [(c['identity']['key'], c['label']) for c in locked['candidates']]
