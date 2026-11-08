"""Versioned grounded-v2 endpoints (rl_final_integration_v1). Registered by service.py; the V2.2 routes are untouched.

GET  /api/research/rl-final-results                       frozen thesis evidence, read-only, SHA-checked against the manifest
GET  /api/analysis/grounded-v2/datasets/{datasetId}/endpoints   start / goal candidates of a registered dataset
POST /api/analysis/grounded-v2/upload                     upload a ZIP (the same safe intake as /api/datasets/upload, with stable error codes)
POST /api/analysis/grounded-v2                            start an analysis of a registered dataset (worker subprocess)
GET  /api/analysis/grounded-v2/history                    history, newest first (read from run directories only)
GET  /api/analysis/grounded-v2/{analysisId}               progress / result
GET  /api/analysis/grounded-v2/{analysisId}/export         export as json | csv | md

The ZIP itself is admitted by the existing POST /api/datasets/upload (safe import: size limits, no traversal, no links,
JSON detection), so a ZIP goes through exactly one validated intake path.

Every error of these routes has the body {"detail": {"code": <stable code>, "message": <text without paths>}}.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import statistics as st
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock, Thread
from time import perf_counter, sleep
from typing import Literal

import yaml
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from rladpath.api import process_identity
from rladpath.experiment_v2 import grounded_release_lock as release_lock
from rladpath.paths import CODE_ROOT, data_root, q_cache_dir

router = APIRouter()
ROOT = data_root()
ANALYSES_DIR = ROOT / 'outputs/grounded_v2/analyses'
CACHE_DIR = q_cache_dir(ROOT)
EVIDENCE_DIR = CODE_ROOT / 'outputs/review3/rl_final_integration_v1'
EVIDENCE_MANIFEST = EVIDENCE_DIR / 'FINAL_EVIDENCE_MANIFEST.json'
BA = 'outputs/reward_reference_v2_grounded/baseline_alignment_v1'
ID_RE = re.compile(r'[0-9a-f]{32}')
PROCS: dict = {}
LOCK = Lock()
RESERVED = {'slot': False}     # held from the busy check until the worker is registered, so two requests cannot both start one
WATCHDOG = {'thread': None}
WATCHDOG_SECONDS = 5
TERMINAL_STATUS = {'timeout': 'timed_out', 'cancelled': 'cancelled'}
TIMEOUT_SECONDS = 3 * 3600
REAP_SECONDS = 5
GOAL_MODES = Literal['DOMAIN_ADMIN_PRIVILEGE', 'OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED', 'MEMBERSHIP_REACHED', 'TGS_ACQUIRED', 'TICKET_OBTAINED']
METHOD_KEYS = ('q_learning', 'dijkstra', 'greedy')


PATH_RE = re.compile(r'[A-Za-z]:[\\/][^\s\'"]*|(?<![\w.])/(?:[\w.-]+/)+[\w.-]*')
UPLOAD_CODES = {413: 'zip_too_large', 415: 'unsupported_media_type', 422: 'invalid_zip', 429: 'upload_busy', 503: 'storage_unavailable'}


def _service():
    from rladpath.api import service
    return service


def _error(status, code, message, **extra):
    return HTTPException(status, {'code': code, 'message': PATH_RE.sub('<path>', str(message)), **extra})


def _model(dataset_id):
    """service.model() with this contract's error body. The shared function keeps its own error format for the V2.2 routes."""
    try:
        return _service().model(dataset_id)
    except HTTPException as error:
        if error.status_code == 404:
            raise _error(404, 'dataset_not_found', 'Không tìm thấy dataset đã đăng ký.') from error
        raise _error(422, 'dataset_unreadable', 'Không đọc được dataset đã đăng ký.') from error


def _now():
    return datetime.now(timezone.utc).isoformat()


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _write(path, obj):
    tmp = Path(path).with_name(Path(path).name + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)


