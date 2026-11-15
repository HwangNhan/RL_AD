"""Read-only T2-vs-C5 research and model-development numbers (contract goal-a-v4-t2-registered-view-v1).

GET /api/research/goal-a-v4/t2-registered

Serves the T2 run on the 615 registered identities (2026-11-14) and the T2 release record, for direct display on the
Research Results and Model Development History pages. Fail-closed like the 615 endpoint:
* the 615-run release chain must verify (`verify_release`), otherwise 503;
* every source file must match the SHA-256 pinned below (the same digests as the report's evidence package SHA256SUMS),
  otherwise 503 with the failing name; no partial numbers, no fallback values.
Nothing is recomputed from runs and nothing is trained; aggregates are read or derived from the pinned task table.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re

from fastapi import APIRouter, HTTPException

from rladpath.paths import CODE_ROOT

from .goal_a_v4_integrity import IntegrityError, verify_release
from . import grounded_v4_q_policy as qp

router = APIRouter()
VIEW_CONTRACT = 'goal-a-v4-t2-registered-view-v1'
T2_DIR = 'report/RL_ADPath_Evidence_Package_v3/outputs/review3/v4_t2_registered_tasks_20261114'
PINNED = {
    f'{T2_DIR}/SUMMARY.json': '6491b04d6b84123c3bbefbb0bb8eba88a70422924b33607dff9bcaa515f44f8d',
    f'{T2_DIR}/SEED_VARIANCE.json': '02a852110deb1fd3a96818aec41cf90eb0fcf3bb96100f48a59c33a0f0f4c1f7',
    f'{T2_DIR}/T2_TASKS.csv': 'a7399a350120e0bd41dedabc1cab1a212cddde6610fa6419ede9a9cb85b77e67',
    f'{T2_DIR}/PLAN.md': 'd96f8ff96218de172721f4ec6bbe2542c5a82480f2e0ef8a3ae6194346382f31',
    qp.T2_RELEASE_RECORD: 'baa8c10b9de76f27959be86eeadc7d157f9e6ece562318c2db605dd5bacab0bf',
}
LABELS = {f'{T2_DIR}/SUMMARY.json': 'T2 registered-task summary', f'{T2_DIR}/SEED_VARIANCE.json': 'Seed variance (T2 and C5)',
          f'{T2_DIR}/T2_TASKS.csv': 'Task-level table (41 tasks)', f'{T2_DIR}/PLAN.md': 'Pre-run plan of the T2 registered run',
          qp.T2_RELEASE_RECORD: 'T2 engineering release decision'}
EQUAL_TOL = 1e-9
PROFILES = ('ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE')


class ViewIntegrityError(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def _load():
    out = {}
    for rel, sha in PINNED.items():
        path = CODE_ROOT / rel
        try:
            data = path.read_bytes()
        except OSError as error:
            raise ViewIntegrityError(f'missing:{LABELS[rel]}') from error
        if hashlib.sha256(data).hexdigest() != sha:
            raise ViewIntegrityError(f'sha_mismatch:{LABELS[rel]}')
        out[rel] = data
    return out


def _fraction(text, label):
    """'6/56' style counts in the release record's published limitation, e.g. '6/56 = 10.7 %' and 'C5: 3/42'."""
    m = re.search(label + r'[^0-9]*(\d+)/(\d+)', text)
    return {'count': int(m.group(1)), 'of': int(m.group(2)), 'rate': int(m.group(1)) / int(m.group(2))} if m else None


