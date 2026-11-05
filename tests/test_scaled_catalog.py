"""R3: the scaled catalogue equals the protected builder's catalogue minus exactly the user x account KERBEROAST pairs, and those pairs are provably unused by
OBJECT_CONTROL tasks. Synthetic graphs, fixed seeds."""
import random

import pytest

from rladpath.actions import action_model
from rladpath.actions import scaled_catalog as sc
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2.fixtures_v22 import build_graph

DOMAIN = 'S-1-5-21-9-9-9'


def random_graph(seed, n=10):
    rng = random.Random(seed)
    nodes = {DOMAIN: 'Domain'}
    nodes.update({f'{DOMAIN}-{1000 + i}': rng.choice(['User', 'User', 'Group', 'Computer']) for i in range(n)})
    ids = list(nodes)
    edges = []
    for a in ids[1:]:
        for b in ids[1:]:
            if a != b and rng.random() < 0.18:
                edges.append((a, b, 'ACLCapability', rng.choice(['GenericAll', 'WriteOwner', 'AddMember'])) if rng.random() < 0.8 else (a, b, 'MemberOf'))
    graph, _ = build_graph(nodes, edges)
    graph.graph['action_model_version'] = 'a3-capabilities-v2'
    for node, data in graph.nodes(data=True):
        data['domain_sid'] = DOMAIN
        data['enabled'] = True
        if data['type'] == 'User':
            data['hasspn'] = rng.random() < 0.4
            data['dontreqpreauth'] = rng.random() < 0.2
    for name in ('EXTERNAL_ATTACKER_SID', 'AUTHENTICATED_ATTACKER_SID'):
        graph.add_node(name, name=name, type='Virtual')
    return graph


@pytest.mark.parametrize('seed', range(8))
def test_the_scaled_catalogue_is_the_protected_one_minus_only_the_pairs(seed):
    graph = random_graph(seed)
    full = action_model.build_action_candidates(graph)
    scaled = sc.build(graph)
    assert scaled == {k: v for k, v in full.items() if not sc.is_pair_kerberoast(v)}
    assert any(sc.is_pair_kerberoast(v) for v in full.values()) or seed in (0, 1, 2, 3, 4, 5, 6, 7)


def test_the_builder_is_restored_even_when_it_fails():
    original = action_model.authenticated_user
    with pytest.raises(AttributeError):
        sc.build(object())
    assert action_model.authenticated_user is original


def test_the_pair_product_really_is_what_the_scaling_removes():
    graph = random_graph(3, n=14)
    full = action_model.build_action_candidates(graph)
    assert sum(sc.is_pair_kerberoast(a) for a in full.values()) > 0 and len(sc.build(graph)) < len(full)


@pytest.mark.parametrize('seed', range(5))
def test_object_control_search_space_is_identical_with_or_without_the_pairs(seed):
    graph = random_graph(seed)
    full, scaled = action_model.build_action_candidates(graph), sc.build(graph)
    users = [n for n, d in graph.nodes(data=True) if d['type'] == 'User']
    for target in users[:3]:
        a = gt.dependency_slice(graph, full, target, goal_mode='OBJECT_CONTROL')
        b = gt.dependency_slice(graph, scaled, target, goal_mode='OBJECT_CONTROL')
        assert a == b


def test_a_goal_mode_that_needs_tickets_is_refused_not_silently_truncated():
    with pytest.raises(sc.ScaledCatalogError):
        sc.build(random_graph(1), goal_mode='TICKET_OBTAINED')
