"""Static baselines of the registered proposal (plan static_opponents, approved 2026-11-03: "chốt thay đối thủ chính").

The proposal registers one opponent: the static shortest path (Dijkstra, as BloodHound's allShortestPaths). It is computed ONCE on
the attack graph, then followed without re-planning. Here:

* `plan_static_path(env, weight, rng)`: Dijkstra over AD states from the initial state, successors by `rx.successor_ad`, actions
  `base.get_available_actions` (sorted; shuffled when an rng is given), strict improvement (`new < best`) so the first path found
  wins a tie, the first goal popped ends the search. weight = 1 -> fewest steps (`static_hop`); weight = -log p_success ->
  most probable path (`static_weighted`). The path is limited by the horizon through remaining_steps.
* `static_path_evaluate(env, path)`: exact (return, P(goal), expected actions) under the repo's StaticPath semantics
  (adaptive_gate.static_path_value): follow the path, retry an action that failed when it is retryable, stop (abandon) when a
  non-retryable action failed, the next path action is illegal or the path is exhausted (`on_break='stop'`); the variant
  `on_break='smallest_id'` keeps acting with the smallest legal id instead, like every other policy here. Same outcome
  function as the exact evaluator (`rx.outcome`), so values are comparable with the other baselines.
* `greedy_chooser(env, filt)`: one-step greedy. Among the actions the goal-reachability filter offers (same lists as the Q
  trainer's filter), take the highest immediate success probability; ties -> smallest id. No look-ahead beyond the filter.
"""
from __future__ import annotations

import heapq
import itertools
import math
from time import perf_counter

from rladpath.env import reward_reference_exact as rx


def hop_weight(_action_id):
    return 1.0


def probability_weight(env):
    return lambda a: -math.log(max(1e-12, env.get_action_params(a).success_probability))


def plan_static_path(env, weight, rng=None, deadline=None):
    """List of action ids from the initial state to the first goal popped, or None when no path fits in the horizon."""
    base = env.base_env
    start = env.initial_state().ad_state
    order = itertools.count()
    tie = (lambda: rng.random()) if rng is not None else (lambda: 0.0)
    heap, best = [(0.0, tie(), next(order), start, ())], {start: 0.0}
    while heap:
        cost, _, _, ad, path = heapq.heappop(heap)
        if deadline is not None and perf_counter() > deadline:
            raise rx.Timeout('deadline reached while planning a static path')
        if cost > best.get(ad, math.inf):
            continue
        if base.is_goal(ad) and path:
            return list(path)
        if ad.remaining_steps <= 0:
            continue
        actions = sorted(base.get_available_actions(ad))
        if rng is not None:
            rng.shuffle(actions)
        for action_id in actions:
            nxt = rx.successor_ad(base, ad, action_id)
            new = cost + weight(action_id)
            if new < best.get(nxt, math.inf):
                best[nxt] = new
                heapq.heappush(heap, (new, tie(), next(order), nxt, path + (action_id,)))
    return None


def static_path_evaluate(env, path, deadline=None, on_break='stop'):
    """(return, P(goal), expected actions) of following `path` once (see the module docstring for the semantics).

    on_break decides what happens when the path cannot continue (a non-retryable action failed, the next path action is illegal,
    or the path is exhausted):
    * 'stop'        - abandon with the env's abandon reward (adaptive_gate.static_path_value; favours the static baseline: it may
                      exceed the exact optimum, which never stops while an action is legal);
    * 'smallest_id' - keep acting with the smallest legal action id, the fallback of every other policy here (never above DP_full).
    """
    rx._check(env)
    if on_break not in ('stop', 'smallest_id'):
        raise ValueError(on_break)
    memo, tail = {}, {}

    def fallback(state):
        key = env.decision_key(state)
        if key in tail:
            return tail[key]
        legal = env.legal_actions(state)
        if not legal:
            tail[key] = (env.abandon(state)[0], 0.0, 0.0)
            return tail[key]
        if deadline is not None and perf_counter() > deadline:
            raise rx.Timeout('deadline reached during static path evaluation')
        action_id = sorted(legal)[0]
        total = goal = actions = 0.0
        for probability, success, _ in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, is_goal = rx.outcome(env, state, action_id, success)
            v, g, n = (0.0, 1.0 if is_goal else 0.0, 0.0) if done else fallback(nxt)
            total += probability * (reward + v)
            goal += probability * g
            actions += probability * (1.0 + n)
        tail[key] = (total, goal, actions)
        return tail[key]

    def broken(state):
        return (env.abandon(state)[0], 0.0, 0.0) if on_break == 'stop' else fallback(state)

    def value(state, index):
        action_id = path[index] if (path and index < len(path)) else None
        if action_id is None or action_id not in env.legal_actions(state):
            return broken(state)
        key = (env.decision_key(state), index)
        if key in memo:
            return memo[key]
        if deadline is not None and perf_counter() > deadline:
            raise rx.Timeout('deadline reached during static path evaluation')
        total = goal = actions = 0.0
        retryable = env.get_action_params(action_id).retryable
        for probability, success, _ in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, is_goal = rx.outcome(env, state, action_id, success)
            if done:
                v, g, n = 0.0, 1.0 if is_goal else 0.0, 0.0
            elif success:
                v, g, n = value(nxt, index + 1)
            elif retryable:
                v, g, n = value(nxt, index)
            else:
                v, g, n = broken(nxt)  # a non-retryable action failed
            total += probability * (reward + v)
            goal += probability * g
            actions += probability * (1.0 + n)
        memo[key] = (total, goal, actions)
        return memo[key]

    return value(env.initial_state(), 0)


def greedy_chooser(env, filt, counter=None):
    """Highest immediate success probability among the filter's offer; smallest id on ties; None without any legal action."""
    def choose(state):
        offered = filt.legal_actions(state)
        if not offered:
            return None
        best = max(env.get_action_params(a).success_probability for a in offered)
        return sorted(a for a in offered if env.get_action_params(a).success_probability == best)[0]
    return choose
