"""Apply tuning_plan_v3.yaml's selection rule (normalised score vs the filter-only random baseline) to tuning_v2's runs.

    python scripts/r3_select_v3.py outputs/review3/training/tuning_plan_v3.yaml outputs/review3/training/selection_v3.json

Refuses to run if any input changed since the plan was written. No training here.
"""
from __future__ import annotations

import hashlib
import json
import statistics
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXPLORATIONS = ('epsilon_greedy', 'count_based')
CHECKPOINTS = (1000, 3000, 10000, 30000, 100000)
SEEDS = 5


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lines(path):
    return [json.loads(line) for line in open(path, encoding='utf-8')]


def main(plan_path, out):
    plan = yaml.safe_load(open(plan_path, encoding='utf-8'))
    for key, item in plan['inputs'].items():
        if sha256(ROOT / item['path']) != item['sha256']:
            raise SystemExit(f'{key} changed since plan v3 was written: {item["path"]}')
    runs = lines(ROOT / plan['inputs']['runs']['path'])
    counted = sorted(t['entry'] for t in lines(ROOT / plan['inputs']['tasks']['path']) if t['dp_status'] == 'complete')
    baseline = {r['entry']: r['random_in_filter']['over_dp'] for r in lines(ROOT / plan['inputs']['random_baseline']['path'])}
    candidates = []
    for exploration in EXPLORATIONS:
        for checkpoint in CHECKPOINTS:
            scores, below = {}, 0
            for entry in counted:
                values = [p['q_over_dp'] for r in runs if r['entry'] == entry and r['exploration'] == exploration
                          for p in r['curve'] if p['episode'] == checkpoint]
                if len(values) != SEEDS or entry not in baseline:
                    continue
                base = baseline[entry]  # V_R / V_DP, so n = (Q/DP - R/DP) / (1 - R/DP)
                scores[entry] = statistics.fmean((v - base) / (1 - base) for v in values)
                below += sum(v < base for v in values)
            complete = len(scores) == len(counted) and bool(counted)
            candidates.append({'exploration': exploration, 'episodes': checkpoint, 'complete': complete,
                               'min_task_score': min(scores.values()) if scores else None,
                               'mean_task_score': statistics.fmean(scores.values()) if scores else None,
                               'tasks_not_above_zero': sum(s <= 0 for s in scores.values()), 'seed_runs_below_random': below,
                               'task_scores': scores})
    usable = [c for c in candidates if c['complete']]
    admissible = [c for c in usable if c['min_task_score'] > 0]
    if admissible:
        chosen = min(admissible, key=lambda c: (c['episodes'], -c['min_task_score'], c['exploration'] != 'epsilon_greedy'))
        reason = 'fewest episodes with every task normalised score > 0'
    elif usable:
        chosen = min(usable, key=lambda c: (-c['min_task_score'], c['episodes']))
        reason = 'no admissible candidate: highest minimum normalised score'
    else:
        chosen, reason = None, 'no complete candidate'
    result = {'plan_sha256': sha256(plan_path), 'tasks_counted': counted, 'reason': reason,
              'chosen': None if chosen is None else {k: chosen[k] for k in ('exploration', 'episodes', 'min_task_score', 'mean_task_score',
                                                                            'tasks_not_above_zero', 'seed_runs_below_random')},
              'candidates': candidates}
    Path(out).write_text(json.dumps(result, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'candidates'}, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:3])
