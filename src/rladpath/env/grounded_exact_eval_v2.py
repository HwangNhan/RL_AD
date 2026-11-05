"""Exact DP and exact policy evaluation for GroundedEnv (reward_profile_rigaki_goel_v1). Expectations, no sampling.

Q(s, a) = sum over the three outcomes (success, failure, detection) of p * (reward + V(next)), V(next) = 0 when `next` is
terminal (goal, detection, horizon, or no legal action). The float expression `total += p * (reward + child)` and the outcome
order are the same in `solve`, in `evaluate` and in `static_path_evaluate`, so a policy's evaluated return equals the DP value
of the same choices bit for bit (checked by the runner as an invariant within 1e-9).

States with one step left are not enumerated: every child is terminal there, so
Q1(ad, a) = ps * (+99 if the success reaches the goal else -1) + pf * (-1) + pd * (-51), and V1(ad, F) is the best Q1 among
the available actions not in F. At most H - 1 actions can have failed before the last step, so the best H values per AD state
are enough (`_top_last`); ties -> smallest action id, as everywhere else.

A deadline is a computation limit, not an MDP outcome: `Timeout` is raised and the caller records
reward_grounded_v2.solver_timeout (inconclusive).
"""
from __future__ import annotations

import heapq
from time import perf_counter

from rladpath.env import reward_grounded_v2 as rw
from rladpath.env.grounded_transition_v2 import GroundedEnv
from rladpath.env.reward_reference_exact import successor_ad


class Timeout(RuntimeError):
    pass


class TooManyStates(RuntimeError):
    pass


def check_env(env, expected_manifest_sha256=None):
    if not isinstance(env, GroundedEnv):
        raise TypeError('grounded_exact_eval_v2 supports GroundedEnv only')
    if expected_manifest_sha256 is not None and env.manifest_sha256 != expected_manifest_sha256:
        raise ValueError(f'env manifest {env.manifest_sha256} != expected {expected_manifest_sha256}')


def completes_goal(env, ad, action_id):
    """Does a SUCCESS of action_id from the non-goal AD state `ad` reach the goal?"""
    base = env.base_env
    if base.goal_mode == 'OBJECT_CONTROL':
        action = env.actions_dict[action_id]
        return action.get('type') not in ('ADD_MEMBER', 'KERBEROAST') and action['target'] == base.target_node
    return base.is_goal(successor_ad(base, ad, action_id))


def last_step_q(env, ad, action_id):
    p = env.get_action_params(action_id)
    total = 0.0
    for probability, reward in ((p.success_probability, rw.R_GOAL_STEP if completes_goal(env, ad, action_id) else rw.R_STEP),
                                (p.failure_probability, rw.R_STEP), (p.detection_probability, rw.R_DETECTED)):
        if probability == 0.0:
            continue
        total += probability * (reward + 0.0)
    return total


def solve(env, deadline=None, max_states=3_000_000, stats=None, expected_manifest_sha256=None):
    """Exact finite-horizon DP. Returns {'value', 'choose', 'stats'}; `choose(state)` is the DP policy (smallest-id ties)."""
    check_env(env, expected_manifest_sha256)
    memo, best, top = {}, {}, {}
    stats = {} if stats is None else stats
    stats.update(decision_states=0, last_step_ad_states=0, actions_valued=0, last_step_actions_valued=0)
    keep = env.max_steps

    def top_last(ad):
        cached = top.get(ad)
        if cached is None:
            if deadline is not None and perf_counter() > deadline:
                raise Timeout('deadline reached while solving the exact DP')
            available = env.available(ad)
            stats['last_step_actions_valued'] += len(available)
            cached = top[ad] = tuple(heapq.nsmallest(keep, ((-last_step_q(env, ad, a), a) for a in available)))
            stats['last_step_ad_states'] += 1
        return cached

    def last_value(state):
        if state.detected:
            return 0.0, None
        if len(state.failed_actions) >= keep:
            raise AssertionError('more failed actions than the horizon allows')
        for negative, action_id in top_last(state.ad_state):
            if action_id not in state.failed_actions:
                return -negative + 0.0, action_id
        return env.abandon(state)[0], None

    def child_value(nxt):
        remaining = nxt.ad_state.remaining_steps
        if nxt.detected or remaining <= 0:
            return 0.0
        if remaining == 1:
            return last_value(nxt)[0]
        return value(nxt)

    def value(state):
        key = env.decision_key(state)
        cached = memo.get(key)
        if cached is not None:
            return cached
        if len(memo) >= max_states:
            raise TooManyStates(f'more than {max_states} decision states')
        if deadline is not None and perf_counter() > deadline:
            raise Timeout('deadline reached while solving the exact DP')
        best_value, best_action = None, None
        for action_id in env.legal_actions(state):
            total = 0.0
            for probability, kind in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                if kind == 'detected':
                    total += probability * (rw.R_DETECTED + 0.0)
                    continue
                nxt = env.next_state(state, action_id, kind)
                goal = kind == 'success' and env.base_env.is_goal(nxt.ad_state)
                reward = rw.R_GOAL_STEP if goal else rw.R_STEP
                total += probability * (reward + (0.0 if goal else child_value(nxt)))
            stats['actions_valued'] += 1
            if best_value is None or total > best_value:
                best_value, best_action = total, action_id
        if best_value is None:
            best_value = env.abandon(state)[0]
        memo[key] = best_value
        best[key] = best_action
        stats['decision_states'] += 1
        return best_value

    def choose(state):
        if state.ad_state.remaining_steps == 1:
            return last_value(state)[1]
        key = env.decision_key(state)
        if key not in best:
            value(state)
        return best[key]

    start = env.initial_state()
    if env.is_goal(start) or start.ad_state.remaining_steps <= 0:
        return {'value': 0.0, 'choose': lambda s: None, 'stats': stats, 'terminal_at_start': True}
    start_value = child_value(start)
    return {'value': start_value, 'choose': choose, 'stats': stats}


