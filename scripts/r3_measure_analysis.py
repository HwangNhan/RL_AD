"""R3 step 1: measure where Auto analysis spends its time on a large JSONL graph. Read-only: nothing is registered or trained.

    python scripts/r3_measure_analysis.py datasets/ad_hard.jsonl outputs/review3/ad_hard_analysis_profile.json [--candidates 5]

Phases, each timed: convert + graph + scaled catalogue; candidate universe (entries, targets, goal modes); structural order; a few candidates' exact
reachability and representative routes, chosen by the universe's own structural order (never by name). Every candidate runs under a fixed state budget and its
outcome is reported tri-state (a budget is never read as unreachable).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from r3_build_graph import peak_memory_mib  # noqa: E402
from rladpath.actions import scaled_catalog  # noqa: E402
from rladpath.data import neo4j_jsonl  # noqa: E402
from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.experiment_v2 import lazy_universe, resumable_routes, resumable_search  # noqa: E402
from rladpath.graph.capability_graph import build_multigraph  # noqa: E402

TASK = {'dataset_id': 'r3_measure', 'parser_version': 'neo4j-jsonl-v1', 'action_model_version': 'a3-capabilities-v2'}


def timed(log, name, fn):
    started = time.perf_counter()
    value = fn()
    log[name] = round(time.perf_counter() - started, 2)
    print(json.dumps({'phase': name, 'seconds': log[name], 'peak_mib': peak_memory_mib()}), flush=True)
    return value


def run_engine(engine, states, seconds, slices):
    out = engine.run_slice(states, seconds)
    taken = 1
    while out['status'] == 'paused_for_next_slice' and taken < slices:
        out = engine.run_slice(states, seconds)
        taken += 1
    return out, taken


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    parser.add_argument('target')
    parser.add_argument('--candidates', type=int, default=5)
    parser.add_argument('--slice-states', type=int, default=20000)
    parser.add_argument('--max-slices', type=int, default=10)
    a = parser.parse_args()
    seconds = {}
    data, report = timed(seconds, 'convert', lambda: neo4j_jsonl.convert(a.source))
    graph = timed(seconds, 'build_graph', lambda: build_multigraph(data, action_model_version='a3-capabilities-v2'))
    actions = timed(seconds, 'build_actions', lambda: scaled_catalog.build(graph))
    universe = timed(seconds, 'universe', lambda: lazy_universe.build_lazy_universe(graph, actions))
    goals = Counter(goal for _, _, _, goal, _ in universe.targets)
    index = timed(seconds, 'structural_order', lambda: universe.structural_index(10))
    finite = sum(1 for d in index.distances if d < lazy_universe.NO_DISTANCE)
    results, work = [], Path(tempfile.mkdtemp(prefix='r3_measure_'))
    for position in index.order:
        if len(results) >= a.candidates:
            break
        pair = universe.pair_at(int(position))
        if pair['goal_mode'] != scaled_catalog.OBJECT_CONTROL:
            continue
        env = AttackPathEnv(graph, actions, pair['entry'], pair['target'], pair['horizon'], pair['goal_mode'], action_model_version='a3-capabilities-v2')
        row = {'lower_bound': index.distances[int(position)], 'horizon': pair['horizon'], 'goal_mode': pair['goal_mode'], 'entry_assurance': pair['entry_assurance']}
        started = time.perf_counter()
        reach, slices = run_engine(resumable_search.ResumableSearch(env, work / pair['digest'][:16] / 'r', task=TASK), a.slice_states, 60.0, a.max_slices)
        row.update(reachability=reach['claims']['reachable'], reach_states=reach['cumulative_states'], reach_slices=slices,
                   reach_seconds=round(time.perf_counter() - started, 2), witness_hops=(reach.get('route') or {}).get('hops'))
        if reach['claims']['reachable'] is True:
            started = time.perf_counter()
            routes, slices = run_engine(resumable_routes.ResumableRoutes(env, work / pair['digest'][:16] / 'p', task=TASK), a.slice_states, 60.0, a.max_slices)
            row.update(routes_complete=routes['routes_complete'], route_classes=routes['route_count'], routes_states=routes['cumulative_states'],
                       routes_slices=slices, routes_seconds=round(time.perf_counter() - started, 2), slice_actions=len(routes_engine_slice(env)))
        results.append(row)
        print(json.dumps(row), flush=True)
    out = {'source': Path(a.source).name, 'source_sha256': None, 'seconds': seconds, 'peak_working_set_mib': peak_memory_mib(),
           'graph': {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions)},
           'universe': {**{k: v for k, v in universe.counts.items()}, 'goal_modes_of_targets': dict(goals), 'pairs_with_finite_lower_bound': finite},
           'budgets': {'slice_states': a.slice_states, 'max_slices': a.max_slices}, 'candidates': results,
           'note': 'Candidates are the first OBJECT_CONTROL pairs of the structural order; a candidate that hit the budget is reported null, never unreachable.'}
    Path(a.target).parent.mkdir(parents=True, exist_ok=True)
    Path(a.target).write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    print(json.dumps({k: out[k] for k in ('seconds', 'peak_working_set_mib', 'universe')}, default=str))


def routes_engine_slice(env):
    from rladpath.evaluation import choke_point_ground_truth as gt
    return gt.dependency_slice(env.G, env.actions_dict, env.target_node, goal_mode=env.goal_mode)


if __name__ == '__main__':
    main()