# ---- frozen thesis evidence ------------------------------------------------------------------------------------------------------
EVIDENCE_METRICS = [  # (main_benchmark label, key, direction, unit)
    ('Expected return', 'expected_return', 'higher', ''), ('P(goal)', 'p_goal', 'higher', ''), ('P(detected)', 'p_detected', 'lower', ''),
    ('Expected actions', 'expected_actions', 'lower', ''), ('Cold inference latency (s)', 'cold_latency_s', 'lower', 's'),
    ('Warm / cached latency per decision (s)', 'warm_latency_s', 'lower', 's'), ('Peak serving RAM, cold (bytes)', 'serving_ram_mib', 'lower', 'MiB'),
    ('Training time (s)', 'training_seconds', 'lower', 's'), ('Choke top-3 delta_V', 'choke_delta_V', 'higher', ''),
    ('Choke top-3 delta_P_goal', 'choke_delta_P_goal', 'higher', ''), ('Alternative-edge coverage', 'choke_coverage', 'higher', ''),
    ('Share of entries with no path to goal (top-3)', 'choke_goal_unreachable', 'higher', '')]
CHOKE_KEYS = ('choke_delta_V', 'choke_delta_P_goal', 'choke_coverage', 'choke_goal_unreachable')


def _evidence_changed(found):
    first = found[0]['file']
    return HTTPException(409, {'code': 'evidence_changed', 'message': f'{first} không khớp SHA-256 đã khóa', 'mismatches': found})


def _verified_evidence():
    """(manifest, {relative path: bytes} of the files this endpoint serves). The manifest is checked against its pinned hash and
    every file it lists against the manifest, on each request: the numbers are never served from a changed file."""
    manifest = _read(EVIDENCE_MANIFEST)
    if not isinstance(manifest, dict) or 'files' not in manifest:
        raise HTTPException(503, {'code': 'evidence_manifest_missing', 'message': 'Không đọc được FINAL_EVIDENCE_MANIFEST.json'})
    actual = release_lock.file_sha256(EVIDENCE_MANIFEST)
    if actual != release_lock.EXPECTED_EVIDENCE_MANIFEST_SHA256:
        raise _evidence_changed([{'file': release_lock.EVIDENCE_MANIFEST_REL, 'expected': release_lock.EXPECTED_EVIDENCE_MANIFEST_SHA256, 'actual': actual}])
    wanted = [f'{BA}/main_benchmark.csv', f'{BA}/traditional_baseline_results.csv', f'{BA}/traditional_group_summary.csv',
              f'{BA}/plan.yaml', f'{BA}/rl_strengths_traditional.csv', f'{BA}/limitations_traditional.csv']
    records = {f['path']: f['sha256'] for f in manifest['files']}
    for rel in wanted:
        if rel not in records:
            raise HTTPException(503, {'code': 'evidence_not_in_manifest', 'message': rel})
    found = release_lock.mismatches(CODE_ROOT, records)
    if found:
        raise _evidence_changed(found)
    out = {rel: (CODE_ROOT / rel).read_bytes() for rel in wanted}
    return manifest, out


def _num(s):
    s = (s or '').strip()
    if s in ('', 'n/a'):
        return None
    return float(s.split()[0])


def _dijkstra_cached(files):
    """Stored-path latency / bytes with the official aggregation (task -> manifest -> group); main_benchmark rounds them to 0."""
    plan = yaml.safe_load(files[f'{BA}/plan.yaml'].decode('utf-8'))
    rows = {(int(r['manifest_seed']), r['entry']): r for r in csv.DictReader(io.StringIO(files[f'{BA}/traditional_baseline_results.csv'].decode('utf-8')))}
    res = {}
    for col in ('dijkstra_hop_cached_latency_s', 'dijkstra_hop_cached_serving_ram_bytes'):
        res[col] = st.mean(st.mean(st.mean(float(rows[(m, str(t))][col]) for t in ts) for m in plan['holdout']['manifests'])
                           for ts in plan['holdout']['groups'].values())
    return res


