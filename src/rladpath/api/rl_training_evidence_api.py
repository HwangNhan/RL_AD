"""Read-only API of the RL Training Evidence Dashboard. Registered by service.py. It trains nothing and writes nothing.

Every request re-reads and re-hashes every file of the pinned manifest. Only the parsed form of files that passed that check is cached.
Any evidence problem fails closed with HTTP 409 and a stable code, at the top level of the body:
    {"code": ..., "message": ..., "file": <repository-relative path or null>, "expectedSha256": ..., "actualSha256": ...}
No number is written here: all of them come from the verified files. Clients name sections, never paths.
"""
from __future__ import annotations

import csv
from functools import wraps
import hashlib
import io
import json
import math
from pathlib import Path, PurePosixPath
import re
import statistics as st
from threading import Lock
from typing import Literal
import zlib

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response
import yaml

from rladpath.experiment_v2 import grounded_release_lock as release_lock
from rladpath.paths import CODE_ROOT

router = APIRouter(prefix='/api/research/rl-training-evidence')

EVIDENCE_ROOT = CODE_ROOT
SCHEMA_VERSION = 'rl-training-dashboard-evidence-v1'
MANIFEST_REL = 'outputs/review3/rl_training_dashboard_v1/TRAINING_DASHBOARD_EVIDENCE_MANIFEST.json'
EXPECTED_MANIFEST_SHA256 = 'c2f442daf19ed3f93ddbb508918c8305d148740828f8432dfc6e8c666f131e99'
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_GUNZIP_BYTES = 32 * 1024 * 1024
MAX_PAGE_SIZE = 200
ALLOWED_PREFIXES = ('outputs/review3/final_training_evidence_v1/', 'outputs/reward_reference_v2_grounded/', 'outputs/review3/rl_final_integration_v1/', 'configs/')
KINDS = {'csv', 'json', 'jsonl', 'gzip_jsonl', 'yaml', 'markdown', 'docx'}
SHA_RE = re.compile(r'[0-9a-f]{64}')
SENTINELS = {'NOT_RECORDED', 'NOT_APPLICABLE'}

PACK = 'outputs/review3/final_training_evidence_v1'
G = 'outputs/reward_reference_v2_grounded'
HYPER = f'{PACK}/FINAL_HYPERPARAMETERS.csv'
PHASES = f'{PACK}/TRAINING_PHASE_TIMELINE.csv'
VARIANTS = f'{PACK}/DEVELOPMENT_VARIANTS.csv'
CURVES = f'{PACK}/LEARNING_CURVES.csv'
METRICS = f'{PACK}/FINAL_HOLDOUT_METRICS.csv'
LEVELS = f'{PACK}/MANIFEST_GROUP_SEED_SUMMARY.csv'
REPRO = f'{PACK}/REPRODUCIBILITY_AUDIT.csv'
TRACE = f'{PACK}/SOURCE_TRACEABILITY.csv'
AUDIT = f'{PACK}/FINAL_TRAINING_AUDIT.md'
PACK_INTEGRITY = f'{PACK}/integrity_report.json'
FINAL_RUNS = f'{G}/final_evaluation_v1/final_runs.jsonl.gz'
MAIN = f'{G}/baseline_alignment_v1/main_benchmark.csv'
FINAL_PLAN = f'{G}/final_evaluation_v1/plan.yaml'
PILOT_RUNS = f'{G}/pilot_v1/runs.jsonl'
PILOT_BASE = f'{G}/pilot_v1/baselines.jsonl'
PILOT_AGG = f'{G}/pilot_v1/aggregate.json'
PILOT_PLAN = f'{G}/plan_pilot_v1.yaml'
TELEMETRY = f'{G}/telemetry_v1/run_summary.csv'
FINAL_MANIFEST = release_lock.EVIDENCE_MANIFEST_REL
REQUIRED = {HYPER, PHASES, VARIANTS, CURVES, METRICS, LEVELS, REPRO, TRACE, AUDIT, PACK_INTEGRITY, FINAL_RUNS, MAIN, FINAL_PLAN, PILOT_RUNS, PILOT_BASE, PILOT_AGG, PILOT_PLAN, TELEMETRY, FINAL_MANIFEST,
            f'{PACK}/RL_ADPath_Complete_Training_Evidence_EN.docx', f'{G}/final_evaluation_v1/FINAL_RL_REPORT.md'}

