"""Read-only view of how the RL component was developed: V2.1 negative control -> V2.2 (final) -> V2.3 (ablation).

Everything here is read from artifacts that already exist. Nothing is trained, recomputed from a policy, or written:
the only derived numbers are per-seed counts over values the artifacts already store, and each such field says so.
A missing or unreadable artifact turns its stage into `status: "missing"`/`"error"` with `null` data --- never a 0.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

CONTRACT = 'RL_DEVELOPMENT_V1'

V2_1_STATUS = 'outputs/v2_1/V2_1_STATUS.json'
RISK_FREEZE = 'configs/v2_2_risk_freeze.yaml'
PILOT_VERDICT = 'outputs/v2_2/pilot/PILOT_VERDICT.json'
TUNING_PLAN = 'configs/v2_2_tuning_plan_v1.yaml'
TUNING = 'outputs/v2_2/tuning/20261024T092558Z/tuning_result.json'
CONFIRMATION = 'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json'
EXTENSION = 'outputs/v2_2/extension/20261024T100057Z/extension_result.json'
Q_FREEZE = 'configs/v2_2_q_config_frozen_v1.yaml'
V2_2_VERDICT = 'outputs/v2_2/V2_2_VERDICT.json'
V2_3_MANIFEST = 'outputs/v2_3/ARCHIVE_MANIFEST.json'
V2_3_CAPACITY = 'outputs/v2_3/capacity_audit/20261024T101828Z/capacity_audit_summary.json'
V2_3_CONFIRMATION = 'outputs/v2_3/confirmation/20261024T104201Z/confirmation_result.json'

# Same comparison rule the unified result uses for its win/tie/loss table (unified_v22.run_methods).
TIE_EPSILON = 1e-9
BASELINES = (('bfs', 'q_minus_bfs'), ('static_dijkstra', 'q_minus_static'),
             ('replanning_dijkstra', 'q_minus_replan'))


class _Reader:
    """Reads artifacts under `root` and remembers each one's SHA-256 for the provenance list."""

    def __init__(self, root):
        self.root = Path(root)
        self.sources = {}

    def _bytes(self, rel):
        data = (self.root / rel).read_bytes()
        self.sources[rel] = hashlib.sha256(data).hexdigest()
        return data

    def json(self, rel):
        return json.loads(self._bytes(rel).decode('utf-8'))

    def yaml(self, rel):
        return yaml.safe_load(self._bytes(rel).decode('utf-8-sig'))

    def sha(self, rel):
        return self.sources.get(rel) or hashlib.sha256((self.root / rel).read_bytes()).hexdigest()


