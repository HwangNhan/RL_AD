"""Speed / memory benchmark helpers (plan speed_bench, approved 2026-11-03). Trains nothing, changes no artifact.

* deploy tables: decision key -> chosen action, extracted once from a frozen Q-table or DP table. `deploy_chooser` keeps the
  original choice rule: Q = greedy over the row, smallest id among ties (pilot_v22.q_chooser, whose row actions are legal
  for the key); DP = the stored best action (pilot_v22.dp_chooser). A key that is not in the table gets the q_chooser
  fallback (smallest legal id, None without a legal action) and is recorded as not covered. Equality with the original
  choosers is checked state by state by the benchmark, never assumed;
* clear_env_caches: empties the per-instance APPLICATION caches of one environment (legal_cache.fast_legal_actions' legal
  lists, AttackPathEnv's available-action and effective-privilege caches). The graph, its MemberOf index and the action
  parameters (filled at construction) are part of loading and are kept. Operating-system caches are not controlled;
* simulate: one episode with the exact evaluator's rules (rx.outcome; None or an illegal choice = abandon), success iff
  u < p_success with u drawn from the caller's RNG (common random numbers across policies). The policy call and the
  simulator are timed separately; the legality check belongs to the simulator.
"""
from __future__ import annotations

import time

from rladpath.env import reward_reference_exact as rx

MISSING = object()


def q_deploy_table(q_table):
    """{decision key: greedy action} over the non-empty rows; ties -> smallest id (as pilot_v22.q_chooser)."""
    table = {}
    for key, row in q_table.items():
        if row:
            best = max(row.values())
            table[key] = sorted(a for a, v in row.items() if v == best)[0]
    return table


def dp_deploy_table(dp):
    """{decision key: best action} of a DP table (reward_reference_exact / fast_eval shape); values dropped."""
    return {key: entry['best'] for key, entry in dp.items()}


def deploy_chooser(env, table, counter=None):
    def choose(state):
        key = env.decision_key(state)
        action = table.get(key, MISSING)
        if action is not MISSING:
            return action
        legal = env.legal_actions(state)
        if counter is not None:
            counter['fallback_states'].add(key)
        return sorted(legal)[0] if legal else None
    return choose


def clear_env_caches(env):
    env.__dict__.pop('_r3_legal_cache', None)
    env.base_env._effective_privs_cache.clear()
    env.base_env._available_actions_cache.clear()


def env_cache_sizes(env):
    return {'legal': len(env.__dict__.get('_r3_legal_cache', {})), 'available': len(env.base_env._available_actions_cache),
            'effective_privileges': len(env.base_env._effective_privs_cache)}


def simulate(env, choose, rng, clock=time.perf_counter_ns):
    """One episode from the start state. Returns return, goal, decisions, policy_ns, transition_ns, actions."""
    state = env.initial_state()
    total, goal, decisions, policy_ns, transition_ns, actions = 0.0, False, 0, 0, 0, []
    while True:
        t0 = clock()
        action = choose(state)
        policy_ns += clock() - t0
        decisions += 1
        t1 = clock()
        if action is None or action not in env.legal_actions(state):
            total += env.abandon(state)[0]
            transition_ns += clock() - t1
            break
        success = rng.random() < env.get_action_params(action).success_probability
        nxt, reward, done, is_goal = rx.outcome(env, state, action, success)
        transition_ns += clock() - t1
        actions.append(action)
        total += reward
        if done:
            goal = is_goal
            break
        state = nxt
    return {'return': total, 'goal': goal, 'decisions': decisions, 'policy_ns': policy_ns, 'transition_ns': transition_ns,
            'actions': actions}


def time_single(fn, arg, clock=time.perf_counter_ns):
    t0 = clock()
    result = fn(arg)
    return clock() - t0, result


def time_batch(fn, arg, repeats, clock=time.perf_counter_ns):
    """Mean nanoseconds per call over `repeats` back-to-back calls (a batch average, not one decision)."""
    t0 = clock()
    for _ in range(repeats):
        fn(arg)
    return (clock() - t0) / repeats


def percentile(values, q):
    """Nearest-rank percentile (q in 0..100) of a non-empty list."""
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * q // 100))
    return ordered[int(rank) - 1]
