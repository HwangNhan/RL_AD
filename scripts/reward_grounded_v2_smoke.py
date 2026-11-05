"""Smoke of reward_profile_rigaki_goel_v1 (configs/reward_profile_rigaki_goel_v1.yaml). New runner; no locked file is edited.

    python scripts/reward_grounded_v2_smoke.py lock                 # manifest + plan with hashes (no experiment run)
    python scripts/reward_grounded_v2_smoke.py fixture              # hand-computed fixture smoke (step 3)
    python scripts/reward_grounded_v2_smoke.py entry <tail> <scratch>   # one development entry (worker, step 4)
    python scripts/reward_grounded_v2_smoke.py run <scratch>        # fixture + entries 1119, 1026 + integrity (step 3-4)

Only plan, manifest, smoke results and the integrity report are written to outputs/reward_reference_v2_grounded/; rows of the
workers go to <scratch> (outside the project). No Q-table is written (hashed in memory). The 41 report entries and seeds 101-105
are refused. Q never sees DP / Dijkstra / greedy results: the DP is solved in the same worker but only after Q is trained.
"""
from __future__ import annotations

import hashlib
import json
import pickle
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

OUT = ROOT / 'outputs/reward_reference_v2_grounded'
PLAN = OUT / 'plan_smoke_v1.yaml'
CONFIG = ROOT / 'configs/reward_profile_rigaki_goel_v1.yaml'
R3_PLAN = ROOT / 'outputs/review3/training/tuning_plan_v2.yaml'
C5_FREEZE = ROOT / 'outputs/reward_reference_v1/tuning_r5_20261102T104745Z/r5_final_freeze.yaml'
APPEND_TARGET = 'outputs/review3/R3_OVERNIGHT_RESULTS.md'
NEW_FILES = ['src/rladpath/env/reward_grounded_v2.py', 'src/rladpath/env/grounded_transition_v2.py',
             'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/grounded_fixture_v2.py',
             'src/rladpath/experiment_v2/grounded_static_baselines.py', 'src/rladpath/training/grounded_q_trainer_v2.py',
             'scripts/reward_grounded_v2_smoke.py', 'configs/reward_profile_rigaki_goel_v1.yaml',
             'tests/test_reward_grounded_v2.py', 'tests/test_grounded_transition_v2.py', 'tests/test_grounded_policy_fairness_v2.py']
LOCKED = [
    'src/rladpath/training/q_trainer_counted.py', 'src/rladpath/training/q_trainer.py', 'src/rladpath/training/state_keys.py',
    'src/rladpath/env/reward_reference.py', 'src/rladpath/env/reward_reference_exact.py',
    'src/rladpath/env/reward_reference_fast_train.py', 'src/rladpath/env/reward_reference_fast_eval.py',
    'src/rladpath/env/legal_cache.py', 'src/rladpath/env/membership_index.py', 'src/rladpath/experiment_v2/pilot_v22.py',
    'src/rladpath/experiment_v2/static_baselines.py', 'scripts/overnight_rr_benchmark.py', 'scripts/r3_tuning.py',
    'scripts/r3_build_graph.py', 'src/rladpath/env/attack_path_env.py', 'src/rladpath/env/security_aware_env.py',
    'src/rladpath/experiment_v2/env_v3.py', 'src/rladpath/experiment_v2/v22.py', 'src/rladpath/env/goal_filter.py',
    'src/rladpath/domain/state.py', 'configs/r3_action_risk.yaml', 'configs/v2_2.yaml', 'datasets/ad_r3.jsonl',
    'outputs/review3/training/tuning_plan_v2.yaml', 'outputs/review3/training/reach_scan_s20261103_v2.json',
    'outputs/reward_reference_v1/tuning_r5_20261102T104745Z/r5_final_freeze.yaml',
    'outputs/reward_reference_v1/tuning_r5_20261102T104745Z/runs/C5/results.jsonl',
    'configs/reward_reference_v1_budget_v1_freeze.yaml', 'configs/ucb_pilot_v1.yaml', 'configs/episode_budget_pilot_v1.yaml',
    'configs/budget_v1_generalization_pilot_v1.yaml',
    'outputs/reward_reference_v1/pilot_base_h1_r4full_20261102T081956Z/pilot/results.jsonl']
