"""Dyna-Q model-assisted RL (trainer version dyna-v1): q_trainer_counted (c5_shared) + planning on an EMPIRICAL model.

Real experience, exploration, tie-breaks, RNG streams, learning rate, replay and epsilon are exactly C5's; with planning_steps=0 the
Q-table is the C5 Q-table bit for bit (tests/test_q_trainer_dyna_v1.py).

Empirical model, learned only from real transitions the agent observed: for every tried (s, a) it counts each observed result
(next decision key, reward, done) and remembers the next state's legal actions as observed. Probabilities are those counts divided by
their sum; nothing reads a manifest probability, a DP, a baseline, an exact value or a remediation result.

Planning: after every real online update, `planning_steps` expected backups, each on a pair drawn uniformly (separate stream
`{seed}:planning:dyna-v1`) from the pairs actually observed:
    target = sum_o p_hat(o | s, a) * (r_o                                   if o is terminal (done) or has no legal action
                                      r_o + gamma * max_b Q(s'_o, b)         otherwise)
    Q(s, a) += alpha / sqrt(max(1, N(s, a))) * (target - Q(s, a))
N(s, a) is the C5 shared update counter; planning neither increments it nor touches the real RNG streams, so behaviour changes only
through Q. Failure keeps its semantics: its observed successor is the same AD state with the failed edge masked (part of the key).
"""
from __future__ import annotations

import collections
import copy
import math
import random
import time

from rladpath.training.state_keys import decision_key

TRAINER_VERSION = 'dyna-v1'


def expected_backup(results, value_of, gamma):
    """results: {(next_key, reward, done): (count, legal_tuple)}. Empirical expectation of the one-step target."""
    total = sum(c for c, _ in results.values())
    target = 0.0
    for (next_key, reward, done), (count, legal) in results.items():
        p = count / total
        target += p * (reward if (done or not legal) else reward + gamma * value_of(next_key))
    return target


