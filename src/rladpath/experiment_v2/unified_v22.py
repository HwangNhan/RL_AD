"""RL_ADPATH_V2_2_UNIFIED: one public result contract for V2.2 analysis of any entry/target on any dataset.

Pipeline (see docs/V22_UNIFIED_CONTRACT.md):
    load dataset -> validate entry/target -> build graph/action catalog
    -> enumerate successful minimal paths (exact)                 [choke_point_ground_truth.enumerate_minimal_paths]
    -> compute counterfactual choke-point ground truth (exact)    [choke_point_ground_truth.label_task]
    -> run the adaptive-opportunity gate (exact, no Q-table read) [v22.audit_task22 / adaptive_gate]
    -> choose analysis_level
    -> optionally run method comparison (only when the gate passed)
    -> persist the unified result

Nothing here is a new algorithm: every exact computation (path enumeration, counterfactual removal, the gate, the
Q/Dijkstra/DP policies) reuses the existing V2.2 modules. This module only sequences, labels and assembles.
"""
from __future__ import annotations

import json
import statistics
import sys
import traceback
from pathlib import Path
from time import perf_counter

from rladpath.actions.action_model import build_action_candidates
from rladpath.data.dataset_config import load_dataset_config
from rladpath.data.loader import load_dataset
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2.choke_reporting import is_reportable
from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import capstone_evidence
from rladpath.experiment_v2 import freeze_v22, qfreeze_v22, tuning_v22 as tu, v22
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import policies as pol
from rladpath.experiment_v2.online import AnalysisError, write_atomic  # noqa: F401 (re-exported for workers)
from rladpath.experiment_v2.online_v22 import (exact_profile, method_row, nominal_route, replan_controller,
                                               static_controller)
from rladpath.graph.capability_graph import build_multigraph

ROOT = Path(__file__).resolve().parents[3]
CONTRACT_VERSION = 'RL_ADPATH_V2_2_UNIFIED'
MANUAL_TIMEOUT_SECONDS = 600
MANUAL_PHASES = {
    'Kiểm tra cấu hình đã khóa': 'verifying_configuration',
    'Liệt kê đường thành công chính xác': 'enumerating_paths',
    'Kiểm chứng choke point phản thực tế': 'validating_choke_points',
    'Cổng cơ hội thích ứng (exact, không đọc Q-table)': 'checking_adaptive_gate',
    'So sánh phương pháp (Q-learning, Dijkstra)': 'training',
    'Huấn luyện Q-learning (cấu hình Candidate C)': 'training',
    'Hoàn tất': 'committing_evidence',
}
GOAL_MODES = ('OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED', 'MEMBERSHIP_REACHED', 'TGS_ACQUIRED')
SEED_SOURCE = {'plan': 'configs/v2_2_tuning_plan_v1.yaml', 'key': 'confirmation_training_seeds'}
LIMITATIONS = [
    'Xác suất thành công/phát hiện là giả định thiết kế của V2.2 (calibrated = false), không đo từ một SOC thật.',
    'Adaptive-opportunity gate chỉ dùng exact enumeration, exact DP và exact occupancy; không đọc Q-table hay kết quả Q-learning.',
    'DP chính xác là oracle (cận trên), không phải đối thủ mà Q-learning phải thắng.',
    'Choke point chỉ được gọi hard_internal_choke_point khi enumeration VÀ counterfactual đều hoàn tất (complete).',
    'Remediation chỉ được mô phỏng trên graph clone; không thay đổi Active Directory hay dữ liệu thật.',
]


def f(x):
    return None if x is None else round(float(x), 6)


# ------------------------------------------------------------------------------------------------ load / validate
def load_graph(config_path, root=ROOT):
    config = load_dataset_config(config_path, Path(root))
    if config['action_model_version'] != 'a3-capabilities-v2':
        raise AnalysisError('wrong_action_model', 'V2.2 unified cần action model a3-capabilities-v2.')
    data = load_dataset(config['dataset_dir'], config['manifest'])
    graph = build_multigraph(data, action_model_version=config['action_model_version'])
    return config, graph, build_action_candidates(graph)


