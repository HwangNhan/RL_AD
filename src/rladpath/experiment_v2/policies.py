"""Policies, exact upper bound and the shared simulator for experiment V2.

Every method acts in the same SecurityAwareEnvV3 and is scored by the same simulator with common random numbers
(ActionIndexedRNG: draws are anchored to (eval seed, step, action id, outcome type)). Nothing here reads a Q-table
or reward to score another method.
"""
from __future__ import annotations

import heapq
import itertools
import math
import random
import statistics
from time import perf_counter
from typing import Any, Dict, List, Optional

from rladpath.evaluation.action_indexed_rng import ActionIndexedRNG
from rladpath.planning import plan, replay
from rladpath.training.q_trainer import train_q_learning


# ------------------------------------------------------------------------------------------------ weights
def dijkstra_weight(env, action_id, alert_level=0, lam=1.0, effort_weight=1.0):
    """w = effort + lam * (-ln(1 - p_detect)) - ln(p_success); non-negative and finite."""
    params = env.get_action_params(action_id)
    p_detect = min(0.999, env.detection_probability(action_id, alert_level))
    p_success = max(1e-6, params.success_probability)
    return effort_weight * params.effort_cost + lam * (-math.log(1.0 - p_detect)) - math.log(p_success)


# ------------------------------------------------------------------------------------------------ policies
class Policy:
    name = 'policy'

    def begin(self, seed: int):  # called before each simulated episode
        pass

    def act(self, state) -> Optional[str]:
        raise NotImplementedError

    def observe(self, action_id, info):
        pass


class StaticPath(Policy):
    """Follows a precomputed action list. A failed retryable action is retried; a failed non-retryable one stops."""

    def __init__(self, env, path: Optional[List[str]], name):
        self.env, self.path, self.name = env, list(path or []), name
        self.index, self.stopped = 0, path is None

    def begin(self, seed):
        self.index, self.stopped = 0, not self.path

    def act(self, state):
        if self.stopped or self.index >= len(self.path):
            return None
        action_id = self.path[self.index]
        return action_id if action_id in self.env.legal_actions(state) else None

    def observe(self, action_id, info):
        if info.get('success'):
            self.index += 1
        elif not self.env.get_action_params(action_id).retryable:
            self.stopped = True


def static_hop_path(env, max_states=20000, max_seconds=30):
    """Fewest-action path (every action costs 1). A route reference for reachability, not a compared method."""
    return plan(env.base_env, 'dijkstra', max_states=max_states, max_seconds=max_seconds)


def static_dijkstra_path(env, lam=1.0, effort_weight=1.0, max_states=20000, max_seconds=30):
    costs = {'version': 'v2-risk-weight', 'units': 'effort + lam*detect + success cost',
             'by_action': {a: dijkstra_weight(env, a, 0, lam, effort_weight) for a in env.action_ids}}
    return plan(env.base_env, 'dijkstra', cost_config=costs, max_states=max_states, max_seconds=max_seconds)


def dijkstra_first_action(env, state, lam=1.0, effort_weight=1.0, observe_alert=True, max_nodes=200000):
    """Cheapest expected-success path from the current AD state; returns the first action or None."""
    base = env.base_env
    failed = {a for a in state.failed_actions if not env.get_action_params(a).retryable}
    alert = state.alert_level if observe_alert else 0
    counter = itertools.count()
    heap = [(0.0, next(counter), state.ad_state, None)]
    best = {state.ad_state: 0.0}
    nodes = 0
    while heap:
        cost, _, ad, first = heapq.heappop(heap)
        if cost > best.get(ad, math.inf):
            continue
        if base.is_goal(ad):
            return first
        nodes += 1
        if nodes > max_nodes or ad.remaining_steps <= 0:
            continue
        depth = env.max_steps - ad.remaining_steps
        for action_id in base.get_available_actions(ad):
            if action_id in failed:
                continue
            nxt = base.transition(ad, action_id, depth)[0]
            new_cost = cost + dijkstra_weight(env, action_id, alert, lam, effort_weight)
            if new_cost < best.get(nxt, math.inf):
                best[nxt] = new_cost
                heapq.heappush(heap, (new_cost, next(counter), nxt, first if first is not None else action_id))
    return None


class ReplanDijkstra(Policy):
    """Re-plans from the current state at every decision (so after each failure or state change)."""
    name = 'dijkstra_replan'

    def __init__(self, env, lam=1.0, effort_weight=1.0, observe_alert=True):
        self.env, self.lam, self.effort_weight, self.observe_alert = env, lam, effort_weight, observe_alert
        self.cache = {}

    def act(self, state):
        key = (self.env.decision_key(state), state.alert_level if self.observe_alert else 0)
        if key not in self.cache:
            self.cache[key] = dijkstra_first_action(self.env, state, self.lam, self.effort_weight, self.observe_alert)
        action_id = self.cache[key]
        return action_id if action_id in self.env.legal_actions(state) else None


