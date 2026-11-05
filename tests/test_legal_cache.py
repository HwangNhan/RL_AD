"""R3: `legal_cache.fast_legal_actions()` returns the protected method's lists and leaves the exact DP unchanged. Synthetic graphs."""
import pytest

from rladpath.actions import scaled_catalog as sc
from rladpath.env import legal_cache as lc
from rladpath.env import membership_index as mi
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import v22
from test_add_member_pruning import group_heavy_graph

CFG = v22.read_config()
TABLE, P_MAX = v22.load_table22('configs/r3_action_risk.yaml')


def tasks(seed):
    graph = group_heavy_graph(seed)
    actions = sc.build(graph)
    users = [n for n, d in graph.nodes(data=True) if d.get('type') == 'User']
    groups = [n for n, d in graph.nodes(data=True) if d.get('type') == 'Group']
    for entry in users[:2]:
        for target in groups[:2]:
            yield graph, actions, {'entry': entry, 'target': target, 'horizon': 4, 'goal_mode': 'OBJECT_CONTROL'}


def states(env, limit=400):
    seen, frontier, out = set(), [env.initial_state()], []
    while frontier and len(out) < limit:
        state = frontier.pop()
        if state in seen:
            continue
        seen.add(state)
        out.append(state)
        if env.is_goal(state) or state.ad_state.remaining_steps <= 0:
            continue
        for aid in env.legal_actions(state):
            for _, success, detected in env.outcome_distribution(state, aid):
                frontier.append(env.outcome(state, aid, success, detected)[0])
    return out


@pytest.mark.parametrize('seed', range(8))
def test_same_legal_actions_and_same_dp_values(seed):
    for graph, actions, task in tasks(seed):
        env = v22.make_env22(CFG, TABLE, P_MAX, graph, actions, task)
        if not env.actions_dict:
            continue
        sample = states(env)
        plain = [env.legal_actions(s) for s in sample]
        plain_dp = ag.solve_with_action_values(env)
        fresh = v22.make_env22(CFG, TABLE, P_MAX, graph, actions, task)
        with lc.fast_legal_actions(), mi.fast_membership():
            fast = [fresh.legal_actions(s) for s in sample] + [fresh.legal_actions(s) for s in sample]  # second pass hits the cache
            fast_dp = ag.solve_with_action_values(fresh)
        assert fast == plain + plain
        assert fast_dp == plain_dp


def test_method_is_restored():
    original = SecurityAwareEnv.__dict__['legal_actions']
    with pytest.raises(RuntimeError):
        with lc.fast_legal_actions():
            raise RuntimeError
    assert SecurityAwareEnv.__dict__['legal_actions'] is original
