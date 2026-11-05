"""choke_remediation_v1: counterfactual edge-removal validation of choke-point rankings (plan .../choke_remediation_v1/plan.yaml).

    python scripts/reward_grounded_v2_choke.py lock
    python scripts/reward_grounded_v2_choke.py job <manifest_seed> <tail> <scratch>
    python scripts/reward_grounded_v2_choke.py run <scratch>
    python scripts/reward_grounded_v2_choke.py report <scratch>

Scope: graph-clone counterfactual validation only (no fix is recommended or applied to a real AD). Three rankers, each by its
OWN exact edge occupancy: q_goal_aware_filtered (frozen grounded-v2 C5, seeds 1-5, retrained and checked against the pilot's
recorded Q SHA), Dijkstra static-abort (static -ln ps path) and Greedy (registered definition). Each blocks exactly k edges
(k = 1, 3, 5; primary 3) from the same candidate allowlist; the exact DP of the counterfactual environment then measures the
optimal attacker. Phase 1 (rankings) finishes before any DP exists in the worker. No Q-table, checkpoint or trace is written.
"""
from __future__ import annotations

import hashlib
import json
import pickle
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

import reward_grounded_v2_pilot as pilot  # noqa: E402

OUT = ROOT / 'outputs/reward_reference_v2_grounded/choke_remediation_v1'
PLAN = OUT / 'plan.yaml'
PILOT_RUNS = ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1/runs.jsonl'
PILOT_BASE = ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1/baselines.jsonl'
FILES = ['configs/grounded_v2_c5_freeze.yaml', 'src/rladpath/experiment_v2/choke_ranking_v1.py',
         'scripts/reward_grounded_v2_choke.py', 'tests/test_choke_ranking_v1.py']