ENTRIES = ['1119', '1026']
SEEDS = [1]
MANIFEST_SEED = 20261104
TOL = 1e-9


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def r3_plan():
    return yaml.safe_load(R3_PLAN.read_text(encoding='utf-8'))


def full_entry(tail):
    entries = r3_plan()['split']['tuning_entries']  # the 15 development entries only
    match = [e for e in entries if e.endswith(tail)]
    if len(match) != 1:
        raise SystemExit(f'refused: {tail} is not exactly one development entry')
    return match[0]


def c5_hp():
    c = yaml.safe_load(C5_FREEZE.read_text(encoding='utf-8'))['configs_to_evaluate']['C5']
    keys = ('alpha', 'alpha_schedule', 'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay', 'reverse_episode_replay',
            'reverse_replay_passes', 'exploration')
    return {k: c[k] for k in keys}, c['episodes']


def build_slice():
    from r3_tuning import build
    from rladpath.evaluation import choke_point_ground_truth as gt
    r3 = r3_plan()
    graph, actions = build(r3)
    sliced = gt.dependency_slice(graph, actions, r3['target'], r3['goal_mode'])
    return r3, graph, sliced


def manifest_path(seed=MANIFEST_SEED):
    return OUT / f'manifest_rigaki_goel_v1_seed{seed}.json'


