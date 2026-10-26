"""V2.2 Controlled analysis for the web demo.

Runs one registered controlled task with the FROZEN V2.2 configuration only: SecurityAwareEnvV22, the frozen risk table, the
Candidate-C Q-learning configuration, the locked training seeds, and exact expected-value evaluation for every method (Q-learning,
BFS, static Dijkstra, replanning Dijkstra, exact DP oracle) in the same environment. Nothing here changes a frozen file; the
only inputs a caller chooses are the dataset and the task id.

Run as a worker process:  python -m rladpath.experiment_v2.online_v22 REQUEST.json OUTPUT_DIR
"""
from __future__ import annotations

import json
import statistics
import sys
import traceback
from pathlib import Path
from time import perf_counter

import yaml

from rladpath.data.dataset_config import load_dataset_config
from rladpath.data.loader import load_dataset
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import choke as ck
from rladpath.experiment_v2 import controlled_v22 as reg
from rladpath.experiment_v2 import freeze_v22, qfreeze_v22, v21_plan, v22
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import policies as pol
from rladpath.experiment_v2 import tuning_v22 as tu
from rladpath.experiment_v2.online import AnalysisError, write_atomic
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates

ROOT = reg.ROOT
AMENDMENT = ROOT / 'configs/v2_2_pilot_gate_amendment_v1.yaml'
EXTENSION_PLAN = ROOT / 'configs/v2_2_structural_extension_plan_v1.yaml'
SCOPE_NOTICE = ('Mô hình hóa trên graph tổng hợp có kiểm soát (adsynth_derived_controlled); xác suất là giả định thiết kế, chưa hiệu chuẩn. '
                'Không thực thi gì trên Active Directory và không tạo khuyến nghị thay đổi hệ thống.')
LIMITATIONS = [
    'Graph là overlay topology tổng hợp dựng trên ADSynth, không phải dữ liệu thực nghiệm.',
    'Mọi xác suất thành công/phát hiện là giả định thiết kế (calibrated = false), không đo từ một SOC thật.',
    'DP chính xác là oracle (cận trên), không phải đối thủ mà Q-learning phải thắng.',
    'Kết luận là theo cấu trúc (cluster), không theo từng lần chạy hay từng bản sao graph.',
    'Hệ thống xếp hạng choke point; không tạo remediation và không thay đổi thư mục thật.',
]
TIE = 1e-9
APPLIED_CLAIMS = {'role': 'applied', 'policyClaimAllowed': False, 'policyIsDiagnosticOnly': False, 'chokePointClaimAllowed': False,
                  'note': 'Áp dụng cấu hình V2.2 lên dữ liệu của bạn: số liệu mô tả đúng bài toán này, không phải kết luận benchmark.'}


# ------------------------------------------------------------------------------------------------ exact evaluation
def exact_profile(env, choose, ctx0=None, advance=None):
    """Exact expectations of one policy: (value, P(goal), P(blocked), E[detections], E[steps]). No sampling.

    `choose(state, ctx)` picks the action (None = abandon); `advance(ctx, action, success)` updates the policy's own memory
    (used by the static-path policies; memoryless policies pass ctx=None).
    """
    memo = {}

    def value(state, ctx):
        key = (env.decision_key(state), ctx)
        if key in memo:
            return memo[key]
        action_id = choose(state, ctx)
        if action_id is None or action_id not in env.legal_actions(state):
            memo[key] = (env.abandon(state)[0], 0.0, 0.0, 0.0, 0.0)
            return memo[key]
        total = goal = blocked = detections = steps = 0.0
        for probability, success, detected in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, info = env.outcome(state, action_id, success, detected)
            hit = 1.0 if detected else 0.0
            if done:
                total += probability * reward
                goal += probability * (1.0 if info['is_goal'] else 0.0)
                blocked += probability * (1.0 if info['blocked'] else 0.0)
                detections += probability * hit
                steps += probability
            else:
                v, g, b, d, s = value(nxt, advance(ctx, action_id, success) if advance else None)
                total += probability * (reward + v)
                goal += probability * g
                blocked += probability * b
                detections += probability * (hit + d)
                steps += probability * (1.0 + s)
        memo[key] = (total, goal, blocked, detections, steps)
        return memo[key]

    return value(env.initial_state(), ctx0)


