"""Pilot v1 of reward_profile_rigaki_goel_v1: q_goal_aware_filtered on 15 development tasks x 3 manifests x 5 seeds.

    python scripts/reward_grounded_v2_pilot.py manifests            # create manifests 20261105/06, re-derive 20261104 bit for bit
    python scripts/reward_grounded_v2_pilot.py dry-run              # check tasks / manifests / identities, count jobs, estimate
    python scripts/reward_grounded_v2_pilot.py lock                 # write plan_pilot_v1.yaml (hashes; no result exists yet)
    python scripts/reward_grounded_v2_pilot.py job <phase> <manifest_seed> <tail> <scratch>   # one worker
    python scripts/reward_grounded_v2_pilot.py run <scratch> [--jobs 4]                      # phases q -> ablation -> base
    python scripts/reward_grounded_v2_pilot.py finalize <scratch>   # merge, invariants, aggregate, decision, integrity

Phases (in this order): q = q_goal_aware_filtered, seeds 1-5 (45 jobs); ablation = q_unfiltered, manifest 20261104, seed 1
(15 jobs); base = DP / Dijkstra static-abort / static-fallback / Greedy, exact, once per (manifest, task) (45 jobs). Q jobs never
compute or read a baseline. Worker rows go to <scratch> (outside the project); only the files listed in the plan are written
under outputs/reward_reference_v2_grounded/. No Q-table is written (hashed in memory).
"""
from __future__ import annotations

import hashlib
import json
import pickle
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'src'))

OUT = ROOT / 'outputs/reward_reference_v2_grounded'
PILOT = OUT / 'pilot_v1'
PLAN = OUT / 'plan_pilot_v1.yaml'
SMOKE_PLAN = OUT / 'plan_smoke_v1.yaml'
SMOKE_PLAN_SHA = 'e0cd246f647f10ae77e3122f91c50d3d849dc91bd392b3c3370e86053a0be4d4'
SMOKE_MANIFEST_SHA = '6af57cb18037961e280e8c05106ab868fea5e9506432c0f54147d0fee45cae5a'
R3_PLAN = ROOT / 'outputs/review3/training/tuning_plan_v2.yaml'
C5_FREEZE = ROOT / 'outputs/reward_reference_v1/tuning_r5_20261102T104745Z/r5_final_freeze.yaml'
APPEND_TARGET = 'outputs/review3/R3_OVERNIGHT_RESULTS.md'
MANIFEST_SEEDS = [20261104, 20261105, 20261106]
TRAINING_SEEDS = [1, 2, 3, 4, 5]
ABLATION = {'manifest_seed': 20261104, 'seed': 1}
GROUPS = {1: ['1026', '1099', '1238'], 2: ['1039', '1097'], 3: ['1119'], 4: ['1145', '1173'], 5: ['1146', '1183', '1281'],
          6: ['1200'], 7: ['1210', '1279'], 8: ['1226']}
EXPECTED_EDGES = 4366
TOL = 1e-9
MODULES = ['src/rladpath/env/reward_grounded_v2.py', 'src/rladpath/env/grounded_transition_v2.py',
           'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/grounded_fixture_v2.py',
           'src/rladpath/experiment_v2/grounded_static_baselines.py', 'src/rladpath/training/grounded_q_trainer_v2.py',
           'src/rladpath/training/grounded_filter_probe_v2.py', 'src/rladpath/experiment_v2/grounded_pilot_summary_v2.py',
           'scripts/reward_grounded_v2_pilot.py', 'scripts/reward_grounded_v2_smoke.py',
           'configs/reward_profile_rigaki_goel_v1.yaml', 'configs/reward_profile_rigaki_goel_v1_pilot.yaml',
           'tests/test_reward_grounded_v2.py', 'tests/test_grounded_transition_v2.py',
           'tests/test_grounded_policy_fairness_v2.py', 'tests/test_grounded_pilot_v2.py']
PHASES = ('q', 'ablation', 'base')


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(rel):
    return sha_bytes((ROOT / rel).read_bytes())


def manifest_rel(seed):
    return f'outputs/reward_reference_v2_grounded/manifest_rigaki_goel_v1_seed{seed}.json'


def r3_plan():
    return yaml.safe_load(R3_PLAN.read_text(encoding='utf-8'))


