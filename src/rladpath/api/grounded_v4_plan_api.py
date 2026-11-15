"""Automatic deep-analysis plan and its queue (contracts goal-a-v4-structural-planner-v2, goal-a-v4-plan-run-v1).

GET  /api/analysis/grounded-v4/overview/{id}/representative-plan            plan of the overview (computed once per fingerprint)
POST /api/analysis/grounded-v4/overview/{id}/representative-plan/recompute  recompute it (same inputs -> same plan)
GET  /api/analysis/grounded-v4/overview/{id}/chokes/{choke_id}/affected-pairs  pairs blocked by one verified choke
POST /api/analysis/grounded-v4/overview/{id}/deep-analysis-plan/start      snapshot the plan and run it as a queue
GET  /api/analysis/grounded-v4/overview/{id}/deep-analysis-plan/status     queue state, one row per representative
POST /api/analysis/grounded-v4/overview/{id}/deep-analysis-plan/cancel     do not start the remaining representatives
POST /api/analysis/grounded-v4/overview/{id}/deep-analysis-plan/resume     continue the representatives not run
GET  /api/analysis/grounded-v4/plan-runs/by-analysis/{analysis_id}         plan provenance of one deep-analysis job

Each representative is trained by the existing job API (`grounded_v4_api.start_job`: same preflight, resource gate, cache
identity, worker and result record), one pair at a time, in plan order. Nothing here changes the MDP, reward, H, C5/T2,
the verifiers, the resource gate or the cache key; the plan never reads a Q table, return, P(goal), DP value or name.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import threading
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import grounded_v4_api as v4
from . import grounded_v4_overview as ov
from . import grounded_v4_overview_api as ova
from . import grounded_v4_representative_planner as rp

router = APIRouter()
RUN_CONTRACT = 'goal-a-v4-plan-run-v1'
GROUP_REPRESENTATIVE = 'CHOKE_GROUP_REPRESENTATIVE'
ROLE_LABELS = {**rp.ROLE_LABEL, GROUP_REPRESENTATIVE: 'Choke group representative (outside the plan limit)'}
POLL_SECONDS = 1.0
FEATURE_PAIR_LIMIT = 2000
_LOCK = threading.RLock()
_THREADS = {}                     # run id -> Thread
_STOP = threading.Event()         # API shutdown: queue threads exit without recording a cancel
TERMINAL = ('completed', 'failed', 'refused', 'cancelled')


# ---------------------------------------------------------------- plan

def _read(path):
    return ova._read(path)


def _overview_inputs(overview_id, *, allow_running=False):
    directory = ova._overview_dir(overview_id)
    if ova._alive(overview_id) and not allow_running:
        raise HTTPException(409, {'code': 'overview_running', 'message': 'the plan is computed when the overview run has stopped'})
    request = _read(directory / 'request.json') or {}
    scope = _read(directory / 'scope.json')
    if scope is None or not request.get('dataset_id'):
        raise HTTPException(409, {'code': 'overview_not_started'})
    from .grounded_v4_overview_worker import stored_records
    records = stored_records(scope, ova._pair_store(request['dataset_id']), request['dataset_id'])
    return directory, request, scope, records, ov.aggregate(scope, records)


def _dataset_facts(dataset_id):
    data = v4._read_dataset(dataset_id)
    facts, _ = v4._facts(data['loaded'])
    return facts


def _features(dataset_id, facts, scope, records):
    """Topology profiles of the verified pairs, cached per pair key (they never depend on outcomes)."""
    from .grounded_v4_task_profile import PROFILE_CONTRACT, task_profile
    root = ova._pair_store(dataset_id).root / 'features'
    out, computed = {}, 0
    for p in scope['pairs']:
        r = records.get((p['entry'], p['target']))
        if rp.categorize(r) not in (rp.WITH_CHOKE, rp.NO_CHOKE):
            continue
        key = ov.pair_key(dataset_id, p['entry'], p['target'], scope['profile'])
        path = root / f'{key[:40]}.json'
        cached = _read(path)
        if cached and cached.get('pairKey') == key and cached.get('profileContract') == PROFILE_CONTRACT:
            out[(p['entry'], p['target'])] = cached['profile']
            continue
        if computed >= FEATURE_PAIR_LIMIT:
            continue                                  # counted as unavailable features (reported per representative)
        value = task_profile(facts, p['entry'], p['target'])
        computed += 1
        v4._write_json(path, {'pairKey': key, 'profileContract': PROFILE_CONTRACT, 'profile': value})
        out[(p['entry'], p['target'])] = value
    return out


def compute_plan(overview_id, *, force=False):
    directory, request, scope, records, aggregate = _overview_inputs(overview_id)
    dataset_id = request['dataset_id']
    path = directory / 'plans' / f'v{rp.PLAN_VERSION}_{rp.digest(aggregate)[:32]}.json'   # older plan versions keep their own files
    cached = _read(path)
    if cached and not force and cached.get('planContract') == rp.PLANNER_CONTRACT and cached.get('overviewFingerprint') == rp.digest(aggregate):
        return cached
    facts = _dataset_facts(dataset_id)
    plan = rp.build_plan(dataset_sha256=dataset_id, overview_id=overview_id, scope=scope, records=records, aggregate=aggregate,
                         features=_features(dataset_id, facts, scope, records),
                         gate=lambda e, t: v4._resource_gate(dataset_id, facts, e, t),
                         created_at=datetime.now(timezone.utc).isoformat())
    overview_state = ova._state(directory)
    plan['overviewState'] = overview_state.get('state')
    v4._write_json(path, plan)
    return plan


@router.get('/api/analysis/grounded-v4/overview/{overview_id}/representative-plan')
def representative_plan(overview_id: str):
    return compute_plan(overview_id)


@router.post('/api/analysis/grounded-v4/overview/{overview_id}/representative-plan/recompute')
def recompute_plan(overview_id: str):
    return compute_plan(overview_id, force=True)


@router.get('/api/analysis/grounded-v4/overview/{overview_id}/chokes/{choke_id}/affected-pairs')
def affected_pairs(overview_id: str, choke_id: str):
    if not v4._SHA.fullmatch(choke_id or ''):
        raise HTTPException(404, {'code': 'choke_not_found'})
    _, _, _, _, aggregate = _overview_inputs(overview_id, allow_running=True)
    choke = next((c for c in aggregate['chokes'] if c['semanticIdentity'] == choke_id), None)
    if choke is None:
        raise HTTPException(404, {'code': 'choke_not_found'})
    escalation = aggregate['counts']['reachableWithinH']
    return {'overviewId': overview_id, 'choke': {k: v for k, v in choke.items() if k != 'pairs'}, 'pairs': choke['pairs'],
            'pairCount': choke['pairCount'], 'escalationRequiredPairs': escalation,
            'fraction': round(choke['pairCount'] / escalation, 4) if escalation else None,
            'coverage': aggregate['coverage'], 'scopeClaim': choke['scopeClaim'], 'scopeText': choke['scopeText']}


# ---------------------------------------------------------------- plan runs (queue)

class PlanStartRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    planId: str = Field(min_length=32, max_length=32)
    entry: str | None = Field(default=None, max_length=256)        # optional: run one representative only
    target: str | None = Field(default=None, max_length=256)


def _runs_root(directory):
    return directory / 'plan_runs'


def _index_root():
    return v4._store_root() / 'plan_runs_index'


def _pair_index_path(dataset_id, entry, target):
    return _index_root() / 'pairs' / (hashlib.sha256(f'{dataset_id}|{entry}|{target}'.encode('utf8')).hexdigest()[:40] + '.json')


def _run_dir(directory, run_id):
    if not v4._JOB.fullmatch(run_id or ''):
        raise HTTPException(404, {'code': 'plan_run_not_found'})
    path = _runs_root(directory) / run_id
    if not (path / 'state.json').is_file():
        raise HTTPException(404, {'code': 'plan_run_not_found'})
    return path


def _latest_run(directory):
    root = _runs_root(directory)
    rows = []
    if root.is_dir():
        for p in root.iterdir():
            s = _read(p / 'state.json')
            if s:
                rows.append((s.get('createdAt') or '', p))
    return max(rows)[1] if rows else None


def _alive(run_id):
    with _LOCK:
        t = _THREADS.get(run_id)
    return t is not None and t.is_alive()


def _active_run():
    with _LOCK:
        return next((k for k, t in _THREADS.items() if t.is_alive()), None)


def expected_job_identity(dataset_id, entry, target):
    """What a deep-analysis job of this pair must carry to be reused under the CURRENT runtime: computed exactly as
    `grounded_v4_api.start_job` computes it (same helpers; the cache key itself is not changed)."""
    import hashlib as _h
    from rladpath.env.goal_a_v4.analysis import model_source_digest
    from rladpath.env.goal_a_v4.model import MODEL_VERSION
    config_sha = _h.sha256((v4.CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_bytes()).hexdigest()
    source_sha = v4._source_digest()
    return {'dataset_id': dataset_id, 'entry': entry, 'target': target, 'config_sha256': config_sha, 'source_sha256': source_sha,
            'cache_key': v4.make_cache_identity(dataset_sha256=dataset_id, entry=entry, target=target, config_sha256=config_sha,
                                                source_sha256=source_sha),
            'q_policy_contract': v4.Q_POLICY_CONTRACT, 'method_set_contract': v4.METHOD_SET_CONTRACT, 'horizon': v4.DEMO_HORIZON,
            'reward_contract': v4.qp.REWARD_CONTRACT, 'q_training': v4.qp.training_contract(v4.Q_POLICY_CONTRACT),
            'model_version': MODEL_VERSION, 'model_sha256': model_source_digest(), 'profile': 'FULL_PROFILE'}


REQUEST_FIELDS = ('dataset_id', 'entry', 'target', 'config_sha256', 'source_sha256', 'cache_key', 'q_policy_contract',
                  'method_set_contract', 'horizon', 'reward_contract', 'q_training')
RESULT_FIELDS = (('dataset_sha256', 'dataset_id'), ('cache_key', 'cache_key'), ('model_version', 'model_version'),
                 ('model_sha256', 'model_sha256'), ('profile', 'profile'), ('horizon', 'horizon'),
                 ('q_policy_contract', 'q_policy_contract'), ('method_set_contract', 'method_set_contract'),
                 ('reward_contract', 'reward_contract'))


def job_reuse_check(analysis_id, expected):
    """(reusable, reason, status). A job is reused only if its stored request (and, when completed, its verified result)
    matches every field of `expected`, and it is completed or really running. A mismatch or a missing field never touches
    the job: it stays readable history and is simply not reused for this plan."""
    try:
        directory = v4._job_dir(analysis_id)
        s = v4.status(analysis_id)
    except HTTPException:
        return False, 'job_unreadable', None
    request = v4._request_record(directory)
    for field in REQUEST_FIELDS:
        if field not in request:
            return False, f'missing_provenance:{field}', s
        if request[field] != expected[field]:
            return False, f'mismatch:{field}', s
    if s.get('status') == 'completed':
        result = v4._verified_result(directory)          # digest-checked result marker
        if result is None:
            return False, 'result_marker_invalid', s
        for stored, key in RESULT_FIELDS:
            if result.get(stored) != expected[key]:
                return False, f'result_mismatch:{stored}', s
        return True, 'identity_matches', s
    if s.get('status') in ('running', 'queued'):
        return True, 'identity_matches_running', s
    return False, f"status:{s.get('status')}", s


def _existing_job(dataset_id, entry, target):
    expected = expected_job_identity(dataset_id, entry, target)
    rejected = []
    for analysis_id in reversed((_read(_pair_index_path(dataset_id, entry, target)) or {}).get('analysisIds', [])):
        ok, reason, s = job_reuse_check(analysis_id, expected)
        if ok:
            return analysis_id, s, rejected
        rejected.append({'analysisId': analysis_id, 'reason': reason})
    return None, None, rejected


def _remember(dataset_id, item, run):
    path = _pair_index_path(dataset_id, item['entry'], item['target'])
    value = _read(path) or {'analysisIds': []}
    if item['analysisId'] not in value['analysisIds']:
        value['analysisIds'].append(item['analysisId'])
    v4._write_json(path, value)
    prov = _index_root() / 'analyses' / f"{item['analysisId']}.json"
    runs = (_read(prov) or {}).get('runs', [])
    runs.append({'runId': run['runId'], 'overviewId': run['overviewId'], 'planId': run['planId'], 'role': item['role'],
                 'roleLabel': item['roleLabel'], 'selectionMode': 'auto', 'planStatus': run['planStatus'],
                 'coverageAtPlan': run['coverageAtPlan'], 'reused': bool(item.get('reused')), 'recordedAt': _now()})
    v4._write_json(prov, {'analysisId': item['analysisId'], 'runs': runs})


def _now():
    return datetime.now(timezone.utc).isoformat()


def _save(run_dir, state):
    state['updatedAt'] = _now()
    v4._write_json(run_dir / 'state.json', state)


def _start_item(run, item):
    req = v4.StartRequest(datasetId=run['datasetSha256'], entry=item['entry'], target=item['target'], selectionMode='auto',
                          selectionProfile=item['role'][:32], selectorVersion=rp.PLANNER_CONTRACT)
    return v4.start_job(req)


def _step(run_dir, run, item):
    """Advance one item by one step. Returns True when the caller should wait before the next step."""
    if item['status'] in ('pending', 'waiting_for_worker'):
        analysis_id, existing, not_reused = _existing_job(run['datasetSha256'], item['entry'], item['target'])
        if not_reused:
            item['notReused'] = not_reused[:5]          # earlier jobs kept as history; not reused for this plan
        if analysis_id:
            item.update(analysisId=analysis_id, reused=True, cache='existing_job',
                        status='completed' if existing['status'] == 'completed' else 'running')
            _remember(run['datasetSha256'], item, run)
            return False
        try:
            response = _start_item(run, item)
        except HTTPException as error:
            if error.status_code == 429:
                item['status'] = 'waiting_for_worker'
                return True
            item.update(status='refused' if error.status_code == 409 else 'failed',
                        error={'httpStatus': error.status_code, 'detail': error.detail})
            return False
        except Exception as error:                    # isolate: one representative never stops the others
            item.update(status='failed', error={'code': 'start_exception', 'errorType': type(error).__name__, 'message': str(error)[:200]})
            return False
        item.update(analysisId=response['analysisId'], cache=response.get('cache'), reused=False, startedAt=_now(),
                    status='completed' if response.get('status') == 'completed' else 'running')
        _remember(run['datasetSha256'], item, run)
        return False
    if item['status'] == 'running':
        try:
            s = v4.status(item['analysisId'])
        except HTTPException as error:
            item.update(status='failed', error={'code': 'job_unreadable', 'detail': error.detail})
            return False
        if s['status'] == 'completed':
            item.update(status='completed', finishedAt=_now())
        elif s['status'] == 'failed':
            item.update(status='failed', error=s.get('error'), finishedAt=_now())
        elif s['status'] == 'interrupted':
            item.update(status='failed', error={'code': 'job_interrupted'}, finishedAt=_now())
        else:
            return True
        return False
    return False


def _finish(state, cancelled):
    statuses = [i['status'] for i in state['items']]
    if cancelled:
        state['state'] = 'cancelled'
    elif all(s == 'completed' for s in statuses):
        state['state'] = 'completed'
    else:
        state['state'] = 'completed_with_errors'
    state['finishedAt'] = _now()


def _queue(run_dir):
    run = _read(run_dir / 'state.json')
    while not _STOP.is_set():
        cancel = (run_dir / 'cancel.json').is_file()
        work = [i for i in run['items'] if i['status'] in ('pending', 'waiting_for_worker', 'running')]
        if cancel:
            for i in run['items']:
                if i['status'] in ('pending', 'waiting_for_worker'):
                    i.update(status='cancelled', error={'code': 'cancelled_before_start'})
            running = [i for i in run['items'] if i['status'] == 'running']
            for i in running:
                i['note'] = 'already running when the queue was cancelled: the job itself is not stopped'
            _finish(run, cancelled=True)
            _save(run_dir, run)
            return
        if not work:
            _finish(run, cancelled=False)
            _save(run_dir, run)
            return
        item = work[0]                                    # strict plan order: one representative at a time
        wait = _step(run_dir, run, item)
        _save(run_dir, run)
        if wait:
            _STOP.wait(POLL_SECONDS)


def _launch(run_dir, run_id):
    _STOP.clear()
    thread = threading.Thread(target=_queue, args=(run_dir,), name='v4-plan-queue', daemon=True)
    with _LOCK:
        _THREADS[run_id] = thread
    thread.start()


def _overview_fingerprint_now(overview_id):
    try:
        *_, aggregate = _overview_inputs(overview_id, allow_running=True)
        return rp.digest(aggregate)
    except HTTPException:
        return None


def _status_view(directory, run_dir):
    state = _read(run_dir / 'state.json')
    plan = _read(run_dir / 'plan.json') or {}
    alive = _alive(state['runId'])
    if alive:
        current = 'running'
    elif state.get('state') in ('completed', 'completed_with_errors', 'cancelled'):
        current = state['state']
    else:
        current = 'interrupted'
    items = []
    for i in state['items']:
        row = dict(i)
        if i['status'] == 'running' and i.get('analysisId'):
            try:
                live = v4.status(i['analysisId'])
                row['jobStatus'] = live.get('status')
                row['progress'] = live.get('progress')
            except HTTPException:
                row['jobStatus'] = 'unreadable'
        items.append(row)
    now = _overview_fingerprint_now(directory.name)
    changed = now is not None and now != plan.get('overviewFingerprint')
    return {'runContract': RUN_CONTRACT, 'runId': state['runId'], 'overviewId': state['overviewId'], 'planId': state['planId'],
            'state': current, 'items': items, 'planStatus': state['planStatus'], 'coverageAtPlan': state['coverageAtPlan'],
            'createdAt': state.get('createdAt'), 'finishedAt': state.get('finishedAt'),
            'overviewChangedSinceSnapshot': changed,
            'snapshotNote': ('The overview changed after this plan was snapshot; this queue keeps using its snapshot. '
                             'Recompute the plan and start a new run to use the new overview.') if changed else None,
            'scopeNote': rp.PAIR_SCOPE_NOTE}


@router.post('/api/analysis/grounded-v4/overview/{overview_id}/deep-analysis-plan/start', status_code=202)
def start_plan(overview_id: str, req: PlanStartRequest):
    plan = compute_plan(overview_id)
    if req.planId != plan['planId']:
        raise HTTPException(409, {'code': 'plan_changed', 'currentPlanId': plan['planId']})
    directory = ova._overview_dir(overview_id)
    reps = plan['representatives']
    if (req.entry is None) != (req.target is None):
        raise HTTPException(422, {'code': 'entry_and_target_required'})
    if req.entry is not None:
        rep = next((r for r in reps if r['entry'] == req.entry and r['target'] == req.target), None)
        if rep is None:
            group = next((g for g in plan['groupRepresentatives'].values() if g['entry'] == req.entry and g['target'] == req.target), None)
            if group is None:
                raise HTTPException(422, {'code': 'not_a_representative'})
            rep = {'role': GROUP_REPRESENTATIVE, 'entry': req.entry, 'target': req.target, 'entryName': group['entryName'],
                   'targetName': group['targetName']}
        reps = [rep]
    if not reps:
        raise HTTPException(409, {'code': 'no_representative', 'explanation': plan['explanation']})
    items = [{'order': k, 'role': r['role'], 'roleLabel': ROLE_LABELS[r['role']], 'entry': r['entry'], 'entryName': r.get('entryName'),
              'target': r['target'], 'targetName': r.get('targetName'), 'status': 'pending', 'analysisId': None}
             for k, r in enumerate(reps, 1)]
    with _LOCK:
        active = _active_run()
        if active is not None:
            for p in _runs_root(directory).glob(active):
                s = _read(p / 'state.json') or {}
                if s.get('planId') == plan['planId'] and [(i['entry'], i['target']) for i in s.get('items', [])] == \
                        [(i['entry'], i['target']) for i in items]:
                    return {**_status_view(directory, p), 'attached': True}
            raise HTTPException(429, {'code': 'busy', 'runningPlanRunId': active})
        run_id = uuid.uuid4().hex
        run_dir = _runs_root(directory) / run_id
        v4._no_links(run_dir)
        run_dir.mkdir(parents=True, exist_ok=False)
        v4._write_json(run_dir / 'plan.json', plan)            # immutable snapshot used by this queue
        state = {'runContract': RUN_CONTRACT, 'runId': run_id, 'overviewId': overview_id, 'datasetSha256': plan['datasetSha256'],
                 'planId': plan['planId'], 'planStatus': plan['status'],
                 'coverageAtPlan': {'complete': plan['coverageComplete'], 'concludedPairs': plan['counts']['concludedPairs'],
                                    'pairsInScope': plan['counts']['pairsInScope']},
                 'items': items, 'state': 'running', 'createdAt': _now()}
        _save(run_dir, state)
        _launch(run_dir, run_id)
    return {**_status_view(directory, run_dir), 'attached': False}


@router.get('/api/analysis/grounded-v4/overview/{overview_id}/deep-analysis-plan/status')
def plan_status(overview_id: str, runId: str | None = None):
    directory = ova._overview_dir(overview_id)
    run_dir = _run_dir(directory, runId) if runId else _latest_run(directory)
    if run_dir is None:
        return {'runContract': RUN_CONTRACT, 'overviewId': overview_id, 'state': 'none', 'items': []}
    return _status_view(directory, run_dir)


@router.post('/api/analysis/grounded-v4/overview/{overview_id}/deep-analysis-plan/cancel')
def cancel_plan(overview_id: str, runId: str | None = None):
    directory = ova._overview_dir(overview_id)
    run_dir = _run_dir(directory, runId) if runId else _latest_run(directory)
    if run_dir is None:
        raise HTTPException(404, {'code': 'plan_run_not_found'})
    state = _read(run_dir / 'state.json')
    if not _alive(state['runId']):
        if state.get('state') not in ('completed', 'completed_with_errors', 'cancelled'):   # interrupted: record the cancel
            for i in state['items']:
                if i['status'] in ('pending', 'waiting_for_worker'):
                    i.update(status='cancelled', error={'code': 'cancelled_before_start'})
            _finish(state, cancelled=True)
            _save(run_dir, state)
        return {**_status_view(directory, run_dir), 'cancelRequested': False}
    v4._write_json(run_dir / 'cancel.json', {'requestedAt': _now()})
    return {**_status_view(directory, run_dir), 'cancelRequested': True}


@router.post('/api/analysis/grounded-v4/overview/{overview_id}/deep-analysis-plan/resume', status_code=202)
def resume_plan(overview_id: str, runId: str | None = None):
    directory = ova._overview_dir(overview_id)
    run_dir = _run_dir(directory, runId) if runId else _latest_run(directory)
    if run_dir is None:
        raise HTTPException(404, {'code': 'plan_run_not_found'})
    with _LOCK:
        state = _read(run_dir / 'state.json')
        if _alive(state['runId']):
            return {**_status_view(directory, run_dir), 'attached': True}
        active = _active_run()
        if active is not None:
            raise HTTPException(429, {'code': 'busy', 'runningPlanRunId': active})
        for i in state['items']:            # completed / refused stay; a job already running is polled, never restarted
            if i['status'] in ('cancelled', 'failed'):
                i.update(status='pending', error=None, retryOf=i.get('analysisId'), analysisId=None)
        state.update(state='running', finishedAt=None, resumedAt=_now())
        try:
            (run_dir / 'cancel.json').unlink()
        except OSError:
            pass
        _save(run_dir, state)
        _launch(run_dir, state['runId'])
    return {**_status_view(directory, run_dir), 'attached': False}


@router.get('/api/analysis/grounded-v4/plan-runs/by-analysis/{analysis_id}')
def plan_provenance(analysis_id: str):
    if not v4._JOB.fullmatch(analysis_id or ''):
        raise HTTPException(404, {'code': 'analysis_not_found'})
    value = _read(_index_root() / 'analyses' / f'{analysis_id}.json')
    return {'analysisId': analysis_id, 'runs': (value or {}).get('runs', []), 'scopeNote': rp.PAIR_SCOPE_NOTE}


def stop_plan_queues_on_shutdown():
    _STOP.set()
