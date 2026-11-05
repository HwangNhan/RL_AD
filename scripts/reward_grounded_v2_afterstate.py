"""q_afterstate_v1 smoke (plan outputs/reward_reference_v2_grounded/q_afterstate_v1/plan.yaml).

    python scripts/reward_grounded_v2_afterstate.py audit            # semantic design gate -> design_audit.md (no training)
    python scripts/reward_grounded_v2_afterstate.py lock
    python scripts/reward_grounded_v2_afterstate.py job <config> <manifest_seed> <tail> <scratch>
    python scripts/reward_grounded_v2_afterstate.py run <scratch>
    python scripts/reward_grounded_v2_afterstate.py report <scratch>

A1/A2/A3 = rho 0.25/0.50/0.75 on the 6 telemetry cases (1026, 1119 x 20261104/05/06 x seed 1), 50,000 episodes, C5 epsilon,
replay and exploration, no alpha floor. C0 values are the locked telemetry. Training never reads a DP / probability / baseline;
the DP (diagnosis ValueDP) is used only after training. No Q-table, checkpoint or episode trace is written.
"""
from __future__ import annotations

import ast
import csv
import hashlib
import inspect
import json
import statistics as st
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

import reward_grounded_v2_pilot as pilot  # noqa: E402

OUT = ROOT / 'outputs/reward_reference_v2_grounded/q_afterstate_v1'
PLAN = OUT / 'plan.yaml'
TEL = ROOT / 'outputs/reward_reference_v2_grounded/telemetry_v1'
PILOT_RUNS = ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1/runs.jsonl'
CONFIGS = {'A1': 0.25, 'A2': 0.50, 'A3': 0.75}
CASES = [(m, t) for m in (20261104, 20261105, 20261106) for t in ('1026', '1119')]
SEED = 1
CHECKPOINTS = (1000, 5000, 10000, 25000, 50000)
FILES = ['src/rladpath/training/q_trainer_afterstate_v1.py', 'scripts/reward_grounded_v2_afterstate.py',
         'tests/test_q_trainer_afterstate_v1.py', 'scripts/reward_grounded_v2_diagnosis.py', 'src/rladpath/training/grounded_telemetry_v2.py']
TEL_FILES = ['outputs/reward_reference_v2_grounded/telemetry_v1/run_summary.csv',
             'outputs/reward_reference_v2_grounded/telemetry_v1/state_telemetry_top.csv',
             'outputs/reward_reference_v2_grounded/telemetry_v1/plan.yaml']
TOL = 1e-9


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def key_id(key):
    return hashlib.sha256(repr(key).encode('utf-8')).hexdigest()[:12]


def read_csv(path):
    return list(csv.DictReader(open(path, encoding='utf-8')))


