"""R1 finite-horizon contract; no reward, catalog or Q-key migration."""
from copy import deepcopy

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.agents.qlearning import QLearningAgent
from rladpath.baselines.bfs import check_reachability_bfs
from rladpath.env.attack_path_env import AttackPathEnv


def environment(edges, target='T', budget=5, memberships=()):
    graph = nx.MultiDiGraph()
    nodes = {'S', target}
    for source, destination in [*edges, *memberships]:
        nodes.update((source, destination))
    for node in sorted(nodes):
        graph.add_node(node, type='User', name=node)
    for source, destination in edges:
        graph.add_edge(source, destination, relation='ACLCapability', rights='GenericAll')
    for source, destination in memberships:
        graph.nodes[destination]['type'] = 'Group'
        graph.add_edge(source, destination, relation='MemberOf')
    return AttackPathEnv(graph, build_action_candidates(graph), 'S', target, max_steps=budget)


def action(env, source, target):
    return next(aid for aid, data in env.actions_dict.items()
                if data['source'] == source and data['target'] == target)


def snapshot(env):
    return env.get_tabular_state(), env.step_count, deepcopy(env.history)


@pytest.mark.parametrize('alpha', [1.0, 0.25])
@pytest.mark.parametrize('case,target,budget,expected_target,reason', [
    ('ordinary', 'T', 3, 17.0, 'goal'),
    ('truncated', 'T', 1, -1.0, 'max_steps'),
    ('goal', 'A', 3, 100.0, 'goal'),
    ('dead_end', 'T', 3, -10.0, 'dead_end'),
])
def test_production_q_update_distinguishes_continuation_from_all_episode_endings(
        alpha, case, target, budget, expected_target, reason):
    edges = [('S', 'A')] if case == 'dead_end' else [('S', 'A'), ('A', 'T')]
    env = environment(edges, target=target, budget=budget)
    agent = QLearningAgent(env, alpha=alpha, gamma=0.9, ep_start=0, ep_min=0, seed=42)
    first = action(env, 'S', 'A')
    successor_action = first if case == 'dead_end' else action(env, 'A', 'T')
    agent.q_table[(frozenset({'S'}), first)] = 4.0
    # Nonzero successor Q makes accidental bootstrap observable at goal/cutoff.
    # At a true dead end, no action is legal; even a poisoned unavailable entry
    # must not contribute to the Bellman target.
    agent.q_table[(frozenset({'S', 'A'}), successor_action)] = 20.0
    agent.train(1)
    assert agent.q_table[(frozenset({'S'}), first)] == pytest.approx(
        4.0 + alpha * (expected_target - 4.0))
    assert agent.history[0]['termination_reason'] == reason


@pytest.mark.parametrize('ending', ['goal', 'dead_end', 'budget'])
@pytest.mark.parametrize('api', ['step', 'transition'])
def test_all_episode_endings_reject_further_steps_without_side_effects(ending, api):
    edges = [('S', 'A')] if ending == 'dead_end' else [('S', 'A'), ('A', 'T')]
    env = environment(edges, target='A' if ending == 'goal' else 'T',
                      budget=1 if ending == 'budget' else 5)
    initial, _ = env.reset()
    first = action(env, 'S', 'A')
    env.step(first)
    before = snapshot(env)
    with pytest.raises(ValueError, match='completed episode'):
        if api == 'step':
            env.step('unknown')
        else:
            env.transition(before[0], 'unknown', before[1])
    assert snapshot(env) == before
    # Completion belongs to the supplied state/time, not a mutable done latch:
    # search may replay an earlier valid state without resetting this instance.
    replay = env.transition(initial, first, 0)
    assert replay[0] == before[0]
    assert snapshot(env) == before
    env.reset()
    assert env.step(first)[0] == before[0]


@pytest.mark.parametrize('initial_goal', [False, True])
def test_reset_completed_states_have_compatible_returns_and_no_q_updates(initial_goal):
    env = environment([], target='S' if initial_goal else 'T')
    state, info = env.reset()
    assert info['reached_target'] is initial_goal
    assert info['dead_end'] is not initial_goal
    with pytest.raises(ValueError, match='completed episode'):
        env.step('unknown')
    agent = QLearningAgent(env, seed=42)
    row = agent.train(1)[0]
    assert row['episode_return'] == (0 if initial_goal else -10)
    assert row['episode_length'] == 0 and row['success'] is initial_goal
    assert agent.q_table == {}
    result = agent.evaluate()
    assert result['total_reward'] == row['episode_return']
    assert result['path_length'] == 0 and result['success'] is initial_goal
    assert env.get_tabular_state() == state


@pytest.mark.parametrize('ending,target,edges,flags,reward', [
    ('goal', 'A', [('S', 'A'), ('A', 'T')], (True, False), 100),
    ('dead_end', 'T', [('S', 'A')], (True, False), -10),
    ('budget', 'T', [('S', 'A'), ('A', 'T')], (False, True), -1),
])
def test_boundary_precedence_preserves_r1_without_an_extra_timeout_penalty(
        ending, target, edges, flags, reward):
    env = environment(edges, target=target, budget=1)
    env.reset()
    _, actual_reward, terminated, truncated, info = env.step(action(env, 'S', 'A'))
    assert (terminated, truncated) == flags and actual_reward == reward
    assert info['termination_reason'] == ('max_steps' if ending == 'budget' else ending)
    assert info['step_count'] == 1