def verify_frozen():
    """Fail closed: risk freeze, Q freeze, the tuning plan that names the locked training seeds."""
    try:
        freeze = freeze_v22.verify_freeze()
        qf = qfreeze_v22.verify_q_freeze()
        plan = tu.load_locked(ROOT / SEED_SOURCE['plan'])
    except (ValueError, OSError, KeyError) as error:
        raise AnalysisError('frozen_config_violated', f'Cấu hình V2.2 đã khóa không còn nguyên vẹn: {error}', 409) from error
    seeds = [int(s) for s in plan[SEED_SOURCE['key']]]
    return {'risk_frozen': True, 'q_frozen': True, 'risk_freeze_sha256': freeze['freeze_sha256'],
            'q_freeze_sha256': qf['sha256']}, qf, seeds


def training_policy(config, actions):
    """Whether this dataset may be trained at all in the unified flow, decided in the backend from the registered
    config — never from a request field and never from anything the frontend sends.

    A3 is a real-lab empirical validation dataset: it is analysed for paths, choke points and events, but the
    unified auto flow never runs Q-learning on it. An empty action catalog has nothing to learn from.
    """
    config = config or {}
    a3 = (str(config.get('stage', '')).upper().startswith('A3')
          or config.get('training_role') == 'empirical_validation'
          or config.get('evidence_class') == 'real_lab'
          or str(config.get('dataset_id', '')).upper().startswith('A3_REAL'))
    if a3:
        return {'may_train': False, 'not_trained_reason': 'empirical_validation_dataset',
                'dataset_role': 'a3_real_lab'}
    if not actions:
        return {'may_train': False, 'not_trained_reason': 'empty_action_catalog', 'dataset_role': 'synthetic'}
    return {'may_train': True, 'not_trained_reason': None, 'dataset_role': 'synthetic'}


def choke_point_entries(label, graph, entry):
    """Map choke_point_ground_truth.label_task candidates to the unified choke_points shape."""
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    out = []
    for row in label['candidates']:
        if not is_reportable(row, entry):
            continue  # the entry itself is never reported as a choke point of its own route
        identity = row['identity']
        counterfactual = row.get('counterfactual')
        removal = 'not_checked'
        if counterfactual is not None:
            if counterfactual['status'] == 'complete_unreachable':
                removal = 'unreachable'
            elif counterfactual['status'] == 'complete_reachable':
                removal = 'reachable'
            else:
                removal = 'inconclusive'
                # label_task computes a reduction even when the removal search did not finish (empty paths -> 1.0).
                # That number is not exact, so it is not published: status kept, counts withheld.
                counterfactual = {k: v for k, v in counterfactual.items()
                                  if k not in ('success_path_reduction', 'paths_after_removal')}
                counterfactual['paths_after_removal'] = None
        out.append({
            # `key` is the canonical dependency identity from the ground truth. It carries the capability, so a
            # consumer can tell two parallel edges between the same pair apart (a MultiDiGraph allows them).
            'identity': {'kind': identity['kind'], 'subtype': identity['subtype'], 'source': identity['source'],
                         'source_name': name(identity['source']), 'target': identity['target'],
                         'target_name': name(identity['target']), 'relation': identity['relation'],
                         'capability': identity.get('capability'), 'key': identity.get('key')},
            'scope': row['scope'], 'coverage': f(row['coverage']),
            'counterfactual': counterfactual, 'removal_reachability': removal,
            'ground_truth_status': 'complete' if counterfactual is None or counterfactual['status'] in
            ('complete_reachable', 'complete_unreachable') else 'inconclusive',
            'label': row['label'],
            'replay_evidence': {'all_paths_replayed': label['replay_all_passed'],
                                'source_graph_unchanged': label['clone_isolation']['source_unchanged']}})
    return out


def contract_shape(method, objective):
    """Add the unified contract's snake_case fields on top of online_v22.method_row's camelCase ones (both kept)."""
    method['objective'] = objective
    method['expected_return'] = method['expectedReturn']
    method['goal_probability'] = method['goalProbability']
    method['replay_valid'] = method['replayValid']
    method['evaluator'] = 'exact_expectation_same_environment'
    return method