def static_controller(env, path):
    """StaticPath semantics: follow the list, retry a retryable failure, stop after a non-retryable one."""
    path = list(path or [])

    def choose(state, ctx):
        index, stopped = ctx
        return path[index] if (not stopped and index < len(path)) else None

    def advance(ctx, action_id, success):
        index, _ = ctx
        return (index + 1, False) if success else (index, not env.get_action_params(action_id).retryable)

    return choose, (0, not path), advance


def nominal_route(env, choose, ctx0=None, advance=None):
    """Actions the policy takes when every action succeeds unnoticed (deterministic; for display and replay)."""
    state, ctx, route = env.initial_state(), ctx0, []
    for _ in range(env.max_steps):
        action_id = choose(state, ctx)
        if action_id is None or action_id not in env.legal_actions(state):
            return route, False
        route.append(action_id)
        state, _, done, info = env.outcome(state, action_id, True, False)
        ctx = advance(ctx, action_id, True) if advance else None
        if done:
            return route, bool(info['is_goal'])
    return route, False


def replan_controller(env):
    cache = {}

    def choose(state, ctx):
        key = (env.decision_key(state), state.alert_level)
        if key not in cache:
            cache[key] = pol.dijkstra_first_action(env, state, 1.0, 1.0, True)
        return cache[key]
    return choose


def f(x):
    return None if x is None else round(float(x), 6)


# ------------------------------------------------------------------------------------------------ views
def step_view(graph, env, action_id):
    action = env.actions_dict[action_id]
    params = env.get_action_params(action_id)
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    return {'actionId': action_id, 'type': action['type'], 'capability': action.get('capability'), 'source': action.get('source'),
            'sourceName': name(action.get('source')), 'target': action.get('target'), 'targetName': name(action.get('target')),
            'pSuccess': f(params.success_probability), 'pDetect': f(params.detection_probability),
            'effort': f(params.effort_cost), 'alertIncrement': params.alert_increment}


def method_row(graph, env, label, role, profile, route, replay_ok, seconds, extra=None):
    value, goal, blocked, detections, steps = profile
    return {'label': label, 'role': role, 'expectedReturn': f(value), 'goalProbability': f(goal), 'blockedProbability': f(blocked),
            'modeledDetections': f(detections), 'expectedSteps': f(steps), 'routeHops': len(route),
            'route': [step_view(graph, env, a) for a in route], 'replayValid': bool(replay_ok), 'evaluationSeconds': f(seconds),
            **(extra or {})}


# ------------------------------------------------------------------------------------------------ choke point
class ChooserPolicy(pol.Policy):
    """Frozen greedy Q-policy with the deterministic fallback (first legal action by id) as a simulator policy."""
    name = 'q_learning'

    def __init__(self, env, q_table):
        self.choose = pilot.q_chooser(env, q_table)

    def act(self, state):
        return self.choose(state)


def _non_entry(ranking, entry, target):
    kept = [r for r in ranking if r['identity']['target'] != target and r['identity']['source'] != entry]
    return [{**r, 'rank': i} for i, r in enumerate(kept, 1)]


