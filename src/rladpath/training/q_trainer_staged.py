"""Tabular Q-learning with a two-phase step-size coefficient (rl_goal_a_v4_t2_staged_v1).

Schedule 'staged-c5-50k-k1-150k-v1': one Q-table, one training loop, 200,000 episodes. The step of the n-th update of a
(decision state, action) pair inside episode e is

    alpha_coefficient_for_episode(e) / sqrt(n),    coefficient 0.5 for e = 1..50,000 (C5), 0.1 for e = 50,001..200,000 (K1)

n = lr_counts[(s, a)], the shared counter of the C5 configuration (counter_mode c5_shared): raised by every online and every
reverse-replay update before that update's step is computed, and read by count-based exploration as well.

The locked trainers (`q_trainer.train_q_learning`, `q_trainer_counted.train_counted`) are byte-locked and not edited. This
module re-implements exactly their c5_shared path (rng_protocol split-v1, count_based exploration, reverse episode replay),
as `q_trainer_hybrid` does; with the coefficient fixed at 0.5 for the first 50,000 episodes the table after episode 50,000 is
the C5 table bit for bit. At the phase boundary only the coefficient changes: the Q-table, the counters, the RNG objects,
epsilon and the telemetry are the same objects, never reset, re-seeded or reloaded. Checkpoint snapshots only read state.
"""
from __future__ import annotations

import collections
import copy
import math
import random
import statistics
import time

from rladpath.training.state_keys import decision_key

TRAINER_VERSION = 'staged-v1'
SCHEDULE = 'staged-c5-50k-k1-150k-v1'
PHASE_BOUNDARY = 50000                 # last episode of phase 1
TOTAL_EPISODES = 200000                # last episode of phase 2
PHASE1_COEFFICIENT = 0.5               # C5
PHASE2_COEFFICIENT = 0.1               # K1
END_REASONS = ('goal', 'terminal_failure', 'dead_end', 'horizon')


def _valid_episode(episode):
    return not isinstance(episode, bool) and isinstance(episode, int) and 1 <= episode <= TOTAL_EPISODES


def alpha_coefficient_for_episode(completed_episode):
    """Coefficient of every update made in the 1-based episode `completed_episode`: 0.5 for 1..50,000, 0.1 for 50,001..200,000."""
    if not _valid_episode(completed_episode):
        raise ValueError(f'episode must be an integer in 1..{TOTAL_EPISODES}')
    return PHASE1_COEFFICIENT if completed_episode <= PHASE_BOUNDARY else PHASE2_COEFFICIENT


def phase_of_episode(episode):
    """1 for episodes 1..50,000, 2 for 50,001..200,000."""
    if not _valid_episode(episode):
        raise ValueError(f'episode must be an integer in 1..{TOTAL_EPISODES}')
    return 1 if episode <= PHASE_BOUNDARY else 2


def _rate(coefficient, n):
    return coefficient / math.sqrt(n)


def alpha_telemetry(lr_counts, coefficient):
    """Distribution of the step each tried pair would get at its current count under `coefficient` (measurement only)."""
    counts = [n for n in lr_counts.values() if n > 0]
    alphas = [coefficient / math.sqrt(n) for n in counts]
    return {'alphaCoefficient': coefficient, 'pairs': len(counts), 'min': min(alphas) if alphas else None,
            'median': statistics.median(alphas) if alphas else None, 'max': max(alphas) if alphas else None,
            'countTotal': sum(counts), 'countMedian': statistics.median(counts) if counts else None,
            'countMax': max(counts) if counts else None}