def all_tails():
    return [t for ts in GROUPS.values() for t in ts]


def full_entry(tail):
    match = [e for e in r3_plan()['split']['tuning_entries'] if e.endswith(tail)]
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
    return r3, graph, gt.dependency_slice(graph, actions, r3['target'], r3['goal_mode'])


def peak_mib():
    from r3_build_graph import peak_memory_mib
    return peak_memory_mib()


def check_job(plan, phase, manifest_seed, tail, seeds):
    """Refusals that do not depend on any result."""
    if phase not in PHASES:
        raise SystemExit(f'refused: unknown phase {phase}')
    if manifest_seed not in plan['manifest_seeds']:
        raise SystemExit('refused: manifest seed outside the plan')
    if tail not in [t for ts in plan['groups'].values() for t in ts]:
        raise SystemExit('refused: entry outside the plan')
    if any(s in range(101, 106) for s in seeds):
        raise SystemExit('refused: report seeds 101-105')
    allowed = plan['training_seeds'] if phase == 'q' else [plan['ablation']['seed']] if phase == 'ablation' else []
    if any(s not in allowed for s in seeds):
        raise SystemExit('refused: seed outside the plan')
    if phase == 'ablation' and manifest_seed != plan['ablation']['manifest_seed']:
        raise SystemExit('refused: ablation runs only on its registered manifest')


# ---- manifests / dry-run / lock -------------------------------------------------------------------------------------------
def manifests():
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    with membership_index.fast_membership():
        r3, _, sliced = build_slice()
    smoke = json.loads((ROOT / manifest_rel(20261104)).read_bytes().decode('utf-8'))
    for seed in MANIFEST_SEEDS:
        built = gt2.build_manifest(sliced, seed, scope=smoke['scope'])
        path = ROOT / manifest_rel(seed)
        if path.exists():
            if path.read_bytes() != built['bytes']:
                raise SystemExit(f'refused: {path.name} exists with different content')
            print(seed, 'exists, re-derived bit for bit', built['sha256'])
        else:
            path.write_bytes(built['bytes'])
            print(seed, 'written', built['sha256'], built['manifest']['edge_count'])
    if sha_file(manifest_rel(20261104)) != SMOKE_MANIFEST_SHA:
        raise SystemExit('refused: smoke manifest changed')


def dry_run():
    from r3_tuning import horizon_of
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    if sha_file(str(SMOKE_PLAN.relative_to(ROOT))) != SMOKE_PLAN_SHA:
        raise SystemExit('refused: smoke plan changed')
    smoke = yaml.safe_load(SMOKE_PLAN.read_text(encoding='utf-8'))
    old_changed = [p for p, s in smoke['locked_dependencies'].items() if sha_file(p) != s]
    with membership_index.fast_membership():
        r3, graph, sliced = build_slice()
        tasks = {}
        for tail in all_tails():
            entry = full_entry(tail)
            tasks[tail] = {'d_star': horizon_of(r3, entry), 'horizon': horizon_of(r3, entry) + 1, 'slice_actions': len(sliced)}
        checks = {}
        for seed in MANIFEST_SEEDS:
            data = (ROOT / manifest_rel(seed)).read_bytes()
            m = gt2.load_manifest(data)
            edges = m['manifest']['edges']
            ok = (m['manifest']['edge_count'] == EXPECTED_EDGES and set(edges) == set(sliced)
                  and all(edges[a]['edge_key'] == gt2.edge_key(a, sliced[a]) for a in sliced))
            for tail in all_tails():  # every task builds its env against this manifest (identity check inside)
                gt2.GroundedEnv(graph, sliced, full_entry(tail), r3['target'], tasks[tail]['horizon'], m, r3['goal_mode'])
            checks[seed] = {'sha256': m['sha256'], 'edge_count': m['manifest']['edge_count'], 'identities_match_slice': ok}
    jobs = {'q': len(MANIFEST_SEEDS) * len(all_tails()), 'ablation': len(all_tails()), 'base': len(MANIFEST_SEEDS) * len(all_tails())}
    runs = {'q_goal_aware_filtered': jobs['q'] * len(TRAINING_SEEDS), 'q_unfiltered': jobs['ablation'],
            'exact_baseline_sets': jobs['base']}
    # estimate from the smoke measurements (outputs/reward_reference_v2_grounded/smoke_results.json, entries 1119 / 1026)
    estimate_seconds = {'q_job': 8 + 5 * 40 + 5 * 2, 'ablation_job': 8 + 15, 'base_job': 8 + 20 + 3 * 6 + 3 * 3 + 5}
    serial = (jobs['q'] * estimate_seconds['q_job'] + jobs['ablation'] * estimate_seconds['ablation_job']
              + jobs['base'] * estimate_seconds['base_job'])
    out = {'old_files_changed': old_changed, 'smoke_plan_sha256': SMOKE_PLAN_SHA, 'tasks': tasks, 'manifests': checks,
           'jobs': jobs, 'runs': runs, 'estimate': {
               'per_job_seconds_upper': estimate_seconds, 'serial_hours': round(serial / 3600, 2), 'parallel_workers': 4,
               'wall_hours_with_4_workers_and_1.5x_contention': round(serial / 4 * 1.5 / 3600, 2),
               'ram_per_worker_mib_upper': 900, 'ram_total_gib_upper': round(4 * 900 / 1024, 2),
               'disk_mib_upper': 10, 'basis': 'smoke: Q_filtered train 18-38 s, DP <= 20 s, peak 677 MiB per worker'}}
    print(json.dumps(out, indent=1))
    return out


