"""Tabular Q-learning with a count-dependent step-size schedule (rl_goal_a_v4_k4_hybrid_v1).

The locked trainers (`q_trainer.train_q_learning`, `q_trainer_counted.train_counted`) are byte-locked and are not edited. This
module re-implements exactly the path the C5 / K1 / Demo configurations use (rng_protocol split-v1, count_based exploration,
counter_mode c5_shared, reverse episode replay) and makes the step size a pure function of the schedule and the update count:

* schedule 'visit'            alpha / sqrt(n)                                  (C5: alpha 0.5, K1: alpha 0.1)
* schedule 'hybrid-c5-k1-v1'  hybrid_alpha(n, N0) = (0.1 + 0.4 / (1 + n / N0)) / sqrt(n)

n = lr_counts[(s, a)], the shared counter of the locked trainer: raised by every online and every reverse-replay update before
that update's step size is computed, and read by count-based exploration as well (c5_shared). With schedule 'visit' the RNG
draws, the action choices, the transitions and the table are those of the locked trainer (tested bit for bit). Checkpoint
snapshots and the returned counters only read state.
"""
from __future__ import annotations

import collections
import copy
import math
import random
import statistics
import time

from rladpath.training.state_keys import decision_key

TRAINER_VERSION = 'hybrid-v1'
SCHEDULE = 'hybrid-c5-k1-v1'
SCHEDULES = ('visit', SCHEDULE)
END_REASONS = ('goal', 'terminal_failure', 'dead_end', 'horizon')
NEAR_C5_COEFFICIENT = 0.45      # coefficient >= 0.45  <=>  n <= N0 / 7
NEAR_K1_COEFFICIENT = 0.14      # coefficient <= 0.14  <=>  n >= 9 N0


def hybrid_alpha(visit_count, transition_n0):
    """(0.1 + 0.4 / (1 + n / N0)) / sqrt(n) for an integer update count n >= 1 and a finite N0 > 0."""
    if isinstance(visit_count, bool) or not isinstance(visit_count, int) or visit_count < 1:
        raise ValueError('visit_count must be an integer >= 1')
    if isinstance(transition_n0, bool) or not isinstance(transition_n0, (int, float)) or not math.isfinite(transition_n0) \
            or transition_n0 <= 0:
        raise ValueError('transition_n0 must be a finite number > 0')
    return (0.1 + 0.4 / (1.0 + visit_count / transition_n0)) / math.sqrt(visit_count)


def _coefficient(n, n0):
    return 0.1 + 0.4 / (1.0 + n / n0)


def alpha_telemetry(lr_counts, schedule, transition_n0=None, alpha=None):
    """Distribution of the step size each tried pair would get at its final count (measurement only)."""
    counts = [n for n in lr_counts.values() if n > 0]
    if schedule == SCHEDULE:
        alphas = [hybrid_alpha(n, transition_n0) for n in counts]
        near_c5 = sum(1 for n in counts if _coefficient(n, transition_n0) >= NEAR_C5_COEFFICIENT)
        near_k1 = sum(1 for n in counts if _coefficient(n, transition_n0) <= NEAR_K1_COEFFICIENT)
    else:
        alphas = [alpha / math.sqrt(n) for n in counts]
        near_c5 = near_k1 = None
    return {'schedule': schedule, 'transitionN0': transition_n0, 'pairs': len(counts),
            'min': min(alphas) if alphas else None, 'median': statistics.median(alphas) if alphas else None,
            'max': max(alphas) if alphas else None, 'nearC5Pairs': near_c5, 'nearK1Pairs': near_k1,
            'countMedian': statistics.median(counts) if counts else None, 'countMax': max(counts) if counts else None}