@router.get('/api/research/rl-final-results')
def rl_final_results():
    manifest, files = _verified_evidence()
    rows = {r['metric']: r for r in csv.DictReader(io.StringIO(files[f'{BA}/main_benchmark.csv'].decode('utf-8')))}
    cached = _dijkstra_cached(files)
    methods = {k: {'key': k, 'label': lab, 'values': {}} for k, lab in (
        ('q_learning', 'Q-learning — học từ trải nghiệm'), ('dijkstra', 'Dijkstra — đường ít bước nhất'),
        ('greedy', 'Greedy — bước gần mục tiêu nhất'))}
    comparison = []
    for label, key, direction, unit in EVIDENCE_METRICS:
        r = rows[label]
        vals = {'q_learning': _num(r['Q_learning']), 'dijkstra': _num(r['Dijkstra_fewest_hop']), 'greedy': _num(r['Greedy_topology'])}
        if key == 'warm_latency_s':
            vals['dijkstra'] = cached['dijkstra_hop_cached_latency_s']
        for m, v in vals.items():
            methods[m]['values'][key] = v
        entry = {'metric': key, 'label': label, 'direction': direction, 'unit': unit, 'values': vals, 'vs': {}}
        for opp, col in (('dijkstra', 'Dijkstra_fewest_hop'), ('greedy', 'Greedy_topology')):
            win = r[f'winner_vs_{col}']
            if win == 'n/a' or not r.get(f'vs_{col}_diff_favour_Q'):
                entry['vs'][opp] = {'outcome': 'not_applicable'}
                continue
            outcome = 'q_wins' if win == 'Q' else 'not_confirmed' if win == 'no clear winner' else 'q_loses'
            scale = 1 / 1048576 if unit == 'MiB' else 1
            entry['vs'][opp] = {'outcome': outcome, 'diffFavourQ': float(r[f'vs_{col}_diff_favour_Q']) * scale,
                                'ci95': [x * scale for x in json.loads(r[f'vs_{col}_ci95'])],
                                'groupsWTL': json.loads(r[f'vs_{col}_groups_WTL']), 'tasksWTL': json.loads(r[f'vs_{col}_tasks_WTL'])}
        comparison.append(entry)
    methods['dijkstra']['values']['stored_path_bytes'] = cached['dijkstra_hop_cached_serving_ram_bytes']
    table = lambda rel: list(csv.DictReader(io.StringIO(files[f'{BA}/{rel}'].decode('utf-8'))))  # noqa: E731
    return {
        'methods': methods,
        'comparison': [c for c in comparison if c['metric'] not in CHOKE_KEYS],
        'choke_points': {'scope': 'counterfactual_on_graph_clone', 'k': 3, 'rows': [c for c in comparison if c['metric'] in CHOKE_KEYS],
                         'note': 'Top-3 của Greedy topology trùng Dijkstra ít hop ở 123/123 task × manifest.'},
        'metadata': {
            'source': 'frozen holdout evidence (read-only)', 'freezeDate': manifest.get('freeze_date'),
            'finalMethod': manifest.get('final_method'), 'holdout': manifest.get('holdout'),
            'strengths': table('rl_strengths_traditional.csv'), 'limitations': table('limitations_traditional.csv'),
            'winRule': manifest.get('win_rule'), 'amendment': manifest.get('amendment'), 'qRetrained': manifest.get('q_retrained'),
            'verifiedFiles': {rel: hashlib.sha256(b).hexdigest() for rel, b in files.items()},
            'strongComparatorNote': 'Đối chứng mạnh (Dijkstra −ln(ps), Greedy theo ps, DP) chỉ có trong outputs/review3/R3_FINAL_RL_RESULTS.md; '
                                    'không thuộc ba phương pháp chính. Q thua Dijkstra −ln(ps) về return và choke point.',
            'forbiddenClaims': ['Q thắng toàn diện', 'Q luôn nhanh hơn', 'Q tối ưu', 'Q thắng Greedy về return', 'Q tốt hơn weighted Dijkstra',
                                'remediation đã áp dụng trên AD thật'],
            'figures': sorted(p.name for p in (EVIDENCE_DIR / 'figures').glob('*.png')) if (EVIDENCE_DIR / 'figures').is_dir() else []}}


@router.get('/api/research/rl-final-results/figures/{name}')
def rl_final_figure(name: str):
    if not re.fullmatch(r'fig_[a-z_]+\.(png|svg)', name):
        raise _error(404, 'figure_not_found', 'Không tìm thấy hình')
    path = (EVIDENCE_DIR / 'figures' / name).resolve()
    if path.parent != (EVIDENCE_DIR / 'figures').resolve() or not path.is_file() or path.is_symlink():
        raise _error(404, 'figure_not_found', 'Không tìm thấy hình')
    rel = f'outputs/review3/rl_final_integration_v1/figures/{name}'
    expected = release_lock.EXPECTED_FIGURES.get(rel)
    if expected is None:
        raise _error(404, 'figure_not_found', 'Không tìm thấy hình')
    data = path.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise _evidence_changed([{'file': rel, 'expected': expected, 'actual': actual}])
    return Response(data, media_type='image/png' if name.endswith('.png') else 'image/svg+xml')