class QPolicy(Policy):
    """Greedy policy over a frozen Q-table; unseen states use a deterministic seeded random fallback (counted)."""
    name = 'q_learning'

    def __init__(self, env, q_table):
        self.env, self.q = env, q_table
        self.hits = self.misses = 0
        self._rng = random.Random(0)

    def begin(self, seed):
        self._rng = random.Random(f'qfallback:{seed}')

    def act(self, state):
        legal = self.env.legal_actions(state)
        if not legal:
            return None
        row = self.q.get(self.env.decision_key(state), {})
        known = [a for a in legal if a in row]
        if known:
            self.hits += 1
            best = max(row[a] for a in known)
            return sorted(a for a in known if row[a] == best)[0]
        self.misses += 1
        return self._rng.choice(sorted(legal))


class TablePolicy(Policy):
    """Exact optimal policy from the DP (state key -> action)."""
    name = 'exact_dp'

    def __init__(self, env, table):
        self.env, self.table = env, table

    def act(self, state):
        return self.table.get(self.env.decision_key(state))


# ------------------------------------------------------------------------------------------------ exact DP
class TooLarge(RuntimeError):
    pass


def exact_dp(env, max_states=300000, deadline=None):
    """Backward induction over the finite-horizon MDP (every step lowers remaining_steps, so it is acyclic)."""
    memo, table = {}, {}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        if len(memo) >= max_states:
            raise TooLarge(f'more than {max_states} states')
        if deadline is not None and len(memo) % 256 == 0 and perf_counter() > deadline:
            raise TooLarge('deadline reached while solving the exact DP')
        best_value, best_action = -math.inf, None
        for action_id in sorted(env.legal_actions(state)):
            total = 0.0
            for probability, success, detected in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                nxt, reward, done, _ = env.outcome(state, action_id, success, detected)
                total += probability * (reward + (0.0 if done else value(nxt)))
            if total > best_value:
                best_value, best_action = total, action_id
        if best_action is None:
            best_value = env.abandon(state)[0]
        memo[key] = best_value
        table[key] = best_action
        return best_value

    initial = env.initial_state()
    v0 = value(initial)
    return {'value': v0, 'states': len(memo), 'table': table}


# ------------------------------------------------------------------------------------------------ simulator
def run_episode(env, policy: Policy, eval_seed: int) -> Dict[str, Any]:
    rng = ActionIndexedRNG(eval_seed)
    policy.begin(eval_seed)
    state = env.initial_state()
    total, detections, steps, goal, blocked, abandoned = 0.0, 0, 0, False, False, False
    trace = []
    for _ in range(env.max_steps):
        action_id = policy.act(state)
        if action_id is None or action_id not in env.legal_actions(state):
            reward, _ = env.abandon(state)
            total += reward
            abandoned = True
            break
        state, reward, done, info = env.sampled_transition(state, action_id, rng)
        total += reward
        steps += 1
        detections += int(info['detected'])
        trace.append((action_id, info['success'], info['detected']))
        policy.observe(action_id, info)
        if done:
            goal, blocked = info['is_goal'], info['blocked']
            break
    else:
        total += env.abandon(state)[0]
        abandoned = True
    return {'return': total, 'goal': goal, 'blocked': blocked, 'detections': detections, 'steps': steps,
            'abandoned': abandoned, 'trace': trace}


def evaluate(env, policy: Policy, eval_seeds: List[int], keep_traces=False) -> Dict[str, Any]:
    started = perf_counter()
    rows = [run_episode(env, policy, s) for s in eval_seeds]
    n = len(rows)
    out = {'episodes': n, 'mean_return': statistics.fmean(r['return'] for r in rows),
           'goal_rate': sum(r['goal'] for r in rows) / n, 'blocked_rate': sum(r['blocked'] for r in rows) / n,
           'abandon_rate': sum(r['abandoned'] for r in rows) / n,
           'mean_detections': statistics.fmean(r['detections'] for r in rows),
           'mean_steps': statistics.fmean(r['steps'] for r in rows),
           'returns': [r['return'] for r in rows], 'eval_seconds': perf_counter() - started}
    if isinstance(policy, QPolicy):
        total = policy.hits + policy.misses
        out['q_table_hit_rate'] = policy.hits / total if total else None
    if keep_traces:
        out['traces'] = [r['trace'] for r in rows]
    return out


# ------------------------------------------------------------------------------------------------ Q-learning
def train_q(env, seed: int, hp: dict):
    started = perf_counter()
    q_table, trace = train_q_learning(
        env, [seed], episodes_per_seed=hp['episodes'], alpha=hp['alpha'], gamma=hp['gamma'],
        epsilon_start=hp['epsilon_start'], epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'],
        rng_protocol='split-v1', alpha_schedule=hp.get('alpha_schedule', 'fixed'), state_representation='decision-v3', exploration=hp['exploration'],
        reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp.get('reverse_replay_passes', 1))
    return q_table, {'training_seconds': perf_counter() - started, 'q_table_size': trace['q_table_size'],
                     'success_rate_final_100': trace['success_rate_final_100'],
                     'mean_return_final_100': trace['mean_return_final_100'],
                     'episode_returns': trace['episode_returns']}
