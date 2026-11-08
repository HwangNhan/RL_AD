"""RL_FINAL_COMPLETION_V1: fixed C5 on the registered tasks. Nothing here tunes, selects or drops anything.

    python scripts/rl_final_completion_runner.py lock           write plan.yaml (refused if it exists)
    python scripts/rl_final_completion_runner.py small          the 6 registered development cases, seed 1, compared with the pilot
    python scripts/rl_final_completion_runner.py full           the fixed evaluation set: 41 entries x 3 manifests x seeds 101-105
    python scripts/rl_final_completion_runner.py report         build the result files from the finished rows

Finished rows are kept and skipped on resume after their hash is checked; every attempt and error stays in attempts.jsonl.
The trainer is the locked train_q_learning through `HistoryView`, which only records and returns the parent's results unchanged. The Q-table is
never saved. Checkpoint copies stay in memory and are dropped after the exact evaluation. DP and baselines run only after every ranking of a job is fixed.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import pickle
import platform
import statistics as st
import subprocess
import sys
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
ROWS = OUT / 'run_rows'
PLAN = OUT / 'plan.yaml'
ATTEMPTS = OUT / 'attempts.jsonl'
RUN_KIND = 'REPRODUCTION'
WORKERS = 8
JOB_TIMEOUT_SECONDS = 4 * 3600
WINDOW = 1000
DEV_CASES = [(m, t) for t in ('1026', '1119') for m in (20261104, 20261105, 20261106)]
BUDGETS = (1, 3, 5)
PRIMARY_BUDGET = 3
WARM_DECISIONS = 2000
TOL = 1e-9
DIGEST_FILES = ['scripts/rl_final_completion_runner.py', 'scripts/reward_grounded_v2_final.py', 'scripts/reward_grounded_v2_pilot.py', 'configs/grounded_v2_c5_freeze.yaml', 'configs/reward_profile_rigaki_goel_v1.yaml',
                'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/grounded_eval_contract_v1.py', 'src/rladpath/env/reward_grounded_v2.py', 'src/rladpath/env/reward_reference_fast_eval.py', 'src/rladpath/env/reward_reference_exact.py',
                'src/rladpath/env/attack_path_env.py', 'src/rladpath/domain/state.py', 'src/rladpath/domain/capabilities.py', 'src/rladpath/actions/action_model.py', 'src/rladpath/graph/capability_graph.py', 'src/rladpath/training/q_trainer.py',
                'src/rladpath/training/grounded_q_trainer_v2.py', 'src/rladpath/training/q_trainer_counted.py', 'src/rladpath/training/grounded_telemetry_v2.py', 'src/rladpath/training/state_keys.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py',
                'src/rladpath/experiment_v2/choke_semantics_v1.py', 'src/rladpath/experiment_v2/goal_semantics_v1.py', 'src/rladpath/experiment_v2/traditional_baselines_v1.py', 'src/rladpath/experiment_v2/pilot_v22.py']


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(rel):
    return sha_bytes((ROOT / rel).read_bytes())


def source_digest():
    files = {rel: sha_file(rel) for rel in DIGEST_FILES}
    return sha_bytes(json.dumps(files, sort_keys=True).encode()), files


def versions():
    import fastapi
    import networkx
    import numpy
    import psutil
    import yaml
    return {'python': platform.python_version(), 'platform': platform.platform(), 'networkx': networkx.__version__, 'numpy': numpy.__version__, 'pyyaml': yaml.__version__, 'psutil': psutil.__version__, 'fastapi': fastapi.__version__}


def registered():
    import yaml
    plan = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/final_evaluation_v1/plan.yaml').read_text(encoding='utf-8'))
    return plan['phase4_holdout'], plan


def lock():
    import yaml
    if PLAN.exists():
        raise SystemExit('plan.yaml exists; a locked plan is never rewritten')
    hold, final = registered()
    digest, files = source_digest()
    OUT.mkdir(parents=True, exist_ok=True)
    body = {
        'stage': 'rl_final_completion_v1', 'run_kind': RUN_KIND,
        'run_kind_reason': 'No goal, transition, reward, filter or trainer semantics changed: OBJECT_CONTROL keeps its registered meaning. The fixes concern the app path, input typing of flags that are already real booleans in this dataset, labels, cache and processes.',
        'locked_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'source_digest': digest, 'source_files': files, 'dependency_versions': versions(),
        'goal_semantics': {'goal_mode': 'OBJECT_CONTROL', 'meaning': 'The agent controls the target object itself (goal B of GOAL_SEMANTICS_DECISION.md). Not membership (A) and not control of a DC (C).'},
        'c5_config': {'file': 'configs/grounded_v2_c5_freeze.yaml', 'sha256': sha_file('configs/grounded_v2_c5_freeze.yaml'), 'hyper_parameters': final['hyper_parameters_c5'], 'episodes': final['episodes']},
        'dataset_and_manifests': {'source': 'the registered slice of reward_grounded_v2_pilot.build_slice; manifests rebuilt and checked against the registered SHA by reward_grounded_v2_final.build_env', 'manifests': hold['manifests']},
        'tasks': {'set_name': 'fixed evaluation set already used (not a new independent holdout)', 'entries': hold['entries'], 'groups': hold['groups'], 'seeds': hold['seeds'], 'horizon_rule': hold['horizon'], 'd_star': hold['d_star']},
        'small_run': {'cases': [{'manifest': m, 'entry': t} for m, t in DEV_CASES], 'seed': 1},
        'expected': {'q_runs': len(hold['entries']) * len(hold['manifests']) * len(hold['seeds']), 'baseline_rows': len(hold['entries']) * len(hold['manifests'])},
        'checkpoints': [1000, 5000, 10000, 25000, 50000], 'history_window_episodes': WINDOW, 'aggregation': hold['aggregation'], 'statistics': hold['statistics'], 'win_rule': 'difference favours Q AND paired 95% CI excludes 0 AND Q better in >= 6/10 groups',
        'choke_budgets': list(BUDGETS), 'primary_budget': PRIMARY_BUDGET, 'workers': WORKERS, 'job_timeout_seconds': JOB_TIMEOUT_SECONDS,
        'metric_definitions': 'MEASUREMENT_PROTOCOL.md; occupancy, attempt probability, policy P(goal), goal reachability and removal impact stay separate',
        'stop_rule': 'A reproduction whose Q SHA differs from the registered run stops the full run until the cause is found. No tuning, no retraining with other settings, no manifest or seed selection, no dropped runs.',
        'retry_policy': 'A failed job is retried at most once with identical inputs. Every attempt and error stays in attempts.jsonl. No best-of selection is possible: seeds and manifests are fixed and Q is deterministic.',
        'output_schema': 'rl-final-run-v1'}
    PLAN.write_text(yaml.safe_dump(body, sort_keys=False, allow_unicode=True), encoding='utf-8')
    print('locked', sha_file(PLAN.relative_to(ROOT).as_posix())[:16], digest[:16])


def load_plan():
    import yaml
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    digest, files = source_digest()
    if digest != plan['source_digest']:
        changed = [k for k, v in files.items() if plan['source_files'].get(k) != v]
        raise SystemExit(f'refused: source differs from the locked plan: {changed}')
    return plan


def train(env, seed, hp, episodes, checkpoints):
    """The locked trainer with a recording view. Returns q, checkpoint copies and the history rows."""
    from rladpath.training import grounded_q_trainer_v2 as gq
    from rladpath.training import q_trainer as locked

    class HistoryView(gq.TrainView):
        def __init__(self):
            super().__init__(env, True)
            self.episode = 0
            self.states, self.trials = set(), {}
            self.window = {'goal': 0, 'detection': 0, 'failure_steps': 0, 'horizon': 0, 'dead_end': 0, 'steps': 0}
            self.rows = []

        def _close_window(self):
            n = [v for v in self.trials.values()]
            alphas = [hp['alpha'] / math.sqrt(2 * t) for t in n]
            epsilon = max(hp['epsilon_min'], hp['epsilon_start'] * hp['epsilon_decay'] ** self.episode)
            self.rows.append({'episode': self.episode, **self.window, 'epsilon_next_episode': epsilon, 'alpha_mean': st.mean(alphas), 'alpha_min': min(alphas), 'alpha_max': max(alphas), 'states_seen': len(self.states), 'state_actions_tried': len(self.trials), 'environment_steps_total': sum(n)})
            self.window = dict.fromkeys(self.window, 0)

        def initial_state(self):
            if self.episode and self.episode % WINDOW == 0:
                self._close_window()
            self.episode += 1
            return self._env.initial_state()

        def sampled_transition(self, state, action_id, rng):
            result = super().sampled_transition(state, action_id, rng)
            key = self._env.decision_key(state)
            self.states.add(key)
            self.trials[(key, action_id)] = self.trials.get((key, action_id), 0) + 1
            info = result[3]
            self.window['steps'] += 1
            if info['outcome'] == 'failure':
                self.window['failure_steps'] += 1
            reason = info.get('terminal_reason')
            if reason == 'goal':
                self.window['goal'] += 1
            elif reason == 'detected':
                self.window['detection'] += 1
            elif reason in ('horizon', 'dead_end'):
                self.window[reason] += 1
            return result

    copies = {}
    view = HistoryView()

    def observer(episode, table, info):
        if episode in checkpoints:
            copies[episode] = table
    started = time.perf_counter()
    q, trace = locked.train_q_learning(view, [seed], episodes_per_seed=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'], epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], rng_protocol='split-v1',
                                       alpha_schedule=hp['alpha_schedule'], state_representation='decision-v3', exploration=hp['exploration'], reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'],
                                       checkpoint_episodes=list(checkpoints), checkpoint_observer=observer)
    seconds = time.perf_counter() - started
    view._close_window()
    returns = trace['episode_returns']
    for row in view.rows:
        low, high = row['episode'] - WINDOW, row['episode']
        chunk = returns[low:high]
        row['mean_training_return'] = st.mean(chunk) if chunk else None
    steps = sum(view.trials.values())
    return q, copies, view.rows, {'seconds': seconds, 'environment_interactions': steps, 'online_q_updates': steps, 'replay_q_updates': steps, 'total_q_updates': 2 * steps, 'episodes_run': view.episode, 'states_seen': len(view.states), 'state_actions_tried': len(view.trials)}


def static_chooser(env, path):
    """A stored path as a decision function: the same interface as the two other methods (legal actions, then a choice)."""
    def choose(state):
        legal = set(env.legal_actions(state))
        for action in path or []:
            if action in legal:
                return action
        return None
    return choose


def time_decisions(choose, states, count):
    if not states:
        return None
    started = time.perf_counter()
    for i in range(count):
        choose(states[i % len(states)])
    return (time.perf_counter() - started) / count


def branch_states(env, choose):
    """Decision states on the branch where every attempted action succeeds."""
    state, out = env.initial_state(), []
    for _ in range(env.max_steps):
        if env.is_goal(state):
            break
        action = choose(state)
        if action is None:
            break
        out.append(state)
        state = env.next_state(state, action, 'success')
    return out


def measure_methods(env, q, path_builder, greedy_builder):
    """MEASUREMENT_PROTOCOL.md. Order fixed: Q, Dijkstra, Greedy; timing first, then tracemalloc, which slows code and is never mixed with timing."""
    from rladpath.experiment_v2 import grounded_q_cache_v1 as cache
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    key = '0' * 64
    start = env.initial_state()
    out = {}
    model = cache.encode(q, key)

    def load_q():
        body = json.loads(gzip.decompress(model).decode('utf-8'))
        return {cache._tuple(k): v for k, v in body['rows']}
    t = time.perf_counter()
    q2 = load_q()
    load_s = time.perf_counter() - t
    t = time.perf_counter()
    choose = q_chooser(env, q2)
    choose(start)
    first = time.perf_counter() - t
    states = branch_states(env, choose)
    warm = time_decisions(choose, states, WARM_DECISIONS)
    tracemalloc.start()
    q3 = load_q()
    q_chooser(env, q3)(start)
    ram = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    out['q_learning'] = {'load_or_planning_seconds': load_s, 'first_decision_seconds': first, 'warm_decision_seconds': warm, 'model_file_bytes': len(model), 'incremental_ram_bytes': ram, 'context': 'Q-table file decoded; needs the environment for legal actions'}
    t = time.perf_counter()
    path = path_builder()
    plan_s = time.perf_counter() - t
    t = time.perf_counter()
    choose = static_chooser(env, path)
    choose(start)
    first = time.perf_counter() - t
    warm = time_decisions(choose, branch_states(env, choose), WARM_DECISIONS)
    tracemalloc.start()
    p2 = path_builder()
    static_chooser(env, p2)(start)
    ram = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    out['dijkstra'] = {'load_or_planning_seconds': plan_s, 'first_decision_seconds': first, 'warm_decision_seconds': warm, 'model_file_bytes': len(json.dumps(path).encode()), 'incremental_ram_bytes': ram, 'context': 'Graph search on the environment; the stored path is the model'}
    t = time.perf_counter()
    greedy = greedy_builder()
    build = time.perf_counter() - t
    t = time.perf_counter()
    greedy(start)
    first = time.perf_counter() - t
    warm = time_decisions(greedy, branch_states(env, greedy), WARM_DECISIONS)
    tracemalloc.start()
    g2 = greedy_builder()
    g2(start)
    ram = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    out['greedy'] = {'load_or_planning_seconds': build, 'first_decision_seconds': first, 'warm_decision_seconds': warm, 'model_file_bytes': 0, 'incremental_ram_bytes': ram, 'context': 'No model file; builds its distance table from the environment'}
    return out


def job(kind, manifest_seed, tail):
    """One task x manifest. Rankings are fixed before any DP exists in this process."""
    import psutil
    import reward_grounded_v2_final as F
    from rladpath.env import grounded_eval_contract_v1 as ev
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import choke_ranking_v1 as cr
    from rladpath.experiment_v2 import choke_semantics_v1 as cs
    from rladpath.experiment_v2 import goal_semantics_v1 as goals
    from rladpath.experiment_v2 import traditional_baselines_v1 as tb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    plan = load_plan()
    final_plan, pilot_plan, _ = F.load_plan()
    hp, episodes = plan['c5_config']['hyper_parameters'], plan['c5_config']['episodes']
    checkpoints = tuple(plan['checkpoints'])
    holdout = kind == 'full'
    seeds = plan['tasks']['seeds'] if holdout else [plan['small_run']['seed']]
    row = {'schema': 'rl-final-run-v1', 'kind': kind, 'run_kind': plan['run_kind'], 'manifest_seed': manifest_seed, 'entry': tail, 'goal_mode': plan['goal_semantics']['goal_mode'], 'source_digest': plan['source_digest'], 'config_sha256': plan['c5_config']['sha256'], 'plan_sha256': sha_file(PLAN.relative_to(ROOT).as_posix()),
           'started_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'seeds': {}}
    wall = time.perf_counter()
    with membership_index.fast_membership():
        env, manifest, graph, actions = F.build_env(final_plan, pilot_plan, manifest_seed, tail, holdout)
        sha = manifest['sha256']
        row.update(manifest_sha256=sha, horizon=env.max_steps, slice_actions=len(actions), target=env.target_node, entry_node=env.entry_node)
        candidates = sorted(env.actions_dict)
        edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
        sets, usage = {}, {}
        for seed in seeds:
            q, copies, history, training = train(env, seed, hp, episodes, checkpoints)
            data = pickle.dumps(q, protocol=4)
            t = time.perf_counter()
            evaluated = ev.evaluate(env, q_chooser(env, q), expected_manifest_sha256=sha)
            eval_seconds = time.perf_counter() - t
            occupancy = cr.policy_occupancy(env, q_chooser(env, q))
            attempts = cs.edge_attempt_statistics(env, q_chooser(env, q))
            record = {'run_id': f'{kind}_{manifest_seed}_{tail}_s{seed}', 'status': 'complete', 'q_sha256': sha_bytes(data), 'q_pickle_bytes': len(data), 'training': training, 'evaluation_seconds': eval_seconds, 'training_peak_mib': psutil.Process().memory_info().peak_wset / 2 ** 20 if hasattr(psutil.Process().memory_info(), 'peak_wset') else None,
                      **{k: evaluated[k] for k in ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')}, 'history': history, 'repeat_attempt_possible': attempts['repeat_possible'],
                      'checkpoint_exact': {str(c): {k: v for k, v in ev.evaluate(env, q_chooser(env, copies[c]), expected_manifest_sha256=sha).items() if k in ('return', 'p_goal', 'p_detected')} for c in checkpoints}}
            del copies
            top = {}
            for budget in BUDGETS:
                chosen, padded = cr.rank_edges(occupancy, candidates, budget, edge_key)
                top[budget] = {'removed': chosen, 'padded': padded}
                sets[f'q_s{seed}_k{budget}'] = chosen
            record['top'] = top
            record['occupancy_top5'] = {a: {'occupancy': occupancy.get(a, 0.0), 'attempt_probability': attempts['edges'].get(a, {}).get('attempt_probability', 0.0)} for a in top[5]['removed']}
            record['performance'] = measure_methods(env, q, lambda: tb.fewest_hop_path(env), lambda: tb.TopologyGreedy(env))
            row['seeds'][str(seed)] = record
            del q
        path = tb.fewest_hop_path(env)
        greedy = tb.TopologyGreedy(env)
        d_eval = ev.static_path_evaluate(env, path, 'stop', expected_manifest_sha256=sha)
        g_eval = ev.evaluate(env, greedy, expected_manifest_sha256=sha)
        d_occ, g_occ = cr.static_path_occupancy(env, path), cr.policy_occupancy(env, tb.TopologyGreedy(env))
        for name, occupancy in (('dijkstra', d_occ), ('greedy', g_occ)):
            usage[name] = {}
            for budget in BUDGETS:
                chosen, padded = cr.rank_edges(occupancy, candidates, budget, edge_key)
                usage[name][budget] = {'removed': chosen, 'padded': padded}
                sets[f'{name}_k{budget}'] = chosen
        keep = ('return', 'p_goal', 'p_detected', 'expected_actions', 'identity_error')
        row['dijkstra'] = {'path': path, 'execution': 'static_abort', 'top': usage['dijkstra'], **{k: d_eval[k] for k in keep}}
        row['greedy'] = {'top': usage['greedy'], **{k: g_eval[k] for k in keep}}
        # ---- DP and removal only from here on ----
        before, removal = F.remediation_measure(env, graph, actions, manifest, sets, sha)
        row['dp'] = before
        memo = {}
        for name, removed in sets.items():
            key = frozenset(removed)
            if key not in memo:
                memo[key] = cs.goal_reachability(env, removed, deadline=time.perf_counter() + 120)
            removal[name].update(reachability=memo[key]['status'], reachability_horizon=env.max_steps, reachability_explored=memo[key]['explored_state_count'], reachability_reason=memo[key]['reason'], dp_policy_goal_probability_zero=removal[name]['goal_unreachable'])
        row['removal'] = removal
        base_reach = cs.goal_reachability(env, deadline=time.perf_counter() + 120)
        member_reach = cs.goal_reachability(env, goal_predicate=goals.controlled_member_predicate(env.target_node), deadline=time.perf_counter() + 120)
        row['goal_scope'] = {'object_control_within_h': base_reach['status'], 'controlled_member_within_h': member_reach['status'], 'controlled_member_reason': member_reach['reason']}
        dpv = before['value']
        row['invariants'] = {'q_not_above_dp': all(s['return'] <= dpv + TOL for s in row['seeds'].values()), 'greedy_not_above_dp': g_eval['return'] <= dpv + TOL, 'identity': all(s['identity_error'] <= TOL for s in row['seeds'].values()) and before['identity_error'] <= TOL and d_eval['identity_error'] <= TOL and g_eval['identity_error'] <= TOL,
                             'dp_self_evaluates': before['eval_minus_value'] <= TOL if 'eval_minus_value' in before else True, 'removal_identity': all(v['identity_ok'] for v in removal.values()), 'manifest': env.manifest_sha256 == sha, 'reachability_consistent_with_positive_p_goal': all(not (v['dp_p_goal_after'] > 0 and v['reachability'] == 'unreachable') for v in removal.values() if 'dp_p_goal_after' in v)}
        row['dijkstra_above_no_stop_dp'] = d_eval['return'] > dpv + TOL
    process = psutil.Process()
    info = process.memory_info()
    row['process_peak_mib'] = getattr(info, 'peak_wset', info.rss) / 2 ** 20
    row['wall_seconds'] = time.perf_counter() - wall
    row['finished_at'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    row['status'] = 'complete'
    ROWS.mkdir(parents=True, exist_ok=True)
    data = json.dumps(row, default=str, allow_nan=False).encode('utf-8')
    target = ROWS / f'{kind}_{manifest_seed}_{tail}.json'
    temp = target.with_suffix('.tmp')
    temp.write_bytes(data)
    os.replace(temp, target)
    (ROWS / f'{target.stem}.sha256').write_text(sha_bytes(data), encoding='utf-8')


def valid_row(path):
    marker = path.parent / f'{path.stem}.sha256'
    try:
        return marker.read_text(encoding='utf-8') == sha_bytes(path.read_bytes())
    except OSError:
        return False


def attempt_log(entry):
    with open(ATTEMPTS, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(entry) + '\n')


def orchestrate(kind, jobs):
    plan = load_plan()
    ROWS.mkdir(parents=True, exist_ok=True)
    logs = OUT / 'worker_logs'
    logs.mkdir(exist_ok=True)
    pending = [(m, t, 1) for m, t in jobs if not valid_row(ROWS / f'{kind}_{m}_{t}.json')]
    print(f'{len(jobs) - len(pending)} finished, {len(pending)} to run', flush=True)
    running, failed = [], []
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join([str(ROOT / 'src'), str(ROOT / 'scripts')]), 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8'}
    while pending or running:
        while pending and len(running) < plan['workers']:
            m, t, attempt = pending.pop(0)
            handle = open(logs / f'{kind}_{m}_{t}_a{attempt}.txt', 'w', encoding='utf-8')
            proc = subprocess.Popen([sys.executable, '-W', 'ignore', str(Path(__file__)), 'job', kind, str(m), t], cwd=str(ROOT), env=env, stdout=handle, stderr=subprocess.STDOUT)
            running.append((proc, handle, m, t, attempt, time.time()))
            attempt_log({'event': 'start', 'kind': kind, 'manifest': m, 'entry': t, 'attempt': attempt, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')})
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


def historical_q():
    with gzip.open(ROOT / 'outputs/reward_reference_v2_grounded/final_evaluation_v1/final_runs.jsonl.gz', 'rt', encoding='utf-8') as handle:
        return {(r['manifest_seed'], str(r['entry'])): r for r in map(json.loads, handle) if r.get('kind') == 'hold'}


def pilot_q():
    rows = {}
    with open(ROOT / 'outputs/reward_reference_v2_grounded/pilot_v1/runs.jsonl', encoding='utf-8') as handle:
        for line in handle:
            r = json.loads(line)
            if r.get('kind') == 'q' and r.get('variant') == 'q_goal_aware_filtered':
                rows[(r['manifest_seed'], str(r['entry']), r['seed'])] = r
    return rows


def small_report():
    pilot = pilot_q()
    out = []
    for m, t in DEV_CASES:
        path = ROWS / f'small_{m}_{t}.json'
        if not path.exists():
            out.append({'manifest': m, 'entry': t, 'status': 'not_finished'})
            continue
        r = json.loads(path.read_text(encoding='utf-8'))['seeds']['1']
        old = pilot[(m, t, 1)]
        out.append({'manifest': m, 'entry': t, 'q_sha_new': r['q_sha256'], 'q_sha_registered': old['q_sha256'], 'same_q': r['q_sha256'] == old['q_sha256'], 'return_new': r['return'], 'return_registered': old['return'], 'return_equal': abs(r['return'] - old['return']) <= TOL})
    print(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    command = sys.argv[1]
    if command == 'lock':
        lock()
    elif command == 'job':
        job(sys.argv[2], int(sys.argv[3]), sys.argv[4])
    elif command == 'small':
        orchestrate('small', DEV_CASES)
        small_report()
    elif command == 'small-report':
        small_report()
    elif command == 'full':
        hold, _ = registered()
        orchestrate('full', [(m, t) for m in hold['manifests'] for t in hold['entries']])
    else:
        raise SystemExit(f'unknown command {command}')