def lock():
    dry = dry_run()
    if dry['old_files_changed'] or not all(c['identities_match_slice'] for c in dry['manifests'].values()):
        raise SystemExit('refused: dry-run failed')
    hp, episodes = c5_hp()
    plan = {
        'plan_version': 'reward-grounded-v2-pilot-v1',
        'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'method': {'official_name': 'Goal-aware filtered Q-learning', 'data_name': 'q_goal_aware_filtered',
                   'description': 'Tabular Q-learning combined with goal-aware finite-horizon reachability pruning.',
                   'not_called': 'pure Q-learning'},
        'config': {'path': 'configs/reward_profile_rigaki_goel_v1_pilot.yaml',
                   'sha256': sha_file('configs/reward_profile_rigaki_goel_v1_pilot.yaml')},
        'files': {p: sha_file(p) for p in MODULES},
        'old_dependencies': {'source': 'plan_smoke_v1.yaml locked_dependencies (not re-recorded here)',
                             'smoke_plan_sha256': SMOKE_PLAN_SHA, 'count': 32},
        'smoke_manifest_sha256': SMOKE_MANIFEST_SHA,
        'append_target': {'path': APPEND_TARGET, 'sha256_at_lock': sha_file(APPEND_TARGET)},
        'manifest_seeds': MANIFEST_SEEDS,
        'manifests': {s: {'path': manifest_rel(s), 'sha256': dry['manifests'][s]['sha256'], 'edge_count': EXPECTED_EDGES}
                      for s in MANIFEST_SEEDS},
        'probability_generation': 'grounded_transition_v2.build_manifest (sha256-uniform53-v1), pf, pd ~ U(0, 0.2), ps = 1-pf-pd',
        'groups': GROUPS, 'entries': all_tails(), 'tasks': dry['tasks'],
        'training_seeds': TRAINING_SEEDS, 'ablation': {'variant': 'q_unfiltered', **ABLATION},
        'q_learning': {'hyper_parameters': hp, 'episodes': episodes,
                       'source': {'path': str(C5_FREEZE.relative_to(ROOT)).replace('\\', '/'), 'sha256': sha_bytes(C5_FREEZE.read_bytes())},
                       'no_tuning': True, 'no_per_task_episodes': True, 'no_run_excluded': True},
        'baselines': {'primary': 'dijkstra_stop (static max-success path, -ln ps, aborts when a path edge failed, no re-plan)',
                      'additional': ['dijkstra_fallback (smallest legal id after a break)', 'greedy (registered definition)'],
                      'oracle': 'dp (exact upper bound, not an opponent)'},
        'dp': {'deadline_seconds': 2700, 'max_states': 3_000_000},
        'worker_timeout_seconds': 3600, 'parallel_workers': 4,
        'aggregation': ['mean over the 5 training seeds of a (manifest, task)', 'mean over the equivalent tasks of a group, per manifest',
                        'mean over the 3 manifests, per group', 'overall = unweighted mean of the 8 groups'],
        'decision': {'primary_metric': 'expected return', 'primary_comparison': 'q_goal_aware_filtered - dijkstra_stop',
                     'tolerance': TOL, 'min_group_wins': 5, 'planned_primary_runs': 225,
                     'win_rule': 'overall difference > tol AND Q wins (> tol) >= 5/8 groups AND no invariant violation AND 225/225 valid',
                     'outcomes': ['Q_WINS_OVERALL_RETURN', 'NO_OVERALL_RETURN_WIN', 'INCONCLUSIVE', 'STOPPED_INVARIANT_VIOLATION'],
                     'secondary_metrics': {
                         'p_goal': 'higher is better', 'p_detected': 'lower is better',
                         'expected_actions': 'lower is better, only if return is not lower',
                         'inference_latency': 'cold first-action wall seconds: Q = unpickle Q-table + first decision; '
                                              'Dijkstra = plan the static path + first action; Greedy = fresh filter + first decision; '
                                              'lower is better (same process, env/graph caches warm for every policy)',
                         'peak_serving_ram': 'tracemalloc peak bytes of the same cold first-action computation; graph/env excluded; lower is better',
                         'training_time': 'Q train wall seconds (reported; Dijkstra/Greedy have no training)',
                         'tasks_and_groups_won_vs_greedy': 'count of tasks (15) / groups (8) with Q return - greedy > tol',
                         'tasks_and_groups_won_vs_dijkstra_fallback': 'count of tasks / groups with Q return - fallback > tol'},
                     'secondary_sentence': 'Q thắng ở metric X nhưng không thắng expected return.'},
        'filter_report': ['decision states the filter was called on (calls, distinct states)', 'legal actions before / after',
                          'removed fraction', 'P(training episode meets a state where exactly one action is offered)',
                          'filter wall seconds in training', 'filter wall seconds in inference (0: not called at inference)'],
        'invariants': ['Q <= DP + 1e-9 (every Q run, filtered and ablation)', 'Dijkstra stop, Dijkstra fallback, Greedy <= DP + 1e-9',
                       'every policy env has the plan manifest sha256', 'same reward / horizon / no-retry / terminal semantics (one GroundedEnv class)',
                       'return identity |return - (100 P(goal) - 50 P(detected) - E[actions])| <= 1e-9',
                       'evaluated DP policy == DP value within 1e-9',
                       'training telemetry: episodes_completed == 50000; environment_steps == action_trials_total == state_visits_total == '
                       'sum(sampled_outcomes); replay_q_updates == environment_steps'],
        'on_violation': 'stop everything (no new job, running jobs terminated), keep the failing artifacts, no fix, no resume',
        'on_failure_or_timeout': 'recorded as failed / inconclusive, never excluded, no replacement seed',
        'stop_rule': 'Stop after the pilot whatever the outcome. No 41 report entries, no tuning, no reward/transition/filter change, '
                     'no follow-up plan without the owner.',
        'dry_run': {k: dry[k] for k in ('jobs', 'runs', 'estimate')},
        'outputs': ['3 manifests', 'pilot_v1/runs.jsonl', 'pilot_v1/baselines.jsonl', 'pilot_v1/aggregate.json',
                    'pilot_v1/integrity_report.json', 'plan_pilot_v1.yaml', 'HANDOFF_pilot_v1.md', APPEND_TARGET + ' (append)'],
    }
    PLAN.write_text(yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130), encoding='utf-8')
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))))


