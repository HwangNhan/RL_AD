"""Telemetry replay v1 of q_goal_aware_filtered (plan outputs/reward_reference_v2_grounded/telemetry_v1/plan.yaml).

    python scripts/reward_grounded_v2_telemetry.py lock
    python scripts/reward_grounded_v2_telemetry.py job <manifest_seed> <tail> <scratch> [--rerun]
    python scripts/reward_grounded_v2_telemetry.py run <scratch>
    python scripts/reward_grounded_v2_telemetry.py report <scratch>

Six fixed runs: entries 1026 and 1119 x manifests 20261104/05/06 x seed 1, C5, 50,000 episodes, q_goal_aware_filtered. Nothing
is tuned. Training never reads a DP: the DP (diagnosis ValueDP) is built only after both training paths have finished. Q-tables
stay in memory (SHA-256 only); only the aggregates listed in the plan are written to telemetry_v1/.
"""
from __future__ import annotations

import csv
import hashlib
import json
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

OUT = ROOT / 'outputs/reward_reference_v2_grounded/telemetry_v1'
PLAN = OUT / 'plan.yaml'
PILOT_RUNS = ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1/runs.jsonl'
ENTRIES = ['1026', '1119']
MANIFESTS = [20261104, 20261105, 20261106]
SEED = 1
RERUN = (20261106, '1026')
FILES = ['src/rladpath/training/grounded_telemetry_v2.py', 'scripts/reward_grounded_v2_telemetry.py',
         'scripts/reward_grounded_v2_diagnosis.py', 'tests/test_grounded_telemetry_v2.py']
THRESHOLDS = {'replay_tolerance': 1e-9, 'reach_mass_state': 1e-3, 'under_tried_trials': 30, 'large_q_error': 5.0,
              'unseen_state_gate': 0.05, 'loss_share_gate': 0.5, 'top_states_per_run': 15}


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def key_id(key):
    return hashlib.sha256(repr(key).encode('utf-8')).hexdigest()[:12]


def lock():
    pilot_plan, pilot_sha = pilot.load_plan()
    hp, episodes = pilot.c5_hp()
    pilot_rows = {(r['manifest_seed'], r['entry']): r for r in map(json.loads, PILOT_RUNS.read_text(encoding='utf-8').splitlines())
                  if r['variant'] == 'q_goal_aware_filtered' and r['seed'] == SEED}
    plan = {
        'plan_version': 'reward-grounded-v2-telemetry-v1', 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'purpose': 'Telemetry replay of 6 pilot runs to locate where q_goal_aware_filtered loses value in deep states. '
                   'No tuning, no change of epsilon / episodes / learning rate / replay / inference / reward / transition / filter.',
        'pilot_plan_sha256': pilot_sha, 'pilot_runs_sha256': hashlib.sha256(PILOT_RUNS.read_bytes()).hexdigest(),
        'runs': [{'manifest_seed': m, 'entry': t, 'seed': SEED, 'pilot_q_sha256': pilot_rows[(m, t)]['q_sha256'],
                  'pilot_return': pilot_rows[(m, t)]['return']} for m in MANIFESTS for t in ENTRIES],
        'rerun_for_reproducibility': {'manifest_seed': RERUN[0], 'entry': RERUN[1]},
        'q_learning': {'variant': 'q_goal_aware_filtered', 'hyper_parameters': hp, 'episodes': episodes, 'source': 'C5 (pilot plan)'},
        'checkpoints': [1000, 5000, 10000, 25000, 50000],
        'files': {p: sha_file(p) for p in FILES},
        'thresholds': THRESHOLDS,
        'checks': ['replay return / P(goal) / P(detected) / E[actions] equal the pilot row within replay_tolerance, else REPLAY_MISMATCH and stop',
                   'replay Q-table SHA-256 compared with the q_sha256 the pilot recorded (the pilot did not store the table)',
                   'the locked q_trainer path (with checkpoint observer) gives the same final Q-table SHA as the counted path',
                   'a second counted run of the rerun pair gives the same Q-table SHA',
                   'performance-difference identity: sum of reach * (V* - Q*(s, a_Q)) == DP value - Q return within 1e-9'],
        'loss_categories': {'unseen_state': 'state never a training decision state',
                            'filter_removed_dp_action': 'DP action not offered by the filter',
                            'optimal_untried': 'DP action offered but never tried in training',
                            'optimal_undertried': 'DP action tried 1..under_tried_trials-1 times',
                            'well_tried_estimation_error': 'DP action tried >= under_tried_trials times, Q still prefers another action'},
        'gates_proposal_only': {
            'unseen_state_probability >= 0.05': 'candidate: inference rule for unseen states (direction 3)',
            'optimal_untried + optimal_undertried share of loss >= 0.5': 'candidate: exploration / episode mini-grid (direction 2)',
            'well_tried_estimation_error share of loss >= 0.5': 'candidate: learning-rate / TD propagation / replay check; not more episodes by default',
            'filter_removed_dp_action share > 0': 'filter design issue (only if the DP action is actually removed)'},
        'stop_rule': 'Stop after the 6 runs and the report. Run no direction automatically.',
        'outputs': ['TELEMETRY_REPORT.md', 'run_summary.csv', 'state_telemetry_top.csv', 'checkpoint_curves.csv',
                    'reproduction.json', 'integrity_report.json', 'plan.yaml'],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))))


