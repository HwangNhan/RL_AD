"""R3: `membership_index.fast_membership()` gives exactly the protected env's membership answers. Synthetic graphs, every reachable state."""
import pytest

from rladpath.actions import scaled_catalog as sc
from rladpath.env import membership_index as mi
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from test_add_member_pruning import group_heavy_graph, reachable_states

VERSION = 'a3-capabilities-v2'


def answers(graph, actions, entry, target, states):
    env = AttackPathEnv(graph, actions, entry, target, 6, 'OBJECT_CONTROL', action_model_version=VERSION)
    nodes = sorted(graph.nodes)
    out = []
    for state in states:
        out.append((sorted(env.get_effective_privileges(state)),
                    [sorted(env.get_actor_effective_privileges(n, state=state)) for n in nodes],
                    [(env.is_member(a, b, state=state, mode='direct'), env.is_member(a, b, state=state, mode='effective')) for a in nodes for b in nodes],
                    sorted(env.get_available_actions(state))))
    return out


@pytest.mark.parametrize('seed', range(8))
def test_same_answers_as_the_protected_methods_on_every_reachable_state(seed):
    graph = group_heavy_graph(seed)
    actions = sc.build(graph)
    users = [n for n, d in graph.nodes(data=True) if d.get('type') == 'User']
    target = next((n for n, d in graph.nodes(data=True) if d.get('type') == 'Group'), users[-1])
    for entry in users[:3]:
        states = list(reachable_states(AttackPathEnv(graph, actions, entry, target, 6, 'OBJECT_CONTROL', action_model_version=VERSION), limit=300))
        plain = answers(graph, actions, entry, target, states)
        with mi.fast_membership():
            fast = answers(graph, actions, entry, target, states)
        assert plain == fast


def test_choke_labels_are_unchanged():
    for seed in range(6):
        graph = group_heavy_graph(seed)
        actions = sc.build(graph)
        users = [n for n, d in graph.nodes(data=True) if d.get('type') == 'User']
        groups = [n for n, d in graph.nodes(data=True) if d.get('type') == 'Group']
        for entry in users[:2]:
            for target in groups[:2]:
                env = AttackPathEnv(graph, actions, entry, target, 5, 'OBJECT_CONTROL', action_model_version=VERSION)
                plain = gt.label_task(env, max_states=10 ** 5, max_seconds=60.0)
                with mi.fast_membership():
                    fast = gt.label_task(env.clone(), max_states=10 ** 5, max_seconds=60.0)
                key = lambda out: (out.get('status'), [(c['identity']['key'], c['label']) for c in out.get('candidates', [])])
                assert key(plain) == key(fast)


def test_methods_are_restored_and_the_index_follows_graph_changes():
    originals = {name: AttackPathEnv.__dict__[name] for name in mi.FAST}
    with pytest.raises(RuntimeError):
        with mi.fast_membership():
            assert AttackPathEnv.__dict__['get_effective_privileges'] is mi.get_effective_privileges
            raise RuntimeError
    assert {name: AttackPathEnv.__dict__[name] for name in mi.FAST} == originals
    graph = group_heavy_graph(2)
    first = mi.memberof(graph)
    u, v = next((u, v) for u, vs in first.items() for v in vs)
    key = next(k for k, d in graph.get_edge_data(u, v).items() if d.get('relation') == 'MemberOf')
    graph.remove_edge(u, v, key)
    mi.invalidate(graph)
    assert mi.memberof(graph) != first


def test_remediation_works_on_a_new_graph_object_so_the_cache_cannot_go_stale():
    graph = group_heavy_graph(4)
    actions = sc.build(graph)
    user = next(n for n, d in graph.nodes(data=True) if d.get('type') == 'User')
    env = AttackPathEnv(graph, actions, user, user, 5, 'OBJECT_CONTROL', action_model_version=VERSION)
    mi.memberof(graph)
    u, v = next((u, v) for u, v, d in graph.edges(data=True) if d.get('relation') == 'MemberOf')
    clone = sc.counterfactual(env, {'kind': 'membership', 'edge': {'source': u, 'target': v}})
    assert clone.G is not graph
    assert v not in mi.memberof(clone.G).get(u, []) and v in mi.memberof(graph)[u]