def train_dyna(env, seed, *, episodes, alpha, gamma, epsilon_start, epsilon_min, epsilon_decay, alpha_schedule='visit',
               exploration='count_based', reverse_episode_replay=True, reverse_replay_passes=1, planning_steps=0,
               state_representation='decision-v3', checkpoints=(), on_checkpoint=None):
    if planning_steps < 0 or alpha_schedule not in ('fixed', 'visit') or exploration not in ('count_based', 'epsilon_greedy'):
        raise ValueError('Invalid planning_steps / alpha_schedule / exploration')
    if episodes < 1 or not 0 < alpha <= 1 or not 0 <= gamma <= 1:
        raise ValueError('Invalid training budget/alpha/gamma')
    if not 0 <= epsilon_min <= epsilon_start <= 1 or not 0 < epsilon_decay <= 1:
        raise ValueError('Invalid epsilon schedule')

    lr_counts = collections.Counter()
    action_trials = collections.Counter()
    state_visits = collections.Counter()
    ends = collections.Counter()
    q_table = {}
    model = {}                       # (s, a) -> {(next_key, reward, done): [count, legal_tuple]}
    observed = []                    # pairs in first-observation order (planning draws from here only)
    planned = collections.Counter()
    vmax = {}                        # s -> (best value, argmax) cache of max_b Q(s, b); missing = recompute
    totals = {'environment_steps': 0, 'online_q_updates': 0, 'replay_q_updates': 0, 'planning_backups': 0,
              'episodes_completed': 0, 'successful_episodes': 0}
    episode_returns = []
    checkpoints = set(checkpoints)

    choice_rng = random.Random(f'{seed}:selection:split-v1')
    outcome_rng = random.Random(f'{seed}:outcome:split-v1')
    rng = random.Random(f'{seed}:exploration:split-v1')
    plan_rng = random.Random(f'{seed}:planning:dyna-v1')
    epsilon = epsilon_start
    started = time.perf_counter()

    def row(key, legal):
        if key not in q_table:
            q_table[key] = {a: 0.0 for a in legal}
            vmax.pop(key, None)
        else:
            added = False
            for a in legal:
                if a not in q_table[key]:
                    q_table[key][a] = 0.0
                    added = True
            if added:
                vmax.pop(key, None)
        return q_table[key]

    def set_q(s, a, v):
        q_table[s][a] = v
        cached = vmax.get(s)
        if cached is None:
            return
        best, arg = cached
        if v >= best:
            vmax[s] = (v, a)
        elif a == arg:
            vmax.pop(s, None)

    def value_of(s):
        r = q_table.get(s)
        if not r:
            return 0.0
        cached = vmax.get(s)
        if cached is None:
            arg = max(r, key=r.get)
            cached = vmax[s] = (r[arg], arg)
        return cached[0]

    def lr(n):
        return alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(n)

    def plan():
        for _ in range(planning_steps):
            s, a = observed[plan_rng.randrange(len(observed))]
            target = expected_backup(model[(s, a)], value_of, gamma)
            old = q_table[s][a]
            set_q(s, a, old + lr(max(1, lr_counts[(s, a)])) * (target - old))
            planned[(s, a)] += 1
            totals['planning_backups'] += 1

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
            rate = lr(lr_counts[(s_key, action)])
            if done or not legal_prime:
                target = reward
            else:
                next_row = row(sp_key, legal_prime)
                target = reward + gamma * max(next_row[a] for a in legal_prime)
            old = q_table[s_key][action]
            set_q(s_key, action, old + rate * (target - old))
            totals['online_q_updates'] += 1

            if planning_steps:
                results = model.get((s_key, action))
                if results is None:
                    results = model[(s_key, action)] = {}
                    observed.append((s_key, action))
                k = (sp_key, reward, bool(done))
                if k in results:
                    results[k] = (results[k][0] + 1, results[k][1])
                else:
                    results[k] = (1, tuple(legal_prime))
                plan()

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
                    rate = lr(lr_counts[(s_k, act)])
                    if dn or not leg_p:
                        target = rwd
                    else:
                        if sp_k not in q_table:
                            q_table[sp_k] = {a: 0.0 for a in leg_p}
                            vmax.pop(sp_k, None)
                        target = rwd + gamma * max(q_table[sp_k].get(a, 0.0) for a in leg_p)
                    old = q_table[s_k][act]
                    set_q(s_k, act, old + rate * (target - old))
                    totals['replay_q_updates'] += 1

        epsilon = max(epsilon_min, epsilon * epsilon_decay)
        episode_returns.append(ep_return)
        ends[reason] += 1
        totals['episodes_completed'] += 1
        totals['successful_episodes'] += int(is_success)
        if on_checkpoint is not None and totals['episodes_completed'] in checkpoints:
            on_checkpoint(totals['episodes_completed'], copy.deepcopy(q_table),
                          {'decision_states_seen': len(state_visits), 'state_actions_tried': len(action_trials),
                           'model_pairs': len(observed), 'planning_backups': totals['planning_backups']})

    telemetry = {
        'trainer_version': TRAINER_VERSION, 'seed': seed, 'planning_steps': planning_steps, **totals,
        'total_q_updates': totals['online_q_updates'] + totals['replay_q_updates'], 'episode_end_reasons': dict(ends),
        'distinct_states_visited': len(state_visits), 'distinct_pairs_tried': len(action_trials), 'model_pairs': len(observed),
        'model_results': sum(len(v) for v in model.values()), 'state_visits_total': sum(state_visits.values()),
        'action_trials_total': sum(action_trials.values()), 'q_table_states': len(q_table),
        'training_seconds': time.perf_counter() - started, 'episode_returns': episode_returns,
        'state_visits': state_visits, 'action_trials': action_trials, 'lr_counts': lr_counts, 'model': model, 'planned': planned,
    }
    return q_table, telemetry


def train(env, seed, hp, episodes, planning_steps, **hooks):
    return train_dyna(env, seed, episodes=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
                      epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], alpha_schedule=hp['alpha_schedule'],
                      exploration=hp['exploration'], reverse_episode_replay=hp['reverse_episode_replay'],
                      reverse_replay_passes=hp['reverse_replay_passes'], planning_steps=planning_steps, **hooks)
