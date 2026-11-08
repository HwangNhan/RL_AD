"""PROPOSAL_ALIGNMENT_FINAL_V1: fixed C5 on goal A (DOMAIN_ADMIN_PRIVILEGE). Nothing here tunes, selects or drops anything.

    python scripts/proposal_alignment_runner.py lock      write plan.yaml (refused if it exists); computes d*_A per task before any result
    python scripts/proposal_alignment_runner.py small     6 development cases (1026, 1119 x manifests 20261104/05/06, seed 1)
    python scripts/proposal_alignment_runner.py full      41 entries x manifests 20261111/12/13 x seeds 101-105
    python scripts/proposal_alignment_runner.py idle      registered idle-latency pass: 10 runs, one worker, after the full run
    python scripts/proposal_alignment_runner.py status    read-only progress

Same trainer wrapper, measurement protocol and ranking as rl_final_completion_runner (imported, not copied); only the goal and the
horizon differ. Only one runner may run: runner.lock holds the PID and its start time. Finished rows are kept and skipped on resume
after their hash is checked; a half-written .tmp row is deleted at start. Every attempt and error stays in attempts.jsonl.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import pickle
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts'), str(ROOT / 'scripts/r3_probes')]
import rl_final_completion_runner as base  # noqa: E402

OUT = ROOT / 'outputs/review3/proposal_alignment_final_v1'
ROWS = OUT / 'run_rows'
PLAN = OUT / 'plan.yaml'
ATTEMPTS = OUT / 'attempts.jsonl'
LOCK = OUT / 'runner.lock'
RUN_KIND = 'CORRECTED_GOAL_EVALUATION'
GOAL = 'DOMAIN_ADMIN_PRIVILEGE'
DSTAR_CAP = 8
DIGEST_FILES = sorted({*[f for f in base.DIGEST_FILES if f != 'scripts/rl_final_completion_runner.py'], 'scripts/rl_final_completion_runner.py', 'scripts/proposal_alignment_runner.py',
                       'src/rladpath/env/goal_domain_admin_v1.py', 'scripts/r3_probes/proposal_goal_audit.py'})
IDLE_CASES = None   # filled from the plan: first entry of each group, manifest 20261111, seed 101


def source_digest():
    files = {rel: base.sha_file(rel) for rel in DIGEST_FILES}
    return base.sha_bytes(json.dumps(files, sort_keys=True).encode()), files


def task_slice():
    import reward_grounded_v2_pilot as P
    return P.build_slice()


def entry_of(r3, tail):
    return next(e for e in [*r3['split']['report_entries'], *r3['split']['tuning_entries']] if e.endswith(tail))


def lock():
    import yaml
    from proposal_goal_audit import depth
    from rladpath.env import goal_domain_admin_v1 as ga
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    if PLAN.exists():
        raise SystemExit('plan.yaml exists; a locked plan is never rewritten')
    hold, final = base.registered()
    r3, graph, sliced = task_slice()
    tails = [*hold['entries'], *sorted({t for _, t in base.DEV_CASES})]
    probe = gt2.build_manifest(sliced, 1, scope={'d_star': 'topology only'})   # probabilities play no part in d*
    d_star, status = {}, {}
    with membership_index.fast_membership():
        for tail in tails:
            env = ga.make_env(graph, sliced, entry_of(r3, tail), r3['target'], DSTAR_CAP, probe, GOAL)
            d, _ = depth(env, DSTAR_CAP)
            d_star[tail] = d
            status[tail] = 'initial_goal' if d == 0 else 'valid' if d is not None else f'unreachable_within_{DSTAR_CAP}'
    digest, files = source_digest()
    groups = {str(g): list(v) for g, v in hold['groups'].items()}
    body = {
        'stage': 'proposal_alignment_final_v1', 'run_kind': RUN_KIND,
        'run_kind_reason': 'Goal A differs from goal B on every registered task: d*_A = 2 and d*_B = 3 on all 43 entries (goal_audit.json), and the fixtures separate them. New Q-tables are trained; no goal-B table is reused.',
        'locked_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'source_digest': digest, 'source_files': files, 'dependency_versions': base.versions(),
        'goal_semantics': {'goal_mode': GOAL, 'version': ga.SEMANTICS_VERSION, 'meaning': ga.MEANING, 'spec': 'GOAL_A_SPEC.md', 'account_types': sorted(ga.ACCOUNT_TYPES), 'target': r3['target'], 'target_rule': 'Group with RID 512, compared by SID'},
        'c5_config': {'file': 'configs/grounded_v2_c5_freeze.yaml', 'sha256': base.sha_file('configs/grounded_v2_c5_freeze.yaml'), 'hyper_parameters': final['hyper_parameters_c5'], 'episodes': final['episodes']},
        'dataset_and_manifests': {'source': 'the registered slice of reward_grounded_v2_pilot.build_slice (complete for goal A: only KERBEROAST is dropped and no action reads tickets, goal_audit.json); manifests rebuilt and SHA-checked by reward_grounded_v2_final.build_env', 'slice_actions': len(sliced), 'manifests': hold['manifests']},
        'tasks': {'set_name': 'fixed evaluation set already used (not a new independent holdout)', 'entries': hold['entries'], 'groups': groups, 'groups_note': 'registered structural groups, kept unchanged', 'seeds': hold['seeds'],
                  'horizon_rule': 'H = d*_A + 1', 'd_star_space': f'fewest hops over AD states with legal actions only and the success successor (proposal_goal_audit.depth), searched up to {DSTAR_CAP} hops; probabilities play no part',
                  'd_star_a': d_star, 'task_status': status},
        'small_run': {'cases': [{'manifest': m, 'entry': t} for m, t in base.DEV_CASES], 'seed': 1},
        'idle_latency': {'cases': [{'manifest': 20261111, 'entry': v[0], 'seed': 101} for v in groups.values()], 'workers': 1, 'counted_in_results': False,
                         'purpose': 'decision latency with no concurrent training; retrains the registered run and checks that its Q SHA equals the full run'},
        'expected': {'q_runs': len(hold['entries']) * len(hold['manifests']) * len(hold['seeds']), 'baseline_rows': len(hold['entries']) * len(hold['manifests'])},
        'checkpoints': [1000, 5000, 10000, 25000, 50000], 'history_window_episodes': base.WINDOW, 'aggregation': hold['aggregation'], 'statistics': hold['statistics'],
        'win_rule': 'difference favours Q AND paired 95% CI excludes 0 AND Q better in >= 6/10 groups', 'choke_budgets': list(base.BUDGETS), 'primary_budget': base.PRIMARY_BUDGET,
        'workers': base.WORKERS, 'job_timeout_seconds': base.JOB_TIMEOUT_SECONDS, 'ram_note': 'no hard RAM limit; process peak recorded per job',
        'metrics': 'return, P(goal), P(detected), expected actions, DP gap, top-1/3/5 delta_V, delta_P_goal, P(detected) after - before, DP occupancy share on removed edges, reachability within H, performance per MEASUREMENT_PROTOCOL.md of rl_final_completion_v1; delta_P_detected direction "higher" fixed here before any result',
        'stop_rule': 'An invariant violation, a non-finite metric, a goal-B table loaded for goal A, or a process error stops the full run until the cause is found. Q not winning is not a reason to change anything. No tuning, no retraining with other settings, no manifest or seed selection, no dropped runs.',
        'retry_policy': 'A failed job is retried at most once with identical inputs. Every attempt and error stays in attempts.jsonl. Seeds and manifests are fixed and Q is deterministic, so no best-of selection is possible.',
        'resume': 'rows are written to a .tmp file and renamed, then a .sha256 marker; a row counts as done only when its marker matches; at most the running jobs (8 task x manifest jobs of 5 seeds) are lost on interruption',
        'output_schema': 'proposal-alignment-run-v1'}
    OUT.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(yaml.safe_dump(body, sort_keys=False, allow_unicode=True), encoding='utf-8')
    print('locked', base.sha_file(PLAN.relative_to(ROOT).as_posix())[:16], digest[:16], 'd*_A', sorted(set(d_star.values()), key=str), 'status', sorted(set(status.values())))


def load_plan():
    import yaml
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    digest, files = source_digest()
    if digest != plan['source_digest']:
        changed = [k for k, v in files.items() if plan['source_files'].get(k) != v]
        raise SystemExit(f'refused: source differs from the locked plan: {changed}')
    return plan


def remediation_measure(env, graph, actions, manifest, sets, sha):
    """reward_grounded_v2_final.remediation_measure with a goal-preserving copy (goal_domain_admin_v1.remove_edges); same formulas."""
    from rladpath.env import goal_domain_admin_v1 as ga
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.experiment_v2 import choke_ranking_v1 as cr

    def measure(e):
        dp = ev.solve(e, expected_manifest_sha256=sha)
        res = ev.evaluate(e, dp['choose'], expected_manifest_sha256=sha)
        return {'value': dp['value'], 'p_goal': res['p_goal'], 'p_detected': res['p_detected'], 'expected_actions': res['expected_actions'],
                'identity_error': res['identity_error'], 'eval_minus_value': abs(res['return'] - dp['value']), 'occupancy': cr.policy_occupancy(e, dp['choose']), 'goal_mode': e.goal_mode}
    before = measure(env)
    total = sum(before['occupancy'].values())
    cache, out = {}, {}
    for name, removed in sets.items():
        key = frozenset(removed)
        if key not in cache:
            cache[key] = measure(ga.remove_edges(env, graph, actions, removed, manifest))
        a = cache[key]
        out[name] = {'removed': removed, 'delta_V': before['value'] - a['value'], 'delta_P_goal': before['p_goal'] - a['p_goal'], 'delta_P_detected': a['p_detected'] - before['p_detected'],
                     'alternative_edge_coverage': sum(before['occupancy'].get(x, 0.0) for x in removed) / total if total else 0.0, 'dp_p_goal_after': a['p_goal'],
                     'goal_unreachable': a['p_goal'] == 0.0, 'identity_ok': a['identity_error'] <= base.TOL and a['eval_minus_value'] <= base.TOL, 'copy_goal_mode': a['goal_mode']}
    return {k: v for k, v in before.items() if k != 'occupancy'}, out


def build_env(plan, kind, manifest_seed, tail):
    """The registered graph, slice and manifest (rebuilt and SHA-checked by reward_grounded_v2_final.build_env), with goal A and H = d*_A + 1."""
    import reward_grounded_v2_final as F
    from rladpath.env import goal_domain_admin_v1 as ga
    final_plan, pilot_plan, _ = F.load_plan()
    b_env, manifest, graph, sliced = F.build_env(final_plan, pilot_plan, manifest_seed, tail, kind in ('full', 'idle'))
    d = plan['tasks']['d_star_a'][tail]
    env = ga.make_env(graph, sliced, b_env.entry_node, b_env.target_node, d + 1, manifest, GOAL)
    return env, manifest, graph, sliced


def job(kind, manifest_seed, tail):
    """One task x manifest. Rankings are fixed before any DP exists in this process."""
    import psutil
    from rladpath.env import goal_domain_admin_v1 as ga
    from rladpath.env import grounded_eval_contract_v1 as ev
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    from rladpath.experiment_v2 import choke_semantics_v1 as cs
    from rladpath.experiment_v2 import goal_semantics_v1 as goals
    from rladpath.experiment_v2 import traditional_baselines_v1 as tb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    plan = load_plan()
    hp, episodes = plan['c5_config']['hyper_parameters'], plan['c5_config']['episodes']
    checkpoints = tuple(plan['checkpoints'])
    seeds = plan['tasks']['seeds'] if kind == 'full' else [plan['small_run']['seed']] if kind == 'small' else [101]
    status = plan['tasks']['task_status'][tail]
    row = {'schema': plan['output_schema'], 'kind': kind, 'run_kind': plan['run_kind'], 'manifest_seed': manifest_seed, 'entry': tail, 'goal_mode': GOAL, 'goal_version': ga.SEMANTICS_VERSION,
           'source_digest': plan['source_digest'], 'config_sha256': plan['c5_config']['sha256'], 'plan_sha256': base.sha_file(PLAN.relative_to(ROOT).as_posix()),
           'task_status': status, 'd_star_a': plan['tasks']['d_star_a'][tail], 'started_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'seeds': {}, 'timing': {}}
    wall = time.perf_counter()
    if status != 'valid':
        row.update(status=status, finished_at=time.strftime('%Y-%m-%dT%H:%M:%S%z'))
        return save(kind, manifest_seed, tail, row)
    with membership_index.fast_membership():
        env, manifest, graph, actions = build_env(plan, kind, manifest_seed, tail)
        assert type(env) is ga.DomainAdminGroundedEnv and env.goal_mode == GOAL and env.base_env.goal_mode == GOAL
        sha = manifest['sha256']
        row.update(manifest_sha256=sha, horizon=env.max_steps, slice_actions=len(actions), target=env.target_node, entry_node=env.entry_node)
        candidates = sorted(env.actions_dict)
        edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
        sets, usage = {}, {}
        t_train = t_check = 0.0
        for seed in seeds:
            t = time.perf_counter()
            q, copies, history, training = base.train(env, seed, hp, episodes, checkpoints)
            t_train += time.perf_counter() - t
            data = pickle.dumps(q, protocol=4)
            t = time.perf_counter()
            evaluated = ev.evaluate(env, q_chooser(env, q), expected_manifest_sha256=sha)
            eval_seconds = time.perf_counter() - t
            occupancy = cr.policy_occupancy(env, q_chooser(env, q))
            attempts = cs.edge_attempt_statistics(env, q_chooser(env, q))
            t = time.perf_counter()
            checkpoint_exact = {str(c): {k: v for k, v in ev.evaluate(env, q_chooser(env, copies[c]), expected_manifest_sha256=sha).items() if k in ('return', 'p_goal', 'p_detected')} for c in checkpoints}
            t_check += time.perf_counter() - t
            del copies
            info = psutil.Process().memory_info()
            record = {'run_id': f'{kind}_{manifest_seed}_{tail}_s{seed}', 'status': 'complete', 'q_sha256': base.sha_bytes(data), 'q_pickle_bytes': len(data), 'training': training, 'evaluation_seconds': eval_seconds,
                      'training_peak_mib': getattr(info, 'peak_wset', info.rss) / 2 ** 20, **{k: evaluated[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')},
                      'history': history, 'repeat_attempt_possible': attempts['repeat_possible'], 'checkpoint_exact': checkpoint_exact}
            top = {}
            for budget in base.BUDGETS:
                chosen, padded = cr.rank_edges(occupancy, candidates, budget, edge_key)
                top[budget] = {'removed': chosen, 'padded': padded}
                sets[f'q_s{seed}_k{budget}'] = chosen
            record['top'] = top
            record['occupancy_top5'] = {a: {'occupancy': occupancy.get(a, 0.0), 'attempt_probability': attempts['edges'].get(a, {}).get('attempt_probability', 0.0)} for a in top[5]['removed']}
            record['performance'] = base.measure_methods(env, q, lambda: tb.fewest_hop_path(env), lambda: tb.TopologyGreedy(env))
            row['seeds'][str(seed)] = record
            del q
        row['timing'].update(train_seconds=t_train, checkpoint_evaluation_seconds=t_check)
        t = time.perf_counter()
        path = tb.fewest_hop_path(env)
        greedy = tb.TopologyGreedy(env)
        d_eval = ev.static_path_evaluate(env, path, 'stop', expected_manifest_sha256=sha)
        g_eval = ev.evaluate(env, greedy, expected_manifest_sha256=sha)
        d_occ, g_occ = cr.static_path_occupancy(env, path), cr.policy_occupancy(env, tb.TopologyGreedy(env))
        for name, occupancy in (('dijkstra', d_occ), ('greedy', g_occ)):
            usage[name] = {}
            for budget in base.BUDGETS:
                chosen, padded = cr.rank_edges(occupancy, candidates, budget, edge_key)
                usage[name][budget] = {'removed': chosen, 'padded': padded}
                sets[f'{name}_k{budget}'] = chosen
        keep = ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')
        row['dijkstra'] = {'path': path, 'path_reaches_goal_a': path is not None and env.base_env.is_goal(_walk(env, path)), 'execution': 'static_abort', 'top': usage['dijkstra'], **{k: d_eval[k] for k in keep}}
        row['greedy'] = {'top': usage['greedy'], **{k: g_eval[k] for k in keep}}
        row['timing']['baseline_seconds'] = time.perf_counter() - t
        # ---- DP and removal only from here on ----
        t = time.perf_counter()
        before, removal = remediation_measure(env, graph, actions, manifest, sets, sha)
        row['dp'] = before
        memo = {}
        for name, removed in sets.items():
            key = frozenset(removed)
            if key not in memo:
                memo[key] = cs.goal_reachability(env, removed, deadline=time.perf_counter() + 120)
            removal[name].update(reachability=memo[key]['status'], reachability_horizon=env.max_steps, reachability_explored=memo[key]['explored_state_count'], reachability_reason=memo[key]['reason'],
                                 dp_policy_goal_probability_zero=removal[name]['goal_unreachable'])
        row['removal'] = removal
        row['timing']['remediation_seconds'] = time.perf_counter() - t
        a_reach = cs.goal_reachability(env, deadline=time.perf_counter() + 120)
        b_reach = cs.goal_reachability(env, goal_predicate=goals.object_control_predicate(env.target_node), deadline=time.perf_counter() + 120)
        row['goal_scope'] = {'domain_admin_privilege_within_h': a_reach['status'], 'object_control_within_h': b_reach['status'], 'horizon': env.max_steps}
        dpv = before['value']
        row['invariants'] = {'q_not_above_dp': all(s['return'] <= dpv + base.TOL for s in row['seeds'].values()), 'greedy_not_above_dp': g_eval['return'] <= dpv + base.TOL,
                             'identity': all(s['identity_error'] <= base.TOL for s in row['seeds'].values()) and before['identity_error'] <= base.TOL and d_eval['identity_error'] <= base.TOL and g_eval['identity_error'] <= base.TOL,
                             'dp_self_evaluates': before['eval_minus_value'] <= base.TOL, 'removal_identity': all(v['identity_ok'] for v in removal.values()), 'removal_copies_keep_goal_a': all(v['copy_goal_mode'] == GOAL for v in removal.values()),
                             'manifest': env.manifest_sha256 == sha, 'reachability_consistent_with_positive_p_goal': all(not (v['dp_p_goal_after'] > 0 and v['reachability'] == 'unreachable') for v in removal.values()),
                             'goal_a_reachable_within_h': a_reach['status'] == 'reachable', 'dijkstra_path_reaches_goal_a': row['dijkstra']['path_reaches_goal_a']}
        row['finite'] = all(isinstance(x, (int, float)) and x == x and abs(x) != float('inf') for s in row['seeds'].values() for x in (s['return'], s['p_goal'], s['p_detected'], s['expected_actions']))
        row['dijkstra_above_no_stop_dp'] = d_eval['return'] > dpv + base.TOL
    info = psutil.Process().memory_info()
    row['process_peak_mib'] = getattr(info, 'peak_wset', info.rss) / 2 ** 20
    row['wall_seconds'] = time.perf_counter() - wall
    row['finished_at'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    row['status'] = 'complete'
    return save(kind, manifest_seed, tail, row)


def _walk(env, path):
    from rladpath.env.grounded_transition_v2 import GroundedState
    state = env.initial_state()
    for a in path or []:
        state = env.next_state(state, a, 'success')
    return state.ad_state if isinstance(state, GroundedState) else state


def save(kind, manifest_seed, tail, row):
    ROWS.mkdir(parents=True, exist_ok=True)
    data = json.dumps(row, default=str, allow_nan=False).encode('utf-8')
    target = ROWS / f'{kind}_{manifest_seed}_{tail}.json'
    temp = target.with_suffix('.tmp')
    temp.write_bytes(data)
    os.replace(temp, target)
    (ROWS / f'{target.stem}.sha256').write_text(base.sha_bytes(data), encoding='utf-8')


def valid_row(path):
    return base.valid_row(path)


def attempt_log(entry):
    with open(ATTEMPTS, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(entry) + '\n')


def take_lock():
    """Refuses when another live runner holds runner.lock; a lock of a dead process (or a reused PID) is replaced."""
    import psutil
    if LOCK.exists():
        held = json.loads(LOCK.read_text(encoding='utf-8'))
        try:
            proc = psutil.Process(held['pid'])
            if abs(proc.create_time() - held['created']) < 1.0:
                raise SystemExit(f"refused: runner PID {held['pid']} is already running (runner.lock)")
        except psutil.Error:
            pass
        attempt_log({'event': 'stale_lock_replaced', 'held': held, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
    me = psutil.Process()
    LOCK.write_text(json.dumps({'pid': me.pid, 'created': me.create_time(), 'started_at': time.strftime('%Y-%m-%dT%H:%M:%S%z')}), encoding='utf-8')


def release_lock():
    try:
        if json.loads(LOCK.read_text(encoding='utf-8'))['pid'] == os.getpid():
            LOCK.unlink()
    except (OSError, ValueError):
        pass


def orchestrate(kind, jobs, workers=None):
    plan = load_plan()
    OUT.mkdir(parents=True, exist_ok=True)
    take_lock()
    try:
        ROWS.mkdir(parents=True, exist_ok=True)
        for half in ROWS.glob('*.tmp'):
            attempt_log({'event': 'partial_row_removed', 'file': half.name, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
            half.unlink()
        logs = OUT / 'worker_logs'
        logs.mkdir(exist_ok=True)
        pending = [(m, t, 1) for m, t in jobs if not valid_row(ROWS / f'{kind}_{m}_{t}.json')]
        print(f'{len(jobs) - len(pending)} finished, {len(pending)} to run', flush=True)
        running, failed = [], []
        env = {**os.environ, 'PYTHONPATH': os.pathsep.join([str(ROOT / 'src'), str(ROOT / 'scripts'), str(ROOT / 'scripts/r3_probes')]), 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8'}
        limit = workers or plan['workers']
        while pending or running:
            while pending and len(running) < limit:
                m, t, attempt = pending.pop(0)
                handle = open(logs / f'{kind}_{m}_{t}_a{attempt}.txt', 'w', encoding='utf-8')
                proc = subprocess.Popen([sys.executable, '-W', 'ignore', str(Path(__file__)), 'job', kind, str(m), t], cwd=str(ROOT), env=env, stdout=handle, stderr=subprocess.STDOUT)
                running.append((proc, handle, m, t, attempt, time.time()))
                attempt_log({'event': 'start', 'kind': kind, 'manifest': m, 'entry': t, 'attempt': attempt, 'pid': proc.pid, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
            time.sleep(3)
            for item in list(running):
                proc, handle, m, t, attempt, began = item
                if proc.poll() is None and time.time() - began > plan['job_timeout_seconds']:
                    proc.kill()
                    proc.wait()
                if proc.poll() is None:
                    continue
                handle.close()
                running.remove(item)
                ok = proc.returncode == 0 and valid_row(ROWS / f'{kind}_{m}_{t}.json')
                attempt_log({'event': 'end', 'kind': kind, 'manifest': m, 'entry': t, 'attempt': attempt, 'code': proc.returncode, 'ok': ok, 'seconds': round(time.time() - began, 1), 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
                done = sum(1 for p in ROWS.glob(f'{kind}_*.json'))
                print(f'{done}/{len(jobs)} {m} {t} {"ok" if ok else "FAILED code " + str(proc.returncode)}', flush=True)
                if not ok:
                    (pending.append((m, t, attempt + 1)) if attempt < 2 else failed.append((m, t)))
        print(json.dumps({'kind': kind, 'failed': failed}))
    finally:
        release_lock()


def status():
    import psutil
    plan = load_plan()
    held = json.loads(LOCK.read_text(encoding='utf-8')) if LOCK.exists() else None
    alive = False
    if held:
        try:
            alive = abs(psutil.Process(held['pid']).create_time() - held['created']) < 1.0
        except psutil.Error:
            alive = False
    workers = []
    for proc in psutil.process_iter():
        try:
            line = ' '.join(proc.cmdline())
        except psutil.Error:
            continue
        if 'proposal_alignment_runner.py' in line and ' job ' in line:
            workers.append(proc.pid)
    done = {k: sum(1 for p in ROWS.glob(f'{k}_*.json') if valid_row(p)) for k in ('small', 'full', 'idle')}
    print(json.dumps({'checked_at': time.strftime('%Y-%m-%d %H:%M:%S%z'), 'runner_lock': held, 'runner_alive': alive, 'workers': workers, 'finished_rows': done,
                      'expected_rows': {'small': 6, 'full': plan['expected']['baseline_rows'], 'idle': len(plan['idle_latency']['cases'])}}, indent=1))


def main():
    command = sys.argv[1]
    if command == 'lock':
        lock()
    elif command == 'job':
        job(sys.argv[2], int(sys.argv[3]), sys.argv[4])
    elif command == 'small':
        orchestrate('small', base.DEV_CASES)
    elif command == 'full':
        plan = load_plan()
        orchestrate('full', [(m, t) for m in plan['dataset_and_manifests']['manifests'] for t in plan['tasks']['entries']])
    elif command == 'idle':
        plan = load_plan()
        orchestrate('idle', [(c['manifest'], c['entry']) for c in plan['idle_latency']['cases']], workers=1)
    elif command == 'status':
        status()
    else:
        raise SystemExit(f'unknown command {command}')


if __name__ == '__main__':
    main()
