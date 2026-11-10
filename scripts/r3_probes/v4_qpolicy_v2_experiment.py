"""Locked experiment runner for the Demo Q-policy contracts (outputs/review3/rl_goal_a_v4_qpolicy_v2_experiment/).

Every method uses the same C5 Frozen reward, facts, transition probabilities, action mask, H = 8, task and exact evaluator.
The plan (PLAN.json, SHA-locked in PLAN.sha256) fixes the development tasks, seeds, episode budgets, contracts and stages;
the runner refuses to start if the plan or the reward / model sources differ from the plan's recorded SHA-256.

Usage:
  v4_qpolicy_v2_experiment.py run <stage> [--limit-tasks N]   # stage in plan['stages']; resumable (one JSONL row per run)
  v4_qpolicy_v2_experiment.py select subset|budget|final      # deterministic selection rules of the plan
  v4_qpolicy_v2_experiment.py holdout                          # Demo1 / Demo2, chosen contract, exactly once
"""
from __future__ import annotations

import hashlib
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
EXP = ROOT / 'outputs/review3/rl_goal_a_v4_qpolicy_v2_experiment'


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_plan():
    plan_path = EXP / 'PLAN.json'
    locked = (EXP / 'PLAN.sha256').read_text(encoding='utf8').split()[0]
    if _sha(plan_path) != locked:
        raise SystemExit('PLAN.json differs from PLAN.sha256: refusing to run')
    plan = json.loads(plan_path.read_text(encoding='utf8'))
    for rel, sha in plan['locked_sources'].items():
        if _sha(ROOT / rel) != sha:
            raise SystemExit(f'locked source changed: {rel}')
    return plan


def _plain(m):
    return {k: m[k] for k in ('return', 'p_goal', 'p_detected', 'expected_real_actions')}


def _env(facts, entry, target, dataset_sha256):
    from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
    from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
    task = build_research_task(facts, entry, target, dataset_sha256=dataset_sha256, profile=FULL_PROFILE, manifest_seed=20261104)
    if task['status'] != 'valid' or task['horizon'] != 8:
        raise RuntimeError(f'task not valid: {task["status"]}')
    return task, make_env(facts, entry, target, task)


def baselines(env, task):
    """DP, Dijkstra (fixed plan, stops at the first failure) and Myopic Greedy v1 exactly as the Demo analysis builds them."""
    from rladpath.api.grounded_v4_demo_analysis import MyopicGreedyV1
    from rladpath.env.goal_a_v3 import exact
    from rladpath.env.goal_a_v3.baselines import shortest_path
    dp = exact.solve(env)
    path = shortest_path(env)

    def dijkstra(state):
        if state.failed_actions:
            return None
        i = task['horizon'] - state.ad_state.remaining_steps
        return path[i] if i < len(path) else None
    return dp, {'dp': _plain(exact.evaluate(env, dp['choose'])), 'dijkstra': _plain(exact.evaluate(env, dijkstra)),
                'greedy': _plain(exact.evaluate(env, MyopicGreedyV1(env)))}