def test_invalid_actions_consume_budget_without_changing_the_control_state():
    env = environment([('S', 'A'), ('A', 'T')], budget=3)
    initial, _ = env.reset()
    unavailable = action(env, 'A', 'T')
    assert unavailable not in env.get_available_actions(initial)
    state, reward, terminated, truncated, info = env.step(unavailable)
    assert state == initial and reward == -5 and not terminated and not truncated
    assert info['termination_reason'] == 'invalid_action' and env.step_count == 1
    # Same control set at different elapsed times demonstrates the boundary
    # of the valid-action invariant, rather than claiming a universal encoding.
    assert len(state) - 1 != env.step_count
    env.step('unknown')
    _, reward, terminated, truncated, info = env.step('unknown')
    assert reward == -5 and not terminated and truncated
    assert info['termination_reason'] == 'max_steps' and env.step_count == 3
    assert env.get_tabular_state() == initial
    before = snapshot(env)
    with pytest.raises(ValueError, match='completed episode'):
        env.step(action(env, 'S', 'A'))
    assert snapshot(env) == before


def test_production_trainer_preserves_the_valid_action_state_time_invariant(monkeypatch):
    env = environment([('S', 'A'), ('A', 'T')], budget=3)
    original = env.step
    calls = []

    def checked_step(aid):
        before = env.get_tabular_state()
        assert aid in env.get_available_actions(before)
        assert env.step_count == len(before) - 1
        result = original(aid)
        assert result[4]['valid_action'] is True
        assert env.step_count == len(result[0]) - 1
        calls.append(aid)
        return result

    monkeypatch.setattr(env, 'step', checked_step)
    agent = QLearningAgent(env, seed=42)
    agent.train(5)
    assert len(calls) == 10
    assert all(isinstance(state, frozenset) and aid in env.actions_dict
               for state, aid in agent.q_table)


def test_valid_histories_with_same_control_set_have_same_time_and_future_actions():
    env = environment([('S', 'A'), ('S', 'B'), ('G2', 'T')], budget=4,
                      memberships=[('A', 'G1'), ('G1', 'G2')])
    observed = []
    for order in [('A', 'B'), ('B', 'A')]:
        state, _ = env.reset()
        for depth, target in enumerate(order, 1):
            previous = state
            state, _, _, _, _ = env.step(action(env, 'S', target))
            assert previous < state and len(state) == len(previous) + 1
            assert env.step_count == depth == len(state) - 1
        assert {'G1', 'G2'} <= env.get_effective_privileges(state)
        assert not {'G1', 'G2'} & set(state)
        observed.append((state, env.step_count, env.get_available_actions(state),
                         env.transition(state, action(env, 'G2', 'T'), env.step_count)))
    assert observed[0] == observed[1]
    assert all(a['type'] != 'MemberOf' for a in env.actions_dict.values())


@pytest.mark.parametrize('budget,success,length,reward', [
    (1, False, 1, -1), (2, True, 2, 99), (3, True, 2, 99),
])
def test_training_greedy_and_bfs_agree_on_the_same_finite_horizon(budget, success, length, reward):
    env = environment([('S', 'A'), ('A', 'T')], budget=budget)
    agent = QLearningAgent(env, gamma=0.9, ep_start=0, ep_min=0, seed=42)
    row = agent.train(1)[0]
    before = (snapshot(env), deepcopy(agent.q_table), agent.rng.getstate(), agent.epsilon)
    result = agent.evaluate()
    reachable, path = check_reachability_bfs(env)
    assert result['success'] is success and reachable is success and row['success'] is success
    assert result['path_length'] == row['episode_length'] == length
    assert result['total_reward'] == row['episode_return'] == reward
    assert len(path) == (2 if success else 0)
    assert (snapshot(env), agent.q_table, agent.rng.getstate(), agent.epsilon) == before
    assert result['evaluation_epsilon'] == 0


def test_reported_return_is_undiscounted_and_evaluation_override_is_a_shorter_observation():
    env = environment([('S', 'A'), ('A', 'T')], budget=3)
    agent = QLearningAgent(env, alpha=1, gamma=0.9, ep_start=0, ep_min=0, seed=42)
    agent.train(2)
    assert agent.q_table[(frozenset({'S'}), action(env, 'S', 'A'))] == 89
    full = agent.evaluate()
    assert full['total_reward'] == agent.history[-1]['episode_return'] == 99
    before = (snapshot(env), deepcopy(agent.q_table), agent.rng.getstate())
    short = agent.evaluate(max_steps=1)
    assert short['success'] is False and short['termination_reason'] == 'max_steps'
    assert short['total_reward'] == -1 and short['path_length'] == 1
    assert env.max_steps == 3
    assert (snapshot(env), agent.q_table, agent.rng.getstate()) == before