def choke_compare(cfg, graph, actions, env, task, hp, seeds, rollout_episodes, progress):
    """Mirrors scripts/run_v22_extension.py::choke_stage (same primitives, same seeds); rankings are recomputed, never copied."""
    plain = AttackPathEnv(graph, env.actions_dict, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                          action_model_version='a3-capabilities-v2')
    label = gt.label_task(plain, max_states=30000, max_seconds=30, max_raw_paths=30000)
    if label['ground_truth_status'] != 'complete':
        return {'groundTruthStatus': label['ground_truth_status'], 'methods': {}, 'note': 'Ground truth chính xác chưa hoàn tất; '
                'không xếp hạng.'}
    candidates = {c['identity']['key']: c for c in label['candidates']}
    positives = {k for k in ck.positives_from_label(label) if candidates[k]['identity']['source'] != task['entry']}
    universe = {k for k, c in candidates.items() if c['scope'] == gt.INTERNAL and c['identity']['subtype'] == 'permission_dependency'
                and c['identity']['source'] != task['entry']}
    episode_seeds = [cfg['tasks']['selection_seed'] * 100 + i for i in range(rollout_episodes)]
    per_seed, parts = [], []
    for i, seed in enumerate(seeds):
        q_table, _ = tu.train(env, seed, hp)
        evidence = ck.rollout_evidence(env, ChooserPolicy(env, q_table), episode_seeds)
        parts.append(evidence)
        ranking = _non_entry(ck.ranking_from_evidence(env.base_env, evidence), task['entry'], task['target'])
        per_seed.append({'seed': seed, 'top1': ranking[0]['key'] if ranking else None, 'metrics': ck.score_ranking(ranking, positives),
                         'successfulRolloutPaths': len(evidence)})
        progress('Xếp hạng choke point', 0.72 + 0.1 * (i + 1) / len(seeds))
    merged = {}
    for part in parts:
        for item in part:
            merged[tuple(item['actions'])] = merged.get(tuple(item['actions']), 0) + item['weight']
    merged = [{'actions': list(p), 'weight': w} for p, w in sorted(merged.items())]
    rankings = {'q_learning': _non_entry(ck.ranking_from_evidence(env.base_env, merged), task['entry'], task['target'])}
    try:
        dp = pol.exact_dp(env, 300000, deadline=perf_counter() + 90)
        rankings['dp_policy'] = _non_entry(ck.ranking_from_evidence(
            env.base_env, ck.rollout_evidence(env, pol.TablePolicy(env, dp['table']), episode_seeds)), task['entry'], task['target'])
    except pol.TooLarge:
        if task['task_id'] != 'applied':
            raise  # a registered task must always have its oracle

    for name, path in (('bfs', pol.static_bfs_path(env).get('path')), ('static_dijkstra', pol.static_dijkstra_path(env).get('path'))):
        rankings[name] = _non_entry(ck.ranking_from_evidence(env.base_env, [{'actions': path, 'weight': 1}] if path else []),
                                    task['entry'], task['target'])
    names = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731

    def top(rows):
        out = []
        for r in rows[:5]:
            ident = r['identity']
            out.append({'rank': r['rank'], 'key': r['key'], 'relation': ident['relation'], 'capability': ident['capability'],
                        'source': ident['source'], 'sourceName': names(ident['source']), 'target': ident['target'],
                        'targetName': names(ident['target']), 'score': f(r.get('score')), 'coverage': f(r.get('coverage')),
                        'groundTruthPositive': r['key'] in positives})
        return out

    methods = {}
    for name, rows in rankings.items():
        m = ck.score_ranking(rows, positives)
        methods[name] = {'metrics': {k: m.get(k) for k in ('returned', 'positives', 'first_positive_rank', 'hit_at_1', 'hit_at_3',
                                                           'recall_at_3', 'precision_at_3')},
                         'top': top(rows), 'candidateCount': len(rows)}
    top1 = [s['top1'] for s in per_seed]
    modal = max(set(top1), key=top1.count) if top1 else None
    return {'groundTruthStatus': 'complete', 'groundTruthDefinition':
            'Dependency nội bộ mà khi loại bỏ trên graph clone (counterfactual) mọi đường thành công tới mục tiêu đều bị chặn.',
            'positives': sorted(positives), 'positiveCount': len(positives), 'candidateUniverse': len(universe),
            'negatives': len(universe) - len(positives & universe),
            'rollout': {'episodes': rollout_episodes, 'trainingSeeds': list(seeds), 'replayChecked': True},
            'methods': methods,
            'seedStability': {'top1Agreement': f(top1.count(modal) / len(top1) if top1 else None),
                              'meanHitAt3': f(statistics.fmean(s['metrics'].get('hit_at_3', 0.0) for s in per_seed)),
                              'meanRecallAt3': f(statistics.fmean(s['metrics'].get('recall_at_3', 0.0) for s in per_seed))},
            'perSeed': [{'seed': s['seed'], 'top1': s['top1'], 'top1IsPositive': s['top1'] in positives,
                         'hitAt1': s['metrics'].get('hit_at_1'), 'hitAt3': s['metrics'].get('hit_at_3'),
                         'firstPositiveRank': s['metrics'].get('first_positive_rank')} for s in per_seed]}


