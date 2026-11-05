"""Tabular Q-learning with separated telemetry counters (trainer version counted-v1).

`q_trainer.train_q_learning` (hash-locked by the V2.2 / V2.3 freezes, never edited) keeps ONE counter `visits[(s, a)]` that is
raised by every Q update, online AND reverse replay, and is read by three different things at once: the count_based exploration
choice, the `visit` learning-rate schedule and the trace field `training_interactions = sum(visits.values())`. With one replay pass
that field is about twice the number of real environment interactions, so it must not be reported as such.

This module re-implements the subset of that trainer the reward-reference configurations use (variant standard, rng_protocol
split-v1, exploration count_based or epsilon_greedy, alpha fixed or visit, reverse replay) with each counter named by its job:

* `lr_counts[(s, a)]`         - Q updates applied to the pair (online + replay); drives alpha / sqrt(n) for alpha_schedule visit;
* `exploration_counts[(s, a)]` - what count_based exploration reads:
    counter_mode 'c5_shared' -> the same object as lr_counts (exactly the locked trainer's behaviour, the C5 control);
    counter_mode 'trials'    -> real sampled transitions only (replay does not count) - ablation 1; under uniform replay it
                                is (1 + passes) x the shared counter's argmin-equivalent, so it trains the C5 table exactly;
    counter_mode 'lr_online' -> exploration as 'trials' AND lr_counts raised by online updates only: a replayed update of
                                (s, a) uses alpha / sqrt(online updates of (s, a) so far) - ablation 2 (changes learning);
* `action_trials[(s, a)]`     - real sampled transitions of the pair (== v23.CountingEnv.tried);
* `state_visits[s]`           - decisions taken in decision state s.

Telemetry totals: environment_steps (one per sampled transition, replay never adds), online_q_updates, replay_q_updates,
total_q_updates, episodes_started / episodes_completed / successful_episodes and the end reason of every episode
(goal, terminal_failure, dead_end, horizon). In counter_mode 'c5_shared' the RNG draws, the Q values and the table are those of the
locked trainer (golden tests: tests/test_q_trainer_counted.py).
"""
from __future__ import annotations

import collections
import math
import random
import time

from rladpath.training.state_keys import decision_key

TRAINER_VERSION = 'counted-v1'
COUNTER_MODES = ('c5_shared', 'trials', 'lr_online')
END_REASONS = ('goal', 'terminal_failure', 'dead_end', 'horizon')