def run_stage(stage, limit=None):
    from rladpath.api import grounded_v4_q_policy as qp
    from rladpath.env.goal_a_v3 import exact
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.training.grounded_telemetry_v2 import q_sha256
    plan = load_plan()
    spec = _resolve(plan['stages'][stage], stage)
    facts, _ = facts_from_adsynth(ROOT / plan['development']['dataset'])
    tasks = [t for t in plan['development']['tasks'] if t['id'] in spec['tasks']][:limit]
    out = EXP / 'runs' / f'{stage}.jsonl'
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for line in out.read_text(encoding='utf8').splitlines():
            r = json.loads(line)
            done.add((r['task'], r['seed'], r['episodes'], r['contract']))
    hp = plan['c5_hyper_parameters']
    for t in tasks:
        task, env = _env(facts, t['entry'], t['target'], plan['development']['dataset_sha256'])
        dp, base = None, None
        for episodes in sorted({e for _, e in spec['pairs']}):
            for seed in spec['seeds']:
                todo = [c for c, e in spec['pairs'] if e == episodes and (t['id'], seed, episodes, c) not in done]
                if not todo:
                    continue
                if dp is None:
                    t0 = time.perf_counter()
                    dp, base = baselines(env, task)
                    base_seconds = time.perf_counter() - t0
                by_filter = {}
                for c in todo:
                    by_filter.setdefault(qp.CONTRACTS[c]['trainingFilter'], []).append(c)
                for flt, contracts in by_filter.items():
                    t0 = time.perf_counter()
                    table, tel = qp.train(env, seed, hp, episodes, filter_mode=flt)
                    train_seconds = time.perf_counter() - t0
                    for c in contracts:
                        choose = qp.make_policy(env, table, c, trials=tel['actionTrials'])
                        t1 = time.perf_counter()
                        m = _plain(exact.evaluate(env, choose))
                        row = {'stage': stage, 'task': t['id'], 'stratum': t['stratum'], 'seed': seed, 'episodes': episodes,
                               'contract': c, 'trainingFilter': flt, 'q': m, **{k: base[k] for k in ('dp', 'dijkstra', 'greedy')},
                               'q_sha256': q_sha256(table), 'train_seconds': round(train_seconds, 2),
                               'eval_seconds': round(time.perf_counter() - t1, 2), 'baseline_seconds': round(base_seconds, 2),
                               'fallback': dict(choose.stats), 'episodeEnds': tel['episodeEnds'],
                               'q_above_dp': m['return'] > dp['value'] + 1e-9}
                        with out.open('a', encoding='utf8') as f:
                            f.write(json.dumps(row, sort_keys=True) + '\n')
                        print(json.dumps({'task': t['id'], 'seed': seed, 'ep': episodes, 'c': c[-14:], 'q': round(m['return'], 3),
                                          'dij': round(base['dijkstra']['return'], 3), 'dp': round(dp['value'], 3),
                                          'train_s': round(train_seconds, 1)}), flush=True)


def _rows(stage):
    path = EXP / 'runs' / f'{stage}.jsonl'
    return [json.loads(x) for x in path.read_text(encoding='utf8').splitlines()] if path.exists() else []


def summarize(rows, contract, episodes):
    """Per-contract task summary: mean over seeds per task, then the plan's aggregate statistics."""
    by_task = {}
    for r in rows:
        if r['contract'] == contract and r['episodes'] == episodes:
            by_task.setdefault(r['task'], []).append(r)
    if not by_task:
        return None
    per = {}
    for task, rs in by_task.items():
        q = [r['q']['return'] for r in rs]
        per[task] = {'q': statistics.fmean(q), 'dij': rs[0]['dijkstra']['return'], 'dp': rs[0]['dp']['return'],
                     'q_minus_dij': statistics.fmean(q) - rs[0]['dijkstra']['return'],
                     'dp_minus_q': rs[0]['dp']['return'] - statistics.fmean(q),
                     'p_det': statistics.fmean(r['q']['p_detected'] for r in rs),
                     'actions': statistics.fmean(r['q']['expected_real_actions'] for r in rs),
                     'seed_std': statistics.pstdev(q) if len(q) > 1 else 0.0,
                     'train_s': statistics.fmean(r['train_seconds'] for r in rs), 'train_max': max(r['train_seconds'] for r in rs),
                     'seeds': len(rs), 'q_above_dp': any(r['q_above_dp'] for r in rs)}
    v = list(per.values())
    tol = 1e-9
    return {'contract': contract, 'episodes': episodes, 'tasks': len(per), 'per_task': per,
            'median_q_minus_dij': statistics.median(x['q_minus_dij'] for x in v),
            'share_q_ge_dij': sum(x['q_minus_dij'] >= -tol for x in v) / len(v),
            'share_q_gt_dij': sum(x['q_minus_dij'] > tol for x in v) / len(v),
            'worst_dp_minus_q': max(x['dp_minus_q'] for x in v), 'median_dp_minus_q': statistics.median(x['dp_minus_q'] for x in v),
            'median_p_det': statistics.median(x['p_det'] for x in v), 'median_actions': statistics.median(x['actions'] for x in v),
            'median_seed_std': statistics.median(x['seed_std'] for x in v),
            'median_train_s': statistics.median(x['train_s'] for x in v), 'max_train_s': max(x['train_max'] for x in v),
            'any_q_above_dp': any(x['q_above_dp'] for x in v)}