METHODS = ('q_goal_aware_filtered', 'dijkstra_stop', 'greedy')
BUDGETS = (1, 3, 5)
PRIMARY_BUDGET = 3
SEEDS = (1, 2, 3, 4, 5)
TOL = 1e-9


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def lock():
    pilot_plan, pilot_sha = pilot.load_plan()
    freeze = yaml.safe_load((ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf-8'))
    hp, episodes = pilot.c5_hp()
    if freeze['status'] != 'FROZEN' or freeze['hyper_parameters'] != hp or freeze['episodes'] != episodes:
        raise SystemExit('refused: freeze file differs from the pilot C5 configuration')
    plan = {
        'plan_version': 'choke-remediation-v1', 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'scope_note': 'Counterfactual validation on graph clones: removing an edge = deleting that action from the simulated '
                      'action set. No fix is recommended or applied to a real Active Directory.',
        'pilot_plan_sha256': pilot_sha, 'pilot_runs_sha256': hashlib.sha256(PILOT_RUNS.read_bytes()).hexdigest(),
        'pilot_baselines_sha256': hashlib.sha256(PILOT_BASE.read_bytes()).hexdigest(),
        'files': {p: sha_file(p) for p in FILES},
        'frozen_q': {'config': 'configs/grounded_v2_c5_freeze.yaml', 'method': 'q_goal_aware_filtered', 'hyper_parameters': hp,
                     'episodes': episodes, 'seeds': list(SEEDS),
                     'reproduction_check': 'retrained Q-table SHA-256 must equal the q_sha256 the pilot recorded for the same run'},
        'tasks': pilot_plan['entries'], 'groups': pilot_plan['groups'], 'manifest_seeds': pilot_plan['manifest_seeds'],
        'rankers': {
            'q_goal_aware_filtered': 'exact edge occupancy of the greedy frozen-Q policy (q_chooser) on the unfiltered GroundedEnv, per seed',
            'dijkstra_stop': 'static max-success path (-ln ps, planned once); occupancy of the i-th path edge = P(path reaches step i)',
            'greedy': 'exact edge occupancy of the registered Greedy policy (highest ps among the goal-aware filter offer, smallest id ties)'},
        'ranking_rule': 'occupancy descending, ties by the manifest edge_key; exactly k edges; if fewer than k edges have positive '
                        'occupancy, pad with zero-occupancy candidates in edge_key order (padding is reported)',
        'no_dp_in_ranking': 'every ranking of a (manifest, task) is computed before any DP exists in that worker',
        'candidate_allowlist': 'every action of the target dependency slice (4,366 edges), identical for all three rankers',
        'budgets': list(BUDGETS), 'primary_budget': PRIMARY_BUDGET,
        'measurement': {'oracle': 'exact DP (grounded_exact_eval_v2.solve) of the counterfactual env, same graph / manifest / horizon',
                        'metrics': {'delta_V': 'DP value before - after (higher = stronger reduction of the optimal attacker return)',
                                    'delta_P_goal': 'P(goal) of the DP policy before - after',
                                    'delta_P_detected': 'P(detected) of the DP policy after - before (reported)',
                                    'goal_unreachable': 'after removal the DP policy reaches the goal with probability 0',
                                    'alternative_edge_coverage': 'share of the ORIGINAL DP policy edge occupancy carried by the removed edges',
                                    'alternative_edges_after': 'edges with positive DP occupancy after removal that had none before'}},
        'aggregation': ['Q: mean over seeds 1-5 of a (manifest, task); baselines are seedless',
                        'mean over the equivalent tasks of a group, per manifest', 'mean over the 3 manifests, per group',
                        'overall = unweighted mean of the 8 groups'],
        'decision_at_primary_budget': {
            'Q_CHOKE_WIN_BOTH': 'overall delta_V(Q) - delta_V(Dijkstra) >= 1.0 AND overall delta_V(Q) - delta_V(Greedy) >= 1.0 AND Q wins '
                                '(difference > 1e-9) >= 5/8 groups against EACH baseline AND every method blocked exactly 3 edges in '
                                'every row AND 45/45 task x manifest complete AND no invariant violation',
            'CHOKE_REMEDIATION_NO_WIN': 'otherwise (reason recorded)',
            'secondary_p_goal': 'overall delta_P_goal(Q) - each baseline >= 0.01 AND >= 5/8 groups against both (reported, not a substitute)'},
        'invariants': ['retrained Q SHA == pilot recorded SHA (all 225)', 'Dijkstra path == pilot path for the (manifest, task)',
                       'blocked edges == k and inside the allowlist', 'DP before == pilot DP value within 1e-9',
                       'return identity of every DP evaluation <= 1e-9', 'manifest SHA of every env == plan manifest SHA'],
        'dp_deadline_seconds': 2700, 'parallel_workers': 4, 'worker_timeout_seconds': 7200,
        'on_win': 'record Q_CHOKE_WIN_BOTH, freeze the ranking method, stop for approval of the final 41-entry run',
        'on_no_win': 'record CHOKE_REMEDIATION_NO_WIN, do not change ranking or budget, stop for approval of the final path-disruption experiment',
        'stop_rule': 'No 41 report entries, no seeds 101-105, no Q tuning, no new ranker or budget after seeing results.',
        'outputs': ['plan.yaml', 'rows.jsonl', 'aggregate.json', 'CHOKE_REPORT.md', 'integrity_report.json'],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))))


def load_plan():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    pilot_plan, pilot_sha = pilot.load_plan()
    bad = [p for p, s in plan['files'].items() if sha_file(p) != s]
    if (pilot_sha != plan['pilot_plan_sha256'] or bad
            or hashlib.sha256(PILOT_RUNS.read_bytes()).hexdigest() != plan['pilot_runs_sha256']
            or hashlib.sha256(PILOT_BASE.read_bytes()).hexdigest() != plan['pilot_baselines_sha256']):
        raise SystemExit(f'refused: changed files {bad}')
    return plan, pilot_plan, sha_file(str(PLAN.relative_to(ROOT)))