# ---- semantic design gate ---------------------------------------------------------------------------------------------------
def audit():
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.env.reward_reference_exact import successor_ad
    from rladpath.training import q_trainer_afterstate_v1 as qa
    from r3_tuning import horizon_of
    pilot_plan, _ = pilot.load_plan()
    src = inspect.getsource(qa)
    tree = ast.parse(src)
    imports = sorted({a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
                     | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module})
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))}
    forbidden = {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability', 'outcome_distribution',
                 'manifest_sha256', 'solve', 'plan_static_path', 'greedy_chooser', 'successor_ad', 'base_env'}
    key_fields = sorted({n.slice.value for n in ast.walk(ast.parse(inspect.getsource(qa.effect_key)))
                         if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant)}
                        | {n.args[0].value for n in ast.walk(ast.parse(inspect.getsource(qa.effect_key)))
                           if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'get' and n.args and isinstance(n.args[0], ast.Constant)})
    static = {'imports': imports, 'forbidden_names_used': sorted(names & forbidden), 'effect_key_fields_read': key_fields,
              'B_key': '(decision_key(s), z); decision_key = (AD canonical key incl. remaining_steps, failed edges, detected)',
              'A_per_action_residual': 'A[s][a] updated with its own rate (1 - rho) * alpha / sqrt(N(s, a))'}
    cases = []
    with membership_index.fast_membership():
        r3, graph, sliced = pilot.build_slice()
        zkey = {a: qa.effect_key(v) for a, v in sliced.items()}
        for m, t in CASES:
            manifest = gt2.load_manifest((ROOT / pilot_plan['manifests'][m]['path']).read_bytes(), pilot_plan['manifests'][m]['sha256'])
            entry = pilot.full_entry(t)
            env = gt2.GroundedEnv(graph, sliced, entry, r3['target'], horizon_of(r3, entry) + 1, manifest, r3['goal_mode'])
            base = env.base_env
            s0 = env.initial_state().ad_state
            ads = [s0] + [successor_ad(base, s0, a) for a in env.available(s0) if not base.is_goal(successor_ad(base, s0, a))]
            states = mismatched = classes = multi = hetero = actions_n = 0
            spread = []
            for ad in ads:
                avail = env.available(ad)
                by_z = defaultdict(list)
                for a in avail:
                    by_z[zkey[a]].append(a)
                succ_of_class = {}
                for z, members in by_z.items():
                    succ = {successor_ad(base, ad, a) for a in members}
                    if len(succ) != 1:
                        mismatched += 1
                    succ_of_class[z] = next(iter(succ))
                if len(set(succ_of_class.values())) != len(succ_of_class):
                    mismatched += 1
                states += 1
                actions_n += len(avail)
                classes += len(by_z)
                for members in by_z.values():
                    if len(members) > 1:
                        multi += 1
                        pds = [env.get_action_params(a).detection_probability for a in members]   # audit only, never the agent
                        pss = [env.get_action_params(a).success_probability for a in members]
                        if max(pds) - min(pds) > 1e-12 or max(pss) - min(pss) > 1e-12:
                            hetero += 1
                        spread.append(max(pss) - min(pss))
            cases.append({'manifest_seed': m, 'entry': t, 'states_checked': states, 'actions_checked': actions_n, 'classes': classes,
                          'class_successor_mismatches': mismatched, 'multi_action_classes': multi,
                          'multi_action_classes_with_different_ps_or_pd': hetero,
                          'mean_ps_spread_in_multi_classes': st.mean(spread) if spread else 0.0, 'max_ps_spread': max(spread) if spread else 0.0})
    ok = (not static['forbidden_names_used'] and not [i for i in imports if any(f in i for f in ('exact_eval', 'static_baselines', 'diagnosis', 'transition_v2', 'manifest'))]
          and set(key_fields) <= {'type', 'actor', 'source', 'target'} and all(c['class_successor_mismatches'] == 0 for c in cases)
          and any(c['multi_action_classes_with_different_ps_or_pd'] for c in cases))
    verdict = 'AFTERSTATE_DESIGN_ACCEPTED' if ok else 'AFTERSTATE_DESIGN_REJECTED'
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'design_audit.json.tmp').write_text(json.dumps({'verdict': verdict, 'static': static, 'cases': cases}, indent=1), encoding='utf-8')
    print(verdict)
    print(json.dumps({'static': static, 'cases': cases}, indent=1))