# ------------------------------------------------------------------------------------------------ main analysis
APPLIED = 'V2.2_APPLIED'
APPLIED_SEED_SOURCE = {'plan': 'configs/v2_2_tuning_plan_v1.yaml', 'key': 'confirmation_training_seeds'}
APPLIED_GOALS = ('OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED', 'MEMBERSHIP_REACHED', 'TGS_ACQUIRED')
APPLIED_NOTE = ('Cấu hình V2.2 đã khóa được áp dụng lên dữ liệu bạn đã nạp với entry/target bạn chọn. Đây không phải benchmark controlled: '
                'không có ground truth đã đăng ký và không có kết luận so sánh phương pháp.')


def verify_frozen(group):
    """Fail closed: risk freeze, Q freeze, locked plans. Returns the evidence block and the locked training seeds."""
    try:
        freeze = freeze_v22.verify_freeze()
        qf = qfreeze_v22.verify_q_freeze()
        plan_path = ROOT / group['seed_source']['plan']
        if plan_path == EXTENSION_PLAN:
            plan = v21_plan.verify_plan(plan_path)
            plan_hash = plan['plan_sha256']
        else:
            plan = tu.load_locked(plan_path)
            plan_hash = plan['sha256']
        amendment = tu.load_locked(AMENDMENT)
    except (ValueError, OSError, KeyError, yaml.YAMLError) as error:
        raise AnalysisError('frozen_config_violated', f'Cấu hình V2.2 đã khóa không còn nguyên vẹn: {error}', 409)
    seeds = [int(s) for s in plan[group['seed_source']['key']]]
    return {'riskFreezeSha256': freeze['freeze_sha256'], 'qFreezeSha256': qf['sha256'], 'lockedPlanSha256': plan_hash,
            'lockedPlan': group['seed_source']['plan'], 'amendmentSha256': amendment['sha256']}, qf, amendment, plan, seeds


class NoOracleReference:
    """Stand-in for tu.Reference when the exact DP is too large: only the three baselines' exact values, no oracle, no switch states."""
    v_dp = None
    switches: dict = {}

    def __init__(self, v_bfs, v_static, v_replan):
        self.v_bfs, self.v_static, self.v_replan = v_bfs, v_static, v_replan


def discrimination(gap, switch_states):
    """Can this task separate the methods? Needs an adaptive value gap and states where the best action really changes."""
    reasons = []
    if gap < ag.MIN_ADAPTIVE_VALUE_GAP:
        reasons.append(f'Khoảng giá trị thích ứng DP − Dijkstra tĩnh = {gap:.3f} < {ag.MIN_ADAPTIVE_VALUE_GAP}.')
    if not switch_states:
        reasons.append('Không có trạng thái mà hành động tối ưu thay đổi theo mức cảnh báo/thất bại.')
    if reasons:
        reasons.append('Task không phân biệt được các phương pháp: không công bố phương pháp thắng.')
    return not reasons, reasons