def job(manifest_seed, tail, scratch):
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    from rladpath.experiment_v2 import grounded_static_baselines as gsb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_q_trainer_v2 as gq
    sys.setrecursionlimit(10_000)
    plan, pilot_plan, plan_sha = load_plan()
    if manifest_seed not in plan['manifest_seeds'] or tail not in plan['tasks']:
        raise SystemExit('refused: outside the plan')
    hp, episodes = plan['frozen_q']['hyper_parameters'], plan['frozen_q']['episodes']
    pilot_q = {r['seed']: r['q_sha256'] for r in read_jsonl(PILOT_RUNS) if r['variant'] == 'q_goal_aware_filtered'
               and r['manifest_seed'] == manifest_seed and r['entry'] == tail}
    pilot_base = next(r for r in read_jsonl(PILOT_BASE) if r['manifest_seed'] == manifest_seed and r['entry'] == tail)
    out = {'manifest_seed': manifest_seed, 'entry': tail, 'plan_sha256': plan_sha, 'rankings': [], 'rows': [], 'status': 'started'}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, sha = pilot.make_env(pilot_plan, manifest_seed, tail)
        manifest = gt2.load_manifest((ROOT / pilot_plan['manifests'][manifest_seed]['path']).read_bytes(), sha)
        graph, actions = env.base_env.G, env.actions_dict
        candidates = sorted(actions)
        edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
        # ---- phase 1: rankings, no DP anywhere in this process yet ----
        rankings = []
        for seed in plan['frozen_q']['seeds']:
            t = time.perf_counter()
            q, _ = gq.train(env, seed, hp, episodes, filtered=True, expected_manifest_sha256=sha)
            q_sha = hashlib.sha256(pickle.dumps(q, protocol=4)).hexdigest()
            occ = cr.policy_occupancy(env, q_chooser(env, q))
            rankings.append({'method': 'q_goal_aware_filtered', 'seed': seed, 'occupancy': occ, 'q_sha256': q_sha,
                             'q_sha_matches_pilot': q_sha == pilot_q[seed], 'train_seconds': time.perf_counter() - t})
            del q
        path = gsb.plan_max_success_path(env, expected_manifest_sha256=sha)
        rankings.append({'method': 'dijkstra_stop', 'seed': None, 'occupancy': cr.static_path_occupancy(env, path), 'path': path,
                         'path_matches_pilot': path == pilot_base['dijkstra_stop']['path']})
        rankings.append({'method': 'greedy', 'seed': None, 'occupancy': cr.policy_occupancy(env, gsb.greedy_chooser(env, sha))})
        for r in rankings:
            r['top'] = {k: cr.rank_edges(r['occupancy'], candidates, k, edge_key) for k in plan['budgets']}
        out['ranking_seconds'] = time.perf_counter() - started
        # ---- phase 2: exact DP measurement ----
        def measure(e):
            dp = ev.solve(e, deadline=time.perf_counter() + plan['dp_deadline_seconds'], expected_manifest_sha256=sha)
            res = ev.evaluate(e, dp['choose'], expected_manifest_sha256=sha)
            occ = cr.policy_occupancy(e, dp['choose'])
            return {'value': dp['value'], 'p_goal': res['p_goal'], 'p_detected': res['p_detected'], 'expected_actions': res['expected_actions'],
                    'identity_error': res['identity_error'], 'eval_minus_value': abs(res['return'] - dp['value']), 'occupancy': occ}
        t = time.perf_counter()
        before = measure(env)
        out['dp_before'] = {k: v for k, v in before.items() if k != 'occupancy'}
        out['dp_before_matches_pilot'] = abs(before['value'] - pilot_base['dp']['value']) <= TOL
        occ_total = sum(before['occupancy'].values())
        cache = {}
        for r in rankings:
            for k in plan['budgets']:
                removed, padded = r['top'][k]
                key = frozenset(removed)
                if key not in cache:
                    cache[key] = measure(cr.remove_edges(env, graph, actions, removed, manifest))
                after = cache[key]
                out['rows'].append({
                    'method': r['method'], 'seed': r['seed'], 'k': k, 'removed': removed, 'padded': padded,
                    'own_occupancy_removed': sum(r['occupancy'].get(a, 0.0) for a in removed),
                    'value_after': after['value'], 'delta_V': before['value'] - after['value'],
                    'p_goal_after': after['p_goal'], 'delta_P_goal': before['p_goal'] - after['p_goal'],
                    'p_detected_after': after['p_detected'], 'delta_P_detected': after['p_detected'] - before['p_detected'],
                    'expected_actions_after': after['expected_actions'], 'goal_unreachable': after['p_goal'] == 0.0,
                    'alternative_edge_coverage': sum(before['occupancy'].get(a, 0.0) for a in removed) / occ_total if occ_total else 0.0,
                    'alternative_edges_after': sum(1 for a, v in after['occupancy'].items() if v > 0.0 and before['occupancy'].get(a, 0.0) == 0.0),
                    'invariants': {'blocked_k': len(removed) == k and len(set(removed)) == k, 'in_allowlist': set(removed) <= set(candidates),
                                   'identity_after': after['identity_error'] <= TOL and after['eval_minus_value'] <= TOL,
                                   'q_sha': r.get('q_sha_matches_pilot', True), 'dijkstra_path': r.get('path_matches_pilot', True),
                                   'dp_before': out['dp_before_matches_pilot'] and before['identity_error'] <= TOL,
                                   'manifest': env.manifest_sha256 == sha}})
        out['dp_seconds'] = time.perf_counter() - t
        out['distinct_removed_sets'] = len(cache)
        out['rankings'] = [{k: v for k, v in r.items() if k != 'occupancy'} | {'positive_occupancy_edges': sum(1 for v in r['occupancy'].values() if v > 0)}
                           for r in rankings]
    out['peak_mib'] = pilot.peak_mib()
    out['wall_seconds'] = time.perf_counter() - started
    out['status'] = 'complete'
    folder = Path(scratch) / 'rows'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{manifest_seed}_{tail}.json').write_text(json.dumps(out, default=str), encoding='utf-8')


