"""Official comparison of rl_final_completion_v1, read-only.

GET /api/research/rl-final-completion

Every file is checked against RESULTS_MANIFEST.json on each request. A missing, changed or inconsistent file gives 503 and no number:
this endpoint never falls back to older figures. The registered evidence keeps its own endpoints and is not changed.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from rladpath.paths import CODE_ROOT

router = APIRouter()
EVIDENCE_ROOT = CODE_ROOT
OUT_REL = 'outputs/review3/rl_final_completion_v1'
NEEDED = ('reproduction_summary.json', 'FULL_COMPARISON.csv', 'RL_STRENGTHS.csv', 'FINAL_METRICS.csv')
NUMERIC = ('q_learning', 'baseline_value', 'difference_favoring_q', 'ci95_low', 'ci95_high')


def _refuse(code, message):
    raise HTTPException(503, {'code': code, 'message': message})


def _rows(data):
    rows = list(csv.DictReader(io.StringIO(data.decode('utf-8'))))
    for row in rows:
        for key in NUMERIC:
            if key in row:
                row[key] = float(row[key])
        for key in ('groups_w_t_l', 'tasks_w_t_l'):
            if key in row:
                row[key] = json.loads(row[key])
    return rows


def load_results(root=None):
    out = Path(root or EVIDENCE_ROOT) / OUT_REL
    try:
        manifest = json.loads((out / 'RESULTS_MANIFEST.json').read_text(encoding='utf-8'))
        records = manifest['files']
        files = {name: (out / name).read_bytes() for name in records}
    except (OSError, ValueError, KeyError) as error:
        _refuse('rl_completion_results_missing', f'Chưa đọc được kết quả đợt rl_final_completion_v1: {type(error).__name__}')
    if any(name not in records for name in NEEDED):
        _refuse('rl_completion_results_missing', 'RESULTS_MANIFEST.json thiếu file bắt buộc.')
    changed = sorted(name for name, sha in records.items() if hashlib.sha256(files[name]).hexdigest() != sha)
    if changed:
        _refuse('rl_completion_results_changed', f'File kết quả khác SHA đã ghi: {changed[0]}')
    summary = json.loads(files['reproduction_summary.json'])
    comparison, wins = _rows(files['FULL_COMPARISON.csv']), _rows(files['RL_STRENGTHS.csv'])
    expected = {(r['metric_key'], r['baseline']) for r in comparison if r['decision'] == 'Q_ADVANTAGE'}
    if {(r['metric_key'], r['baseline']) for r in wins} != expected:
        _refuse('rl_completion_results_inconsistent', 'RL_STRENGTHS.csv không khớp các dòng Q_ADVANTAGE trong FULL_COMPARISON.csv.')
    if not summary.get('complete') or summary.get('q_runs') != summary.get('expected_q_runs') or summary.get('q_sha_different') != 0:
        _refuse('rl_completion_results_inconsistent', 'Đợt chạy chưa đủ mẫu hoặc có Q SHA khác bản đã đăng ký.')
    return {
        'runKind': manifest['run_kind'], 'scope': manifest['scope'], 'winRule': manifest['win_rule'], 'wins': wins, 'comparison': comparison,
        'run': {'qRuns': summary['q_runs'], 'baselineRows': summary['rows'], 'sameQAsRegistered': summary['q_sha_same_as_registered']},
        'source': f'{OUT_REL}/FULL_COMPARISON.csv', 'verifiedFiles': len(records),
    }


@router.get('/api/research/rl-final-completion')
def rl_final_completion():
    return load_results()


# ---- proposal_alignment_final_v1: goal A (DOMAIN_ADMIN_PRIVILEGE) ------------------------------------------------------------------
GOAL_A_REL = 'outputs/review3/proposal_alignment_final_v1'
GOAL_A_NEEDED = ('run_summary.json', 'FULL_COMPARISON_GOAL_A.csv', 'RL_STRENGTHS_GOAL_A.csv', 'FINAL_METRICS_GOAL_A.csv')


def load_goal_a(root=None):
    """The goal-A comparison under the same checks: SHA against RESULTS_MANIFEST.json, wins equal to the rule, full sample."""
    out = Path(root or EVIDENCE_ROOT) / GOAL_A_REL
    try:
        manifest = json.loads((out / 'RESULTS_MANIFEST.json').read_text(encoding='utf-8'))
        records = manifest['files']
        files = {name: (out / name).read_bytes() for name in records}
    except (OSError, ValueError, KeyError) as error:
        _refuse('goal_a_results_missing', f'Chưa đọc được kết quả goal A (proposal_alignment_final_v1): {type(error).__name__}')
    if any(name not in records for name in GOAL_A_NEEDED):
        _refuse('goal_a_results_missing', 'RESULTS_MANIFEST.json thiếu file bắt buộc.')
    changed = sorted(name for name, sha in records.items() if hashlib.sha256(files[name]).hexdigest() != sha)
    if changed:
        _refuse('goal_a_results_changed', f'File kết quả khác SHA đã ghi: {changed[0]}')
    summary = json.loads(files['run_summary.json'])
    comparison, wins = _rows(files['FULL_COMPARISON_GOAL_A.csv']), _rows(files['RL_STRENGTHS_GOAL_A.csv'])
    if {(r['metric_key'], r['baseline']) for r in wins} != {(r['metric_key'], r['baseline']) for r in comparison if r['decision'] == 'Q_ADVANTAGE'}:
        _refuse('goal_a_results_inconsistent', 'RL_STRENGTHS_GOAL_A.csv không khớp các dòng Q_ADVANTAGE.')
    if not summary.get('complete') or summary.get('q_runs') != summary.get('expected_q_runs') or summary.get('invariant_violations'):
        _refuse('goal_a_results_inconsistent', 'Đợt goal A chưa đủ mẫu hoặc có vi phạm invariant.')
    return {
        'goalMode': manifest['goal_mode'], 'goalMeaning': manifest['goal_meaning'], 'runKind': manifest['run_kind'], 'scope': manifest['scope'], 'winRule': manifest['win_rule'],
        'wins': wins, 'comparison': comparison, 'run': {'qRuns': summary['q_runs'], 'baselineRows': summary['valid_rows'], 'sameQAsRegistered': None},
        'source': f'{GOAL_A_REL}/FULL_COMPARISON_GOAL_A.csv', 'verifiedFiles': len(records),
    }


@router.get('/api/research/proposal-alignment')
def proposal_alignment():
    return load_goal_a()