def analyze(request, graph, actions, config, progress=lambda phase, fraction: None):
    started = perf_counter()
    registry = reg.load_registry()
    sha = reg.source_zip_sha256(config)
    group = reg.find_group(registry, sha)
    applied = 'taskId' not in request
    if applied:
        # Free task on any uploaded dataset: the same frozen V2.2 configuration, no registered ground truth, no benchmark claims.
        entry, target = request['entry'], request['target']
        goal_mode, horizon = request.get('goalMode', 'OBJECT_CONTROL'), int(request.get('horizon', 8))
        if goal_mode not in APPLIED_GOALS:
            raise AnalysisError('bad_goal_mode', f'goal_mode không được hỗ trợ: {goal_mode}')
        if entry not in graph or target not in graph or entry == target:
            raise AnalysisError('bad_endpoints', 'Entry và target phải là hai đối tượng khác nhau trong graph.')
        name = lambda n: graph.nodes[n].get('name', n)  # noqa: E731
        task = {'task_id': 'applied', 'entry': entry, 'entry_name': name(entry), 'target': target, 'target_name': name(target),
                'goal_mode': goal_mode, 'horizon': horizon, 'role': 'applied', 'choke_scope': True,
                'headline': 'Áp dụng cấu hình V2.2 lên dữ liệu đã nạp'}
        seed_group = {'seed_source': APPLIED_SEED_SOURCE}
    else:
        if group is None:
            raise AnalysisError('dataset_not_controlled_v22', 'Dataset không phải ZIP controlled V2.2 đã đăng ký; không chạy và không '
                                'chuyển sang R1/V2.')
        task = next((t for t in group['tasks'] if t['task_id'] == request['taskId']), None)
        if task is None:
            raise AnalysisError('task_not_in_dataset', f"Task {request['taskId']!r} không thuộc dataset này "
                                f"(hợp lệ: {', '.join(t['task_id'] for t in group['tasks'])}).")
        try:
            reg.check_graph(graph, task)
        except reg.ControlledError as error:
            raise AnalysisError(error.code, error.message) from error
        seed_group = group
    progress('Kiểm tra cấu hình đã khóa', 0.02)
    integrity, qf, amendment, plan, seeds = verify_frozen(seed_group)
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    spec = {'entry': task['entry'], 'target': task['target'], 'horizon': task['horizon'], 'goal_mode': task['goal_mode'],
            'task_id': task['task_id']}
    if applied:
        sliced = gt.dependency_slice(graph, actions, task['target'], task['goal_mode'])
        known = set(table['rows'])
        missing = sorted({(a['type'], a.get('capability')) for a in sliced.values()} - known)
        if missing:
            raise AnalysisError('missing_action_types', 'Action catalog có loại hành động chưa có tham số V2.2: '
                                + ', '.join(f'{t}/{c}' for t, c in missing))
    env = v22.make_env22(cfg, table, p_max, graph, actions, spec)
    if applied:
        reach = pol.static_bfs_path(env)
        if reach['status'] == 'unreachable':
            raise AnalysisError('goal_unreachable', f"Goal không tới được từ entry trong horizon {task['horizon']} "
                                f'(BFS đã duyệt hết, {len(env.actions_dict)} action liên quan). Hãy chọn entry khác.')
        if reach['status'] != 'found':
            raise AnalysisError('planner_inconclusive', 'BFS hết ngân sách trước khi kết luận; không coi là không tới được.')
    if not getattr(env, 'is_v22', False):
        raise AnalysisError('wrong_environment', 'Môi trường không phải SecurityAwareEnvV22.', 500)
    hp = qf['q_learning']
    timings = {}

    progress('Quy hoạch động chính xác (oracle)', 0.08)
    t0 = perf_counter()
    oracle_note = None
    try:
        dp = ag.solve_with_action_values(env, deadline=perf_counter() + 120)
        ref = tu.Reference(env, dp, ag)
    except pol.TooLarge as error:
        if not applied:
            raise AnalysisError('dp_too_large', f'DP chính xác vượt ngân sách: {error}', 413) from error
        dp = ref = None  # real data can be too large for the exact oracle: report that plainly instead of failing the whole run
        oracle_note = f'DP chính xác vượt ngân sách ({error}): bài toán này không có oracle / cận trên.'
    timings['exact_dp_and_baselines'] = perf_counter() - t0

    methods = {}
    progress('Đánh giá chính xác BFS và Dijkstra', 0.18)
    bfs = pol.static_bfs_path(env)
    static = pol.static_dijkstra_path(env)
    for key, label, result in (('bfs', 'BFS (ít hop nhất)', bfs), ('static_dijkstra', 'Dijkstra tĩnh', static)):
        path = result.get('path') if result.get('status') == 'found' else None
        choose, ctx0, advance = static_controller(env, path)
        t0 = perf_counter()
        profile = exact_profile(env, choose, ctx0, advance)
        route, ok = nominal_route(env, choose, ctx0, advance)
        methods[key] = method_row(graph, env, label, 'baseline', profile, route, ok, perf_counter() - t0)
    choose = replan_controller(env)
    t0 = perf_counter()
    profile = exact_profile(env, choose)
    route, ok = nominal_route(env, choose)
    methods['replanning_dijkstra'] = method_row(graph, env, 'Dijkstra lập lại kế hoạch', 'baseline', profile, route, ok,
                                                perf_counter() - t0)
    if ref is not None:
        dp_choose = lambda state, ctx: ref.dp_choose(state)  # noqa: E731
        t0 = perf_counter()
        profile = exact_profile(env, dp_choose)
        route, ok = nominal_route(env, dp_choose)
        methods['exact_dp'] = method_row(graph, env, 'DP chính xác (oracle / cận trên)', 'oracle', profile, route, ok, perf_counter() - t0)
        checks = {'bfs': (methods['bfs']['expectedReturn'], ref.v_bfs), 'static_dijkstra': (methods['static_dijkstra']['expectedReturn'], ref.v_static),
                  'replanning_dijkstra': (methods['replanning_dijkstra']['expectedReturn'], ref.v_replan),
                  'exact_dp': (methods['exact_dp']['expectedReturn'], ref.v_dp)}
        mismatch = {k: abs(a - b) for k, (a, b) in checks.items() if abs(a - b) > 1e-4}
        if mismatch:
            raise AnalysisError('evaluator_mismatch', f'Evaluator chung không khớp giá trị chính xác tham chiếu: {mismatch}', 500)
    else:  # no oracle: the baselines' exact values come from the same evaluator
        ref = NoOracleReference(methods['bfs']['expectedReturn'], methods['static_dijkstra']['expectedReturn'],
                                methods['replanning_dijkstra']['expectedReturn'])

    rows, q_profiles, routes = [], [], {}
    progress('Huấn luyện Q-learning (cấu hình Candidate C)', 0.25)
    t0 = perf_counter()
    for i, seed in enumerate(seeds):
        q_table, training = tu.train(env, seed, hp)
        if dp is not None:
            rows.append(tu.evaluate_seed(ref, q_table, training, seed))
        else:
            chooser = pilot.q_chooser(env, q_table)
            exact = exact_profile(env, lambda s, c, _q=chooser: _q(s))
            rows.append({'seed': seed, 'exact_q_value': exact[0], 'q_over_dp': None, 'goal_probability_q': exact[1],
                         'nominal_replay': pilot.nominal_replay(env, chooser), 'invalid_actions': 0, 'fallback_occupancy_mass': None,
                         'training_seconds': training['training_seconds'], 'episodes': training['episodes']})
        q_choose = pilot.q_chooser(env, q_table)
        q_profiles.append(exact_profile(env, lambda s, c, _q=q_choose: _q(s)))
        route, _ = nominal_route(env, lambda s, c, _q=q_choose: _q(s))
        routes.setdefault(tuple(route), []).append(seed)
        progress('Huấn luyện Q-learning (cấu hình Candidate C)', 0.25 + 0.45 * (i + 1) / len(seeds))
    timings['q_training_and_evaluation'] = perf_counter() - t0
    mean_profile = tuple(statistics.fmean(p[i] for p in q_profiles) for i in range(5))
    modal_route, modal_seeds = max(routes.items(), key=lambda kv: len(kv[1]))
    methods['q_learning'] = method_row(
        graph, env, 'Q-learning (Candidate C, 10.000 episode/seed)', 'learner', mean_profile, list(modal_route),
        all(r['nominal_replay']['valid'] and r['nominal_replay']['goal'] for r in rows), timings['q_training_and_evaluation'] / len(seeds),
        {'qOverDp': f(statistics.fmean(r['q_over_dp'] for r in rows)) if dp is not None else None,
         'routeAgreement': {'seedsWithThisRoute': len(modal_seeds), 'seeds': len(seeds)},
         'seedValues': [{'seed': r['seed'], 'expectedReturn': f(r['exact_q_value']), 'qOverDp': f(r['q_over_dp']),
                         'goalProbability': f(r['goal_probability_q']), 'replayValid': bool(r['nominal_replay']['valid']),
                         'invalidActions': r['invalid_actions'], 'fallbackOccupancy': f(r['fallback_occupancy_mass']),
                         'trainingSeconds': f(r['training_seconds']), 'episodes': r['episodes']} for r in rows]})

    gate = tu.cluster_gate(rows, amendment) if dp is not None else {'pass': False, 'checks': {}, 'means': {}, 'worst_q_over_dp': None}
    wtl = {}
    for key, ref_value in (('bfs', ref.v_bfs), ('static_dijkstra', ref.v_static), ('replanning_dijkstra', ref.v_replan)):
        diffs = [r['exact_q_value'] - ref_value for r in rows]
        wtl[key] = {'win': sum(d > TIE for d in diffs), 'tie': sum(abs(d) <= TIE for d in diffs), 'loss': sum(d < -TIE for d in diffs),
                    'seeds': len(diffs), 'meanDifference': f(statistics.fmean(diffs))}
    if dp is not None:
        gap = ref.v_dp - ref.v_static
        discriminative, reasons = discrimination(gap, len(ref.switches))
    else:
        gap, discriminative = None, False
        reasons = [oracle_note, 'Không có oracle nên không đánh giá được Q/DP và không công bố phương pháp thắng.']
    claims = APPLIED_CLAIMS if applied else reg.claims_for(task)
    q_beats_all = all(w['win'] == w['seeds'] for w in wtl.values())
    if claims['policyClaimAllowed'] and gate['pass'] and discriminative and q_beats_all:
        policy_claim = 'q_beats_all_baselines_in_this_cluster'
    elif applied:
        policy_claim = 'applied_not_benchmark'
    elif claims['policyIsDiagnosticOnly']:
        policy_claim = 'diagnostic_only'
    else:
        policy_claim = 'not_claimed'

    choke = None
    if task['choke_scope']:
        progress('Xếp hạng choke point và ground truth phản thực tế', 0.72)
        t0 = perf_counter()
        choke = choke_compare(cfg, graph, actions, env, spec, hp, seeds, int(plan.get('choke_rollout_episodes', 3000)), progress)
        timings['choke_point'] = perf_counter() - t0
    choke_claim = 'not_applicable'
    if choke is not None:
        qm = (choke.get('methods') or {}).get('q_learning', {}).get('metrics', {})
        base_best = max([(choke.get('methods') or {}).get(n, {}).get('metrics', {}).get('hit_at_1') or 0.0
                         for n in ('bfs', 'static_dijkstra')] or [0.0])
        choke_claim = ('q_ranks_ground_truth_first_where_baselines_do_not'
                       if not applied and choke.get('groundTruthStatus') == 'complete' and (qm.get('hit_at_1') or 0.0) > base_best else 'not_claimed')

    progress('Hoàn tất', 1.0)
    return {
        'status': 'completed', 'evaluationContract': APPLIED if applied else reg.CONTRACT, 'contractCompatible': True,
        'scopeNotice': (APPLIED_NOTE + ' ' + SCOPE_NOTICE) if applied else SCOPE_NOTICE,
        'datasetClassification': ({'datasetClass': 'user_uploaded', 'synthetic': None, 'empirical': None, 'topologyOverlay': None,
                                   'purpose': 'applied_frozen_v2_2_configuration'} if applied else
                                  {'datasetClass': group['dataset_class'], 'synthetic': group['synthetic'],
                                   'empirical': group['empirical'], 'topologyOverlay': group['topology_overlay'],
                                   'purpose': group['purpose']}),
        'integrity': {'passed': True, 'sourceZipSha256': sha, 'registrySha256': registry['registry_sha256'],
                      'configSha256': freeze_v22.sha256_file(ROOT / 'configs/v2_2.yaml'),
                      'riskTableSha256': freeze_v22.sha256_file(ROOT / cfg['data']['action_table']),
                      'frozenEnvironment': 'SecurityAwareEnvV22', **integrity},
        'task': {'taskId': task['task_id'], 'entry': task['entry'], 'entryName': task['entry_name'], 'target': task['target'],
                 'targetName': task['target_name'], 'goalMode': task['goal_mode'], 'horizon': task['horizon'],
                 'demoRole': task['role'], 'headline': task['headline']},
        'sizes': {'sliceActions': len(env.actions_dict), 'catalogActions': len(actions), 'decisionStates': len(dp) if dp else None},
        'training': {'algorithm': 'q_learning', 'episodesPerSeed': hp['episodes'], 'seeds': seeds, 'exploration': hp['exploration'],
                     'candidate': qf['candidate'], 'configFrozen': True},
        'methods': methods,
        'policyComparison': {'evaluator': 'exact_expectation_same_environment', 'oracle': 'exact_dp',
                             'winTieLoss': wtl, 'qOverDpMean': f(statistics.fmean(r['q_over_dp'] for r in rows)) if dp is not None else None,
                             'qOverDpWorstSeed': f(min(r['q_over_dp'] for r in rows)) if dp is not None else None,
                             'exactValues': {'dp': f(ref.v_dp), 'staticDijkstra': f(ref.v_static), 'bfs': f(ref.v_bfs),
                                             'replanningDijkstra': f(ref.v_replan)}},
        'chokePointComparison': choke,
        'qualityGate': {'policyGate': {'pass': gate['pass'], 'checks': gate['checks'],
                                       'means': {k: f(v) for k, v in gate['means'].items()}, 'worstQOverDp': f(gate['worst_q_over_dp'])},
                        'commonEvaluator': True, 'discriminative': discriminative, 'adaptiveValueGap': f(gap),
                        'minAdaptiveValueGap': ag.MIN_ADAPTIVE_VALUE_GAP, 'policySwitchStates': len(ref.switches),
                        'oracleAvailable': dp is not None,
                        'reasons': reasons},
        'claimScope': {**claims, 'policyClaim': policy_claim, 'chokePointClaim': choke_claim,
                       'dpIsOracleNotBaseline': True, 'universalSuperiorityClaimed': False},
        'limitations': LIMITATIONS,
        'timingsSeconds': {k: round(v, 2) for k, v in timings.items()}, 'totalSeconds': round(perf_counter() - started, 2)}