def select_subset():
    plan = load_plan()
    rows = _rows('subset')
    base = plan['baseline_contract']
    s = {c: summarize(rows, c, 50000) for c in plan['contracts']}
    ref = s[base]
    survivors = sorted((c for c in plan['contracts'] if c != base and s[c] and not s[c]['any_q_above_dp']
                        and s[c]['median_q_minus_dij'] - ref['median_q_minus_dij'] > 0),
                       key=lambda c: (-(s[c]['median_q_minus_dij'] - ref['median_q_minus_dij']), -s[c]['share_q_ge_dij'], c))[:2]
    out = {'baseline': base, 'summaries': {c: {k: v for k, v in x.items() if k != 'per_task'} for c, x in s.items() if x},
           'survivors': survivors, 'subset_best': survivors[0] if survivors else base}
    (EXP / 'SUBSET_SELECTION.json').write_text(json.dumps(out, indent=1), encoding='utf8')
    print(json.dumps(out, indent=1)[:4000])


def select_budget():
    plan = load_plan()
    sel = json.loads((EXP / 'SUBSET_SELECTION.json').read_text(encoding='utf8'))
    best = sel['subset_best']
    s50 = summarize(_rows('subset'), best, 50000)
    s100 = summarize(_rows('subset_budget'), best, 100000)
    c50 = summarize(_rows('subset'), plan['baseline_contract'], 50000)
    c100 = summarize(_rows('subset_budget'), plan['baseline_contract'], 100000)
    use100 = bool(s100 and s100['median_q_minus_dij'] - s50['median_q_minus_dij'] > 0.5
                  and c100['median_train_s'] <= 4 * c50['median_train_s'])
    sel.update(full_episodes=100000 if use100 else 50000, budget_check={
        'best_50k': s50['median_q_minus_dij'], 'best_100k': s100 and s100['median_q_minus_dij'],
        'c5_50k_train_s': c50['median_train_s'], 'c5_100k_train_s': c100 and c100['median_train_s']})
    (EXP / 'SUBSET_SELECTION.json').write_text(json.dumps(sel, indent=1), encoding='utf8')
    print(json.dumps(sel['budget_check']), sel['full_episodes'])


def select_final():
    """Promotion decision on the full development stage (all criteria of the plan, vs c5 at 50k)."""
    plan = load_plan()
    sel = json.loads((EXP / 'SUBSET_SELECTION.json').read_text(encoding='utf8'))
    rows = _rows('full')
    ref = summarize(rows, plan['baseline_contract'], 50000)        # the current Demo configuration is always the reference
    verdicts = {}
    for c in sel['survivors']:
        x = summarize(rows, c, sel.get('full_episodes', 50000))
        if not x:
            continue
        checks = {
            '1_median_q_minus_dij_greater': x['median_q_minus_dij'] > ref['median_q_minus_dij'],
            '2_share_q_ge_dij_not_lower': x['share_q_ge_dij'] >= ref['share_q_ge_dij'],
            '3_share_q_gt_dij_not_lower': x['share_q_gt_dij'] >= ref['share_q_gt_dij'],
            '4_worst_dp_minus_q_not_greater': x['worst_dp_minus_q'] <= ref['worst_dp_minus_q'] + 1e-9,
            '5_median_dp_minus_q_lower': x['median_dp_minus_q'] < ref['median_dp_minus_q'],
            '6_p_detected_not_higher_by_0_02': x['median_p_det'] <= ref['median_p_det'] + 0.02,
            '7_actions_not_higher_by_10pct': x['median_actions'] <= ref['median_actions'] * 1.10 + 1e-9,
            '8_seed_std_not_higher_by_10pct': x['median_seed_std'] <= ref['median_seed_std'] * 1.10 + 1e-9,
            '9_training_time': x['median_train_s'] <= 4 * ref['median_train_s'] + 1e-9 and x['max_train_s'] <= 300,
            'hard_no_q_above_dp': not x['any_q_above_dp']}
        verdicts[c] = {'checks': checks, 'passed': all(checks.values()), 'summary': {k: v for k, v in x.items() if k != 'per_task'}}
    passed = [c for c, v in verdicts.items() if v['passed']]
    passed.sort(key=lambda c: (-verdicts[c]['summary']['median_q_minus_dij'], -verdicts[c]['summary']['share_q_ge_dij'],
                               verdicts[c]['summary']['worst_dp_minus_q'], verdicts[c]['summary']['median_seed_std'],
                               verdicts[c]['summary']['median_train_s']))
    out = {'baseline': {k: v for k, v in ref.items() if k != 'per_task'}, 'verdicts': verdicts,
           'chosen': passed[0] if passed else None, 'chosen_episodes': sel.get('full_episodes', 50000) if passed else None,
           'decision': 'PROMOTE' if passed else 'NO_POLICY_PROMOTION'}
    (EXP / 'SELECTION.json').write_text(json.dumps(out, indent=1), encoding='utf8')
    print(json.dumps({k: v for k, v in out.items() if k != 'verdicts'}, indent=1),
          json.dumps({c: v['checks'] for c, v in verdicts.items()}, indent=1))