COLUMNS = {
    HYPER: ['parameter', 'final_value', 'source_file', 'code_or_config_location', 'classification'],
    PHASES: ['order', 'phase', 'date_time', 'purpose', 'cases_or_runs', 'configuration', 'gate', 'result', 'accepted', 'reason', 'change_type', 'source'],
    VARIANTS: ['variant', 'label_in_artifact', 'change_type', 'cases', 'episodes', 'alpha', 'epsilon', 'replay_or_planning', 'coverage_rule', 'mean_dp_minus_q', 'worst_dp_minus_q', 'return', 'p_goal', 'p_detected', 'actions', 'improved_cases', 'gate_result', 'final_disposition', 'source'],
    CURVES: ['scope', 'manifest', 'group', 'entry', 'seed', 'episodes', 'metric', 'value', 'measured_by', 'source'],
    METRICS: ['comparison_scope', 'metric', 'direction', 'q_learning_c5', 'comparator', 'comparator_value', 'difference_favoring_q', 'ci95_low', 'ci95_high', 'groups_wtl', 'tasks_wtl', 'decision', 'source'],
    LEVELS: ['row_level', 'manifest', 'group', 'entry', 'seed', 'tasks', 'runs', 'return_1000', 'return_5000', 'return_10000', 'return_25000', 'return_50000', 'expected_return', 'p_goal', 'p_detected', 'expected_actions', 'train_seconds', 'training_peak_mib', 'worker_peak_mib', 'cold_latency_s', 'warm_latency_s', 'serving_ram_bytes', 'q_bytes', 'q_sha256', 'cache_status', 'invariant_status'],
    REPRO: ['reproducibility_control', 'evidence', 'source_file', 'result'],
    TRACE: ['evidence_area', 'source_file', 'exists', 'sha256', 'bytes', 'used_for'],
}
LEVEL_NUMERIC = COLUMNS[LEVELS][5:23]
CLASSIFICATIONS = {'LOCKED_FINAL_CONFIGURATION', 'PUBLISHED_SIMULATION_ASSUMPTION', 'DERIVED_VALUE', 'IMPLEMENTATION_CONVENTION', 'MEASURED_RESULT'}
SECTIONS = Literal['summary', 'hyperparameters', 'phases', 'variants', 'development', 'learning-curve', 'holdout', 'holdout-levels', 'runs', 'reproducibility', 'sources']
SORT_KEYS = Literal['manifest', 'group', 'entry', 'seed', 'expected_return', 'p_goal', 'p_detected', 'expected_actions', 'train_seconds', 'training_peak_mib', 'worker_peak_mib', 'cold_latency_s', 'warm_latency_s', 'q_bytes']


class EvidenceError(Exception):
    def __init__(self, code, message, file=None, expected=None, actual=None, status=409):
        super().__init__(message)
        self.status = status
        self.body = {'code': code, 'message': message, 'file': file, 'expectedSha256': expected, 'actualSha256': actual}


def _prefix(suffix):
    return f'RL_TRAINING_EVIDENCE_{suffix}'


def _schema(file, message):
    return EvidenceError(_prefix('SCHEMA_INVALID'), message, file)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _safe_rel(rel):
    """A manifest path is relative, forward-slash, without traversal, under an allowed folder, and never a retired dataset."""
    path = PurePosixPath(rel) if isinstance(rel, str) else None
    if path is None or '\\' in rel or ':' in rel or path.is_absolute() or '..' in path.parts or 'A3' in path.parts or not rel.startswith(ALLOWED_PREFIXES):
        raise EvidenceError(_prefix('UNSAFE_PATH'), 'A manifest path is not allowed.', rel if isinstance(rel, str) and len(rel) < 300 and ':' not in rel and not rel.startswith(('/', '\\')) else None)


def _read(rel, limit, missing_code, expected=None):
    """Bytes of a file inside the evidence root. No link is followed, and the bytes returned are the ones later hashed and parsed."""
    root = Path(EVIDENCE_ROOT).resolve()
    current = root
    for part in PurePosixPath(rel).parts:
        current = current / part
        if current.is_symlink():
            raise EvidenceError(_prefix('UNSAFE_PATH'), 'An evidence path is a link.', rel, expected)
    try:
        current.resolve(strict=True).relative_to(root)
    except FileNotFoundError:
        raise EvidenceError(_prefix(missing_code), 'A required evidence file is missing.', rel, expected) from None
    except (OSError, ValueError):
        raise EvidenceError(_prefix('UNSAFE_PATH'), 'An evidence path leaves the evidence root.', rel, expected) from None
    if not current.is_file():
        raise EvidenceError(_prefix(missing_code), 'A required evidence file is missing.', rel, expected)
    try:
        with open(current, 'rb') as handle:
            data = handle.read(limit + 1)
    except OSError:
        raise EvidenceError(_prefix(missing_code), 'A required evidence file cannot be read.', rel, expected) from None
    if len(data) > limit:
        raise EvidenceError(_prefix('SIZE_LIMIT_EXCEEDED'), 'An evidence file exceeds its size limit.', rel, expected)
    return data


def _strict_json(data, rel):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise EvidenceError(_prefix('DUPLICATE_KEY'), 'A JSON object repeats a key.', rel)
            out[key] = value
        return out

    def constant(_name):
        raise EvidenceError(_prefix('NON_FINITE_VALUE'), 'A JSON value is NaN or Infinity.', rel)

    def number(text):
        value = float(text)
        if not math.isfinite(value):
            constant(text)
        return value

    try:
        return json.loads(data, object_pairs_hook=pairs, parse_constant=constant, parse_float=number)
    except (UnicodeDecodeError, ValueError):
        raise _schema(rel, 'A JSON file cannot be parsed.') from None


