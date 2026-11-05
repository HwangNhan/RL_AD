"""R3: `scaled_catalog.build(prune_add_member=True)` leaves out only group-granted ADD_MEMBER actions that are never available, in any reachable state.
Synthetic graphs, fixed seeds; every reachable state of every entry is enumerated."""
import random
from collections import deque

import pytest

from rladpath.actions import scaled_catalog as sc
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2.fixtures_v22 import build_graph

DOMAIN = 'S-1-5-21-7-7-7'


def group_heavy_graph(seed, n=12):
    rng = random.Random(seed)
    nodes = {DOMAIN: 'Domain'}
    nodes.update({f'{DOMAIN}-{1000 + i}': rng.choice(['User', 'User', 'Group', 'Group', 'Group', 'Computer']) for i in range(n)})
    ids = list(nodes)[1:]
    edges = []
    for a in ids:
        for b in ids:
            if a != b and rng.random() < 0.14:
                kind = rng.random()
                if kind < 0.45 and nodes[b] == 'Group':
                    edges.append((a, b, 'ACLCapability', 'AddMember'))
                elif kind < 0.75 and nodes[b] == 'Group':
                    edges.append((a, b, 'MemberOf'))
                else:
                    edges.append((a, b, 'ACLCapability', rng.choice(['GenericAll', 'WriteOwner'])))
    graph, _ = build_graph(nodes, edges)
    graph.graph['action_model_version'] = 'a3-capabilities-v2'
    for _, data in graph.nodes(data=True):
        data['domain_sid'] = DOMAIN
        data['enabled'] = True
    for name in ('EXTERNAL_ATTACKER_SID', 'AUTHENTICATED_ATTACKER_SID'):
        graph.add_node(name, name=name, type='Virtual')
    return graph


def reachable_states(env, limit=20000):
    start = env.initial_state()
    seen, queue = {start}, deque([(start, 0)])
    while queue and len(seen) < limit:
        state, depth = queue.popleft()
        yield state
        if state.remaining_steps <= 0 or env.is_goal(state):
            continue
        for aid in env.get_available_actions(state):
            nxt = env.transition(state, aid, depth)[0]
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, depth + 1))


@pytest.mark.parametrize('seed', range(10))
def test_pruned_catalogue_is_a_subset_and_drops_only_group_granted_add_member(seed):
    graph = group_heavy_graph(seed)
    full, pruned = sc.build(graph), sc.build(graph, prune_add_member=True)
    assert all(full[k] == v for k, v in pruned.items())
    assert all(full[k]['type'] == 'ADD_MEMBER' and full[k]['permission_mode'] == 'via_group_membership' for k in set(full) - set(pruned))


@pytest.mark.parametrize('seed', range(10))
def test_every_reachable_state_has_the_same_available_actions(seed):
    graph = group_heavy_graph(seed)
    full, pruned = sc.build(graph), sc.build(graph, prune_add_member=True)
    users = [n for n, d in graph.nodes(data=True) if d.get('type') == 'User']
    target = next((n for n, d in graph.nodes(data=True) if d.get('type') == 'Group'), users[-1])
    for entry in users:
        a = AttackPathEnv(graph, full, entry, target, 6, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
        b = AttackPathEnv(graph, pruned, entry, target, 6, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
        for state in reachable_states(a):
            assert sorted(a.get_available_actions(state)) == sorted(b.get_available_actions(state))


def test_pruning_really_removes_something_and_choke_labels_do_not_change():
    removed, compared = 0, 0
    for seed in range(10):
        graph = group_heavy_graph(seed)
        full, pruned = sc.build(graph), sc.build(graph, prune_add_member=True)
        removed += len(full) - len(pruned)
        users = [n for n, d in graph.nodes(data=True) if d.get('type') == 'User']
        groups = [n for n, d in graph.nodes(data=True) if d.get('type') == 'Group']
        for entry in users[:2]:
            for target in groups[:2]:
                labels = []
                for actions, prune in ((full, False), (pruned, True)):
                    original = sc.security.build_action_candidates
                    sc.security.build_action_candidates = lambda g, prune=prune: sc.build(g, prune_add_member=prune)
                    try:
                        env = AttackPathEnv(graph, actions, entry, target, 5, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
                        out = gt.label_task(env, max_states=10 ** 5, max_seconds=60.0)
                    finally:
                        sc.security.build_action_candidates = original
                    labels.append((out.get('status'), [(c['identity']['key'], c['label']) for c in out.get('candidates', [])]))
                assert labels[0] == labels[1]
                compared += 1
    assert removed > 0 and compared > 0


def test_graph_is_unchanged_after_build_even_when_the_builder_fails():
    graph = group_heavy_graph(3)
    before = sorted((u, v, k, dict(d)) for u, v, k, d in graph.edges(keys=True, data=True))
    sc.build(graph, prune_add_member=True)
    assert sorted((u, v, k, dict(d)) for u, v, k, d in graph.edges(keys=True, data=True)) == before
    original = sc.action_model.build_action_candidates
    sc.action_model.build_action_candidates = lambda g: 1 / 0
    try:
        with pytest.raises(ZeroDivisionError):
            sc.build(graph, prune_add_member=True)
    finally:
        sc.action_model.build_action_candidates = original
    assert sorted((u, v, k, dict(d)) for u, v, k, d in graph.edges(keys=True, data=True)) == before