def load_plan():
    if not PLAN.exists():
        raise SystemExit('refused: no pilot plan')
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    if sha_file(str(SMOKE_PLAN.relative_to(ROOT))) != SMOKE_PLAN_SHA:
        raise SystemExit('refused: smoke plan changed')
    if sha_file(manifest_rel(20261104)) != SMOKE_MANIFEST_SHA:
        raise SystemExit('refused: smoke manifest changed')
    bad = [p for p, s in {**plan['files'], plan['config']['path']: plan['config']['sha256']}.items() if sha_file(p) != s]
    bad += [m['path'] for m in plan['manifests'].values() if sha_file(m['path']) != m['sha256']]
    smoke = yaml.safe_load(SMOKE_PLAN.read_text(encoding='utf-8'))
    bad += [p for p, s in smoke['locked_dependencies'].items() if sha_file(p) != s]
    if bad:
        raise SystemExit(f'refused: files differ from the plans: {bad}')
    return plan, sha_file(str(PLAN.relative_to(ROOT)))


# ---- workers --------------------------------------------------------------------------------------------------------------
def make_env(plan, manifest_seed, tail):
    from r3_tuning import horizon_of
    from rladpath.env import grounded_transition_v2 as gt2
    r3, graph, sliced = build_slice()
    expected = plan['manifests'][manifest_seed]['sha256']
    manifest = gt2.load_manifest((ROOT / plan['manifests'][manifest_seed]['path']).read_bytes(), expected)
    entry = full_entry(tail)
    d_star = horizon_of(r3, entry)
    if d_star + 1 != plan['tasks'][tail]['horizon']:
        raise SystemExit('refused: horizon differs from the plan')
    env = gt2.GroundedEnv(graph, sliced, entry, r3['target'], d_star + 1, manifest, r3['goal_mode'])
    if env.manifest_sha256 != expected:
        raise SystemExit('refused: env manifest differs')
    return env, expected