def _verified():
    """(manifest, its SHA-256, {path: bytes}). Runs on every request."""
    data = _read(MANIFEST_REL, MAX_MANIFEST_BYTES, 'MANIFEST_MISSING', EXPECTED_MANIFEST_SHA256)
    actual = _sha(data)
    if actual != EXPECTED_MANIFEST_SHA256:
        raise EvidenceError(_prefix('INTEGRITY_MISMATCH'), 'The evidence manifest differs from its pinned SHA-256.', MANIFEST_REL, EXPECTED_MANIFEST_SHA256, actual)
    manifest = _strict_json(data, MANIFEST_REL)
    if not isinstance(manifest, dict) or manifest.get('schemaVersion') != SCHEMA_VERSION or not isinstance(manifest.get('files'), list) or not isinstance(manifest.get('createdAt'), str):
        raise _schema(MANIFEST_REL, 'The evidence manifest has an unknown schema.')
    files, total = {}, 0
    for entry in manifest['files']:
        if not isinstance(entry, dict) or set(entry) != {'path', 'sha256', 'bytes', 'kind', 'schemaVersion', 'origin'} or not SHA_RE.fullmatch(str(entry['sha256'])) \
                or not isinstance(entry['bytes'], int) or entry['kind'] not in KINDS or entry['schemaVersion'] != SCHEMA_VERSION:
            raise _schema(MANIFEST_REL, 'A manifest entry has an unknown schema.')
        rel = entry['path']
        _safe_rel(rel)
        if rel in files:
            raise EvidenceError(_prefix('DUPLICATE_KEY'), 'The manifest lists a file twice.', rel)
        content = _read(rel, MAX_FILE_BYTES, 'FILE_MISSING', entry['sha256'])
        total += len(content)
        if total > MAX_TOTAL_BYTES:
            raise EvidenceError(_prefix('SIZE_LIMIT_EXCEEDED'), 'The evidence set exceeds its size limit.', rel)
        found = _sha(content)
        if found != entry['sha256'] or len(content) != entry['bytes']:
            raise EvidenceError(_prefix('INTEGRITY_MISMATCH'), 'An evidence file differs from its recorded SHA-256.', rel, entry['sha256'], found)
        files[rel] = content
    absent = sorted(REQUIRED - set(files))
    if absent:
        raise _schema(MANIFEST_REL, 'The manifest does not list a required evidence file.')
    return manifest, actual, files


def _text(files, rel):
    try:
        return files[rel].decode('utf-8-sig')
    except UnicodeDecodeError:
        raise _schema(rel, 'A text file is not UTF-8.') from None


def _number(value, rel, column):
    if value in SENTINELS:
        return value
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise _schema(rel, f'Column {column} holds a value that is not numeric.') from None
    if not math.isfinite(out):
        raise EvidenceError(_prefix('NON_FINITE_VALUE'), f'Column {column} holds NaN or Infinity.', rel)
    return int(out) if out.is_integer() and abs(out) < 2 ** 53 else out


def _csv(files, rel, key, numeric=(), columns=None):
    expected = columns or COLUMNS[rel]
    try:
        rows = list(csv.reader(io.StringIO(_text(files, rel), newline=''), strict=True))
    except csv.Error:
        raise _schema(rel, 'A CSV file cannot be parsed.') from None
    if not rows or (rows[0] != expected if columns is None else not set(expected) <= set(rows[0])):
        raise _schema(rel, 'A CSV header differs from the expected schema.')
    out, seen = [], set()
    for raw in rows[1:]:
        if len(raw) != len(rows[0]):
            raise _schema(rel, 'A CSV row has the wrong number of columns.')
        row = dict(zip(rows[0], raw))
        for column in numeric:
            row[column] = _number(row[column], rel, column)
        identity = tuple(row[k] for k in key)
        if identity in seen:
            raise EvidenceError(_prefix('DUPLICATE_KEY'), f'A CSV key repeats: {identity}.'[:200], rel)
        seen.add(identity)
        out.append(row)
    return out


def _jsonl(data, rel):
    try:
        lines = data.decode('utf-8').splitlines()
    except UnicodeDecodeError:
        raise _schema(rel, 'A JSONL file is not UTF-8.') from None
    return [_strict_json(line.encode('utf-8'), rel) for line in lines if line.strip()]


def _gunzip(data, rel):
    """Bounded decompression of the whole gzip stream: a member that expands past the limit is refused, not read."""
    engine = zlib.decompressobj(wbits=31)
    try:
        out = engine.decompress(data, MAX_GUNZIP_BYTES + 1)
    except zlib.error:
        raise _schema(rel, 'A gzip file cannot be read.') from None
    if len(out) > MAX_GUNZIP_BYTES or engine.unconsumed_tail:
        raise EvidenceError(_prefix('GZIP_LIMIT_EXCEEDED'), 'A gzip file expands past its limit.', rel)
    if not engine.eof or engine.unused_data:
        raise _schema(rel, 'A gzip file is incomplete or has extra data.')
    return out


def _wtl(value):
    if value in SENTINELS:
        return value
    try:
        out = json.loads(value)
    except ValueError:
        return value
    return out


def _crosscheck(file, message):
    return EvidenceError(_prefix('CROSSCHECK_FAILED'), message, file)


