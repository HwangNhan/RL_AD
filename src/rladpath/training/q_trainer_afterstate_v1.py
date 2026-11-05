"""q_afterstate_v1: Q_hat(s, a) = B(s, z) + A(s, a), z = the structural effect class of action a (trainer version afterstate-v1).

z is built ONLY from the action's public description (type and target, or actor and target for ADD_MEMBER):
    ADD_MEMBER -> ('member', actor, target); KERBEROAST -> ('ticket', target); any other type -> ('control', target).
Together with the current state this is exactly the AD state a SUCCESS would lead to (the semantics of
AttackPathEnv.transition / reward_reference_exact.successor_ad), so actions of one class share the success successor. No manifest
probability, DP, baseline or remediation result is read. B is keyed by (decision_key(s), z): decision_key holds remaining_steps,
the failed edges and the detection flag, so states with different remaining_steps never share B.

B(s, z) is shared by the actions of a class; A(s, a) is a per-action residual, so actions of one class can still differ (their
failure / detection outcomes differ). One TD error per update, delta = target - Q_hat(s, a), with target = r at a terminal (goal,
detection, horizon, dead end) and r + gamma * max_a' Q_hat(s', a') otherwise:
    B(s, z) += rho * alpha_class * delta,   alpha_class  = alpha / sqrt(N(s, z))
    A(s, a) += (1 - rho) * alpha_action * delta, alpha_action = alpha / sqrt(N(s, a))
N(s, a) is the C5 shared counter (online + replay updates; also the count_based exploration counter) and N(s, z) counts the same
updates per class, so N(s, z) >= N(s, a), alpha_class <= alpha_action and the effective rate on Q_hat(s, a) never exceeds C5's.
Exploration, tie-breaks, RNG streams, replay and epsilon are those of q_trainer_counted (c5_shared). With rho = 0, B is never
written and the exported Q_hat table equals the C5 Q-table bit for bit (tests/test_q_trainer_afterstate_v1.py).
"""
from __future__ import annotations

import collections
import copy
import math
import random
import time

from rladpath.training.state_keys import decision_key

TRAINER_VERSION = 'afterstate-v1'


def effect_key(action):
    kind = action.get('type')
    if kind == 'ADD_MEMBER':
        return ('member', action.get('actor', action['source']), action['target'])
    if kind == 'KERBEROAST':
        return ('ticket', action['target'])
    return ('control', action['target'])