def _evaluate(env, choose, deadline, path_mode=None):
    """Value function (return, P(goal), E[actions], P(detected)) of a policy, or of a static path when path_mode =
    (path, on_break): then value(state, index) follows path[index] and a broken path is handled by `broken`."""
    memo = {}
    fallback = _evaluate(env, smallest_id_chooser(env), deadline) if path_mode and path_mode[1] == 'fallback' else None

    def stop(state):
        return env.abandon(state)[0], 0.0, 0.0, 0.0

    def broken(state):
        if fallback is None or not env.legal_actions(state):
            return stop(state)
        return fallback(state)

    def value(state, index=None):
        key = (env.decision_key(state), index)
        if key in memo:
            return memo[key]
        if deadline is not None and perf_counter() > deadline:
            raise Timeout('deadline reached during exact evaluation')
        legal = env.legal_actions(state)
        if path_mode is None:
            action_id = choose(state) if legal else None
            if action_id is None or action_id not in legal:
                memo[key] = stop(state)
                return memo[key]
        else:
            path = path_mode[0]
            action_id = path[index] if index < len(path) else None
            if action_id is None or action_id not in legal:  # path exhausted or its next edge is not legal
                memo[key] = broken(state)
                return memo[key]
        total = goal = actions = detected = 0.0
        for probability, kind in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, info = env.outcome(state, action_id, kind)
            if done:
                v, g, n, d = 0.0, (1.0 if info['is_goal'] else 0.0), 0.0, (1.0 if info['detected'] else 0.0)
            elif path_mode is None:
                v, g, n, d = value(nxt)
            elif kind == 'success':
                v, g, n, d = value(nxt, index + 1)
            else:  # the path edge failed: it is masked now, the static path cannot continue
                v, g, n, d = broken(nxt)
            total += probability * (reward + v)
            goal += probability * g
            actions += probability * (1.0 + n)
            detected += probability * d
        memo[key] = (total, goal, actions, detected)
        return memo[key]

    return value


def _as_dict(result):
    total, goal, actions, detected = result
    return {'return': total, 'p_goal': goal, 'expected_actions': actions, 'p_detected': detected,
            'identity_error': abs(total - (rw.PROFILE['goal'] * goal + rw.PROFILE['detection'] * detected
                                           + rw.PROFILE['step'] * actions))}


def evaluate(env, choose, deadline=None, expected_manifest_sha256=None):
    """Exact (return, P(goal), E[actions], P(detected)) of a memoryless deterministic policy; None/illegal = stop (0)."""
    check_env(env, expected_manifest_sha256)
    return _as_dict(_evaluate(env, choose, deadline)(env.initial_state()))


def smallest_id_chooser(env):
    def choose(state):
        legal = env.legal_actions(state)
        return legal[0] if legal else None
    return choose


def static_path_evaluate(env, path, on_break='stop', deadline=None, expected_manifest_sha256=None):
    """Follow a static path once, no re-planning. A failed path edge is masked (no retry), so the path breaks:
    on_break 'stop' (main baseline) aborts with no further action; 'fallback' (secondary, reported apart) continues with the
    smallest legal action id. A path action that is not legal also breaks the path. Detection ends the episode."""
    check_env(env, expected_manifest_sha256)
    if on_break not in ('stop', 'fallback'):
        raise ValueError(on_break)
    if not path:
        return _as_dict((env.abandon(env.initial_state())[0], 0.0, 0.0, 0.0))
    value = _evaluate(env, None, deadline, path_mode=(list(path), on_break))
    return _as_dict(value(env.initial_state(), 0))