def _development(files):
    """The pilot aggregates, computed with the locked aggregation (task -> manifest -> group -> mean of groups)."""
    groups = {int(g): [str(t) for t in tasks] for g, tasks in yaml.safe_load(_text(files, PILOT_PLAN))['groups'].items()}
    runs = [r for r in _jsonl(files[PILOT_RUNS], PILOT_RUNS) if r.get('kind') == 'q' and r.get('variant') == 'q_goal_aware_filtered']
    base = {(b['manifest_seed'], str(b['entry'])): b for b in _jsonl(files[PILOT_BASE], PILOT_BASE) if b.get('kind') == 'base'}
    manifests = sorted({m for m, _ in base})
    seeds = sorted({r['seed'] for r in runs})
    q = {(r['manifest_seed'], str(r['entry']), r['seed']): r for r in runs}
    fields = {'return': 'return', 'pGoal': 'p_goal', 'pDetected': 'p_detected', 'expectedActions': 'expected_actions'}

    def aggregate(reader, among=None):
        return st.mean(st.mean(st.mean(reader(m, t) for t in tasks) for m in (among or manifests)) for tasks in groups.values())

    def q_reader(field):
        return lambda m, t: st.mean(q[(m, t, s)][field] for s in seeds)

    def base_reader(name, field):
        def read(m, t):
            record = base[(m, t)][name]
            return record[field] if field in record else record['value']
        return read

    names = [('q_learning_c5', 'Q-learning C5', 'trained'), ('dijkstra_stop', 'Probability-weighted Dijkstra, static abort', 'probability_aware'),
             ('dijkstra_fallback', 'Probability-weighted Dijkstra, fallback', 'probability_aware'), ('greedy', 'Probability-aware Greedy', 'probability_aware'), ('dp', 'DP oracle', 'oracle')]
    methods = []
    for key, label, role in names:
        reader = (lambda f: q_reader(f)) if key == 'q_learning_c5' else (lambda f, k=key: base_reader(k, f))
        methods.append({'key': key, 'label': label, 'role': role, **{out: aggregate(reader(field)) for out, field in fields.items()}})
    by_manifest = []
    for manifest in manifests:
        row = {'manifest': manifest}
        for key, _, _ in names:
            reader = q_reader('return') if key == 'q_learning_c5' else base_reader(key, 'return')
            row[key] = aggregate(reader, [manifest])
        by_manifest.append(row)
    decision = _strict_json(files[PILOT_AGG], PILOT_AGG)['decision']
    telemetry = _csv(files, TELEMETRY, ('manifest_seed', 'entry'), columns=['manifest_seed', 'entry', 'dp_minus_q', 'loss_remaining_1', 'loss_remaining_2', 'loss_remaining_3', 'loss_remaining_4',
                                                                       'loss_unseen_state', 'loss_filter_removed_dp_action', 'loss_optimal_untried', 'loss_optimal_undertried', 'loss_well_tried_estimation_error'],
                     numeric=('dp_minus_q', 'loss_remaining_1', 'loss_remaining_2', 'loss_remaining_3', 'loss_remaining_4', 'loss_unseen_state', 'loss_filter_removed_dp_action', 'loss_optimal_untried', 'loss_optimal_undertried', 'loss_well_tried_estimation_error'))
    total = math.fsum(r['dp_minus_q'] for r in telemetry)

    def share(column):
        return math.fsum(r[column] for r in telemetry) / total

    return {
        'scope': 'development_pilot', 'tasks': sum(len(t) for t in groups.values()), 'groups': len(groups), 'manifests': manifests, 'seeds': seeds, 'qRuns': len(runs),
        'methods': methods, 'byManifest': by_manifest,
        'decision': {'outcome': decision['decision'], 'returnDifferenceAgainstStaticAbort': decision['overall_return_difference'], 'groupWins': decision['group_wins'], 'groupTies': decision['group_ties']},
        'telemetry': {
            'scope': 'development_telemetry', 'cases': len(telemetry), 'meanDpMinusQ': total / len(telemetry), 'totalDpMinusQ': total,
            'cases_detail': [{'manifest': r['manifest_seed'], 'entry': r['entry'], 'dpMinusQ': r['dp_minus_q']} for r in telemetry],
            'lossShares': [{'label': 'Well-tried estimation error', 'share': share('loss_well_tried_estimation_error')}, {'label': 'Optimal action under-tried', 'share': share('loss_optimal_undertried')},
                           {'label': 'Unseen state', 'share': share('loss_unseen_state')}, {'label': 'Optimal action untried', 'share': share('loss_optimal_untried')},
                           {'label': 'Filter removed the optimal action', 'share': share('loss_filter_removed_dp_action')}],
            'lossByRemainingSteps': [{'remainingSteps': n, 'share': share(f'loss_remaining_{n}')} for n in (4, 3, 2, 1)],
            'qualitative': [{'finding': 'Errors rise from child states through TD updates', 'status': 'INFERRED', 'source': f'{G}/telemetry_v1/TELEMETRY_REPORT.md'},
                            {'finding': 'Old targets are forgotten slowly under the 0.5/sqrt(n) schedule', 'status': 'HYPOTHESIS', 'source': f'{G}/td_repair_v1/TD_REPAIR_REPORT.md'},
                            {'finding': 'Selection error at depth 2 or more in the other pilot runs', 'status': 'UNKNOWN', 'source': f'{G}/root_cause_v1/ROOT_CAUSE_REPORT.md'}]},
    }


