"""td_repair_v1: q_trainer_counted (counter_mode 'c5_shared') plus three independent switches. Trainer version td-repair-v1.

With alpha_floor=None, reverse_replay_passes=1 and forced_min_trials=None this is q_trainer_counted.train_counted(...,
counter_mode='c5_shared') line for line: same RNG streams and draws, same choices, same updates, same Q-table
(tests/test_q_trainer_td_repair_v1.py). The switches:
* alpha_floor        - learning rate max(alpha_floor, alpha / sqrt(n)) for alpha_schedule 'visit' (online and replay updates);
* reverse_replay_passes - number of reverse replay passes over each finished episode (already a parameter of the old trainer);
* forced_min_trials  - BEHAVIOUR policy only: in a decision state, if some offered action (the training view's legal actions,
                       i.e. the goal-aware filter's offer) has fewer than forced_min_trials real trials, choose among the
                       offered actions with the smallest trial count, ties by the EXPLORATION stream (`{seed}:exploration:split-v1`);
                       no epsilon draw is made on that step. Once every offered action has >= forced_min_trials trials, the
                       step is exactly the C5 step. Greedy inference is unchanged (it never calls the trainer).
Measurement hooks (no RNG use): `checkpoints` + `on_checkpoint(episode, deep copy of Q)`, and `record_targets` (every TD target
per (state, action), kept in memory by the caller and never written). Nothing here reads a DP, a probability or a baseline.
"""
from __future__ import annotations

import collections
import copy
import math
import random
import time
from array import array

from rladpath.training.state_keys import decision_key

TRAINER_VERSION = 'td-repair-v1'


def rate_of(alpha, alpha_schedule, n, alpha_floor):
    rate = alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(n)
    return rate if alpha_floor is None else max(alpha_floor, rate)


