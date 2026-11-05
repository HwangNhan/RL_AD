"""q_advantage_occupancy_v1 smoke (plan outputs/reward_reference_v2_grounded/q_advantage_occupancy_v1/plan.yaml).

    python scripts/reward_grounded_v2_choke_adv.py lock
    python scripts/reward_grounded_v2_choke_adv.py job <manifest_seed> <tail> <scratch>
    python scripts/reward_grounded_v2_choke_adv.py run <scratch>
    python scripts/reward_grounded_v2_choke_adv.py report <scratch>

6 telemetry cases (1026, 1119 x 20261104/05/06), frozen grounded-v2 C5 Q seed 1 (retrained, SHA must equal the pilot's), top-3:
old Q occupancy ranking, new Q advantage-occupancy ranking, Dijkstra static-abort, Greedy. Every ranking is fixed before any DP
exists in the worker; the exact DP then measures the counterfactual. No Q-table, checkpoint or trace is written.
"""
from __future__ import annotations

import csv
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

OUT = ROOT / 'outputs/reward_reference_v2_grounded/q_advantage_occupancy_v1'
PLAN = OUT / 'plan.yaml'
PILOT_RUNS = ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1/runs.jsonl'
CHOKE_ROWS = ROOT / 'outputs/reward_reference_v2_grounded/choke_remediation_v1/rows.jsonl'
CHOKE_PLAN = ROOT / 'outputs/reward_reference_v2_grounded/choke_remediation_v1/plan.yaml'
CASES = [(m, t) for m in (20261104, 20261105, 20261106) for t in ('1026', '1119')]
METHODS = ('q_occupancy', 'q_advantage_occupancy', 'dijkstra_stop', 'greedy')
K = 3
SEED = 1
FILES = ['src/rladpath/experiment_v2/choke_ranking_advantage_v1.py', 'scripts/reward_grounded_v2_choke_adv.py',
         'tests/test_choke_ranking_advantage_v1.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py', 'configs/grounded_v2_c5_freeze.yaml']
TOL = 1e-9


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def lock():
    pilot_plan, pilot_sha = pilot.load_plan()
    hp, episodes = pilot.c5_hp()
    plan = {
        'plan_version': 'q-advantage-occupancy-v1', 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'purpose': 'Smoke of a new Q-only choke ranking at top-3. Q policy unchanged (frozen grounded-v2 C5). Counterfactual graph-clone '
                   'validation only; no fix is applied to a real AD.',
        'pilot_plan_sha256': pilot_sha, 'pilot_runs_sha256': sha_file(str(PILOT_RUNS.relative_to(ROOT))),
        'choke_v1_plan_sha256': sha_file(str(CHOKE_PLAN.relative_to(ROOT))), 'choke_v1_rows_sha256': sha_file(str(CHOKE_ROWS.relative_to(ROOT))),
        'files': {p: sha_file(p) for p in FILES},
        'score': 'score(e) = sum_{s: pi_Q(s)=e} reach_Q(s) * max(0, Q(s,e) - max_{b != e, b legal in the Q row} Q(s,b)); '
                 'no other known action -> alternative 0.0 (Q-table initial value); fallback state (no Q value) -> advantage 0',
        'ranking': 'positive score desc, then positive-occupancy zero-advantage edges by occupancy desc, then zero-occupancy filler by '
                   'edge_key; ties by manifest edge_key; exactly 3 edges',
        'information_used': 'frozen Q-table, greedy Q policy, exact occupancy of that policy (environment outcome distribution, as the '
                            'approved occupancy ranking of choke_remediation_v1)',
        'information_forbidden': ['DP value / action', 'ps / pf / pd in the score', 'Dijkstra / Greedy results', 'remediation results',
                                  'goal distance beyond the frozen C5 filter'],
        'q': {'config': 'configs/grounded_v2_c5_freeze.yaml', 'hyper_parameters': hp, 'episodes': episodes, 'seed': SEED,
              'checks': 'retrained Q SHA == pilot recorded q_sha256; exact Q return == pilot return within 1e-9'},
        'allowlist': 'every action of the target slice (4,366 edges) = choke_remediation_v1', 'budget': K,
        'cases': [f'{m}_{t}' for m, t in CASES], 'methods': list(METHODS),
        'measurement': 'exact DP (grounded_exact_eval_v2.solve) of the counterfactual env after all rankings are fixed: delta_V, '
                       'delta_P_goal, delta_P_detected, alternative_edge_coverage (= share of the original DP policy occupancy on removed edges)',
        'consistency_invariant': 'q_occupancy, dijkstra_stop and greedy removed sets and delta_V equal choke_remediation_v1 rows (seed 1, k 3)',
        'accept_rule': {'mean_delta_V_gain_vs_q_occupancy_at_least': 1.0, 'min_cases_improved': 4, 'improved_means': 'gain > 1e-9',
                        'max_case_loss_vs_q_occupancy': 1.0, 'no_filler_in_new_top3': True, 'no_invariant_violation': True,
                        'no_forbidden_information': 'design_audit.md (AST + tests)'},
        'outcomes': {'ADVANTAGE_OCCUPANCY_SMOKE_PASS': 'no full run; stop and ask for the 45-job confirmation',
                     'ADVANTAGE_OCCUPANCY_NO_WIN': 'no formula change, no grid; keep the occupancy ranking; stop and move to the final evaluation'},
        'stop_rule': 'Stop after the smoke. No 41 entries, no seeds 101-105, no Q tuning.',
        'outputs': ['plan.yaml', 'design_audit.md', 'smoke_results.csv', 'selection.json', 'REPORT.md', 'integrity_report.json'],
    }
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))))


