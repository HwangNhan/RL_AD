"""baseline_alignment_v1: traditional fewest-hop static Dijkstra and topology-only Greedy on the locked holdout (amendment).

    python scripts/reward_grounded_v2_baseline_alignment.py lock
    python scripts/reward_grounded_v2_baseline_alignment.py run <scratch>
    python scripts/reward_grounded_v2_baseline_alignment.py report <scratch>

Q is NOT retrained: its values (metrics, occupancy top-3 and counterfactual results) are read from the locked
final_evaluation_v1/final_runs.jsonl.gz. The two baselines are deterministic: one policy per task x manifest, no seeds.
Exact evaluator, holdout entries, manifests (regenerated + SHA-checked), horizon, grouping and aggregation are those of the final plan.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import pickle
import statistics as st
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

import reward_grounded_v2_final as F  # noqa: E402

OUT = ROOT / 'outputs/reward_reference_v2_grounded/baseline_alignment_v1'
PLAN = OUT / 'plan.yaml'
FINAL_RUNS = F.OUT / 'final_runs.jsonl.gz'
FILES = ['src/rladpath/experiment_v2/traditional_baselines_v1.py', 'tests/test_traditional_baselines_v1.py',
         'scripts/reward_grounded_v2_baseline_alignment.py', 'scripts/reward_grounded_v2_final.py', 'scripts/reward_grounded_v2_final_report.py',
         'src/rladpath/experiment_v2/choke_ranking_v1.py', 'outputs/reward_reference_v2_grounded/baseline_alignment_v1/AMENDMENT.md']
INPUTS = ['outputs/reward_reference_v2_grounded/final_evaluation_v1/final_runs.jsonl.gz', 'outputs/reward_reference_v2_grounded/final_evaluation_v1/plan.yaml',
          'outputs/reward_reference_v2_grounded/final_evaluation_v1/complete_benchmark.csv',
          'outputs/reward_reference_v2_grounded/final_evaluation_v1/rl_strengths.csv',
          'outputs/reward_reference_v2_grounded/final_evaluation_v1/limitations.csv', 'outputs/review3/R3_FINAL_RL_RESULTS.md']
TOL = 1e-9
K = 3


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def lock():
    final_plan, _, final_sha = F.load_plan()
    smoke = yaml.safe_load((F.G / 'plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    before = {'taken': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'final_plan_sha256': final_sha,
              'old_locked_dependencies': {p: sha_file(p) for p in smoke['locked_dependencies']},
              'old_locked_dependencies_match_records': all(sha_file(p) == s for p, s in smoke['locked_dependencies'].items()),
              'inputs': {p: sha_file(p) for p in INPUTS},
              'final_evaluation_v1_files': {f'outputs/reward_reference_v2_grounded/final_evaluation_v1/{p.name}': sha_file(f'outputs/reward_reference_v2_grounded/final_evaluation_v1/{p.name}')
                                            for p in sorted(F.OUT.iterdir())}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'integrity_before.json').write_text(json.dumps(before, indent=1), encoding='utf-8')
    plan = {
        'plan_version': 'baseline-alignment-v1', 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'amendment': 'outputs/reward_reference_v2_grounded/baseline_alignment_v1/AMENDMENT.md (made AFTER the holdout; disclosed)',
        'final_plan_sha256': final_sha, 'files': {p: sha_file(p) for p in FILES}, 'inputs': {p: sha_file(p) for p in INPUTS},
        'q': 'frozen grounded-v2 C5 holdout results read from final_runs.jsonl.gz; no training, no rerun of the 615 Q runs',
        'holdout': {'entries': final_plan['phase4_holdout']['entries'], 'manifests': F.HOLDOUT_MANIFESTS,
                    'groups': final_plan['phase4_holdout']['groups'], 'seeds_q': F.HOLDOUT_SEEDS,
                    'baseline_seeds': 'none: deterministic policies, one evaluation per task x manifest'},
        'baselines': {
            'traditional_dijkstra': {'name': 'Traditional static fewest-hop Dijkstra', 'cost': 1,
                                     'reads': 'graph topology (available actions + structural successor), start, goal',
                                     'tie_break': 'lexicographically smallest sequence of stable edge identities (grounded_transition_v2.edge_key)',
                                     'execution': 'planned once, never re-planned; static-abort on failure / illegal next action (exact evaluator)'},
            'traditional_greedy': {'name': 'Traditional topology-only Greedy',
                                   'heuristic': 'h(x) = unweighted hop distance from AD state x to the goal within the horizon (infinity otherwise)',
                                   'choice': 'argmin over LEGAL actions of (h(structural successor), edge identity); after a failure it re-chooses among the remaining legal actions',
                                   'reads': 'topology, goal, legal actions only'}},
        'forbidden': ['ps / pf / pd', 'reward', 'Q-table', 'DP', 'evaluator results', 'remediation results before ranking'],
        'metrics': ['expected return', 'P(goal)', 'P(detected)', 'expected actions', 'cold inference latency', 'warm/cached latency',
                    'peak serving RAM (cold) and cached-path RAM', 'training time (0 for baselines)', 'choke top-3 delta_V', 'choke top-3 delta_P_goal',
                    'alternative-edge coverage', 'share of entries with no path to goal after top-3 removal'],
        'choke': {'ranking': 'exact expected occupancy of the baseline policy itself (Dijkstra: its fewest-hop path; Greedy: its policy); '
                             'Q: reused from the final run', 'allowlist': 'all 4,366 slice actions', 'budget': K,
                  'padding': 'zero-occupancy candidates in edge_key order, counted per baseline', 'evaluator': 'grounded_exact_eval_v2.solve on the clone'},
        'aggregation': 'task -> group per manifest -> manifests -> unweighted mean over the 10 structural groups (final plan); Q tasks first averaged over seeds 101-105',
        'comparison': 'paired difference Q - baseline over the 10 groups: mean, 95% t-interval (t_0.975,9 = 2.262), groups W/T/L, tasks W/T/L',
        'q_win_rule': 'difference favours Q AND the 95% CI excludes 0 AND Q is better in >= 6/10 groups (unchanged after results)',
        'invariants': ['DP before removal == final run DP value within 1e-9', 'manifest SHA == registered', 'exact identity <= 1e-9',
                       'Greedy (non-stopping) <= DP + 1e-9', 'exactly 3 removed edges inside the allowlist',
                       'static-abort Dijkstra may exceed the no-stop DP (known oracle class limitation): reported, not an invariant'],
        'outputs': ['AMENDMENT.md', 'plan.yaml', 'integrity_before.json', 'traditional_baseline_results.csv', 'traditional_group_summary.csv',
                    'main_benchmark.csv', 'rl_strengths_traditional.csv', 'limitations_traditional.csv', 'BASELINE_ALIGNMENT_REPORT.md', 'integrity_after.json'],
        'stop_rule': 'No Q retraining, no baseline change after results, no new entries, no extra algorithms.',
    }
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))))


def load_plan():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    final_plan, pilot_plan, final_sha = F.load_plan()
    bad = [p for p, s in {**plan['files'], **plan['inputs']}.items() if sha_file(p) != s]
    if bad or final_sha != plan['final_plan_sha256']:
        raise SystemExit(f'refused: changed files {bad}')
    return plan, final_plan, pilot_plan, sha_file(str(PLAN.relative_to(ROOT)))


def final_rows():
    with gzip.open(FINAL_RUNS, 'rt', encoding='utf-8') as h:
        return {(r['manifest_seed'], r['entry']): r for r in map(json.loads, h) if r.get('kind') == 'hold'}


def job(manifest_seed, tail, scratch):
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    from rladpath.experiment_v2 import traditional_baselines_v1 as tb
    plan, final_plan, pilot_plan, plan_sha = load_plan()
    if tail not in plan['holdout']['entries'] or manifest_seed not in plan['holdout']['manifests']:
        raise SystemExit('refused: outside the locked holdout')
    qrow = final_rows()[(manifest_seed, tail)]
    row = {'manifest_seed': manifest_seed, 'entry': tail, 'plan_sha256': plan_sha}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, manifest, graph, actions = F.build_env(final_plan, pilot_plan, manifest_seed, tail, holdout=True)
        sha = manifest['sha256']
        candidates = sorted(env.actions_dict)
        edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
        # ---- policies and rankings (no DP yet) ----
        t = time.perf_counter()
        path = tb.fewest_hop_path(env)
        d_cold = time.perf_counter() - t
        tracemalloc.start()
        tb.fewest_hop_path(env)
        d_ram = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        stored = {i: a for i, a in enumerate(path or [])}
        t = time.perf_counter()
        for _ in range(10000):
            for i in stored:
                stored[i]
        d_cached = (time.perf_counter() - t) / max(1, 10000 * len(stored))
        t = time.perf_counter()
        tb.TopologyGreedy(env)(env.initial_state())
        g_cold = time.perf_counter() - t
        tracemalloc.start()
        tb.TopologyGreedy(env)(env.initial_state())
        g_ram = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        greedy = tb.TopologyGreedy(env)
        warm = []
        g_eval = ev.evaluate(env, F.timed(greedy, warm), expected_manifest_sha256=sha)
        d_eval = ev.static_path_evaluate(env, path, 'stop', expected_manifest_sha256=sha)
        d_rank, d_pad = cr.rank_edges(cr.static_path_occupancy(env, path), candidates, K, edge_key)
        g_rank, g_pad = cr.rank_edges(cr.policy_occupancy(env, tb.TopologyGreedy(env)), candidates, K, edge_key)
        # ---- exact DP oracle and counterfactual removal ----
        dp_before, rem = F.remediation_measure(env, graph, actions, manifest, {'dijkstra_hop': d_rank, 'greedy_topo': g_rank}, sha)
    m = lambda r: {k: r[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')}  # noqa: E731
    row.update(path=path, path_length=len(path or []),
               dijkstra_hop={**m(d_eval), 'cold_latency_s': d_cold, 'cached_latency_s': d_cached, 'cold_serving_ram_bytes': d_ram,
                             'cached_serving_ram_bytes': len(pickle.dumps(path, protocol=4)), 'top3': d_rank, 'top3_padded': d_pad,
                             **{k: rem['dijkstra_hop'][k] for k in ('delta_V', 'delta_P_goal', 'delta_P_detected', 'alternative_edge_coverage', 'goal_unreachable')}},
               greedy_topo={**m(g_eval), 'cold_latency_s': g_cold, 'warm_latency_s': st.mean(warm) if warm else 0.0, 'serving_ram_bytes': g_ram,
                            'top3': g_rank, 'top3_padded': g_pad,
                            **{k: rem['greedy_topo'][k] for k in ('delta_V', 'delta_P_goal', 'delta_P_detected', 'alternative_edge_coverage', 'goal_unreachable')}},
               dp=dp_before, dijkstra_hop_above_no_stop_dp=d_eval['return'] > dp_before['value'] + TOL)
    row['invariants'] = {'dp_matches_final': abs(dp_before['value'] - qrow['dp']['value']) <= TOL, 'manifest': env.manifest_sha256 == sha,
                         'identity': d_eval['identity_error'] <= TOL and g_eval['identity_error'] <= TOL and dp_before['identity_error'] <= TOL,
                         'greedy_not_above_dp': g_eval['return'] <= dp_before['value'] + TOL,
                         'remediation_identity': all(v['identity_ok'] for v in rem.values()),
                         'three_edges_in_allowlist': all(len(set(v['removed'])) == K and set(v['removed']) <= set(candidates) for v in rem.values())}
    row['wall_seconds'] = time.perf_counter() - started
    row['peak_mib'] = F.pilot.peak_mib()
    row['status'] = 'complete'
    F.write_row(scratch, f'align_{manifest_seed}_{tail}', row)


def run(scratch):
    plan, _, _, _ = load_plan()
    live = [p for p in F.orphans()]
    if live:
        raise SystemExit(f'refused: orphan final workers {live}')
    jobs = [(f'align_{m}_{t}', [str(m), t]) for m in plan['holdout']['manifests'] for t in plan['holdout']['entries']]
    rows = Path(scratch) / 'rows'
    errors = Path(scratch) / 'stderr'
    errors.mkdir(parents=True, exist_ok=True)
    pending = [(n, a) for n, a in jobs if not (rows / f'{n}.json').exists()]
    running, codes, started = [], {}, time.perf_counter()
    while pending or running:
        while pending and len(running) < F.WORKERS:
            name, argv = pending.pop(0)
            handle = open(errors / f'{name}.txt', 'w', encoding='utf-8')
            running.append((subprocess.Popen([sys.executable, str(Path(__file__)), 'job', *argv, str(scratch)], cwd=str(ROOT),
                                             stdout=subprocess.DEVNULL, stderr=handle), handle, name))
        time.sleep(3)
        for item in list(running):
            if item[0].poll() is not None:
                item[1].close()
                codes[item[2]] = item[0].returncode
                running.remove(item)
    F.atomic_write(Path(scratch) / 'run_log.json', json.dumps({'codes': codes, 'wall_seconds': time.perf_counter() - started}, indent=1))
    print(json.dumps({'failed': [k for k, v in codes.items() if v], 'wall_seconds': time.perf_counter() - started}))


METRICS = [('return', 'Expected return', 'higher'), ('p_goal', 'P(goal)', 'higher'), ('p_detected', 'P(detected)', 'lower'),
           ('expected_actions', 'Expected actions', 'lower'), ('cold_latency_s', 'Cold inference latency (s)', 'lower'),
           ('warm_latency_s', 'Warm / cached latency per decision (s)', 'lower'), ('serving_ram_bytes', 'Peak serving RAM, cold (bytes)', 'lower'),
           ('cached_serving_ram_bytes', 'Serving RAM with a stored path (bytes)', 'lower'), ('training_seconds', 'Training time (s)', 'lower'),
           ('choke_delta_V', 'Choke top-3 delta_V', 'higher'), ('choke_delta_P_goal', 'Choke top-3 delta_P_goal', 'higher'),
           ('choke_coverage', 'Alternative-edge coverage', 'higher'), ('choke_goal_unreachable', 'Share of entries with no path to goal (top-3)', 'higher')]


def report(scratch):
    import reward_grounded_v2_final_report as R
    plan, final_plan, _, plan_sha = load_plan()
    groups = {str(g): ts for g, ts in plan['holdout']['groups'].items()}
    mseeds = plan['holdout']['manifests']
    q = final_rows()
    rows = {(r['manifest_seed'], r['entry']): r for r in F.load_rows(scratch, 'align_')}
    expected = len(mseeds) * len(plan['holdout']['entries'])
    complete = len(rows) == expected and all(r['status'] == 'complete' for r in rows.values())
    violations = [(k, n) for k, r in rows.items() for n, v in r['invariants'].items() if not v]
    cells = {}
    for (m, t), r in rows.items():
        qc = R.rl_cell(q[(m, t)])
        d, g = r['dijkstra_hop'], r['greedy_topo']
        ch = lambda x: {'choke_delta_V': x['delta_V'], 'choke_delta_P_goal': x['delta_P_goal'], 'choke_coverage': x['alternative_edge_coverage'],  # noqa: E731
                        'choke_goal_unreachable': float(x['goal_unreachable'])}
        cells[(m, t)] = {
            'q': {**{k: qc[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'cold_latency_s', 'warm_latency_s',
                                       'serving_ram_bytes', 'choke_delta_V', 'choke_delta_P_goal', 'choke_coverage', 'choke_goal_unreachable')},
                  'cached_serving_ram_bytes': qc['serving_ram_bytes'], 'training_seconds': qc['training_seconds']},
            'dijkstra_hop': {**{k: d[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions')}, 'cold_latency_s': d['cold_latency_s'],
                             'warm_latency_s': d['cached_latency_s'], 'serving_ram_bytes': d['cold_serving_ram_bytes'],
                             'cached_serving_ram_bytes': d['cached_serving_ram_bytes'], 'training_seconds': 0.0, **ch(d)},
            'greedy_topo': {**{k: g[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions')}, 'cold_latency_s': g['cold_latency_s'],
                            'warm_latency_s': g['warm_latency_s'], 'serving_ram_bytes': g['serving_ram_bytes'], 'training_seconds': 0.0, **ch(g)}}
    gv, tv = {}, {}
    for p in ('q', 'dijkstra_hop', 'greedy_topo'):
        for key, _, _ in METRICS:
            if all(key in cells[(m, t)][p] for m in mseeds for ts in groups.values() for t in ts):
                gv[(p, key)] = {gg: st.mean(st.mean(cells[(m, t)][p][key] for t in ts) for m in mseeds) for gg, ts in groups.items()}
                tv[(p, key)] = {t: st.mean(cells[(m, t)][p][key] for m in mseeds) for ts in groups.values() for t in ts}
    gv2 = {(('rl' if p == 'q' else p), k): v for (p, k), v in gv.items()}
    tv2 = {(('rl' if p == 'q' else p), k): v for (p, k), v in tv.items()}
    main, strengths, limits = [], [], []
    for key, label, direction in METRICS:
        mean = lambda p: st.mean(gv[(p, key)].values()) if (p, key) in gv else None  # noqa: E731
        row = {'metric': label, 'direction': direction, 'Q_learning': R.fmt(mean('q'), key), 'Dijkstra_fewest_hop': R.fmt(mean('dijkstra_hop'), key),
               'Greedy_topology': R.fmt(mean('greedy_topo'), key)}
        for opp, nm in (('dijkstra_hop', 'Dijkstra_fewest_hop'), ('greedy_topo', 'Greedy_topology')):
            c = R.compare(groups, gv2, tv2, key, direction, opp)
            if c is None:
                row[f'winner_vs_{nm}'] = 'n/a'
                continue
            win = 'Q' if c['rl_strength'] else (nm if (c['favour_rl_mean'] < -TOL and c['ci95'][1] < 0 and c['groups_w_t_l'][2] >= 6) else 'no clear winner')
            row[f'winner_vs_{nm}'] = win
            row[f'vs_{nm}_diff_favour_Q'] = round(c['favour_rl_mean'], 6)
            row[f'vs_{nm}_ci95'] = [round(x, 6) for x in c['ci95']]
            row[f'vs_{nm}_groups_WTL'] = c['groups_w_t_l']
            row[f'vs_{nm}_tasks_WTL'] = c['tasks_w_t_l']
            e = {'metric': label, 'opponent': nm.replace('_', ' '), 'Q': R.fmt(mean('q'), key), 'opponent_value': R.fmt(mean(opp), key),
                 'improvement_favour_Q': round(c['favour_rl_mean'], 6), 'ci95': [round(x, 6) for x in c['ci95']], 'groups_w_t_l': c['groups_w_t_l']}
            (strengths if c['rl_strength'] else limits).append(e)
        main.append(row)

    def write_csv(name, data):
        keys = list(dict.fromkeys(k for r in data for k in r)) if data else ['note']
        with open(OUT / name, 'w', encoding='utf-8', newline='') as h:
            w = csv.DictWriter(h, fieldnames=keys)
            w.writeheader()
            for r in data or [{'note': 'none'}]:
                w.writerow({k: json.dumps(v) if isinstance(v, list) else v for k, v in r.items()})
    write_csv('main_benchmark.csv', main)
    write_csv('rl_strengths_traditional.csv', strengths)
    write_csv('limitations_traditional.csv', limits)
    res = []
    for (m, t), r in sorted(rows.items()):
        res.append({'manifest_seed': m, 'entry': t, 'path_length': r['path_length'], 'dp_value': r['dp']['value'],
                    **{f'dijkstra_hop_{k}': v for k, v in r['dijkstra_hop'].items() if k not in ('top3',)},
                    **{f'greedy_topo_{k}': v for k, v in r['greedy_topo'].items() if k not in ('top3',)},
                    'dijkstra_hop_top3': ' '.join(r['dijkstra_hop']['top3']), 'greedy_topo_top3': ' '.join(r['greedy_topo']['top3']),
                    'dijkstra_hop_above_no_stop_dp': r['dijkstra_hop_above_no_stop_dp'], 'invariants_ok': all(r['invariants'].values())})
    write_csv('traditional_baseline_results.csv', res)
    grows = []
    for gg, ts in groups.items():
        r = {'group': gg, 'tasks': ' '.join(ts)}
        for key in ('return', 'p_goal', 'p_detected', 'expected_actions', 'choke_delta_V', 'choke_delta_P_goal', 'choke_coverage'):
            for p in ('q', 'dijkstra_hop', 'greedy_topo'):
                if (p, key) in gv:
                    r[f'{p}_{key}'] = round(gv[(p, key)][gg], 6)
        grows.append(r)
    write_csv('traditional_group_summary.csv', grows)
    smoke = yaml.safe_load((F.G / 'plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
    after = {
        'plan_sha256': plan_sha, 'complete': complete, 'rows': len(rows), 'expected_rows': expected, 'invariant_violations': violations,
        'dijkstra_hop_above_no_stop_dp_rows': sum(1 for r in rows.values() if r['dijkstra_hop_above_no_stop_dp']),
        'padding': {'dijkstra_hop_rows_padded': sum(1 for r in rows.values() if r['dijkstra_hop']['top3_padded']),
                    'dijkstra_hop_padded_edges': sum(r['dijkstra_hop']['top3_padded'] for r in rows.values()),
                    'greedy_topo_rows_padded': sum(1 for r in rows.values() if r['greedy_topo']['top3_padded'])},
        'old_locked_dependencies_unchanged': all(F.sha_file(p) == s for p, s in smoke['locked_dependencies'].items())
                                            and {p: F.sha_file(p) for p in smoke['locked_dependencies']} == before['old_locked_dependencies'],
        'inputs_unchanged': all(F.sha_file(p) == s for p, s in before['inputs'].items()),
        'final_evaluation_v1_unchanged': all(F.sha_file(p) == s for p, s in before['final_evaluation_v1_files'].items()),
        'alignment_files_unchanged': all(F.sha_file(p) == s for p, s in plan['files'].items()),
        'q_retrained': False, 'q_rows_reused': len(q), 'report_entries_new': False}
    (OUT / 'integrity_after.json').write_text(json.dumps(after, indent=1, default=str), encoding='utf-8')
    print(json.dumps({'complete': complete, 'violations': violations, 'strengths': [(s['metric'], s['opponent']) for s in strengths]}))
    print(json.dumps({k: after[k] for k in ('old_locked_dependencies_unchanged', 'inputs_unchanged', 'final_evaluation_v1_unchanged',
                                            'alignment_files_unchanged', 'padding', 'dijkstra_hop_above_no_stop_dp_rows')}))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'lock':
        lock()
    elif cmd == 'run':
        run(Path(sys.argv[2]))
    elif cmd == 'job':
        job(int(sys.argv[2]), sys.argv[3], sys.argv[4])
    elif cmd == 'report':
        report(Path(sys.argv[2]))
    else:
        raise SystemExit('unknown command')