def train_td_repair(env, seed, *, episodes, alpha, gamma, epsilon_start, epsilon_min, epsilon_decay, alpha_schedule='fixed',
                    exploration='count_based', reverse_episode_replay=False, reverse_replay_passes=1,
                    state_representation='decision-v3', alpha_floor=None, forced_min_trials=None,
                    checkpoints=(), on_checkpoint=None, record_targets=False):
    if alpha_schedule not in ('fixed', 'visit') or exploration not in ('count_based', 'epsilon_greedy'):
        raise ValueError('Invalid alpha_schedule / exploration')
    if type(reverse_episode_replay) is not bool:
        raise ValueError('reverse_episode_replay must be boolean')
    if episodes < 1 or not 0 < alpha <= 1 or not 0 <= gamma <= 1:
        raise ValueError('Invalid training budget/alpha/gamma')
    if not 0 <= epsilon_min <= epsilon_start <= 1 or not 0 < epsilon_decay <= 1:
        raise ValueError('Invalid epsilon schedule')
    if alpha_floor is not None and not 0 < alpha_floor <= 1:
        raise ValueError('Invalid alpha_floor')
    if forced_min_trials is not None and (type(forced_min_trials) is not int or forced_min_trials < 1):
        raise ValueError('Invalid forced_min_trials')

    lr_counts = collections.Counter()          # c5_shared: also the count_based exploration counter
    action_trials = collections.Counter()
    state_visits = collections.Counter()
    ends = collections.Counter()
    targets = collections.defaultdict(lambda: array('d')) if record_targets else None
    q_table = {}
    totals = {'environment_steps': 0, 'online_q_updates': 0, 'replay_q_updates': 0, 'episodes_completed': 0,
              'successful_episodes': 0, 'forced_choices': 0}
    episode_returns = []
    checkpoints = set(checkpoints)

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
            forced = False
            if forced_min_trials is not None:
                low = min(action_trials[(s_key, a)] for a in legal)
                if low < forced_min_trials:
                    action = rng.choice([a for a in legal if action_trials[(s_key, a)] == low])
                    forced = True
                    totals['forced_choices'] += 1
            if not forced:
                if exploration == 'count_based':
                    if rng.random() < epsilon:
                        low = min(lr_counts[(s_key, a)] for a in legal)
                        action = choice_rng.choice([a for a in legal if lr_counts[(s_key, a)] == low])
                    else:
                        best_q = max(q[a] for a in legal)
                        best = [a for a in legal if q[a] == best_q]
                        if len(best) > 1:
                            low = min(lr_counts[(s_key, a)] for a in best)
                            action = choice_rng.choice([a for a in best if lr_counts[(s_key, a)] == low])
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
            ep_return += reward
            sp_key = decision_key(next_state, env, state_representation)
            legal_prime = env.legal_actions(next_state)
            transitions.append((s_key, action, reward, sp_key, legal_prime, done))

            lr_counts[(s_key, action)] += 1
            rate = rate_of(alpha, alpha_schedule, lr_counts[(s_key, action)], alpha_floor)
            if done or not legal_prime:
                target = reward
            else:
                next_row = row(sp_key, legal_prime)
                target = reward + gamma * max(next_row[a] for a in legal_prime)
            if targets is not None:
                targets[(s_key, action)].append(target)
            old = q_table[s_key][action]
            q_table[s_key][action] = old + rate * (target - old)
            totals['online_q_updates'] += 1

            state = next_state
            if done:
                is_success = info.get('is_goal', False)
                reported = info.get('terminal_reason')
                reason = 'goal' if is_success else reported if reported in ('horizon', 'dead_end') else 'terminal_failure'
                break

        if reverse_episode_replay and transitions:
            for _ in range(max(1, reverse_replay_passes)):
                for s_k, act, rwd, sp_k, leg_p, dn in reversed(transitions):
                    lr_counts[(s_k, act)] += 1
                    rate = rate_of(alpha, alpha_schedule, lr_counts[(s_k, act)], alpha_floor)
                    if dn or not leg_p:
                        target = rwd
                    else:
                        if sp_k not in q_table:
                            q_table[sp_k] = {a: 0.0 for a in leg_p}
                        target = rwd + gamma * max(q_table[sp_k].get(a, 0.0) for a in leg_p)
                    if targets is not None:
                        targets[(s_k, act)].append(target)
                    old = q_table[s_k][act]
                    q_table[s_k][act] = old + rate * (target - old)
                    totals['replay_q_updates'] += 1

        epsilon = max(epsilon_min, epsilon * epsilon_decay)
        episode_returns.append(ep_return)
        ends[reason] += 1
        totals['episodes_completed'] += 1
        totals['successful_episodes'] += int(is_success)
        if on_checkpoint is not None and totals['episodes_completed'] in checkpoints:
            on_checkpoint(totals['episodes_completed'], copy.deepcopy(q_table),
                          {'decision_states_seen': len(state_visits), 'state_actions_tried': len(action_trials)})

    telemetry = {
        'trainer_version': TRAINER_VERSION, 'seed': seed, 'alpha_floor': alpha_floor, 'reverse_replay_passes': reverse_replay_passes,
        'forced_min_trials': forced_min_trials, **totals, 'total_q_updates': totals['online_q_updates'] + totals['replay_q_updates'],
        'episode_end_reasons': dict(ends), 'distinct_states_visited': len(state_visits), 'distinct_pairs_tried': len(action_trials),
        'state_visits_total': sum(state_visits.values()), 'action_trials_total': sum(action_trials.values()),
        'q_table_states': len(q_table), 'training_seconds': time.perf_counter() - started, 'episode_returns': episode_returns,
        'state_visits': state_visits, 'action_trials': action_trials, 'lr_counts': lr_counts, 'targets': targets,
    }
    return q_table, telemetry


def train(env, seed, hp, episodes, alpha_floor=None, reverse_replay_passes=None, forced_min_trials=None, **hooks):
    """hp = the C5 hyper-parameter dict; reverse_replay_passes overrides hp['reverse_replay_passes'] when given."""
    return train_td_repair(env, seed, episodes=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
                           epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], alpha_schedule=hp['alpha_schedule'],
                           exploration=hp['exploration'], reverse_episode_replay=hp['reverse_episode_replay'],
                           reverse_replay_passes=hp['reverse_replay_passes'] if reverse_replay_passes is None else reverse_replay_passes,
                           alpha_floor=alpha_floor, forced_min_trials=forced_min_trials, **hooks)