def _resources(run_rows, aggregate, hold, hyper, episodes):
    train = [r['train_seconds'] for r in run_rows]
    workers = next(r['final_value'] for r in hyper if r['parameter'] == 'Worker count, final holdout')
    return {
        'trainSecondsAggregated': aggregate['train_seconds'], 'trainSecondsUnweightedMean': st.mean(train), 'trainSecondsMin': min(train), 'trainSecondsMax': max(train),
        'trainHoursSum': math.fsum(train) / 3600, 'workerJobHoursSum': math.fsum(r['wall_seconds'] for r in hold) / 3600, 'jobs': len(hold), 'workers': workers, 'wallTime': 'NOT_RECORDED',
        'hardware': 'NOT_RECORDED', 'trainingPeakMiB': max(r['training_peak_mib'] for r in run_rows), 'workerPeakMiB': max(r['peak_mib'] for r in hold),
        'coldLatencySeconds': aggregate['cold_latency_s'], 'warmLatencySeconds': aggregate['warm_latency_s'], 'servingRamBytes': aggregate['serving_ram_bytes'],
        'qBytesMean': aggregate['q_bytes'], 'qBytesUnweightedMean': st.mean(r['q_bytes'] for r in run_rows), 'qBytesMax': max(r['q_bytes'] for r in run_rows), 'uniqueQSha256': len({r['q_sha256'] for r in run_rows}),
        'episodesPerSecond': episodes / aggregate['train_seconds'],
    }


def _parse(manifest, manifest_sha, files):
    hyper = _csv(files, HYPER, ('parameter',))
    for row in hyper:
        if row['classification'] not in CLASSIFICATIONS:
            raise _schema(HYPER, 'A hyperparameter has an unknown classification.')
    phases = _csv(files, PHASES, ('order',), numeric=('order',))
    variants = _csv(files, VARIANTS, ('variant',), numeric=('cases', 'episodes', 'mean_dp_minus_q', 'worst_dp_minus_q', 'return', 'p_goal', 'p_detected', 'actions'))
    curves = _csv(files, CURVES, ('scope', 'manifest', 'group', 'entry', 'seed', 'episodes', 'metric'), numeric=('episodes', 'value'))
    metrics = _csv(files, METRICS, ('comparison_scope', 'metric', 'comparator'), numeric=('difference_favoring_q', 'ci95_low', 'ci95_high'))
    for row in metrics:
        row['groups_wtl'], row['tasks_wtl'] = _wtl(row['groups_wtl']), _wtl(row['tasks_wtl'])
    levels = _csv(files, LEVELS, ('row_level', 'manifest', 'group', 'entry', 'seed'), numeric=LEVEL_NUMERIC)
    repro = _csv(files, REPRO, ('reproducibility_control',))
    trace = _csv(files, TRACE, ('evidence_area', 'source_file'))
    main = {r['metric']: r for r in _csv(files, MAIN, ('metric',), columns=['metric', 'direction', 'Q_learning', 'Dijkstra_fewest_hop', 'Greedy_topology', 'vs_Dijkstra_fewest_hop_diff_favour_Q', 'vs_Greedy_topology_diff_favour_Q'])}
    run_rows = [r for r in levels if r['row_level'] == 'run']
    aggregate = next((r for r in levels if r['row_level'] == 'aggregate'), None)
    if aggregate is None:
        raise _schema(LEVELS, 'The aggregate row is missing.')
    for row in run_rows:
        row['group'] = int(row['group'])
        row['seed'] = int(row['seed'])
        row['manifest'] = int(row['manifest'])

    records = _jsonl(_gunzip(files[FINAL_RUNS], FINAL_RUNS), FINAL_RUNS)
    hold = [r for r in records if r.get('kind') == 'hold']
    source_runs = {(int(r['manifest_seed']), str(r['entry']), int(seed)): value for r in hold for seed, value in r['seeds'].items()}
    if len(source_runs) != len(run_rows):
        raise _crosscheck(LEVELS, 'The run rows and final_runs.jsonl.gz hold different numbers of runs.')
    for row in run_rows:
        source = source_runs.get((row['manifest'], row['entry'], row['seed']))
        if source is None or source['q_sha256'] != row['q_sha256'] or abs(source['return'] - row['expected_return']) > 1e-9:
            raise _crosscheck(LEVELS, 'A run row differs from final_runs.jsonl.gz.')
    combination = len({r['manifest'] for r in run_rows}) * len({r['entry'] for r in run_rows}) * len({r['seed'] for r in run_rows})
    if combination != len(run_rows):
        raise _crosscheck(LEVELS, 'The holdout runs are not a complete manifest × task × seed design.')
    for row in metrics:
        if row['comparison_scope'] != 'traditional_baseline' or row['metric'] not in main:
            continue
        record, column = main[row['metric']], {'Fewest-hop Dijkstra': 'Dijkstra_fewest_hop', 'Topology Greedy': 'Greedy_topology'}.get(row['comparator'])
        if column is None or record['Q_learning'] != row['q_learning_c5'] or record[column] != row['comparator_value'] or _number(record[f'vs_{column}_diff_favour_Q'], MAIN, 'difference') != row['difference_favoring_q']:
            raise _crosscheck(METRICS, 'A holdout metric differs from main_benchmark.csv.')
    curve_final = next((r['value'] for r in curves if r['scope'] == 'holdout_aggregate' and r['episodes'] == max(x['episodes'] for x in curves) and r['metric'] == 'exact_expected_return'), None)
    if curve_final != aggregate['return_50000'] or abs(aggregate['expected_return'] - float(main['Expected return']['Q_learning'])) > 5.1e-5:
        raise _crosscheck(CURVES, 'The final learning-curve point differs from the holdout aggregate.')
    report = _strict_json(files[PACK_INTEGRITY], PACK_INTEGRITY)
    if not report.get('unchanged') or report.get('training_runs_executed') != 0 or report.get('episodes_executed') != 0:
        raise _crosscheck(PACK_INTEGRITY, 'The evidence pack does not report an unchanged, read-only build.')
    for rel, sha in report.get('outputs', {}).items():
        if rel in files and _sha(files[rel]) != sha:
            raise EvidenceError(_prefix('INTEGRITY_MISMATCH'), 'A pack file differs from integrity_report.json.', rel, sha, _sha(files[rel]))
    if _sha(files[FINAL_MANIFEST]) != release_lock.EXPECTED_EVIDENCE_MANIFEST_SHA256:
        raise EvidenceError(_prefix('INTEGRITY_MISMATCH'), 'The final evidence manifest differs from its release pin.', FINAL_MANIFEST, release_lock.EXPECTED_EVIDENCE_MANIFEST_SHA256, _sha(files[FINAL_MANIFEST]))
    audit = re.search(r'Audit errors in the final build: (\d+)', _text(files, AUDIT))
    if audit is None:
        raise _schema(AUDIT, 'The audit result is missing.')
    return {
        'stamp': {'schemaVersion': manifest['schemaVersion'], 'manifestSha256': manifest_sha, 'createdAt': manifest['createdAt'], 'fileCount': len(files), 'verified': True},
        'manifest': manifest, 'hyper': hyper, 'phases': phases, 'variants': variants, 'curves': curves, 'metrics': metrics, 'levels': levels, 'runRows': run_rows, 'aggregate': aggregate,
        'repro': repro, 'trace': trace, 'report': report, 'auditErrors': int(audit.group(1)), 'development': _development(files), 'resources': _resources(run_rows, aggregate, hold, hyper, max(r['episodes'] for r in curves)), 'winRule': _strict_json(files[FINAL_MANIFEST], FINAL_MANIFEST)['win_rule'],
    }


