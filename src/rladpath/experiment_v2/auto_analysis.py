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

import hashlib
import json
import shutil
import sys
import time
import traceback
from pathlib import Path
from time import perf_counter

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import analysis_profiles, deep_retry
from rladpath.experiment_v2 import auto_exhaustive, candidate_universe, exhaustive_receipt, lazy_universe, resumable_search, windowed_survey
from rladpath.experiment_v2 import retry_checkpoint, task_scope
from rladpath.graph_cache import PARSER_VERSION
from rladpath.experiment_v2 import auto_task_selection as selection
from rladpath.experiment_v2 import verified_route
from rladpath.experiment_v2 import capstone_evidence, task_evidence
from rladpath.experiment_v2 import unified_v22, v22
from rladpath.experiment_v2 import workflow_stages as stages
from rladpath.experiment_v2.online import AnalysisError, write_atomic

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW_VERSION = 'auto-analysis-workflow-v1'
# Scope: the whole worker run, measured from run_workflow's start. The API kills a worker at
# service.AUTO_TIMEOUT_SECONDS (900 s); stopping our own work 60 s earlier leaves time to commit an honest
# inconclusive result instead of being killed with nothing. Child steps only ever get what is left of it.
WORKFLOW_BUDGET_SECONDS = analysis_profiles.resolve('standard')['workflow_deadline_seconds']

# Stage tables live in workflow_stages so the API and this worker cannot drift apart.
STAGE_LABEL = stages.STAGE_LABELS