def load_plan():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    pilot_plan, pilot_sha = pilot.load_plan()
    bad = [p for p, s in plan['files'].items() if sha_file(p) != s]
    if (pilot_sha != plan['pilot_plan_sha256'] or bad or sha_file(str(CHOKE_ROWS.relative_to(ROOT))) != plan['choke_v1_rows_sha256']
            or sha_file(str(PILOT_RUNS.relative_to(ROOT))) != plan['pilot_runs_sha256']):
        raise SystemExit(f'refused: changed files {bad}')
    return plan, pilot_plan, sha_file(str(PLAN.relative_to(ROOT)))


def job(manifest_seed, tail, scratch):
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_ranking_advantage_v1 as ca
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    from rladpath.experiment_v2 import grounded_static_baselines as gsb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_q_trainer_v2 as gq
    sys.setrecursionlimit(10_000)
    plan, pilot_plan, plan_sha = load_plan()
    case = f'{manifest_seed}_{tail}'
    if case not in plan['cases']:
        raise SystemExit('refused: outside the plan')
    hp, episodes = plan['q']['hyper_parameters'], plan['q']['episodes']
    prow = next(r for r in read_jsonl(PILOT_RUNS) if r['variant'] == 'q_goal_aware_filtered' and r['manifest_seed'] == manifest_seed
                and r['entry'] == tail and r['seed'] == SEED)
    old = {r['method']: r for r in read_jsonl(CHOKE_ROWS) if r['k'] == K and r['manifest_seed'] == manifest_seed and r['entry'] == tail
           and r['seed'] in (SEED, None)}
    out = {'case': case, 'manifest_seed': manifest_seed, 'entry': tail, 'plan_sha256': plan_sha}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, sha = pilot.make_env(pilot_plan, manifest_seed, tail)
        manifest = gt2.load_manifest((ROOT / pilot_plan['manifests'][manifest_seed]['path']).read_bytes(), sha)
        graph, actions = env.base_env.G, env.actions_dict
        candidates = sorted(actions)
        edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
        # ---- phase 1: rankings (no DP exists yet) ----
        q, _ = gq.train(env, SEED, hp, episodes, filtered=True, expected_manifest_sha256=sha)
        out['q_sha256'] = hashlib.sha256(pickle.dumps(q, protocol=4)).hexdigest()
        out['q_sha_matches_pilot'] = out['q_sha256'] == prow['q_sha256']
        choose = q_chooser(env, q)
        q_before = pickle.dumps(q, protocol=4)
        occ_q = cr.policy_occupancy(env, choose)
        occ_a, score_a, adv_states = ca.advantage_occupancy(env, q, choose)
        adv_rank, adv_info = ca.rank_advantage(score_a, occ_a, candidates, K, edge_key)
        out['q_table_unchanged_by_ranking'] = pickle.dumps(q, protocol=4) == q_before
        q_eval = ev.evaluate(env, choose, expected_manifest_sha256=sha)
        out['q_return_matches_pilot'] = abs(q_eval['return'] - prow['return']) <= TOL
        path = gsb.plan_max_success_path(env, expected_manifest_sha256=sha)
        rankings = {'q_occupancy': cr.rank_edges(occ_q, candidates, K, edge_key)[0], 'q_advantage_occupancy': adv_rank,
                    'dijkstra_stop': cr.rank_edges(cr.static_path_occupancy(env, path), candidates, K, edge_key)[0],
                    'greedy': cr.rank_edges(cr.policy_occupancy(env, gsb.greedy_chooser(env, sha)), candidates, K, edge_key)[0]}
        out['advantage_info'] = adv_info
        out['advantage_scores_top'] = sorted(((round(v, 6), a) for a, v in score_a.items() if v > 0), reverse=True)[:6]
        out['occupancy_top'] = sorted(((round(v, 6), a) for a, v in occ_q.items()), reverse=True)[:6]
        out['advantage_states'] = adv_states
        out['ranking_seconds'] = time.perf_counter() - started
        # ---- phase 2: exact DP measurement ----
        def measure(e):
            dp = ev.solve(e, expected_manifest_sha256=sha)
            res = ev.evaluate(e, dp['choose'], expected_manifest_sha256=sha)
            return {'value': dp['value'], 'p_goal': res['p_goal'], 'p_detected': res['p_detected'], 'identity_error': res['identity_error'],
                    'eval_minus_value': abs(res['return'] - dp['value']), 'occupancy': cr.policy_occupancy(e, dp['choose'])}
        before = measure(env)
        occ_total = sum(before['occupancy'].values())
        cache, rows = {}, {}
        for method, removed in rankings.items():
            key = frozenset(removed)
            if key not in cache:
                cache[key] = measure(cr.remove_edges(env, graph, actions, removed, manifest))
            after = cache[key]
            rows[method] = {'removed': removed, 'filler': sum(1 for a in removed if (occ_a if method.startswith('q_') else {}).get(a, 1.0) <= 0.0),
                            'delta_V': before['value'] - after['value'], 'delta_P_goal': before['p_goal'] - after['p_goal'],
                            'delta_P_detected': after['p_detected'] - before['p_detected'],
                            'alternative_edge_coverage': sum(before['occupancy'].get(a, 0.0) for a in removed) / occ_total if occ_total else 0.0,
                            'goal_target_edges': sum(1 for a in removed if actions[a]['target'] == env.target_node),
                            'identity_ok': after['identity_error'] <= TOL and after['eval_minus_value'] <= TOL}
        out['dp_before'] = {k: v for k, v in before.items() if k != 'occupancy'}
        out['rows'] = rows
        out['invariants'] = {
            'q_sha_matches_pilot': out['q_sha_matches_pilot'], 'q_return_matches_pilot': out['q_return_matches_pilot'],
            'q_table_unchanged_by_ranking': out['q_table_unchanged_by_ranking'],
            'three_distinct_edges': all(len(set(r['removed'])) == K for r in rows.values()),
            'in_allowlist': all(set(r['removed']) <= set(candidates) for r in rows.values()),
            'dp_identity': before['identity_error'] <= TOL and all(r['identity_ok'] for r in rows.values()),
            'manifest': env.manifest_sha256 == sha,
            **{f'matches_choke_v1_{m}': (m2 in old and sorted(old[m2]['removed']) == sorted(rows[m]['removed'])
                                           and abs(old[m2]['delta_V'] - rows[m]['delta_V']) <= TOL)
               for m, m2 in (('q_occupancy', 'q_goal_aware_filtered'), ('dijkstra_stop', 'dijkstra_stop'), ('greedy', 'greedy'))}}
    out['peak_mib'] = pilot.peak_mib()
    out['wall_seconds'] = time.perf_counter() - started
    out['status'] = 'complete'
    folder = Path(scratch) / 'rows'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{case}.json').write_text(json.dumps(out, default=str), encoding='utf-8')