def load_plan():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    pilot_plan, pilot_sha = pilot.load_plan()
    if pilot_sha != plan['pilot_plan_sha256'] or hashlib.sha256(PILOT_RUNS.read_bytes()).hexdigest() != plan['pilot_runs_sha256']:
        raise SystemExit('refused: pilot plan or pilot runs changed')
    bad = [p for p, s in plan['files'].items() if sha_file(p) != s]
    if bad:
        raise SystemExit(f'refused: telemetry files changed: {bad}')
    return plan, pilot_plan, sha_file(str(PLAN.relative_to(ROOT)))


def job(manifest_seed, tail, scratch, rerun):
    from reward_grounded_v2_diagnosis import ValueDP
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import membership_index
    from rladpath.env.reward_reference_fast_eval import FastGoalFilter
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_telemetry_v2 as tm
    sys.setrecursionlimit(10_000)
    plan, pilot_plan, plan_sha = load_plan()
    spec = next((r for r in plan['runs'] if r['manifest_seed'] == manifest_seed and r['entry'] == tail), None)
    if spec is None:
        raise SystemExit('refused: run outside the plan')
    th = plan['thresholds']
    hp, episodes = plan['q_learning']['hyper_parameters'], plan['q_learning']['episodes']
    pilot_row = next(r for r in map(json.loads, PILOT_RUNS.read_text(encoding='utf-8').splitlines())
                     if r['variant'] == 'q_goal_aware_filtered' and r['manifest_seed'] == manifest_seed and r['entry'] == tail and r['seed'] == SEED)
    out = {'manifest_seed': manifest_seed, 'entry': tail, 'seed': SEED, 'plan_sha256': plan_sha}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, sha = pilot.make_env(pilot_plan, manifest_seed, tail)
        horizon = env.max_steps
        # ---- training (no DP exists in this process yet) ----
        t = time.perf_counter()
        q, tel, snaps, outcomes = tm.train_recorded(env, SEED, hp, episodes)
        out['train_seconds_counted'] = time.perf_counter() - t
        out['q_sha256'] = tm.q_sha256(q)
        result = ev.evaluate(env, q_chooser(env, q), expected_manifest_sha256=sha)
        fields = ('return', 'p_goal', 'p_detected', 'expected_actions')
        out['replay'] = {k: result[k] for k in fields}
        out['pilot'] = {k: pilot_row[k] for k in fields}
        out['replay_matches_pilot'] = all(abs(result[k] - pilot_row[k]) <= th['replay_tolerance'] for k in fields)
        out['q_sha_matches_pilot_recorded'] = out['q_sha256'] == pilot_row['q_sha256']
        if not out['replay_matches_pilot']:
            out['status'] = 'REPLAY_MISMATCH'
            write(scratch, out)
            return
        t = time.perf_counter()
        q_locked, copies, trace = tm.train_checkpointed(env, SEED, hp, episodes)
        out['train_seconds_locked_path'] = time.perf_counter() - t
        out['locked_path_q_sha256'] = tm.q_sha256(q_locked)
        out['locked_path_same_q'] = out['locked_path_q_sha256'] == out['q_sha256']
        del q_locked
        if rerun:
            q_again = tm.train_recorded(env, SEED, hp, episodes)[0]
            out['rerun_q_sha256'] = tm.q_sha256(q_again)
            out['rerun_same_q'] = out['rerun_q_sha256'] == out['q_sha256']
            del q_again
        # ---- diagnosis: DP only from here on ----
        dp = ValueDP(env)
        choose = q_chooser(env, q)
        s0 = env.initial_state()
        v_star = dp.v(s0)
        filt = FastGoalFilter(env)
        visits, trials, lr = tel['state_visits'], tel['action_trials'], tel['lr_counts']
        states = tm.policy_states(env, choose)
        rows, loss_total = [], 0.0
        for key, (state, reach) in states.items():
            legal = env.legal_actions(state)
            offered = filt.legal_actions(state)
            a_q = choose(state)
            v_s, a_dp = dp.best(state)
            q_dp_aq = dp.q(state, a_q)
            loss = reach * (v_s - q_dp_aq)
            loss_total += loss
            row_q = q.get(key, {})
            tried = {a: trials[(key, a)] for a in offered if trials[(key, a)] > 0}
            fallback = not any(a in row_q for a in legal)
            dp_trials = trials[(key, a_dp)] if a_dp else 0
            if visits[key] == 0:
                category = 'unseen_state'
            elif a_dp not in offered:
                category = 'filter_removed_dp_action'
            elif dp_trials == 0:
                category = 'optimal_untried'
            elif dp_trials < th['under_tried_trials']:
                category = 'optimal_undertried'
            else:
                category = 'well_tried_estimation_error'
            child_error = None
            if a_dp is not None and a_dp != a_q:
                nxt = env.next_state(state, a_dp, 'success')
                if not env.is_goal(nxt) and nxt.ad_state.remaining_steps > 0 and env.legal_actions(nxt):
                    nrow = q.get(env.decision_key(nxt), {})
                    known = [b for b in env.legal_actions(nxt) if b in nrow]
                    child_error = (max(nrow[b] for b in known) - dp.v(nxt)) if known else None
            pq, pdp = env.get_action_params(a_q), env.get_action_params(a_dp) if a_dp else None
            rows.append({
                'manifest_seed': manifest_seed, 'entry': tail, 'state_id': key_id(key), 'remaining_steps': state.ad_state.remaining_steps,
                'failed_edges': len(state.failed_actions), 'reach': reach, 'train_visits': visits[key], 'legal_before_filter': len(legal),
                'offered_after_filter': len(offered), 'actions_tried': len(tried), 'untried_offered': len(offered) - len(tried),
                'online_updates_total': sum(trials[(key, a)] for a in offered), 'replay_updates_total': sum(lr[(key, a)] - trials[(key, a)] for a in offered),
                'fallback': fallback, 'greedy_action': a_q, 'dp_action': a_dp, 'same_as_dp': a_q == a_dp,
                'dp_action_offered': a_dp in offered,
                'q_learned_greedy': row_q.get(a_q), 'q_dp_greedy': q_dp_aq, 'q_error_greedy': (row_q[a_q] - q_dp_aq) if a_q in row_q else None,
                'q_learned_dp_action': row_q.get(a_dp), 'q_dp_dp_action': v_s,
                'q_error_dp_action': (row_q[a_dp] - v_s) if a_dp in row_q else None,
                'dp_action_trials': dp_trials, 'greedy_action_trials': trials[(key, a_q)],
                'dp_action_online_updates': dp_trials, 'dp_action_replay_updates': (lr[(key, a_dp)] - dp_trials) if a_dp else 0,
                'loss_contribution': loss, 'category': category if loss > 1e-12 else 'no_loss', 'child_value_error_dp_success': child_error,
                'q_ps': pq.success_probability, 'q_pf': pq.failure_probability, 'q_pd': pq.detection_probability,
                'dp_ps': pdp.success_probability if pdp else None, 'dp_pf': pdp.failure_probability if pdp else None,
                'dp_pd': pdp.detection_probability if pdp else None,
                'tried_q_values': json.dumps(sorted(((round(row_q[a], 4), tried[a]) for a in tried if a in row_q), reverse=True)[:8])})
        out['dp_value'] = v_star
        out['pdl_sum'] = loss_total
        out['pdl_identity_error'] = abs(loss_total - (v_star - result['return']))
        mass = sum(r['reach'] for r in rows)
        significant = [r for r in rows if r['reach'] >= th['reach_mass_state']]
        out['metrics'] = {
            'decision_states_reached': len(rows), 'reach_mass_total': mass,
            'unseen_state_probability': tm.hit_probability(env, choose, lambda s: visits[env.decision_key(s)] == 0),
            'fallback_state_probability': tm.hit_probability(env, choose, lambda s: not any(a in q.get(env.decision_key(s), {}) for a in env.legal_actions(s))),
            'coverage_reach_weighted': sum(r['reach'] for r in rows if r['train_visits'] > 0) / mass,
            'unseen_action_rate_mean': st.mean(r['untried_offered'] / r['offered_after_filter'] for r in significant) if significant else None,
            'unseen_action_rate_reach_weighted': (sum(r['reach'] * r['untried_offered'] / r['offered_after_filter'] for r in significant)
                                                  / sum(r['reach'] for r in significant)) if significant else None,
            'loss_by_remaining': {str(h): sum(r['loss_contribution'] for r in rows if r['remaining_steps'] == h) for h in range(1, horizon + 1)},
            'loss_by_category': {c: sum(r['loss_contribution'] for r in rows if r['category'] == c)
                                 for c in ('unseen_state', 'filter_removed_dp_action', 'optimal_untried', 'optimal_undertried', 'well_tried_estimation_error')},
            'reach_mass_dp_action_removed_by_filter': sum(r['reach'] for r in rows if not r['dp_action_offered']) / mass}
        top = sorted(rows, key=lambda r: -r['loss_contribution'])[:th['top_states_per_run']]
        out['top_states'] = top
        top_keys = [k for k, (s, _) in states.items() if key_id(k) in {r['state_id'] for r in top[:10]}]
        curves = []
        returns = tel['episode_returns']
        for cp in plan['checkpoints']:
            table = copies.get(cp, {})
            goal_eps, det_eps = tm.episode_outcomes(returns[:cp], horizon)
            cp_eval = ev.evaluate(env, q_chooser(env, table), expected_manifest_sha256=sha)
            errs, agree = [], 0
            for k in top_keys:
                state = states[k][0]
                v_s, a_dp = dp.best(state)
                row_cp = table.get(k, {})
                if a_dp in row_cp:
                    errs.append(abs(row_cp[a_dp] - v_s))
                agree += q_chooser(env, table)(state) == a_dp
            curves.append({'manifest_seed': manifest_seed, 'entry': tail, 'episode': cp,
                           'decision_states_seen': snaps.get(cp, {}).get('decision_states_seen'),
                           'state_actions_tried': snaps.get(cp, {}).get('state_actions_tried'), 'q_table_rows': len(table),
                           'successful_episodes': goal_eps, 'detection_episodes': det_eps, 'mean_episode_return': st.mean(returns[:cp]),
                           'policy_exact_return': cp_eval['return'], 'policy_p_goal': cp_eval['p_goal'],
                           'top10_mean_abs_q_error_dp_action': st.mean(errs) if errs else None, 'top10_dp_action_q_known': len(errs),
                           'top10_greedy_equals_dp': agree})
        out['checkpoints'] = curves
        del copies
        out['telemetry_totals'] = {k: tel[k] for k in ('environment_steps', 'online_q_updates', 'replay_q_updates', 'distinct_states_visited',
                                                      'distinct_pairs_tried', 'q_table_states', 'successful_episodes')}
        out['sampled_outcomes'] = outcomes
    out['wall_seconds'] = time.perf_counter() - started
    out['status'] = 'complete'
    write(scratch, out)