def run(scratch):
    plan, _, plan_sha = load_plan()
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    before = {p: sha_file(p) for p in smoke['locked_dependencies']}
    queue = [(m, t) for m in plan['manifest_seeds'] for t in plan['tasks']]
    errors = Path(scratch) / 'stderr'
    errors.mkdir(parents=True, exist_ok=True)
    running, log, started = [], {}, time.perf_counter()
    while queue or running:
        while queue and len(running) < plan['parallel_workers']:
            m, t = queue.pop(0)
            handle = open(errors / f'{m}_{t}.txt', 'w', encoding='utf-8')
            cmd = [sys.executable, str(Path(__file__)), 'job', str(m), t, str(scratch)]
            running.append((subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=handle), handle, f'{m}_{t}', time.perf_counter()))
        time.sleep(3)
        for item in list(running):
            if item[0].poll() is None and time.perf_counter() - item[3] > plan['worker_timeout_seconds']:
                item[0].kill()
                item[0].wait()
            if item[0].poll() is not None:
                item[1].close()
                log[item[2]] = item[0].returncode
                running.remove(item)
    (Path(scratch) / 'run_log.json').write_text(json.dumps({'plan_sha256': plan_sha, 'returncodes': log, 'integrity_before': before,
                                                            'wall_seconds': time.perf_counter() - started}, indent=1), encoding='utf-8')
    print(json.dumps({'returncodes': log, 'wall_seconds': time.perf_counter() - started}))


def aggregate(rows, plan, k, metric):
    """{method: {'overall': x, 'group': {g: x}}} with the plan's unit order."""
    groups = {str(g): ts for g, ts in plan['groups'].items()}
    out = {}
    for method in METHODS:
        cell = {}
        for m in plan['manifest_seeds']:
            for t in plan['tasks']:
                vals = [r[metric] for r in rows if r['method'] == method and r['k'] == k and r['manifest_seed'] == m and r['entry'] == t]
                cell[(m, t)] = st.mean(vals) if vals else None
        if any(v is None for v in cell.values()):
            out[method] = None
            continue
        group = {g: st.mean(st.mean(cell[(m, t)] for t in ts) for m in plan['manifest_seeds']) for g, ts in groups.items()}
        out[method] = {'overall': st.mean(group.values()), 'group': group}
    return out


