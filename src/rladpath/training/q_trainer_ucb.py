"""Tabular Q-learning with UCB action selection during training only (trainer version ucb-v1).

Everything except the training action choice is the C5 control (q_trainer_counted, counter_mode 'c5_shared', which reproduces
the locked q_trainer bit for bit): Q initialised to 0, alpha / sqrt(n) with n = Q updates of the pair (online + replay, the C5
`visit` schedule), gamma, reverse episode replay, decision-v3 keys, the env's own sampled_transition and split-v1 RNG streams.

Training choice at a decision state s (replaces count_based / epsilon-greedy entirely; no hidden epsilon):

    score(s, a) = Q(s, a) / VALUE_SCALE + beta * sqrt( ln(1 + N(s)) / (1 + N(s, a)) )

* N(s)    = real decisions already taken at s before this one;
* N(s, a) = real sampled transitions of (s, a) before this one;
* replay never raises N(s) or N(s, a); both are raised only after the transition was sampled;
* VALUE_SCALE = 100 is the locked value scale of the reward_reference_v1 base profile (goal reward 100), not a new reward;
* the bonus never enters the Q-table, the TD target or the stored policy; nothing about DP, Dijkstra, graph or goal distance is
  read here; the highest score wins and equal scores are broken by the split-v1 selection stream (`choice_rng`);
* beta = 0 is pure greedy on Q with the same random tie-break (all-zero Q -> uniform among legal actions).

The trained policy is evaluated as argmax_a Q(s, a) with the existing deterministic tie-break (pilot_v22.q_chooser): no bonus,
no counts, no preference for untried actions.
"""
from __future__ import annotations

import collections
import math
import random
import statistics
import time

from rladpath.training.state_keys import decision_key

TRAINER_VERSION = 'ucb-v1'
VALUE_SCALE = 100.0
BRANCHING_THRESHOLD = 2000  # telemetry only: "high-branching" decision states
END_REASONS = ('goal', 'terminal_failure', 'dead_end', 'horizon')


def check_beta(beta):
    if type(beta) not in (int, float) or not math.isfinite(beta) or beta < 0:
        raise ValueError(f'Invalid UCB beta: {beta!r} (a finite number >= 0)')
    return float(beta)


def ucb_bonus(beta, n_state, n_pair):
    """beta * sqrt(ln(1 + N(s)) / (1 + N(s, a)))."""
    return beta * math.sqrt(math.log(1 + n_state) / (1 + n_pair))


def ucb_score(q_value, beta, n_state, n_pair, scale=VALUE_SCALE):
    return q_value / scale + ucb_bonus(beta, n_state, n_pair)


def select_ucb(q_row, legal, beta, n_state, n_pair_of, choice_rng, scale=VALUE_SCALE):
    """Highest score among `legal`; ties -> choice_rng.choice over the tied actions in legal order (no draw for a single best)."""
    c = beta * math.sqrt(math.log(1 + n_state))
    best_score, tied = -math.inf, []
    for a in legal:
        s = q_row[a] / scale + c / math.sqrt(1 + n_pair_of(a))
        if s > best_score:
            best_score, tied = s, [a]
        elif s == best_score:
            tied.append(a)
    action = tied[0] if len(tied) == 1 else choice_rng.choice(tied)
    return action


