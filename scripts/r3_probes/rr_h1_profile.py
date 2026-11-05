"""Bounded profiling of the exact DP / exact evaluator of reward_reference_v1_base at H = d* + 1 (audit, not a pilot run).

    python scripts/r3_probes/rr_h1_profile.py <entry suffix, e.g. 1119> <seconds per stage> <out.json>

Stages (each stopped by its own deadline, nothing is written to any pilot folder):
1. action census of the remaining-1 decision states reached on the way (what the ~1 900 legal actions are);
2. cProfile of the locked solver `adaptive_gate.solve_with_action_values` (same call as the pilot runner);
3. cProfile of the pilot's exact evaluator (`reward_reference_pilot.exact`) for the fixed policy "smallest legal id";
4. base-env cache occupancy after the DP stage (AttackPathEnv keeps at most 10 000 available-action lists).
Same environment construction and speed-ups as scripts/reward_reference_pilot_h.py.
"""
from __future__ import annotations

import cProfile
import collections
import io
import json
import pstats
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

from r3_build_graph import peak_memory_mib  # noqa: E402
from r3_tuning import build, horizon_of  # noqa: E402
from reward_reference_pilot import exact  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env import reward_reference as rr  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import adaptive_gate as ag  # noqa: E402
from rladpath.experiment_v2 import v22  # noqa: E402

sys.setrecursionlimit(10_000)
PLAN = ROOT / 'outputs/reward_reference_v1/pilot_base_h1_20261101T172007Z/pilot_plan.yaml'


class Stop(RuntimeError):
    pass


class Counting:
    """Proxy: counts outcome / legal_actions calls and stops at the deadline. Dynamics are the wrapped env's."""

    def __init__(self, env, seconds):
        self._env, self._deadline = env, time.perf_counter() + seconds
        self.calls = collections.Counter()

    def __getattr__(self, name):
        return getattr(self._env, name)

    def legal_actions(self, state):
        self.calls['legal_actions'] += 1
        return self._env.legal_actions(state)

    def outcome_distribution(self, state, action_id):
        if time.perf_counter() > self._deadline:
            raise Stop
        self.calls['outcome_distribution'] += 1
        return self._env.outcome_distribution(state, action_id)

    def outcome(self, state, action_id, success, detected):
        self.calls['outcome_success' if success else 'outcome_failure'] += 1
        return self._env.outcome(state, action_id, success, detected)


def top(profile, n=25):
    stream = io.StringIO()
    stats = pstats.Stats(profile, stream=stream)
    stats.sort_stats('tottime').print_stats(n)
    rows = []
    for (path, line, name), (cc, nc, tt, ct, _) in sorted(stats.stats.items(), key=lambda kv: -kv[1][2])[:n]:
        rows.append({'function': f'{Path(path).name}:{line}:{name}', 'calls': nc, 'tottime': round(tt, 2), 'cumtime': round(ct, 2)})
    return rows


def census(env, seconds):
    """Walk successful outcomes layer by layer to the remaining-1 layer; describe the legal actions there."""
    deadline = time.perf_counter() + seconds
    start = env.initial_state()
    layer, seen = [start], set()
    while layer and layer[0].ad_state.remaining_steps > 1 and time.perf_counter() < deadline:
        nxt = []
        for state in layer:
            for action_id in env.legal_actions(state):
                for _, success, detected in env.outcome_distribution(state, action_id):
                    child, _, done, _ = env.outcome(state, action_id, success, detected)
                    key = env.decision_key(child)
                    if not done and key not in seen:
                        seen.add(key)
                        nxt.append(child)
        layer = nxt
    sizes, by_type, by_source, goal_actions, filtered = [], collections.Counter(), collections.Counter(), [], []
    wrapped = GoalFilteredEnv(env)
    for state in layer[:200]:
        legal = env.legal_actions(state)
        sizes.append(len(legal))
        for action_id in legal:
            row = env.actions_dict[action_id]
            by_type[f"{row['type']}/{row.get('capability')}"] += 1
            by_source[row['source']] += 1
        goal_actions.append(sum(1 for a in legal if env.actions_dict[a]['target'] == env.target_node
                                and env.actions_dict[a]['type'] not in ('ADD_MEMBER', 'KERBEROAST')))
        filtered.append(len(wrapped.legal_actions(state)))
    n = max(1, len(sizes))
    return {'remaining_1_states_found': len(layer), 'described': len(sizes), 'complete': time.perf_counter() < deadline,
            'legal_mean': round(sum(sizes) / n, 1), 'legal_max': max(sizes, default=0), 'legal_min': min(sizes, default=0),
            'filtered_mean': round(sum(filtered) / n, 1), 'actions_targeting_goal_mean': round(sum(goal_actions) / n, 2),
            'by_type': dict(by_type.most_common(12)),
            'top_sources': [{'source': s, 'type': env.base_env.G.nodes.get(s, {}).get('type'), 'actions': c}
                            for s, c in by_source.most_common(8)],
            'catalog_actions_in_slice': len(env.actions_dict)}


def main():
    suffix, seconds, out = sys.argv[1], float(sys.argv[2]), Path(sys.argv[3])
    plan = yaml.safe_load(open(PLAN, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    entry = next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + suffix))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    d_star = horizon_of(r3, entry)
    task = {'entry': entry, 'target': r3['target'], 'horizon': d_star + 1, 'goal_mode': r3['goal_mode']}
    result = {'entry': entry, 'd_star': d_star, 'horizon': d_star + 1, 'seconds_per_stage': seconds}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        result['census'] = census(env, seconds)

        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        proxy = Counting(env, seconds)
        profile, t0 = cProfile.Profile(), time.perf_counter()
        profile.enable()
        try:
            ag.solve_with_action_values(proxy)
            status = 'complete'
        except (Stop, ag.TooLarge) as error:
            status = f'stopped: {type(error).__name__} {error}'
        profile.disable()
        result['dp'] = {'status': status, 'seconds': round(time.perf_counter() - t0, 1), 'calls': dict(proxy.calls),
                        'base_available_cache_entries': len(env.base_env._available_actions_cache),
                        'base_available_cache_cap': 10000,
                        'legal_cache_entries': len(env.__dict__.get('_r3_legal_cache', {})), 'top_tottime': top(profile)}

        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        proxy = Counting(env, seconds)

        def smallest(state):
            legal = env.legal_actions(state)
            return sorted(legal)[0] if legal else None

        profile, t0 = cProfile.Profile(), time.perf_counter()
        profile.enable()
        try:
            value = exact(proxy, smallest)
            status = 'complete'
        except Stop:
            value, status = None, 'stopped: deadline'
        profile.disable()
        result['exact_smallest_id'] = {'status': status, 'value': value, 'seconds': round(time.perf_counter() - t0, 1),
                                       'calls': dict(proxy.calls), 'top_tottime': top(profile, 15)}
    result['peak_working_set_mib'] = peak_memory_mib()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('entry', 'horizon')}), json.dumps(result['census'])[:600])
    print(json.dumps({k: v for k, v in result['dp'].items() if k != 'top_tottime'}))
    for row in result['dp']['top_tottime'][:15]:
        print(row)
    print(json.dumps({k: v for k, v in result['exact_smallest_id'].items() if k != 'top_tottime'}))


if __name__ == '__main__':
    main()