_CACHE = {'key': None, 'value': None}
_CACHE_LOCK = Lock()


def _evidence():
    """Verification is never cached. Parsing is, because the manifest's hash fixes every byte that was parsed."""
    manifest, manifest_sha, files = _verified()
    key = (str(EVIDENCE_ROOT), manifest_sha)
    with _CACHE_LOCK:
        if _CACHE['key'] == key:
            return _CACHE['value']
        try:
            value = _parse(manifest, manifest_sha, files)
        except EvidenceError:
            raise
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, StopIteration, st.StatisticsError, yaml.YAMLError):
            raise _schema(None, 'An evidence file does not have the expected structure.') from None
        _CACHE.update(key=key, value=value)
        return value


def _dump(payload):
    try:
        return json.dumps(payload, ensure_ascii=False, allow_nan=False)
    except ValueError:
        raise EvidenceError(_prefix('NON_FINITE_VALUE'), 'A response value is NaN or Infinity.') from None


def _json(payload):
    return Response(_dump(payload), media_type='application/json', headers={'Cache-Control': 'no-store'})


def _guarded(handler):
    @wraps(handler)
    def wrapper(*args, **kwargs):
        try:
            return handler(*args, **kwargs)
        except EvidenceError as error:
            return JSONResponse(error.body, status_code=error.status, headers={'Cache-Control': 'no-store'})
        except Exception:  # noqa: BLE001  a stack trace never leaves the API
            return JSONResponse({'code': _prefix('INTERNAL_ERROR'), 'message': 'The evidence request failed.', 'file': None, 'expectedSha256': None, 'actualSha256': None}, status_code=500)
    return wrapper


def _hyper_value(evidence, name):
    return next(r['final_value'] for r in evidence['hyper'] if r['parameter'] == name)


def _variant_counts(evidence):
    dispositions = [r['final_disposition'] for r in evidence['variants']]
    return {'rejected': dispositions.count('REJECTED'), 'notRun': dispositions.count('NOT_RUN'), 'executed': len(dispositions) - dispositions.count('NOT_RUN')}


def _metric_rows(evidence, scope):
    return [r for r in evidence['metrics'] if r['comparison_scope'] == scope]


def _summary(evidence):
    aggregate, runs = evidence['aggregate'], evidence['runRows']
    hyper = evidence['hyper']
    classes = {name: sum(r['classification'] == name for r in hyper) for name in sorted(CLASSIFICATIONS)}
    return {
        'evidence': evidence['stamp'],
        'algorithm': _hyper_value(evidence, 'Algorithm name'), 'trainingEpisodes': _hyper_value(evidence, 'Training episodes'),
        'holdout': {'tasks': len({r['entry'] for r in runs}), 'groups': len({r['group'] for r in runs}), 'manifests': sorted({r['manifest'] for r in runs}), 'seeds': sorted({r['seed'] for r in runs}), 'qRuns': len(runs),
                    'expectedReturn': aggregate['expected_return'], 'pGoal': aggregate['p_goal'], 'pDetected': aggregate['p_detected'], 'expectedActions': aggregate['expected_actions']},
        'counts': {'hyperparameters': len(hyper), 'hyperparametersNotRecorded': sum(r['final_value'] == 'NOT_RECORDED' for r in hyper), 'classifications': classes, 'phases': len(evidence['phases']), **_variant_counts(evidence),
                   'auditErrors': evidence['auditErrors'], 'evidenceFiles': evidence['stamp']['fileCount']},
        'traditional': _metric_rows(evidence, 'traditional_baseline'),
        'conclusions': [
            'Final algorithm: goal-aware filtered tabular Q-learning C5.', f"Training budget: {_hyper_value(evidence, 'Training episodes')}.",
            'Final selection was made before holdout evaluation.', 'Failed variants were not carried into the holdout.', f'The final holdout contains {len(runs)} Q runs.',
            'Q improves over traditional topology-only baselines on the confirmed metrics.', "Q is not universally superior to a planner that is given the simulator's exact probability model.",
            'The final system is research-ready and Windows demonstration-ready, not production-ready.'],
    }