# ---- plan ---------------------------------------------------------------------------------------------------------------------
def lock():
    pilot_plan, pilot_sha = pilot.load_plan()
    hp, episodes = pilot.c5_hp()
    gate = json.loads((OUT / 'design_audit.json.tmp').read_text(encoding='utf-8'))
    if gate['verdict'] != 'AFTERSTATE_DESIGN_ACCEPTED':
        raise SystemExit('refused: design gate not accepted')
    summary = {(int(r['manifest_seed']), r['entry']): r for r in read_csv(TEL / 'run_summary.csv')}
    tops = {}
    for r in read_csv(TEL / 'state_telemetry_top.csv'):
        k = (int(r['manifest_seed']), r['entry'])
        if k not in tops or float(r['loss_contribution']) > float(tops[k]['loss_contribution']):
            tops[k] = r
    c0 = {f'{m}_{t}': {'dp_minus_q': float(summary[(m, t)]['dp_minus_q']), 'dp_value': float(summary[(m, t)]['dp_value']),
                       'well_tried_loss': float(summary[(m, t)]['loss_well_tried_estimation_error']),
                       'train_seconds': float(summary[(m, t)]['train_seconds_counted']),
                       'bottleneck_state_id': tops[(m, t)]['state_id'], 'bottleneck_dp_action': tops[(m, t)]['dp_action'],
                       'bottleneck_dp_action_trials_c0': int(tops[(m, t)]['dp_action_trials'])} for m, t in CASES}
    plan = {
        'plan_version': 'q-afterstate-v1', 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'purpose': 'Smoke of Q_hat(s,a) = B(s,z) + A(s,a) on the 6 telemetry cases; a genuine Q-learning change. No guaranteed win.',
        'design_gate': {'verdict': gate['verdict'], 'static': gate['static'], 'cases': gate['cases']},
        'pilot_plan_sha256': pilot_sha, 'telemetry_files': {p: sha_file(p) for p in TEL_FILES}, 'files': {p: sha_file(p) for p in FILES},
        'unchanged': ['reward', 'transition', 'manifest', 'goal-aware filter', 'horizon', 'Dijkstra', 'Greedy', 'DP', '50,000 episodes',
                      'C5 epsilon / replay (1 pass) / count_based exploration / tie-breaks / RNG streams', 'no alpha floor', 'greedy inference on Q_hat'],
        'hyper_parameters_c5': hp, 'episodes': episodes, 'seed': SEED, 'cases': [f'{m}_{t}' for m, t in CASES],
        'configs': {c: {'rho': r, 'alpha_B': 'rho * 0.5/sqrt(N(s,z))', 'alpha_A': '(1-rho) * 0.5/sqrt(N(s,a))'} for c, r in CONFIGS.items()},
        'c0': {'source': 'telemetry_v1 (grounded-v2 C5, Q SHA = pilot recorded SHA)', 'per_case': c0,
               'total_dp_minus_q': sum(v['dp_minus_q'] for v in c0.values()), 'mean_dp_minus_q': sum(v['dp_minus_q'] for v in c0.values()) / 6,
               'well_tried_loss_total': sum(v['well_tried_loss'] for v in c0.values()), 'mean_train_seconds': sum(v['train_seconds'] for v in c0.values()) / 6},
        'checkpoints': list(CHECKPOINTS),
        'accept_rule': {'mean_dp_minus_q_at_most': 10.01, 'min_cases_improved': 4, 'improved_means': 'dp_minus_q < C0 - 1e-9',
                        'max_case_worsening': 2.0, 'case_06_1119_improvement_at_least': 5.0, 'well_tried_loss_reduction_at_least': 0.25,
                        'q_not_above_dp_tolerance': TOL, 'runs_required': 6, 'no_invariant_violation': True,
                        'max_train_time_ratio_vs_c0': 2.0, 'train_time_ratio_means': 'mean train seconds of the config / C0 telemetry mean (3 parallel workers both)',
                        'max_peak_ram_mib_per_worker': 1126.4, 'peak_ram_means': 'process peak working set of the worker (training + post-training DP analysis)'},
        'selection_order': ['lowest mean dp_minus_q', 'lowest worst-case dp_minus_q', 'lowest mean P(detected)', 'lowest mean E[actions]', 'lowest mean train seconds'],
        'outcomes': {'AFTERSTATE_SMOKE_WINNER': 'freeze the candidate only; no 225 runs, no remediation; stop for approval',
                     'AFTERSTATE_NO_WINNER': 'no rho / grid extension, no n-step; keep grounded-v2 C5; stop'},
        'stop_rule': 'Stop after the smoke. No new config after results, no 41 entries, no seeds 101-105.',
        'outputs': ['plan.yaml', 'design_audit.md', 'smoke_results.csv', 'selection.json', 'AFTERSTATE_REPORT.md', 'integrity_report.json'],
    }
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))))


def load_plan():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    pilot_plan, pilot_sha = pilot.load_plan()
    bad = [p for p, s in {**plan['files'], **plan['telemetry_files']}.items() if sha_file(p) != s]
    if pilot_sha != plan['pilot_plan_sha256'] or bad:
        raise SystemExit(f'refused: changed files {bad}')
    return plan, pilot_plan, sha_file(str(PLAN.relative_to(ROOT)))