def timed_chooser(choose, sink):
    def wrapped(state):
        t = time.perf_counter()
        action = choose(state)
        sink.append(time.perf_counter() - t)
        return action
    return wrapped


def q_run(env, sha, plan, phase, manifest_seed, tail, seed):
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_filter_probe_v2 as probe
    from rladpath.training import grounded_q_trainer_v2 as gq
    hp, episodes = plan['q_learning']['hyper_parameters'], plan['q_learning']['episodes']
    filtered = phase == 'q'
    row = {'kind': 'q', 'variant': 'q_goal_aware_filtered' if filtered else 'q_unfiltered', 'manifest_seed': manifest_seed,
           'entry': tail, 'seed': seed, 'manifest_sha256': sha, 'status': 'started'}
    with probe.instrumented() as views:
        t = time.perf_counter()
        q, tel = gq.train(env, seed, hp, episodes, filtered=filtered, expected_manifest_sha256=sha)
        row['train_seconds'] = time.perf_counter() - t
    row['filter'] = {**views[-1].finish(), 'filter_used_at_inference': False, 'inference_filter_seconds': 0.0}
    data = pickle.dumps(q, protocol=4)
    del q
    warm = []
    t = time.perf_counter()
    q_eval = pickle.loads(data)
    first = q_chooser(env, q_eval)(env.initial_state())
    row['cold_latency_seconds'] = time.perf_counter() - t
    result = ev.evaluate(env, timed_chooser(q_chooser(env, q_eval), warm), deadline=time.perf_counter() + 900,
                         expected_manifest_sha256=sha)
    del q_eval
    tracemalloc.start()
    q_ram = pickle.loads(data)
    q_chooser(env, q_ram)(env.initial_state())
    row['serving_peak_bytes'] = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    del q_ram
    row.update(result)
    row.update(first_action=first, warm_decision_seconds_mean=sum(warm) / len(warm) if warm else 0.0, decisions_evaluated=len(warm),
               q_sha256=sha_bytes(data), q_bytes=len(data), q_states=tel['q_table_states'],
               telemetry={k: tel[k] for k in ('environment_steps', 'episodes_completed', 'successful_episodes', 'episode_end_reasons',
                                              'sampled_outcomes', 'action_trials_total', 'state_visits_total', 'online_q_updates',
                                              'replay_q_updates', 'total_q_updates', 'distinct_states_visited', 'manifest_sha256')})
    tel_ok = (tel['episodes_completed'] == episodes
              and tel['environment_steps'] == tel['action_trials_total'] == tel['state_visits_total'] == sum(tel['sampled_outcomes'].values())
              and tel['replay_q_updates'] == tel['environment_steps']
              and tel['total_q_updates'] == tel['online_q_updates'] + tel['replay_q_updates'])
    row['invariants'] = {'identity': result['identity_error'] <= TOL, 'telemetry': tel_ok,
                         'manifest': tel['manifest_sha256'] == sha == env.manifest_sha256}
    row['status'] = 'complete'
    return row


