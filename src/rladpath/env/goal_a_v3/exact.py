"""Finite-horizon exact policy evaluation with voluntary STOP."""

from time import perf_counter

from .model import STOP_ACTION_ID


class TooManyStates(RuntimeError):
    pass


def _compute(env, policy=None, *, max_states=3_000_000, deadline=None):
    memo, decisions = {}, {}
    stats = {'decision_states': 0, 'actions_valued': 0}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        if len(memo) >= max_states:
            raise TooManyStates('exact evaluation state limit exceeded')
        if deadline is not None and perf_counter() > deadline:
            raise TimeoutError('exact evaluation deadline exceeded')
        if state.detected or state.ad_state.remaining_steps <= 0 or env.is_goal(state):
            return (0.0, 0.0, 0.0, 0.0, 0.0)
        legal = env.real_legal_actions(state)
        if policy is None:
            choices = ([STOP_ACTION_ID] if env.can_stop(state) else []) + legal
        else:
            choice = policy(state)
            if choice is None and env.can_stop(state):
                choice = STOP_ACTION_ID
            if choice is None and not legal:
                choices = []
            elif choice not in env.legal_actions(state):
                raise ValueError(f'policy returned illegal action: {choice!r}')
            else:
                choices = [choice]
        best, best_action = None, None
        for action in choices:
            if env.is_stop_action(action):
                current = (0.0, 0.0, 0.0, 0.0, 1.0)
            else:
                acc = [0.0] * 5
                for probability, kind in env.outcome_distribution(state, action):
                    if not probability:
                        continue
                    nxt, reward, done, info = env.outcome(state, action, kind)
                    child = (0.0, 0.0, 0.0, 0.0, 0.0) if done else value(nxt)
                    acc[0] += probability * (reward + child[0])
                    acc[1] += probability * (float(info['is_goal']) + child[1])
                    acc[2] += probability * (float(info['detected']) + child[2])
                    acc[3] += probability * (1.0 + child[3])
                    acc[4] += probability * child[4]
                current = tuple(acc)
                stats['actions_valued'] += 1
            if best is None or current[0] > best[0]:
                best, best_action = current, action
        result = best if best is not None else (0.0, 0.0, 0.0, 0.0, 0.0)
        memo[key], decisions[key] = result, best_action
        stats['decision_states'] += 1
        return result

    def choose(state):
        value(state)
        return decisions.get(env.decision_key(state))

    result = value(env.initial_state())
    return {'value': result[0], 'return': result[0], 'p_goal': result[1], 'p_detected': result[2],
            'expected_real_actions': result[3], 'p_stop': result[4], 'choose': choose, 'stats': stats}


def solve(env, *, max_states=3_000_000, deadline=None):
    return _compute(env, max_states=max_states, deadline=deadline)


def evaluate(env, policy, *, max_states=3_000_000, deadline=None):
    return _compute(env, policy, max_states=max_states, deadline=deadline)