# ---- worker -----------------------------------------------------------------------------------------------------------------
def job(config, manifest_seed, tail, scratch):
    from reward_grounded_v2_diagnosis import ValueDP
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import membership_index
    from rladpath.env.reward_reference_fast_eval import FastGoalFilter
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_q_trainer_v2 as gq
    from rladpath.training import grounded_telemetry_v2 as tm
    from rladpath.training import q_trainer_afterstate_v1 as qa
    import pickle
    sys.setrecursionlimit(10_000)
    plan, pilot_plan, plan_sha = load_plan()
    case = f'{manifest_seed}_{tail}'
    if config not in plan['configs'] or case not in plan['cases']:
        raise SystemExit('refused: outside the plan')
    rho = plan['configs'][config]['rho']
    base = plan['c0']['per_case'][case]
    hp, episodes = plan['hyper_parameters_c5'], plan['episodes']
    out = {'config': config, 'case': case, 'manifest_seed': manifest_seed, 'entry': tail, 'rho': rho, 'plan_sha256': plan_sha}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, sha = pilot.make_env(pilot_plan, manifest_seed, tail)
        copies = {}
        t = time.perf_counter()
        q, tel = qa.train(gq.TrainView(env, True), SEED, hp, episodes, rho, checkpoints=CHECKPOINTS,
                          on_checkpoint=lambda e, table, info: copies.__setitem__(e, (table, info)))
        out['train_seconds'] = time.perf_counter() - t
        out['q_sha256'] = hashlib.sha256(pickle.dumps(q, protocol=4)).hexdigest()
        result = ev.evaluate(env, q_chooser(env, q), expected_manifest_sha256=sha)
        out.update({k: result[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')})
        # ---- analysis: DP only from here on ----
        dp = ValueDP(env)
        out['dp_value'] = dp.v(env.initial_state())
        out['dp_minus_q'] = out['dp_value'] - result['return']
        choose = q_chooser(env, q)
        filt = FastGoalFilter(env)
        visits, trials, A, B, zkey = tel['state_visits'], tel['action_trials'], tel['A'], tel['B'], tel['zkey']
        rows = []
        for key, (state, reach) in tm.policy_states(env, choose).items():
            a_q = choose(state)
            v_s, a_dp = dp.best(state)
            loss = reach * (v_s - dp.q(state, a_q))
            n_dp = trials[(key, a_dp)]
            category = ('unseen_state' if visits[key] == 0 else 'filter_removed_dp_action' if a_dp not in filt.legal_actions(state) else
                        'optimal_untried' if n_dp == 0 else 'optimal_undertried' if n_dp < 30 else 'well_tried_estimation_error')
            rows.append((key, state, reach, a_q, a_dp, v_s, loss, category if loss > 1e-12 else 'no_loss'))
        out['pdl_identity_error'] = abs(sum(r[6] for r in rows) - out['dp_minus_q'])
        out['loss_by_category'] = {c: sum(r[6] for r in rows if r[7] == c) for c in
                                   ('unseen_state', 'filter_removed_dp_action', 'optimal_untried', 'optimal_undertried', 'well_tried_estimation_error')}
        out['unseen_state_probability'] = tm.hit_probability(env, choose, lambda s: visits[env.decision_key(s)] == 0)

        def parts(key, a):
            b = B.get((key, zkey[a])) if a else None
            r = A.get(key, {}).get(a) if a else None
            return {'B': b, 'A': r, 'Q_hat': (0.0 if b is None else b) + r if r is not None else None}

        def class_size(state, a):
            return sum(1 for x in env.legal_actions(state) if zkey[x] == zkey[a]) if a else 0
        top = []
        for key, state, reach, a_q, a_dp, v_s, loss, category in sorted(rows, key=lambda r: -r[6])[:5]:
            q_dp_aq = dp.q(state, a_q)
            pq, pd_ = parts(key, a_q), parts(key, a_dp)
            top.append({'state_id': key_id(key), 'remaining_steps': state.ad_state.remaining_steps, 'reach': reach, 'loss': loss,
                        'category': category, 'legal': len(env.legal_actions(state)), 'classes_in_state': len({zkey[x] for x in env.legal_actions(state)}),
                        'dp_action': a_dp, 'q_action': a_q, 'same_class': a_dp is not None and zkey[a_dp] == zkey[a_q],
                        'dp_action_class_size': class_size(state, a_dp), 'dp_action_trials': trials[(key, a_dp)], 'q_action_trials': trials[(key, a_q)],
                        'q_action_parts': pq, 'dp_action_parts': pd_, 'q_dp_q_action': q_dp_aq, 'q_dp_dp_action': v_s,
                        'q_error_q_action': (pq['Q_hat'] - q_dp_aq) if pq['Q_hat'] is not None else None,
                        'q_error_dp_action': (pd_['Q_hat'] - v_s) if pd_['Q_hat'] is not None else None})
        out['top_states'] = top
        bkey = next((k for k in visits if key_id(k) == base['bottleneck_state_id']), None)
        bdp = base['bottleneck_dp_action']
        b_state = None
        if bkey is not None:
            b_state = next((s for k, (s, _) in tm.policy_states(env, choose).items() if k == bkey), None)
        out['bottleneck'] = {'state_id': base['bottleneck_state_id'], 'found': bkey is not None, 'visits': visits[bkey] if bkey else 0,
                             'dp_action_trials': trials[(bkey, bdp)] if bkey else 0, 'c0_dp_action_trials': base['bottleneck_dp_action_trials_c0'],
                             'dp_action_class_trials': sum(v for (k, a), v in trials.items() if k == bkey and zkey[a] == zkey[bdp]) if bkey else 0,
                             'dp_action_class_size': class_size(b_state, bdp) if b_state is not None else None,
                             'dp_action_parts': parts(bkey, bdp) if bkey else None}
        curves = []
        for cp in CHECKPOINTS:
            table, info = copies[cp]
            r = ev.evaluate(env, q_chooser(env, table), expected_manifest_sha256=sha)
            curves.append({'episode': cp, 'return': r['return'], 'p_goal': r['p_goal'], 'p_detected': r['p_detected'],
                           'expected_actions': r['expected_actions'], **info})
        out['checkpoints'] = curves
        del copies
        out['telemetry'] = {k: tel[k] for k in ('environment_steps', 'online_q_updates', 'replay_q_updates', 'total_q_updates', 'rate_violations',
                                                'distinct_states_visited', 'distinct_pairs_tried', 'classes_updated', 'episodes_completed',
                                                'successful_episodes', 'state_visits_total', 'action_trials_total')}
        tl = out['telemetry']
        out['invariants'] = {
            'q_not_above_dp': result['return'] <= out['dp_value'] + TOL, 'identity': result['identity_error'] <= TOL,
            'pdl_identity': out['pdl_identity_error'] <= TOL, 'episodes': tl['episodes_completed'] == episodes,
            'steps': tl['environment_steps'] == tl['action_trials_total'] == tl['state_visits_total'] == tl['online_q_updates'],
            'replay': tl['replay_q_updates'] == hp['reverse_replay_passes'] * tl['environment_steps'],
            'updates': tl['total_q_updates'] == tl['online_q_updates'] + tl['replay_q_updates'],
            'effective_rate_not_above_c5': tl['rate_violations'] == 0, 'manifest': env.manifest_sha256 == sha}
    out['peak_mib'] = pilot.peak_mib()
    out['wall_seconds'] = time.perf_counter() - started
    out['status'] = 'complete'
    folder = Path(scratch) / 'rows'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{config}_{case}.json').write_text(json.dumps(out, default=str), encoding='utf-8')


def run(scratch):
    plan, _, plan_sha = load_plan()
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    before = {p: sha_file(p) for p in smoke['locked_dependencies']}
    queue = [(c, m, t) for c in plan['configs'] for m, t in (case.split('_') for case in plan['cases'])]
    errors = Path(scratch) / 'stderr'
    errors.mkdir(parents=True, exist_ok=True)
    running, log, started = [], {}, time.perf_counter()
    while queue or running:
        while queue and len(running) < 3:
            c, m, t = queue.pop(0)
            handle = open(errors / f'{c}_{m}_{t}.txt', 'w', encoding='utf-8')
            cmd = [sys.executable, str(Path(__file__)), 'job', c, m, t, str(scratch)]
            running.append((subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=handle), handle, f'{c}_{m}_{t}', time.perf_counter()))
        time.sleep(2)
        for item in list(running):
            if item[0].poll() is None and time.perf_counter() - item[3] > 3600:
                item[0].kill()
                item[0].wait()
            if item[0].poll() is not None:
                item[1].close()
                log[item[2]] = item[0].returncode
                running.remove(item)
    (Path(scratch) / 'run_log.json').write_text(json.dumps({'plan_sha256': plan_sha, 'returncodes': log, 'integrity_before': before,
                                                            'wall_seconds': time.perf_counter() - started}, indent=1), encoding='utf-8')
    print(json.dumps({'returncodes': log, 'wall_seconds': time.perf_counter() - started}))


def report(scratch):
    plan, _, plan_sha = load_plan()
    rows = {(r['config'], r['case']): r for r in (json.loads(p.read_text(encoding='utf-8')) for p in (Path(scratch) / 'rows').glob('*.json'))}
    log = json.loads((Path(scratch) / 'run_log.json').read_text(encoding='utf-8'))
    rule, c0 = plan['accept_rule'], plan['c0']
    cases = plan['cases']
    csv_rows = []
    for (c, case), r in sorted(rows.items()):
        csv_rows.append({'config': c, 'rho': r['rho'], 'case': case, 'return': r['return'], 'p_goal': r['p_goal'], 'p_detected': r['p_detected'],
                         'expected_actions': r['expected_actions'], 'dp_value': r['dp_value'], 'dp_minus_q': r['dp_minus_q'],
                         'c0_dp_minus_q': c0['per_case'][case]['dp_minus_q'], 'change_vs_c0': r['dp_minus_q'] - c0['per_case'][case]['dp_minus_q'],
                         'train_seconds': r['train_seconds'], 'peak_mib': r['peak_mib'], 'unseen_state_probability': r['unseen_state_probability'],
                         **{f'loss_{k}': v for k, v in r['loss_by_category'].items()},
                         'bottleneck_dp_action_trials': r['bottleneck']['dp_action_trials'], 'bottleneck_c0_trials': r['bottleneck']['c0_dp_action_trials'],
                         'bottleneck_dp_class_trials': r['bottleneck']['dp_action_class_trials'], 'bottleneck_dp_class_size': r['bottleneck']['dp_action_class_size'],
                         **{f'tel_{k}': v for k, v in r['telemetry'].items()}, **{f'ret_{cp["episode"]}': cp['return'] for cp in r['checkpoints']},
                         'top1_q_error_dp_action': r['top_states'][0]['q_error_dp_action'] if r['top_states'] else None,
                         'top1_q_error_q_action': r['top_states'][0]['q_error_q_action'] if r['top_states'] else None,
                         'invariants_ok': all(r['invariants'].values()), 'q_sha256': r['q_sha256']})
    keys = list(dict.fromkeys(k for r in csv_rows for k in r))
    with open(OUT / 'smoke_results.csv', 'w', encoding='utf-8', newline='') as handle:
        w = csv.DictWriter(handle, fieldnames=keys)
        w.writeheader()
        for r in csv_rows:
            w.writerow({k: (f'{v:.10g}' if isinstance(v, float) else v) for k, v in r.items()})
    evaluation = {}
    for c in plan['configs']:
        rs = [rows.get((c, case)) for case in cases]
        if not all(r is not None and r['status'] == 'complete' for r in rs):
            evaluation[c] = {'complete': False, 'accept': False}
            continue
        changes = [r['dp_minus_q'] - c0['per_case'][case]['dp_minus_q'] for r, case in zip(rs, cases)]
        mean_dpq = st.mean(r['dp_minus_q'] for r in rs)
        well = sum(r['loss_by_category']['well_tried_estimation_error'] for r in rs)
        ratio = st.mean(r['train_seconds'] for r in rs) / c0['mean_train_seconds']
        checks = {'mean_dp_minus_q_at_most_10.01': mean_dpq <= rule['mean_dp_minus_q_at_most'],
                  'cases_improved_ge_4': sum(1 for d in changes if d < -TOL) >= rule['min_cases_improved'],
                  'no_case_worse_than_2': max(changes) <= rule['max_case_worsening'],
                  'case_06_1119_improves_5': -changes[cases.index('20261106_1119')] >= rule['case_06_1119_improvement_at_least'],
                  'well_tried_loss_down_25pct': well <= (1 - rule['well_tried_loss_reduction_at_least']) * c0['well_tried_loss_total'],
                  'q_not_above_dp': all(r['return'] <= r['dp_value'] + rule['q_not_above_dp_tolerance'] for r in rs),
                  'six_runs_no_violation': len(rs) == 6 and all(all(r['invariants'].values()) for r in rs),
                  'train_time_ratio_le_2': ratio <= rule['max_train_time_ratio_vs_c0'],
                  'peak_ram_le_1.1GiB': max(r['peak_mib'] for r in rs) <= rule['max_peak_ram_mib_per_worker']}
        evaluation[c] = {'complete': True, 'accept': all(checks.values()), 'checks': checks, 'rho': plan['configs'][c]['rho'],
                         'mean_dp_minus_q': mean_dpq, 'worst_dp_minus_q': max(r['dp_minus_q'] for r in rs), 'changes_vs_c0': dict(zip(cases, changes)),
                         'cases_improved': sum(1 for d in changes if d < -TOL), 'well_tried_loss': well, 'well_tried_loss_c0': c0['well_tried_loss_total'],
                         'mean_p_goal': st.mean(r['p_goal'] for r in rs), 'mean_p_detected': st.mean(r['p_detected'] for r in rs),
                         'mean_expected_actions': st.mean(r['expected_actions'] for r in rs), 'mean_return': st.mean(r['return'] for r in rs),
                         'mean_train_seconds': st.mean(r['train_seconds'] for r in rs), 'train_time_ratio': ratio,
                         'max_peak_mib': max(r['peak_mib'] for r in rs)}
    accepted = [c for c, e in evaluation.items() if e['accept']]
    chosen = sorted(accepted, key=lambda c: (evaluation[c]['mean_dp_minus_q'], evaluation[c]['worst_dp_minus_q'], evaluation[c]['mean_p_detected'],
                                             evaluation[c]['mean_expected_actions'], evaluation[c]['mean_train_seconds']))[0] if accepted else None
    selection = {'plan_sha256': plan_sha, 'outcome': 'AFTERSTATE_SMOKE_WINNER' if chosen else 'AFTERSTATE_NO_WINNER', 'candidate': chosen,
                 'accepted': accepted, 'c0_mean_dp_minus_q': c0['mean_dp_minus_q'], 'evaluation': evaluation, 'returncodes': log['returncodes']}
    (OUT / 'selection.json').write_text(json.dumps(selection, indent=1), encoding='utf-8')
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    after = {p: sha_file(p) for p in smoke['locked_dependencies']}
    pilot.load_plan()
    integrity = {'plan_sha256': plan_sha, 'old_dependencies_unchanged': after == log['integrity_before'] and all(after[p] == s for p, s in smoke['locked_dependencies'].items()),
                 'afterstate_files_unchanged': all(sha_file(p) == s for p, s in plan['files'].items()),
                 'telemetry_artifacts_unchanged': all(sha_file(p) == s for p, s in plan['telemetry_files'].items()),
                 'pilot_plan_and_files_unchanged': True, 'q_tables_written': 0, 'report_entries_opened': False, 'seeds_101_105_used': False}
    (OUT / 'integrity_report.json').write_text(json.dumps(integrity, indent=1), encoding='utf-8')
    print(selection['outcome'], chosen, accepted, json.dumps(integrity))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'audit':
        audit()
    elif cmd == 'lock':
        lock()
    elif cmd == 'job':
        job(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5])
    elif cmd == 'run':
        run(Path(sys.argv[2]))
    elif cmd == 'report':
        report(Path(sys.argv[2]))
    else:
        raise SystemExit('unknown command')