def base_run(env, sha, plan, manifest_seed, tail):
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import reward_grounded_v2 as rw
    from rladpath.experiment_v2 import grounded_static_baselines as gsb
    row = {'kind': 'base', 'manifest_seed': manifest_seed, 'entry': tail, 'manifest_sha256': sha, 'status': 'started'}
    t = time.perf_counter()
    path = gsb.plan_max_success_path(env, deadline=time.perf_counter() + 900, expected_manifest_sha256=sha)
    plan_seconds = time.perf_counter() - t
    tracemalloc.start()
    gsb.plan_max_success_path(env, deadline=time.perf_counter() + 1800, expected_manifest_sha256=sha)
    plan_peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    for name, on_break in (('dijkstra_stop', 'stop'), ('dijkstra_fallback', 'fallback')):
        row[name] = {**ev.static_path_evaluate(env, path, on_break, deadline=time.perf_counter() + 900, expected_manifest_sha256=sha),
                     'path': path, 'path_ps': [env.get_action_params(a).success_probability for a in (path or [])],
                     'cold_latency_seconds': plan_seconds, 'serving_peak_bytes': plan_peak}
    t = time.perf_counter()
    gsb.greedy_chooser(env, sha)(env.initial_state())
    greedy_cold = time.perf_counter() - t
    tracemalloc.start()
    gsb.greedy_chooser(env, sha)(env.initial_state())
    greedy_peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    warm = []
    row['greedy'] = {**ev.evaluate(env, timed_chooser(gsb.greedy_chooser(env, sha), warm), deadline=time.perf_counter() + 900,
                                   expected_manifest_sha256=sha),
                     'cold_latency_seconds': greedy_cold, 'serving_peak_bytes': greedy_peak,
                     'warm_decision_seconds_mean': sum(warm) / len(warm) if warm else 0.0}
    t = time.perf_counter()
    stats = {}
    try:
        dp = ev.solve(env, deadline=time.perf_counter() + plan['dp']['deadline_seconds'], max_states=plan['dp']['max_states'],
                      stats=stats, expected_manifest_sha256=sha)
        solve_seconds = time.perf_counter() - t
        dp_eval = ev.evaluate(env, dp['choose'], deadline=time.perf_counter() + 900, expected_manifest_sha256=sha)
        row['dp'] = {**dp_eval, 'value': dp['value'], 'solve_seconds': solve_seconds, 'stats': stats,
                     'start_action': dp['choose'](env.initial_state()), 'status': 'complete'}
        del dp
        dpv = row['dp']['value']
        row['invariants'] = {
            'dp_policy_eval_equals_dp': abs(row['dp']['return'] - dpv) <= TOL,
            **{f'{n}_identity': row[n]['identity_error'] <= TOL for n in ('dp', 'dijkstra_stop', 'dijkstra_fallback', 'greedy')},
            **{f'{n}_not_above_dp': row[n]['return'] <= dpv + TOL for n in ('dijkstra_stop', 'dijkstra_fallback', 'greedy')},
            'manifest': env.manifest_sha256 == sha}
        row['status'] = 'complete'
    except (ev.Timeout, ev.TooManyStates) as error:
        row['dp'] = {**rw.solver_timeout('dp', time.perf_counter() - t), 'error': type(error).__name__, 'stats': stats}
        row['invariants'] = {f'{n}_identity': row[n]['identity_error'] <= TOL for n in ('dijkstra_stop', 'dijkstra_fallback', 'greedy')}
        row['status'] = 'inconclusive'
    return row


def job(phase, manifest_seed, tail, scratch):
    from rladpath.env import membership_index
    sys.setrecursionlimit(10_000)
    plan, plan_sha = load_plan()
    seeds = plan['training_seeds'] if phase == 'q' else [plan['ablation']['seed']] if phase == 'ablation' else []
    check_job(plan, phase, manifest_seed, tail, seeds)
    folder = Path(scratch) / 'rows'
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f'{phase}_{manifest_seed}_{tail}.jsonl'
    started = time.perf_counter()
    with membership_index.fast_membership():
        t = time.perf_counter()
        env, sha = make_env(plan, manifest_seed, tail)
        env_seconds = time.perf_counter() - t
        rows = []
        if phase in ('q', 'ablation'):
            for seed in seeds:
                row = q_run(env, sha, plan, phase, manifest_seed, tail, seed)
                row.update(plan_sha256=plan_sha, env_seconds=env_seconds, peak_mib=peak_mib())
                with open(out, 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps(row, default=str) + '\n')
                rows.append(row)
        else:
            row = base_run(env, sha, plan, manifest_seed, tail)
            row.update(plan_sha256=plan_sha, env_seconds=env_seconds, peak_mib=peak_mib(),
                       wall_seconds=time.perf_counter() - started)
            with open(out, 'a', encoding='utf-8') as handle:
                handle.write(json.dumps(row, default=str) + '\n')