def _resolve(spec, stage=None):
    """Stage placeholders from the plan's subset rules (SUBSET_BEST, FULL_EPISODES, FULL_CANDIDATES)."""
    sel_path = EXP / 'SUBSET_SELECTION.json'
    sel = json.loads(sel_path.read_text(encoding='utf8')) if sel_path.exists() else {}
    contracts = []
    for c in spec['contracts']:
        if c == 'SUBSET_BEST':
            contracts.append(sel['subset_best'])
        elif c == 'FULL_CANDIDATES':
            contracts.extend(sel['survivors'])
        else:
            contracts.append(c)
    episodes = [sel['full_episodes'] if e == 'FULL_EPISODES' else e for e in spec['episodes']]
    contracts = list(dict.fromkeys(contracts))
    # (contract, episodes) runs; the baseline contract always runs at the current Demo budget (50,000)
    base = load_plan()['baseline_contract']
    if stage == 'full':   # amendment 1: only the full stage pins the baseline to the current Demo budget
        pairs = [(c, e) for e in episodes for c in contracts if c != base] + ([(base, 50000)] if base in contracts else [])
    else:
        pairs = [(c, e) for e in episodes for c in contracts]
    return {**spec, 'contracts': contracts, 'episodes': episodes, 'pairs': pairs}


def holdout():
    """Demo1 / Demo2 recommended tasks with the chosen contract, the Demo's own seed and episodes — once."""
    from rladpath.api import grounded_v4_api as api
    from rladpath.api import grounded_v4_q_policy as qp
    from rladpath.env.goal_a_v3 import exact
    plan = load_plan()
    decision = json.loads((EXP / 'SELECTION.json').read_text(encoding='utf8'))
    marker = EXP / 'HOLDOUT_DONE.json'
    if marker.exists():
        raise SystemExit('holdout already run once: see HOLDOUT_DONE.json')
    contract = decision['chosen'] or plan['baseline_contract']
    episodes = decision.get('chosen_episodes') or plan['demo_episodes']
    rows = []
    for h in plan['holdout']['tasks']:
        data = api._read_dataset(h['dataset_sha256'])
        facts, _ = api._facts(data['loaded'])
        task, env = _env(facts, h['entry'], h['target'], h['dataset_sha256'])
        dp, base = baselines(env, task)
        for c in sorted({plan['baseline_contract'], contract}):
            table, tel = qp.train(env, plan['demo_q_seed'], plan['c5_hyper_parameters'],
                                  episodes if c == contract else plan['demo_episodes'], filter_mode=qp.CONTRACTS[c]['trainingFilter'])
            choose = qp.make_policy(env, table, c, trials=tel['actionTrials'])
            m = _plain(exact.evaluate(env, choose))
            rows.append({'holdout': h['name'], 'contract': c, 'episodes': episodes if c == contract else plan['demo_episodes'],
                         'seed': plan['demo_q_seed'], 'q': m, **base, 'fallback': dict(choose.stats), 'episodeEnds': tel['episodeEnds'],
                         'q_above_dp': m['return'] > dp['value'] + 1e-9})
            print(json.dumps(rows[-1])[:400], flush=True)
    (EXP / 'HOLDOUT_RESULTS.json').write_text(json.dumps(rows, indent=1), encoding='utf8')
    marker.write_text(json.dumps({'ran_once': True, 'contract': contract, 'episodes': episodes,
                                  'at': time.strftime('%Y-%m-%dT%H:%M:%S')}), encoding='utf8')


if __name__ == '__main__':
    if sys.argv[1] == 'run':
        lim = int(sys.argv[sys.argv.index('--limit-tasks') + 1]) if '--limit-tasks' in sys.argv else None
        run_stage(sys.argv[2], lim)
    elif sys.argv[1] == 'select':
        {'subset': select_subset, 'budget': select_budget, 'final': select_final}[sys.argv[2]]()
    elif sys.argv[1] == 'holdout':
        holdout()
