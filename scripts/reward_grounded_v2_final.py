"""Final RL-ADPath pipeline (plan outputs/reward_reference_v2_grounded/final_evaluation_v1/plan.yaml). Resumable, atomic rows.

    python scripts/reward_grounded_v2_final.py phase0                 # integrity of every locked grounded-v2 artifact + freeze.yaml
    python scripts/reward_grounded_v2_final.py lock                   # master plan (all phases, rules, holdout design) before any result
    python scripts/reward_grounded_v2_final.py auto <scratch>         # phase 1 -> 2 -> (3) -> 4 -> report, resumes from <scratch>/rows
    python scripts/reward_grounded_v2_final.py job <kind> <args...>   # one worker (dsmoke | ddev | hold)

Training never reads a DP, a Dijkstra/Greedy result or a manifest probability. Exact DP / baselines are computed in the same worker
only after every training of that worker has finished. No Q-table, checkpoint or episode trace is written; rows go to <scratch>
(outside the project) and only the planned compact files are written under final_evaluation_v1/.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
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

import reward_grounded_v2_pilot as pilot  # noqa: E402

G = ROOT / 'outputs/reward_reference_v2_grounded'
OUT = G / 'final_evaluation_v1'
PLAN = OUT / 'plan.yaml'
FREEZE = OUT / 'freeze.yaml'
R3_PLAN = ROOT / 'outputs/review3/training/tuning_plan_v2.yaml'
TEL = G / 'telemetry_v1'
FILES = ['src/rladpath/training/q_trainer_dyna_v1.py', 'tests/test_q_trainer_dyna_v1.py', 'scripts/reward_grounded_v2_final.py',
         'src/rladpath/training/grounded_telemetry_v2.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py',
         'scripts/reward_grounded_v2_diagnosis.py', 'configs/grounded_v2_c5_freeze.yaml']
PRIOR_PLAN_MODULES = ['reward_grounded_v2_telemetry', 'reward_grounded_v2_td_repair', 'reward_grounded_v2_afterstate',
                      'reward_grounded_v2_choke', 'reward_grounded_v2_choke_adv']
SMOKE_CASES = [(m, t) for m in (20261104, 20261105, 20261106) for t in ('1026', '1119')]
DYNA = {'D5': 5, 'D20': 20, 'D50': 50}
HOLDOUT_MANIFESTS = [20261111, 20261112, 20261113]
HOLDOUT_SEEDS = [101, 102, 103, 104, 105]
DEV_SEEDS = [1, 2, 3, 4, 5]
CHECKPOINTS = (1000, 5000, 10000, 25000, 50000)
K = 3
TOL = 1e-9
WORKERS = 6


def sha_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(data, encoding='utf-8')
    os.replace(tmp, path)


def key_id(key):
    return hashlib.sha256(repr(key).encode('utf-8')).hexdigest()[:12]


# ---- phase 0 --------------------------------------------------------------------------------------------------------------
def phase0():
    import importlib
    checks, failures = {}, []
    try:
        _, pilot_sha = pilot.load_plan()
        checks['pilot_plan_and_32_old_dependencies'] = pilot_sha
    except SystemExit as error:
        failures.append(f'pilot: {error}')
    for name in PRIOR_PLAN_MODULES:
        try:
            mod = importlib.import_module(name)
            checks[name] = mod.load_plan()[-1]
        except SystemExit as error:
            failures.append(f'{name}: {error}')
    smoke_plan = yaml.safe_load((G / 'plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    old_bad = [p for p, s in smoke_plan['locked_dependencies'].items() if sha_file(p) != s]
    failures += [f'old locked file changed: {p}' for p in old_bad]
    status = 'FINAL_PIPELINE_INTEGRITY_FAIL' if failures else 'PHASE0_INTEGRITY_OK'
    OUT.mkdir(parents=True, exist_ok=True)
    freeze = {
        'status': status, 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'plan_shas_verified': checks, 'failures': failures,
        'control': {'rl_method': 'grounded-v2 C5 = Goal-aware filtered Q-learning (configs/grounded_v2_c5_freeze.yaml)',
                    'choke_ranking': 'occupancy ranking (choke_ranking_v1) - q_advantage_occupancy_v1 did not pass',
                    'reward': 'reward_profile_rigaki_goel_v1: -1 per action, +100 goal (net +99), -50 detected (net -51)',
                    'transition': 'per-edge pf, pd ~ U(0, 0.2) once per manifest; ps = 1 - pf - pd; failure non-terminal + masked; '
                                  'detection terminal', 'filter': 'goal-aware finite-horizon reachability filter (FastGoalFilter)',
                    'horizon': 'H = d* + 1'},
        'naming': {'C5': 'Goal-aware filtered Q-learning', 'Dyna-Q': 'Dyna-Q model-assisted RL (if selected)',
                   'dijkstra': 'probability-weighted static-abort Dijkstra, w = -ln(ps); NOT fewest-hop'},
        'baselines': ['Dijkstra -ln(ps) static-abort (primary)', 'Dijkstra -ln(ps) static-fallback', 'Greedy (registered)', 'DP oracle'],
        'choke_budget_primary': 3,
    }
    atomic_write(FREEZE, yaml.safe_dump(freeze, sort_keys=False, allow_unicode=True, width=130))
    print(status, failures)
    return status


# ---- helpers ----------------------------------------------------------------------------------------------------------------
def r3_plan():
    return yaml.safe_load(R3_PLAN.read_text(encoding='utf-8'))


def structural_groups(graph, sliced, entries, target):
    from rladpath.env.attack_path_env import AttackPathEnv
    keys = {}
    for e in entries:
        env = AttackPathEnv(graph, sliced, e, target, 4, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
        rows = []
        for a in env.get_available_actions(env.initial_state()):
            act = sliced[a]
            rows.append((act['type'], act['capability'], '<ENTRY>' if act['source'] == e else act['source'],
                         '<ENTRY>' if act.get('actor') == e else act.get('actor'), act['target']))
        keys.setdefault(tuple(sorted(rows)), []).append(e[-4:])
    ordered = sorted((sorted(v) for v in keys.values()), key=lambda v: v[0])
    return {i + 1: v for i, v in enumerate(ordered)}


def lock():
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    freeze = yaml.safe_load(FREEZE.read_text(encoding='utf-8'))
    if freeze['status'] != 'PHASE0_INTEGRITY_OK':
        raise SystemExit('refused: phase 0 integrity failed')
    pilot_plan, pilot_sha = pilot.load_plan()
    hp, episodes = pilot.c5_hp()
    r3 = r3_plan()
    report_entries = r3['split']['report_entries']
    with membership_index.fast_membership():
        _, graph, sliced = pilot.build_slice()
        scope = json.loads((ROOT / pilot_plan['manifests'][20261104]['path']).read_bytes().decode('utf-8'))['scope']
        hold_manifests = {}
        for m in HOLDOUT_MANIFESTS:
            built = gt2.build_manifest(sliced, m, scope=scope)
            hold_manifests[m] = {'sha256': built['sha256'], 'edge_count': built['manifest']['edge_count'],
                                 'derivation': 'grounded_transition_v2.build_manifest(slice, seed, scope of the dev manifests); regenerated '
                                               'and SHA-checked by every holdout worker; not stored (deterministic)'}
        hold_groups = structural_groups(graph, sliced, report_entries, r3['target'])
        dev_structural = structural_groups(graph, sliced, r3['split']['tuning_entries'], r3['target'])
    from r3_tuning import horizon_of
    hold_dstar = {e[-4:]: horizon_of(r3, e) for e in report_entries}
    tel_summary = {(int(r['manifest_seed']), r['entry']): r for r in csv.DictReader(open(TEL / 'run_summary.csv', encoding='utf-8'))}
    base = {(r['manifest_seed'], r['entry']): r for r in read_jsonl(G / 'pilot_v1/baselines.jsonl')}
    c5 = {f'{m}_{t}': {'dp_minus_q': float(tel_summary[(m, t)]['dp_minus_q']), 'q_return': float(tel_summary[(m, t)]['q_return']),
                       'well_tried_loss': float(tel_summary[(m, t)]['loss_well_tried_estimation_error']),
                       'undertried_loss': float(tel_summary[(m, t)]['loss_optimal_undertried']),
                       'train_seconds': float(tel_summary[(m, t)]['train_seconds_counted']),
                       'dijkstra_stop_return': base[(m, t)]['dijkstra_stop']['return'], 'dijkstra_stop_p_goal': base[(m, t)]['dijkstra_stop']['p_goal']}
          for m, t in SMOKE_CASES}
    plan = {
        'plan_version': 'final-evaluation-v1', 'created': time.strftime('%Y-%m-%d %H:%M:%S %z'),
        'freeze_sha256': sha_file(str(FREEZE.relative_to(ROOT))), 'pilot_plan_sha256': pilot_sha, 'files': {p: sha_file(p) for p in FILES},
        'unchanged': ['reward grounded-v2', 'transition and three outcomes', 'manifest mechanics', 'goal-aware filter', 'horizon H = d*+1',
                      'Dijkstra -ln(ps) static-abort', 'Dijkstra fallback', 'Greedy', 'DP oracle', 'choke primary budget top-3'],
        'hyper_parameters_c5': hp, 'episodes': episodes,
        'phase1_dyna_smoke': {
            'trainer': 'q_trainer_dyna_v1 (Dyna-Q model-assisted RL): C5 real experience + expected backups on the empirical model of '
                       'OBSERVED transitions; planning pairs drawn uniformly from observed pairs (stream {seed}:planning:dyna-v1); '
                       'planning rate alpha/sqrt(max(1, N(s,a))) without incrementing N',
            'configs': DYNA, 'control': 'D0 = C5 from the locked telemetry (Q SHA = pilot SHA)', 'cases': [f'{m}_{t}' for m, t in SMOKE_CASES],
            'seed': 1, 'c5_per_case': c5, 'c5_mean_dp_minus_q': st.mean(v['dp_minus_q'] for v in c5.values()),
            'c5_well_tried_total': sum(v['well_tried_loss'] for v in c5.values()), 'c5_mean_train_seconds': st.mean(v['train_seconds'] for v in c5.values())},
        'phase2_gate': {
            'tier_A': {'mean_dp_minus_q_reduction_at_least': 3.0, 'min_cases_improved': 4, 'max_case_worsening': 2.0,
                       'well_tried_loss_reduction_at_least': 0.25, 'case_06_1119_improvement_at_least': 5.0, 'runs': 6,
                       'max_train_time_ratio': 4.0, 'max_peak_ram_mib': 2048},
            'tier_B': {'mean_return_above_dijkstra_stop': True, 'min_cases_beating_dijkstra': 4, 'p_goal_not_below_dijkstra_by_more_than': 0.01},
            'selection': ['highest mean return', 'highest mean P(goal)', 'lowest worst-case DP-Q', 'lowest mean P(detected)', 'lowest train time'],
            'outcomes': {'DYNA_Q_SMOKE_WINNER': 'go to phase 3', 'DYNA_Q_NO_WINNER': 'keep C5, no more configs, go to phase 4'}},
        'phase3_dev_confirmation': {
            'runs': '15 dev tasks x 3 manifests (20261104/05/06) x seeds 1-5 = 225, Dyna winner; C5/baselines/DP from the locked pilot',
            'groups': pilot_plan['groups'], 'aggregation': 'seed -> task -> group per manifest -> manifests -> unweighted mean of 8 groups',
            'freeze_if_all': ['overall return > Dijkstra static-abort', 'wins Dijkstra in >= 5/8 groups', 'overall P(goal) > Dijkstra',
                              'no Q > DP + 1e-9', '225/225 runs', 'no invariant violation', 'no group below C5 by more than 2.0',
                              'not manifest-dependent: Dyna - Dijkstra > 0 on >= 2 of 3 manifests AND > 0 after dropping any one manifest'],
            'outcomes': {'DYNA_Q_FULL_WIN': 'freeze Dyna winner as "Dyna-Q model-assisted RL"; rerun dev choke top-3 with Dyna occupancy',
                         'DYNA_Q_FULL_CONFIRMATION_FAIL': 'final method = C5; no further tuning'}},
        'phase4_holdout': {
            'entries': [e[-4:] for e in report_entries], 'entry_count': len(report_entries), 'd_star': hold_dstar, 'horizon': 'd* + 1',
            'seeds': HOLDOUT_SEEDS, 'manifests': hold_manifests,
            'groups_rule': 'structural: entries whose start-state available actions are identical after replacing the entry by <ENTRY> '
                           '(type, capability, source, actor, target); computed before any evaluation',
            'groups': hold_groups, 'group_count': len(hold_groups),
            'dev_structural_check': {'groups': dev_structural, 'note': 'reproduces the 8 registered dev groups except that it merges 1200 into '
                                                                       'the 1026 group (dev keeps its registered 8 groups)'},
            'method': 'Dyna winner if DYNA_Q_FULL_WIN else C5; fixed before the holdout runs; never changed after',
            'aggregation': 'seed -> task -> group per manifest -> manifests -> unweighted mean over the 10 groups',
            'statistics': 'mean, SD over groups, 95% t-interval over the 10 group-level differences (t_0.975,9 = 2.262), win/tie/loss counts '
                          'over groups and tasks (tie |d| <= 1e-9)',
            'metrics': ['expected return', 'P(goal)', 'P(detected)', 'expected actions', 'cold inference latency', 'warm/cached inference latency',
                        'peak serving RAM', 'training time', 'choke top-3 delta_V', 'choke top-3 delta_P_goal', 'alternative-edge coverage',
                        'share of entries with no path to goal after removal', 'convergence diagnostics (exact return at 1k..50k, '
                        'training-episode mean return in the last 1,000 episodes)'],
            'latency_definitions': {'RL cold': 'unpickle the Q-table + first decision', 'RL warm': 'mean per-decision time during exact evaluation (table in memory)',
                                    'Dijkstra cold': 'plan the static path (graph search) + first action', 'Dijkstra cached': 'mean time to read the next action of an already stored path',
                                    'Greedy cold': 'fresh filter + first decision', 'Greedy warm': 'mean per-decision time during exact evaluation'},
            'ram_definitions': {'RL serving': 'tracemalloc peak of unpickle + first decision', 'Dijkstra cold serving': 'tracemalloc peak of planning',
                                'Dijkstra cached serving': 'pickled size of the stored path', 'Greedy serving': 'tracemalloc peak of a fresh first decision',
                                'training RAM': 'process peak working set, reported separately'},
            'no_tuning_after_results': True},
        'phase5_tables': {
            'complete': 'every metric, RL vs Dijkstra static-abort / fallback / Greedy / DP, with winner and scope',
            'strengths_rule': 'a metric enters the RL strengths table against an opponent only if, on the holdout, the group-level mean '
                              'difference favours RL, its 95% t-interval excludes 0, and RL is better in >= 6/10 groups; development or smoke '
                              'results never count; top-5 never counts',
            'limitations': 'every metric that does not meet the strengths rule'},
        'phase6_wording': {'allowed_current': 'Phương pháp RL vượt Greedy về expected return, xác suất đạt mục tiêu và hiệu quả xác định choke point. '
                                              'So với Dijkstra trọng số xác suất, RL có độ trễ suy luận lạnh và RAM phục vụ thấp hơn, trong khi chất '
                                              'lượng expected return phụ thuộc vào cấu hình RL được freeze.',
                           'allowed_if_dyna_wins': 'Dyna-Q model-assisted RL đạt expected return và xác suất đạt mục tiêu cao hơn Dijkstra trọng số xác '
                                                   'suất, đồng thời có độ trễ suy luận và RAM phục vụ thấp hơn. Đổi lại, policy có thể thực hiện nhiều '
                                                   'action hơn và chịu xác suất phát hiện cao hơn nhẹ.',
                           'rule': 'a sentence is used only if every claim in it is in the RL strengths table'},
        'stop_rule': 'After the holdout report: no further experiment. No baseline change, no manifest selection, no dropped runs, no tuning on the '
                     'holdout, no Q-table / checkpoint / trace saved.',
    }
    atomic_write(PLAN, yaml.safe_dump(plan, sort_keys=False, allow_unicode=True, width=130))
    print('plan sha256', sha_file(str(PLAN.relative_to(ROOT))), 'holdout groups', len(hold_groups), 'manifests',
          {m: v['sha256'][:12] for m, v in hold_manifests.items()})


def load_plan():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    pilot_plan, pilot_sha = pilot.load_plan()
    bad = [p for p, s in plan['files'].items() if sha_file(p) != s]
    if pilot_sha != plan['pilot_plan_sha256'] or bad or sha_file(str(FREEZE.relative_to(ROOT))) != plan['freeze_sha256']:
        raise SystemExit(f'refused: changed files {bad}')
    return plan, pilot_plan, sha_file(str(PLAN.relative_to(ROOT)))


def build_env(plan, pilot_plan, manifest_seed, tail, holdout):
    from r3_tuning import horizon_of
    from rladpath.env import grounded_transition_v2 as gt2
    r3, graph, sliced = pilot.build_slice()
    entry = next(e for e in r3['split']['report_entries' if holdout else 'tuning_entries'] if e.endswith(tail))
    if holdout:
        scope = json.loads((ROOT / pilot_plan['manifests'][20261104]['path']).read_bytes().decode('utf-8'))['scope']
        built = gt2.build_manifest(sliced, manifest_seed, scope=scope)
        if built['sha256'] != plan['phase4_holdout']['manifests'][manifest_seed]['sha256']:
            raise SystemExit('refused: holdout manifest differs from the registered one')
        manifest = built
    else:
        manifest = gt2.load_manifest((ROOT / pilot_plan['manifests'][manifest_seed]['path']).read_bytes(),
                                     pilot_plan['manifests'][manifest_seed]['sha256'])
    env = gt2.GroundedEnv(graph, sliced, entry, r3['target'], horizon_of(r3, entry) + 1, manifest, r3['goal_mode'])
    return env, manifest, graph, sliced


def train(method, env, seed, hp, episodes, planning=0):
    """(q, train_seconds, copies {episode: table}, episode_returns). Nothing here reads a DP / baseline / probability."""
    from rladpath.training import grounded_q_trainer_v2 as gq
    from rladpath.training import grounded_telemetry_v2 as tm
    from rladpath.training import q_trainer_dyna_v1 as dq
    t = time.perf_counter()
    if method == 'c5':
        q, copies, trace = tm.train_checkpointed(env, seed, hp, episodes, checkpoints=CHECKPOINTS)
        return q, time.perf_counter() - t, copies, trace['episode_returns'], None
    copies = {}
    q, tel = dq.train(gq.TrainView(env, True), seed, hp, episodes, planning, checkpoints=CHECKPOINTS,
                      on_checkpoint=lambda e, table, info: copies.__setitem__(e, table))
    return q, time.perf_counter() - t, copies, tel['episode_returns'], tel


def timed(choose, sink):
    def wrapped(state):
        t = time.perf_counter()
        a = choose(state)
        sink.append(time.perf_counter() - t)
        return a
    return wrapped


def measure_q(env, q, sha):
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    data = pickle.dumps(q, protocol=4)
    t = time.perf_counter()
    q2 = pickle.loads(data)
    q_chooser(env, q2)(env.initial_state())
    cold = time.perf_counter() - t
    warm = []
    res = ev.evaluate(env, timed(q_chooser(env, q2), warm), expected_manifest_sha256=sha)
    tracemalloc.start()
    q3 = pickle.loads(data)
    q_chooser(env, q3)(env.initial_state())
    ram = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {**{k: res[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')},
            'cold_latency_s': cold, 'warm_latency_s': st.mean(warm) if warm else 0.0, 'serving_ram_bytes': ram, 'q_bytes': len(data),
            'q_sha256': hashlib.sha256(data).hexdigest()}


def convergence(env, copies, returns, sha):
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    return {'exact_return_at': {str(cp): ev.evaluate(env, q_chooser(env, copies[cp]), expected_manifest_sha256=sha)['return'] for cp in CHECKPOINTS},
            'train_mean_return_last_1000': st.mean(returns[-1000:]), 'train_mean_return_first_1000': st.mean(returns[:1000])}


# ---- workers ------------------------------------------------------------------------------------------------------------------
def write_row(scratch, name, row):
    atomic_write(Path(scratch) / 'rows' / f'{name}.json', json.dumps(row, default=str))


def job_dsmoke(config, manifest_seed, tail, scratch):
    from reward_grounded_v2_diagnosis import ValueDP
    from rladpath.env import membership_index
    from rladpath.env.reward_reference_fast_eval import FastGoalFilter
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    from rladpath.training import grounded_telemetry_v2 as tm
    plan, pilot_plan, plan_sha = load_plan()
    hp, episodes = plan['hyper_parameters_c5'], plan['episodes']
    row = {'kind': 'dsmoke', 'config': config, 'case': f'{manifest_seed}_{tail}', 'manifest_seed': manifest_seed, 'entry': tail,
           'planning_steps': DYNA[config], 'plan_sha256': plan_sha}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, manifest, _, _ = build_env(plan, pilot_plan, manifest_seed, tail, holdout=False)
        sha = manifest['sha256']
        q, secs, copies, returns, tel = train('dyna', env, 1, hp, episodes, DYNA[config])
        row['train_seconds'] = secs
        row['training_peak_mib'] = pilot.peak_mib()
        row.update(measure_q(env, q, sha))
        row['convergence'] = convergence(env, copies, returns, sha)
        del copies
        dp = ValueDP(env)
        row['dp_value'] = dp.v(env.initial_state())
        row['dp_minus_q'] = row['dp_value'] - row['return']
        choose = q_chooser(env, q)
        filt = FastGoalFilter(env)
        visits, trials = tel['state_visits'], tel['action_trials']
        loss = {c: 0.0 for c in ('unseen_state', 'filter_removed_dp_action', 'optimal_untried', 'optimal_undertried', 'well_tried_estimation_error')}
        pdl = 0.0
        for key, (state, reach) in tm.policy_states(env, choose).items():
            a_q = choose(state)
            v_s, a_dp = dp.best(state)
            l = reach * (v_s - dp.q(state, a_q))
            pdl += l
            if l <= 1e-12:
                continue
            n = trials[(key, a_dp)]
            c = ('unseen_state' if visits[key] == 0 else 'filter_removed_dp_action' if a_dp not in filt.legal_actions(state) else
                 'optimal_untried' if n == 0 else 'optimal_undertried' if n < 30 else 'well_tried_estimation_error')
            loss[c] += l
        row['loss_by_category'] = loss
        row['telemetry'] = {k: tel[k] for k in ('environment_steps', 'online_q_updates', 'replay_q_updates', 'planning_backups', 'model_pairs',
                                                'model_results', 'episodes_completed', 'state_visits_total', 'action_trials_total')}
        tl = row['telemetry']
        row['invariants'] = {'q_not_above_dp': row['return'] <= row['dp_value'] + TOL, 'identity': row['identity_error'] <= TOL,
                             'pdl_identity': abs(pdl - row['dp_minus_q']) <= TOL, 'episodes': tl['episodes_completed'] == episodes,
                             'steps': tl['environment_steps'] == tl['action_trials_total'] == tl['state_visits_total'] == tl['online_q_updates'],
                             'planning_count': tl['planning_backups'] == DYNA[config] * tl['environment_steps'], 'manifest': env.manifest_sha256 == sha}
    row['peak_mib'] = pilot.peak_mib()
    row['wall_seconds'] = time.perf_counter() - started
    row['status'] = 'complete'
    write_row(scratch, f"dsmoke_{config}_{manifest_seed}_{tail}", row)


def remediation_measure(env, graph, actions, manifest, sets, sha):
    """DP before and after removing each edge set (cache by set). Only called after every ranking of the worker is fixed."""
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.experiment_v2 import choke_ranking_v1 as cr

    def measure(e):
        dp = ev.solve(e, expected_manifest_sha256=sha)
        res = ev.evaluate(e, dp['choose'], expected_manifest_sha256=sha)
        return {'value': dp['value'], 'p_goal': res['p_goal'], 'p_detected': res['p_detected'], 'expected_actions': res['expected_actions'],
                'identity_error': res['identity_error'], 'eval_minus_value': abs(res['return'] - dp['value']),
                'occupancy': cr.policy_occupancy(e, dp['choose'])}
    before = measure(env)
    total = sum(before['occupancy'].values())
    cache, out = {}, {}
    for name, removed in sets.items():
        key = frozenset(removed)
        if key not in cache:
            cache[key] = measure(cr.remove_edges(env, graph, actions, removed, manifest))
        a = cache[key]
        out[name] = {'removed': removed, 'delta_V': before['value'] - a['value'], 'delta_P_goal': before['p_goal'] - a['p_goal'],
                     'delta_P_detected': a['p_detected'] - before['p_detected'],
                     'alternative_edge_coverage': sum(before['occupancy'].get(x, 0.0) for x in removed) / total if total else 0.0,
                     'goal_unreachable': a['p_goal'] == 0.0, 'identity_ok': a['identity_error'] <= TOL and a['eval_minus_value'] <= TOL}
    return {k: v for k, v in before.items() if k != 'occupancy'}, out


def job_rl_many(kind, manifest_seed, tail, scratch):
    """kind 'ddev' (Dyna winner, dev, seeds 1-5) or 'hold' (final method, holdout, seeds 101-105)."""
    from rladpath.env import grounded_exact_eval_v2 as ev
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    from rladpath.experiment_v2 import grounded_static_baselines as gsb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    plan, pilot_plan, plan_sha = load_plan()
    state = json.loads((Path(scratch) / 'state.json').read_text(encoding='utf-8'))
    hp, episodes = plan['hyper_parameters_c5'], plan['episodes']
    holdout = kind == 'hold'
    method = state['final_method'] if holdout else 'dyna'
    planning = DYNA[state['dyna_winner']] if method == 'dyna' else 0
    seeds = HOLDOUT_SEEDS if holdout else DEV_SEEDS
    if holdout and (tail not in plan['phase4_holdout']['entries'] or manifest_seed not in HOLDOUT_MANIFESTS):
        raise SystemExit('refused: outside the registered holdout')
    if not holdout and any(s in HOLDOUT_SEEDS for s in seeds):
        raise SystemExit('refused: holdout seed in development')
    row = {'kind': kind, 'method': method, 'planning_steps': planning, 'manifest_seed': manifest_seed, 'entry': tail, 'plan_sha256': plan_sha, 'seeds': {}}
    started = time.perf_counter()
    with membership_index.fast_membership():
        env, manifest, graph, actions = build_env(plan, pilot_plan, manifest_seed, tail, holdout)
        sha = manifest['sha256']
        candidates = sorted(env.actions_dict)
        edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
        sets = {}
        for seed in seeds:   # ---- training and rankings: no DP / baseline exists in this process yet ----
            q, secs, copies, returns, _ = train(method, env, seed, hp, episodes, planning)
            r = {'train_seconds': secs, 'training_peak_mib': pilot.peak_mib(), **measure_q(env, q, sha),
                 'convergence': convergence(env, copies, returns, sha)}
            del copies
            occ = cr.policy_occupancy(env, q_chooser(env, q))
            top, padded = cr.rank_edges(occ, candidates, K, edge_key)
            r['top3'], r['top3_padded'] = top, padded
            sets[f'rl_s{seed}'] = top
            row['seeds'][str(seed)] = r
            del q
        t = time.perf_counter()
        path = gsb.plan_max_success_path(env, expected_manifest_sha256=sha)
        plan_s = time.perf_counter() - t
        tracemalloc.start()
        gsb.plan_max_success_path(env, expected_manifest_sha256=sha)
        plan_ram = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        stored = {i: a for i, a in enumerate(path or [])}
        t = time.perf_counter()
        for _ in range(10000):
            for i in stored:
                stored[i]
        cached = (time.perf_counter() - t) / max(1, 10000 * len(stored))
        dij = {n: ev.static_path_evaluate(env, path, ob, expected_manifest_sha256=sha) for n, ob in (('stop', 'stop'), ('fallback', 'fallback'))}
        t = time.perf_counter()
        gsb.greedy_chooser(env, sha)(env.initial_state())
        g_cold = time.perf_counter() - t
        tracemalloc.start()
        gsb.greedy_chooser(env, sha)(env.initial_state())
        g_ram = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        g_warm = []
        greedy = ev.evaluate(env, timed(gsb.greedy_chooser(env, sha), g_warm), expected_manifest_sha256=sha)
        sets['dijkstra_stop'] = cr.rank_edges(cr.static_path_occupancy(env, path), candidates, K, edge_key)[0]
        sets['greedy'] = cr.rank_edges(cr.policy_occupancy(env, gsb.greedy_chooser(env, sha)), candidates, K, edge_key)[0]
        # ---- exact DP oracle and counterfactual removal ----
        dp_before, rem = remediation_measure(env, graph, actions, manifest, sets, sha)
        row['dp'] = dp_before
        row['dijkstra'] = {'path': path, 'cold_latency_s': plan_s, 'cached_latency_s': cached, 'cold_serving_ram_bytes': plan_ram,
                           'cached_serving_ram_bytes': len(pickle.dumps(path, protocol=4)),
                           **{n: {k: v[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')} for n, v in dij.items()}}
        row['greedy'] = {'cold_latency_s': g_cold, 'warm_latency_s': st.mean(g_warm) if g_warm else 0.0, 'serving_ram_bytes': g_ram,
                         **{k: greedy[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')}}
        row['remediation'] = rem
        dpv = dp_before['value']
        row['invariants'] = {
            'rl_not_above_dp': all(s['return'] <= dpv + TOL for s in row['seeds'].values()),
            'baselines_not_above_dp': all(x <= dpv + TOL for x in (dij['stop']['return'], dij['fallback']['return'], greedy['return'])),
            'identity': all(s['identity_error'] <= TOL for s in row['seeds'].values()) and dp_before['identity_error'] <= TOL
                        and all(v['identity_error'] <= TOL for v in dij.values()) and greedy['identity_error'] <= TOL,
            'remediation_identity': all(v['identity_ok'] for v in rem.values()),
            'top3_exactly_three': all(len(set(v['removed'])) == K for v in rem.values()),
            'manifest': env.manifest_sha256 == sha}
    row['peak_mib'] = pilot.peak_mib()
    row['wall_seconds'] = time.perf_counter() - started
    row['status'] = 'complete'
    write_row(scratch, f'{kind}_{manifest_seed}_{tail}', row)


# ---- orchestration ------------------------------------------------------------------------------------------------------------
def orphans():
    cmd = ['powershell', '-NoProfile', '-Command',
           "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*reward_grounded_v2_final.py* job *' } "
           "| ForEach-Object { $_.ProcessId }"]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout.split()
    return [int(p) for p in out if p.strip().isdigit()]


def run_jobs(scratch, jobs, workers):
    """jobs: list of (name, argv). Skips names whose row is complete. Failed workers keep their stderr log."""
    rows = Path(scratch) / 'rows'
    errors = Path(scratch) / 'stderr'
    errors.mkdir(parents=True, exist_ok=True)
    pending = [(n, a) for n, a in jobs if not (rows / f'{n}.json').exists()]
    running, codes = [], {}
    while pending or running:
        while pending and len(running) < workers:
            name, argv = pending.pop(0)
            handle = open(errors / f'{name}.txt', 'w', encoding='utf-8')
            proc = subprocess.Popen([sys.executable, str(Path(__file__)), 'job', *argv, str(scratch)], cwd=str(ROOT),
                                    stdout=subprocess.DEVNULL, stderr=handle)
            running.append((proc, handle, name, time.perf_counter()))
        time.sleep(3)
        for item in list(running):
            if item[0].poll() is None and time.perf_counter() - item[3] > 7200:
                item[0].kill()
                item[0].wait()
            if item[0].poll() is not None:
                item[1].close()
                codes[item[2]] = item[0].returncode
                running.remove(item)
    return codes


def load_rows(scratch, prefix):
    return [json.loads(p.read_text(encoding='utf-8')) for p in sorted((Path(scratch) / 'rows').glob(f'{prefix}*.json'))]


def gate(plan, rows):
    p1, rule = plan['phase1_dyna_smoke'], plan['phase2_gate']
    c5 = p1['c5_per_case']
    cases = p1['cases']
    ev = {}
    for cfg in DYNA:
        rs = {r['case']: r for r in rows if r['config'] == cfg and r.get('status') == 'complete'}
        if len(rs) != 6:
            ev[cfg] = {'accept': False, 'complete': False}
            continue
        ch = {c: rs[c]['dp_minus_q'] - c5[c]['dp_minus_q'] for c in cases}
        well = sum(rs[c]['loss_by_category']['well_tried_estimation_error'] for c in cases)
        ret = st.mean(rs[c]['return'] for c in cases)
        dij_ret = st.mean(c5[c]['dijkstra_stop_return'] for c in cases)
        pg = st.mean(rs[c]['p_goal'] for c in cases)
        dij_pg = st.mean(c5[c]['dijkstra_stop_p_goal'] for c in cases)
        tA = rule['tier_A']
        A = {'mean_dpq_down_3': p1['c5_mean_dp_minus_q'] - st.mean(rs[c]['dp_minus_q'] for c in cases) >= tA['mean_dp_minus_q_reduction_at_least'],
             'improved_ge_4': sum(1 for d in ch.values() if d < -TOL) >= tA['min_cases_improved'],
             'no_case_worse_2': max(ch.values()) <= tA['max_case_worsening'],
             'well_tried_down_25': well <= (1 - tA['well_tried_loss_reduction_at_least']) * p1['c5_well_tried_total'],
             'case_06_1119_up_5': -ch['20261106_1119'] >= tA['case_06_1119_improvement_at_least'],
             'six_no_violation': all(all(rs[c]['invariants'].values()) for c in cases),
             'train_time_le_4x': st.mean(rs[c]['train_seconds'] for c in cases) / p1['c5_mean_train_seconds'] <= tA['max_train_time_ratio'],
             'ram_le_2GiB': max(rs[c]['peak_mib'] for c in cases) <= tA['max_peak_ram_mib']}
        B = {'mean_return_above_dijkstra': ret > dij_ret + TOL,
             'beats_dijkstra_ge_4': sum(1 for c in cases if rs[c]['return'] > c5[c]['dijkstra_stop_return'] + TOL) >= rule['tier_B']['min_cases_beating_dijkstra'],
             'p_goal_not_below_by_001': pg >= dij_pg - rule['tier_B']['p_goal_not_below_dijkstra_by_more_than']}
        ev[cfg] = {'accept': all(A.values()) and all(B.values()), 'tier_A': A, 'tier_B': B, 'changes_vs_c5': ch, 'mean_return': ret,
                   'dijkstra_mean_return': dij_ret, 'mean_p_goal': pg, 'dijkstra_mean_p_goal': dij_pg,
                   'mean_dp_minus_q': st.mean(rs[c]['dp_minus_q'] for c in cases), 'worst_dp_minus_q': max(rs[c]['dp_minus_q'] for c in cases),
                   'mean_p_detected': st.mean(rs[c]['p_detected'] for c in cases), 'mean_expected_actions': st.mean(rs[c]['expected_actions'] for c in cases),
                   'mean_train_seconds': st.mean(rs[c]['train_seconds'] for c in cases), 'well_tried_loss': well,
                   'undertried_loss': sum(rs[c]['loss_by_category']['optimal_undertried'] for c in cases)}
    acc = [c for c, e in ev.items() if e['accept']]
    win = sorted(acc, key=lambda c: (-ev[c]['mean_return'], -ev[c]['mean_p_goal'], ev[c]['worst_dp_minus_q'], ev[c]['mean_p_detected'],
                                     ev[c]['mean_train_seconds']))[0] if acc else None
    return {'outcome': 'DYNA_Q_SMOKE_WINNER' if win else 'DYNA_Q_NO_WINNER', 'winner': win, 'accepted': acc, 'evaluation': ev}


def dev_confirmation(plan, rows):
    pilot_rows = read_jsonl(G / 'pilot_v1/runs.jsonl')
    base = {(r['manifest_seed'], r['entry']): r for r in read_jsonl(G / 'pilot_v1/baselines.jsonl')}
    groups = {str(g): ts for g, ts in plan['phase3_dev_confirmation']['groups'].items()}
    mseeds = (20261104, 20261105, 20261106)
    cell = {}
    for r in rows:
        m, t = r['manifest_seed'], r['entry']
        c5 = [x for x in pilot_rows if x['variant'] == 'q_goal_aware_filtered' and x['manifest_seed'] == m and x['entry'] == t]
        cell[(m, t)] = {'dyna': st.mean(s['return'] for s in r['seeds'].values()), 'dyna_pg': st.mean(s['p_goal'] for s in r['seeds'].values()),
                        'c5': st.mean(x['return'] for x in c5), 'dij': base[(m, t)]['dijkstra_stop']['return'],
                        'dij_pg': base[(m, t)]['dijkstra_stop']['p_goal'], 'dp': base[(m, t)]['dp']['value']}
    complete = len(rows) == 45 and all(len(r['seeds']) == 5 for r in rows)
    if not complete:
        return {'outcome': 'DYNA_Q_FULL_CONFIRMATION_FAIL', 'reason': ['incomplete'], 'complete': False}

    def agg(key, ms=mseeds):
        g = {gg: st.mean(st.mean(cell[(m, t)][key] for t in ts) for m in ms) for gg, ts in groups.items()}
        return st.mean(g.values()), g
    dy, dyg = agg('dyna')
    dj, djg = agg('dij')
    c5o, c5g = agg('c5')
    pg, _ = agg('dyna_pg')
    djpg, _ = agg('dij_pg')
    per_manifest = {m: agg('dyna', (m,))[0] - agg('dij', (m,))[0] for m in mseeds}
    drop_one = {m: agg('dyna', tuple(x for x in mseeds if x != m))[0] - agg('dij', tuple(x for x in mseeds if x != m))[0] for m in mseeds}
    checks = {'return_above_dijkstra': dy > dj + TOL, 'groups_ge_5': sum(1 for g in groups if dyg[g] - djg[g] > TOL) >= 5,
              'p_goal_above_dijkstra': pg > djpg + TOL,
              'no_rl_above_dp': all(all(s['return'] <= r['dp']['value'] + TOL for s in r['seeds'].values()) for r in rows),
              'complete_225': complete, 'no_invariant_violation': all(all(r['invariants'].values()) for r in rows),
              'no_group_below_c5_by_2': all(dyg[g] >= c5g[g] - 2.0 for g in groups),
              'not_manifest_dependent': sum(1 for v in per_manifest.values() if v > TOL) >= 2 and all(v > TOL for v in drop_one.values())}
    return {'outcome': 'DYNA_Q_FULL_WIN' if all(checks.values()) else 'DYNA_Q_FULL_CONFIRMATION_FAIL', 'checks': checks,
            'reason': [k for k, v in checks.items() if not v], 'dyna': dy, 'dijkstra': dj, 'c5': c5o, 'dyna_p_goal': pg, 'dijkstra_p_goal': djpg,
            'group_dyna': dyg, 'group_dijkstra': djg, 'group_c5': c5g, 'per_manifest_diff': per_manifest, 'drop_one_manifest_diff': drop_one}


def auto(scratch):
    scratch = Path(scratch)
    plan, _, plan_sha = load_plan()
    live = orphans()
    if live:
        raise SystemExit(f'refused: orphan workers still running: {live}')
    state_path = scratch / 'state.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'plan_sha256': plan_sha, 'log': []}
    if state['plan_sha256'] != plan_sha:
        raise SystemExit('refused: plan changed since the run started')
    smoke = yaml.safe_load((G / 'plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    state.setdefault('integrity_before', {p: sha_file(p) for p in smoke['locked_dependencies']})

    def save():
        atomic_write(state_path, json.dumps(state, indent=1, default=str))
    save()
    if 'gate' not in state:
        codes = run_jobs(scratch, [(f'dsmoke_{c}_{m}_{t}', ['dsmoke', c, str(m), t]) for c in DYNA for m, t in SMOKE_CASES], 3)
        state['log'].append({'phase': 1, 'codes': codes, 'at': time.strftime('%H:%M:%S')})
        state['gate'] = gate(plan, load_rows(scratch, 'dsmoke_'))
        state['dyna_winner'] = state['gate']['winner']
        save()
    if state['gate']['outcome'] == 'DYNA_Q_SMOKE_WINNER' and 'dev' not in state:
        dev_jobs = [(f'ddev_{m}_{t}', ['ddev', str(m), t]) for m in (20261104, 20261105, 20261106) for g in plan['phase3_dev_confirmation']['groups'].values() for t in g]
        codes = run_jobs(scratch, dev_jobs, WORKERS)
        state['log'].append({'phase': 3, 'codes': codes, 'at': time.strftime('%H:%M:%S')})
        state['dev'] = dev_confirmation(plan, load_rows(scratch, 'ddev_'))
        save()
    if 'final_method' not in state:
        state['final_method'] = 'dyna' if state.get('dev', {}).get('outcome') == 'DYNA_Q_FULL_WIN' else 'c5'
        state['final_method_fixed_at'] = time.strftime('%Y-%m-%d %H:%M:%S %z')
        save()
    hold_jobs = [(f'hold_{m}_{t}', ['hold', str(m), t]) for m in HOLDOUT_MANIFESTS for t in plan['phase4_holdout']['entries']]
    codes = run_jobs(scratch, hold_jobs, WORKERS)
    state['log'].append({'phase': 4, 'codes': codes, 'at': time.strftime('%H:%M:%S')})
    state['holdout_complete'] = len(load_rows(scratch, 'hold_')) == len(hold_jobs)
    save()
    print(json.dumps({'gate': state['gate']['outcome'], 'dev': state.get('dev', {}).get('outcome'), 'final_method': state['final_method'],
                      'holdout_rows': len(load_rows(scratch, 'hold_'))}))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'phase0':
        phase0()
    elif cmd == 'lock':
        lock()
    elif cmd == 'auto':
        auto(sys.argv[2])
    elif cmd == 'job':
        kind = sys.argv[2]
        if kind == 'dsmoke':
            job_dsmoke(sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6])
        else:
            job_rl_many(kind, int(sys.argv[3]), sys.argv[4], sys.argv[5])
    else:
        raise SystemExit('unknown command')