# ---- step 1: lock ---------------------------------------------------------------------------------------------------------
def lock():
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    with membership_index.fast_membership():
        r3, _, sliced = build_slice()
    scope = {'dataset_sha256': r3['dataset']['sha256'], 'target': r3['target'], 'goal_mode': r3['goal_mode'],
             'slice': 'choke_point_ground_truth.dependency_slice(target) - shared by every development entry of this target'}
    built = gt2.build_manifest(sliced, MANIFEST_SEED, scope=scope)
    OUT.mkdir(parents=True, exist_ok=True)
    path = manifest_path()
    if path.exists() and path.read_bytes() != built['bytes']:
        raise SystemExit('refused: a different manifest already exists for this seed')
    path.write_bytes(built['bytes'])
    hp, episodes = c5_hp()
    plan = {
        'plan_version': 'reward-grounded-v2-smoke-v1',
        'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'purpose': 'Smoke of reward_profile_rigaki_goel_v1 on a hand-computed fixture and on development entries 1119 and 1026 '
                   '(Q seed 1, C5 episodes, no tuning). Stop after the smoke whatever the outcome.',
        'config': {'path': 'configs/reward_profile_rigaki_goel_v1.yaml', 'sha256': sha_file('configs/reward_profile_rigaki_goel_v1.yaml')},
        'new_files': {p: sha_file(p) for p in NEW_FILES},
        'locked_dependencies': {p: sha_file(p) for p in LOCKED},
        'append_target': {'path': APPEND_TARGET, 'sha256_at_lock': sha_file(APPEND_TARGET),
                          'note': 'expected to change (report appended after the smoke); not a locked file'},
        'manifest': {'path': str(path.relative_to(ROOT)).replace('\\', '/'), 'sha256': built['sha256'], 'seed': MANIFEST_SEED,
                     'edge_count': built['manifest']['edge_count'], 'scope': scope},
        'entries': ENTRIES, 'seeds': SEEDS, 'report_entries_used': False, 'report_seeds_101_105_used': False,
        'horizon': 'H = d* + 1 (d* = shortest_depth of the registered reach scan)',
        'q_learning': {'trainer': 'grounded_q_trainer_v2 -> q_trainer_counted (counted-v1, c5_shared, unchanged)',
                       'hyper_parameters': hp, 'episodes': episodes,
                       'source': {'path': str(C5_FREEZE.relative_to(ROOT)).replace('\\', '/'),
                                  'sha256': hashlib.sha256(C5_FREEZE.read_bytes()).hexdigest(), 'config': 'C5'},
                       'variants': {
                           'q_filtered': 'MAIN for C5 parity: legal actions pass the goal-reachability filter (FastGoalFilter), '
                                         'as C5 FastTrainEnv. Structural reachability within remaining steps; no DP, no '
                                         'Dijkstra path, no probability. Flagged for owner review (may count as distance info).',
                           'q_unfiltered': 'strict-information variant: every legal action offered. Reported separately.'},
                       'evaluation': 'pilot_v22.q_chooser (greedy Q, smallest-id ties, smallest legal id when unknown), '
                                     'exact evaluator on the unfiltered GroundedEnv'},
        'dp': {'kind': 'full model, exact expectation, no voluntary stop while a legal action exists',
               'deadline_seconds': 2700, 'max_states': 3_000_000, 'on_deadline': 'inconclusive (solver_timeout), not an MDP outcome'},
        'dijkstra': {'weight': '-ln ps(e)', 'replan': False,
                     'main': "static path, on_break='stop': a failed path edge is masked, the path aborts (no further action)",
                     'secondary': "on_break='fallback': smallest legal id after a break; reported separately"},
        'greedy': 'static_baselines.greedy_chooser unchanged: highest ps among the goal-reachability filter offer, smallest-id ties',
        'worker_timeout_seconds': 5400,
        'invariants': [
            'fixture: DP, exact evaluator, Dijkstra stop/fallback, greedy, smallest-id equal the hand calculation within 1e-9',
            'every policy env manifest sha256 == plan manifest sha256',
            'every evaluated policy: |return - (100 P(goal) - 50 P(detected) - E[actions])| <= 1e-9',
            'evaluated DP policy return == DP value within 1e-9',
            'Q_filtered, Q_unfiltered, greedy, dijkstra_fallback returns <= DP value + 1e-9 (non-stopping policies)',
            "dijkstra_stop may stop voluntarily: return > DP is reported, not a violation",
            'training: episodes_completed == episodes; environment_steps == action_trials_total == state_visits_total == '
            'sum(sampled_outcomes); replay_q_updates == environment_steps; total_q_updates == online + replay',
            'every locked dependency has the same sha256 before and after the smoke'],
        'decision': {
            'SMOKE_PASS': 'fixture passes, both entries complete (no DP timeout), every invariant holds, integrity unchanged',
            'SMOKE_INCONCLUSIVE': 'a DP / evaluation / worker hit its deadline, or a run is missing; no conclusion',
            'SMOKE_FAIL': 'any invariant or integrity violation, or a fixture mismatch'},
        'stop_rule': 'Stop after the smoke whatever the outcome. No 15x5, no 41 report entries, no tuning, no freeze without '
                     'the owner approving a new plan.',
    }
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('manifest', built['sha256'], built['manifest']['edge_count'], 'edges ->', path)
    print('plan', hashlib.sha256(PLAN.read_bytes()).hexdigest(), '->', PLAN)


def load_plan():
    if not PLAN.exists():
        raise SystemExit('refused: no plan; run `lock` first')
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    bad = {p: s for p, s in {**plan['new_files'], **plan['locked_dependencies'], plan['config']['path']: plan['config']['sha256']}.items()
           if sha_file(p) != s}
    if bad:
        raise SystemExit(f'refused: files differ from the plan: {sorted(bad)}')
    if hashlib.sha256((ROOT / plan['manifest']['path']).read_bytes()).hexdigest() != plan['manifest']['sha256']:
        raise SystemExit('refused: manifest differs from the plan')
    return plan, hashlib.sha256(PLAN.read_bytes()).hexdigest()


def peak_mib():
    from r3_build_graph import peak_memory_mib
    return peak_memory_mib()


