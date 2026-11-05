"""Faster exact evaluators for the pilot baselines of reward_reference_v1_base, and the filtered DP. Experimental, 2026-11-02.

Approved by the user 2026-11-02 (pilot H = d* + 1, plan r3). Same reason as reward_reference_exact: the old code paths call
`AttackPathEnv.transition`, which rescans the available actions of the current and the next AD state (cache full at 10 000);
at H = d* + 1 a remaining-1 state has up to ~2 900 legal actions. Every function here is the old one with that rescan
replaced by `reward_reference_exact.successor_ad` / `outcome` (tested equal), nothing else:

* `uniform_value`   = scripts/r3_filter_baseline.uniform_value: uniform over `offered(state)` (all of it, no sampling), same
                      float accumulation order; also returns the expected number of actions counted directly.
* `FastGoalFilter`  = env/goal_filter.GoalFilteredEnv.legal_actions: same offered lists (same order); `can_reach` uses the
                      successor function and does not memoise remaining-0 states (their answer is just `is_goal`).
* `replanner`       = scripts/reward_reference_pilot.replanner: same Dijkstra (sorted available actions, non-retryable failures
                      skipped, same weights, same heap tie-break counter, first action of the first goal popped), same
                      fallback (smallest legal id) and the same per-decision-key cache.
* `solve_offered`   = the locked solver run on a proxy whose `legal_actions` is `offered` (e.g. GoalFilteredEnv(env)): with
                      offered = env.legal_actions it is DP_full, with a FastGoalFilter it is DP_filtered (the optimum among
                      policies that only choose actions the Q-learner's filter offers). Transitions, rewards, dead ends and
                      the horizon are the unfiltered env's (as with the proxy). Same float expression and tie-break.
"""
from __future__ import annotations

import heapq
import itertools
import math
from time import perf_counter

from rladpath.env import reward_reference as rr
from rladpath.env import reward_reference_exact as rx

Timeout = rx.Timeout


def _last_step(env, state, action_id, success):
    """(reward, is_goal) of an outcome taken with one step left: both children are terminal."""
    goal = success and env.base_env.is_goal(rx.successor_ad(env.base_env, state.ad_state, action_id))
    reward = rr.transition_reward(env.reward_profile, action_taken=True, reached_goal=goal, action_succeeded=success,
                                  horizon_exhausted=not goal)['total']
    return reward, goal


def uniform_value(env, offered, deadline=None, record=None):
    """((expected return, goal probability), states, expected actions) of choosing uniformly among offered(state).

    Same recursion and float order as r3_filter_baseline.uniform_value; empty offer = abandon. `record` (dict) receives
    decision key -> tuple(offered) for every state evaluated (to compare action sets / choice probabilities)."""
    rx._check(env)
    memo = {}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        if deadline is not None and perf_counter() > deadline:
            raise Timeout('deadline reached during exact evaluation')
        choices = offered(state)
        if record is not None:
            record[key] = tuple(choices)
        if not choices:
            memo[key] = (env.abandon(state)[0], 0.0, 0.0)
            return memo[key]
        last = state.ad_state.remaining_steps == 1
        total, goal, actions = 0.0, 0.0, 0.0
        for action_id in choices:
            for probability, success, _ in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                if last:
                    reward, is_goal = _last_step(env, state, action_id, success)
                    done = True
                else:
                    nxt, reward, done, is_goal = rx.outcome(env, state, action_id, success)
                if done:
                    total += probability * reward
                    goal += probability * (1.0 if is_goal else 0.0)
                    actions += probability
                else:
                    v, g, n = value(nxt)
                    total += probability * (reward + v)
                    goal += probability * g
                    actions += probability * (1.0 + n)
        memo[key] = (total / len(choices), goal / len(choices), actions / len(choices))
        return memo[key]

    v, g, n = value(env.initial_state())
    return (v, g), len(memo), n