def train_ucb(env, seed, *, episodes, beta, alpha=0.5, gamma=1.0, alpha_schedule='visit', reverse_episode_replay=True,
              reverse_replay_passes=1, state_representation='decision-v3', branching_threshold=BRANCHING_THRESHOLD):
    """One model trained from `seed` with UCB exploration; returns (q_table, telemetry)."""
    beta = check_beta(beta)
    if alpha_schedule not in ('fixed', 'visit'):
        raise ValueError('Invalid alpha_schedule')
    if type(reverse_episode_replay) is not bool:
        raise ValueError('reverse_episode_replay must be boolean')
    if episodes < 1 or not 0 < alpha <= 1 or not 0 <= gamma <= 1:
        raise ValueError('Invalid training budget/alpha/gamma')

    lr_counts = collections.Counter()  # C5 visit schedule: online + replay updates of the pair
    state_counts = collections.Counter()  # N(s): real decisions
    trial_counts = collections.Counter()  # N(s, a): real sampled transitions
    ends = collections.Counter()
    high_branching = {}  # key -> number of legal (training) actions, for states with >= branching_threshold
    q_table = {}
    totals = {'environment_steps': 0, 'online_q_updates': 0, 'replay_q_updates': 0, 'episodes_started': 0,
              'episodes_completed': 0, 'successful_episodes': 0, 'ucb_decisions': 0, 'bonus_driven_decisions': 0,
              'high_branching_decisions': 0}
    episode_returns, episode_successes = [], []

    # split-v1 streams, created in the locked trainer's order (the exploration stream is created and never drawn)
    choice_rng = random.Random(f'{seed}:selection:split-v1')
    outcome_rng = random.Random(f'{seed}:outcome:split-v1')
    random.Random(f'{seed}:exploration:split-v1')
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
            q = row(s_key, legal)
            n_state = state_counts[s_key]
            action = select_ucb(q, legal, beta, n_state, lambda a: trial_counts[(s_key, a)], choice_rng)
            totals['ucb_decisions'] += 1
            best_q = max(q[a] for a in legal)
            totals['bonus_driven_decisions'] += q[action] != best_q
            if len(legal) >= branching_threshold:
                high_branching[s_key] = len(legal)
                totals['high_branching_decisions'] += 1

            next_state, reward, done, info = env.sampled_transition(state, action, rng=outcome_rng)
            state_counts[s_key] += 1  # raised only after the real transition
            trial_counts[(s_key, action)] += 1
            totals['environment_steps'] += 1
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
                reported = info.get('terminal_reason')
                reason = 'goal' if is_success else reported if reported in ('horizon', 'dead_end') else 'terminal_failure'
                break

        if reverse_episode_replay and transitions:
            for _ in range(max(1, reverse_replay_passes)):
                for s_k, act, rwd, sp_k, leg_p, dn in reversed(transitions):
                    lr_counts[(s_k, act)] += 1  # learning rate only; N(s), N(s, a) untouched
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

        episode_returns.append(ep_return)
        episode_successes.append(is_success)
        ends[reason] += 1
        totals['episodes_completed'] += 1
        totals['successful_episodes'] += int(is_success)

    pair_counts = [trial_counts[(k, a)] for k in high_branching for a in q_table[k]]
    telemetry = {
        'trainer_version': TRAINER_VERSION, 'seed': seed, 'beta': beta, 'value_scale': VALUE_SCALE,
        **totals, 'total_q_updates': totals['online_q_updates'] + totals['replay_q_updates'],
        'episode_end_reasons': {r: ends[r] for r in END_REASONS},
        'distinct_states_visited': len(state_counts), 'state_visits_total': sum(state_counts.values()),
        'distinct_pairs_tried': len(trial_counts), 'action_trials_total': sum(trial_counts.values()),
        'branching_threshold': branching_threshold, 'high_branching_states': len(high_branching),
        'high_branching_pair_trials_min': min(pair_counts) if pair_counts else None,
        'high_branching_pair_trials_median': statistics.median(pair_counts) if pair_counts else None,
        'high_branching_pair_trials_max': max(pair_counts) if pair_counts else None,
        'high_branching_untried_actions': sum(n == 0 for n in pair_counts),
        'high_branching_actions_total': len(pair_counts),
        'q_table_states': len(q_table), 'training_seconds': time.perf_counter() - started,
        'episode_returns': episode_returns, 'episode_successes': episode_successes,
        'state_visits': state_counts, 'action_trials': trial_counts, 'lr_counts': lr_counts,
    }
    return q_table, telemetry


def train(env, seed, hp, episodes):
    """hp: {'beta', 'alpha', 'alpha_schedule', 'gamma', 'reverse_episode_replay', 'reverse_replay_passes'}."""
    return train_ucb(env, seed, episodes=episodes, beta=hp['beta'], alpha=hp['alpha'], gamma=hp['gamma'],
                     alpha_schedule=hp['alpha_schedule'], reverse_episode_replay=hp['reverse_episode_replay'],
                     reverse_replay_passes=hp['reverse_replay_passes'])