# ---- step 3: fixture ------------------------------------------------------------------------------------------------------
def fixture_smoke():
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import grounded_fixture_v2 as fx
    from rladpath.experiment_v2 import grounded_static_baselines as gsb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_q_trainer_v2 as gq
    env = fx.make_env()
    dp = ev.solve(env)
    path = gsb.plan_max_success_path(env)
    hp, _ = c5_hp()
    q, _ = gq.train(env, 1, hp, 2000)
    got = {'dp': dp['value'], 'dp_best_start': dp['choose'](env.initial_state()),
           'dp_eval': ev.evaluate(env, dp['choose']), 'dijkstra_path': path,
           'dijkstra_stop': ev.static_path_evaluate(env, path, 'stop')['return'],
           'dijkstra_fallback': ev.static_path_evaluate(env, path, 'fallback')['return'],
           'greedy': ev.evaluate(env, gsb.greedy_chooser(env))['return'],
           'smallest_id': ev.evaluate(env, ev.smallest_id_chooser(env))['return'],
           'q_seed1_2000_episodes': ev.evaluate(env, q_chooser(env, q))['return']}
    e = fx.EXPECTED
    checks = {
        'dp': abs(got['dp'] - e['dp']) <= TOL, 'dp_best_start': got['dp_best_start'] == e['dp_best_start'],
        'dp_p_goal': abs(got['dp_eval']['p_goal'] - e['dp_p_goal']) <= TOL,
        'dp_p_detected': abs(got['dp_eval']['p_detected'] - e['dp_p_detected']) <= TOL,
        'dp_expected_actions': abs(got['dp_eval']['expected_actions'] - e['dp_expected_actions']) <= TOL,
        'dp_eval_equals_dp': abs(got['dp_eval']['return'] - got['dp']) <= TOL,
        'identity': got['dp_eval']['identity_error'] <= TOL, 'dijkstra_path': got['dijkstra_path'] == e['dijkstra_path'],
        'dijkstra_stop': abs(got['dijkstra_stop'] - e['dijkstra_stop']) <= TOL,
        'dijkstra_fallback': abs(got['dijkstra_fallback'] - e['dijkstra_fallback']) <= TOL,
        'greedy': abs(got['greedy'] - e['greedy']) <= TOL, 'smallest_id': abs(got['smallest_id'] - e['smallest_id']) <= TOL,
        'q_not_above_dp': got['q_seed1_2000_episodes'] <= got['dp'] + TOL}
    return {'expected': e, 'got': got, 'checks': checks, 'pass': all(checks.values())}


# ---- step 4: one entry ----------------------------------------------------------------------------------------------------
def evaluated(ev, env, choose_or_path, deadline, kind='policy', on_break=None):
    t = time.perf_counter()
    if kind == 'policy':
        result = ev.evaluate(env, choose_or_path, deadline=deadline, expected_manifest_sha256=env.manifest_sha256)
    else:
        result = ev.static_path_evaluate(env, choose_or_path, on_break, deadline=deadline,
                                         expected_manifest_sha256=env.manifest_sha256)
    result['eval_seconds'] = time.perf_counter() - t
    return result