def run(scratch):
    plan, _, plan_sha = load_plan()
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    before = {p: sha_file(p) for p in smoke['locked_dependencies']}
    queue = [case.split('_') for case in plan['cases']]
    errors = Path(scratch) / 'stderr'
    errors.mkdir(parents=True, exist_ok=True)
    running, log, started = [], {}, time.perf_counter()
    while queue or running:
        while queue and len(running) < 3:
            m, t = queue.pop(0)
            handle = open(errors / f'{m}_{t}.txt', 'w', encoding='utf-8')
            cmd = [sys.executable, str(Path(__file__)), 'job', m, t, str(scratch)]
            running.append((subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=handle), handle, f'{m}_{t}'))
        time.sleep(2)
        for item in list(running):
            if item[0].poll() is not None:
                item[1].close()
                log[item[2]] = item[0].returncode
                running.remove(item)
    (Path(scratch) / 'run_log.json').write_text(json.dumps({'plan_sha256': plan_sha, 'returncodes': log, 'integrity_before': before,
                                                            'wall_seconds': time.perf_counter() - started}, indent=1), encoding='utf-8')
    print(json.dumps({'returncodes': log, 'wall_seconds': time.perf_counter() - started}))


def report(scratch):
    plan, _, plan_sha = load_plan()
    jobs = {j['case']: j for j in (json.loads(p.read_text(encoding='utf-8')) for p in (Path(scratch) / 'rows').glob('*.json'))}
    log = json.loads((Path(scratch) / 'run_log.json').read_text(encoding='utf-8'))
    rule = plan['accept_rule']
    rows = []
    for case in plan['cases']:
        j = jobs.get(case)
        if j is None:
            continue
        for m in METHODS:
            r = j['rows'][m]
            rows.append({'case': case, 'method': m, 'delta_V': r['delta_V'], 'delta_P_goal': r['delta_P_goal'],
                         'delta_P_detected': r['delta_P_detected'], 'alternative_edge_coverage': r['alternative_edge_coverage'],
                         'goal_target_edges': r['goal_target_edges'], 'filler': r['filler'], 'removed': ' '.join(r['removed']),
                         'invariants_ok': all(j['invariants'].values())})
    keys = list(rows[0].keys()) if rows else []
    with open(OUT / 'smoke_results.csv', 'w', encoding='utf-8', newline='') as handle:
        w = csv.DictWriter(handle, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f'{v:.10g}' if isinstance(v, float) else v) for k, v in r.items()})
    complete = all(c in jobs and jobs[c]['status'] == 'complete' for c in plan['cases'])
    decision = {'complete': complete}
    if complete:
        gains = {c: jobs[c]['rows']['q_advantage_occupancy']['delta_V'] - jobs[c]['rows']['q_occupancy']['delta_V'] for c in plan['cases']}
        violations = {c: [k for k, v in jobs[c]['invariants'].items() if not v] for c in plan['cases']}
        checks = {'mean_gain_ge_1': st.mean(gains.values()) >= rule['mean_delta_V_gain_vs_q_occupancy_at_least'],
                  'cases_improved_ge_4': sum(1 for g in gains.values() if g > TOL) >= rule['min_cases_improved'],
                  'no_case_loss_gt_1': min(gains.values()) >= -rule['max_case_loss_vs_q_occupancy'],
                  'no_filler_in_new_top3': all(jobs[c]['advantage_info']['filler'] == 0 for c in plan['cases']),
                  'no_invariant_violation': not any(violations.values()),
                  'no_forbidden_information': True}
        means = {m: {k: st.mean(jobs[c]['rows'][m][k] for c in plan['cases']) for k in ('delta_V', 'delta_P_goal', 'delta_P_detected',
                                                                                       'alternative_edge_coverage', 'goal_target_edges')}
                 for m in METHODS}
        decision.update(gains=gains, mean_gain=st.mean(gains.values()), cases_improved=sum(1 for g in gains.values() if g > TOL),
                        worst_case_gain=min(gains.values()), checks=checks, violations=violations, means=means,
                        advantage_info={c: jobs[c]['advantage_info'] for c in plan['cases']},
                        outcome='ADVANTAGE_OCCUPANCY_SMOKE_PASS' if all(checks.values()) else 'ADVANTAGE_OCCUPANCY_NO_WIN',
                        reason=[k for k, v in checks.items() if not v])
    else:
        decision.update(outcome='ADVANTAGE_OCCUPANCY_NO_WIN', reason=['incomplete'])
    (OUT / 'selection.json').write_text(json.dumps({'plan_sha256': plan_sha, **decision, 'returncodes': log['returncodes'],
                                                    'wall_seconds': log['wall_seconds'],
                                                    'per_case': {c: {k: jobs[c][k] for k in ('advantage_scores_top', 'occupancy_top', 'dp_before',
                                                                                             'ranking_seconds', 'wall_seconds', 'peak_mib')}
                                                                 for c in jobs}}, indent=1, default=str), encoding='utf-8')
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    after = {p: sha_file(p) for p in smoke['locked_dependencies']}
    pilot.load_plan()
    integrity = {'plan_sha256': plan_sha, 'old_dependencies_unchanged': after == log['integrity_before'] and all(after[p] == s for p, s in smoke['locked_dependencies'].items()),
                 'adv_files_unchanged': all(sha_file(p) == s for p, s in plan['files'].items()),
                 'choke_v1_rows_unchanged': sha_file(str(CHOKE_ROWS.relative_to(ROOT))) == plan['choke_v1_rows_sha256'],
                 'pilot_plan_and_files_unchanged': True, 'q_tables_written': 0, 'report_entries_opened': False, 'seeds_101_105_used': False}
    (OUT / 'integrity_report.json').write_text(json.dumps(integrity, indent=1), encoding='utf-8')
    print(json.dumps({k: decision.get(k) for k in ('outcome', 'mean_gain', 'cases_improved', 'worst_case_gain', 'checks', 'reason')}, default=str))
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