def train_hybrid(env, seed, *, episodes, alpha, gamma, epsilon_start, epsilon_min, epsilon_decay, alpha_schedule,
                 transition_n0=None, exploration='count_based', reverse_episode_replay=True, reverse_replay_passes=1,
                 state_representation='decision-v3', checkpoint_episodes=(), checkpoint_observer=None):
    """One model trained from `seed`; returns (q_table, telemetry)."""
    if alpha_schedule not in SCHEDULES:
        raise ValueError(f'Invalid alpha_schedule: {alpha_schedule}')
    if alpha_schedule == SCHEDULE:
        if isinstance(transition_n0, bool) or not isinstance(transition_n0, (int, float)) or not math.isfinite(transition_n0) \
                or transition_n0 <= 0:
            raise ValueError('transition_n0 must be a finite number > 0')
    elif transition_n0 is not None or not 0 < alpha <= 1:
        raise ValueError("schedule 'visit' takes alpha in (0, 1] and no transition_n0")
    if exploration != 'count_based':
        raise ValueError('only count_based exploration is implemented')
    if type(reverse_episode_replay) is not bool:
        raise ValueError('reverse_episode_replay must be boolean')
    if episodes < 1 or not 0 <= gamma <= 1:
        raise ValueError('Invalid training budget/gamma')
    if not 0 <= epsilon_min <= epsilon_start <= 1 or not 0 < epsilon_decay <= 1:
        raise ValueError('Invalid epsilon schedule')
    checkpoints = set(checkpoint_episodes or ())
    if checkpoints and checkpoint_observer is None:
        raise ValueError('checkpoint_observer is required when checkpoint_episodes are configured')

    if alpha_schedule == SCHEDULE:
        def step(n):
            return hybrid_alpha(n, transition_n0)
    else:
        def step(n):
            return alpha / math.sqrt(n)

    lr_counts = collections.Counter()
    exploration_counts = lr_counts                      # c5_shared: one counter for exploration and the step size
    action_trials = collections.Counter()
    state_visits = collections.Counter()
    ends = collections.Counter()
    q_table = {}
    totals = {'environment_steps': 0, 'online_q_updates': 0, 'replay_q_updates': 0}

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

    if 0 in checkpoints:
        checkpoint_observer(0, copy.deepcopy(q_table), {})
    for episode in range(episodes):
        state = env.initial_state()
        reason = 'horizon'
        transitions = []
        for _ in range(env.max_steps):
            if env.is_goal(state):
                reason = 'goal'
                break
            legal = env.legal_actions(state)
            if not legal:
                reason = 'dead_end'
                break
            s_key = decision_key(state, env, state_representation)
            state_visits[s_key] += 1
            q = row(s_key, legal)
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

            next_state, reward, done, info = env.sampled_transition(state, action, rng=outcome_rng)
            totals['environment_steps'] += 1
            action_trials[(s_key, action)] += 1
            sp_key = decision_key(next_state, env, state_representation)
            legal_prime = env.legal_actions(next_state)
            transitions.append((s_key, action, reward, sp_key, legal_prime, done))

            lr_counts[(s_key, action)] += 1
            rate = step(lr_counts[(s_key, action)])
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
                reported = info.get('terminal_reason')
                reason = 'goal' if info.get('is_goal', False) else reported if reported in ('horizon', 'dead_end') else 'terminal_failure'
                break

        if reverse_episode_replay and transitions:
            for _ in range(max(1, reverse_replay_passes)):
                for s_k, act, rwd, sp_k, leg_p, dn in reversed(transitions):
                    lr_counts[(s_k, act)] += 1
                    rate = step(lr_counts[(s_k, act)])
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
        ends[reason] += 1
        if episode + 1 in checkpoints:
            checkpoint_observer(episode + 1, copy.deepcopy(q_table), {})

    telemetry = {'trainer_version': TRAINER_VERSION, 'counter_mode': 'c5_shared', 'seed': seed, 'alpha_schedule': alpha_schedule,
                 'transition_n0': transition_n0, **totals, 'total_q_updates': totals['online_q_updates'] + totals['replay_q_updates'],
                 'episode_end_reasons': {r: ends[r] for r in END_REASONS}, 'training_seconds': time.perf_counter() - started,
                 'state_visits': state_visits, 'action_trials': action_trials, 'lr_counts': lr_counts,
                 'exploration_counts': exploration_counts,
                 'alpha': alpha_telemetry(lr_counts, alpha_schedule, transition_n0, alpha)}
    return q_table, telemetry