def _mean(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return sum(values) / len(values) if values else None


def win_tie_loss(seeds, key):
    """Counts over the per-seed differences the artifact stores; `None` when the artifact has none."""
    diffs = [s.get(key) for s in seeds if isinstance(s.get(key), (int, float))]
    if not diffs:
        return None
    return {'win': sum(d > TIE_EPSILON for d in diffs), 'tie': sum(abs(d) <= TIE_EPSILON for d in diffs),
            'loss': sum(d < -TIE_EPSILON for d in diffs), 'seeds': len(diffs)}


def cluster_row(cluster, seeds, gate=None, exact_values=None):
    """Per-cluster metrics. Only aggregates of per-seed values present in the artifact."""
    replay = [(s.get('nominal_replay') or {}).get('valid') for s in seeds]
    invalid = [s.get('invalid_actions') for s in seeds if isinstance(s.get('invalid_actions'), (int, float))]
    first = [s.get('first_success_episode') for s in seeds if isinstance(s.get('first_success_episode'), int)]
    q_over_dp = [s.get('q_over_dp') for s in seeds if isinstance(s.get('q_over_dp'), (int, float))]
    return {
        'cluster': cluster.get('cluster'), 'task_id': cluster.get('task_id'),
        'seeds': [s.get('seed') for s in seeds],
        'episodes': next((s.get('episodes') for s in seeds if s.get('episodes')), cluster.get('episodes')),
        'gate_pass': None if gate is None else bool(gate.get('pass')),
        'mean_q_over_dp': (gate or {}).get('means', {}).get('q_over_dp', _mean(q_over_dp)),
        'min_q_over_dp': min(q_over_dp) if q_over_dp else None,
        'q_over_dp_per_seed': q_over_dp,
        'win_tie_loss': {name: win_tie_loss(seeds, key) for name, key in BASELINES},
        'win_tie_loss_derivation': 'per-seed q_minus_* stored in the artifact; tie when |difference| <= 1e-9',
        'replay_valid_all': (all(v is True for v in replay) if replay and None not in replay else None),
        'invalid_actions_total': sum(invalid) if invalid else None,
        'q_table_size_mean': _mean([s.get('q_table_size') for s in seeds]),
        'first_success_episode_max': max(first) if first else None,
        'training_success_rate_mean': _mean([s.get('training_success_rate') for s in seeds]),
        'switch_accuracy_weighted_mean': _mean([s.get('switch_accuracy_weighted') for s in seeds]),
        'exact_values': exact_values,
    }


def _stage(stage_id, order, title, outcome, build, reader, paths):
    """Run one stage builder; a missing or malformed artifact never breaks the whole page."""
    row = {'id': stage_id, 'order': order, 'title': title, 'outcome': outcome, 'status': 'available',
           'data': None, 'error': None, 'sources': paths}
    try:
        row['data'] = build(reader)
    except FileNotFoundError as error:
        row.update(status='missing', error=f'artifact not found: {Path(error.filename or "").name or error}')
    except (OSError, ValueError, KeyError, TypeError, IndexError, yaml.YAMLError) as error:
        row.update(status='error', error=f'{type(error).__name__}: {error}')
    return row


def _v2_1(r):
    status = r.json(V2_1_STATUS)
    return {'conclusion': status.get('conclusion'), 'statement': status.get('statement'),
            'not_claimed': status.get('not_claimed'), 'totals': status.get('totals'),
            'inconclusive_pairs': status.get('inconclusive_pairs'),
            'q_learning_trained': status.get('q_learning_trained'),
            'holdout_generated': status.get('holdout_generated'), 'hashes_ok': status.get('hashes_ok')}


def _risk_freeze(r):
    from rladpath.experiment_v2 import freeze_v22
    freeze = r.yaml(RISK_FREEZE) or {}
    verdict = r.json(V2_2_VERDICT)
    internal = freeze.get('freeze_sha256')
    try:  # the existing verifier only reads files
        freeze_v22.verify_freeze(r.root / RISK_FREEZE, r.root)
        verified, problem = True, None
    except (ValueError, OSError, KeyError) as error:
        verified, problem = False, str(error)
    return {'status': freeze.get('risk_model_status'), 'version': freeze.get('version'),
            'calibrated': freeze.get('calibrated'), 'formula': freeze.get('formula'), 'p_max': freeze.get('p_max'),
            'frozen_file_count': len(freeze.get('frozen_files') or {}),
            'file_sha256': r.sha(RISK_FREEZE), 'declared_freeze_sha256': internal,
            'verdict_risk_freeze_sha256': verdict.get('risk_freeze_sha256'),
            'consistent_with_verdict': (internal == verdict.get('risk_freeze_sha256')) if internal else None,
            'verified': verified, 'verification_problem': problem}


def _pilot(r):
    pilot = r.json(PILOT_VERDICT)
    return {'verdict': pilot.get('verdict'), 'comparisons': pilot.get('comparisons_seed_cluster'),
            'q_over_dp_range': pilot.get('q_over_dp_range'), 'invalid_actions': pilot.get('invalid_actions'),
            'replay_valid_all': pilot.get('replay_valid_all'), 'failed_conditions': pilot.get('failed_conditions'),
            'original_gate_unchanged': pilot.get('original_gate_unchanged'), 'note': pilot.get('note')}


def _tuning(r):
    tuning = r.json(TUNING)
    plan = r.yaml(TUNING_PLAN) or {}
    candidates = []
    for name, candidate in sorted(tuning['candidates'].items()):
        hyper = candidate.get('hyperparameters') or {}
        scores = (tuning.get('selection_scores') or {}).get(name)
        candidates.append({
            'candidate': name, 'description': hyper.get('description'), 'episodes': candidate.get('episodes'),
            'exploration': hyper.get('exploration'), 'alpha': hyper.get('alpha'), 'gamma': hyper.get('gamma'),
            'amended_gate_pass': candidate.get('amended_gate_pass'),
            'selection_scores': scores,
            'clusters': [cluster_row(c, c.get('seeds') or [], c.get('gate')) for c in candidate.get('clusters', [])],
            'selected': name == tuning.get('selected')})
    return {'selected': tuning.get('selected'), 'selection_basis': tuning.get('selection_basis'),
            'selection_forbidden_inputs': plan.get('selection_forbidden_inputs'),
            'selection_tolerance': plan.get('selection_tolerance'), 'candidates': candidates}


def _confirmation(r):
    result = r.json(CONFIRMATION)
    exact = {row['cluster']: {k: v for k, v in row.items() if k != 'cluster'} for row in result.get('exact_values', [])}
    return {'selected_candidate': result.get('selected_candidate'), 'training_seeds': result.get('training_seeds'),
            'hyperparameters': result.get('hyperparameters'), 'pass': result.get('pass'),
            'clusters': [cluster_row(c, c.get('seeds') or [], c.get('gate'), exact.get(c.get('cluster')))
                         for c in result.get('clusters', [])]}


def _extension(r):
    result = r.json(EXTENSION)
    adaptive = {row.get('template'): bool((row.get('gate') or {}).get('pass')) for row in result.get('gate', [])}
    choke = {row.get('task_id'): {'ground_truth_status': row.get('ground_truth_status'),
                                  'universe_size': row.get('universe_size'),
                                  'q_learning': (row.get('metrics') or {}).get('q_learning'),
                                  'bfs': (row.get('metrics') or {}).get('bfs'),
                                  'static_dijkstra': (row.get('metrics') or {}).get('static_dijkstra')}
             for row in result.get('choke_validation', [])}
    clusters = []
    for row in result.get('q_validation', []):
        name = row.get('cluster')
        clusters.append({**cluster_row(row, row.get('seeds') or [], row.get('gate'), row.get('exact_values')),
                         'adaptive_gate_pass': adaptive.get(name), 'choke_ranking': choke.get(name)})
    graph = result.get('graph') or {}
    return {'graph': {k: graph.get(k) for k in ('seed', 'nodes', 'edges', 'actions', 'dataset_class', 'zip_sha256')},
            'adaptive_gate_pass': result.get('gate_pass'), 'q_validation_pass': result.get('q_validation_pass'),
            'clusters': clusters}


def _v2_2_final(r):
    verdict = r.json(V2_2_VERDICT)
    qf = r.yaml(Q_FREEZE) or {}
    expected = verdict.get('artifacts') or {}
    return {'closed': verdict.get('closed'), 'verdicts': verdict.get('verdicts'),
            'q_configuration': verdict.get('q_configuration'),
            'q_freeze_file_sha256': r.sha(Q_FREEZE), 'q_freeze_candidate': qf.get('candidate'),
            'policy_value': verdict.get('policy_value'), 'choke_ranking_t4_t6': verdict.get('choke_ranking_t4_t6'),
            'artifact_integrity': {rel: {'expected': digest, 'actual': r.sha(rel), 'match': r.sha(rel) == digest}
                                   for rel, digest in expected.items()},
            'next': verdict.get('next')}


def _v2_3_capacity(r):
    summary = r.json(V2_3_CAPACITY)
    return {'training_run': summary.get('training_run'),
            'clusters': [{k: c.get(k) for k in ('cluster', 'exact_reachable_states', 'decision_states',
                                                 'state_action_pairs', 'switch_states', 'training_episodes_current',
                                                 'q_table_states_mean', 'state_coverage_mean',
                                                 'q_over_dp_current', 'q_over_dp_current_source',
                                                 'learning_curve_q_over_dp_mean')}
                         for c in summary.get('clusters', [])]}


def _v2_3_confirmation(r):
    manifest = r.json(V2_3_MANIFEST)
    result = r.json(V2_3_CONFIRMATION)
    return {'status': result.get('status'), 'candidate': result.get('candidate'), 'seeds': result.get('seeds'),
            'promotion_status': manifest.get('promotion_status'), 'reason': manifest.get('reason'),
            'review2_primary': manifest.get('review2_primary'), 'notes': manifest.get('notes'),
            'choke_used_for_verdict': result.get('choke_used_for_verdict'),
            'comparison_with_v2_2': result.get('comparison_with_v2_2'),
            'clusters': [cluster_row(c, c.get('seeds') or [], c.get('gate'), c.get('exact_values'))
                         for c in result.get('clusters', [])],
            'artifact_integrity': [{'path': a.get('path'), 'role': a.get('role'), 'expected': a.get('sha256'),
                                    'actual': _safe_sha(r, a.get('path')),
                                    'match': _safe_sha(r, a.get('path')) == a.get('sha256')}
                                   for a in manifest.get('artifacts', [])]}


def _safe_sha(r, rel):
    try:
        return r.sha(rel) if rel else None
    except OSError:
        return None


STAGES = (
    ('v2_1_negative_control', 'V2.1 — đối chứng âm', 'negative_control', _v2_1, [V2_1_STATUS]),
    ('v2_2_risk_freeze', 'V2.2 — khóa mô hình rủi ro', 'frozen', _risk_freeze, [RISK_FREEZE, V2_2_VERDICT]),
    ('v2_2_pilot', 'V2.2 — pilot', 'failed', _pilot, [PILOT_VERDICT]),
    ('v2_2_tuning', 'V2.2 — tuning ứng viên A–D', 'selected', _tuning, [TUNING, TUNING_PLAN]),
    ('v2_2_confirmation', 'V2.2 — xác nhận t1–t3 (Candidate C)', 'passed', _confirmation, [CONFIRMATION]),
    ('v2_2_extension', 'V2.2 — mở rộng cấu trúc t4–t6', 'partial', _extension, [EXTENSION]),
    ('v2_2_final', 'V2.2 — kết luận cuối (bằng chứng chính)', 'final', _v2_2_final, [V2_2_VERDICT, Q_FREEZE]),
    ('v2_3_capacity', 'V2.3 — kiểm tra năng lực (capacity audit)', 'diagnostic', _v2_3_capacity, [V2_3_CAPACITY]),
    ('v2_3_confirmation', 'V2.3 — xác nhận (thất bại, không thăng hạng)', 'not_promoted', _v2_3_confirmation,
     [V2_3_MANIFEST, V2_3_CONFIRMATION]),
)

LIMITATIONS = [
    'Mọi số liệu được đọc từ artifact có sẵn; trang này không huấn luyện lại và không ghi artifact.',
    'Exact DP là oracle: Q/DP ≤ 1, Q-learning không vượt DP.',
    'Đồ thị là đồ thị tổng hợp/kiểm soát (ADSynth + overlay), không phải môi trường AD thật.',
    'W/T/L lịch sử được đếm từ chênh lệch theo seed lưu trong artifact, cùng quy tắc với kết quả hợp nhất.',
    'V2.3 là thí nghiệm ablation đã thất bại khi xác nhận và không được dùng cho Review 2.',
]


def build(root):
    reader = _Reader(root)
    stages = [_stage(stage_id, index + 1, title, outcome, builder, reader, paths)
              for index, (stage_id, title, outcome, builder, paths) in enumerate(STAGES)]
    for stage in stages:
        stage['sources'] = [{'path': rel, 'sha256': reader.sources.get(rel)} for rel in stage['sources']]
    final = next((s['data'] for s in stages if s['id'] == 'v2_2_final' and s['data']), None)
    return {'contract': CONTRACT, 'read_only': True, 'final_family': 'V2.2',
            'final_candidate': ((final or {}).get('q_configuration') or {}).get('candidate'),
            'v2_3_role': 'ablation_not_promoted', 'dp_role': 'oracle',
            'available_stages': sum(s['status'] == 'available' for s in stages), 'stage_count': len(stages),
            'stages': stages, 'limitations': LIMITATIONS}