def _curve_payload(evidence):
    return {'evidence': evidence['stamp'], 'quantity': 'Exact expected return of the policy extracted at each checkpoint; not a loss value and not a training-episode average.',
            'statement': 'The exact return of the extracted policy continued to improve at the final registered checkpoint. Mathematical convergence is not claimed.',
            'rows': evidence['curves']}


def _holdout_payload(evidence):
    level = lambda name: [r for r in evidence['levels'] if r['row_level'] == name]  # noqa: E731
    tasks = {}
    for row in evidence['runRows']:
        tasks.setdefault(row['entry'], []).append(row)
    columns = ('expected_return', 'p_goal', 'p_detected', 'expected_actions', 'train_seconds')
    task_rows = [{'entry': entry, 'group': rows[0]['group'], 'runs': len(rows), **{c: st.mean(r[c] for r in rows) for c in columns}} for entry, rows in sorted(tasks.items(), key=lambda kv: int(kv[0]))]
    return {'evidence': evidence['stamp'], 'winRule': evidence['winRule'], 'traditional': _metric_rows(evidence, 'traditional_baseline'), 'supplementary': _metric_rows(evidence, 'strong_supplementary'),
            'oracle': _metric_rows(evidence, 'oracle_reference'), 'manifests': level('manifest'), 'groups': level('group'), 'seeds': level('seed'), 'aggregate': evidence['aggregate'], 'tasks': task_rows,
            'taskRowsNote': 'Mean of the run rows of each task over manifests and seeds.', 'resources': evidence['resources']}


def _variants_payload(evidence):
    executed = [r for r in evidence['variants'] if r['final_disposition'] != 'NOT_RUN']
    return {'evidence': evidence['stamp'], 'counts': _variant_counts(evidence), 'executed': executed, 'notRun': [r for r in evidence['variants'] if r['final_disposition'] == 'NOT_RUN']}


def _repro_payload(evidence):
    report = evidence['report']
    return {'evidence': evidence['stamp'], 'controls': evidence['repro'], 'auditErrors': evidence['auditErrors'],
            'packIntegrity': {k: report[k] for k in ('source_files_hashed', 'source_files_changed', 'final_evidence_26_match_manifest', 'final_evidence_total', 'historical_locked_match_records', 'historical_locked_total', 'training_runs_executed', 'episodes_executed', 'unchanged')},
            'resources': evidence['resources']}


def _sources_payload(evidence):
    return {'evidence': evidence['stamp'], 'dashboardFiles': evidence['manifest']['files'], 'traceability': evidence['trace']}


def _flat_summary(evidence):
    summary = _summary(evidence)
    holdout, counts = summary['holdout'], summary['counts']
    rows = [{'item': 'Algorithm', 'value': summary['algorithm']}, {'item': 'Training episodes', 'value': summary['trainingEpisodes']}]
    rows += [{'item': f'Holdout {k}', 'value': json.dumps(v) if isinstance(v, list) else v} for k, v in holdout.items()]
    rows += [{'item': k, 'value': json.dumps(v) if isinstance(v, dict) else v} for k, v in counts.items()]
    rows += [{'item': 'Conclusion', 'value': c} for c in summary['conclusions']]
    return rows


def _flat_development(evidence):
    return [{'scope': 'development_pilot', **{k: m[k] for k in ('key', 'label', 'role', 'return', 'pGoal', 'pDetected', 'expectedActions')}} for m in evidence['development']['methods']]


def _table(evidence, section):
    return {'summary': lambda: _flat_summary(evidence), 'hyperparameters': lambda: evidence['hyper'], 'phases': lambda: evidence['phases'], 'variants': lambda: evidence['variants'], 'development': lambda: _flat_development(evidence),
            'learning-curve': lambda: evidence['curves'], 'holdout': lambda: evidence['metrics'], 'holdout-levels': lambda: [r for r in evidence['levels'] if r['row_level'] != 'run'],
            'runs': lambda: evidence['runRows'], 'reproducibility': lambda: evidence['repro'], 'sources': lambda: evidence['trace']}[section]()


def _cell(value):
    """Text for spreadsheets: a cell that a spreadsheet would run as a formula gets a leading apostrophe. Numbers stay numbers."""
    text = '' if value is None else json.dumps(value) if isinstance(value, (list, dict)) else str(value)
    if text[:1] in ('=', '@', '\t', '\r') or (text[:1] in ('+', '-') and not re.fullmatch(r'[+-]?\d+(\.\d+)?([eE][+-]?\d+)?', text)):
        return "'" + text
    return text