def route_entries(graph, env, methods):
    """source_id/target_id are optional additions so a graph view can map a step onto real nodes."""
    out = []
    for key, method in methods.items():
        out.append({'method': key, 'hops': method['routeHops'],
                    'steps': [{'action_id': step['actionId'], 'type': step['type'], 'capability': step.get('capability'),
                              'source_id': step.get('source'), 'target_id': step.get('target'),
                              'source_name': step['sourceName'], 'target_name': step['targetName']}
                             for step in method['route']]})
    return out


# ------------------------------------------------------------------------------------------------ method comparison
def run_methods(cfg, env, qf, seeds, progress, *, deadline=None):
    """Only called once the gate has passed. Every method is scored by the same exact evaluator on `env`."""
    hp = qf['q_learning']
    methods = {}
    static = pol.static_dijkstra_path(env)
    for key, label, result in (('dijkstra', 'Dijkstra tĩnh', static),):
        path = result.get('path') if result.get('status') == 'found' else None
        choose, ctx0, advance = static_controller(env, path)
        t0 = perf_counter()
        profile = exact_profile(env, choose, ctx0, advance)
        route, ok = nominal_route(env, choose, ctx0, advance)
        methods[key] = contract_shape(method_row(env.G, env, label, 'baseline', profile, route, ok, perf_counter() - t0),
                                      'minimize_static_additive_cost')
    choose = replan_controller(env)
    t0 = perf_counter()
    profile = exact_profile(env, choose)
    route, ok = nominal_route(env, choose)
    methods['replanning_dijkstra'] = contract_shape(
        method_row(env.G, env, 'Dijkstra lập lại kế hoạch', 'baseline', profile, route, ok, perf_counter() - t0),
        'minimize_expected_cost_replanning_on_every_decision')

    dp_deadline = perf_counter() + 120
    if deadline is not None:dp_deadline = min(dp_deadline, deadline)
    dp = ag.solve_with_action_values(env, deadline=dp_deadline)
    ref = tu.Reference(env, dp, ag)
    dp_choose = lambda state, ctx: ref.dp_choose(state)  # noqa: E731
    t0 = perf_counter()
    profile = exact_profile(env, dp_choose)
    route, ok = nominal_route(env, dp_choose)
    methods['exact_dp'] = contract_shape(
        method_row(env.G, env, 'DP chính xác (oracle / cận trên)', 'oracle', profile, route, ok, perf_counter() - t0),
        'upper_bound_not_a_baseline')

    rows, q_profiles, routes = [], [], {}
    t0 = perf_counter()
    for i, seed in enumerate(seeds):
        if _expired(deadline):
            raise AnalysisError('timeout', 'Hết ngân sách workflow trước seed tiếp theo; so sánh chưa hoàn tất.', 504)
        q_table, training = capstone_evidence.train_with_diagnostics(env, seed, hp)
        rows.append(tu.evaluate_seed(ref, q_table, training, seed))
        q_choose = pilot.q_chooser(env, q_table)
        q_profiles.append(exact_profile(env, lambda s, c, _q=q_choose: _q(s)))
        route, _ = nominal_route(env, lambda s, c, _q=q_choose: _q(s))
        routes.setdefault(tuple(route), []).append(seed)
        progress('Huấn luyện Q-learning (cấu hình Candidate C)', 0.5 + 0.35 * (i + 1) / len(seeds))
    mean_profile = tuple(statistics.fmean(p[i] for p in q_profiles) for i in range(5))
    modal_route, modal_seeds = max(routes.items(), key=lambda kv: len(kv[1]))
    methods['q_learning'] = contract_shape(method_row(
        env.G, env, 'Q-learning (Candidate C, 10.000 episode/seed)', 'learner', mean_profile, list(modal_route),
        all(r['nominal_replay']['valid'] and r['nominal_replay']['goal'] for r in rows), (perf_counter() - t0) / len(seeds)),
        'maximize_discounted_state_dependent_return')
    methods['q_learning']['qOverDp'] = f(statistics.fmean(r['q_over_dp'] for r in rows))
    methods['q_learning']['seedValues'] = [{'seed': r['seed'], 'expectedReturn': f(r['exact_q_value']),
                                            'qOverDp': f(r['q_over_dp']), 'replayValid': bool(r['nominal_replay']['valid']),
                                            'episodes': r['episodes'], 'firstSuccessEpisode': r['first_success_episode'],
                                            'trainingSuccessRate': f(r['training_success_rate']),
                                            'qTableSize': r['q_table_size'], 'trainingSeconds': f(r['training_seconds']),
                                            'meanReturnFinal100': f(r['mean_return_final_100']),
                                            'successRateFinal100': f(r['success_rate_final_100']),
                                            'rewardCurve': r['reward_curve'], 'convergence': r['convergence']}
                                           for r in rows]
    statuses = [r['convergence']['status'] for r in rows]
    methods['q_learning']['convergence'] = {
        'status': 'stability_observed_all_seeds' if statuses and all(s == 'stability_observed' for s in statuses)
        else 'stability_not_observed_all_seeds',
        'claim': 'exploratory_reward_stability_not_proof_of_q_convergence',
        'seed_count': len(rows), 'stable_seed_count': sum(s == 'stability_observed' for s in statuses)}

    wtl = {}
    for key, ref_value in (('dijkstra', ref.v_static), ('replanning_dijkstra', ref.v_replan)):
        diffs = [r['exact_q_value'] - ref_value for r in rows]
        wtl[key] = {'win': sum(d > 1e-9 for d in diffs), 'tie': sum(abs(d) <= 1e-9 for d in diffs),
                    'loss': sum(d < -1e-9 for d in diffs), 'seeds': len(diffs)}
    return methods, wtl