class FastGoalFilter:
    """`GoalFilteredEnv(env).legal_actions` without the base env's info rescans (same lists, same order)."""

    def __init__(self, env):
        self._env = env
        self._reach = {}
        self._useful = {}

    def can_reach(self, ad_state):
        base = self._env.base_env
        if ad_state.remaining_steps <= 0:
            return base.is_goal(ad_state)  # GoalFilteredEnv: goal -> True, else no steps left -> False
        cached = self._reach.get(ad_state)
        if cached is not None:
            return cached
        if base.is_goal(ad_state):
            result = True
        else:
            result = any(self.can_reach(rx.successor_ad(base, ad_state, a)) for a in base.get_available_actions(ad_state))
        self._reach[ad_state] = result
        return result

    def legal_actions(self, state):
        legal = self._env.legal_actions(state)
        base = self._env.base_env
        if state.ad_state.remaining_steps <= 0 or base.is_goal(state.ad_state):
            return legal
        useful = self._useful.get(state.ad_state)
        if useful is None:
            useful = self._useful[state.ad_state] = frozenset(
                a for a in base.get_available_actions(state.ad_state)
                if self.can_reach(rx.successor_ad(base, state.ad_state, a)))
        kept = [a for a in legal if a in useful]
        return kept if kept else legal


def replanner(env, weight, counter=None):
    """reward_reference_pilot.replanner with the successor function (same choices; tested state by state)."""
    base, cache = env.base_env, {}

    def choose(state):
        key = env.decision_key(state)
        if key in cache:
            return cache[key]
        cache[key] = plan_first(state)
        if cache[key] is None:
            legal = env.legal_actions(state)
            cache[key] = sorted(legal)[0] if legal else None
            if counter is not None and legal:
                counter['fallback_states'].add(key)
        return cache[key]

    def plan_first(state):
        failed = {a for a in state.failed_actions if not env.get_action_params(a).retryable}
        order = itertools.count()
        heap, best, found = [(0.0, next(order), state.ad_state, None)], {state.ad_state: 0.0}, None
        while heap:
            cost, _, ad, first = heapq.heappop(heap)
            if cost > best.get(ad, math.inf):
                continue
            if base.is_goal(ad) and first is not None:
                found = first
                break
            if ad.remaining_steps <= 0:
                continue
            for action_id in sorted(base.get_available_actions(ad)):
                if action_id in failed:
                    continue
                nxt = rx.successor_ad(base, ad, action_id)
                new = cost + weight(action_id)
                if new < best.get(nxt, math.inf):
                    best[nxt] = new
                    heapq.heappush(heap, (new, next(order), nxt, first if first is not None else action_id))
        return found

    return choose


def solve_offered(env, offered, deadline=None, max_states=2_000_000, keep_values=True, stats=None):
    """Exact DP over the actions `offered(state)`; transitions/rewards/terminals of the unfiltered env. Table as rx.solve."""
    rx._check(env)
    memo, table = {}, {}
    stats = {} if stats is None else stats
    stats.update(decision_states=0, last_step_states=0, actions_valued=0)

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        if len(memo) >= max_states:
            raise rx.TooManyStates(f'more than {max_states} states')
        if deadline is not None and perf_counter() > deadline:
            raise Timeout('deadline reached while solving the exact DP')
        values = {}
        last = state.ad_state.remaining_steps == 1
        for action_id in sorted(offered(state)):
            total = 0.0
            for probability, success, _ in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                if last:
                    reward, _ = _last_step(env, state, action_id, success)
                    total += probability * (reward + 0.0)
                else:
                    nxt, reward, done, _ = rx.outcome(env, state, action_id, success)
                    total += probability * (reward + (0.0 if done else value(nxt)))
            values[action_id] = total
        stats['actions_valued'] += len(values)
        if values:
            best = max(values.values())
            best_action = next(a for a in sorted(values) if values[a] == best)
        else:
            best, best_action = env.abandon(state)[0], None
        memo[key] = best
        table[key] = {'best': best_action, 'value': best, 'values': values if (keep_values or not last) else None}
        stats['decision_states'] += 1
        stats['last_step_states'] += last
        return best

    start = env.initial_state()
    if env.is_goal(start) or start.ad_state.remaining_steps <= 0:
        table[env.decision_key(start)] = {'best': None, 'value': 0.0, 'values': {}, 'terminal_at_start': True}
        return table
    value(start)
    return table
