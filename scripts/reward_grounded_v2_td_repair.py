"""td_repair_v1 smoke (plan outputs/reward_reference_v2_grounded/td_repair_v1/plan.yaml).

    python scripts/reward_grounded_v2_td_repair.py lock
    python scripts/reward_grounded_v2_td_repair.py job <config> <manifest_seed> <tail> <scratch>
    python scripts/reward_grounded_v2_td_repair.py run <scratch>
    python scripts/reward_grounded_v2_td_repair.py report <scratch>

Configs C0 (control, rerun only as an equivalence check against the pilot's recorded Q SHA) and C1-C5 (alpha floor, replay
passes, forced minimum trials) on the 6 telemetry cases (1026 / 1119 x manifests 20261104/05/06 x seed 1), 50,000 episodes,
C5 epsilon schedule, goal-aware filter, grounded-v2 reward / transition / manifests. Training never reads a DP; the DP
(diagnosis ValueDP) is built after training. No Q-table, checkpoint or episode trace is written.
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

OUT = ROOT / 'outputs/reward_reference_v2_grounded/td_repair_v1'
PLAN = OUT / 'plan.yaml'
TEL = ROOT / 'outputs/reward_reference_v2_grounded/telemetry_v1'
PILOT_RUNS = ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1/runs.jsonl'
CONFIGS = {'C0': {'alpha_floor': None, 'reverse_replay_passes': 1, 'forced_min_trials': None},
           'C1': {'alpha_floor': 0.05, 'reverse_replay_passes': 1, 'forced_min_trials': None},
           'C2': {'alpha_floor': None, 'reverse_replay_passes': 4, 'forced_min_trials': None},
           'C3': {'alpha_floor': 0.05, 'reverse_replay_passes': 4, 'forced_min_trials': None},
           'C4': {'alpha_floor': 0.05, 'reverse_replay_passes': 1, 'forced_min_trials': 2},
           'C5': {'alpha_floor': 0.05, 'reverse_replay_passes': 4, 'forced_min_trials': 2}}
CASES = [(m, t) for m in (20261104, 20261105, 20261106) for t in ('1026', '1119')]
SEED = 1
CHECKPOINTS = (1000, 5000, 10000, 25000, 50000)
FILES = ['src/rladpath/training/q_trainer_td_repair_v1.py', 'scripts/reward_grounded_v2_td_repair.py',
         'tests/test_q_trainer_td_repair_v1.py', 'scripts/reward_grounded_v2_diagnosis.py',
         'src/rladpath/training/grounded_telemetry_v2.py', 'scripts/reward_grounded_v2_telemetry.py']
TEL_FILES = ['outputs/reward_reference_v2_grounded/telemetry_v1/plan.yaml', 'outputs/reward_reference_v2_grounded/telemetry_v1/run_summary.csv',
             'outputs/reward_reference_v2_grounded/telemetry_v1/state_telemetry_top.csv',
             'outputs/reward_reference_v2_grounded/telemetry_v1/reproduction.json']
TOL = 1e-9


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def key_id(key):
    return hashlib.sha256(repr(key).encode('utf-8')).hexdigest()[:12]


def read_csv(path):
    return list(csv.DictReader(open(path, encoding='utf-8')))


def lock():
    pilot_plan, pilot_sha = pilot.load_plan()
    hp, episodes = pilot.c5_hp()
    summary = {(int(r['manifest_seed']), r['entry']): r for r in read_csv(TEL / 'run_summary.csv')}
    tops = {}
    for r in read_csv(TEL / 'state_telemetry_top.csv'):
        k = (int(r['manifest_seed']), r['entry'])
        if k not in tops or float(r['loss_contribution']) > float(tops[k]['loss_contribution']):
            tops[k] = r
    pilot_rows = {(r['manifest_seed'], r['entry']): r for r in map(json.loads, PILOT_RUNS.read_text(encoding='utf-8').splitlines())
                  if r['variant'] == 'q_goal_aware_filtered' and r['seed'] == SEED}
    c0 = {f'{m}_{t}': {'dp_minus_q': float(summary[(m, t)]['dp_minus_q']), 'q_return': float(summary[(m, t)]['q_return']),
                       'dp_value': float(summary[(m, t)]['dp_value']), 'pilot_q_sha256': pilot_rows[(m, t)]['q_sha256'],
                       'well_tried_estimation_error_loss': float(summary[(m, t)]['loss_well_tried_estimation_error']),
                       'bottleneck_state_id': tops[(m, t)]['state_id'], 'bottleneck_dp_action': tops[(m, t)]['dp_action'],
                       'bottleneck_remaining_steps': int(tops[(m, t)]['remaining_steps']),
                       'bottleneck_dp_action_trials_c0': int(tops[(m, t)]['dp_action_trials'])} for m, t in CASES}
    plan = {
        'plan_version': 'reward-grounded-v2-td-repair-v1', 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'purpose': 'Last Q tuning round before freeze: repair the two measured causes (well-tried actions underestimated; '
                   '06/1119 bottleneck under-coverage) on the 6 telemetry cases. Smoke only: no 15x5, no 41 entries.',
        'pilot_plan_sha256': pilot_sha, 'telemetry_files': {p: sha_file(p) for p in TEL_FILES},
        'files': {p: sha_file(p) for p in FILES},
        'unchanged': ['50,000 episodes', 'gamma 1', 'C5 epsilon schedule', 'goal-aware filter', 'grounded-v2 reward and transition',
                      'manifests and exact evaluator', 'Q initialisation 0', 'state representation decision-v3', 'greedy inference'],
        'hyper_parameters_c5': hp, 'episodes': episodes, 'seed': SEED, 'cases': [f'{m}_{t}' for m, t in CASES],
        'configs': CONFIGS,
        'config_notes': {'C0': 'control; values taken from the locked telemetry; rerun only to prove the new trainer equals the old '
                               '(Q SHA must equal the pilot-recorded SHA) and to time C0 under the same conditions',
                         'forced_min_trials': 'behaviour policy only; offered (filtered) actions with fewest real trials first while '
                                              'any has < 2 trials; ties by the exploration stream; no epsilon draw on that step'},
        'checkpoints': list(CHECKPOINTS),
        'c0_baseline': {'per_case': c0, 'total_dp_minus_q': sum(v['dp_minus_q'] for v in c0.values()),
                        'mean_dp_minus_q': sum(v['dp_minus_q'] for v in c0.values()) / len(c0)},
        'accept_rule': {
            'mean_dp_minus_q_reduction_at_least': 2.0, 'min_cases_improved': 4, 'improved_means': 'dp_minus_q(config) < dp_minus_q(C0) - 1e-9',
            'max_case_worsening': 2.0, 'q_not_above_dp_tolerance': TOL, 'cases_required': 6, 'no_invariant_violation': True,
            'max_train_time_ratio_vs_c0': 3.0, 'train_time_ratio_means': 'mean train seconds of the config / mean train seconds of the C0 rerun (same run)',
            'max_training_peak_ram_mib_per_worker': 2048, 'peak_ram_means': 'process peak working set measured right after training, before the DP analysis'},
        'secondary_not_substitutes': ['06/1119 dp_minus_q improves by >= 5', 'well_tried_estimation_error loss decreases (sum over cases)',
                                      'DP action at each case bottleneck state tried >= 2 times'],
        'selection_order': ['lowest mean dp_minus_q', 'lowest worst-case dp_minus_q', 'lowest mean P(detected)',
                            'lowest mean E[actions]', 'lowest mean train seconds'],
        'outcomes': {'CANDIDATE': 'the selected ACCEPT config is recorded as candidate only; no 15x5; stop for approval',
                     'TD_REPAIR_NO_WINNER': 'no config ACCEPT: keep grounded-v2 C5, do not extend the grid',
                     'C0_EQUIVALENCE_FAIL': 'C0 rerun Q SHA differs from the pilot-recorded SHA: stop, no conclusion'},
        'stop_rule': 'Stop after the smoke. No new config after seeing results, no 15x5, no 41 entries, no remediation.',
        'outputs': ['plan.yaml', 'smoke_results.csv', 'selection.json', 'TD_REPAIR_REPORT.md', 'integrity_report.json'],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))))


def load_plan():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    pilot_plan, pilot_sha = pilot.load_plan()
    bad = [p for p, s in {**plan['files'], **plan['telemetry_files']}.items() if sha_file(p) != s]
    if pilot_sha != plan['pilot_plan_sha256'] or bad:
        raise SystemExit(f'refused: changed files {bad}')
    return plan, pilot_plan, sha_file(str(PLAN.relative_to(ROOT)))


def job(config, manifest_seed, tail, scratch):
    from reward_grounded_v2_diagnosis import ValueDP
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import membership_index
    from rladpath.env.reward_reference_fast_eval import FastGoalFilter
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_q_trainer_v2 as gq
    from rladpath.training import grounded_telemetry_v2 as tm
    from rladpath.training import q_trainer_td_repair_v1 as tr
    sys.setrecursionlimit(10_000)
    plan, pilot_plan, plan_sha = load_plan()
    case = f'{manifest_seed}_{tail}'
    if config not in plan['configs'] or case not in plan['cases']:
        raise SystemExit('refused: outside the plan')
    opts = plan['configs'][config]
    base = plan['c0_baseline']['per_case'][case]
    hp, episodes = plan['hyper_parameters_c5'], plan['episodes']
    out = {'config': config, 'case': case, 'manifest_seed': manifest_seed, 'entry': tail, 'plan_sha256': plan_sha, **opts}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, sha = pilot.make_env(pilot_plan, manifest_seed, tail)
        copies = {}
        t = time.perf_counter()
        q, tel = tr.train(gq.TrainView(env, True), SEED, hp, episodes, alpha_floor=opts['alpha_floor'],
                          reverse_replay_passes=opts['reverse_replay_passes'], forced_min_trials=opts['forced_min_trials'],
                          checkpoints=CHECKPOINTS, on_checkpoint=lambda e, table, info: copies.__setitem__(e, (table, info)),
                          record_targets=True)
        out['train_seconds'] = time.perf_counter() - t
        out['training_peak_mib'] = pilot.peak_mib()
        out['q_sha256'] = hashlib.sha256(pickle.dumps(q, protocol=4)).hexdigest()
        if config == 'C0':
            out['c0_equivalent_to_pilot'] = out['q_sha256'] == base['pilot_q_sha256']
        result = ev.evaluate(env, q_chooser(env, q), expected_manifest_sha256=sha)
        out.update({k: result[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')})
        # ---- analysis: DP only after training ----
        dp = ValueDP(env)
        s0 = env.initial_state()
        out['dp_value'] = dp.v(s0)
        out['dp_minus_q'] = out['dp_value'] - result['return']
        choose = q_chooser(env, q)
        filt = FastGoalFilter(env)
        visits, trials, lr, targets = tel['state_visits'], tel['action_trials'], tel['lr_counts'], tel['targets']
        rows = []
        for key, (state, reach) in tm.policy_states(env, choose).items():
            a_q = choose(state)
            v_s, a_dp = dp.best(state)
            loss = reach * (v_s - dp.q(state, a_q))
            offered = filt.legal_actions(state)
            n_dp = trials[(key, a_dp)]
            category = ('unseen_state' if visits[key] == 0 else 'filter_removed_dp_action' if a_dp not in offered else
                        'optimal_untried' if n_dp == 0 else 'optimal_undertried' if n_dp < 30 else 'well_tried_estimation_error')
            rows.append((key, state, reach, a_q, a_dp, v_s, loss, category if loss > 1e-12 else 'no_loss'))
        out['pdl_identity_error'] = abs(sum(r[6] for r in rows) - out['dp_minus_q'])
        out['loss_by_category'] = {c: sum(r[6] for r in rows if r[7] == c) for c in
                                   ('unseen_state', 'filter_removed_dp_action', 'optimal_untried', 'optimal_undertried', 'well_tried_estimation_error')}
        out['unseen_state_probability'] = tm.hit_probability(env, choose, lambda s: visits[env.decision_key(s)] == 0)

        def age(pair):
            arr = targets.get(pair) if targets is not None else None
            if not arr:
                return None
            k = max(1, len(arr) // 5)
            return {'n_targets': len(arr), 'mean_first_20pct': sum(arr[:k]) / k, 'mean_last_20pct': sum(arr[-k:]) / k,
                    'alpha_last': tr.rate_of(hp['alpha'], hp['alpha_schedule'], lr[pair], opts['alpha_floor'])}
        top = []
        for key, state, reach, a_q, a_dp, v_s, loss, category in sorted(rows, key=lambda r: -r[6])[:5]:
            row_q = q.get(key, {})
            top.append({'state_id': key_id(key), 'remaining_steps': state.ad_state.remaining_steps, 'reach': reach, 'loss': loss,
                        'category': category, 'offered': len(filt.legal_actions(state)), 'train_visits': visits[key],
                        'dp_action': a_dp, 'q_action': a_q, 'dp_action_trials': trials[(key, a_dp)], 'q_action_trials': trials[(key, a_q)],
                        'q_learned_dp_action': row_q.get(a_dp), 'q_dp_dp_action': v_s, 'q_error_dp_action': (row_q[a_dp] - v_s) if a_dp in row_q else None,
                        'q_learned_q_action': row_q.get(a_q), 'q_dp_q_action': dp.q(state, a_q),
                        'q_error_q_action': (row_q[a_q] - dp.q(state, a_q)) if a_q in row_q else None,
                        'target_age_dp_action': age((key, a_dp)), 'target_age_q_action': age((key, a_q))})
        out['top_states'] = top
        bkey = next((k for k in visits if key_id(k) == base['bottleneck_state_id']), None)
        out['bottleneck'] = {'state_id': base['bottleneck_state_id'], 'found': bkey is not None, 'visits': visits[bkey] if bkey else 0,
                             'dp_action_trials': trials[(bkey, base['bottleneck_dp_action'])] if bkey else 0,
                             'c0_dp_action_trials': base['bottleneck_dp_action_trials_c0'],
                             'q_value_dp_action': q.get(bkey, {}).get(base['bottleneck_dp_action']) if bkey else None,
                             'target_age_dp_action': age((bkey, base['bottleneck_dp_action'])) if bkey else None}
        curves = []
        for cp in CHECKPOINTS:
            table, info = copies[cp]
            r = ev.evaluate(env, q_chooser(env, table), expected_manifest_sha256=sha)
            curves.append({'episode': cp, 'return': r['return'], 'p_goal': r['p_goal'], 'p_detected': r['p_detected'],
                           'expected_actions': r['expected_actions'], **info})
        out['checkpoints'] = curves
        del copies, targets
        out['telemetry'] = {k: tel[k] for k in ('environment_steps', 'online_q_updates', 'replay_q_updates', 'total_q_updates',
                                                'forced_choices', 'distinct_states_visited', 'distinct_pairs_tried', 'episodes_completed',
                                                'successful_episodes', 'state_visits_total', 'action_trials_total')}
        tl = out['telemetry']
        out['invariants'] = {
            'q_not_above_dp': result['return'] <= out['dp_value'] + TOL, 'identity': result['identity_error'] <= TOL,
            'pdl_identity': out['pdl_identity_error'] <= TOL, 'episodes': tl['episodes_completed'] == episodes,
            'steps': tl['environment_steps'] == tl['action_trials_total'] == tl['state_visits_total'] == tl['online_q_updates'],
            'replay': tl['replay_q_updates'] == opts['reverse_replay_passes'] * tl['environment_steps'],
            'updates': tl['total_q_updates'] == tl['online_q_updates'] + tl['replay_q_updates'],
            'forced': tl['forced_choices'] <= tl['environment_steps'] and (opts['forced_min_trials'] is not None or tl['forced_choices'] == 0),
            'manifest': env.manifest_sha256 == sha}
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
    rule, base = plan['accept_rule'], plan['c0_baseline']['per_case']
    cases = plan['cases']
    csv_rows = []
    for (c, case), r in sorted(rows.items()):
        csv_rows.append({'config': c, 'case': case, 'status': r['status'], 'return': r['return'], 'p_goal': r['p_goal'],
                         'p_detected': r['p_detected'], 'expected_actions': r['expected_actions'], 'dp_value': r['dp_value'],
                         'dp_minus_q': r['dp_minus_q'], 'c0_dp_minus_q': base[case]['dp_minus_q'],
                         'change_vs_c0': r['dp_minus_q'] - base[case]['dp_minus_q'], 'train_seconds': r['train_seconds'],
                         'training_peak_mib': r['training_peak_mib'], 'peak_mib': r['peak_mib'], 'unseen_state_probability': r['unseen_state_probability'],
                         **{f'loss_{k}': v for k, v in r['loss_by_category'].items()},
                         'bottleneck_dp_action_trials': r['bottleneck']['dp_action_trials'], 'bottleneck_c0_trials': r['bottleneck']['c0_dp_action_trials'],
                         **{f'tel_{k}': v for k, v in r['telemetry'].items()},
                         **{f'ret_{cp["episode"]}': cp['return'] for cp in r['checkpoints']},
                         'top1_q_error_dp_action': r['top_states'][0]['q_error_dp_action'] if r['top_states'] else None,
                         'top1_dp_action_trials': r['top_states'][0]['dp_action_trials'] if r['top_states'] else None,
                         'invariants_ok': all(r['invariants'].values()), 'q_sha256': r['q_sha256'],
                         'c0_equivalent_to_pilot': r.get('c0_equivalent_to_pilot')})
    keys = list(dict.fromkeys(k for r in csv_rows for k in r))
    with open(OUT / 'smoke_results.csv', 'w', encoding='utf-8', newline='') as handle:
        w = csv.DictWriter(handle, fieldnames=keys)
        w.writeheader()
        for r in csv_rows:
            w.writerow({k: (f'{v:.10g}' if isinstance(v, float) else v) for k, v in r.items()})
    c0_equiv = all(rows.get(('C0', case), {}).get('c0_equivalent_to_pilot') for case in cases)
    c0_time = st.mean(rows[('C0', case)]['train_seconds'] for case in cases) if all(('C0', case) in rows for case in cases) else None
    evaluation = {}
    for c in [k for k in plan['configs'] if k != 'C0']:
        rs = [rows.get((c, case)) for case in cases]
        complete = all(r is not None and r['status'] == 'complete' for r in rs)
        if not complete:
            evaluation[c] = {'complete': False, 'accept': False}
            continue
        changes = [r['dp_minus_q'] - base[case]['dp_minus_q'] for r, case in zip(rs, cases)]
        mean_dpq = st.mean(r['dp_minus_q'] for r in rs)
        checks = {
            'mean_reduction': plan['c0_baseline']['mean_dp_minus_q'] - mean_dpq >= rule['mean_dp_minus_q_reduction_at_least'],
            'cases_improved': sum(1 for d in changes if d < -TOL) >= rule['min_cases_improved'],
            'no_case_worse_than_2': max(changes) <= rule['max_case_worsening'],
            'q_not_above_dp': all(r['return'] <= r['dp_value'] + rule['q_not_above_dp_tolerance'] for r in rs),
            'six_of_six': len(rs) == rule['cases_required'],
            'no_invariant_violation': all(all(r['invariants'].values()) for r in rs),
            'train_time_ratio': c0_time is not None and st.mean(r['train_seconds'] for r in rs) / c0_time <= rule['max_train_time_ratio_vs_c0'],
            'training_peak_ram': max(r['training_peak_mib'] for r in rs) <= rule['max_training_peak_ram_mib_per_worker']}
        secondary = {
            '06_1119_improves_5': base['20261106_1119']['dp_minus_q'] - rows[(c, '20261106_1119')]['dp_minus_q'] >= 5.0,
            'well_tried_error_loss_decreases': sum(r['loss_by_category']['well_tried_estimation_error'] for r in rs)
            < sum(base[case]['well_tried_estimation_error_loss'] for case in cases),
            'bottleneck_dp_action_tried_2': all(r['bottleneck']['dp_action_trials'] >= 2 for r in rs)}
        evaluation[c] = {'complete': True, 'accept': all(checks.values()) and c0_equiv, 'checks': checks, 'secondary': secondary,
                         'mean_dp_minus_q': mean_dpq, 'worst_dp_minus_q': max(r['dp_minus_q'] for r in rs),
                         'mean_p_detected': st.mean(r['p_detected'] for r in rs), 'mean_expected_actions': st.mean(r['expected_actions'] for r in rs),
                         'mean_train_seconds': st.mean(r['train_seconds'] for r in rs),
                         'train_time_ratio': st.mean(r['train_seconds'] for r in rs) / c0_time if c0_time else None,
                         'cases_improved': sum(1 for d in changes if d < -TOL), 'changes_vs_c0': dict(zip(cases, changes)),
                         'max_training_peak_mib': max(r['training_peak_mib'] for r in rs)}
    accepted = [c for c, e in evaluation.items() if e['accept']]
    if not c0_equiv:
        outcome, chosen = 'C0_EQUIVALENCE_FAIL', None
    elif accepted:
        chosen = sorted(accepted, key=lambda c: (evaluation[c]['mean_dp_minus_q'], evaluation[c]['worst_dp_minus_q'],
                                                 evaluation[c]['mean_p_detected'], evaluation[c]['mean_expected_actions'],
                                                 evaluation[c]['mean_train_seconds']))[0]
        outcome = 'CANDIDATE'
    else:
        outcome, chosen = 'TD_REPAIR_NO_WINNER', None
    selection = {'plan_sha256': plan_sha, 'outcome': outcome, 'candidate': chosen, 'accepted': accepted, 'c0_equivalent_to_pilot': c0_equiv,
                 'c0_mean_train_seconds_rerun': c0_time, 'c0_mean_dp_minus_q': plan['c0_baseline']['mean_dp_minus_q'], 'evaluation': evaluation,
                 'returncodes': log['returncodes']}
    (OUT / 'selection.json').write_text(json.dumps(selection, indent=1), encoding='utf-8')
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    after = {p: sha_file(p) for p in smoke['locked_dependencies']}
    pilot.load_plan()
    integrity = {'plan_sha256': plan_sha, 'old_dependencies_unchanged': after == log['integrity_before'] and all(after[p] == s for p, s in smoke['locked_dependencies'].items()),
                 'td_repair_files_unchanged': all(sha_file(p) == s for p, s in plan['files'].items()),
                 'telemetry_artifacts_unchanged': all(sha_file(p) == s for p, s in plan['telemetry_files'].items()),
                 'pilot_plan_and_files_unchanged': True, 'q_tables_written': 0, 'report_entries_opened': False, 'seeds_101_105_used': False}
    (OUT / 'integrity_report.json').write_text(json.dumps(integrity, indent=1), encoding='utf-8')
    print(outcome, chosen, accepted, json.dumps(integrity))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'lock':
        lock()
    elif cmd == 'job':
        job(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5])
    elif cmd == 'run':
        run(Path(sys.argv[2]))
    elif cmd == 'report':
        report(Path(sys.argv[2]))
    else:
        raise SystemExit('unknown command')
