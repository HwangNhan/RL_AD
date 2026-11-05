"""Probe (plan r4 preparation, 2026-11-02): where does Q training time go at H = d* + 1 on the OLD path?

    python scripts/r3_probes/rr_r4_train_profile.py <pilot_plan_r3.yaml> <entry suffix> <episodes> <out.json> [fast]

Trains v23.train(GoalFilteredEnv(env)) (or FastTrainEnv(env) with `fast`) with the r3 hyper-parameters, seed 1, under cProfile;
records wall time and the top functions by cumulative time. Read-only: nothing is written except <out.json>.
"""
import cProfile
import json
import pstats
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
from rladpath.env import reward_reference_fast_train as ft  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import v22, v23  # noqa: E402

sys.setrecursionlimit(10_000)


def main():
    plan_path, suffix, episodes, out = sys.argv[1:5]
    fast = len(sys.argv) > 5 and sys.argv[5] == 'fast'
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    r3 = yaml.safe_load(open(ROOT / plan['r3_plan'], encoding='utf-8'))
    graph, actions = build(r3)
    cfg = v22.read_config(ROOT / r3['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / r3['risk_table']['path'])
    entry = next(e for e in r3['split']['tuning_entries'] if e.endswith('-' + suffix))
    task = {'entry': entry, 'target': r3['target'], 'horizon': horizon_of(r3, entry) + plan['horizon_offset'],
            'goal_mode': r3['goal_mode']}
    q = plan['q_learning']
    hp = {k: q[k] for k in ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay',
                            'reverse_episode_replay', 'reverse_replay_passes', 'exploration')}
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        env = rr.make_reference_env('base', cfg, table, p_max, graph, actions, task)
        wrapped = ft.FastTrainEnv(env) if fast else GoalFilteredEnv(env)
        profiler = cProfile.Profile()
        t0 = time.perf_counter()
        profiler.enable()
        _, tried, info = v23.train(wrapped, 1, hp, int(episodes))
        profiler.disable()
        wall = time.perf_counter() - t0
    stats = pstats.Stats(profiler)
    rows = sorted(((v[3], f'{Path(k[0]).name}:{k[1]}:{k[2]}', v[1]) for k, v in stats.stats.items()), reverse=True)[:25]
    result = {'entry': entry, 'horizon': task['horizon'], 'simulator': 'FastTrainEnv' if fast else 'GoalFilteredEnv (old)',
              'episodes': int(episodes), 'wall_seconds_under_profiler': round(wall, 1), 'info': info,
              'tried_pairs': len(tried), 'stats': wrapped.stats,
              'top_cumulative': [{'cumulative_s': round(c, 2), 'function': f, 'calls': n} for c, f, n in rows]}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('simulator', 'episodes', 'wall_seconds_under_profiler', 'tried_pairs')}))
    for r in result['top_cumulative'][:14]:
        print(r)


if __name__ == '__main__':
    main()