def read_rows(scratch):
    rows = []
    for path in sorted((Path(scratch) / 'rows').glob('*.jsonl')):
        rows += [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    return rows


def violated(rows):
    return [r for r in rows if r.get('invariants') and not all(r['invariants'].values())]


def run(scratch, workers):
    plan, plan_sha = load_plan()
    smoke = yaml.safe_load(SMOKE_PLAN.read_text(encoding='utf-8'))
    before = {p: sha_file(p) for p in smoke['locked_dependencies']}
    log = {'plan_sha256': plan_sha, 'started': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'jobs': {}, 'stopped': None}
    queue = []
    for phase in PHASES:
        mseeds = [plan['ablation']['manifest_seed']] if phase == 'ablation' else plan['manifest_seeds']
        queue += [(phase, m, t) for m in mseeds for t in plan['entries']]
    running = {}
    started = time.perf_counter()
    errors = Path(scratch) / 'stderr'
    errors.mkdir(parents=True, exist_ok=True)
    while queue or running:
        # a phase starts only when the previous phase has finished (Q never runs next to a baseline of the same pilot)
        while queue and len(running) < workers and (not running or all(k[0] == queue[0][0] for k in running)):
            key = queue.pop(0)
            cmd = [sys.executable, str(Path(__file__)), 'job', key[0], str(key[1]), key[2], str(scratch)]
            err_path = errors / f'{key[0]}_{key[1]}_{key[2]}.txt'
            handle = open(err_path, 'w', encoding='utf-8')
            running[key] = (subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=handle), time.perf_counter(),
                            handle, err_path)
        time.sleep(2)
        for key, (proc, t0, handle, err_path) in list(running.items()):
            if proc.poll() is None and time.perf_counter() - t0 > plan['worker_timeout_seconds']:
                proc.kill()
                proc.wait()
                handle.close()
                log['jobs'][str(key)] = {'returncode': None, 'killed': True, 'seconds': time.perf_counter() - t0}
                del running[key]
            elif proc.poll() is not None:
                handle.close()
                err = err_path.read_text(encoding='utf-8', errors='replace')
                log['jobs'][str(key)] = {'returncode': proc.returncode, 'seconds': time.perf_counter() - t0,
                                         'stderr_tail': err[-1500:] if proc.returncode else ''}
                del running[key]
        bad = violated(read_rows(scratch))
        if bad:
            for proc, _, handle, _ in running.values():
                proc.kill()
                proc.wait()
                handle.close()
            log['stopped'] = {'reason': 'invariant violation', 'rows': [(r['kind'], r['manifest_seed'], r['entry'], r.get('seed')) for r in bad],
                              'not_started': [str(k) for k in queue]}
            queue, running = [], {}
    log['wall_seconds'] = time.perf_counter() - started
    log['integrity_before'] = before
    (Path(scratch) / 'run_log.json').write_text(json.dumps(log, indent=1), encoding='utf-8')
    print('run finished', round(log['wall_seconds']), 's; stopped:', log['stopped'])


