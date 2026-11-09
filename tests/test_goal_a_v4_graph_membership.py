"""grounded-v4-graph-membership-v1: the demo graph shows supporting MemberOf relations for a stored trajectory, while
MemberOf never becomes an RL action. Synthetic data only. Red against the old graph(), which emitted only result.actions."""
import ast
import inspect
import json

import pytest

from rladpath.api import grounded_v4_graph_membership as prov
from rladpath.env.goal_a_v3.facts import Facts
from rladpath.env.goal_a_v4.mdp import build_task
from rladpath.env.goal_a_v4.model import GpoFacts
from goal_a_v4_membership_fixtures import ALT, D, DA, ENTRY, G, G2, SVC, T, WIN, demo1_like, nested, two_accounts

SHA = 'd' * 64


def _result(facts, entry=ENTRY, target=T):
    task = build_task(facts, entry, target, 7)
    assert task['status'] == 'valid'
    actions = {a: dict(v) for a, v in task['actions'].items()}
    return task, {'horizon': 8, 'd_star': task['d_star'], 'witness': list(task['witness']),
                  'dijkstra_path': list(task['witness']), 'actions': actions,
                  'remediation': {'q': {'removed': list(task['witness'])[:1]}}}


# ---------------------------------------------------------------- 1, 3: 2 supporting edges, nested = direct edges only
def test_demo1_shape_emits_two_supporting_memberof_edges():
    facts = demo1_like()
    task, result = _result(facts)
    block = prov.membership_provenance(facts, {}, result, ENTRY, T, SHA)
    assert block['graphSchemaVersion'] == 'grounded-v4-graph-membership-v1'
    assert block['provenanceStatus'] == 'complete' and block['membershipComplete'] is True
    edges = block['contextEdges']
    assert len(edges) == 2
    for e in edges:
        assert e['type'] == 'MEMBER_OF' and e['capability'] == 'MemberOf'
        assert e['edgeClass'] == 'supporting_relation' and e['isAction'] is False
        assert e['datasetSha256'] == SHA and len(e['edgeKey']) == 16
        assert e['id'] == f"membership:{e['source']}>{e['target']}"      # member SID -> group SID, stable, no JSON index
        assert e['source'] != e['target']
    perm = next(e for e in edges if 'permission' in e['roles'])
    goal = next(e for e in edges if 'goal' in e['roles'])
    assert (perm['source'], perm['target']) == (SVC, G)                  # svc -> admin group, before ADMIN_ACCESS
    assert (goal['source'], goal['target']) == (DA, T)                   # da -> Domain Admins, goal membership
    context = block['overlayContext']['witness']
    assert context['actionEdgeIds'] == result['witness']
    assert context['supportingRelationIds'] == [perm['id']] and context['goalMembershipEdgeIds'] == [goal['id']]
    assert context['edgeIds'] == result['witness'] + [perm['id'], goal['id']]
    assert context['complete'] is True and context['provenanceStatus'] == 'complete'
    assert set(block['contextNodeIds']) == {SVC, G, DA, T}


def test_nested_membership_emits_each_direct_edge_without_a_transitive_shortcut():
    facts = nested()
    _, result = _result(facts)
    block = prov.membership_provenance(facts, {}, result, ENTRY, T, SHA)
    perm = sorted((e['source'], e['target']) for e in block['contextEdges'] if 'permission' in e['roles'])
    assert perm == sorted([(SVC, G2), (G2, G)])                         # svc -> G2 -> G, two direct edges
    assert all((e['source'], e['target']) != (SVC, G) for e in block['contextEdges'])  # no faked transitive svc -> G


# ---------------------------------------------------------------- 4: shortest + SID tie-break, deterministic
def test_shortest_then_sid_tie_break_is_deterministic():
    facts = two_accounts()
    _, result = _result(facts)
    first = prov.membership_provenance(facts, {}, result, ENTRY, T, SHA)
    second = prov.membership_provenance(facts, {}, result, ENTRY, T, SHA)
    assert first == second
    anchor = next(e for e in first['contextEdges'] if 'permission' in e['roles'])['source']
    assert anchor in (SVC, ALT)                                          # the account the witness actually controlled


