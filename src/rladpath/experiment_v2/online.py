"""On-the-spot analysis for the web demo: build -> train Q-learning in place -> compare with BFS/Dijkstra/DP -> choke points.

The Q-table is keyed by the SIDs of the uploaded graph, so it is trained here for that graph (nothing is loaded from a frozen
checkpoint). Parameters come from the locked configs/v2.yaml. Everything is a modeled assumption; nothing here touches a
real directory, and removing a dependency is only used as an exact-enumeration label on a graph clone.

Run as a worker process:  python -m rladpath.experiment_v2.online REQUEST.json OUTPUT_DIR
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from time import perf_counter

from rladpath.actions.action_model import build_action_candidates
from rladpath.data.dataset_config import load_dataset_config
from rladpath.data.loader import load_dataset
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import choke as ck
from rladpath.evaluation import choke_point_predictor as pr
from rladpath.experiment_v2 import choke_run
from rladpath.experiment_v2 import policies as pol
from rladpath.experiment_v2.action_table import load_table
from rladpath.experiment_v2.context import ROOT as CODE_ROOT
from rladpath.experiment_v2.context import read_config
from rladpath.experiment_v2.env_v3 import SecurityAwareEnvV3
from rladpath.experiment_v2.lock import verify_lock
from rladpath.graph.capability_graph import build_multigraph

GOAL_MODES = ('OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED', 'MEMBERSHIP_REACHED', 'TGS_ACQUIRED')
MAX_SLICE_ACTIONS = 800
# Exact enumeration can take ~40 s on a 30k-action graph (its path post-processing is not time-limited), so it is opt-in
# and only started when this much of the time limit is still left.
GROUND_TRUTH_MIN_SECONDS = 60
SCOPE_NOTICE = ('Mô hình hóa: mọi xác suất và chi phí là giả định chưa hiệu chuẩn. Kết quả mô tả đồ thị đã nạp cho entry, '
                'đích và horizon đã chọn; không thực thi gì trên Active Directory và không phải khuyến nghị thay đổi hệ thống.')


class AnalysisError(Exception):
    def __init__(self, code: str, message: str, http: int = 422):
        super().__init__(message)
        self.code, self.message, self.http = code, message, http


def merged_table():
    cfg = read_config()
    table = load_table(CODE_ROOT / cfg['data']['action_table'])
    supplement = load_table(CODE_ROOT / 'configs/v2_action_risk_a3.yaml')
    if set(table['rows']) & set(supplement['rows']):
        raise AnalysisError('config_invalid', 'Bảng bổ sung A3 ghi đè hàng đã khóa', 500)
    return cfg, {**table, 'rows': {**table['rows'], **supplement['rows']}}


def load_graph(config_path, root):
    config = load_dataset_config(config_path, Path(root))
    data = load_dataset(config['dataset_dir'], config['manifest'])
    graph = build_multigraph(data, action_model_version=config['action_model_version'])
    return config, graph, build_action_candidates(graph)


def write_atomic(path: Path, text: str):
    """Write then rename, so a reader never sees a half-written file."""
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(text, encoding='utf-8')
    for attempt in range(200):  # Windows refuses to replace a file another process has open for reading; retry briefly
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(temporary, path)


def to_float(value):
    return None if value is None else round(float(value), 6)


def step_view(graph, env, table, action_id):
    action = env.actions_dict[action_id]
    params = env.get_action_params(action_id)
    row = table['rows'].get((action['type'], action.get('capability')), {})
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    return {'actionId': action_id, 'type': action['type'], 'capability': action.get('capability'),
            'source': action.get('source'), 'sourceName': name(action.get('source')),
            'target': action.get('target'), 'targetName': name(action.get('target')),
            'pSuccess': params.success_probability, 'pDetect': params.detection_probability, 'effort': params.effort_cost,
            'alertIncrement': params.alert_increment, 'mitre': row.get('mitre_technique'),
            'windowsEvent': row.get('windows_event_id')}


def intended_route(env, choose):
    """Route a policy intends to follow when every action succeeds unnoticed (deterministic, for display)."""
    state, route = env.initial_state(), []
    for _ in range(env.max_steps):
        if env.is_goal(state):
            break
        action_id = choose(state)
        if action_id is None or action_id not in env.legal_actions(state):
            break
        route.append(action_id)
        state, _, done, _ = env.outcome(state, action_id, True, False)
        if done:
            break
    return route


def q_choose(env, q_table):
    def choose(state):
        row = q_table.get(env.decision_key(state), {})
        legal = env.legal_actions(state)
        known = [a for a in legal if a in row]
        if not known:
            return None
        best = max(row[a] for a in known)
        return sorted(a for a in known if row[a] == best)[0]
    return choose


def metrics(result):
    n = result['episodes']
    sd = statistics.pstdev(result['returns']) if n > 1 else 0.0
    return {'meanReturn': to_float(result['mean_return']), 'se': to_float(sd / n ** 0.5), 'goalRate': to_float(result['goal_rate']),
            'blockedRate': to_float(result['blocked_rate']), 'meanDetections': to_float(result['mean_detections']),
            'meanSteps': to_float(result['mean_steps'])}


def bounded_labels(env, wanted, limits, budget_seconds):
    """Exact labels (same rules as choke_point_ground_truth.label_task) for the displayed candidates only, in a time budget.

    The enumeration of minimal paths is exact; the counterfactual enumeration is run per displayed candidate with
    coverage >= 0.8, and candidates left over when the budget ends are marked not_checked_budget (never guessed).
    """
    base = gt.enumerate_minimal_paths(env, limits)
    if base['status'] != 'complete_reachable':
        return base['status'], len(base['paths']), {}
    total, out, started = len(base['paths']), {}, perf_counter()
    for row in gt._candidate_rows(base['paths'], env.target_node):
        key = row['identity']['key']
        if key not in wanted:
            continue
        info = {'label': 'not_choke_point', 'scope': row['scope'], 'coverage': to_float(row['coverage'])}
        if row['coverage'] >= gt.HIGH_IMPACT_COVERAGE:
            if perf_counter() - started > budget_seconds:
                info['label'] = 'not_checked_budget'
            else:
                try:
                    after = gt.enumerate_minimal_paths(gt.counterfactual_env(env, row['identity']), limits)
                except ValueError:
                    after = {'status': 'removal_not_applicable', 'paths': []}
                reduction = 1 - len(after['paths']) / total
                if after['status'] not in ('complete_reachable', 'complete_unreachable'):
                    info['label'] = 'inconclusive'
                elif after['status'] == 'complete_unreachable' and row['coverage'] == 1.0:
                    info['label'] = ('hard_internal_choke_point' if row['scope'] == gt.INTERNAL else 'hard_terminal_transition')
                elif reduction >= gt.HIGH_IMPACT_REDUCTION:
                    info['label'] = 'high_impact_dependency'
        out[key] = info
    return base['status'], total, out


def analyze(request: dict, graph, actions, progress=lambda phase, fraction: None) -> dict:
    started = perf_counter()
    deadline = started + float(request.get('timeoutSeconds', 120))

    def check(phase):
        if perf_counter() > deadline:
            raise AnalysisError('timeout', f'Hết thời gian giới hạn ({request.get("timeoutSeconds", 120)} giây) ở bước: {phase}', 408)

    entry, target = request['entry'], request['target']
    goal_mode = request.get('goalMode', 'OBJECT_CONTROL')
    horizon = int(request.get('horizon', 10))
    if goal_mode not in GOAL_MODES:
        raise AnalysisError('bad_goal_mode', f'goal_mode không được hỗ trợ: {goal_mode}')
    if entry not in graph or target not in graph or entry == target:
        raise AnalysisError('bad_endpoints', 'Entry và target phải là hai đối tượng khác nhau trong graph.')
    cfg, table = merged_table()
    config_hash = verify_lock(cfg, CODE_ROOT)
    progress('Chuẩn bị', 0.02)

    sliced = gt.dependency_slice(graph, actions, target, goal_mode)
    missing = sorted({(a['type'], a.get('capability')) for a in sliced.values()} - set(table['rows']))
    if missing:
        raise AnalysisError('missing_action_types', 'Action catalog có loại hành động chưa có tham số mô hình: '
                            + ', '.join(f'{t}/{c}' for t, c in missing))
    if len(sliced) > MAX_SLICE_ACTIONS:
        raise AnalysisError('graph_too_large', f'Graph quá lớn để train tại chỗ: {len(sliced)} action liên quan '
                            f'(giới hạn {MAX_SLICE_ACTIONS}).', 413)
    from rladpath.experiment_v2.action_table import resolve_all
    env = SecurityAwareEnvV3(graph, sliced, entry, target, horizon, resolve_all(table, sliced), goal_mode=goal_mode,
                             v3=dict(cfg['env']), reward_config=dict(cfg['reward']))
    bl, q = cfg['baselines'], dict(cfg['q_learning'])
    q['episodes'] = int(request.get('qEpisodes') or q['episodes'])
    seeds_q = list(q['train_seeds'])[:max(1, min(int(request.get('qSeeds', 3)), len(q['train_seeds'])))]
    sim_n = int(request.get('simEpisodes', 2000))
    eval_seeds = [cfg['evaluation']['seed_base'] + 60_000_000 + i for i in range(sim_n)]
    timings = {}

    progress('BFS và Dijkstra', 0.08)
    t0 = perf_counter()
    bfs = pol.static_bfs_path(env, bl['planner_max_states'], min(bl['planner_max_seconds'], 20))
    dijkstra = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'], bl['planner_max_states'],
                                        min(bl['planner_max_seconds'], 20))
    timings['planners'] = perf_counter() - t0
    if bfs['status'] == 'unreachable':
        raise AnalysisError('goal_unreachable', f'Goal không tới được từ entry trong horizon {horizon} (BFS đã duyệt hết, '
                            f'{len(sliced)} action liên quan).')
    if bfs['status'] != 'found':
        raise AnalysisError('planner_inconclusive', 'BFS hết ngân sách trước khi kết luận; không coi là không tới được.')
    check('planner')

    progress('Quy hoạch động chính xác', 0.15)
    t0 = perf_counter()
    notes = []
    try:
        dp = pol.exact_dp(env, 60000, deadline=min(deadline, perf_counter() + 25))
    except pol.TooLarge as error:
        dp = None
        notes.append(f'DP chính xác bị bỏ qua: {error}')
    timings['exact_dp'] = perf_counter() - t0

    progress('Huấn luyện Q-learning tại chỗ', 0.22)
    probe_hp = {**q, 'episodes': 30}
    t0 = perf_counter()
    pol.train_q(env, seeds_q[0], probe_hp)
    estimate = (perf_counter() - t0) / 30 * q['episodes'] * len(seeds_q)
    if perf_counter() + estimate > deadline:
        raise AnalysisError('graph_too_large', f'Huấn luyện tại chỗ ước tính {estimate:.0f} giây, vượt giới hạn còn lại; '
                            'hãy giảm qEpisodes/qSeeds hoặc chọn bài toán nhỏ hơn.', 413)
    tables, trainings = {}, []
    for i, seed in enumerate(seeds_q):
        table_q, trace = pol.train_q(env, seed, q)
        tables[seed] = table_q
        trainings.append({'seed': seed, 'trainingSeconds': to_float(trace['training_seconds']), 'qTableSize': trace['q_table_size'],
                          'finalSuccessRate': to_float(trace['success_rate_final_100'])})
        progress('Huấn luyện Q-learning tại chỗ', 0.22 + 0.3 * (i + 1) / len(seeds_q))
        check('Q-learning')
    timings['q_training'] = perf_counter() - t0

    progress('Mô phỏng và so sánh', 0.55)
    t0 = perf_counter()
    methods = {}
    methods['bfs'] = {'label': 'BFS (ít hop nhất)', 'route': [step_view(graph, env, table, a) for a in bfs['path']],
                      'metrics': metrics(pol.evaluate(env, pol.StaticPath(env, bfs['path'], 'bfs'), eval_seeds))}
    methods['dijkstra'] = {'label': 'Dijkstra (chi phí rủi ro tĩnh)',
                           'route': [step_view(graph, env, table, a) for a in (dijkstra.get('path') or [])],
                           'metrics': metrics(pol.evaluate(env, pol.StaticPath(env, dijkstra.get('path'), 'dijkstra'), eval_seeds))}
    methods['dijkstra_replan'] = {'label': 'Dijkstra lập lại kế hoạch', 'route': [],
                                  'metrics': metrics(pol.evaluate(env, pol.ReplanDijkstra(
                                      env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'], bl['replan_observes_alert']),
                                      eval_seeds))}
    if dp is not None:
        dp_route = intended_route(env, lambda s: dp['table'].get(env.decision_key(s)))
        methods['exact_dp'] = {'label': 'DP chính xác (cận trên)', 'route': [step_view(graph, env, table, a) for a in dp_route],
                               'expectedReturn': to_float(dp['value']), 'states': dp['states'],
                               'metrics': metrics(pol.evaluate(env, pol.TablePolicy(env, dp['table']), eval_seeds))}
    per_seed, routes = [], Counter()
    for seed, table_q in tables.items():
        result = pol.evaluate(env, pol.QPolicy(env, table_q), eval_seeds)
        per_seed.append((seed, result))
        routes[tuple(intended_route(env, q_choose(env, table_q)))] += 1
    top_route, votes = routes.most_common(1)[0]
    mean = lambda key: statistics.fmean(r[key] for _, r in per_seed)  # noqa: E731
    all_returns = [statistics.fmean(vals) for vals in zip(*(r['returns'] for _, r in per_seed))]
    methods['q_learning'] = {
        'label': 'Q-learning (train tại chỗ)', 'route': [step_view(graph, env, table, a) for a in top_route],
        'routeAgreement': {'seedsWithThisRoute': votes, 'seeds': len(per_seed)},
        'metrics': metrics({'episodes': sim_n, 'returns': all_returns, 'mean_return': mean('mean_return'),
                            'goal_rate': mean('goal_rate'), 'blocked_rate': mean('blocked_rate'),
                            'mean_detections': mean('mean_detections'), 'mean_steps': mean('mean_steps')}),
        'training': trainings, 'seedMeanReturns': [to_float(r['mean_return']) for _, r in per_seed],
        'qTableHitRate': to_float(statistics.fmean(r.get('q_table_hit_rate') or 0.0 for _, r in per_seed))}
    timings['simulation'] = perf_counter() - t0
    check('mô phỏng')

    progress('Xếp hạng choke point', 0.78)
    t0 = perf_counter()
    rollouts = max(200, int(request.get('rolloutEpisodes', 3000)) // len(tables))
    roll_seeds = [cfg['evaluation']['seed_base'] + 20_000_000 + i for i in range(rollouts)]
    parts = [ck.rollout_evidence(env, pol.QPolicy(env, table_q), roll_seeds) for table_q in tables.values()]
    merged = choke_run.merge_evidence(parts)
    ranking = choke_run.internal(ck.ranking_from_evidence(env.base_env, merged), target)
    primary_all, secondary_all = pr.rank_candidates(env.base_env, merged) if merged else ([], [])
    terminal = [r for r in primary_all + secondary_all if r['scope'] == gt.TERMINAL and r['subtype'] == 'permission_dependency']
    dg = ck.dependency_graph(graph, env.actions_dict)
    identities = ck.identities_of(dg)
    between = choke_run.internal(ck._scores_to_ranking(ck.entry_target_betweenness(dg, entry, target), identities), target)
    cut = choke_run.internal(ck._scores_to_ranking(ck.minimum_cut_keys(dg, entry, target, uncuttable_target=target), identities), target)
    timings['choke'] = perf_counter() - t0

    labels, gt_info = {}, {'status': 'not_requested'}
    if request.get('verifyGroundTruth', False) and deadline - perf_counter() < GROUND_TRUTH_MIN_SECONDS:
        gt_info = {'status': 'skipped_no_time'}
        notes.append('Bỏ qua xác minh ground truth chính xác vì không đủ thời gian còn lại trong giới hạn.')
    elif request.get('verifyGroundTruth', False):
        progress('Xác minh ground truth chính xác', 0.88)
        full = AttackPathEnv(graph, actions, entry, target, horizon, goal_mode, action_model_version='a3-capabilities-v2')
        wanted = {r['key'] for r in ranking[:10]} | {r['key'] for r in terminal[:5]} | {r['key'] for r in cut[:5]} \
            | {r['key'] for r in between[:5]}
        remaining = max(2.0, deadline - perf_counter() - 3)
        limits = {'max_states': 30000, 'max_seconds': min(5.0, remaining), 'max_raw_paths': 30000}
        t0 = perf_counter()
        status, paths, labels = bounded_labels(full, wanted, limits, min(12.0, remaining))
        timings['ground_truth'] = perf_counter() - t0
        gt_info = {'status': 'complete' if status in ('complete_reachable', 'complete_unreachable') else 'inconclusive',
                   'minimalPaths': paths, 'searchStatus': status,
                   'unchecked': sum(1 for v in labels.values() if v['label'] == 'not_checked_budget')}
        if gt_info['status'] != 'complete':
            notes.append('Ground truth chính xác chưa hoàn tất trong ngân sách; thứ hạng chưa được xác minh.')
        elif gt_info['unchecked']:
            notes.append(f"{gt_info['unchecked']} ứng viên chưa được xác minh phản thực tế vì hết ngân sách thời gian.")

    def candidate(row, extra=None):
        ident = row['identity']
        name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
        base = {'rank': row['rank'], 'key': row['key'], 'relation': ident['relation'], 'capability': ident['capability'],
                'source': ident['source'], 'sourceName': name(ident['source']), 'target': ident['target'],
                'targetName': name(ident['target']), 'score': to_float(row.get('score')),
                'coverage': to_float(row.get('coverage')), 'visitFrequency': to_float(row.get('visit_frequency')),
                'groundTruth': labels.get(row['key'])}
        return {**base, **(extra or {})}

    comparison = []
    for key, method in methods.items():
        m = method['metrics']
        comparison.append({'method': key, 'label': method['label'], 'hops': len(method['route']) or None, **m})
    progress('Hoàn tất', 1.0)
    return {'status': 'completed', 'scopeNotice': SCOPE_NOTICE, 'configSha256': config_hash,
            'task': {'entry': entry, 'entryName': graph.nodes[entry].get('name', entry), 'target': target,
                     'targetName': graph.nodes[target].get('name', target), 'goalMode': goal_mode, 'horizon': horizon},
            'sizes': {'sliceActions': len(sliced), 'catalogActions': len(actions)},
            'environment': {k: cfg['env'][k] for k in ('k_alert', 'alert_threshold', 'soc_block_penalty')},
            'training': {'episodesPerSeed': q['episodes'], 'seeds': len(tables), 'simulationEpisodes': sim_n,
                         'rolloutEpisodes': rollouts * len(tables)},
            'methods': methods, 'comparison': comparison,
            'chokePoints': [candidate(r) for r in ranking[:10]],
            'terminalTransitions': [candidate({**r, 'rank': i}) for i, r in enumerate(terminal[:5], 1)],
            'chokePointNote': None if ranking else ('Không có phụ thuộc nội bộ để xếp hạng: đường chỉ có bước cuối vào đích. '
                                                      'Chuyển tiếp cuối được liệt kê riêng (phạm vi thứ cấp).'),
            'chokeBaselines': {'betweennessEntryTarget': [candidate(r) for r in between[:5]],
                               'minCut': [candidate(r) for r in cut[:5]]},
            'groundTruth': gt_info, 'notes': notes, 'timingsSeconds': {k: round(v, 2) for k, v in timings.items()},
            'totalSeconds': round(perf_counter() - started, 2)}


def main(argv=None):
    argv = argv or sys.argv[1:]
    request_path, out_dir = Path(argv[0]), Path(argv[1])
    request = json.loads(request_path.read_text(encoding='utf-8'))
    out_dir.mkdir(parents=True, exist_ok=True)

    def progress(phase, fraction):
        try:
            write_atomic(out_dir / 'progress.json', json.dumps({'phase': phase, 'fraction': fraction}))
        except OSError:
            pass  # progress is advisory; never let it fail the analysis

    try:
        _, graph, actions = load_graph(request['configPath'], request['root'])
        result = analyze(request, graph, actions, progress)
        write_atomic(out_dir / 'result.json', json.dumps(result, default=str))
        return 0
    except AnalysisError as error:
        write_atomic(out_dir / 'error.json', json.dumps({'code': error.code, 'message': error.message, 'http': error.http}))
        return 2
    except SystemExit as error:  # config lock failures
        write_atomic(out_dir / 'error.json', json.dumps({'code': 'config_not_locked', 'message': str(error), 'http': 503}))
        return 3
    except Exception as error:  # noqa: BLE001 - reported to the caller, never swallowed silently
        write_atomic(out_dir / 'error.json', json.dumps({'code': 'internal_error', 'message': f'{type(error).__name__}: {error}',
                                                         'trace': traceback.format_exc()[-1500:], 'http': 500}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