def finalize(scratch):
    from rladpath.experiment_v2 import grounded_pilot_summary_v2 as summary
    plan, plan_sha = load_plan()
    smoke = yaml.safe_load(SMOKE_PLAN.read_text(encoding='utf-8'))
    log = json.loads((Path(scratch) / 'run_log.json').read_text(encoding='utf-8'))
    rows = read_rows(scratch)
    q_rows = [r for r in rows if r['kind'] == 'q']
    base_rows = [r for r in rows if r['kind'] == 'base']
    dp = {(r['manifest_seed'], r['entry']): r['dp'] for r in base_rows if r.get('status') == 'complete'}
    for r in q_rows:  # Q <= DP: only checkable once the exact DP of the same (manifest, task) exists
        value = dp.get((r['manifest_seed'], r['entry']))
        r['dp_value'] = value['value'] if value else None
        if value is None:
            r['status'] = 'inconclusive_no_dp' if r.get('status') == 'complete' else r.get('status')
        elif 'return' in r:
            r['invariants']['not_above_dp'] = r['return'] <= value['value'] + TOL
    expected_q = {('q_goal_aware_filtered', m, t, s) for m in plan['manifest_seeds'] for t in plan['entries'] for s in plan['training_seeds']}
    expected_q |= {('q_unfiltered', plan['ablation']['manifest_seed'], t, plan['ablation']['seed']) for t in plan['entries']}
    have = {(r['variant'], r['manifest_seed'], r['entry'], r['seed']) for r in q_rows}
    missing_q = sorted(expected_q - have)
    missing_base = sorted({(m, t) for m in plan['manifest_seeds'] for t in plan['entries']} - {(r['manifest_seed'], r['entry']) for r in base_rows})
    for variant, m, t, s in missing_q:
        q_rows.append({'kind': 'q', 'variant': variant, 'manifest_seed': m, 'entry': t, 'seed': s, 'status': 'failed_missing'})
    for m, t in missing_base:
        base_rows.append({'kind': 'base', 'manifest_seed': m, 'entry': t, 'status': 'failed_missing'})
    decision = summary.decide(q_rows, base_rows, plan)
    after = {p: sha_file(p) for p in smoke['locked_dependencies']}
    integrity = {'plan_sha256': plan_sha, 'smoke_plan_sha256_now': sha_file(str(SMOKE_PLAN.relative_to(ROOT))),
                 'smoke_manifest_sha256_now': sha_file(manifest_rel(20261104)),
                 'old_dependencies_unchanged': log['integrity_before'] == after and all(after[p] == s for p, s in smoke['locked_dependencies'].items()),
                 'pilot_files_unchanged': all(sha_file(p) == s for p, s in plan['files'].items()),
                 'manifests_unchanged': all(sha_file(m['path']) == m['sha256'] for m in plan['manifests'].values()),
                 'before': log['integrity_before'], 'after': after,
                 'append_target': {'path': APPEND_TARGET, 'sha256_at_lock': plan['append_target']['sha256_at_lock'],
                                   'sha256_now': sha_file(APPEND_TARGET)}}
    PILOT.mkdir(parents=True, exist_ok=True)
    (PILOT / 'runs.jsonl').write_text(''.join(json.dumps(r, default=str) + '\n' for r in q_rows), encoding='utf-8')
    (PILOT / 'baselines.jsonl').write_text(''.join(json.dumps(r, default=str) + '\n' for r in base_rows), encoding='utf-8')
    filt = {}
    for r in q_rows:
        if r.get('status') in ('complete', 'inconclusive_no_dp') and 'filter' in r:
            filt.setdefault(f"{r['variant']}:{r['manifest_seed']}:{r['entry']}", []).append(r['filter'])
    filter_summary = {k: {f: sum(x[f] for x in v) / len(v) for f in v[0] if isinstance(v[0][f], (int, float)) and not isinstance(v[0][f], bool)}
                      for k, v in filt.items()}
    ablation = [{k: r.get(k) for k in ('entry', 'status', 'return', 'p_goal', 'p_detected', 'expected_actions', 'dp_value')}
                | {'training_goal_episodes': r.get('telemetry', {}).get('successful_episodes')}
                for r in q_rows if r['variant'] == 'q_unfiltered']
    (PILOT / 'aggregate.json').write_text(json.dumps({'decision': decision, 'filter_by_task_manifest': filter_summary,
                                                      'ablation_q_unfiltered': ablation, 'run_log': {k: log[k] for k in ('jobs', 'stopped', 'wall_seconds')}},
                                                     indent=1, default=str), encoding='utf-8')
    (PILOT / 'integrity_report.json').write_text(json.dumps(integrity, indent=1), encoding='utf-8')
    print(decision['decision'], 'valid', decision['valid_primary_runs'], 'violations', decision['invariant_violations'])


if __name__ == '__main__':
    command = sys.argv[1]
    if command == 'manifests':
        manifests()
    elif command == 'dry-run':
        dry_run()
    elif command == 'lock':
        lock()
    elif command == 'job':
        job(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5])
    elif command == 'run':
        run(Path(sys.argv[2]), int(sys.argv[sys.argv.index('--jobs') + 1]) if '--jobs' in sys.argv else 4)
    elif command == 'finalize':
        finalize(Path(sys.argv[2]))
    else:
        raise SystemExit(f'unknown command {command}')