def test_chain_search_picks_fewest_edges_then_lexicographic():
    base_memberships = {'m': [('g1', 'snapshot', None)], 'g1': [('GOAL', 'snapshot', None)],
                        'n': [('GOAL', 'snapshot', None)]}
    chain = prov._shortest_chain(_fake_base({'m': 'User', 'n': 'User', 'g1': 'Group', 'GOAL': 'Group'}),
                                 {'m', 'n'}, 'GOAL', base_memberships)
    assert [(c[0], c[1]) for c in chain] == [('n', 'GOAL')]              # 1 edge (n) beats 2 edges (m -> g1 -> GOAL)


# ---------------------------------------------------------------- 5: ADD_MEMBER membership is state_added, after producer
def test_membership_created_by_add_member_is_tagged_and_not_shown_before_its_producer():
    names = {ENTRY: 'entry', G: 'GG', WIN: 'WIN', DA: 'da', T: 'DOMAIN ADMINS'}
    base = Facts(types={ENTRY: 'User', G: 'Group', WIN: 'Computer', DA: 'User', T: 'Group'},
                 enabled={ENTRY: True, WIN: True, DA: True}, domain_sid={T: D}, haslaps={}, names=names,
                 member_of={DA: (T,)}, rights=((ENTRY, 'GenericWrite', G),), admin_to=((G, WIN),), sessions=((WIN, DA),))
    facts = GpoFacts(base, (), (), frozenset())
    task, result = _result(facts)
    types = [result['actions'][a]['type'] for a in result['witness']]
    assert types[0] == 'ADD_MEMBER'                                     # entry adds itself to G, then uses G's AdminTo
    block = prov.membership_provenance(facts, {}, result, ENTRY, T, SHA)
    added = next(e for e in block['contextEdges'] if e['source'] == ENTRY and e['target'] == G)
    assert added['origin'] == 'state_added' and added['producerActionId'] == result['witness'][0]
    assert result['witness'][0] not in added['supportedActionIds']      # supports the later ADMIN_ACCESS, not its own producer


# ---------------------------------------------------------------- 6: fail-closed, no fabricated goal edge
def test_no_trajectory_yields_no_edges_and_is_not_marked_complete():
    facts = demo1_like()
    block = prov.membership_provenance(facts, {}, {'horizon': 8, 'witness': [], 'actions': {}}, ENTRY, T, SHA)
    assert block['contextEdges'] == [] and block['provenanceStatus'] == 'no_trajectory'
    assert block['membershipComplete'] is False


def test_missing_snapshot_fails_closed():
    block = prov.membership_provenance(None, {}, {'horizon': 8, 'witness': ['x'], 'actions': {'x': {}}}, ENTRY, T, SHA)
    assert block['provenanceStatus'] == 'snapshot_unavailable' and block['contextEdges'] == []
    assert block['membershipComplete'] is False


# ---------------------------------------------------------------- 2: MemberOf is never an action / choke / d* contribution
def test_memberof_never_appears_among_actions_choke_or_d_star():
    facts = demo1_like()
    task, result = _result(facts)
    block = prov.membership_provenance(facts, {}, result, ENTRY, T, SHA)
    action_ids = set(result['actions'])
    context_ids = {e['id'] for e in block['contextEdges']}
    assert context_ids.isdisjoint(action_ids)                          # separate namespaces
    assert all('MEMBER_OF' not in a and 'membership:' not in a for a in action_ids)
    assert all(e['type'] != 'MEMBER_OF' for e in result['actions'].values())
    assert result['d_star'] == len(result['witness']) == 3             # d* counts modeled actions only
    removed = result['remediation']['q']['removed']
    assert context_ids.isdisjoint(set(removed))                        # memberships are not choke candidates


def test_module_reads_no_q_dp_reward_or_training():
    tree = ast.parse(inspect.getsource(prov))
    modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert modules == {'collections', 'rladpath.env.goal_a_v4.model'}
    # identifiers in code (not docstrings): no training / Q / DP / reward surface
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    names |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert names.isdisjoint({'solve', 'evaluate', 'train', 'q_sha256', 'reward', 'remediation', 'exact', 'training', 'metrics'})


def _fake_base(types):
    return type('B', (), {'types': types, 'member_of': {}})()
