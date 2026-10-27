"""Auto Analysis Workflow: one user action (upload a ZIP) drives the whole RL_ADPATH_V2_2_UNIFIED pipeline.

    import dataset -> build graph -> auto-select a task -> exact enumeration -> counterfactual choke-point
    ground truth -> adaptive-opportunity gate -> (only if the gate passes) Q-learning + baselines -> replay
    -> commit evidence

No algorithm is re-implemented here. Task choice comes from `auto_task_selection` (structural only), and the
analysis itself is `unified_v22.analyze`, unchanged. This module sequences those steps, reports honest stage
progress, and persists the run so history can reopen it without recomputing anything.

The selector's exact work on the task it selects (enumeration, counterfactual labels, gate audit) is handed to
`analyze` as in-process evidence (`task_evidence`). `analyze` re-derives the identity and reuses a part only when
it matches and is complete; anything else is recomputed within the workflow's remaining budget.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from time import perf_counter

from rladpath.experiment_v2 import auto_task_selection as selection
from rladpath.experiment_v2 import capstone_evidence, task_evidence
from rladpath.experiment_v2 import unified_v22, v22
from rladpath.experiment_v2 import workflow_stages as stages
from rladpath.experiment_v2.online import AnalysisError, write_atomic

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW_VERSION = 'auto-analysis-workflow-v1'
# Scope: the whole worker run, measured from run_workflow's start. The API kills a worker at
# service.AUTO_TIMEOUT_SECONDS (900 s); stopping our own work 60 s earlier leaves time to commit an honest
# inconclusive result instead of being killed with nothing. Child steps only ever get what is left of it.
WORKFLOW_BUDGET_SECONDS = 840.0

# Stage tables live in workflow_stages so the API and this worker cannot drift apart.
STAGE_LABEL = stages.STAGE_LABELS

# `unified_v22.analyze` reports Vietnamese phases; map them onto this workflow's stage ids without changing it.
PHASE_TO_STAGE = {
    'Kiểm tra cấu hình đã khóa': 'validating_zip',
    'Liệt kê đường thành công chính xác': 'enumerating_paths',
    'Kiểm chứng choke point phản thực tế': 'validating_choke_points',
    'Cổng cơ hội thích ứng (exact, không đọc Q-table)': 'checking_adaptive_gate',
    'So sánh phương pháp (Q-learning, BFS, Dijkstra)': 'training',
    'Huấn luyện Q-learning (cấu hình Candidate C)': 'training',
    'Hoàn tất': 'committing_evidence',
}


def progress_writer(out_dir, workflow=stages.UPLOAD_WORKFLOW):
    """Persist one honest progress record for the given workflow.

    Never invents a curve: the fraction comes from the stage actually reached, and it is clamped so it can never
    go backwards (a reused dataset must not jump from the API's opening stage back down to a ZIP stage).
    """
    fractions = stages.FRACTIONS_BY_WORKFLOW.get(workflow, stages.UPLOAD_STAGE_FRACTION)
    state = {'fraction': _current_fraction(out_dir)}

    def emit(stage, *, detail=None, fraction=None):
        value = fractions.get(stage, state['fraction']) if fraction is None else round(float(fraction), 4)
        if stage != stages.TERMINAL_STAGE:
            value = max(value, state['fraction'])
        state['fraction'] = value
        payload = {'stage': stage, 'label': stages.stage_label(stage), 'fraction': value,
                   'detail': detail or {}, 'workflow': workflow}
        try:
            write_atomic(out_dir / 'progress.json', json.dumps(payload, ensure_ascii=False))
        except OSError:
            pass
        return payload
    return emit


def _current_fraction(out_dir):
    """Resume from whatever the API already published for this run, so the first worker stage cannot regress."""
    try:
        existing = json.loads((Path(out_dir) / 'progress.json').read_text(encoding='utf-8'))
        value = float(existing.get('fraction', 0.0))
        return value if 0.0 <= value <= 1.0 else 0.0
    except (OSError, ValueError, TypeError):
        return 0.0


# Operational screening budget of the adaptive-opportunity gate, as recorded by the pre-amendment selector
# (outputs/analysis_runs/7d03fabca31d4663a66131bc4178bee1/task_selection.json, written before amendment
# A1_reliability_v1: search_budgets.max_seconds_per_pair = 8.0, effective_search_limits.max_seconds = 8.0).
# These bound how long screening may SEARCH; no gate threshold and no scientific criterion depends on them.
SCREEN_ENUMERATION_SECONDS = 30.0
SCREEN_DP_SECONDS = 8.0


def _incomplete_reason(audit):
    """Why an audit did not finish, as a contract token (never a verdict)."""
    status = str(audit.get('enumeration_status') or '')
    reason = str(audit.get('rejection_reason') or '')
    if status.startswith('inconclusive') or 'enumeration_' in reason:
        return 'inconclusive_enumeration_timeout'
    if reason.startswith('dp_too_large') or 'DP' in reason or reason.startswith('deadline_reached'):
        return 'inconclusive_dp_timeout'
    return 'inconclusive_gate_incomplete'


def build_gate(cfg, table, p_max, graph, actions, dataset_id):
    """The adaptive-opportunity gate as the selector's injected verdict.

    `v22.audit_task22` is exact (enumeration, finite-horizon DP, occupancy) under the frozen risk model and does
    not read a Q-table, so using it to rank candidates keeps the selector blind to anything learned.
    """
    def gate(candidate, deadline=None, enumeration=None):
        task = {'entry': candidate['entry'], 'target': candidate['target'], 'horizon': candidate['horizon'],
                'goal_mode': candidate['goal_mode'], 'task_id': 'auto_selection_probe'}
        # `deadline` is the seconds the selector has left. It only shortens the search budget of the same exact
        # audit; the gate's thresholds are untouched, and running out is reported as a rejection reason.
        bounded = {}
        if deadline is not None:
            seconds = max(0.001, float(deadline))
            bounded = {'limits': {'max_states': cfg['tasks']['screen_max_states'],
                                  'max_seconds': min(SCREEN_ENUMERATION_SECONDS, seconds),
                                  'max_raw_paths': cfg['tasks']['screen_max_states']},
                       'deadline_seconds': min(SCREEN_DP_SECONDS, seconds),
                       'deadline': perf_counter() + seconds}
        if enumeration is not None:
            bounded['enumeration'] = enumeration
        try:
            audit = v22.audit_task22(cfg, table, p_max, graph, actions, task, dataset_id, **bounded)
        except ValueError as error:  # action catalog lacks a V2.2 parameter: not eligible, never a crash
            return {'pass': False, 'reasons': [f'missing_action_types: {error}']}
        # Tri-state: an unfinished audit is "unknown" (None), never a completed "not eligible" (False).
        if not task_evidence.audit_complete(audit):
            return {'pass': None, 'reasons': [_incomplete_reason(audit)], 'audit': audit}
        passed = bool(audit['eligible_primary'] or audit['eligible_secondary'])
        return {'pass': passed,
                'reasons': [] if passed else [audit['rejection_reason'] or 'adaptive_gate_not_eligible'],
                'audit': audit}  # the full exact audit, so analyze can reuse it for the winner instead of redoing it
    return gate


def training_summary(result, qf, seeds):
    """Only what the run actually produced. A metric the contract does not define stays absent, never a zero."""
    method = (result.get('methods') or {}).get('q_learning')
    hyper = qf['q_learning']
    summary = {'trained': method is not None, 'candidate': qf['candidate'],
               'episodes_per_seed': hyper['episodes'], 'exploration': hyper['exploration'],
               'alpha': hyper['alpha'], 'gamma': hyper['gamma'], 'alpha_schedule': hyper.get('alpha_schedule'),
               'reverse_episode_replay': hyper.get('reverse_episode_replay'),
               'seeds': list(seeds), 'seed_count': len(seeds), 'config_frozen': True,
               'seed_source': unified_v22.SEED_SOURCE}
    if method is None:
        # `analyze` already decided *why* nothing was trained (dataset policy, gate, or a terminal search
        # outcome); keep that specific reason rather than assuming the gate.
        decided = (result.get('training_summary') or {}).get('not_trained_reason')
        summary['not_trained_reason'] = decided or 'adaptive_gate_not_passed'
        return summary
    seed_values = method.get('seedValues') or []
    summary.update({'completed_seeds': len(seed_values), 'seed_values': seed_values,
                    'expected_return': method.get('expected_return'), 'q_over_dp': method.get('qOverDp'),
                    'goal_probability': method.get('goal_probability'),
                    'replay_valid': method.get('replay_valid'),
                    'seconds_per_seed': method.get('evaluationSeconds'),
                    'convergence': method.get('convergence'),
                    'first_success_episode': min((r['firstSuccessEpisode'] for r in seed_values
                                                  if r.get('firstSuccessEpisode') is not None), default=None),
                    'mean_training_success_rate': (sum(r.get('trainingSuccessRate') or 0 for r in seed_values)
                                                   / len(seed_values) if seed_values else None),
                    'max_q_table_size': max((r.get('qTableSize') or 0 for r in seed_values), default=None),
                    'reward_curves': [{'seed': r['seed'], 'points': r.get('rewardCurve') or []}
                                      for r in seed_values]})
    return summary


def evidence_summary(result):
    """Integrity and replay facts a reviewer can check, pointing at canonical artifacts instead of copying them."""
    choke = result.get('choke_points') or []
    hard = [c for c in choke if c['label'] in ('hard_internal_choke_point', 'hard_terminal_transition')]
    methods = result.get('methods') or {}
    return {'integrity': result.get('integrity'),
            'artifact_manifest': result.get('artifact_manifest'),
            'ground_truth_status': result.get('ground_truth_status'),
            'choke_point_count': len(choke), 'hard_choke_point_count': len(hard),
            'all_methods_replay_valid': bool(methods) and all(m.get('replay_valid') for m in methods.values()),
            'replay_evidence_present': all('replay_evidence' in c for c in choke) if choke else None,
            'limitations': result.get('limitations')}


def commit_terminal_result(request, out_dir, graph, receipt, integrity, qf, seeds, started, clock,
                           graph_provenance=None):
    """Persist an `unreachable` or `inconclusive` unified result for a search that produced no analysable task.

    `unreachable` only when every considered pair completed its exact search with no path; an exhausted budget on
    any pair makes the whole outcome `inconclusive` (the selector already decided which). Neither claims a
    choke-point verdict, a route or a method comparison.
    """
    inconclusive = receipt['outcome'] == 'inconclusive'
    pairs = receipt['considered_pairs'] or [
        # The deadline fell inside the structural prescreen: report the first pair it queued, never a made-up one.
        {**row, 'search_status': 'inconclusive_deadline'} for row in receipt.get('prescreened_candidates', [])[:1]]
    if not pairs:
        raise AnalysisError('no_analysable_task', 'Không chọn được bài toán phân tích nào.', 422)
    pair = next((p for p in pairs if (p['search_status'].startswith('inconclusive') or p['search_status'] == 'replay_failed')
                 == inconclusive), pairs[0])
    name = lambda n: graph.nodes[n].get('name', n) if n in graph else n  # noqa: E731
    reason = ('Quá trình tìm kiếm chạm giới hạn tài nguyên trước khi kết luận '
              f"({pair['search_status']})." if inconclusive else
              'Liệt kê đường hoàn tất: không có đường tới mục tiêu đủ điều kiện trong horizon.')
    result = {
        'contract_version': unified_v22.CONTRACT_VERSION, 'run_id': Path(out_dir).name, 'integrity': integrity,
        'analysis_level': 'inconclusive' if inconclusive else 'unreachable',
        'ground_truth_status': 'inconclusive' if inconclusive else 'complete',
        'comparison_status': 'inconclusive' if inconclusive else 'not_run',
        # No task was selected: the official task fields stay null. The pair that explains the outcome is kept apart.
        'dataset': {'dataset_id': request['datasetId'], 'entry': None, 'entry_name': None, 'target': None,
                    'target_name': None, 'goal_mode': None, 'horizon': None,
                    'action_model_version': selection.ACTION_MODEL_VERSION},
        'task_status': 'not_selected',
        'diagnostic_candidate': {'entry': pair['entry'], 'entry_name': name(pair['entry']),
                                 'target': pair['target'], 'target_name': name(pair['target']),
                                 'goal_mode': pair['goal_mode'], 'horizon': pair['horizon'],
                                 'search_status': pair['search_status'],
                                 'note': 'Cặp dùng để giải thích kết quả, không phải bài toán đã được chọn.'},
        'graph_summary': {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges()},
        'routes': [], 'methods': {}, 'choke_points': [],
        'adaptive_gate': {'pass': None, 'status': 'inconclusive' if inconclusive else 'not_evaluated',
                         'reasons': [reason], 'uses_q_table_or_outcomes': False},
        'limitations': unified_v22.LIMITATIONS,
        'artifact_manifest': {'result_path': str(Path(out_dir) / 'result.json'), 'config_files': {
            'risk_freeze': 'configs/v2_2_risk_freeze.yaml', 'q_freeze': 'configs/v2_2_q_config_frozen_v1.yaml',
            'environment': 'configs/v2_2.yaml'}},
    }
    summary = training_summary(result, qf, seeds)
    evidence = {**evidence_summary(result), 'choke_point_count': None, 'hard_choke_point_count': None}  # not verified != 0
    result.update(
        workflow={'workflow_version': WORKFLOW_VERSION, 'mode': 'auto', 'source_filename': request.get('sourceFilename'),
                  'source_zip_sha256': request.get('sourceZipSha256'), 'dataset_id': request['datasetId'],
                  'dataset_reused': bool(request.get('datasetReused')), 'parent_run_id': request.get('parentRunId'),
                  'workflow': stages.workflow_of(request),
                  'stages': [stage for stage, _, _ in stages.STAGES_BY_WORKFLOW[stages.workflow_of(request)]],
                  'elapsed_seconds': round(clock() - started, 3)},
        task_selection=receipt, training_summary=summary, evidence_summary=evidence)
    if graph_provenance is not None:
        result['graph_provenance'] = graph_provenance
    out_dir = Path(out_dir)
    write_atomic(out_dir / 'training_summary.json', json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    write_atomic(out_dir / 'evidence.json', json.dumps(evidence, indent=2, ensure_ascii=False, default=str))
    write_atomic(out_dir / 'result.json', json.dumps(result, ensure_ascii=False, default=str))
    progress_writer(out_dir, stages.workflow_of(request))('completed')
    return result


def run_workflow(request, out_dir, *, clock=perf_counter):
    """Execute the whole workflow for one run directory. Raises AnalysisError on a fail-closed condition."""
    out_dir = Path(out_dir)
    workflow = stages.workflow_of(request)
    emit = progress_writer(out_dir, workflow)
    started = clock()
    deadline = started + WORKFLOW_BUDGET_SECONDS  # absolute; never re-granted to a child step
    dataset_id = request['datasetId']
    timing = {'workflow_budget_seconds': WORKFLOW_BUDGET_SECONDS, 'spans': {},
              'note': 'spans are inclusive wall-clock seconds of sequential stages; they do not nest'}

    def span(name, began):
        timing['spans'][name] = round(clock() - began, 3)

    # A reused dataset never claims to be receiving or validating a ZIP in this run.
    emit('validating_zip' if workflow == stages.UPLOAD_WORKFLOW else 'verifying_frozen_config')
    t0 = clock()
    integrity, qf, seeds = unified_v22.verify_frozen()  # fail closed before anything else runs
    span('verify_frozen', t0)

    out_dir.mkdir(parents=True, exist_ok=True)
    emit('building_graph' if workflow == stages.UPLOAD_WORKFLOW else 'loading_registered_graph')
    t0 = clock()
    config, graph, actions = unified_v22.load_graph(request['configPath'], request.get('root', ROOT))
    span('load_graph', t0)
    emit('verifying_graph_provenance')
    t0 = clock()
    graph_provenance = capstone_evidence.graph_provenance(
        graph, out_dir / 'neo4j_bridge', dataset_id)
    span('graph_provenance', t0)

    emit('discovering_task')
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    gate = build_gate(cfg, table, p_max, graph, actions, dataset_id)

    def selection_progress(index, total, candidate):
        emit('discovering_task', detail={'pair_index': index + 1, 'pair_total': total,
                                         'entry_name': candidate['entry_name'],
                                         'target_name': candidate['target_name']})

    # The selector keeps its own 360 s cap but can never outlive the workflow budget.
    budgets = {**selection.DEFAULT_BUDGETS,
               'max_total_seconds': max(1.0, min(selection.DEFAULT_BUDGETS['max_total_seconds'], deadline - clock()))}
    t0 = clock()
    task, receipt = selection.select_task(graph, actions, budgets=budgets, gate=gate, progress=selection_progress)
    span('task_selection', t0)
    timing['selector'] = receipt.get('timing')
    receipt['mode'] = 'auto'
    receipt['dataset_id'] = dataset_id
    write_atomic(out_dir / 'task_selection.json', json.dumps(receipt, indent=2, ensure_ascii=False, default=str))
    write_atomic(out_dir / 'timings.json', json.dumps(timing, indent=2, ensure_ascii=False, default=str))

    if task is None:
        # A budget-exhausted search is inconclusive even when the deadline fell before any pair was surveyed.
        if receipt['outcome'] == 'inconclusive' or (receipt['outcome'] == 'unreachable'
                                                    and receipt['considered_pairs']):
            # A finished-but-empty or budget-exhausted search is a legitimate scientific outcome, not a failure.
            terminal = commit_terminal_result(request, out_dir, graph, receipt, integrity, qf, seeds, started, clock,
                                              graph_provenance)
            timing['total_seconds'] = round(clock() - started, 3)
            write_atomic(out_dir / 'timings.json', json.dumps(timing, indent=2, ensure_ascii=False, default=str))
            return terminal
        raise AnalysisError(
            'no_analysable_task',
            'Graph không có đối tượng mục tiêu nào đạt tiêu chí Tier-0/high-value đã khóa.'
            if receipt['outcome'] == 'no_eligible_target' else 'Không chọn được bài toán phân tích nào.', 422)

    analysis_request = {'datasetId': dataset_id, 'entry': task['entry'], 'target': task['target'],
                        'goalMode': task['goal_mode'], 'horizon': task['horizon']}

    def analyze_progress(phase, fraction):
        stage = PHASE_TO_STAGE.get(phase, 'enumerating_paths')
        detail = {'phase': phase}
        if stage == 'training' and fraction and fraction > 0.5:
            # unified_v22 reports 0.5 + 0.35 * done/total while training; recover the seed index honestly
            done = max(1, min(len(seeds), round((fraction - 0.5) / 0.35 * len(seeds))))
            detail.update({'seed_index': done, 'seed_total': len(seeds), 'seed': seeds[done - 1]})
        gate_fraction = stages.stage_fraction(workflow, 'checking_adaptive_gate')
        replay_fraction = stages.stage_fraction(workflow, 'replaying')
        emit(stage, detail=detail,
             fraction=gate_fraction + (replay_fraction - gate_fraction) * float(fraction)
             if stage == 'training' else None)

    # In-process only: the selector's complete exact work on THIS task, checked again inside analyze before reuse.
    t0 = clock()
    task_proof = task_evidence.build(graph, actions, task, task.get('_parts'))
    span('evidence_build', t0)
    analysis_timing = {}
    t0 = clock()
    result = unified_v22.analyze(analysis_request, graph, actions, config, analyze_progress,
                                 run_id=out_dir.name, evidence=task_proof, deadline=deadline,
                                 timings=analysis_timing)
    span('analyze', t0)
    timing['analyze'] = analysis_timing
    if result.get('analysis_level') == 'adaptive_comparison':
        timing['training_seconds_per_seed'] = [row.get('trainingSeconds') for row in
                                               (result['methods']['q_learning'].get('seedValues') or [])]

    emit('committing_evidence')
    summary = training_summary(result, qf, seeds)
    evidence = evidence_summary(result)
    result['workflow'] = {'workflow_version': WORKFLOW_VERSION, 'mode': 'auto',
                          'source_filename': request.get('sourceFilename'),
                          'source_zip_sha256': request.get('sourceZipSha256'),
                          'dataset_id': dataset_id, 'dataset_reused': bool(request.get('datasetReused')),
                          'parent_run_id': request.get('parentRunId'),
                          'workflow': workflow,
                          'stages': [stage for stage, _, _ in stages.STAGES_BY_WORKFLOW[workflow]],
                          'elapsed_seconds': round(clock() - started, 3)}
    result['task_selection'] = receipt
    result['training_summary'] = summary
    result['evidence_summary'] = evidence
    result['graph_provenance'] = graph_provenance
    result['artifact_manifest']['neo4j_bridge'] = str(out_dir / 'neo4j_bridge' / 'bundle.json')
    write_atomic(out_dir / 'training_summary.json', json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    write_atomic(out_dir / 'evidence.json', json.dumps(evidence, indent=2, ensure_ascii=False, default=str))
    result['artifact_manifest']['result_path'] = f'{out_dir.as_posix().split("/outputs/")[-1]}/result.json' \
        if '/outputs/' in out_dir.as_posix() else str(out_dir / 'result.json')
    t0 = clock()
    write_atomic(out_dir / 'result.json', json.dumps(result, ensure_ascii=False, default=str))
    span('commit_result', t0)
    timing['total_seconds'] = round(clock() - started, 3)
    write_atomic(out_dir / 'timings.json', json.dumps(timing, indent=2, ensure_ascii=False, default=str))
    emit('completed')
    return result


def main(argv=None):
    """Worker entry: python -m rladpath.experiment_v2.auto_analysis REQUEST.json OUTPUT_DIR"""
    argv = argv or sys.argv[1:]
    request = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    out_dir = Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        run_workflow(request, out_dir)
        return 0
    except AnalysisError as error:
        write_atomic(out_dir / 'error.json', json.dumps({'code': error.code, 'message': error.message,
                                                         'http': error.http}, ensure_ascii=False))
        return 2
    except Exception as error:  # noqa: BLE001 - surfaced to the caller, never swallowed
        write_atomic(out_dir / 'error.json', json.dumps(
            {'code': 'internal_error', 'message': f'{type(error).__name__}: {error}',
             'trace': traceback.format_exc()[-1500:], 'http': 500}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