def entry_worker(tail, scratch):
    from r3_tuning import horizon_of
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.env import reward_grounded_v2 as rw
    from rladpath.experiment_v2 import grounded_static_baselines as gsb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_q_trainer_v2 as gq
    sys.setrecursionlimit(10_000)
    plan, plan_sha = load_plan()
    if tail not in plan['entries']:
        raise SystemExit('refused: entry outside the plan')
    seeds = plan['seeds']
    if any(s in range(101, 106) for s in seeds):
        raise SystemExit('refused: report seeds 101-105')
    entry = full_entry(tail)
    hp, episodes = c5_hp()
    if hp != plan['q_learning']['hyper_parameters'] or episodes != plan['q_learning']['episodes']:
        raise SystemExit('refused: live C5 config differs from the plan')
    manifest_sha = plan['manifest']['sha256']
    row = {'kind': 'entry', 'entry': tail, 'plan_sha256': plan_sha, 'manifest_sha256': manifest_sha, 'stages': {}}
    started = time.perf_counter()
    with membership_index.fast_membership():
        t = time.perf_counter()
        r3, graph, sliced = build_slice()
        manifest = gt2.load_manifest((ROOT / plan['manifest']['path']).read_bytes(), manifest_sha)
        d_star = horizon_of(r3, entry)
        env = gt2.GroundedEnv(graph, sliced, entry, r3['target'], d_star + 1, manifest, r3['goal_mode'])
        row.update(d_star=d_star, horizon=d_star + 1, sliced_actions=len(sliced),
                   start_legal_actions=len(env.legal_actions(env.initial_state())), env_seconds=time.perf_counter() - t)
        if env.manifest_sha256 != manifest_sha:
            raise SystemExit('refused: env manifest differs')
        eval_deadline = lambda: time.perf_counter() + 900  # noqa: E731

        # Q first: trained before any DP / Dijkstra / greedy computation exists in this process
        for variant, filtered in (('q_filtered', True), ('q_unfiltered', False)):
            for seed in seeds:
                t = time.perf_counter()
                q, tel = gq.train(env, seed, hp, episodes, filtered=filtered, expected_manifest_sha256=manifest_sha)
                train_seconds = time.perf_counter() - t
                data = pickle.dumps(q, protocol=4)
                result = evaluated(ev, env, q_chooser(env, q), eval_deadline())
                row['stages'][f'{variant}_s{seed}'] = {
                    **result, 'train_seconds': train_seconds, 'q_sha256': hashlib.sha256(data).hexdigest(),
                    'q_bytes': len(data), 'q_states': len(q), 'telemetry': tel}
                del q, data
        row['peak_mib_after_q'] = peak_mib()

        t = time.perf_counter()
        path = gsb.plan_max_success_path(env, deadline=time.perf_counter() + 900, expected_manifest_sha256=manifest_sha)
        plan_seconds = time.perf_counter() - t
        for name, on_break in (('dijkstra_stop', 'stop'), ('dijkstra_fallback', 'fallback')):
            row['stages'][name] = {**evaluated(ev, env, path, eval_deadline(), kind='path', on_break=on_break),
                                   'plan_seconds': plan_seconds, 'path': path,
                                   'path_ps': [env.get_action_params(a).success_probability for a in (path or [])]}
        row['stages']['greedy'] = evaluated(ev, env, gsb.greedy_chooser(env, manifest_sha), eval_deadline())

        t = time.perf_counter()
        stats = {}
        try:
            dp = ev.solve(env, deadline=time.perf_counter() + plan['dp']['deadline_seconds'], max_states=plan['dp']['max_states'],
                          stats=stats, expected_manifest_sha256=manifest_sha)
            solve_seconds = time.perf_counter() - t
            dp_eval = evaluated(ev, env, dp['choose'], eval_deadline())
            row['stages']['dp'] = {'status': 'complete', 'value': dp['value'], 'solve_seconds': solve_seconds, 'stats': stats,
                                   'start_action': dp['choose'](env.initial_state()), 'policy_eval': dp_eval}
            del dp
        except (ev.Timeout, ev.TooManyStates) as error:
            row['stages']['dp'] = {**rw.solver_timeout('dp', time.perf_counter() - t), 'error': type(error).__name__,
                                   'detail': str(error), 'stats': stats}
    row['peak_mib'] = peak_mib()
    row['wall_seconds'] = time.perf_counter() - started
    row['invariants'] = entry_invariants(row, episodes)
    folder = Path(scratch) / 'rows'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'entry_{tail}.json').write_text(json.dumps(row, default=str), encoding='utf-8')
    print(json.dumps({k: row[k] for k in ('entry', 'wall_seconds', 'peak_mib')}))


