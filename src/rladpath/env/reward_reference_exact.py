"""Faster exact DP and exact policy evaluation for `ReferenceBaseEnv` (reward_reference_v1_base). Experimental, audit 2026-11-02.

Why (measured, outputs/reward_reference_v1/dp_h1_audit_*/profiling): at H = d* + 1 the locked solver
`adaptive_gate.solve_with_action_values` spends ~95% of its time in `AttackPathEnv.get_available_actions`. Every
`ReferenceBaseEnv.outcome(success=True)` calls `AttackPathEnv.transition`, which recomputes the available actions of the
current AND of the next AD state only to fill its `info`; its own cache holds 10 000 states and is full after a few seconds,
so each of the ~1 600 legal actions of a remaining-1 state pays two full scans (~0.6 ms each).

What is different here (and nothing else):
* `successor_ad` builds the next AD state of a LEGAL, successful action with the same three branches as the valid case of
  `AttackPathEnv.transition` (ADD_MEMBER -> added membership, KERBEROAST -> ticket, otherwise control of the target), without
  computing that `info`. Equal to `transition(...)[0]` on every checked state/action (tests/test_reward_reference_exact.py).
* `outcome` is `ReferenceBaseEnv.outcome` with that successor: same next state, same reward breakdown
  (`reward_reference.transition_reward`), same dead-end / horizon / goal rules, same `done`.
* `solve` is the locked solver's backward induction (same action order, same outcome order, same float expression
  `total += p * (reward + (0.0 if done else V(next)))`, same max and smallest-id tie-break, same `abandon` for a state with
  no legal action), so every value is bit-for-bit the one the locked solver would compute. Remaining-1 states use the same
  expression; because both outcomes are terminal there it reduces to Q1(s, a) = p*(99 or -1) + (1-p)*(-1), i.e.
  -1 + 100 * p_success(a) * [goal(next)], with no recursion and no legal-action lookup of the remaining-0 children.
* the deadline is checked at every new decision state, not every 256 states (the locked solver overran 900 s by 170-310 s).
  The smoke runner additionally runs the solve in a child process that is killed at the deadline.
* `keep_values=False` drops the per-action value dict of remaining-1 states (best action and value are kept), only to bound
  memory; the policy and every state value are unchanged.
No action is removed, no early stop is added, the policy set is the same; nothing here touches the locked files.
"""
from __future__ import annotations

from time import perf_counter

from rladpath.domain.security_state import SecurityAwareState
from rladpath.domain.state import ADState
from rladpath.env import reward_reference as rr


class Timeout(RuntimeError):
    """The computation ran out of time: an `inconclusive` result, never an MDP outcome."""


class TooManyStates(RuntimeError):
    pass


def successor_ad(base, ad, action_id):
    """Next AD state of a successful LEGAL action; same as the valid branch of `AttackPathEnv.transition(...)[0]`."""
    action = base.actions_dict[action_id]
    remaining = max(0, ad.remaining_steps - 1)
    kind = action.get('type')
    if kind == 'ADD_MEMBER':
        actor = action.get('actor', action['source'])
        return ADState(controlled_principals=ad.controlled_principals,
                       added_memberships=ad.added_memberships | {(actor, action['target'])},
                       obtained_tickets=ad.obtained_tickets, remaining_steps=remaining)
    if kind == 'KERBEROAST':
        return ADState(controlled_principals=ad.controlled_principals, added_memberships=ad.added_memberships,
                       obtained_tickets=ad.obtained_tickets | {action['target']}, remaining_steps=remaining)
    return ADState(controlled_principals=ad.controlled_principals | {action['target']},
                   added_memberships=ad.added_memberships, obtained_tickets=ad.obtained_tickets, remaining_steps=remaining)


def _check(env):
    if not isinstance(env, rr.ReferenceBaseEnv) or type(env).outcome is not rr.ReferenceBaseEnv.outcome:
        raise TypeError('reward_reference_exact supports ReferenceBaseEnv (base profile) only')