# ---- dataset endpoints -----------------------------------------------------------------------------------------------------------
@router.post('/api/analysis/grounded-v2/upload', status_code=201)
async def upload_zip(request: Request):
    """The one safe intake (service.upload_dataset), with this contract's error body. A ZIP already registered stays as it is (409)."""
    try:
        return await _service().upload_dataset(request)
    except HTTPException as error:
        detail = error.detail if isinstance(error.detail, dict) else {'message': error.detail}
        if error.status_code == 409:
            raise _error(409, 'duplicate', 'ZIP này đã được đăng ký; dữ liệu cũ được giữ nguyên.', datasetId=detail.get('datasetId')) from error
        raise _error(error.status_code, UPLOAD_CODES.get(error.status_code, 'upload_failed'), detail.get('message', 'Không nhập được ZIP.')) from error


@router.get('/api/analysis/grounded-v2/datasets/{dataset_id}/endpoints')
def dataset_endpoints(dataset_id: str, q: str = '', limit: int = 500):
    service = _service()
    _, _, _, graph, actions = _model(dataset_id)
    needle = q.strip().lower()
    nodes = []
    for n, d in graph.nodes(data=True):
        name = str(d.get('name') or n)
        if needle and needle not in name.lower() and needle not in str(n).lower():
            continue
        nodes.append({'id': n, 'name': name, 'type': d.get('type')})
    nodes.sort(key=lambda x: (x['name'].lower(), x['id']))
    try:
        suggestions = service.scenarios(dataset_id, graph, actions)
    except HTTPException:
        suggestions = []
    return {'datasetId': dataset_id, 'total': len(nodes), 'nodes': nodes[:max(1, min(limit, 5000))],
            'suggestions': [{k: s.get(k) for k in ('id', 'sourceId', 'sourceName', 'targetId', 'targetName', 'goalMode')} for s in suggestions]}


# ---- analyses --------------------------------------------------------------------------------------------------------------------
class GroundedRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    datasetId: str = Field(min_length=1, max_length=200)
    entry: str = Field(min_length=1, max_length=256)
    target: str = Field(min_length=1, max_length=256)
    goalMode: GOAL_MODES = 'OBJECT_CONTROL'
    seed: int | None = Field(default=None, ge=0, le=2 ** 31 - 2)
    researchSupplementary: bool = False
    waitSeconds: float = Field(default=0, ge=0, le=30)


def _dataset_identity(service, dataset_id):
    """(config_path, dataset_sha256, dataset name). The hash is the admitted ZIP's SHA-256 when known."""
    config, path, manifest, graph, actions = _model(dataset_id)
    registered, _ = service.get_dataset_config(dataset_id)
    imported = service.upload_record({**registered, **config}) or {}
    integrity = (manifest or {}).get('integrity') or {}
    sha = imported.get('sha256') or integrity.get('source_zip_sha256')
    if not sha:
        sha = hashlib.sha256(json.dumps(manifest, sort_keys=True, default=str).encode('utf-8')).hexdigest()
    name = imported.get('sourceZipName') or integrity.get('source_zip_name') or dataset_id
    return path, str(sha).lower(), name, graph


def _directory(analysis_id):
    if not ID_RE.fullmatch(analysis_id or ''):
        raise _error(404, 'analysis_not_found', 'Không tìm thấy phân tích')
    root = ANALYSES_DIR.resolve()
    d = (ANALYSES_DIR / analysis_id).resolve()
    if d.parent != root or not d.is_dir() or d.is_symlink():
        raise _error(404, 'analysis_not_found', 'Không tìm thấy phân tích')
    return d


def _running():
    with LOCK:
        entries = list(PROCS.items())
    for aid, (proc, began) in entries:
        directory = ANALYSES_DIR / aid
        if proc.poll() is None and ((directory / 'result.json').exists() or (directory / 'error.json').exists()):
            try:   # the terminal record is written just before the worker exits: a finished job must not read as busy
                proc.wait(5)
            except subprocess.TimeoutExpired:
                pass
        if proc.poll() is None and perf_counter() - began > TIMEOUT_SECONDS:
            _stop_timed_out(directory, proc, aid)
        elif proc.poll() is not None:
            with LOCK:
                PROCS.pop(aid, None)
    with LOCK:
        return list(PROCS)


