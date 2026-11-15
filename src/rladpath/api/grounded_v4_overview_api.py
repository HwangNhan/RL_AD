"""HTTP API of the Automatic dataset overview (contract goal-a-v4-dataset-overview-v1).

POST /api/analysis/grounded-v4/datasets/{dataset_id}/overview   start (or attach to) an overview of the dataset
GET  /api/analysis/grounded-v4/datasets/{dataset_id}/overviews  overviews of the dataset
GET  /api/analysis/grounded-v4/overview/{overview_id}            state, progress, coverage and the (partial) aggregate
POST /api/analysis/grounded-v4/overview/{overview_id}/cancel     cancel between steps; finished pairs are kept
POST /api/analysis/grounded-v4/overview/{overview_id}/resume     continue from the first pair without a stored result
GET  /api/analysis/grounded-v4/overview/{overview_id}/pair       full structural record of one pair

The work runs in one supervised worker process (process tree, memory and time guards, as for Demo jobs); requests never
run the survey or the verification synchronously. At most one overview worker runs at a time; a request for the overview
already running attaches to it instead of starting a second worker. Nothing here starts T2 training: training stays the
existing per-pair job API (POST /api/analysis/grounded-v4), started explicitly by the user.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from rladpath.paths import CODE_ROOT
from rladpath.runtime.process_tree import JobTree

from . import grounded_v4_api as v4
from . import grounded_v4_overview as ov
from . import grounded_v4_structural as st

router = APIRouter()
_LOCK = threading.RLock()
_ACTIVE = {}                      # overview id -> (Popen, JobTree)
OVERVIEW_TIMEOUT_SECONDS = 3600
OVERVIEW_MEMORY_LIMIT_BYTES = 2 * 1024 ** 3
POLL_SECONDS = 0.5
STOP_GRACE_SECONDS = 5.0


class OverviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    entryIds: list[str] | None = Field(default=None, max_length=5000)
    targetIds: list[str] | None = Field(default=None, max_length=500)
    entryTypes: list[str] | None = Field(default=None, max_length=2)
    maxPairs: int = Field(default=ov.DEFAULT_RUN_BUDGET['maxPairs'], ge=1, le=20000)
    runMaxSeconds: float = Field(default=ov.DEFAULT_RUN_BUDGET['maxSeconds'], ge=5, le=3500)
    pairMaxSeconds: float = Field(default=st.DEFAULT_BUDGET['maxSeconds'], ge=1, le=600)
    pairSearchStateLimit: int = Field(default=st.DEFAULT_BUDGET['searchStateLimit'], ge=100, le=2_000_000)


def _root():
    return v4._store_root()


def _dataset_folder(dataset_id):
    """Short folder names keep the store under the Windows MAX_PATH limit; full keys are stored inside the files."""
    return dataset_id[:16]


def _pair_store(dataset_id):
    return ov.PairStore(_root() / 'structural_pairs' / _dataset_folder(dataset_id), v4._write_json)


def _overview_dir(overview_id):
    if not v4._JOB.fullmatch(overview_id or ''):
        raise HTTPException(404, {'code': 'overview_not_found'})
    for path in (_root() / 'overviews').glob(f'*/{overview_id}'):
        v4._no_links(path)
        return path
    raise HTTPException(404, {'code': 'overview_not_found'})


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError, ValueError):
        return None


def _final(directory):
    value, marker = _read(directory / 'overview.json'), _read(directory / 'overview.sha256.json')
    if value is None or marker is None or marker.get('sha256') != v4._object_digest(value):
        return None
    return value


def _alive(overview_id):
    with _LOCK:
        entry = _ACTIVE.get(overview_id)
    return entry is not None and entry[0].poll() is None


def _spawn(directory, request):
    """One supervised worker. The monitor enforces the memory / time guards and records how the process ended."""
    env = os.environ.copy()
    env['PYTHONPATH'] = str(CODE_ROOT / 'src') + os.pathsep + env.get('PYTHONPATH', '')
    env.update(PYTHONUNBUFFERED='1', PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    for name in ('cancel.json', 'state.json', 'exit.json', 'error.json', 'termination.json', 'overview.json', 'overview.sha256.json'):
        try:
            (directory / name).unlink()
        except OSError:
            pass
    v4._write_json(directory / 'request.json', request)
    v4._write_json(directory / 'progress.json', {'stage': 'queued', 'updated': time.time()})
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')
    with (directory / f'stdout-{stamp}.log').open('wb') as out, (directory / f'stderr-{stamp}.log').open('wb') as err:
        proc = subprocess.Popen([sys.executable, '-u', '-m', 'rladpath.api.grounded_v4_overview_worker', str(directory / 'request.json')],
                                cwd=CODE_ROOT, env=env, stdout=out, stderr=err, creationflags=flags)
    tree = JobTree(proc.pid)
    with _LOCK:
        _ACTIVE[directory.name] = (proc, tree)

    def watch():
        began, peak, reason = time.monotonic(), 0, None
        try:
            while proc.poll() is None:
                sample = tree.sample()
                peak = max(peak, sample['peak_sum_bytes'])
                if peak >= OVERVIEW_MEMORY_LIMIT_BYTES:
                    reason = 'memory_guard'
                elif time.monotonic() - began >= OVERVIEW_TIMEOUT_SECONDS:
                    reason = 'timeout'
                if reason:
                    v4._write_json(directory / 'termination.json', {'source': reason, 'peakTreeBytes': peak,
                                                                    'elapsedSeconds': time.monotonic() - began})
                    tree.stop(STOP_GRACE_SECONDS)
                    break
                time.sleep(POLL_SECONDS)
            try:
                code = proc.wait(timeout=STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                proc.kill()
                code = proc.wait(timeout=STOP_GRACE_SECONDS)
            tree.stop(STOP_GRACE_SECONDS)
            v4._write_json(directory / 'exit.json', {'exitCode': code, 'terminationSource': reason or ('completed' if code == 0 else 'worker_failed'),
                                                     'peakTreeBytes': peak, 'elapsedSeconds': time.monotonic() - began})
        finally:
            with _LOCK:
                _ACTIVE.pop(directory.name, None)
    threading.Thread(target=watch, name='v4-overview-monitor', daemon=True).start()


def _live_aggregate(directory, dataset_id):
    scope = _read(directory / 'scope.json')
    if scope is None:
        return None, None
    store = _pair_store(dataset_id)
    from .grounded_v4_overview_worker import stored_records
    return scope, ov.aggregate(scope, stored_records(scope, store, dataset_id))


def _state(directory):
    """queued / running / completed / partial / cancelled / failed, from the files and the live process."""
    request = _read(directory / 'request.json') or {}
    final = _final(directory)
    progress = _read(directory / 'progress.json') or {}
    if _alive(directory.name):
        state = ov.QUEUED if progress.get('stage') in ('queued', 'parsing') else ov.RUNNING
        scope, agg = _live_aggregate(directory, request.get('dataset_id', ''))
        return {'state': state, 'progress': progress, 'aggregate': agg, 'scope': _scope_view(scope), 'final': False}
    if final is not None:
        return {'state': final['state'], 'progress': progress, 'aggregate': final['aggregate'], 'scope': final['scope'],
                'run': final['run'], 'final': True, 'topologyWarnings': final.get('topologyWarnings')}
    # worker not alive and no final result: killed, crashed or interrupted by an API restart
    scope, agg = _live_aggregate(directory, request.get('dataset_id', ''))
    ended = _read(directory / 'exit.json') or {}
    termination = _read(directory / 'termination.json') or {}
    error = _read(directory / 'error.json')
    concluded = agg is not None and agg['coverage']['concludedPairs'] > 0
    reason = termination.get('source') or ended.get('terminationSource') or ('worker_exception' if error else 'interrupted')
    return {'state': ov.PARTIAL if concluded else ov.FAILED, 'progress': progress, 'aggregate': agg, 'scope': _scope_view(scope),
            'final': False, 'stopReason': reason, 'error': error and {'code': error.get('code'), 'errorType': error.get('error_type')}}


def _scope_view(scope):
    return None if scope is None else {k: v for k, v in scope.items() if k != 'pairs'}


def _payload(directory):
    request = _read(directory / 'request.json') or {}
    return {'overviewId': directory.name, 'overviewContract': ov.OVERVIEW_CONTRACT, 'datasetSha256': request.get('dataset_id'),
            'userScope': request.get('user_scope'), 'pairBudget': request.get('pair_budget'), 'runBudget': request.get('run_budget'),
            'startedAt': request.get('started'), 'sourceZipName': request.get('source_zip_name'),
            'usesQTableOrOutcomes': False, 'trainingStarted': False, **_state(directory)}


def _start(directory, dataset_id, request):
    with _LOCK:
        if _alive(directory.name):
            return False
        busy = [k for k in _ACTIVE if _alive(k)]
        if busy:
            raise HTTPException(429, {'code': 'busy', 'runningOverviewId': busy[0]})
        _spawn(directory, request)
    return True


@router.post('/api/analysis/grounded-v4/datasets/{dataset_id}/overview', status_code=202)
def start_overview(dataset_id: str, req: OverviewRequest | None = None):
    req = req or OverviewRequest()
    data = v4._read_dataset(dataset_id)
    try:
        facts, _ = v4._facts(data['loaded'])
        user_scope = ov.normalize_scope({'entryIds': req.entryIds, 'targetIds': req.targetIds, 'entryTypes': req.entryTypes})
        scope = ov.build_scope(facts, dataset_sha256=dataset_id, user_scope=user_scope)
    except ValueError as error:
        raise HTTPException(422, {'code': 'invalid_scope_or_dataset', 'message': str(error)[:200]}) from error
    except (KeyError, TypeError) as error:
        raise HTTPException(422, {'code': 'dataset_unreadable', 'message': str(error)[:200]}) from error
    pair_budget = {**st.DEFAULT_BUDGET, 'maxSeconds': req.pairMaxSeconds, 'searchStateLimit': req.pairSearchStateLimit}
    run_budget = {'maxPairs': req.maxPairs, 'maxSeconds': req.runMaxSeconds}
    full_key = ov.overview_key(dataset_sha256=dataset_id, scope=scope, budget=pair_budget, run_budget=run_budget)
    key = full_key[:32]
    directory = _root() / 'overviews' / _dataset_folder(dataset_id) / key
    v4._no_links(directory)
    directory.mkdir(parents=True, exist_ok=True)
    final = _final(directory)
    if final is not None or _alive(key):          # finished (any state) or running: attach, never a second worker
        return {**_payload(directory), 'attached': True}
    previous = _read(directory / 'request.json')
    if previous and previous.get('overview_key') != full_key:
        raise HTTPException(409, {'code': 'overview_id_collision'})
    request = {'overview_id': key, 'overview_key': full_key, 'dataset_id': dataset_id, 'dataset_path': str(v4._dataset_path(dataset_id)),
               'pair_store': str(_pair_store(dataset_id).root), 'user_scope': user_scope,
               'pair_budget': pair_budget, 'run_budget': run_budget, 'source_zip_name': data.get('sourceZipName'),
               'started': datetime.now(timezone.utc).isoformat()}
    _start(directory, dataset_id, request)
    return {**_payload(directory), 'attached': False}


@router.get('/api/analysis/grounded-v4/datasets/{dataset_id}/overviews')
def list_overviews(dataset_id: str):
    v4._dataset_path(dataset_id)
    root = _root() / 'overviews' / _dataset_folder(dataset_id)
    rows = []
    if root.is_dir():
        for directory in root.iterdir():
            if directory.is_dir() and v4._JOB.fullmatch(directory.name) and (_read(directory / 'request.json') or {}).get('dataset_id') == dataset_id:
                request = _read(directory / 'request.json') or {}
                final = _final(directory)
                rows.append({'overviewId': directory.name, 'startedAt': request.get('started'), 'userScope': request.get('user_scope'),
                             'state': final['state'] if final else (ov.RUNNING if _alive(directory.name) else None)})
    rows.sort(key=lambda r: r.get('startedAt') or '', reverse=True)
    return {'datasetSha256': dataset_id, 'overviews': rows}


@router.get('/api/analysis/grounded-v4/overview/{overview_id}')
def get_overview(overview_id: str):
    return _payload(_overview_dir(overview_id))


@router.post('/api/analysis/grounded-v4/overview/{overview_id}/cancel')
def cancel_overview(overview_id: str):
    directory = _overview_dir(overview_id)
    if not _alive(overview_id):
        return {**_payload(directory), 'cancelRequested': False}
    v4._write_json(directory / 'cancel.json', {'requestedAt': datetime.now(timezone.utc).isoformat()})
    return {**_payload(directory), 'cancelRequested': True}


@router.post('/api/analysis/grounded-v4/overview/{overview_id}/resume', status_code=202)
def resume_overview(overview_id: str):
    directory = _overview_dir(overview_id)
    if _alive(overview_id):
        return {**_payload(directory), 'attached': True}
    final = _final(directory)
    if final is not None and final['state'] == ov.COMPLETED:
        return {**_payload(directory), 'attached': True}
    request = _read(directory / 'request.json')
    if not request:
        raise HTTPException(409, {'code': 'overview_request_missing'})
    request['dataset_path'] = str(v4._dataset_path(request['dataset_id']))
    request['resumed'] = datetime.now(timezone.utc).isoformat()
    _start(directory, request['dataset_id'], request)
    return {**_payload(directory), 'attached': False}


@router.get('/api/analysis/grounded-v4/overview/{overview_id}/pair')
def overview_pair(overview_id: str, entry: str, target: str):
    directory = _overview_dir(overview_id)
    request = _read(directory / 'request.json') or {}
    scope = _read(directory / 'scope.json') or {}
    if not any(p['entry'] == entry and p['target'] == target for p in scope.get('pairs', [])):
        raise HTTPException(404, {'code': 'pair_not_in_scope'})
    store = _pair_store(request['dataset_id'])
    record = store.get(ov.pair_key(request['dataset_id'], entry, target, scope.get('profile', 'FULL_PROFILE')))
    if record is None:
        return {'entry': entry, 'target': target, 'status': 'PENDING', 'overviewId': overview_id}
    return {**record, 'overviewId': overview_id}


def stop_overviews_on_shutdown():
    with _LOCK:
        active = list(_ACTIVE.items())
    for overview_id, (proc, tree) in active:
        try:
            tree.stop(STOP_GRACE_SECONDS)
        except Exception:
            proc.kill()