# ------------------------------------------------------------------------------------------------ main
def _remaining(deadline):
    return None if deadline is None else deadline - perf_counter()


def _expired(deadline):
    return deadline is not None and perf_counter() >= deadline


def analyze(request, graph, actions, config, progress=lambda phase, fraction: None, run_id=None, *,
            evidence=None, deadline=None, timings=None, limits=None):
    """`evidence` (task_evidence, built in-process by the auto workflow) lets complete selector results be reused;
    `deadline` (absolute perf_counter) is the workflow's remaining budget; `timings` collects spans and call counts;
    `limits` (deep profile only: max_states / max_seconds / max_raw_paths) is passed explicitly to this task's own
    enumeration, counterfactual labelling and gate instead of the module defaults, which are never mutated.
    All four default to None, which is exactly the previous behaviour (manual flow, other callers)."""
    from rladpath.experiment_v2 import task_evidence
    record = timings if timings is not None else {}
    spans = record.setdefault('spans', {})
    calls = record.setdefault('calls', {'enumerate_minimal_paths': 0, 'label_task': 0, 'audit_task22': 0})
    entry, target = request['entry'], request['target']
    goal_mode, horizon = request.get('goalMode', 'OBJECT_CONTROL'), int(request.get('horizon', 8))
    dataset_id = request.get('datasetId', config.get('dataset_id', 'unknown'))
    if goal_mode not in GOAL_MODES:
        raise AnalysisError('bad_goal_mode', f'goal_mode không được hỗ trợ: {goal_mode}')
    if entry not in graph or target not in graph or entry == target:
        raise AnalysisError('bad_endpoints', 'Entry và target phải là hai đối tượng khác nhau trong graph.')
    name = lambda n: graph.nodes[n].get('name', n)  # noqa: E731
    policy = training_policy(config, actions)  # decided before anything runs; a caller cannot ask for training
    dataset_view = {'dataset_id': dataset_id, 'entry': entry, 'entry_name': name(entry), 'target': target,
                    'target_name': name(target), 'goal_mode': goal_mode, 'horizon': horizon,
                    'action_model_version': 'a3-capabilities-v2', 'dataset_role': policy['dataset_role']}

    progress('Kiểm tra cấu hình đã khóa', 0.02)
    t0 = perf_counter()
    integrity, qf, seeds = verify_frozen()
    spans['verify_frozen'] = round(perf_counter() - t0, 3)

    task = {'entry': entry, 'target': target, 'goal_mode': goal_mode, 'horizon': horizon}
    t0 = perf_counter()
    if evidence is None:
        parts, refused = {}, {'all': 'no_evidence'}
    else:
        parts, refused = task_evidence.reusable(evidence, task_evidence.identity(graph, actions, task))
    spans['evidence_check'] = round(perf_counter() - t0, 3)
    record['reuse'] = {'reused': sorted(parts), 'refused': refused}

    def make_base(slice_count):
        summary = {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions)}
        if slice_count is not None:  # unknown when no enumeration ran: absent, never null or 0
            summary['slice_actions'] = slice_count
        return {'contract_version': CONTRACT_VERSION, 'run_id': run_id or 'local', 'integrity': integrity,
                'task_status': 'selected',
                'dataset': dataset_view, 'graph_summary': summary,
                'limitations': LIMITATIONS, 'artifact_manifest': {'result_path': None, 'config_files': {
                    'risk_freeze': 'configs/v2_2_risk_freeze.yaml', 'q_freeze': 'configs/v2_2_q_config_frozen_v1.yaml',
                    'environment': 'configs/v2_2.yaml'}}}

    def not_concluded(base, reason, not_trained_reason, choke_points=()):
        """Inconclusive: never unreachable, never complete, never trained. Every choke-point entry keeps its own
        status (an incomplete one carries no exact reduction), but the overall status says it did not finish."""
        progress('Hoàn tất', 1.0)
        return {**base, 'analysis_level': 'inconclusive', 'ground_truth_status': 'inconclusive',
                'comparison_status': 'inconclusive', 'routes': [], 'adaptive_gate': {
                    'pass': None, 'status': 'inconclusive', 'reasons': [reason], 'uses_q_table_or_outcomes': False},
                'methods': {}, 'choke_points': list(choke_points),
                'training_summary': {'trained': False, 'not_trained_reason': not_trained_reason}}

    def out_of_time(stage, base, choke_points=()):
        """The workflow budget ran out before `stage`."""
        record['deadline_hit_before'] = stage
        return not_concluded(base, f'Hết ngân sách thời gian của workflow trước bước "{stage}"; '
                                   'chưa đủ bằng chứng để kết luận.', 'workflow_deadline', choke_points)

    progress('Liệt kê đường thành công chính xác', 0.08)
    plain = AttackPathEnv(graph, actions, entry, target, horizon, goal_mode, action_model_version='a3-capabilities-v2')
    t0 = perf_counter()
    if 'enumeration' in parts:
        enumeration = parts['enumeration']
    elif _expired(deadline):
        return out_of_time('enumeration', make_base(None))
    else:
        enumeration = (gt.enumerate_minimal_paths(plain, limits, use_slice=True) if deadline is None
                       else gt.enumerate_minimal_paths(plain, limits, use_slice=True, deadline=deadline))
        calls['enumerate_minimal_paths'] += 1
    spans['enumeration'] = round(perf_counter() - t0, 3)

    base = make_base(enumeration.get('slice_action_count'))

    if enumeration['status'] not in ('complete_reachable', 'complete_unreachable'):
        progress('Hoàn tất', 1.0)
        return {**base, 'analysis_level': 'inconclusive', 'ground_truth_status': 'inconclusive',
                'comparison_status': 'inconclusive', 'routes': [], 'adaptive_gate': {
                    'pass': None, 'status': 'not_evaluated', 'reasons': [f"Liệt kê đường hết ngân sách trước khi kết luận ({enumeration['status']})."],
                    'uses_q_table_or_outcomes': False},
                'methods': {}, 'choke_points': [],
                'training_summary': {'trained': False, 'not_trained_reason': 'search_inconclusive'}}
    if enumeration['status'] == 'complete_unreachable':
        progress('Hoàn tất', 1.0)
        return {**base, 'analysis_level': 'unreachable', 'ground_truth_status': 'complete',
                'comparison_status': 'not_run', 'routes': [], 'adaptive_gate': {
                    'pass': None, 'status': 'not_evaluated', 'reasons': [f'Liệt kê đường hoàn tất: không có đường tới đích trong horizon {horizon}.'],
                    'uses_q_table_or_outcomes': False},
                'methods': {}, 'choke_points': [],
                'training_summary': {'trained': False, 'not_trained_reason': 'target_unreachable'}}

    progress('Kiểm chứng choke point phản thực tế', 0.2)
    t0 = perf_counter()
    if 'label' in parts:
        label = parts['label']
    elif _expired(deadline):
        return out_of_time('counterfactual_labelling', base)
    else:
        # One absolute deadline shared by the base search and every counterfactual removal (amendment A1).
        label = gt.label_task(plain, use_slice=True, **(limits or {}),
                              **({} if deadline is None else {'deadline': deadline}))
        calls['label_task'] += 1
    spans['counterfactual_labelling'] = round(perf_counter() - t0, 3)
    choke_points = choke_point_entries(label, graph, entry)
    if not task_evidence.label_complete(label):
        # A removal search that did not finish leaves the ground truth incomplete as a whole: no "complete" status,
        # no choke-point verdict from partial evidence, and therefore no gate verdict or training either.
        record['ground_truth_incomplete'] = True
        return not_concluded(base, 'Ground truth phản thực tế chưa hoàn tất (có counterfactual chưa kết thúc); '
                                   'chưa đủ bằng chứng để kết luận nút thắt hay so sánh phương pháp.',
                             'ground_truth_inconclusive', choke_points)

    progress('Cổng cơ hội thích ứng (exact, không đọc Q-table)', 0.35)
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    task = {'entry': entry, 'target': target, 'horizon': horizon, 'goal_mode': goal_mode, 'task_id': run_id or 'unified'}
    t0 = perf_counter()
    if 'audit' in parts:
        audit = parts['audit']
    elif _expired(deadline):
        return out_of_time('adaptive_gate', base, [c for c in choke_points if c.get('ground_truth_status') == 'complete'])
    else:
        left = float('inf') if deadline is None else _remaining(deadline)
        if limits is None:
            states, enum_cap, dp_cap = cfg['tasks']['screen_max_states'], 30.0, 120.0
        else:
            states, enum_cap, dp_cap = int(limits['max_states']), float(limits['max_seconds']), float(limits['max_seconds'])
        bounded = {} if deadline is None and limits is None else {
            'limits': {'max_states': states, 'max_seconds': max(0.001, min(enum_cap, left)), 'max_raw_paths': states},
            'deadline_seconds': max(0.001, min(dp_cap, left)),
            **({} if deadline is None else {'deadline': deadline})}
        try:
            audit = v22.audit_task22(cfg, table, p_max, graph, actions, task, dataset_id, **bounded)
        except ValueError as error:
            raise AnalysisError('missing_action_types', f'Action catalog có loại hành động chưa có tham số V2.2: {error}') from error
        calls['audit_task22'] += 1
    spans['adaptive_gate'] = round(perf_counter() - t0, 3)
    if not task_evidence.audit_complete(audit):
        # The gate's own enumeration or DP was cut off: that is "unknown", not "not eligible".
        record['gate_incomplete'] = True
        return not_concluded(base, 'Cổng cơ hội thích ứng chưa hoàn tất '
                                   f"({audit.get('rejection_reason') or audit.get('enumeration_status')}); "
                                   'không kết luận và không huấn luyện.', 'adaptive_gate_inconclusive', choke_points)
    gate_pass = bool(audit['eligible_primary'] or audit['eligible_secondary'])
    gate = {'pass': gate_pass, 'reasons': [] if gate_pass else [audit['rejection_reason'] or 'adaptive_gate_not_eligible'],
            'adaptive_value_gap': f(audit['adaptive_value_gap']), 'min_adaptive_value_gap': ag.MIN_ADAPTIVE_VALUE_GAP,
            'policy_switch_states': audit['policy_switch_states'] or 0, 'uses_q_table_or_outcomes': False}

    env = v22.make_env22(cfg, table, p_max, graph, actions, task)
    hop_route = pol.static_hop_path(env)
    reachability_route = [] if hop_route.get('status') != 'found' else [{
        'method': 'shortest_hops', 'hops': len(hop_route['path']),
        'steps': [{'action_id': aid, 'type': env.actions_dict[aid]['type'], 'capability': env.actions_dict[aid].get('capability'),
                  'source_id': env.actions_dict[aid]['source'], 'target_id': env.actions_dict[aid]['target'],
                  'source_name': name(env.actions_dict[aid]['source']), 'target_name': name(env.actions_dict[aid]['target'])}
                 for aid in hop_route['path']]}]

    # Evidence that needs no training is produced for every reachable task.
    capstone = {'risk_matrix': capstone_evidence.risk_matrix(actions, table),
                'remediation_analysis': capstone_evidence.remediation_evidence(label, choke_points)}

    # The two gates that must both open before any Q-learning runs: the dataset policy (A3 and empty catalogs are
    # never trained in the unified flow) and the exact adaptive-opportunity gate.
    if not (policy['may_train'] and gate_pass):
        progress('Hoàn tất', 1.0)
        return {**base, 'analysis_level': 'path_and_choke_point', 'ground_truth_status': 'complete',
                'comparison_status': 'not_eligible', 'routes': reachability_route, 'adaptive_gate': gate,
                'methods': {}, 'choke_points': choke_points,
                'training_summary': {'trained': False,
                                     'not_trained_reason': policy['not_trained_reason'] or 'adaptive_gate_not_passed'},
                **capstone}

    if _expired(deadline):
        return out_of_time('method_comparison', base, [c for c in choke_points if c.get('ground_truth_status') == 'complete'])
    progress('So sánh phương pháp (Q-learning, Dijkstra)', 0.5)
    t0 = perf_counter()
    methods, wtl = run_methods(cfg, env, qf, seeds, progress, deadline=deadline)
    spans['methods_and_training'] = round(perf_counter() - t0, 3)
    progress('Hoàn tất', 1.0)
    return {**base, 'analysis_level': 'adaptive_comparison', 'ground_truth_status': 'complete',
            'comparison_status': 'eligible', 'routes': route_entries(graph, env, methods),
            'adaptive_gate': gate, 'methods': methods, 'win_tie_loss': wtl,
            'choke_points': choke_points, 'training_summary': {'trained': True}, **capstone}