def train_staged(env, seed, *, episodes, gamma, epsilon_start, epsilon_min, epsilon_decay, exploration='count_based',
                 reverse_episode_replay=True, reverse_replay_passes=1, state_representation='decision-v3',
                 checkpoint_episodes=(), checkpoint_observer=None, checkpoint_counters=False):
    """One model trained from `seed` for `episodes` (1..200,000) episodes of the staged schedule; returns (q_table, telemetry).

    checkpoint_observer(episode, q_table_copy, info) is called after the listed episodes (0 = before training). info holds
    measurement-only values (phase, coefficient, epsilon, update counts, step-size distribution, coverage); with
    checkpoint_counters it also holds copies of the counters and the identities of the live objects (tests)."""
    if isinstance(episodes, bool) or not isinstance(episodes, int) or not 1 <= episodes <= TOTAL_EPISODES:
        raise ValueError(f'episodes must be an integer in 1..{TOTAL_EPISODES}')
    if exploration != 'count_based':
        raise ValueError('only count_based exploration is implemented')
    if type(reverse_episode_replay) is not bool:
        raise ValueError('reverse_episode_replay must be boolean')
    if not 0 <= gamma <= 1:
        raise ValueError('Invalid gamma')
    if not 0 <= epsilon_min <= epsilon_start <= 1 or not 0 < epsilon_decay <= 1:
        raise ValueError('Invalid epsilon schedule')
    checkpoints = set(checkpoint_episodes or ())
    if checkpoints and checkpoint_observer is None:
        raise ValueError('checkpoint_observer is required when checkpoint_episodes are configured')

    lr_counts = collections.Counter()
    exploration_counts = lr_counts                      # c5_shared: one counter for exploration and the step size
    action_trials = collections.Counter()
    state_visits = collections.Counter()
    ends = collections.Counter()
    q_table = {}
    totals = {'environment_steps': 0, 'online_q_updates': 0, 'replay_q_updates': 0}
    phase_updates = {1: 0, 2: 0}

    # split-v1 streams, created once, in the locked trainer's order; never re-created or re-seeded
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

    def observe(done_episodes, coefficient):
        info = {'episode': done_episodes, 'phase': phase_of_episode(done_episodes) if done_episodes else 1,
                'alphaCoefficient': coefficient, 'epsilon': epsilon,
                'updates': {'online': totals['online_q_updates'], 'replay': totals['replay_q_updates'],
                            'phase1': phase_updates[1], 'phase2': phase_updates[2]},
                'alpha': alpha_telemetry(lr_counts, coefficient), 'visitedStates': len(state_visits),
                'triedPairs': sum(1 for n in action_trials.values() if n > 0),
                'elapsedSeconds': time.perf_counter() - started}
        if checkpoint_counters:
            info['counters'] = {'lr_counts': dict(lr_counts), 'action_trials': dict(action_trials)}
            info['objects'] = {'q_table': id(q_table), 'lr_counts': id(lr_counts), 'exploration_counts': id(exploration_counts),
                               'rng': (id(choice_rng), id(outcome_rng), id(rng))}
        checkpoint_observer(done_episodes, copy.deepcopy(q_table), info)

    if 0 in checkpoints:
        observe(0, PHASE1_COEFFICIENT)
    for episode in range(episodes):
        number = episode + 1
        coefficient = alpha_coefficient_for_episode(number)
        phase = 1 if number <= PHASE_BOUNDARY else 2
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
            rate = _rate(coefficient, lr_counts[(s_key, action)])
            if done or not legal_prime:
                target = reward
            else:
                next_row = row(sp_key, legal_prime)
                target = reward + gamma * max(next_row[a] for a in legal_prime)
            old = q_table[s_key][action]
            q_table[s_key][action] = old + rate * (target - old)
            totals['online_q_updates'] += 1
            phase_updates[phase] += 1

            state = next_state
            if done:
                reported = info.get('terminal_reason')
                reason = 'goal' if info.get('is_goal', False) else reported if reported in ('horizon', 'dead_end') else 'terminal_failure'
                break

        if reverse_episode_replay and transitions:
            for _ in range(max(1, reverse_replay_passes)):
                for s_k, act, rwd, sp_k, leg_p, dn in reversed(transitions):
                    lr_counts[(s_k, act)] += 1
                    rate = _rate(coefficient, lr_counts[(s_k, act)])
                    if dn or not leg_p:
                        target = rwd
                    else:
                        if sp_k not in q_table:
                            q_table[sp_k] = {a: 0.0 for a in leg_p}
                        target = rwd + gamma * max(q_table[sp_k].get(a, 0.0) for a in leg_p)
                    old = q_table[s_k][act]
                    q_table[s_k][act] = old + rate * (target - old)
                    totals['replay_q_updates'] += 1
                    phase_updates[phase] += 1

        epsilon = max(epsilon_min, epsilon * epsilon_decay)
        ends[reason] += 1
        if number in checkpoints:
            observe(number, coefficient)

    trained2 = max(0, episodes - PHASE_BOUNDARY)
    phases = [{'phase': 1, 'firstEpisode': 1, 'lastEpisode': PHASE_BOUNDARY, 'alphaCoefficient': PHASE1_COEFFICIENT,
               'episodesTrained': min(episodes, PHASE_BOUNDARY)},
              {'phase': 2, 'firstEpisode': PHASE_BOUNDARY + 1, 'lastEpisode': TOTAL_EPISODES, 'alphaCoefficient': PHASE2_COEFFICIENT,
               'episodesTrained': trained2}]
    final_coefficient = coefficient                     # the coefficient of the last trained episode
    telemetry = {'trainer_version': TRAINER_VERSION, 'counter_mode': 'c5_shared', 'seed': seed, 'schedule': SCHEDULE,
                 'episodes': episodes, 'phases': phases, 'phase_updates': dict(phase_updates), **totals,
                 'total_q_updates': totals['online_q_updates'] + totals['replay_q_updates'],
                 'episode_end_reasons': {r: ends[r] for r in END_REASONS}, 'training_seconds': time.perf_counter() - started,
                 'final_epsilon': epsilon, 'state_visits': state_visits, 'action_trials': action_trials, 'lr_counts': lr_counts,
                 'exploration_counts': exploration_counts, 'alpha': alpha_telemetry(lr_counts, final_coefficient)}
    return q_table, telemetry