def _to_csv(rows):
    out = io.StringIO(newline='')
    writer = csv.writer(out, lineterminator='\n')
    columns = list(rows[0]) if rows else []
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_cell(row.get(c)) for c in columns])
    return '\ufeff' + out.getvalue()


def _to_md(rows, section, evidence):
    stamp = evidence['stamp']
    lines = [f'# RL Training Evidence: {section}', '', f"Read-only export. Manifest SHA-256: `{stamp['manifestSha256']}`. Files verified on this request: {stamp['fileCount']}.", '']
    if rows:
        columns = list(rows[0])
        escape = lambda v: ('' if v is None else json.dumps(v) if isinstance(v, (list, dict)) else str(v)).replace('|', '\\|').replace('\r', ' ').replace('\n', ' ')  # noqa: E731
        lines += ['| ' + ' | '.join(columns) + ' |', '|' + '---|' * len(columns)]
        lines += ['| ' + ' | '.join(escape(row.get(c)) for c in columns) + ' |' for row in rows]
    return '\n'.join(lines) + '\n'


@router.get('/summary')
@_guarded
def get_summary():
    return _json(_summary(_evidence()))


@router.get('/hyperparameters')
@_guarded
def get_hyperparameters():
    evidence = _evidence()
    return _json({'evidence': evidence['stamp'], 'rows': evidence['hyper'], 'classifications': _summary(evidence)['counts']['classifications']})


@router.get('/phases')
@_guarded
def get_phases():
    evidence = _evidence()
    return _json({'evidence': evidence['stamp'], 'rows': evidence['phases']})


@router.get('/variants')
@_guarded
def get_variants():
    return _json(_variants_payload(_evidence()))


@router.get('/development')
@_guarded
def get_development():
    evidence = _evidence()
    return _json({'evidence': evidence['stamp'], **evidence['development']})


@router.get('/learning-curve')
@_guarded
def get_learning_curve():
    return _json(_curve_payload(_evidence()))


@router.get('/holdout')
@_guarded
def get_holdout():
    return _json(_holdout_payload(_evidence()))


@router.get('/runs')
@_guarded
def get_runs(
    page: int = Query(1, ge=1, le=1000000), pageSize: int = Query(50, ge=1, le=MAX_PAGE_SIZE), manifest: int | None = Query(None, ge=0), group: int | None = Query(None, ge=0),  # noqa: N803
    task: str | None = Query(None, max_length=64, pattern=r'^[A-Za-z0-9_.-]+$'), seed: int | None = Query(None, ge=0), sortBy: SORT_KEYS = 'manifest', sortDirection: Literal['asc', 'desc'] = 'asc',  # noqa: N803
    search: str | None = Query(None, max_length=100),
):
    evidence = _evidence()
    rows = evidence['runRows']
    facets = {'manifests': sorted({r['manifest'] for r in rows}), 'groups': sorted({r['group'] for r in rows}), 'seeds': sorted({r['seed'] for r in rows}), 'tasks': sorted({r['entry'] for r in rows}, key=int)}
    if manifest is not None:
        rows = [r for r in rows if r['manifest'] == manifest]
    if group is not None:
        rows = [r for r in rows if r['group'] == group]
    if task is not None:
        rows = [r for r in rows if r['entry'] == task]
    if seed is not None:
        rows = [r for r in rows if r['seed'] == seed]
    if search:
        needle = search.strip().lower()
        rows = [r for r in rows if any(needle in str(r[c]).lower() for c in ('manifest', 'group', 'entry', 'seed', 'q_sha256'))]
    identity = lambda r: (r['manifest'], int(r['entry']), r['seed'])  # noqa: E731
    ordered = sorted(rows, key=identity)
    key = (lambda r: int(r['entry'])) if sortBy == 'entry' else (lambda r: r[sortBy])
    ordered.sort(key=key, reverse=sortDirection == 'desc')
    start = (page - 1) * pageSize
    return _json({'evidence': evidence['stamp'], 'total': len(ordered), 'page': page, 'pageSize': pageSize, 'pages': math.ceil(len(ordered) / pageSize), 'sortBy': sortBy, 'sortDirection': sortDirection, 'facets': facets, 'rows': ordered[start:start + pageSize]})


@router.get('/reproducibility')
@_guarded
def get_reproducibility():
    return _json(_repro_payload(_evidence()))


@router.get('/sources')
@_guarded
def get_sources():
    return _json(_sources_payload(_evidence()))


@router.get('/export')
@_guarded
def get_export(section: SECTIONS = 'summary', format: Literal['json', 'csv', 'md'] = 'json'):  # noqa: A002
    evidence = _evidence()
    rows = _table(evidence, section)
    name = f'rl_training_evidence_{section.replace("-", "_")}.{format}'
    headers = {'Content-Disposition': f'attachment; filename="{name}"', 'Cache-Control': 'no-store'}
    if format == 'json':
        return Response(_dump({'evidence': evidence['stamp'], 'section': section, 'rows': rows}), media_type='application/json', headers=headers)
    if format == 'csv':
        return Response(_to_csv(rows), media_type='text/csv; charset=utf-8', headers=headers)
    return Response(_to_md(rows, section, evidence), media_type='text/markdown; charset=utf-8', headers=headers)
