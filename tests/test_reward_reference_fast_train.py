"""reward_reference_fast_train.FastTrainEnv must be GoalFilteredEnv(env) for the trainer, bit for bit.

Old path: env/goal_filter.GoalFilteredEnv(env) whose sampled_transition is ReferenceBaseEnv.sampled_transition (through the
locked AttackPathEnv.transition). Compared: ordered offered lists and filter stats; every sampled transition (next state,
reward, done, the whole info dict, decision key, RNG state after the draw); both forced outcomes; and whole training runs
with the same seed through the locked v23.train / q_trainer (Q-table, tried pairs, trace metrics, checkpoint Q-tables).
"""
import random
from collections import Counter

import pytest

from rladpath.env import reward_reference_fast_train as ft
from rladpath.env.goal_filter import GoalFilteredEnv
from rladpath.experiment_v2 import v23
from test_legal_cache import states, tasks
from test_reward_reference_exact import envs, hand_env, U, T, X, Y

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.05, 'epsilon_decay': 0.999,
      'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}  # plan r3 q_learning


def privileged(env, ad):
    groups = {g for _, g in ad.added_memberships} | set(ad.controlled_principals)
    return any(str(g).endswith(('-512', '-544')) for g in groups)


def compare_transitions(env, sample, cover):
    old, new = GoalFilteredEnv(env), ft.FastTrainEnv(env)
    for i, state in enumerate(sample):
        assert new.legal_actions(state) == old.legal_actions(state)
        if env.is_goal(state) or state.ad_state.remaining_steps <= 0:
            continue
        cover['privileged_states'] += privileged(env, state.ad_state)
        for action_id in env.legal_actions(state):
            r_old, r_new = random.Random(i * 7919 + len(action_id)), None
            r_new = random.Random()
            r_new.setstate(r_old.getstate())
            a = old.sampled_transition(state, action_id, r_old)
            b = new.sampled_transition(state, action_id, r_new)
            assert b == a
            assert r_new.getstate() == r_old.getstate()
            assert env.decision_key(b[0]) == env.decision_key(a[0])
            for success in (True, False):
                assert ft.outcome(env, state, action_id, success) == env.outcome(state, action_id, success, False)
                info = env.outcome(state, action_id, success, False)[3]
                cover['success' if success else 'failure'] += 1
                cover[info['terminal_reason'] or 'continue'] += 1
                if info['is_goal']:
                    cover['goal_last_step' if state.ad_state.remaining_steps == 1 else 'goal_early'] += 1
            row = env.actions_dict[action_id]
            cover['capability:' + str(row.get('capability'))] += 1
            if not env.get_action_params(action_id).retryable:
                cover['non_retryable'] += 1
            if state.failed_actions:
                cover['state_with_failed_action'] += 1
            cover['transitions'] += 1
    assert new.stats == old.stats


def test_offered_lists_stats_and_sampled_transitions_are_identical():
    cover = Counter()
    for env in envs((1, 2, 3, 4, 5), range(8)):
        compare_transitions(env, states(env, limit=300), cover)
    assert cover['transitions'] > 2000
    for case in ('success', 'failure', 'goal', 'horizon', 'dead_end', 'continue', 'goal_early', 'goal_last_step',
                 'state_with_failed_action'):
        assert cover[case] > 0, case


def test_hand_cases_retry_dead_end_last_step_no_action():
    cover = Counter()
    for edges, horizon, target in (([(U, T, 'ACLCapability', 'GenericAll')], 3, T),          # retry after failure
                                   ([(U, T, 'ACLCapability', 'WriteDacl')], 2, T),           # non-retryable -> dead end
                                   ([(U, T, 'ACLCapability', 'WriteOwner')], 2, T),
                                   ([(U, X, 'ACLCapability', 'GenericAll'), (X, T, 'ACLCapability', 'GenericAll')], 2, T),
                                   ([(X, T, 'ACLCapability', 'GenericAll')], 3, T),          # no action at the start
                                   ([(U, T, 'ACLCapability', 'GenericAll')], 3, U)):         # goal at the start
        env = hand_env(edges, horizon, target=target)
        compare_transitions(env, states(env, limit=100), cover)
        assert_training_identical(env, seed=3, episodes=60)
    for case in ('capability:GenericAll', 'capability:WriteDacl', 'capability:WriteOwner', 'dead_end', 'goal_last_step',
                 'non_retryable', 'state_with_failed_action'):
        assert cover[case] > 0, case


def test_illegal_action_is_refused_the_same_way():
    env = next(e for e in envs((3,)) if e.legal_actions(e.initial_state()))
    with pytest.raises(ValueError):
        GoalFilteredEnv(env).sampled_transition(env.initial_state(), 'no-such-action', random.Random(0))
    with pytest.raises(ValueError):
        ft.FastTrainEnv(env).sampled_transition(env.initial_state(), 'no-such-action', random.Random(0))


def assert_training_identical(env, seed, episodes, checkpoints=()):
    seen = {'old': [], 'new': []}

    def keep(which):
        return lambda episode, q, info: seen[which].append((episode, q, info['q_table_size'], info['recorded_episodes']))

    old_env, new_env = GoalFilteredEnv(env), ft.FastTrainEnv(env)
    obs = {}
    if checkpoints:
        obs = {'checkpoints': checkpoints}
    q_old, tried_old, info_old = v23.train(old_env, seed, HP, episodes, on_checkpoint=keep('old') if checkpoints else None, **obs)
    q_new, tried_new, info_new = v23.train(new_env, seed, HP, episodes, on_checkpoint=keep('new') if checkpoints else None, **obs)
    assert q_new == q_old
    assert tried_new == tried_old
    drop = lambda d: {k: v for k, v in d.items() if k != 'training_seconds'}  # noqa: E731
    assert drop(info_new) == drop(info_old)
    assert new_env.stats == old_env.stats
    assert seen['new'] == seen['old']


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_training_with_the_same_seed_is_bit_identical(seed):
    trained = 0
    for env in envs((2, 3, 4), range(4)):
        if not env.legal_actions(env.initial_state()):
            continue
        assert_training_identical(env, seed, episodes=150, checkpoints=(50, 150))
        trained += 1
    assert trained > 5


def test_other_environments_are_refused():
    from test_legal_cache import CFG, P_MAX, TABLE
    from rladpath.experiment_v2 import v22
    graph, actions, task = next(tasks(0))
    with pytest.raises(TypeError):
        ft.FastTrainEnv(v22.make_env22(CFG, TABLE, P_MAX, graph, actions, task))