def train_afterstate(env, seed, *, episodes, alpha, gamma, epsilon_start, epsilon_min, epsilon_decay, rho, alpha_schedule='visit',
                     exploration='count_based', reverse_episode_replay=True, reverse_replay_passes=1,
                     state_representation='decision-v3', checkpoints=(), on_checkpoint=None):
    if not 0.0 <= rho <= 1.0:
        raise ValueError('rho must be in [0, 1]')
    if alpha_schedule not in ('fixed', 'visit') or exploration not in ('count_based', 'epsilon_greedy'):
        raise ValueError('Invalid alpha_schedule / exploration')
    if episodes < 1 or not 0 < alpha <= 1 or not 0 <= gamma <= 1:
        raise ValueError('Invalid training budget/alpha/gamma')
    if not 0 <= epsilon_min <= epsilon_start <= 1 or not 0 < epsilon_decay <= 1:
        raise ValueError('Invalid epsilon schedule')

    zkey = {a: effect_key(v) for a, v in env.actions_dict.items()}
    lr_counts = collections.Counter()
    class_counts = collections.Counter()
    action_trials = collections.Counter()
    state_visits = collections.Counter()
    ends = collections.Counter()
    A = {}
    B = {}
    totals = {'environment_steps': 0, 'online_q_updates': 0, 'replay_q_updates': 0, 'episodes_completed': 0,
              'successful_episodes': 0, 'rate_violations': 0}
    episode_returns = []
    checkpoints = set(checkpoints)

    choice_rng = random.Random(f'{seed}:selection:split-v1')
    outcome_rng = random.Random(f'{seed}:outcome:split-v1')
    rng = random.Random(f'{seed}:exploration:split-v1')
    epsilon = epsilon_start
    started = time.perf_counter()

    def row(key, legal):
        if key not in A:
            A[key] = {a: 0.0 for a in legal}
        else:
            for a in legal:
                if a not in A[key]:
                    A[key][a] = 0.0
        return A[key]

    def qhat(key, a):
        r = A.get(key)
        base = r.get(a, 0.0) if r is not None else 0.0
        b = B.get((key, zkey[a]))
        return base if b is None else b + base

    def rate(n):
        return alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(n)

    def update(s_k, act, target):
        z = zkey[act]
        lr_counts[(s_k, act)] += 1
        class_counts[(s_k, z)] += 1
        r_action = rate(lr_counts[(s_k, act)])
        if rho == 0.0:  # B is never written: exactly the C5 update
            old = A[s_k][act]
            A[s_k][act] = old + r_action * (target - old)
            return
        delta = target - qhat(s_k, act)
        r_class = rate(class_counts[(s_k, z)])
        a_b, a_a = rho * r_class, (1.0 - rho) * r_action
        if a_b + a_a > r_action * (1.0 + 1e-12):
            totals['rate_violations'] += 1
        B[(s_k, z)] = B.get((s_k, z), 0.0) + a_b * delta
        A[s_k][act] = A[s_k][act] + a_a * delta

    def export():
        return {s: {a: qhat(s, a) for a in r} for s, r in A.items()}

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
            row(s_key, legal)
            values = {a: qhat(s_key, a) for a in legal}
            if exploration == 'count_based':
                if rng.random() < epsilon:
                    low = min(lr_counts[(s_key, a)] for a in legal)
                    action = choice_rng.choice([a for a in legal if lr_counts[(s_key, a)] == low])
                else:
                    best_q = max(values[a] for a in legal)
                    best = [a for a in legal if values[a] == best_q]
                    if len(best) > 1:
                        low = min(lr_counts[(s_key, a)] for a in best)
                        action = choice_rng.choice([a for a in best if lr_counts[(s_key, a)] == low])
                    else:
                        action = best[0]
            else:
                if rng.random() < epsilon:
                    action = choice_rng.choice(legal)
                else:
                    best_q = max(values[a] for a in legal)
                    action = choice_rng.choice([a for a in legal if values[a] == best_q])

            next_state, reward, done, info = env.sampled_transition(state, action, rng=outcome_rng)
            totals['environment_steps'] += 1
            action_trials[(s_key, action)] += 1
            ep_return += reward
            sp_key = decision_key(next_state, env, state_representation)
            legal_prime = env.legal_actions(next_state)
            transitions.append((s_key, action, reward, sp_key, legal_prime, done))
            if done or not legal_prime:
                target = reward
            else:
                row(sp_key, legal_prime)
                target = reward + gamma * max(qhat(sp_key, a) for a in legal_prime)
            update(s_key, action, target)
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
                    if dn or not leg_p:
                        target = rwd
                    else:
                        if sp_k not in A:
                            A[sp_k] = {a: 0.0 for a in leg_p}
                        target = rwd + gamma * max(qhat(sp_k, a) for a in leg_p)
                    update(s_k, act, target)
                    totals['replay_q_updates'] += 1

        epsilon = max(epsilon_min, epsilon * epsilon_decay)
        episode_returns.append(ep_return)
        ends[reason] += 1
        totals['episodes_completed'] += 1
        totals['successful_episodes'] += int(is_success)
        if on_checkpoint is not None and totals['episodes_completed'] in checkpoints:
            on_checkpoint(totals['episodes_completed'], export(),
                          {'decision_states_seen': len(state_visits), 'state_actions_tried': len(action_trials),
                           'classes_updated': len(class_counts)})

    telemetry = {
        'trainer_version': TRAINER_VERSION, 'seed': seed, 'rho': rho, **totals,
        'total_q_updates': totals['online_q_updates'] + totals['replay_q_updates'], 'episode_end_reasons': dict(ends),
        'distinct_states_visited': len(state_visits), 'distinct_pairs_tried': len(action_trials), 'classes_updated': len(class_counts),
        'state_visits_total': sum(state_visits.values()), 'action_trials_total': sum(action_trials.values()),
        'q_table_states': len(A), 'training_seconds': time.perf_counter() - started, 'episode_returns': episode_returns,
        'state_visits': state_visits, 'action_trials': action_trials, 'lr_counts': lr_counts, 'class_counts': class_counts,
        'A': A, 'B': B, 'zkey': zkey,
    }
    return copy.copy(export()), telemetry


def train(env, seed, hp, episodes, rho, **hooks):
    return train_afterstate(env, seed, episodes=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
                            epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], rho=rho,
                            alpha_schedule=hp['alpha_schedule'], exploration=hp['exploration'],
                            reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'], **hooks)