def load_graph(config_path, root):
    config = load_dataset_config(config_path, Path(root))
    if config['action_model_version'] != 'a3-capabilities-v2':
        raise AnalysisError('wrong_action_model', 'V2.2 cần action model a3-capabilities-v2.')
    data = load_dataset(config['dataset_dir'], config['manifest'])
    graph = build_multigraph(data, action_model_version=config['action_model_version'])
    return config, graph, build_action_candidates(graph)


def main(argv=None):
    argv = argv or sys.argv[1:]
    request = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    out_dir = Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)

    def progress(phase, fraction):
        try:
            write_atomic(out_dir / 'progress.json', json.dumps({'phase': phase, 'fraction': fraction}))
        except OSError:
            pass

    try:
        config, graph, actions = load_graph(request['configPath'], request['root'])
        result = analyze(request, graph, actions, config, progress)
        write_atomic(out_dir / 'result.json', json.dumps(result, default=str))
        return 0
    except AnalysisError as error:
        write_atomic(out_dir / 'error.json', json.dumps({'code': error.code, 'message': error.message, 'http': error.http}))
        return 2
    except reg.ControlledError as error:
        write_atomic(out_dir / 'error.json', json.dumps({'code': error.code, 'message': error.message, 'http': error.http}))
        return 2
    except Exception as error:  # noqa: BLE001 - reported to the caller, never swallowed silently
        write_atomic(out_dir / 'error.json', json.dumps({'code': 'internal_error', 'message': f'{type(error).__name__}: {error}',
                                                         'trace': traceback.format_exc()[-1500:], 'http': 500}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