def train_counted(env, seed, *, episodes, alpha, gamma, epsilon_start, epsilon_min, epsilon_decay, alpha_schedule='fixed',
                  exploration='count_based', reverse_episode_replay=False, reverse_replay_passes=1,
                  state_representation='decision-v3', counter_mode='c5_shared'):
    """One independent model trained from `seed`; returns (q_table, telemetry)."""
    if counter_mode not in COUNTER_MODES:
        raise ValueError(f'Invalid counter_mode: {counter_mode}')
    if alpha_schedule not in ('fixed', 'visit') or exploration not in ('count_based', 'epsilon_greedy'):
        raise ValueError('Invalid alpha_schedule / exploration')
    if type(reverse_episode_replay) is not bool:
        raise ValueError('reverse_episode_replay must be boolean')
    if episodes < 1 or not 0 < alpha <= 1 or not 0 <= gamma <= 1:
        raise ValueError('Invalid training budget/alpha/gamma')
    if not 0 <= epsilon_min <= epsilon_start <= 1 or not 0 < epsilon_decay <= 1:
        raise ValueError('Invalid epsilon schedule')

    lr_counts = collections.Counter()
    exploration_counts = lr_counts if counter_mode == 'c5_shared' else collections.Counter()
    action_trials = collections.Counter()
    state_visits = collections.Counter()
    ends = collections.Counter()
    q_table = {}
    totals = {'environment_steps': 0, 'online_q_updates': 0, 'replay_q_updates': 0, 'episodes_started': 0,
              'episodes_completed': 0, 'successful_episodes': 0}
    episode_returns, episode_successes = [], []

    # split-v1 streams, created in the locked trainer's order
    choice_rng = random.Random(f'{seed}:selection:split-v1')
    outcome_rng = random.Random(f'{seed}:outcome:split-v1')
    rng = random.Random(f'{seed}:exploration:split-v1')
    epsilon = epsilon_start
    started = time.perf_counter()

    def row(key, legal):
        if key not in q_table:
            q_table[key] = {a: 0.0 for a in legal}
        else:
            for a in legal:
                if a not in q_table[key]:
                    q_table[key][a] = 0.0
        return q_table[key]

    for _ in range(episodes):
        totals['episodes_started'] += 1
        state = env.initial_state()
        ep_return, is_success, reason = 0.0, False, 'horizon'
        transitions = []
        for _ in range(env.max_steps):
            if env.is_goal(state):
                is_success, reason = True, 'goal'
                break
            legal = env.legal_actions(state)
            if not legal:
                reason = 'dead_end'
                break
            s_key = decision_key(state, env, state_representation)
            state_visits[s_key] += 1
            q = row(s_key, legal)
            if exploration == 'count_based':
                if rng.random() < epsilon:
                    low = min(exploration_counts[(s_key, a)] for a in legal)
                    action = choice_rng.choice([a for a in legal if exploration_counts[(s_key, a)] == low])
                else:
                    best_q = max(q[a] for a in legal)
                    best = [a for a in legal if q[a] == best_q]
                    if len(best) > 1:
                        low = min(exploration_counts[(s_key, a)] for a in best)
                        action = choice_rng.choice([a for a in best if exploration_counts[(s_key, a)] == low])
                    else:
                        action = best[0]
            else:
                if rng.random() < epsilon:
                    action = choice_rng.choice(legal)
                else:
                    best_q = max(q[a] for a in legal)
                    action = choice_rng.choice([a for a in legal if q[a] == best_q])

            next_state, reward, done, info = env.sampled_transition(state, action, rng=outcome_rng)
            totals['environment_steps'] += 1
            action_trials[(s_key, action)] += 1
            if counter_mode != 'c5_shared':
                exploration_counts[(s_key, action)] += 1
            ep_return += reward
            sp_key = decision_key(next_state, env, state_representation)
            legal_prime = env.legal_actions(next_state)
            transitions.append((s_key, action, reward, sp_key, legal_prime, done))

            lr_counts[(s_key, action)] += 1
            rate = alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(lr_counts[(s_key, action)])
            if done or not legal_prime:
                target = reward
            else:
                next_row = row(sp_key, legal_prime)
                target = reward + gamma * max(next_row[a] for a in legal_prime)
            old = q_table[s_key][action]
            q_table[s_key][action] = old + rate * (target - old)
            totals['online_q_updates'] += 1

            state = next_state
            if done:
                is_success = info.get('is_goal', False)
                # the env's own terminal reason when it reports one (reward_reference: goal / horizon / dead_end)
                reported = info.get('terminal_reason')
                reason = 'goal' if is_success else reported if reported in ('horizon', 'dead_end') else 'terminal_failure'
                break

        if reverse_episode_replay and transitions:
            for _ in range(max(1, reverse_replay_passes)):
                for s_k, act, rwd, sp_k, leg_p, dn in reversed(transitions):
                    if counter_mode != 'lr_online':
                        lr_counts[(s_k, act)] += 1
                    rate = alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(lr_counts[(s_k, act)])
                    if dn or not leg_p:
                        target = rwd
                    else:
                        if sp_k not in q_table:
                            q_table[sp_k] = {a: 0.0 for a in leg_p}
                        target = rwd + gamma * max(q_table[sp_k].get(a, 0.0) for a in leg_p)
                    old = q_table[s_k][act]
                    q_table[s_k][act] = old + rate * (target - old)
                    totals['replay_q_updates'] += 1

        epsilon = max(epsilon_min, epsilon * epsilon_decay)
        episode_returns.append(ep_return)
        episode_successes.append(is_success)
        ends[reason] += 1
        totals['episodes_completed'] += 1
        totals['successful_episodes'] += int(is_success)

    telemetry = {
        'trainer_version': TRAINER_VERSION, 'counter_mode': counter_mode, 'seed': seed,
        **totals, 'total_q_updates': totals['online_q_updates'] + totals['replay_q_updates'],
        'episode_end_reasons': {r: ends[r] for r in END_REASONS},
        'distinct_states_visited': len(state_visits), 'state_visits_total': sum(state_visits.values()),
        'distinct_pairs_tried': len(action_trials), 'action_trials_total': sum(action_trials.values()),
        'q_table_states': len(q_table), 'training_seconds': time.perf_counter() - started,
        'episode_returns': episode_returns, 'episode_successes': episode_successes,
        'state_visits': state_visits, 'action_trials': action_trials, 'lr_counts': lr_counts,
        'exploration_counts': exploration_counts,
    }
    return q_table, telemetry


def train(env, seed, hp, episodes, counter_mode='c5_shared'):
    """Same keyword set as experiment_v2.v23.train (hp dict of the reward-reference plans)."""
    return train_counted(env, seed, episodes=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
                         epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], alpha_schedule=hp['alpha_schedule'],
                         exploration=hp['exploration'], reverse_episode_replay=hp['reverse_episode_replay'],
                         reverse_replay_passes=hp['reverse_replay_passes'], counter_mode=counter_mode)
