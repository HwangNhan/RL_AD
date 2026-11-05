"""R3 tuning run: executes outputs/review3/training/tuning_plan_v1.yaml exactly (no other choice is made here).

    python scripts/r3_tuning.py outputs/review3/training/tuning_plan_v1.yaml outputs/review3/training/tuning_v1 [--entries N]

For every tuning entry: exact DP on the unfiltered env (deadline from the plan; a task whose DP does not finish is recorded, never
dropped silently), then for every exploration x seed one training of `episodes` on the goal-filtered env, with the greedy Q policy
evaluated exactly on the UNFILTERED env at every checkpoint. One JSON line per (task, exploration, seed) in runs.jsonl; tasks.jsonl
holds the DP result per task. Resumable: finished (task, exploration, seed) lines are skipped. `select` applies the plan's rule.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from r3_build_graph import peak_memory_mib  # noqa: E402
from rladpath.actions import scaled_catalog  # noqa: E402
from rladpath.data import neo4j_jsonl  # noqa: E402
from rladpath.env import legal_cache, membership_index  # noqa: E402
from rladpath.env.goal_filter import GoalFilteredEnv  # noqa: E402
from rladpath.experiment_v2 import adaptive_gate as ag  # noqa: E402
from rladpath.experiment_v2 import pilot_v22 as pilot  # noqa: E402
from rladpath.experiment_v2 import v22, v23  # noqa: E402
from rladpath.graph.capability_graph import build_multigraph  # noqa: E402


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_lines(path):
    return [json.loads(line) for line in open(path, encoding='utf-8')] if Path(path).exists() else []


def check_inputs(plan):
    for key in ('dataset', 'risk_table', 'env_config', 'task_source'):
        if sha256(ROOT / plan[key]['path']) != plan[key]['sha256']:
            raise SystemExit(f'{key} changed since the plan was locked: {plan[key]["path"]}')
    for path, digest in (plan.get('code') or {}).items():  # v2: the code that reads the data is locked too
        if sha256(ROOT / path) != digest:
            raise SystemExit(f'code changed since the plan was locked: {path}')


def build(plan):
    data, report = neo4j_jsonl.convert(ROOT / plan['dataset']['path'], inherit_ou_aces=True)
    graph = build_multigraph(data, action_model_version='a3-capabilities-v2')
    scaled_catalog.add_extended_edges(graph, report['extended_aces'])
    return graph, scaled_catalog.build(graph, extended=True, prune_add_member=True)


def horizon_of(plan, entry):
    scan = json.load(open(ROOT / plan['task_source']['path'], encoding='utf-8'))
    return next(r['shortest_depth'] for r in scan['candidates'] if r['entry'] == entry and r['target'] == plan['target'])


def run(plan_path, out, limit=None):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    check_inputs(plan)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'plan_sha256.txt').write_text(sha256(plan_path), encoding='utf-8')
    done = {(r['entry'], r['exploration'], r['seed']) for r in read_lines(out / 'runs.jsonl')}
    dp_done = {r['entry']: r for r in read_lines(out / 'tasks.jsonl')}
    graph, actions = build(plan)
    cfg = v22.read_config(ROOT / plan['env_config']['path'])
    table, p_max = v22.load_table22(ROOT / plan['risk_table']['path'])
    hp = {k: v for k, v in plan['fixed_hyperparameters'].items() if k != 'source'}
    grid = plan['grid']
    entries = plan['split']['tuning_entries'][:limit]
    with membership_index.fast_membership(), legal_cache.fast_legal_actions():
        for entry in entries:
            task = {'entry': entry, 'target': plan['target'], 'horizon': horizon_of(plan, entry), 'goal_mode': plan['goal_mode']}
            env = v22.make_env22(cfg, table, p_max, graph, actions, task)
            if entry in dp_done and dp_done[entry]['dp_status'] != 'complete':
                continue
            started = time.perf_counter()
            try:
                dp = ag.solve_with_action_values(env, deadline=started + plan['dp_deadline_seconds'])
                status = 'complete'
            except ag.TooLarge as error:
                dp, status = None, f'not_finished: {error}'
            row = {'entry': entry, 'horizon': task['horizon'], 'sliced_actions': len(env.actions_dict), 'dp_status': status,
                   'dp_seconds': round(time.perf_counter() - started, 1), 'dp_states': None if dp is None else len(dp),
                   'dp_value': None if dp is None else dp[env.decision_key(env.initial_state())]['value'],
                   'legal_at_start': len(env.legal_actions(env.initial_state()))}
            if entry not in dp_done:
                with open(out / 'tasks.jsonl', 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps(row) + '\n')
            print(json.dumps(row), flush=True)
            if dp is None:
                continue
            for exploration in grid['exploration']:
                for seed in grid['seeds']:
                    if (entry, exploration, seed) in done:
                        continue
                    curve = []

                    def observe(episode, q_table, info, curve=curve):
                        value, goal = pilot.exact_policy_value(env, pilot.q_chooser(env, q_table))
                        curve.append({'episode': episode, 'q_value': value, 'goal_probability': goal, 'q_over_dp': value / row['dp_value'],
                                      'q_table_states': len(q_table)})

                    wrapped = GoalFilteredEnv(env)
                    t0 = time.perf_counter()
                    _, _, info = v23.train(wrapped, seed, {**hp, 'exploration': exploration}, grid['episodes'],
                                           checkpoints=tuple(grid['checkpoints']), on_checkpoint=observe)
                    result = {'entry': entry, 'exploration': exploration, 'seed': seed, 'episodes': grid['episodes'],
                              'seconds_including_evaluation': round(time.perf_counter() - t0, 1),
                              'first_success_episode': info['first_success_episode'], 'training_success_rate': info['training_success_rate'],
                              'curve': curve, 'filter_stats': wrapped.stats, 'peak_working_set_mib': peak_memory_mib()}
                    with open(out / 'runs.jsonl', 'a', encoding='utf-8') as handle:
                        handle.write(json.dumps(result) + '\n')
                    final = curve[-1] if curve else {}
                    print(json.dumps({k: result[k] for k in ('entry', 'exploration', 'seed', 'seconds_including_evaluation', 'first_success_episode')}
                                     | {'final_q_over_dp': final.get('q_over_dp')}), flush=True)


def select(plan_path, out):
    """The plan's selection rule, applied to runs.jsonl. Writes selection.json."""
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    runs = read_lines(out / 'runs.jsonl')
    tasks = [t for t in read_lines(out / 'tasks.jsonl') if t['dp_status'] == 'complete']
    counted = {t['entry'] for t in tasks}
    candidates = []
    for exploration in plan['grid']['exploration']:
        for checkpoint in plan['grid']['checkpoints']:
            scores = {}
            for entry in sorted(counted):
                values = [p['q_over_dp'] for r in runs if r['entry'] == entry and r['exploration'] == exploration
                          for p in r['curve'] if p['episode'] == checkpoint]
                if len(values) == len(plan['grid']['seeds']):
                    scores[entry] = statistics.fmean(values)
            complete = len(scores) == len(counted) and bool(counted)
            candidates.append({'exploration': exploration, 'episodes': checkpoint, 'tasks_scored': len(scores), 'complete': complete,
                               'min_task_score': min(scores.values()) if scores else None,
                               'mean_task_score': statistics.fmean(scores.values()) if scores else None, 'task_scores': scores})
    usable = [c for c in candidates if c['complete']]
    admissible = [c for c in usable if c['min_task_score'] >= 0.95]
    order = lambda c: (c['episodes'], -c['min_task_score'], c['exploration'] != 'epsilon_greedy')
    if admissible:
        chosen, reason = min(admissible, key=order), 'fewest episodes with every task score >= 0.95'
    elif usable:
        chosen = min(usable, key=lambda c: (-c['min_task_score'], c['episodes']))
        reason = 'no admissible candidate: highest minimum task score'
    else:
        chosen, reason = None, 'no complete candidate yet'
    result = {'plan_sha256': sha256(plan_path), 'tasks_counted': sorted(counted),
              'tasks_dp_not_finished': [t['entry'] for t in read_lines(out / 'tasks.jsonl') if t['dp_status'] != 'complete'],
              'chosen': None if chosen is None else {k: chosen[k] for k in ('exploration', 'episodes', 'min_task_score', 'mean_task_score')},
              'reason': reason, 'candidates': candidates}
    (out / 'selection.json').write_text(json.dumps(result, indent=1), encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('plan')
    parser.add_argument('out')
    parser.add_argument('--entries', type=int, default=None, help='only the first N tuning entries (smoke test)')
    parser.add_argument('--select', action='store_true', help='apply the selection rule to existing results only')
    a = parser.parse_args()
    if not a.select:
        run(Path(a.plan), Path(a.out), a.entries)
    print(json.dumps({k: v for k, v in select(Path(a.plan), Path(a.out)).items() if k != 'candidates'}, indent=1))


if __name__ == '__main__':
    main()