def outcome(env, state, action_id, success):
    """`ReferenceBaseEnv.outcome(state, action_id, success, False)` for a legal action, without the base env's info scans.

    Returns (next_state, reward, done, is_goal)."""
    ad = state.ad_state
    if success:
        next_ad = successor_ad(env.base_env, ad, action_id)
        failed = state.failed_actions
    else:
        next_ad = ADState(controlled_principals=ad.controlled_principals, added_memberships=ad.added_memberships,
                          obtained_tickets=ad.obtained_tickets, remaining_steps=max(0, ad.remaining_steps - 1))
        failed = state.failed_actions | {action_id}
    next_state = SecurityAwareState(ad_state=next_ad, alert_level=state.alert_level,
                                    remaining_risk_budget=state.remaining_risk_budget,
                                    failed_actions=frozenset(failed), observed_outcomes=frozenset())
    is_goal = env.base_env.is_goal(next_ad)
    horizon = not is_goal and next_ad.remaining_steps <= 0
    dead_end = not is_goal and not horizon and not env.legal_actions(next_state)
    reward = rr.transition_reward(env.reward_profile, action_taken=True, reached_goal=is_goal, action_succeeded=success,
                                  dead_end=dead_end, horizon_exhausted=horizon)['total']
    return next_state, reward, is_goal or horizon or dead_end, is_goal


def solve(env, deadline=None, max_states=2_000_000, keep_values=True, stats=None):
    """Exact finite-horizon DP; returns the same table shape as `adaptive_gate.solve_with_action_values`.

    `deadline` is an absolute perf_counter; past it `Timeout` is raised. `stats` (dict) receives counters."""
    _check(env)
    memo, table = {}, {}
    stats = {} if stats is None else stats
    stats.update(decision_states=0, last_step_states=0, actions_valued=0, recursive_outcomes=0)

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        if len(memo) >= max_states:
            raise TooManyStates(f'more than {max_states} states')
        if deadline is not None and perf_counter() > deadline:
            raise Timeout('deadline reached while solving the exact DP')
        values = {}
        last = state.ad_state.remaining_steps == 1
        for action_id in sorted(env.legal_actions(state)):
            total = 0.0
            for probability, success, _ in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                if last:  # both children are terminal (goal or horizon): no recursion, no legal-action lookup
                    goal = success and env.base_env.is_goal(successor_ad(env.base_env, state.ad_state, action_id))
                    reward = rr.transition_reward(env.reward_profile, action_taken=True, reached_goal=goal,
                                                  action_succeeded=success, horizon_exhausted=not goal)['total']
                    total += probability * (reward + 0.0)
                else:
                    nxt, reward, done, _ = outcome(env, state, action_id, success)
                    stats['recursive_outcomes'] += 1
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
        # terminal before any action: nothing to decide (the locked solver would ask the base env to step a finished
        # episode and raise); value 0 = no action, no reward
        key = env.decision_key(start)
        table[key] = {'best': None, 'value': 0.0, 'values': {}, 'terminal_at_start': True}
        return table
    value(start)
    return table


def evaluate(env, choose, deadline=None):
    """(return, goal probability, expected actions) of a memoryless deterministic policy; same rules as
    scripts/reward_reference_pilot.exact (None or an illegal choice = abandon)."""
    _check(env)
    memo = {}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        if deadline is not None and perf_counter() > deadline:
            raise Timeout('deadline reached during exact evaluation')
        action_id = choose(state)
        if action_id is None or action_id not in env.legal_actions(state):
            memo[key] = (env.abandon(state)[0], 0.0, 0.0)
            return memo[key]
        total = goal = actions = 0.0
        for probability, success, _ in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, is_goal = outcome(env, state, action_id, success)
            v, g, n = (0.0, 1.0 if is_goal else 0.0, 0.0) if done else value(nxt)
            total += probability * (reward + v)
            goal += probability * g
            actions += probability * (1.0 + n)
        memo[key] = (total, goal, actions)
        return memo[key]

    return value(env.initial_state())
