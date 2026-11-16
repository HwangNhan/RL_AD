"""Read-only report-evidence view (contract goal-a-v4-report-evidence-view-v1).

GET /api/research/goal-a-v4/report-evidence

Serves the report numbers that the Research Results page did not show yet: verified chokes on the 41 registered tasks
(report Section 4.9.1), hotspot recurrence versus chokes (4.9.2), node chokes and the technique risk matrix (4.9.3),
the p_f/p_d and reward sensitivity runs (4.11), the development rounds (Appendix B, Table 41), the T2 out-of-sample check
(Table 43), the Demo-readiness record (Table 46) and the failed gates. Fail-closed like the other research views:
* the 615-run release chain must verify (`verify_release`), otherwise 503;
* every source file must match the SHA-256 pinned below, otherwise 503 with the failing name; no partial numbers.
Package files carry the same digests as the report's evidence package SHA256SUMS. Nothing is trained or re-run; the values
are read from the pinned files or aggregated from their rows (mean / median / sum / count), as in the report.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import statistics

from fastapi import APIRouter, HTTPException

from rladpath.paths import CODE_ROOT

from .goal_a_v4_integrity import IntegrityError, verify_release

router = APIRouter()
VIEW_CONTRACT = 'goal-a-v4-report-evidence-view-v1'
PKG = 'report/RL_ADPath_Evidence_Package_v3/outputs/review3'
OUT = 'outputs/review3'
F = {
    'tasks': (f'{PKG}/v4_full_rerun_20261114/choke/TASK_VERIFICATION.csv',
              '1385ca78e0bf1a3922524ed293b84115cf6594a8a6344eb84505b73c8131c1c9', 'Choke verification of the 41 tasks'),
    'unique': (f'{PKG}/v4_full_rerun_20261114/CHOKE_UNIQUE.json',
               '82ae87417d6fb6851945d3461197a32309b94f5bb8aaa628dc096dc1a55cb713', 'Distinct chokes and cut sets'),
    'pfpd': (f'{PKG}/v4_full_rerun_20261114/pfpd/sensitivity_by_profile.csv',
             'e3854a32932c6cf39637ec2131f3dbc167c05403bdd119939907292f04c6fe19', 'p_f/p_d sensitivity by profile'),
    'reward': (f'{PKG}/v4_full_rerun_20261114/reward/sensitivity_by_profile.csv',
               'c38b5f0acf5a7f1f86196320bb6269edcb29b8553a7e32b3ff15266484bafad7', 'Reward sensitivity by profile'),
    'devK4': (f'{PKG}/rl_goal_a_v4_k4_hybrid_v1/DEVELOPMENT_RESULTS.csv',
              '876b141f8e8751af67f1cbc64e1643d174995cfbec8676ee28e36b063133019e', 'Development results: C5, K1, K4'),
    'selK4': (f'{PKG}/rl_goal_a_v4_k4_hybrid_v1/DEVELOPMENT_SELECTION.json',
              'abbf0e91f09110bc7731062611c288df561a96002a4f51becf84fc4187218ee4', 'K4 selection record'),
    'devK': (f'{PKG}/rl_goal_a_v4_final_technical_closure_v1/DEVELOPMENT_RESULTS.csv',
             'fd2242d7823fb67e422e98b1801689527a5b5dea6244c645dfbdabe1168c3b16', 'Development results: K0-K3'),
    'devT2': (f'{PKG}/rl_goal_a_v4_t2_staged_v1/DEVELOPMENT_RESULTS.csv',
              '01dc39f62444db6d228c47385a9cefa896f084ee0b2fab94ebc6f47ec13f62f4', 'Development results: T2'),
    'selT2': (f'{PKG}/rl_goal_a_v4_t2_staged_v1/DEVELOPMENT_SELECTION.json',
              'cc9eb2884a06667042363f8eb8905b0d871a1d67140ece5eac7f406f4593eb33', 'T2 staged selection record'),
    'demo': (f'{PKG}/rl_goal_a_v4_t2_demo_readiness_v1/DEMO_READINESS.json',
             'b1a2e0f6b049df96bd675e6de7008df58d149cb7ddf8e9f12b1c857a6bbd78ce', 'Demo-readiness record'),
    'align': (f'{OUT}/v4_proposal_alignment_v1/SUMMARY.json',
              'b3751e763df93fcb2d44a562c50aa79c8ee0768c770b4ffa7dc36aa762f661cf', 'Node chokes and technique matrix'),
    'nodes': (f'{OUT}/v4_proposal_alignment_v1/NODE_CHOKES.csv',
              '70acaf7b3d75150924440af434233659da8b2ed212db3893b4b61db56e5b69e3', 'Node-choke table'),
    'oos': (f'{OUT}/rl_goal_a_v4_t2_oos_eval_v1/OOS_EVALUATION.json',
            '3552e949cd565a07fa9c96c0711d75a069529774e4af069e52f8fe549d1cc03b', 'T2 out-of-sample evaluation'),
    'oosRows': (f'{OUT}/rl_goal_a_v4_t2_oos_eval_v1/OOS_RESULTS.csv',
                'c8b6d1cea118cd52e232d476c7d524e1a8e16d66d29fbc5fcbfe9d80a534b8fc', 'T2 out-of-sample task table'),
}
PROFILES = ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE')
REGIMES = (('base', 'Base (registered)'), ('narrow', 'p_f/p_d narrow [0, 0.1]'), ('wide', 'p_f/p_d wide [0, 0.3]'),
           ('det25', 'Detection −25'), ('det100', 'Detection −100'), ('step5', 'Step −5'))
# (label, file key, policy column value): the order and names of report Table 41
DEV = (('C5-50k (K0)', 'devK4', 'C5'), ('K1-50k', 'devK4', 'K1'), ('K4-A (N0 = 100)', 'devK4', 'K4-A'),
       ('K4-B (N0 = 500)', 'devK4', 'K4-B'), ('K4-C (N0 = 2,000)', 'devK4', 'K4-C'), ('C5-200k (K2)', 'devK', 'K2'),
       ('K1-200k (K3)', 'devK', 'K3'), ('T2 Staged', 'devT2', 'T2'))
EQUAL_TOL = 1e-9


class EvidenceIntegrityError(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _load():
    out = {}
    for key, (rel, sha, label) in F.items():
        try:
            data = (CODE_ROOT / rel).read_bytes()
        except OSError as error:
            raise EvidenceIntegrityError(f'missing:{label}') from error
        if hashlib.sha256(data).hexdigest() != sha:
            raise EvidenceIntegrityError(f'sha_mismatch:{label}')
        out[key] = data
    return out


def _csv(data):
    return list(csv.DictReader(io.StringIO(data.decode('utf8'))))


def _num(value):
    x = float(value)
    if x != x or x in (float('inf'), float('-inf')):
        raise EvidenceIntegrityError('non_finite_value')
    return x


def _chokes(rows, unique):
    per = []
    for p in PROFILES:
        rs = [r for r in rows if r['profile'] == p]
        per.append({'profile': p, 'tasks': len(rs), 'candidates': sum(int(r['candidates']) for r in rs),
                    'tasksWithSingleEdgeChoke': sum(r['single_edge_choke_status'] == 'FOUND' for r in rs),
                    'verifiedChokes': sum(int(r['verified_chokes']) for r in rs),
                    'minimalCutSets': sum(int(r['verified_minimal_cut_sets']) for r in rs)})
    total = {k: sum(x[k] for x in per) for k in ('tasks', 'candidates', 'tasksWithSingleEdgeChoke', 'verifiedChokes', 'minimalCutSets')}
    return {'perProfile': per, 'total': total,
            'inconclusive': sum(int(r['inconclusive_total']) for r in rows),
            'fullModelProvenChokes': sum(int(r['chokes_full_model_proven']) for r in rows),
            'coverageComplete': sum(r['coverage_complete'] == 'True' for r in rows),
            'distinctChokeEdges': unique['chokes_unique_edges'], 'distinctChokeEdgesByType': unique['choke_unique_edges_by_type'],
            'distinctCutSets': unique['cut_sets_unique'], 'edgesInCutSets': unique['edges_in_cut_sets_unique'],
            'mostSharedChokeTaskCount': unique['most_shared_choke_edge_task_count']}


def _sensitivity(pfpd, reward):
    idx = {}
    for rows in (pfpd, reward):
        for r in rows:
            key = (r['profile'], r['regime'])
            val = {'runs': int(r['runs']), 'qMinusDijkstra': _num(r['q_minus_dijkstra']), 'dpMinusQ': _num(r['dp_minus_q'])}
            if key in idx and idx[key] != val:              # the base regime appears in both files: it must agree
                raise EvidenceIntegrityError('sensitivity_base_disagrees')
            idx[key] = val
    return {'regimes': [{'id': k, 'label': lab} for k, lab in REGIMES],
            'rows': [{'profile': p, 'cells': {k: idx.get((p, k)) for k, _ in REGIMES}} for p in PROFILES]}


def _development(files):
    rows = {k: _csv(files[k]) for k in ('devK4', 'devK', 'devT2')}
    out = []
    for label, key, pol in DEV:
        col = 'candidate' if key == 'devK' else 'policy'
        rs = [r for r in rows[key] if r[col] == pol]
        if not rs:
            raise EvidenceIntegrityError(f'development_rows_missing:{pol}')
        g = lambda c: [_num(r[c]) for r in rs]  # noqa: E731
        out.append({'policy': label, 'tasks': len(rs), 'seeds': int(rs[0]['seeds']),
                    'meanQMinusDijkstra': statistics.mean(g('q_minus_dijkstra')), 'medianQMinusDijkstra': statistics.median(g('q_minus_dijkstra')),
                    'meanDpMinusQ': statistics.mean(g('dp_minus_q')), 'medianDpMinusQ': statistics.median(g('dp_minus_q')),
                    'medianSeedStd': statistics.median(g('q_seed_std')), 'medianFallback': statistics.median(g('fallback_rate'))})
    return out


def _oos(ev, rows):
    out = []
    for pol in ('T2', 'C5-50k', 'K1-50k'):
        s = ev['stats'][pol]
        out.append({'policy': pol, 'tasks': s['n_tasks'], 'winDrawLoss': s['win_draw_loss'], 'meanQMinusDijkstra': s['mean'],
                    'medianQMinusDijkstra': s['median'], 'bootstrap95': s['bootstrap95_mean'], 'meanDpMinusQ': s['mean_dp_minus_q'],
                    'medianDpMinusQ': s['median_dp_minus_q'], 'tasksEqualDp': sum(_num(r[f'{pol}_dp_minus_q']) <= EQUAL_TOL for r in rows),
                    'medianSeedStd': s['median_seed_std'], 'maxSeedStd': s['max_seed_std'],
                    'meanQMinusMyopic': s['mean_q_minus_myopic'], 'medianQMinusMyopic': s['median_q_minus_myopic'],
                    'qAboveDpRuns': s.get('q_above_dp_runs'), 'initialStopRuns': s.get('initial_stop_runs')})
    return {'label': ev['label'], 'runsComplete': ev['runs_complete'], 'expected': ev['expected'], 'policies': out,
            'failedGates': ev['failed_gates'], 'gateV1Note': ev['gate_V1_note'], 'decision': ev['decision']}


def _demo(d):
    out = []
    for name, v in d['demos'].items():
        out.append({'demo': name, 'q': v['q']['return'], 'dijkstra': v['dijkstra'], 'dp': v['dp'], 'c5JobQ': v['c5_reference_q'],
                    'initialStop': v['initial_stop'],
                    'fallbackT2': {'count': v['fallback']['fallback_unseen_state'], 'of': v['fallback']['decisions']},
                    'fallbackC5': {'count': v['fallback_c5_reference']['fallback_unseen_state'], 'of': v['fallback_c5_reference']['decisions']},
                    'gates': {g: bool(v[g]['passed'] if isinstance(v[g], dict) else v[g]) for g in ('D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7')},
                    'passed': v['passed']})
    return {'contract': d['contract'], 'episodes': d['episodes'], 'allPassed': d['all_passed_D1_D7'], 'demos': out}


def payload():
    verify_release()                                                 # IntegrityError -> 503 below
    files = _load()
    unique = json.loads(files['unique'])
    align = json.loads(files['align'])
    nodes = [r for r in _csv(files['nodes']) if r['verdict'] == 'NODE_CHOKE']
    rec = align['recurrence']['dp']
    sel_k4 = json.loads(files['selK4'])
    sel_t2 = json.loads(files['selT2'])
    return {
        'viewContract': VIEW_CONTRACT, 'integrity': 'verified',
        'chokes': _chokes(_csv(files['tasks']), unique),
        'hotspots': {'tasks': rec['tasks'], 'edgesAttemptedEveryEpisode': rec['edges_attempted_every_episode'],
                     'topEdgeIsVerifiedChoke': rec['top_occupancy_edge_is_verified_choke'],
                     'tasksWithoutChokeTopEdgeClass': rec['tasks_without_choke_top_edge_class'],
                     'minOccupancyOfChokes': rec['min_occupancy_of_used_chokes'], 'policy': 'DP-optimal attacker (exact occupancy)'},
        'nodeChokes': {'nodesTested': align['nodes_tested'], 'nodeChokes': align['node_chokes'],
                       'byType': {t: sum(r['node_type'] == t for r in nodes) for t in sorted({r['node_type'] for r in nodes})},
                       'tasksWithAnyNodeChoke': align['tasks_with_any_node_choke'],
                       'tasksWithSingleEdgeChoke': align['tasks_with_single_edge_choke'],
                       'chokesRechecked': align['verified_chokes_rechecked']},
        'techniqueMatrix': [{'actionType': t['action_type'], 'tasks': t['tasks'], 'meanPs': t['mean_p_s'], 'meanPd': t['mean_p_d'],
                             'dpAttempts': t['mean_dp_expected_attempts'], 'deltaPGoalIfBlocked': t['mean_delta_p_goal_if_blocked'],
                             'inconclusiveTasks': t['inconclusive_tasks'], 'tasksUnreachableIfBlocked': t['tasks_goal_unreachable_if_blocked'],
                             'verifiedChokes': t['verified_chokes'], 'mitre': t['mitre']}
                            for t in sorted(align['technique_table'], key=lambda t: -t['mean_delta_p_goal_if_blocked'])],
        'sensitivity': _sensitivity(_csv(files['pfpd']), _csv(files['reward'])),
        'development': {'rows': _development(files), 'k4Decision': sel_k4['decision'], 'k4FailedGates': sel_k4['failed_gates'],
                        't2Decision': sel_t2['decision'], 't2FailedGates': sel_t2['failed_gates']},
        'oos': _oos(json.loads(files['oos']), _csv(files['oosRows'])),
        'demoReadiness': _demo(json.loads(files['demo'])),
        'sources': [{'name': label, 'path': rel, 'sha256': sha} for rel, sha, label in F.values()],
    }


@router.get('/api/research/goal-a-v4/report-evidence')
def report_evidence():
    try:
        return payload()
    except IntegrityError as error:
        raise HTTPException(503, {'code': 'results_integrity_failed', 'reason': getattr(error, 'reason', str(error))}) from error
    except EvidenceIntegrityError as error:
        raise HTTPException(503, {'code': 'report_evidence_integrity_failed', 'reason': error.reason}) from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise HTTPException(503, {'code': 'report_evidence_integrity_failed', 'reason': 'content_unreadable'}) from error
