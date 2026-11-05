"""Probe (2026-11-02, r3 smoke check): distribution of the termination step under uniform-random policies at H = d* + 1.

    python scripts/r3_probes/rr_h1_termination_probe.py <pilot_plan_r3.yaml> <entry suffix> <out.json>

Independent of fast_eval.uniform_value's action counter: a separate recursion over reward_reference_exact.outcome returning, per
state, the probability of ending at each step count (goal / horizon / abandon). Used to check why random_in_filter and
random_unfiltered had identical expected actions in the smoke. Read-only; changes nothing.
"""
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_tuning import build, horizon_of  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env import reward_reference_exact as rx  # noqa: E402
from rladpath.env import reward_reference_fast_eval as fe  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)


def ending(env, offered):
    """state -> {(steps_taken, kind): probability}, kind in goal / horizon / abandon."""
    memo = {}

    def dist(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        choices = offered(state)
        out = {}
        if not choices:
            out[(0, 'abandon')] = 1.0
        for a in choices:
            w = 1.0 / len(choices)
            for p, success, _ in env.outcome_distribution(state, a):
                if p == 0.0:
                    continue
                nxt, _, done, goal = rx.outcome(env, state, a, success)
                if done:
                    k = (1, 'goal' if goal else 'horizon')
                    out[k] = out.get(k, 0.0) + w * p
                else:
                    for (n, kind), q in dist(nxt).items():
                        k = (n + 1, kind)
                        out[k] = out.get(k, 0.0) + w * p * q
        memo[key] = out
        return out

    return dist(env.initial_state()), len(memo)


def main():
    plan_path, suffix, out = sys.argv[1:4]
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    entry = next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + suffix))
    task = {'entry': entry, 'target': r3['target'], 'horizon': horizon_of(r3, entry) + plan['horizon_offset'],
            'goal_mode': r3['goal_mode']}
    result = {'entry': entry, 'horizon': task['horizon']}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        start = env.initial_state()
        filt = fe.FastGoalFilter(env)
        result['start_legal'] = sorted(env.legal_actions(start))
        result['start_offered'] = sorted(filt.legal_actions(start))
        for name, offered in (('random_in_filter', filt.legal_actions), ('random_unfiltered', env.legal_actions)):
            t0 = time.perf_counter()
            d, states = ending(env, offered)
            result[name] = {'states': states, 'seconds': round(time.perf_counter() - t0, 1),
                            'end': {f'{n}:{kind}': q for (n, kind), q in sorted(d.items())},
                            'goal_probability': sum(q for (_, kind), q in d.items() if kind == 'goal'),
                            'expected_actions': sum(n * q for (n, _), q in d.items()),
                            'total_probability': sum(d.values())}
            print(name, json.dumps(result[name]), flush=True)
    Path(out).write_text(json.dumps(result, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