def write(scratch, out):
    folder = Path(scratch) / 'rows'
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{out['manifest_seed']}_{out['entry']}.json"
    (folder / name).write_text(json.dumps(out, default=str), encoding='utf-8')
    print(out['manifest_seed'], out['entry'], out.get('status'), flush=True)


def run(scratch):
    plan, _, plan_sha = load_plan()
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    before = {p: sha_file(p) for p in smoke['locked_dependencies']}
    procs = []
    for spec in plan['runs']:
        cmd = [sys.executable, str(Path(__file__)), 'job', str(spec['manifest_seed']), spec['entry'], str(scratch)]
        if (spec['manifest_seed'], spec['entry']) == tuple(plan['rerun_for_reproducibility'].values()):
            cmd.append('--rerun')
        procs.append(cmd)
    started, running, log = time.perf_counter(), [], {}
    errors = Path(scratch) / 'stderr'
    errors.mkdir(parents=True, exist_ok=True)
    while procs or running:
        while procs and len(running) < 3:
            cmd = procs.pop(0)
            handle = open(errors / f'{cmd[3]}_{cmd[4]}.txt', 'w', encoding='utf-8')
            running.append((subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=handle), handle, cmd))
        time.sleep(2)
        for item in list(running):
            if item[0].poll() is not None:
                item[1].close()
                log[f'{item[2][3]}_{item[2][4]}'] = item[0].returncode
                running.remove(item)
    log_out = {'plan_sha256': plan_sha, 'returncodes': log, 'wall_seconds': time.perf_counter() - started, 'integrity_before': before}
    (Path(scratch) / 'run_log.json').write_text(json.dumps(log_out, indent=1), encoding='utf-8')
    print(json.dumps({k: log_out[k] for k in ('returncodes', 'wall_seconds')}))


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        w = csv.DictWriter(handle, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f'{v:.10g}' if isinstance(v, float) else v) for k, v in r.items()})