def _stop_timed_out(directory, proc, analysis_id):
    """Kill a worker past the job limit and leave a terminal record, so a stuck job can never look running forever."""
    proc.kill()
    proc.wait(10)
    with LOCK:
        PROCS.pop(analysis_id, None)
    if not (directory / 'result.json').exists():
        _write(directory / 'error.json', {'code': 'timeout', 'message': 'Phân tích vượt thời hạn cho phép và đã bị dừng.', 'status': 504})


@router.post('/api/analysis/grounded-v2', status_code=202)
def start_analysis(req: GroundedRequest):
    try:
        release_lock.verify_config(CODE_ROOT)
    except release_lock.ReleaseIntegrityError as error:
        raise HTTPException(error.status, {'code': error.code, 'message': error.message, 'mismatches': error.mismatches}) from error
    service = _service()
    if req.seed in (101, 102, 103, 104, 105):
        raise HTTPException(422, {'code': 'holdout_seed', 'message': 'Seed 101–105 dành riêng cho holdout luận văn.'})
    path, sha, name, graph = _dataset_identity(service, req.datasetId)
    if req.entry not in graph or req.target not in graph:
        raise _error(422, 'bad_endpoints', 'Start hoặc goal không thuộc graph của dataset này.')
    if req.entry == req.target:
        raise HTTPException(422, {'code': 'bad_endpoints', 'message': 'Start và goal phải khác nhau.'})
    busy = _running()
    with LOCK:
        if busy or PROCS or RESERVED['slot']:
            raise HTTPException(429, {'code': 'busy', 'message': 'Đang có một phân tích grounded-v2 chạy; thử lại sau.'})
        RESERVED['slot'] = True
    try:
        return _launch(req, path, sha, name, graph)
    finally:
        with LOCK:
            RESERVED['slot'] = False


def _ensure_watchdog():
    """The job limit holds even when no browser is polling."""
    def loop():
        while True:
            sleep(WATCHDOG_SECONDS)
            if not _running():
                with LOCK:
                    WATCHDOG['thread'] = None
                return
    with LOCK:
        if WATCHDOG['thread'] is None:
            WATCHDOG['thread'] = Thread(target=loop, daemon=True, name='grounded-v2-watchdog')
            WATCHDOG['thread'].start()