def payload():
    verified = verify_release()                                     # IntegrityError -> 503 below
    files = _load()
    summary = json.loads(files[f'{T2_DIR}/SUMMARY.json'])
    seeds = json.loads(files[f'{T2_DIR}/SEED_VARIANCE.json'])
    release = json.loads(files[qp.T2_RELEASE_RECORD])
    rows = list(csv.DictReader(io.StringIO(files[f'{T2_DIR}/T2_TASKS.csv'].decode('utf8'))))
    t2 = [float(r['t2']) for r in rows]
    c5 = [float(r['c5']) for r in rows]
    dp = [float(r['dp']) for r in rows]
    n = len(rows)
    win = sum(a - b > EQUAL_TOL for a, b in zip(t2, c5))
    loss = sum(b - a > EQUAL_TOL for a, b in zip(t2, c5))
    hp = verified['full']
    limitation = release.get('published_limitation', '')
    t2_fallback = _fraction(limitation, r'VerifiedChoke v2: unseen-state fallback ')
    c5_fallback = _fraction(limitation, r'C5: ')
    per_profile = {}
    for name in PROFILES:
        p = summary['per_profile'].get(name)
        if p is None:
            continue
        sd = seeds.get(name, {})
        per_profile[name] = {**p, 't2_mean_sd': sd.get('t2_mean_sd'), 'c5_mean_sd': sd.get('c5_mean_sd'), 'seed_cells': sd.get('cells')}
    return {
        'viewContract': VIEW_CONTRACT, 'integrity': 'verified', 'releaseRunCount': verified['run_count'],
        'planSha256': summary['plan_sha256'],
        'gate': {'complete': summary['gate']['complete'], 'expected': summary['gate']['expected'],
                 'qDigestEqualAt50k': summary['gate']['sha50_equal'], 'baselinesEqual': summary['gate']['baselines_equal'],
                 't2AboveDp': summary['gate']['t2_above_dp'], 'passed': summary['gate']['passed'],
                 'qEntryCounts': None, 'qEntryCountsNote': 'Unavailable: the run rows store Q-table digests, not Q-entry counts.'},
        'overall': {'tasks': n, 't2Mean': sum(t2) / n, 'c5Mean': sum(c5) / n, 'dpMean': sum(dp) / n,
                    'dpMinusT2': sum(d - a for d, a in zip(dp, t2)) / n, 'dpMinusC5': sum(d - a for d, a in zip(dp, c5)) / n,
                    't2EqualsDp': sum(abs(a - d) <= EQUAL_TOL for a, d in zip(t2, dp)),
                    'c5EqualsDp': sum(abs(a - d) <= EQUAL_TOL for a, d in zip(c5, dp)),
                    't2VsC5': {'win': win, 'draw': n - win - loss, 'loss': loss}, 'equalTolerance': EQUAL_TOL},
        'seedSd': {'cells': seeds['ALL']['cells'], 't2Mean': seeds['ALL']['t2_mean_sd'], 'c5Mean': seeds['ALL']['c5_mean_sd'],
                   't2ZeroSdCells': seeds['ALL']['t2_zero_sd_cells'], 'c5ZeroSdCells': seeds['ALL']['c5_zero_sd_cells']},
        'perProfile': per_profile,
        'tests': summary['tests'],
        'testMethod': 'exact sign-flip permutation test on task-level differences, Holm-adjusted per comparison family',
        'fallback': {
            'researchT2': {name: {'median': per_profile[name]['fallback_rate_median'], 'max': per_profile[name]['fallback_rate_max']}
                           for name in per_profile},
            'researchC5': None,
            'researchC5Note': 'Unavailable: the registered C5 rows store only the final Q digest and termination totals.',
            'demo': {'dataset': 'Demo2_MultiRoute_VerifiedChoke_v2', 't2': t2_fallback, 'c5': c5_fallback},
            'definition': ('Share of policy decisions made at unseen decision states during exact evaluation; '
                           'not an episode failure rate and not an enterprise-wide estimate.')},
        'training': {
            'c5': {**qp.training_contract(qp.C5_CONTRACT), 'registeredEpisodes': hp['episodes'], 'frozenConfig': _c5_hp(verified)},
            't2': qp.training_contract(qp.T2_PRODUCTION_CONTRACT)},
        'release': {k: release.get(k) for k in ('decision', 'made_by', 'nature', 'does_not_replace', 'not', 'reasons_stated',
                                                'published_limitation', 'frozen_t2', 'unchanged')},
        'sources': [{'name': LABELS[rel], 'sha256': sha} for rel, sha in PINNED.items()],
    }


def _c5_hp(verified):
    import yaml
    loaded = yaml.safe_load(verified['config_bytes'].decode('utf-8'))
    return loaded.get('hyper_parameters') or {}


@router.get('/api/research/goal-a-v4/t2-registered')
def t2_registered():
    try:
        return payload()
    except IntegrityError as error:
        raise HTTPException(503, {'code': 'results_integrity_failed', 'reason': error.reason}) from error
    except ViewIntegrityError as error:
        raise HTTPException(503, {'code': 't2_view_integrity_failed', 'reason': error.reason}) from error
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(503, {'code': 't2_view_integrity_failed', 'reason': 'content_unreadable'}) from error