def report(scratch):
    plan, _, plan_sha = load_plan()
    rows = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(scratch) / 'rows').glob('*.json'))]
    log = json.loads((Path(scratch) / 'run_log.json').read_text(encoding='utf-8'))
    summary, states, curves = [], [], []
    for r in rows:
        if r.get('status') != 'complete':
            summary.append({'manifest_seed': r['manifest_seed'], 'entry': r['entry'], 'status': r.get('status')})
            continue
        m = r['metrics']
        total = sum(m['loss_by_category'].values())
        summary.append({'manifest_seed': r['manifest_seed'], 'entry': r['entry'], 'status': r['status'],
                        'q_return': r['replay']['return'], 'dp_value': r['dp_value'], 'dp_minus_q': r['dp_value'] - r['replay']['return'],
                        'replay_matches_pilot': r['replay_matches_pilot'], 'q_sha_matches_pilot_recorded': r['q_sha_matches_pilot_recorded'],
                        'locked_path_same_q': r['locked_path_same_q'], 'pdl_identity_error': r['pdl_identity_error'],
                        'decision_states_reached': m['decision_states_reached'], 'unseen_state_probability': m['unseen_state_probability'],
                        'fallback_state_probability': m['fallback_state_probability'], 'coverage_reach_weighted': m['coverage_reach_weighted'],
                        'unseen_action_rate_mean': m['unseen_action_rate_mean'], 'unseen_action_rate_reach_weighted': m['unseen_action_rate_reach_weighted'],
                        **{f'loss_remaining_{h}': v for h, v in m['loss_by_remaining'].items()},
                        **{f'loss_{c}': v for c, v in m['loss_by_category'].items()},
                        **{f'share_{c}': (v / total if total > 0 else 0.0) for c, v in m['loss_by_category'].items()},
                        'train_seconds_counted': r['train_seconds_counted'], 'train_seconds_locked_path': r['train_seconds_locked_path'],
                        'wall_seconds': r['wall_seconds'], **{f'tel_{k}': v for k, v in r['telemetry_totals'].items()}})
        states += r['top_states']
        curves += r['checkpoints']
    write_csv(OUT / 'run_summary.csv', summary)
    write_csv(OUT / 'state_telemetry_top.csv', states)
    write_csv(OUT / 'checkpoint_curves.csv', curves)
    repro = {'plan_sha256': plan_sha, 'runs': [{k: r.get(k) for k in ('manifest_seed', 'entry', 'status', 'replay', 'pilot', 'replay_matches_pilot',
                                                                        'q_sha256', 'q_sha_matches_pilot_recorded', 'locked_path_q_sha256',
                                                                        'locked_path_same_q', 'rerun_q_sha256', 'rerun_same_q', 'pdl_identity_error')}
                                               for r in rows],
             'all_replays_match_pilot': all(r.get('replay_matches_pilot') for r in rows) and len(rows) == len(plan['runs']),
             'all_q_sha_match_pilot_recorded': all(r.get('q_sha_matches_pilot_recorded') for r in rows),
             'all_locked_path_same_q': all(r.get('locked_path_same_q') for r in rows),
             'rerun_same_q': next((r.get('rerun_same_q') for r in rows if r.get('rerun_q_sha256')), None),
             'returncodes': log['returncodes']}
    (OUT / 'reproduction.json').write_text(json.dumps(repro, indent=1), encoding='utf-8')
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    after = {p: sha_file(p) for p in smoke['locked_dependencies']}
    pilot.load_plan()
    integrity = {'plan_sha256': plan_sha, 'old_dependencies_unchanged': after == log['integrity_before'] and all(after[p] == s for p, s in smoke['locked_dependencies'].items()),
                 'telemetry_files_unchanged': all(sha_file(p) == s for p, s in plan['files'].items()),
                 'pilot_plan_and_files_unchanged': True, 'pilot_runs_unchanged': hashlib.sha256(PILOT_RUNS.read_bytes()).hexdigest() == plan['pilot_runs_sha256'],
                 'q_tables_written': 0, 'report_entries_opened': False, 'seeds_101_105_used': False}
    (OUT / 'integrity_report.json').write_text(json.dumps(integrity, indent=1), encoding='utf-8')
    print(json.dumps({k: repro[k] for k in ('all_replays_match_pilot', 'all_q_sha_match_pilot_recorded', 'all_locked_path_same_q', 'rerun_same_q')}),
          json.dumps(integrity))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'lock':
        lock()
    elif cmd == 'job':
        job(int(sys.argv[2]), sys.argv[3], sys.argv[4], '--rerun' in sys.argv)
    elif cmd == 'run':
        run(Path(sys.argv[2]))
    elif cmd == 'report':
        report(Path(sys.argv[2]))
    else:
        raise SystemExit('unknown command')