def _launch(req, path, sha, name, graph):
    analysis_id = uuid.uuid4().hex
    directory = ANALYSES_DIR / analysis_id
    directory.mkdir(parents=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {'analysisId': analysis_id, 'datasetId': req.datasetId, 'datasetName': name, 'datasetSha256': sha,
               'entry': req.entry, 'target': req.target, 'goalMode': req.goalMode, 'seed': req.seed,
               'researchSupplementary': req.researchSupplementary, 'configPath': str(path), 'root': str(ROOT),
               'cacheDir': str(CACHE_DIR), 'startedAt': _now(),
               'entryName': graph.nodes[req.entry].get('name', req.entry), 'targetName': graph.nodes[req.target].get('name', req.target)}
    _write(directory / 'request.json', payload)
    _write(directory / 'progress.json', {'phase': 'Đang khởi động worker', 'fraction': 0.0, 'stage': 'queued', 'history': [{'stage': 'queued', 'at': _now()}], 'at': _now()})
    env = {**os.environ, 'PYTHONPATH': str(CODE_ROOT / 'src') + os.pathsep + os.environ.get('PYTHONPATH', '')}
    try:
        with (directory / 'worker.log').open('wb') as log:
            proc = subprocess.Popen([sys.executable, '-m', 'rladpath.experiment_v2.grounded_analysis_v1', str(directory / 'request.json'),
                                     str(directory)], cwd=str(CODE_ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        _write(directory / 'error.json', {'code': 'worker_spawn_failed', 'message': f'{type(error).__name__}: {error}', 'status': 500})
        raise HTTPException(500, {'code': 'worker_spawn_failed', 'message': 'Không khởi chạy được worker.'}) from error
    _write(directory / 'worker.json', {'pid': proc.pid, 'startToken': process_identity.wait_for_token(proc.pid, alive=lambda: proc.poll() is None)})
    with LOCK:
        PROCS[analysis_id] = (proc, perf_counter())
    _ensure_watchdog()
    deadline = perf_counter() + req.waitSeconds
    while req.waitSeconds and perf_counter() < deadline and proc.poll() is None:
        sleep(0.05)
    return status(analysis_id)


@router.post('/api/analysis/grounded-v2/{analysis_id}/cancel')
def cancel(analysis_id: str):
    """Stops the worker of this job only: a tracked process, or a recorded one whose start token still matches, so a reused PID is never killed."""
    if not ID_RE.fullmatch(analysis_id):
        raise _error(404, 'analysis_not_found', 'Không tìm thấy phân tích.')
    directory = ANALYSES_DIR / analysis_id
    if not directory.is_dir():
        raise _error(404, 'analysis_not_found', 'Không tìm thấy phân tích.')
    if (directory / 'result.json').exists() or (directory / 'error.json').exists():
        return _status_of(directory)
    with LOCK:
        entry = PROCS.pop(analysis_id, None)
    if entry is not None:
        entry[0].kill()
        entry[0].wait(10)
    else:
        worker = _read(directory / 'worker.json') or {}
        if worker.get('startToken') is not None and process_identity.start_token(worker.get('pid')) == worker['startToken']:
            import psutil
            psutil.Process(worker['pid']).kill()
    if not (directory / 'result.json').exists():
        _write(directory / 'error.json', {'code': 'cancelled', 'message': 'Phân tích đã bị hủy theo yêu cầu.', 'status': 499})
    return _status_of(directory)


def _error_view(error):
    view = {k: error.get(k) for k in ('code', 'message')}
    if error.get('mismatches'):
        view['mismatches'] = error['mismatches']
    return view


def _reap(analysis_id):
    """The worker of a job with a terminal record is exiting: collect it now. Bounded; one slow to exit stays tracked for _running()."""
    with LOCK:
        entry = PROCS.get(analysis_id)
    if entry is None:
        return
    try:
        entry[0].wait(REAP_SECONDS)
    except subprocess.TimeoutExpired:
        return
    with LOCK:
        PROCS.pop(analysis_id, None)


def _status_of(directory):
    request = _read(directory / 'request.json') or {}
    analysis_id = directory.name
    base = {'analysisId': analysis_id, 'datasetId': request.get('datasetId'), 'datasetName': request.get('datasetName'),
            'entry': request.get('entry'), 'target': request.get('target'), 'entryName': request.get('entryName'),
            'targetName': request.get('targetName'), 'goalMode': request.get('goalMode'), 'startedAt': request.get('startedAt')}
    result, error = _read(directory / 'result.json'), _read(directory / 'error.json')
    if result is not None or error is not None:
        _reap(analysis_id)
    if result is not None:
        return {**base, 'status': 'completed', 'progress': {'phase': 'Hoàn tất', 'fraction': 1.0}, 'result': result}
    if error is not None:
        return {**base, 'status': TERMINAL_STATUS.get(error.get('code'), 'failed'), 'error': _error_view(error)}
    progress = _read(directory / 'progress.json') or {'phase': 'Đang khởi động', 'fraction': 0.0}
    with LOCK:
        entry = PROCS.get(analysis_id)
    if entry is None:     # not started by this API process (it restarted): only the recorded worker identity can say it is alive
        worker = _read(directory / 'worker.json') or {}
        alive = worker.get('startToken') is not None and process_identity.start_token(worker.get('pid')) == worker['startToken']
        started = request.get('startedAt')
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(started)).total_seconds() if started else TIMEOUT_SECONDS + 1
        if not alive or age > TIMEOUT_SECONDS:
            return {**base, 'status': 'interrupted', 'error': {'code': 'interrupted', 'message': 'Worker không còn chạy và không để lại kết quả.'}}
        return {**base, 'status': 'running', 'progress': progress}
    proc, began = entry
    code = proc.poll()
    if code is None and perf_counter() - began > TIMEOUT_SECONDS:
        _stop_timed_out(directory, proc, analysis_id)
        error = _read(directory / 'error.json') or {}
        return {**base, 'status': 'timed_out', 'error': _error_view(error)}
    if code is None:
        return {**base, 'status': 'running', 'progress': progress, 'elapsedSeconds': round(perf_counter() - began, 1)}
    with LOCK:
        PROCS.pop(analysis_id, None)
    result, error = _read(directory / 'result.json'), _read(directory / 'error.json')
    if result is not None:
        return {**base, 'status': 'completed', 'progress': {'phase': 'Hoàn tất', 'fraction': 1.0}, 'result': result}
    if error is None:
        error = {'code': 'worker_crashed', 'message': f'Worker kết thúc với mã {code} và không để lại kết quả.'}
        _write(directory / 'error.json', {**error, 'status': 500})
    return {**base, 'status': 'failed', 'error': _error_view(error)}


def _summary(row):
    out = {k: v for k, v in row.items() if k != 'result'}
    result = row.get('result')
    if result:
        methods = result.get('methods', {})
        out['returns'] = {k: methods.get(k, {}).get('expected_return') for k in METHOD_KEYS}
        out['cache'] = (methods.get('q_learning') or {}).get('cache', {}).get('status')
        out['chokeStatus'] = result.get('choke_points', {}).get('status')
    return out


@router.get('/api/analysis/grounded-v2/history')
def history(limit: int = 50):
    if not ANALYSES_DIR.is_dir():
        return {'analyses': []}
    rows = []
    for d in ANALYSES_DIR.iterdir():
        if d.is_dir() and not d.is_symlink() and ID_RE.fullmatch(d.name):
            rows.append(_summary(_status_of(d)))
    rows.sort(key=lambda r: r.get('startedAt') or '', reverse=True)
    return {'analyses': rows[:max(1, min(limit, 500))]}


@router.get('/api/analysis/grounded-v2/{analysis_id}')
def status(analysis_id: str):
    return _status_of(_directory(analysis_id))


def _fmt(v):
    if v is None:
        return ''
    if isinstance(v, float):
        return f'{v:.6g}' if (abs(v) < 1e-3 and v != 0) or abs(v) >= 1e6 else f'{v:.4f}'.rstrip('0').rstrip('.')
    return str(v)


def _text_cell(value):
    """A text cell a spreadsheet would run as a formula gets a leading apostrophe. Numeric columns never pass through here."""
    text = '' if value is None else str(value)
    return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text


def export_csv(result):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['metric', 'direction', 'q_learning', 'dijkstra', 'greedy', 'best'])
    for r in result['comparison']['rows']:
        w.writerow([r['metric'], r['direction'], *(_fmt(r['values'].get(k)) for k in METHOD_KEYS), ' '.join(r['best'])])
    choke = result['choke_points']
    w.writerow(['section', 'method', 'type', 'source', 'target', 'action_id', 'occupancy_expected_attempts_per_episode', 'occupancy_horizon'])
    for m in METHOD_KEYS:
        for i, e in enumerate(choke['methods'][m]['top3'], 1):
            w.writerow([f'policy_usage_top{i}', m, _text_cell(e['type']), _text_cell(e['sourceName']), _text_cell(e['targetName']), _text_cell(e['actionId'] + (' (padding)' if e.get('padding') else '')), _fmt(e.get('occupancy')), choke.get('occupancy_horizon', 'NOT_VERIFIED_NEW_DEFINITION')])
    w.writerow(['section', 'method', 'delta_V', 'delta_P_goal', 'dp_occupancy_share_on_removed_edges', 'dp_policy_goal_probability_zero', 'horizon', 'goal_reachability_after_removal'])
    for m in METHOD_KEYS:
        c = choke['methods'][m]
        for row in c.get('goal_reachability_after_removal') or [{'horizon': '', 'structural': {'status': 'NOT_VERIFIED_NEW_DEFINITION'}}]:
            w.writerow(['removal_impact', m, _fmt(c.get('delta_V')), _fmt(c.get('delta_P_goal')), _fmt(c.get('alternative_edge_coverage')), c.get('dp_policy_goal_probability_zero', ''), row['horizon'], row['structural']['status']])
    return buf.getvalue()


def export_md(row):
    result, meta = row['result'], row['result']['metadata']
    task = meta['task']
    lines = [f"# Phân tích grounded-v2 — {meta.get('datasetName') or meta.get('datasetId')}", '',
             f"- Start: {task['entryName']} → goal: {task['targetName']} ({task['goal_mode']}), d* = {task['dStar']}, horizon {task['horizon']}",
             f"- Dataset SHA-256: `{meta['datasetSha256']}`; manifest seed {meta['manifest']['seed']}; Q seed {meta['seed']} ({meta['seedSource']})",
             f"- Cấu hình C5: `{meta['config']['sha256']}`, {meta['config']['episodes']} episode; cache Q: {result['methods']['q_learning']['cache']['status']}",
             '- Kết quả một task, không phải bằng chứng luận văn; không thuộc holdout.', '',
             '| Chỉ số | Q-learning | Dijkstra | Greedy | Tốt nhất |', '|---|---|---|---|---|']
    for r in result['comparison']['rows']:
        lines.append(f"| {r['label']} {'↑' if r['direction'] == 'higher' else '↓'} | " + ' | '.join(_fmt(r['values'].get(k)) for k in METHOD_KEYS)
                     + f" | {', '.join(r['best'])} |")
    lines += ['', '## Đường đi (khi mọi bước thành công)', '']
    for k in METHOD_KEYS:
        steps = result['methods'][k]['route']['steps']
        lines.append(f"- **{result['methods'][k]['label']}:** " + (' → '.join(f"{s['sourceName']} —{s['type']}→ {s['targetName']}" for s in steps) or '—'))
    choke = result['choke_points']
    lines += ['', f"## Cạnh được chính sách sử dụng nhiều nhất (horizon {choke.get('occupancy_horizon', 'chưa ghi')})", '',
              'Đơn vị: số lần thử kỳ vọng mỗi episode. Đây là mức sử dụng của chính sách, không bảo đảm là tập cạnh có tác động khắc phục lớn nhất.', '']
    for k in METHOD_KEYS:
        c = choke['methods'][k]
        lines.append(f"- **{k}**: " + '; '.join(f"{e['type']} {e['sourceName']}→{e['targetName']}" + (f" (occupancy {_fmt(e['occupancy'])})" if 'occupancy' in e else '') + (' (padding)' if e.get('padding') else '') for e in c['top3']))
    lines += ['', f"## Tác động khi loại bỏ cạnh ({choke.get('status')})", '', choke['note'], '']
    for k in METHOD_KEYS:
        c = choke['methods'][k]
        impact = f"ΔV {_fmt(c.get('delta_V'))}, ΔP(goal) {_fmt(c.get('delta_P_goal'))}, tỷ trọng occupancy của attacker DP trên cạnh bị loại {_fmt(c.get('alternative_edge_coverage'))}" if 'delta_V' in c else 'chưa có ΔV'
        checks = c.get('goal_reachability_after_removal')
        reach = '; '.join(f"trong {row['horizon']} bước: {row['structural']['status']}" for row in checks) if checks else 'Chưa kiểm chứng theo định nghĩa mới'
        lines.append(f"- **{k}** (loại bỏ top-3): {impact}. Khả năng tới mục tiêu trong H bước: {reach}.")
    for row in choke.get('required_edges') or []:
        names = '; '.join(f"{e['sourceName']}→{e['targetName']}" for e in row.get('views', [])) or 'không có'
        lines.append(f"- Cạnh bắt buộc để tới mục tiêu trong phạm vi {row['horizon']} bước của mô hình này: {names}.")
    lines += ['', '## Điểm mạnh', ''] + [f'- {s}' for s in result['comparison']['strengths'] or ['(không có trên task này)']]
    lines += ['', '## Hạn chế', ''] + [f'- {s}' for s in result['comparison']['limitations']]
    return '\n'.join(lines) + '\n'


@router.get('/api/analysis/grounded-v2/{analysis_id}/export')
def export(analysis_id: str, format: str = 'json'):
    if format not in ('json', 'csv', 'md'):
        raise _error(422, 'bad_export_format', 'Định dạng xuất phải là json, csv hoặc md.')
    row = _status_of(_directory(analysis_id))
    if row['status'] != 'completed':
        raise _error(409, 'not_completed', 'Phân tích chưa hoàn tất.')
    if format == 'json':
        body, media = json.dumps(row['result'], ensure_ascii=False, indent=1), 'application/json'
    elif format == 'csv':
        body, media = export_csv(row['result']), 'text/csv'
    else:
        body, media = export_md(row), 'text/markdown'
    return Response(body.encode('utf-8'), media_type=f'{media}; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="grounded_v2_{analysis_id}.{format}"'})