# `unified_v22.analyze` reports Vietnamese phases; map them onto this workflow's stage ids without changing it.
PHASE_TO_STAGE = {
    'Huấn luyện Q-learning C5': 'training',
    'Kiểm tra cấu hình đã khóa': 'validating_zip',
    'Liệt kê đường thành công chính xác': 'enumerating_paths',
    'Kiểm chứng choke point phản thực tế': 'validating_choke_points',
    'Cổng cơ hội thích ứng (exact, không đọc Q-table)': 'checking_adaptive_gate',
    'So sánh phương pháp (Q-learning, Dijkstra)': 'training',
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


CANCEL_MARKER = 'cancel.requested'


def cancel_requested(out_dir):
    """True once the API dropped the cooperative cancel marker next to this run's artifacts."""
    return (Path(out_dir) / CANCEL_MARKER).is_file()


class FingerprintMismatch(AnalysisError):
    """An explicit resume found a checkpoint made for different inputs. It is refused and names the fields."""

    def __init__(self, fields):
        super().__init__('fingerprint_mismatch', 'Checkpoint không khớp dữ liệu hiện tại ('
                         + ', '.join(fields) + '); không dùng lại bằng chứng cũ. Hãy tạo lượt phân tích mới.', 409)
        self.fields = list(fields)


def check_cancel(out_dir):
    """Cooperative cancel at a safe boundary (between stages or candidates): never inside a search."""
    if cancel_requested(out_dir):
        raise AnalysisError('cancelled', 'Phân tích đã được hủy theo yêu cầu.', 409)


def resume_summary(info):
    """The part of the checkpoint open() result that belongs in a receipt or progress detail."""
    return {'mode': info['mode'], 'resumed': info['mode'] == 'resumed',
            'mismatch_fields': [m['field'] for m in info['mismatches']], 'resume_count': info['resume_count']}


def explicit_task(request, graph, actions, scenarios_dir=None):
    """(task, receipt, validation) for a run whose endpoints the caller chose. The selector is never involved; the task
    is validated again here, against the graph this worker loaded, and a task that no longer validates fails closed."""
    mode = request.get('taskSelectionMode')
    dataset_id = request['datasetId']
    directory = scenarios_dir if scenarios_dir is not None else ROOT / 'configs/scenarios'
    if mode == 'registered_scenario':
        validation = task_scope.resolve_scenario(dataset_id, graph, actions, directory, request.get('scenarioId'))
    else:
        raw = request.get('task') or {}
        validation = task_scope.validate_task(
            graph, actions, dataset_id,
            {'entry': raw.get('entry'), 'target': raw.get('target'), 'goal_mode': raw.get('goalMode'),
             'horizon': raw.get('horizon')}, mode=mode)
    if not validation['valid']:
        raise AnalysisError('task_invalid', 'Task tường minh không hợp lệ: ' + ', '.join(validation['rejections']), 422)
    receipt = task_scope.explicit_task_receipt(validation, graph, mode=mode, dataset_id=dataset_id)
    receipt['validation_at_request'] = request.get('taskValidation')
    chosen = validation['task']
    name = lambda n: graph.nodes[n].get('name', n)  # noqa: E731
    task = {**chosen, 'entry_name': name(chosen['entry']), 'target_name': name(chosen['target'])}
    return task, receipt, validation


LEGACY_STRATEGY = 'legacy_shortlist'


def selection_strategy(request):
    """`auto_exhaustive` is the default of every auto run; `legacy_shortlist` is only honoured when a caller asks for it by name."""
    if request.get('taskSelectionMode') in task_scope.EXPLICIT_MODES:
        return None
    value = request.get('selectionStrategy')
    if value in (None, candidate_universe.STRATEGY):
        return candidate_universe.STRATEGY
    if value == LEGACY_STRATEGY:
        return LEGACY_STRATEGY
    raise AnalysisError('invalid_selection_strategy', f'selectionStrategy không hợp lệ: {value!r}', 422)


def continuous_search(request, universe):
    """Continuous (resumable) search is the default of an exhaustive run; `continuousSearch: false` only reproduces the GD8 one-shot rounds."""
    return universe is not None and request.get('continuousSearch') is not False


def run_identity(request, graph, actions, plan, scenario=None, task=None, universe=None):
    """Everything a checkpoint is only valid for. Any difference means the old evidence is not reused."""
    config_path = request.get('configPath')
    try:
        config_identity = hashlib.sha256(Path(config_path).read_bytes()).hexdigest() if config_path else None
    except OSError:
        config_identity = None
    profile = plan['profile']
    explicit_mode = request.get('taskSelectionMode')
    explicit = explicit_mode in task_scope.EXPLICIT_MODES
    return {'dataset_id': request.get('datasetId'), 'config_identity': config_identity,
            'graph_fingerprint': gt.graph_fingerprint(graph), 'catalog_fingerprint': gt.catalog_fingerprint(actions),
            'parser_version': PARSER_VERSION, 'action_model_version': selection.ACTION_MODEL_VERSION,
            'selector_version': candidate_universe.STRATEGY_VERSION if universe is not None else selection.SELECTOR_VERSION,
            'contract_version': unified_v22.CONTRACT_VERSION,
            'analysis_profile': profile['depth'], 'ladder': profile['ladder'],
            'limits': {'rounds': [analysis_profiles.limits_of(r) for r in profile['ladder']],
                       'final': profile['final_analysis_limits']},
            'source_zip_sha256': request.get('sourceZipSha256'),
            # Absent for `auto` (None), so checkpoints written before task modes existed still match an auto run.
            'task_selection_mode': explicit_mode if explicit else None,
            'task': (task or {'entry': (request.get('task') or {}).get('entry'),
                              'target': (request.get('task') or {}).get('target'),
                              'goal_mode': (request.get('task') or {}).get('goalMode'),
                              'horizon': (request.get('task') or {}).get('horizon')}) if explicit else None,
            'scenario': ({'id': scenario['id'], 'version': scenario['version']} if scenario else None),
            # Absent (None) for explicit tasks and the legacy shortlist, so their checkpoints never resume as an exhaustive run.
            'selection_strategy': candidate_universe.STRATEGY if universe is not None else None,
            'candidate_universe': ({'version': universe['version'], 'fingerprint': universe['fingerprint'],
                                    'pair_count': universe['counts']['pairs']} if universe is not None else None),
            # None unless the run searches with the resumable engine, so a GD8 checkpoint is never resumed by it.
            'search_engine': resumable_search.ENGINE_VERSION if continuous_search(request, universe) else None}


SINGLE_WINDOW_PAIRS = 2000   # at most this many pairs are held and surveyed as one list; a larger universe is surveyed window by window
HEARTBEAT_FILE = 'heartbeat.json'
EXHAUSTIVE_PROGRESS_FILE = 'exhaustive_progress.json'
THROTTLE_SECONDS = 1.0


def full_analysis(request, universe):
    """Each candidate is analysed to the end (reachability, routes, gate, choke points), every subtask resumable. `fullAnalysis: false` keeps the GD9 behaviour."""
    return continuous_search(request, universe) and request.get('fullAnalysis') is not False


def continuous_options(request, graph, actions, universe, gate, budgets, profile, out_dir, gate_context=None):
    if not continuous_search(request, universe):
        return {}
    task = {'dataset_id': request.get('datasetId'), 'parser_version': PARSER_VERSION, 'action_model_version': selection.ACTION_MODEL_VERSION}
    analysis = full_analysis(request, universe)
    # Fair scheduling: a candidate that has used its quantum of slices is parked and comes back in a later epoch with a larger one (never dropped).
    park = int(request.get('parkAfterSlices') or auto_exhaustive.PARK_AFTER_SLICES)
    return {'shared': analysis, 'shared_task': task, 'park_after_slices': park,
            'search_factory': auto_exhaustive.default_search_factory(graph, actions, task, cancel_check=lambda: cancel_requested(out_dir), analysis=analysis,
                                                                     gate_context=gate_context if analysis else None),
            'classify_fn': auto_exhaustive.default_classify(graph, actions, budgets, gate, profile['ladder'])}


def run_exhaustive(request, out_dir, graph, actions, profile, universe, store, resume_info, gate, emit, workflow, *, wall=time.time, gate_context=None):
    """The exhaustive survey of a whole candidate universe for one run. Returns (task or None, receipt).

    A cancel or a session limit raises (the checkpoint stays resumable); only a finished queue returns. The best pair is
    only chosen once the queue is complete -- before that it is `best_so_far` in the progress file and never a task.
    """
    budgets = {**selection.DEFAULT_BUDGETS}
    margin = float(profile['commit_margin_seconds'])
    lo = stages.stage_fraction(workflow, 'discovering_task') or 0.0
    hi = stages.stage_fraction(workflow, 'enumerating_paths') or lo
    last = {'beat': 0.0, 'progress': 0.0}

    def heartbeat(beat):
        now = wall()
        # A skipped write must still be covered by the one on disk: the written deadline carries the throttle window.
        if beat.get('phase') == 'attempt' and now - last['beat'] < THROTTLE_SECONDS / 2:
            return
        last['beat'] = now
        deadline_epoch = beat.get('attempt_deadline_epoch')
        payload = {**beat, 'commit_margin_seconds': margin,
                   'attempt_deadline_epoch': None if deadline_epoch is None else deadline_epoch + THROTTLE_SECONDS}
        try:
            write_atomic(out_dir / HEARTBEAT_FILE, json.dumps(payload, ensure_ascii=False, default=str))
        except OSError:
            pass

    def on_progress(report):
        now = wall()
        if report['phase'] not in ('done', 'prescreen') and now - last['progress'] < THROTTLE_SECONDS:
            return
        last['progress'] = now
        pair = report.get('pair') or None
        detail = {'selection_strategy': candidate_universe.STRATEGY, 'survey_fraction': report['fraction'],
                  'coverage': report['coverage'], 'round': report.get('round'), 'batch': report.get('batch'),
                  'best_so_far': report.get('best_so_far'), 'best_label': 'best_so_far', 'search': report.get('search'),
                  'pair': None if pair is None else {'entry_name': pair.get('entry_name'), 'target_name': pair.get('target_name'),
                                                     'digest': pair.get('digest')},
                  'window': report.get('window')}
        try:
            write_atomic(out_dir / EXHAUSTIVE_PROGRESS_FILE, json.dumps(detail, ensure_ascii=False, default=str))
        except OSError:
            pass
        emit('discovering_task', detail=detail, fraction=lo + (hi - lo) * float(report['fraction']))

    options = dict(graph=graph, actions=actions, profile=profile, gate=gate, budgets=budgets, store=store, workdir=out_dir,
                   resume_info=resume_info, cancel_check=lambda: cancel_requested(out_dir), on_progress=on_progress, heartbeat=heartbeat,
                   session_seconds=request.get('sessionLimitSeconds'), detail_limit=exhaustive_receipt.RECEIPT_PAIR_CAP,
                   **continuous_options(request, graph, actions, universe, gate, budgets, profile, out_dir, gate_context))
    if len(universe) > SINGLE_WINDOW_PAIRS:
        if not continuous_search(request, universe):
            raise AnalysisError('universe_too_large_for_one_shot', 'Vũ trụ ứng viên quá lớn cho tìm kiếm một lượt; cần tìm kiếm liên tục.', 422)
        survey_runner = windowed_survey.WindowedSurvey(options.pop('graph'), options.pop('actions'), options.pop('profile'), universe=universe,
                                                      window_size=request.get('windowSize') or windowed_survey.DEFAULT_WINDOW, **options)
    else:
        eager = {**universe.summary(), 'pairs': list(universe.iter_pairs())}
        survey_runner = auto_exhaustive.ExhaustiveSurvey(options.pop('graph'), options.pop('actions'), options.pop('profile'), universe=eager, **options)
    try:
        result = survey_runner.run()
    except retry_checkpoint.CheckpointError as error:
        raise AnalysisError('checkpoint_unusable', str(error), 409) from error
    except auto_exhaustive.QueueOrderMismatch as error:
        raise AnalysisError('queue_order_mismatch', f'Thứ tự hàng đợi không còn khớp checkpoint: {error}', 409) from error
    if result['status'] == 'cancelled':
        raise AnalysisError('cancelled', 'Phân tích đã được hủy theo yêu cầu.', 409)
    if result['status'] == 'paused':
        raise AnalysisError('paused', 'Phiên khảo sát đã dừng tại checkpoint; có thể tiếp tục.', 409)
    if result['status'] == 'resource_error':
        failure = result['resource_error']
        raise AnalysisError(failure['code'], 'Lỗi tài nguyên; chưa có kết luận khoa học nào bị ghi. ' + str(failure.get('action') or ''), 409)
    witness, report = None, None
    if exhaustive_receipt.outcome_of_survey(result) == 'inconclusive':
        witness, report = exhaustive_receipt.witness_for(graph, actions, result, universe, budgets)
    receipt = exhaustive_receipt.build_receipt(result, universe, profile, budgets, witness=witness, witness_report=report)
    best = result['best']
    if best is None:
        return None, receipt
    return {**best, 'entry_name': best.get('entry_name'), 'target_name': best.get('target_name')}, receipt


def workflow_plan(request):
    """Everything the run derives from its analysis depth, in one place. An unknown depth fails closed."""
    profile = analysis_profiles.resolve(request.get('analysisDepth'), default=True)
    return {'profile': profile, 'workflow_deadline_seconds': profile['workflow_deadline_seconds'],
            'selection_deadline_seconds': analysis_profiles.selection_deadline_seconds(profile),
            'retry_capable': bool(profile['deep_retry']), 'final_limits': profile['final_analysis_limits']}


def build_gate(cfg, table, p_max, graph, actions, dataset_id):
    """The adaptive-opportunity gate as the selector's injected verdict.

    `v22.audit_task22` is exact (enumeration, finite-horizon DP, occupancy) under the frozen risk model and does
    not read a Q-table, so using it to rank candidates keeps the selector blind to anything learned.
    """
    def gate(candidate, deadline=None, enumeration=None, limits=None):
        task = {'entry': candidate['entry'], 'target': candidate['target'], 'horizon': candidate['horizon'],
                'goal_mode': candidate['goal_mode'], 'task_id': 'auto_selection_probe'}
        # `deadline` is the seconds the selector has left. It only shortens the search budget of the same exact
        # audit; the gate's thresholds are untouched, and running out is reported as a rejection reason.
        bounded = {}
        if deadline is not None:
            seconds = max(0.001, float(deadline))
            if limits is None:  # standard: exactly the screening limits the gate always used
                states, enumeration_cap, dp_cap = cfg['tasks']['screen_max_states'], SCREEN_ENUMERATION_SECONDS, SCREEN_DP_SECONDS
            else:  # deep round: the round's explicit limits (the selector's per-candidate share still bounds both)
                states, enumeration_cap, dp_cap = int(limits['max_states']), float(limits['max_seconds']), float(limits['max_seconds'])
            bounded = {'limits': {'max_states': states, 'max_seconds': min(enumeration_cap, seconds),
                                  'max_raw_paths': states},
                       'deadline_seconds': min(dp_cap, seconds),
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
    c5 = result.get('grounded_c5') or {}
    if c5.get('status') == 'complete':
        return {'trained': True, 'candidate': qf['candidate'], 'method': c5['method'], 'episodes_per_seed': c5['episodes'], 'exploration': hyper['exploration'],
                'alpha': hyper['alpha'], 'gamma': hyper['gamma'], 'alpha_schedule': hyper.get('alpha_schedule'), 'reverse_episode_replay': hyper.get('reverse_episode_replay'),
                'seeds': [c5['seed']], 'seed_count': 1, 'completed_seeds': 1, 'config_frozen': True, 'expected_return': c5['expected_return'], 'goal_probability': c5['p_goal']}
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
    not_choke = [c for c in choke if c.get('label') == 'not_choke_point']
    methods = result.get('methods') or {}
    verified = result.get('ground_truth_status') == 'complete'
    return {'integrity': result.get('integrity'),
            'artifact_manifest': result.get('artifact_manifest'),
            'ground_truth_status': result.get('ground_truth_status'),
            # A verified count exists only once the exact counterfactual ground truth completed; before that it is unknown.
            'choke_point_count': len(choke) if verified else None, 'candidate_count': len(choke),
            'hard_choke_point_count': len(hard) if verified else None,
            'not_choke_point_count': len(not_choke) if verified else None,
            'inconclusive_choke_point_count': len(choke) - len(hard) - len(not_choke),
            'all_methods_replay_valid': bool(methods) and all(m.get('replay_valid') for m in methods.values()),
            'replay_evidence_present': all('replay_evidence' in c for c in choke) if choke else None,
            'limitations': result.get('limitations')}


def evidence_level_of(result):
    """exact | verified_path_partial | scalable_summary, from what the result actually contains."""
    level = result.get('evidence_level')
    if level in verified_route.EVIDENCE_LEVELS:
        return level
    if result.get('ground_truth_status') == 'complete':
        return verified_route.EVIDENCE_EXACT
    if result.get('verified_route'):
        return verified_route.EVIDENCE_VERIFIED_PARTIAL
    return verified_route.EVIDENCE_SCALABLE_SUMMARY


def result_coverage(result, receipt):
    """Selected-task evidence, shortlist coverage and universe coverage, never mixed into one number."""
    status = result.get('task_status') or ('selected' if (result.get('dataset') or {}).get('entry') else 'not_selected')
    exact_ground_truth = result.get('ground_truth_status') == 'complete'
    gate = (result.get('adaptive_gate') or {}).get('pass')
    coverage = (receipt or {}).get('coverage') or {}
    return {'selected_task': {
                'selected': status == 'selected', 'evidence_level': evidence_level_of(result), 'gate': gate,
                'choke_points': 'verified' if exact_ground_truth else 'unknown',
                'route': 'exact' if exact_ground_truth and status == 'selected'
                         else 'verified_partial' if result.get('verified_route') else 'none'},
            'shortlist': coverage.get('shortlist', {}), 'universe': coverage.get('universe', {})}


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
    witness = receipt.get('verified_witness') if inconclusive else None
    if witness:
        result['verified_route'] = witness  # replayed, never minimal/exact; `routes` stays the exact per-method list
    result['evidence_level'] = (verified_route.EVIDENCE_EXACT if not inconclusive else
                                verified_route.EVIDENCE_VERIFIED_PARTIAL if witness else
                                verified_route.EVIDENCE_SCALABLE_SUMMARY)
    result['coverage'] = result_coverage(result, receipt)
    summary = training_summary(result, qf, seeds)
    evidence = {**evidence_summary(result), 'choke_point_count': None, 'hard_choke_point_count': None}  # not verified != 0
    result.update(
        workflow={'workflow_version': WORKFLOW_VERSION, 'mode': 'auto', 'source_filename': request.get('sourceFilename'),
                  'source_zip_sha256': request.get('sourceZipSha256'), 'dataset_id': request['datasetId'],
                  'dataset_reused': bool(request.get('datasetReused')), 'parent_run_id': request.get('parentRunId'),
                  'workflow': stages.workflow_of(request),
                  # A run that selected no task is always an auto-selection run (explicit tasks never reach this path).
                  'task_selection_mode': 'auto', 'selection_strategy': receipt.get('selection_strategy', LEGACY_STRATEGY),
                  'selector_version': receipt.get('selector_version'),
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
    plan = workflow_plan(request)  # fails closed on an unknown analysisDepth, before any work
    profile = plan['profile']
    deadline = started + plan['workflow_deadline_seconds']  # absolute; never re-granted to a child step
    dataset_id = request['datasetId']
    timing = {'workflow_budget_seconds': plan['workflow_deadline_seconds'], 'analysis_depth': profile['depth'],
              'spans': {},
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
    check_cancel(out_dir)
    mode = request.get('taskSelectionMode') or 'auto'
    explicit_mode = mode in task_scope.EXPLICIT_MODES
    explicit_value = None
    if explicit_mode:
        emit('discovering_task', detail={'selection': 'explicit', 'task_selection_mode': mode})
        explicit_value = explicit_task(request, graph, actions)  # fails closed; the selector is never run for this task
    store = None
    strategy = selection_strategy(request)
    exhaustive = strategy == candidate_universe.STRATEGY
    universe = lazy_universe.build_lazy_universe(graph, actions) if exhaustive else None
    if plan['retry_capable'] or exhaustive:
        # The persisted clock is authoritative: a resumed run keeps its original deadline and is never given more time.
        # An exhaustive run has none: each attempt is finite and supervised through the heartbeat instead.
        store = retry_checkpoint.CheckpointStore(
            out_dir / 'checkpoint.json',
            run_identity(request, graph, actions, plan,
                         scenario=explicit_value[2].get('scenario') if explicit_value else None,
                         task=explicit_value[0] if explicit_value else None, universe=universe))
        if request.get('resume'):
            stored, problem = retry_checkpoint.read(out_dir / 'checkpoint.json')
            if problem is not None:
                raise AnalysisError('checkpoint_unusable', f'Checkpoint không dùng được ({problem}); không tiếp tục.', 409)
            differing = retry_checkpoint.mismatches(stored['identity'], store.identity)
            if differing:
                raise FingerprintMismatch([d['field'] for d in differing])
        try:
            resume_info = store.begin(
                workflow_deadline_seconds=None if exhaustive else plan['workflow_deadline_seconds'],
                selection_deadline_seconds=None if exhaustive else plan['selection_deadline_seconds'])
        except retry_checkpoint.CheckpointError as error:
            raise AnalysisError('checkpoint_unusable', str(error), 409) from error
        # Exhaustive: no absolute deadline; the final analysis gets its own budget once a task is chosen.
        deadline = clock() + (plan['workflow_deadline_seconds'] if exhaustive else store.remaining('workflow'))
        timing['resume'] = resume_summary(resume_info)
    emit('verifying_graph_provenance')
    t0 = clock()
    bridge_directory = out_dir / 'neo4j_bridge'
    if request.get('resume') and bridge_directory.is_dir():
        # A resumed run re-exports the bridge: it is derived from the graph alone, and the exporter refuses an existing directory.
        shutil.rmtree(bridge_directory)
    graph_provenance = capstone_evidence.graph_provenance(
        graph, out_dir / 'neo4j_bridge', dataset_id)
    span('graph_provenance', t0)

    runner = None
    if explicit_mode:
        task, receipt, _validation = explicit_value
    elif exhaustive:
        emit('discovering_task', detail={'selection_strategy': candidate_universe.STRATEGY})
        cfg = v22.read_config()
        table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
        gate = build_gate(cfg, table, p_max, graph, actions, dataset_id)
        t0 = clock()
        task, receipt = run_exhaustive(request, out_dir, graph, actions, profile, universe, store, resume_info, gate, emit, workflow,
                                       gate_context={'cfg': cfg, 'table': table, 'p_max': p_max, 'dataset_id': dataset_id})
        span('task_selection', t0)
        # The survey has no workflow deadline; the final analysis gets its own reserve, measured from now.
        final_budget = float(profile.get('final_analysis_budget_seconds') or plan['workflow_deadline_seconds'])
        deadline = clock() + final_budget
        # The supervisor watches this stage through the heartbeat as well: it is finite and announced like an attempt.
        write_atomic(out_dir / HEARTBEAT_FILE, json.dumps(
            {'at': time.time(), 'phase': 'final_analysis', 'attempt_budget_seconds': final_budget,
             'attempt_deadline_epoch': time.time() + final_budget + THROTTLE_SECONDS,
             'commit_margin_seconds': float(profile['commit_margin_seconds'])}))
    else:
        emit('discovering_task')
        cfg = v22.read_config()
        table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
        gate = build_gate(cfg, table, p_max, graph, actions, dataset_id)

        def selection_progress(index, total, candidate):
            check_cancel(out_dir)  # a safe boundary: between two candidates
            emit('discovering_task', detail={'pair_index': index + 1, 'pair_total': total,
                                             'entry_name': candidate['entry_name'],
                                             'target_name': candidate['target_name']})

        # The selector keeps its own 360 s cap but can never outlive the workflow budget.
        budgets = {**selection.DEFAULT_BUDGETS,
                   'max_total_seconds': max(1.0, min(selection.DEFAULT_BUDGETS['max_total_seconds'], deadline - clock()))}
        runner = None
        if plan['retry_capable']:
            def retry_progress(report):
                write_atomic(out_dir / 'retry_progress.json', json.dumps(report, indent=2, ensure_ascii=False, default=str))
                last = (report['rounds'] or [{}])[-1]
                emit('discovering_task', detail={'retry_round': last.get('round'),
                                                 'retry_attempted': last.get('candidates_attempted'),
                                                 'retry_resolved': last.get('resolved'),
                                                 'retry_stop_reason': report.get('stop_reason'),
                                                 'retry_limits': last.get('limits'),
                                                 'resumed': report.get('resumed'),
                                                 'checkpoint_at': report.get('checkpoint_at'),
                                                 'elapsed_seconds': report.get('elapsed_seconds'),
                                                 'remaining_seconds': report.get('remaining_seconds'),
                                                 'reused_attempts': report.get('reused_attempts')})
            runner = deep_retry.DeepRetryRunner(
                graph, actions, profile, gate=gate, budgets=budgets, clock=clock,
                deadline=(clock() + store.remaining('selection')) if store is not None
                else started + plan['selection_deadline_seconds'],
                cancel_check=lambda: cancel_requested(out_dir), on_progress=retry_progress,
                store=store, resume_info=resume_info if store is not None else None)
        t0 = clock()
        task, receipt = selection.select_task(graph, actions, budgets=budgets, gate=gate, progress=selection_progress,
                                              retry_capable=plan['retry_capable'], retry_runner=runner,
                                              analysis_profile=profile)
        span('task_selection', t0)
        if runner is not None and runner.report.get('cancelled'):
            raise AnalysisError('cancelled', 'Phân tích sâu đã được hủy theo yêu cầu.', 409)
    timing['selector'] = receipt.get('timing')
    receipt['mode'] = receipt['mode'] if explicit_mode else 'auto'
    receipt['resume'] = resume_summary(resume_info) if store is not None else None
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
                        'goalMode': task['goal_mode'], 'horizon': task['horizon'], 'datasetSha256': request.get('sourceZipSha256')}

    def analyze_progress(phase, fraction):
        stage = PHASE_TO_STAGE.get(phase, 'enumerating_paths')
        detail = {'phase': phase}
        if stage == 'training' and fraction and fraction > 0.5 and seeds:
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
    check_cancel(out_dir)
    task_proof = None if explicit_mode else task_evidence.build(graph, actions, task, task.get('_parts'))
    span('evidence_build', t0)
    analysis_timing = {}
    t0 = clock()
    result = unified_v22.analyze(analysis_request, graph, actions, config, analyze_progress,
                                 run_id=out_dir.name, evidence=task_proof, deadline=deadline,
                                 timings=analysis_timing, limits=plan['final_limits'])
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
                          'workflow': workflow, 'analysis_depth': profile['depth'], 'task_selection_mode': mode,
                          'selection_strategy': strategy, 'selector_version': receipt.get('selector_version'),
                          'workflow_deadline_seconds': plan['workflow_deadline_seconds'],
                          'commit_margin_seconds': profile['commit_margin_seconds'],
                          'stages': [stage for stage, _, _ in stages.STAGES_BY_WORKFLOW[workflow]],
                          'elapsed_seconds': round(clock() - started, 3)}
    result['task_selection'] = receipt
    result['evidence_level'] = evidence_level_of(result)
    result['coverage'] = result_coverage(result, receipt)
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
    if store is not None and runner is None:
        store.finish('exhaustive_completed' if exhaustive else 'explicit_task_completed')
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
                                                         'http': error.http,
                                                         **({'fields': error.fields} if hasattr(error, 'fields') else {})},
                                                        ensure_ascii=False))
        return 2
    except Exception as error:  # noqa: BLE001 - surfaced to the caller, never swallowed
        write_atomic(out_dir / 'error.json', json.dumps(
            {'code': 'internal_error', 'message': f'{type(error).__name__}: {error}',
             'trace': traceback.format_exc()[-1500:], 'http': 500}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