def entry_invariants(row, episodes):
    stages, out = row['stages'], {}
    for name, s in stages.items():
        if 'identity_error' in s:
            out[f'{name}_identity'] = s['identity_error'] <= TOL
        if 'telemetry' in s:
            tel = s['telemetry']
            out[f'{name}_telemetry'] = (tel['episodes_completed'] == episodes
                                        and tel['environment_steps'] == tel['action_trials_total'] == tel['state_visits_total']
                                        == sum(tel['sampled_outcomes'].values())
                                        and tel['replay_q_updates'] == tel['environment_steps']
                                        and tel['total_q_updates'] == tel['online_q_updates'] + tel['replay_q_updates']
                                        and tel['manifest_sha256'] == row['manifest_sha256'])
    dp = stages.get('dp', {})
    if dp.get('status') == 'complete':
        out['dp_policy_eval_equals_dp'] = abs(dp['policy_eval']['return'] - dp['value']) <= TOL
        out['dp_policy_eval_identity'] = dp['policy_eval']['identity_error'] <= TOL
        for name in [n for n in stages if n.startswith('q_')] + ['greedy', 'dijkstra_fallback']:
            out[f'{name}_not_above_dp'] = stages[name]['return'] <= dp['value'] + TOL
    return out


# ---- orchestration --------------------------------------------------------------------------------------------------------
def integrity(plan):
    return {p: sha_file(p) for p in plan['locked_dependencies']}


def run(scratch):
    plan, plan_sha = load_plan()
    before = integrity(plan)
    started = time.perf_counter()
    fixture = fixture_smoke()
    rows, workers = {}, {}
    for tail in plan['entries']:
        t = time.perf_counter()
        cmd = [sys.executable, str(Path(__file__)), 'entry', tail, str(scratch)]
        try:
            proc = subprocess.run(cmd, cwd=str(ROOT), timeout=plan['worker_timeout_seconds'], capture_output=True, text=True)
            workers[tail] = {'returncode': proc.returncode, 'seconds': time.perf_counter() - t,
                             'stderr_tail': proc.stderr[-1500:] if proc.returncode else ''}
        except subprocess.TimeoutExpired:
            workers[tail] = {'returncode': None, 'seconds': time.perf_counter() - t, 'killed': True}
        path = Path(scratch) / 'rows' / f'entry_{tail}.json'
        rows[tail] = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
    after = integrity(plan)
    integrity_ok = before == after and all(before[p] == s for p, s in plan['locked_dependencies'].items())
    complete = all(r is not None and r['stages'].get('dp', {}).get('status') == 'complete' for r in rows.values())
    invariants_ok = all(r is not None and all(r['invariants'].values()) for r in rows.values())
    if not fixture['pass'] or not integrity_ok or (complete and not invariants_ok):
        decision = 'SMOKE_FAIL'
    elif not complete:
        decision = 'SMOKE_INCONCLUSIVE'
    else:
        decision = 'SMOKE_PASS'
    result = {'plan_sha256': plan_sha, 'manifest_sha256': plan['manifest']['sha256'], 'decision': decision,
              'fixture': fixture, 'entries': rows, 'workers': workers, 'integrity_ok': integrity_ok,
              'wall_seconds': time.perf_counter() - started}
    (OUT / 'smoke_results.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    (OUT / 'integrity_report.json').write_text(json.dumps(
        {'plan_sha256': plan_sha, 'before': before, 'after': after, 'unchanged': integrity_ok,
         'append_target': {'path': APPEND_TARGET, 'sha256_at_lock': plan['append_target']['sha256_at_lock'],
                           'sha256_now': sha_file(APPEND_TARGET)}}, indent=1), encoding='utf-8')
    print(decision)


if __name__ == '__main__':
    command = sys.argv[1]
    if command == 'lock':
        lock()
    elif command == 'fixture':
        load_plan()
        print(json.dumps(fixture_smoke(), indent=1, default=str))
    elif command == 'entry':
        entry_worker(sys.argv[2], sys.argv[3])
    elif command == 'run':
        run(Path(sys.argv[2]))
    else:
        raise SystemExit(f'unknown command {command}')