def report(scratch):
    plan, _, plan_sha = load_plan()
    jobs = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(scratch) / 'rows').glob('*.json'))]
    log = json.loads((Path(scratch) / 'run_log.json').read_text(encoding='utf-8'))
    rows = [{**r, 'manifest_seed': j['manifest_seed'], 'entry': j['entry']} for j in jobs if j['status'] == 'complete' for r in j['rows']]
    complete = len([j for j in jobs if j['status'] == 'complete']) == len(plan['manifest_seeds']) * len(plan['tasks'])
    expected_rows = len(plan['manifest_seeds']) * len(plan['tasks']) * len(plan['budgets']) * (len(plan['frozen_q']['seeds']) + 2)
    violations = [r for r in rows if not all(r['invariants'].values())]
    metrics = ('delta_V', 'delta_P_goal', 'delta_P_detected', 'goal_unreachable', 'alternative_edge_coverage', 'alternative_edges_after',
               'padded', 'own_occupancy_removed')
    agg = {k: {m: aggregate([{**r, 'goal_unreachable': float(r['goal_unreachable'])} for r in rows], plan, k, m) for m in metrics}
           for k in plan['budgets']}
    k = plan['primary_budget']
    dv, dp = agg[k]['delta_V'], agg[k]['delta_P_goal']
    decision = {'complete_45': complete, 'rows': len(rows), 'expected_rows': expected_rows, 'invariant_violations': len(violations)}
    if complete and len(rows) == expected_rows and all(dv[m] for m in METHODS):
        q = dv['q_goal_aware_filtered']
        diff = {b: q['overall'] - dv[b]['overall'] for b in ('dijkstra_stop', 'greedy')}
        wins = {b: sum(1 for g in q['group'] if q['group'][g] - dv[b]['group'][g] > TOL) for b in ('dijkstra_stop', 'greedy')}
        same_count = all(r['invariants']['blocked_k'] for r in rows if r['k'] == k)
        qp = dp['q_goal_aware_filtered']
        pdiff = {b: qp['overall'] - dp[b]['overall'] for b in ('dijkstra_stop', 'greedy')}
        pwins = {b: sum(1 for g in qp['group'] if qp['group'][g] - dp[b]['group'][g] > TOL) for b in ('dijkstra_stop', 'greedy')}
        checks = {'delta_V_vs_dijkstra_ge_1': diff['dijkstra_stop'] >= 1.0, 'delta_V_vs_greedy_ge_1': diff['greedy'] >= 1.0,
                  'groups_vs_dijkstra_ge_5': wins['dijkstra_stop'] >= 5, 'groups_vs_greedy_ge_5': wins['greedy'] >= 5,
                  'same_blocked_count': same_count, 'complete_45': complete, 'no_violation': not violations}
        decision.update(delta_V_difference=diff, group_wins=wins, checks=checks,
                        secondary_p_goal={'difference': pdiff, 'group_wins': pwins,
                                          'met': all(v >= 0.01 for v in pdiff.values()) and all(v >= 5 for v in pwins.values())},
                        outcome='Q_CHOKE_WIN_BOTH' if all(checks.values()) else 'CHOKE_REMEDIATION_NO_WIN',
                        reason=[c for c, ok in checks.items() if not ok])
    else:
        decision.update(outcome='CHOKE_REMEDIATION_NO_WIN', reason=['incomplete or missing rows'])
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / 'rows.jsonl', 'w', encoding='utf-8') as handle:
        for r in rows:
            handle.write(json.dumps(r, default=str) + '\n')
    side = {'rankings': [{'manifest_seed': j['manifest_seed'], 'entry': j['entry'], **{k2: v for k2, v in rk.items() if k2 != 'top'},
                          'top': {str(kk): vv for kk, vv in rk['top'].items()}} for j in jobs for rk in j['rankings']],
            'dp_before': [{'manifest_seed': j['manifest_seed'], 'entry': j['entry'], **j['dp_before'], 'matches_pilot': j['dp_before_matches_pilot']} for j in jobs],
            'timing': [{'manifest_seed': j['manifest_seed'], 'entry': j['entry'], 'ranking_seconds': j['ranking_seconds'], 'dp_seconds': j['dp_seconds'],
                        'distinct_removed_sets': j['distinct_removed_sets'], 'peak_mib': j['peak_mib'], 'wall_seconds': j['wall_seconds']} for j in jobs]}
    (OUT / 'aggregate.json').write_text(json.dumps({'plan_sha256': plan_sha, 'decision': decision,
                                                    'aggregate': {str(kk): v for kk, v in agg.items()}, 'jobs': side,
                                                    'returncodes': log['returncodes'], 'wall_seconds': log['wall_seconds']}, indent=1, default=str),
                                        encoding='utf-8')
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    after = {p: sha_file(p) for p in smoke['locked_dependencies']}
    pilot.load_plan()
    integrity = {'plan_sha256': plan_sha, 'old_dependencies_unchanged': after == log['integrity_before'] and all(after[p] == s for p, s in smoke['locked_dependencies'].items()),
                 'choke_files_unchanged': all(sha_file(p) == s for p, s in plan['files'].items()), 'pilot_plan_runs_baselines_unchanged': True,
                 'q_tables_written': 0, 'report_entries_opened': False, 'seeds_101_105_used': False}
    (OUT / 'integrity_report.json').write_text(json.dumps(integrity, indent=1), encoding='utf-8')
    print(json.dumps({k2: v for k2, v in decision.items()}, default=str))
    print(json.dumps(integrity))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'lock':
        lock()
    elif cmd == 'job':
        job(int(sys.argv[2]), sys.argv[3], sys.argv[4])
    elif cmd == 'run':
        run(Path(sys.argv[2]))
    elif cmd == 'report':
        report(Path(sys.argv[2]))
    else:
        raise SystemExit('unknown command')