def main(argv=None):
    """Worker process entry: python -m rladpath.experiment_v2.unified_v22 REQUEST.json OUTPUT_DIR"""
    started = perf_counter()
    deadline = started + MANUAL_TIMEOUT_SECONDS
    argv = argv or sys.argv[1:]
    request = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    out_dir = Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)

    def progress(phase, fraction):
        try:
            write_atomic(out_dir / 'progress.json', json.dumps({'phase': phase, 'label': phase,
                'stage': MANUAL_PHASES.get(phase, 'building_graph'), 'fraction': fraction}))
        except OSError:
            pass

    try:
        progress('Dựng graph và danh mục hành động', 0.0)
        config, graph, actions = load_graph(request['configPath'], request['root'])
        timings = {'graph_loading_seconds': round(perf_counter() - started, 3)}
        result = analyze(request, graph, actions, config, progress, run_id=out_dir.name,
                         deadline=deadline, timings=timings)
        result['workflow'] = {'workflow_version': 'manual-analysis-workflow-v1', 'mode': 'manual',
                              'elapsed_seconds': round(perf_counter() - started, 3)}
        write_atomic(out_dir / 'timing.json', json.dumps(timings))
        result['artifact_manifest']['result_path'] = f'outputs/v2_2/api_jobs/{out_dir.name}/result.json'
        write_atomic(out_dir / 'result.json', json.dumps(result, default=str))
        return 0
    except AnalysisError as error:
        write_atomic(out_dir / 'error.json', json.dumps({'code': error.code, 'message': error.message, 'http': error.http}))
        return 2
    except Exception as error:  # noqa: BLE001 - reported to the caller, never swallowed silently
        write_atomic(out_dir / 'error.json', json.dumps({'code': 'internal_error', 'message': f'{type(error).__name__}: {error}',
                                                         'trace': traceback.format_exc()[-1500:], 'http': 500}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
