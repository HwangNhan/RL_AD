"""Local/private research API using registered inputs and persisted worker jobs."""
import asyncio
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from threading import BoundedSemaphore,Lock,Thread
from typing import Literal
import uuid
import tempfile
from time import perf_counter, sleep, time
from urllib.parse import unquote
import yaml
from fastapi import FastAPI,Header,HTTPException,Query,Request
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field,ConfigDict,model_validator
from rladpath.data.dataset_loader import load_dataset
from rladpath.data.collector_metadata import collector_metadata
from rladpath.data.manifest import read_manifest
from rladpath.data.quality import dataset_quality
from rladpath.api import dataset_quarantine
from rladpath.experiment_v2 import analysis_profiles, candidate_universe, resumable_search
from rladpath.experiment_v2 import retry_checkpoint, task_scope
from rladpath.experiment_v2 import task_recommendations as task_recommendations_module
from rladpath.api.process_identity import start_token as process_start_token
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.planning import plan
from rladpath.analysis import evaluate
from rladpath.agents.qlearning import QLearningAgent
from rladpath.readiness import risk_readiness
from rladpath.readiness import load_snapshot
from rladpath.api.intake import admit, DuplicateUpload, upload_record, graph_artifact
from rladpath.data.integrity import compute_sha256
from rladpath.experiment_v2.workflow_stages import (REGISTERED_FIRST_STAGE, REGISTERED_STAGE_FRACTION,
                                                    REGISTERED_WORKFLOW, STAGE_LABELS, UPLOAD_FIRST_STAGE,
                                                    UPLOAD_STAGE_FRACTION, UPLOAD_WORKFLOW)
from rladpath.data.snapshot_importer import ImportLimits, _no_links
from rladpath.data.snapshot_manifest import safe_basename
from rladpath.artifact_integrity import ArtifactIntegrityError, validate_current
from rladpath.analysis_history import (AnalysisHistoryError, persist_result_manifest,
                                       public_record, validate_result)
from rladpath.graph_cache import (GRAPH_SCHEMA_VERSION, PARSER_VERSION,
                                  load_or_build)
from rladpath.data.dataset_config import load_dataset_config
from rladpath.data import data_quality_report
from rladpath.data.loader import OPTIONAL_TYPES

from rladpath.paths import CODE_ROOT, data_root, stored_path
from rladpath.risk_profiles import canonical_action_security_type

ROOT=data_root()
CONFIG_DATASETS_DIR=ROOT/'configs/datasets'
JOBS_DIR=ROOT/'outputs/api_jobs'
UPLOADS_DIR=ROOT/'outputs/uploads'
# GD9.1: deleting a dataset MOVES it here (config, backing directory, derived outputs) with a tombstone and an append-only audit log.
DATASET_TRASH_DIR=ROOT/'outputs/dataset_trash'
UPLOAD_ANALYSIS_DIR=ROOT/'outputs/upload_analysis'
ANALYSIS_TASKS_DIR=ROOT/'outputs/analysis_tasks'
TASKS_DIR=ROOT/'outputs/analysis_tasks'
GRAPH_CACHE_DIR=ROOT/'outputs/graph_cache'
MAX_UPLOAD_BYTES=ImportLimits().max_archive_bytes
UPLOAD_SLOT=BoundedSemaphore(1)
# The staging -> snapshot rename lives in snapshot_importer.py / intake.py, which protected configs fingerprint,
# so the service can only retry the whole transactional admit() (it cleans up after itself and publishes to the
# registry last). Only Windows access/sharing/lock violations are retried. The attempt count and backoff are the
# bound: time spent inside the protected commit primitive must not silently consume the service retry allowance.
INTAKE_RETRY_WINERRORS=frozenset({5,32,33})
INTAKE_RETRY_BACKOFF=(0.1,0.2,0.4,0.8)
INTAKE_MAX_ATTEMPTS=len(INTAKE_RETRY_BACKOFF)+1
INTAKE_DIAGNOSTICS=ROOT/'outputs/upload_diagnostics/intake_attempts.jsonl'


class IntakeFilesystemError(Exception):
    """admit() failed on the filesystem (not on the ZIP): reported as 503, never as an invalid upload."""
    def __init__(self,error,attempts,retryable):
        super().__init__(str(error));self.error,self.attempts,self.retryable=error,attempts,retryable

    def detail(self):
        return {'code':'filesystem_error','message':str(self.error)[:600],'winerror':getattr(self.error,'winerror',None),
                'errno':getattr(self.error,'errno',None),'attempts':self.attempts,'retryable':self.retryable,
                'chain':[f'{type(e).__name__}: {str(e)[:300]}' for e in _error_chain(self.error)]}


def _error_chain(error):
    """The exception and what it was raised from or during, e.g. a rename error hidden behind a cleanup error."""
    chain,current=[],error
    while current is not None and len(chain)<5:
        chain.append(current);current=current.__cause__ or current.__context__
    return chain


def _intake_log(row):
    try:
        INTAKE_DIAGNOSTICS.parent.mkdir(parents=True,exist_ok=True)
        with INTAKE_DIAGNOSTICS.open('a',encoding='utf-8') as stream:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    except OSError:pass  # diagnostics must never turn a working upload into a failure


def _cleanup_incoming(incoming):
    """Remove this request's own `.incoming-*` folder. A failure here is recorded separately and NEVER replaces the
    request's result: a committed dataset stays a success, and a primary error stays the error that is reported."""
    if incoming is None:return
    try:
        checked=_no_links(incoming).resolve()
        if checked.parent!=UPLOADS_DIR.resolve() or not checked.name.startswith('.incoming-'):
            _intake_log({'at':datetime.now(timezone.utc).isoformat(),'operation':'cleanup_incoming','ok':False,
                         'paths':[str(incoming)],'error_type':'refused','message':'not an owned .incoming- folder'})
            return
        shutil.rmtree(checked)
    except OSError as exc:
        _intake_log({'at':datetime.now(timezone.utc).isoformat(),'operation':'cleanup_incoming','ok':False,
                     'paths':[str(incoming)],'error_type':type(exc).__name__,'errno':exc.errno,
                     'winerror':getattr(exc,'winerror',None),'message':str(exc)[:300],
                     'still_exists':Path(incoming).exists()})


async def _admit_with_retry(source,started):
    """Run the transactional admit(); retry only transient Windows access/sharing errors a finite number of times.

    Returns the dataset id. Raises DuplicateUpload / ValueError unchanged, IntakeFilesystemError for OSError.
    Every attempt is logged (operation, attempt, elapsed, errno/winerror, paths, chain, leftover staging); the ZIP
    content is never logged.
    """
    for attempt in range(1,INTAKE_MAX_ATTEMPTS+1):
        began=perf_counter()
        row={'at':datetime.now(timezone.utc).isoformat(),'operation':'intake.admit','attempt':attempt,
             'attempt_total':INTAKE_MAX_ATTEMPTS,
             'source_name':source.name,'ok':False,'errno':None,'winerror':None,'paths':[],'retryable':False,
             'leftover_staging':[]}
        try:
            identity=await run_in_threadpool(admit,source,root=ROOT,uploads=UPLOADS_DIR,
                                             registry=CONFIG_DATASETS_DIR,started=started)
            _intake_log({**row,'ok':True,'elapsed_seconds':round(perf_counter()-began,3),'dataset_id':identity})
            return identity
        except DuplicateUpload as exc:
            _intake_log({**row,'ok':True,'elapsed_seconds':round(perf_counter()-began,3),'duplicate_of':exc.dataset_id})
            raise
        except ValueError as exc:
            _intake_log({**row,'elapsed_seconds':round(perf_counter()-began,3),'error_type':type(exc).__name__,
                         'message':str(exc)[:300]})
            raise
        except OSError as exc:
            retryable=getattr(exc,'winerror',None) in INTAKE_RETRY_WINERRORS
            leftover=sorted(p.name for p in UPLOADS_DIR.glob('.staging-*')) if UPLOADS_DIR.is_dir() else []
            _intake_log({**row,'elapsed_seconds':round(perf_counter()-began,3),'error_type':type(exc).__name__,
                         'errno':exc.errno,'winerror':getattr(exc,'winerror',None),
                         'paths':[p for p in (exc.filename,exc.filename2) if p],'retryable':retryable,
                         'chain':[f'{type(e).__name__}: {str(e)[:300]}' for e in _error_chain(exc)],
                         'leftover_staging':leftover})
            if not retryable:raise IntakeFilesystemError(exc,attempt,False) from exc
            if attempt==INTAKE_MAX_ATTEMPTS:raise IntakeFilesystemError(exc,attempt,True) from exc
            wait=INTAKE_RETRY_BACKOFF[attempt-1]
            await asyncio.sleep(wait)
    raise AssertionError('unreachable')
EXECUTOR=ThreadPoolExecutor(max_workers=1,thread_name_prefix='rladpath-job')
SLOTS=BoundedSemaphore(2)
ACTIVE=set()
LOCK=Lock()
JOB_IO_LOCK=Lock()
@asynccontextmanager
async def _lifespan(_app):
    _recover_runs_on_startup()  # defined below; looked up when the app starts
    try:
        yield
    finally:
        from rladpath.api.grounded_v4_api import stop_workers_on_shutdown
        stop_workers_on_shutdown()
        from rladpath.api.grounded_v4_overview_api import stop_overviews_on_shutdown
        stop_overviews_on_shutdown()
        from rladpath.api.grounded_v4_plan_api import stop_plan_queues_on_shutdown
        stop_plan_queues_on_shutdown()


app=FastAPI(title='RL-ADPath local research API',version='0.2.0',lifespan=_lifespan)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],
                   allow_methods=['GET','POST','DELETE'],allow_headers=['Content-Type','X-Upload-Filename'])
from rladpath.api import rr_runs  # noqa: E402  read-only rr-pipeline-v1 runs
app.include_router(rr_runs.router)


@app.post('/api/datasets/upload',status_code=201)
async def upload_dataset(request:Request):
    started=perf_counter()
    if request.headers.get('content-type','').split(';')[0]!='application/zip':
        raise HTTPException(415,'Send ZIP bytes with Content-Type: application/zip')
    try:
        name=safe_basename(unquote(request.headers.get('x-upload-filename','upload.zip')))
        if not name.lower().endswith('.zip'):raise ValueError('Expected ZIP filename')
        length=request.headers.get('content-length')
        if length is not None and (int(length)<0 or int(length)>MAX_UPLOAD_BYTES):
            raise HTTPException(413,'Upload exceeds byte limit')
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    if not UPLOAD_SLOT.acquire(False):raise HTTPException(429,'Another upload is being processed')
    incoming=None
    try:
        _no_links(UPLOADS_DIR);UPLOADS_DIR.mkdir(parents=True,exist_ok=True)
        incoming=Path(tempfile.mkdtemp(prefix='.incoming-',dir=UPLOADS_DIR))
        source=incoming/name
        with source.open('xb') as stream:
            size=0
            async for chunk in request.stream():
                size+=len(chunk)
                if size>MAX_UPLOAD_BYTES:raise HTTPException(413,'Upload exceeds byte limit')
                stream.write(chunk)
        identity=await _admit_with_retry(source,started)
        clear_dataset_cache()
        return get_dataset_summary(identity)
    except DuplicateUpload as exc:
        raise HTTPException(409,{'message':'ZIP already registered; existing data preserved',
                                 'datasetId':exc.dataset_id,'policy':'no_overwrite'}) from exc
    except IntakeFilesystemError as exc:
        raise HTTPException(503,exc.detail()) from exc
    except OSError as exc:  # e.g. writing the incoming file: the server's disk, not the client's ZIP
        raise HTTPException(503,IntakeFilesystemError(exc,0,False).detail()) from exc
    except (ValueError,subprocess.SubprocessError) as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:
        try:_cleanup_incoming(incoming)
        finally:UPLOAD_SLOT.release()


def get_dataset_config(dataset_id):
    matches=[]
    for path in sorted(CONFIG_DATASETS_DIR.glob('*.yaml')):
        config=yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        if isinstance(config,dict) and config.get('dataset_id')==dataset_id:matches.append((config,path))
    if len(matches)>1:raise HTTPException(422,'Ambiguous registered dataset identity')
    if matches:return matches[0]
    raise HTTPException(404,'Registered dataset not found')


_SNAPSHOT_CACHE = {}
_GRAPH_CACHE_META = {}
_DATASET_SUMMARY_CACHE = {}
_DATASET_LIST_CACHE = None

def clear_dataset_cache(dataset_id: str | None = None):
    global _DATASET_LIST_CACHE
    _DATASET_LIST_CACHE = None
    if dataset_id:
        for key in [key for key in _SNAPSHOT_CACHE if key[0]==dataset_id]:_SNAPSHOT_CACHE.pop(key,None)
        _GRAPH_CACHE_META.pop(dataset_id, None)
        _DATASET_SUMMARY_CACHE.pop(dataset_id, None)
    else:
        _SNAPSHOT_CACHE.clear()
        _GRAPH_CACHE_META.clear()
        _DATASET_SUMMARY_CACHE.clear()

def model(dataset_id):
    _,path=get_dataset_config(dataset_id)
    cache_slot=(dataset_id,str(Path(path).resolve()),str(Path(ROOT).resolve()))
    if cache_slot in _SNAPSHOT_CACHE:
        return _SNAPSHOT_CACHE[cache_slot]
    try:
        config=load_dataset_config(path,ROOT)
        manifest=read_manifest(config['manifest'])
        dataset_dir=Path(config['dataset_dir']);manifest_path=Path(config['manifest'])
        def build():
            data=load_dataset(dataset_dir,manifest_path)
            return build_multigraph(data,action_model_version=config['action_model_version'])
        graph,cache_meta=load_or_build(dataset_id=dataset_id,dataset_dir=dataset_dir,
                                       manifest_path=manifest_path,
                                       action_model_version=config['action_model_version'],
                                       cache_dir=GRAPH_CACHE_DIR,builder=build,
                                       options={'profile':'api-graph-v1'})
        actions=build_action_candidates(graph)
        _GRAPH_CACHE_META[dataset_id]=cache_meta
        res = (config,path,manifest,graph,actions)
        _SNAPSHOT_CACHE[cache_slot] = res
        return res
    except (ValueError,OSError,yaml.YAMLError) as exc:raise HTTPException(422,str(exc)) from exc


def discover_scenarios(graph, actions, max_results=5):
    """Auto-discover realistic attack paths from standard accounts to High-Value Targets."""
    import networkx as nx
    G = nx.DiGraph()
    for u, v, d in graph.edges(data=True):
        if d.get('relation') == 'MemberOf':
            G.add_edge(u, v, kind='MemberOf')
    for a in actions.values():
        u = a.get('source')
        v = a.get('target')
        if u and v and a.get('type') != 'KERBEROAST':
            G.add_edge(u, v, kind=a.get('type', 'ACTION'))

    high_value_targets = []
    for n, d in graph.nodes(data=True):
        name = (d.get('name') or '').upper()
        ntype = d.get('type', '')
        if (n.endswith('-512') or n.endswith('-519') or n.endswith('-500') or 
            'DOMAIN ADMINS' in name or 'ENTERPRISE ADMINS' in name or 
            ('DC' in name and ntype == 'Computer') or 'MAINDC' in name):
            high_value_targets.append((n, d.get('name', n), ntype))

    discovered = []
    seen = set()
    for target_id, target_name, target_type in high_value_targets:
        if target_id not in G:
            continue
        try:
            ancestors = nx.ancestors(G, target_id)
            candidates = []
            for a in ancestors:
                adata = graph.nodes.get(a, {})
                aname = (adata.get('name') or '').upper()
                atype = adata.get('type', '')
                if atype in ('User', 'Computer') and 'ADMIN' not in aname and not a.endswith('-500') and not a.endswith('-512'):
                    candidates.append((a, adata.get('name', a), atype))
            for src_id, src_name, src_type in candidates:
                if (src_id, target_id) in seen:
                    continue
                try:
                    p = nx.shortest_path(G, src_id, target_id)
                    hops = len(p) - 1
                    if 1 <= hops <= 6:
                        env = AttackPathEnv(graph, actions, src_id, target_id, max_steps=max(10, hops + 5), goal_mode='OBJECT_CONTROL')
                        reach_check = plan(env, 'dijkstra', max_states=150, max_seconds=0.1)
                        if reach_check.get('status') != 'found':
                            continue
                        seen.add((src_id, target_id))
                        path_summary = " -> ".join([graph.nodes.get(x, {}).get('name', x) for x in p])
                        discovered.append({
                            'id': f"auto_{src_id[-6:]}_{target_id[-6:]}",
                            'title': f"{src_name} ({src_type}) -> {target_name} ({target_type})",
                            'sourceId': src_id,
                            'sourceName': src_name,
                            'sourceType': src_type,
                            'targetId': target_id,
                            'targetName': target_name,
                            'targetType': target_type,
                            'goalMode': 'OBJECT_CONTROL',
                            'goalSpec': {},
                            'hops': hops,
                            'pathSummary': path_summary,
                            'maxSteps': max(10, hops + 2),
                            'defaultParameters': {'seed': 42, 'episodes': 200, 'maxSteps': max(10, hops + 2)},
                            'path': None
                        })
                        if len(discovered) >= max_results:
                            break
                except nx.NetworkXNoPath:
                    pass
        except Exception:
            pass
        if len(discovered) >= max_results:
            break
    return discovered


def scenarios(dataset_id,graph=None,actions=None,scenario_id=None):
    if graph is None:_,_,_,graph,actions=model(dataset_id)
    config,_=get_dataset_config(dataset_id)
    result=[]
    for path in sorted((ROOT/'configs/scenarios').glob('*.yaml')):
        scenario=yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        if scenario.get('dataset_id')!=dataset_id:continue
        if scenario_id is not None and scenario.get('name')!=scenario_id:continue
        try:source,target=validate_scenario(scenario,dataset_id,graph,actions)
        except ValueError as exc:
            if scenario_id is not None:raise HTTPException(422,f'Invalid registered scenario: {exc}') from exc
            continue
        result.append({'id':scenario['name'],'sourceId':source,'targetId':target,
                       'sourceName':graph.nodes[source].get('name',source),'targetName':graph.nodes[target].get('name',target),
                       'goalMode':scenario.get('goal_mode','OBJECT_CONTROL'),
                       'goalSpec':resolve_and_validate_goal_spec(scenario,graph,source,target),
                       'defaultParameters':{'seed':config.get('ui_seed',42),'episodes':config.get('ui_episodes',500),
                                            'maxSteps':config.get('ui_max_steps',100)},
                       'path':path.relative_to(ROOT).as_posix()})
    if not result:
        result = discover_scenarios(graph, actions)
    return result


@app.get('/api/health')
def health_check():return {'version':'0.2.0','mode':'local_private_research','api_availability':True}


def risk_profiles(dataset_id):
    result=[]
    for path in sorted((ROOT/'configs/risk').glob('*.yaml')):
        config=yaml.safe_load(path.read_text(encoding='utf-8'))
        if dataset_id in config.get('allowed_dataset_ids',[]):result.append((path,config))
    return result


@app.get('/api/datasets/{dataset_id}/risk-readiness')
def get_risk_readiness(dataset_id:str):
    config,_,_,_,actions=model(dataset_id)
    return {'dataset_id':dataset_id,'data_maturity':config.get('collection_status','synthetic_fixture' if config['stage']=='ToyGraph' else 'provisional_lab_extract'),
            'profiles':[{**{k:v for k,v in risk_readiness(actions,dataset_id,risk).items() if k!='matrix'},'profile_id':risk.get('profile_id')} for _,risk in risk_profiles(dataset_id)],
            'unscored_matrix':risk_readiness(actions,dataset_id)['matrix']}


@app.get('/api/datasets')
def list_datasets():
    global _DATASET_LIST_CACHE
    if _DATASET_LIST_CACHE is not None:
        return _DATASET_LIST_CACHE
    result=[]
    for path in sorted(CONFIG_DATASETS_DIR.glob('*.yaml')):
        config=yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        if config.get('visibility') == 'internal':
            continue
        try:result.append(get_dataset_summary(config['dataset_id']))
        except HTTPException as exc:
            # Keep the registry contract stable even when preserved dataset bytes
            # are temporarily unavailable.  The UI can still classify the row and
            # must not mistake an unreadable upload for an A3 dataset.
            result.append({'id':config['dataset_id'],'maturityStage':config.get('stage'),
                           'actionModelVersion':config.get('action_model_version'),
                           'r3Supported':False,
                           'r3UnavailableReason':'Dataset bytes are unavailable; R3 parameter coverage cannot be verified.',
                           'validationStatus':'unavailable','role':config.get('role') or config.get('snapshot_role'),
                           'status':'unavailable','error':exc.detail,
                           **dataset_delete_capability(config),
                           **rl_training_readiness(config,0)})
    _DATASET_LIST_CACHE = result
    return result


def rl_training_readiness(config, action_count):
    if config.get('stage') == 'A3':
        return {
            'trainingAvailable': False,
            'trainingUnavailableReason': (
                'Huấn luyện RL trên A3 đang tạm dừng cho đến khi bản A3 hoàn thiện; '
                'hãy chọn dataset ADSynth.'
            ),
            'trainingPolicy': 'adsynth_primary_a3_paused_v1',
        }
    return {
        'trainingAvailable': action_count > 0,
        'trainingUnavailableReason': None if action_count > 0 else 'Dataset không có action candidate để huấn luyện RL.',
        'trainingPolicy': 'adsynth_primary_a3_paused_v1',
    }


def dataset_delete_capability(config):
    """Expose the exact protection policy enforced by DELETE /api/datasets/{dataset_id}."""
    protected = (config.get('visibility') == 'internal' or
                 (config.get('stage') == 'A3' and
                  config.get('snapshot_role') in ('baseline', 'acl_abuse', 'kerberoast', 'restored')) or
                 # Defence in depth: any real-lab A3 snapshot is protected even if its snapshot_role is missing
                 # or renamed, so the empirical datasets can never be deleted through this endpoint.
                 str(config.get('stage', '')).upper().startswith('A3') or
                 config.get('training_role') == 'empirical_validation' or
                 config.get('evidence_class') == 'real_lab')
    return {'canDelete': not protected,
            'deleteBlockReason': 'Dataset hệ thống được bảo vệ' if protected else None}


# Registered before `/api/datasets/{dataset_id}` so the literal path `deletions` is never read as a dataset id.
@app.get('/api/datasets/deletions')
def list_dataset_deletions():
    """Quarantined (recoverable) dataset deletions, newest transactions last. Read-only."""
    return {'deletions': dataset_quarantine.list_deletions(DATASET_TRASH_DIR), 'auditIntact': dataset_quarantine.audit_is_intact(DATASET_TRASH_DIR)}


@app.post('/api/datasets/deletions/{transaction_id}/restore', status_code=200)
def restore_deleted_dataset(transaction_id: str):
    """Explicitly put a quarantined dataset back. Refuses to overwrite, verifies hashes first, and cannot be repeated."""
    try:
        result = dataset_quarantine.restore(transaction_id, DATASET_TRASH_DIR)
    except dataset_quarantine.QuarantineError as error:
        raise HTTPException(error.status, {'code': error.code, 'message': str(error)}) from error
    clear_dataset_cache(result['dataset_id'])
    clear_dataset_cache()
    return result


@app.get('/api/datasets/{dataset_id}')
def get_dataset_summary(dataset_id:str):
    if dataset_id in _DATASET_SUMMARY_CACHE:
        return _DATASET_SUMMARY_CACHE[dataset_id].copy()
    config,_,manifest,graph,actions=model(dataset_id)
    imported=upload_record(config)
    collector=collector_metadata({p.name:p.read_bytes() for p in Path(config['dataset_dir']).glob('*.json') if p.name!='manifest.json'})
    r3_readiness=_r3_readiness(config,actions)
    summary={'collectorVersion':collector['version'],'collectorMetadata':collector,'schemaVersions':{r['file']:r['schema_version'] for r in collector['sources']},'id':dataset_id,'maturityStage':config['stage'],'nodeCount':len(graph),'edgeCount':graph.number_of_edges(),
            'actionCount':len(actions),'quality':dataset_quality(manifest),'provenance':manifest.get('collection'),
            'sourceProvenance':manifest.get('provenance'),
            'availability':manifest.get('availability'),'role':manifest.get('role'),
            **rl_training_readiness(config,len(actions)),**dataset_delete_capability(config),
            'actionModelVersion':config['action_model_version'],
            'parserVersion':PARSER_VERSION,'graphSchemaVersion':GRAPH_SCHEMA_VERSION,
            'graphCache':_GRAPH_CACHE_META.get(dataset_id),
            **r3_readiness,
            'stateModel':'ADState: control, memberships, tickets, remaining steps' if config['action_model_version']=='a3-capabilities-v2' else 'direct-control set with derived membership privileges'}
    summary.update(data_quality_block(dataset_id))
    if imported:
        conversion=graph_artifact(config,'conversion_report.json')
        summary.update(imported,objectCount=sum(conversion['raw_object_counts'].values()),
                       conversion=conversion)
    _DATASET_SUMMARY_CACHE[dataset_id] = summary
    return summary.copy()


def _r3_readiness(config,actions):
    if config.get('action_model_version')!='a3-capabilities-v2':
        return {'r3Supported':False,'r3UnavailableReason':'R3 requires action model a3-capabilities-v2.',
                'r3ParameterCoverage':{'supported':0,'total':len(actions),'unsupported':[]}}
    unsupported=[];supported=0
    for action in actions.values():
        aliases=(action.get('type'),action.get('action_type'),action.get('capability'))
        if any(canonical_action_security_type(value) for value in aliases):supported+=1
        else:
            label=next((value for value in aliases if isinstance(value,str) and value), 'unknown')
            if label not in unsupported:unsupported.append(label)
    reason=None if not unsupported else 'R3 security parameters are unavailable for: '+', '.join(sorted(unsupported))
    return {'r3Supported':not unsupported,'r3UnavailableReason':reason,
            'r3ParameterCoverage':{'supported':supported,'total':len(actions),'unsupported':sorted(unsupported)}}


@app.delete('/api/datasets/{dataset_id}', status_code=200)
def delete_dataset(dataset_id: str, x_request_id: str | None = Header(default=None)):
    """Move a dataset into quarantine (recoverable). Nothing is unlinked; the response carries the transaction id that restores it."""
    config, conf_path = get_dataset_config(dataset_id)
    capability = dataset_delete_capability(config)
    if not capability['canDelete']:
        raise HTTPException(403, 'Dataset hệ thống được bảo vệ, không thể xóa.')
    _assert_dataset_has_no_active_run(dataset_id)
    items = [{'kind': 'config', 'path': conf_path, 'required': True},
             {'kind': 'backing', 'path': UPLOADS_DIR / dataset_id, 'required': True},
             {'kind': 'derived', 'path': UPLOAD_ANALYSIS_DIR / dataset_id, 'required': False}]
    if ANALYSIS_TASKS_DIR.is_dir():
        for task_dir in sorted(ANALYSIS_TASKS_DIR.glob('*')):
            tfile = task_dir / 'task.json'
            try:
                if task_dir.is_dir() and tfile.is_file() and json.loads(tfile.read_text(encoding='utf-8')).get('dataset_id') == dataset_id:
                    items.append({'kind': 'derived', 'path': task_dir, 'required': False})
            except (OSError, ValueError):
                continue
    try:
        source = {k: v for k, v in (upload_record(config) or {}).items() if k in ('sourceZipName', 'sha256')}
    except Exception:  # noqa: BLE001 - provenance is best-effort, never a reason to refuse
        source = {}
    try:
        tombstone = dataset_quarantine.quarantine(dataset_id, items, DATASET_TRASH_DIR, source=source,
                                                  correlation_id=x_request_id if isinstance(x_request_id, str) else None)
    except dataset_quarantine.QuarantineError as error:
        clear_dataset_cache(dataset_id)
        raise HTTPException(error.status, f'Không chuyển được dataset vào thùng rác, dataset vẫn còn đăng ký: {error}') from error
    clear_dataset_cache(dataset_id)
    result = {'status': 'quarantined', 'dataset_id': dataset_id, 'transactionId': tombstone['transaction_id'], 'restorable': True,
              'restoreEndpoint': f"/api/datasets/deletions/{tombstone['transaction_id']}/restore",
              'message': 'Dataset đã được chuyển vào thùng rác và có thể phục hồi bằng mã giao dịch này.'}
    if tombstone['warnings']:
        result['warnings'] = tombstone['warnings']
    return result


def _assert_dataset_has_no_active_run(dataset_id):
    """Refuse to delete data a worker is still reading."""
    with V2_LOCK:
        live = [run_id for run_id, (process, _) in list(AUTO_PROCS.items()) if process.poll() is None]
    for run_id in live:
        manifest = _v2_read(AUTO_RUNS_DIR / run_id / 'manifest.json') or {}
        if manifest.get('dataset_id') == dataset_id:
            raise HTTPException(409, {'message': 'Dataset đang được một lượt phân tích sử dụng; '
                                                 'chờ lượt chạy kết thúc rồi xóa.', 'runId': run_id})


@app.get('/api/datasets/{dataset_id}/graph')
def get_dataset_graph(dataset_id:str):
    config,_,_,graph,actions=model(dataset_id)
    return {'nodes':[{'id':n,'name':d.get('name',n),'type':d.get('type','Unknown')} for n,d in graph.nodes(data=True)],
            'edges':[{'id':f'{u}>{v}:{k}','source':u,'target':v,'relationship':d.get('relation')}
                     for u,v,k,d in graph.edges(keys=True,data=True)],
            'datasetId':dataset_id,'actionModelVersion':config['action_model_version'],'actions':list(actions.values())}


@app.get('/api/datasets/{dataset_id}/scenarios')
def get_scenarios(dataset_id:str):return scenarios(dataset_id)

@app.get('/api/datasets/{dataset_id}/check_path')
def check_path(dataset_id: str, source: str, target: str):
    _, _, _, graph, actions = model(dataset_id)
    if source not in graph or target not in graph:
        return {'connected': False, 'hops': None}
    try:
        env = AttackPathEnv(graph, actions, source, target, max_steps=15, goal_mode='OBJECT_CONTROL')
        res = plan(env, 'dijkstra', max_states=150, max_seconds=0.15)
        if res.get('status') == 'found':
            return {'connected': True, 'hops': len(res.get('path', []))}
    except Exception:
        pass
    import networkx as nx
    G = nx.DiGraph()
    for u, v, d in graph.edges(data=True):
        if d.get('relation') == 'MemberOf':
            G.add_edge(u, v)
    for a in actions.values():
        u = a.get('source')
        v = a.get('target')
        if u and v and a.get('type') != 'KERBEROAST':
            G.add_edge(u, v)
    if nx.has_path(G, source, target):
        p = nx.shortest_path(G, source, target)
        return {'connected': True, 'hops': len(p) - 1}
    return {'connected': False, 'hops': None}



@app.get('/api/datasets/{dataset_id}/sources')
def get_dataset_sources(dataset_id:str):
    return list({s['sourceId']:{'id':s['sourceId'],'name':s['sourceName']} for s in scenarios(dataset_id)}.values())


@app.get('/api/datasets/{dataset_id}/targets')
def get_dataset_targets(dataset_id:str):
    return list({s['targetId']:{'id':s['targetId'],'name':s['targetName']} for s in scenarios(dataset_id)}.values())


class TrainingRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    datasetId:str
    scenarioId:str|None=None
    taskId:str|None=None
    sourceId:str|None=None
    targetId:str|None=None
    algorithm:Literal['qlearning','analysis']='qlearning'
    seed:int=42
    episodes:int=Field(default=500,ge=1,le=10000)
    maxSteps:int=Field(default=100,ge=1,le=100)
    alpha:float=Field(default=.1,gt=0,le=1)
    gamma:float=Field(default=.9,ge=0,le=1)
    plannerPreset:Literal['quick','standard','deep']|None=None
    plannerSeconds:float=Field(default=10,gt=0,le=60)
    trainingSeconds:float=Field(default=20,gt=0,le=60)
    maxStates:int=Field(default=20000,ge=1,le=200000)
    rewardProfile:Literal['R1','RISK_UTILITY_V1','R3_SECURITY_AWARE_V1']='R1'
    riskProfileId:str|None=None
    explorationStrategy:Literal['type_balanced','epsilon_greedy','count_based']='type_balanced'
    reverseEpisodeReplay:bool=True


def selected(req):
    _,path,_,graph,actions=model(req.datasetId)
    if req.taskId:
        if req.scenarioId:raise HTTPException(422,'Choose a scenario OR an analysis task')
        task_path=task_file(req.datasetId,req.taskId)
        task=json.loads(task_path.read_text(encoding='utf-8'))
        try:
            source,target=validate_scenario(task,req.datasetId,graph,actions)
            spec=resolve_and_validate_goal_spec(task,graph,source,target)
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        if req.maxSteps!=task['max_steps']:raise HTTPException(422,'Horizon differs from saved task; create a new task')
        if (req.sourceId and req.sourceId!=source) or (req.targetId and req.targetId!=target):
            raise HTTPException(422,'Endpoints differ from saved task')
        return path,{'id':req.taskId,'kind':'analysis_task','sourceId':source,'targetId':target,
                     'goalMode':task['goal_mode'],'goalSpec':spec,'path':stored_path(ROOT,task_path)},graph,actions
    candidates=scenarios(req.datasetId,graph,actions,req.scenarioId)
    if req.scenarioId:candidates=[s for s in candidates if s['id']==req.scenarioId]
    if len(candidates)!=1:raise HTTPException(422,'Select one validated scenario for this dataset')
    scenario=candidates[0]
    if (req.sourceId and req.sourceId!=scenario['sourceId']) or (req.targetId and req.targetId!=scenario['targetId']):
        raise HTTPException(422,'Requested endpoints differ from validated scenario')
    return path,scenario,graph,actions


class TaskRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1,max_length=120)
    sourceId:str=Field(min_length=1,max_length=256)
    targetId:str=Field(min_length=1,max_length=256)
    goalMode:Literal['OBJECT_CONTROL','PRIVILEGE_REACHED','REPLICATION_REACHED','MEMBERSHIP_REACHED','TGS_ACQUIRED','TICKET_OBTAINED']
    goalSpec:dict=Field(default_factory=dict)
    maxSteps:int=Field(default=10,ge=1,le=100)


def task_file(dataset_id,task_id):
    get_dataset_config(dataset_id)
    if not re.fullmatch('[0-9a-f]{32}',task_id):raise HTTPException(404,'Task not found')
    path=TASKS_DIR/task_id/'task.json'
    if not path.is_file():raise HTTPException(404,'Task not found')
    task=json.loads(path.read_text(encoding='utf-8'))
    if task.get('dataset_id')!=dataset_id:raise HTTPException(404,'Task not found for this dataset')
    return path


@app.post('/api/datasets/{dataset_id}/tasks',status_code=201)
def create_task(dataset_id:str,req:TaskRequest):
    _,_,_,graph,actions=model(dataset_id)
    identity=uuid.uuid4().hex
    task={'name':identity,'title':req.name,'kind':'analysis_task','status':'analysis_unreviewed',
          'dataset_id':dataset_id,'entry_node':req.sourceId,'target_node':req.targetId,
          'goal_mode':req.goalMode,'goal_spec':req.goalSpec,'max_steps':req.maxSteps,'created_at':utc()}
    try:
        validate_scenario(task,dataset_id,graph,actions)
        task['goal_spec']=resolve_and_validate_goal_spec(task,graph,req.sourceId,req.targetId)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    _no_links(TASKS_DIR)
    directory=TASKS_DIR/identity;directory.mkdir(parents=True,exist_ok=False)
    temporary=directory/'task.tmp'
    try:
        temporary.write_text(json.dumps(task,indent=2),encoding='utf-8');temporary.replace(directory/'task.json')
    finally:
        if temporary.exists():temporary.unlink()
    return {**task,'id':identity}


@app.get('/api/datasets/{dataset_id}/tasks')
def list_tasks(dataset_id:str):
    get_dataset_config(dataset_id)
    tasks=[]
    for path in sorted(TASKS_DIR.glob('*/task.json')):
        task=json.loads(path.read_text(encoding='utf-8'))
        if task.get('dataset_id')==dataset_id:tasks.append({**task,'id':path.parent.name})
    return tasks


def save_job(directory,record):
    with JOB_IO_LOCK:
        directory.mkdir(parents=True,exist_ok=True);temporary=directory/'job.tmp'
        temporary.write_text(json.dumps(record,indent=2),encoding='utf-8');temporary.replace(directory/'job.json')


def utc():return datetime.now(timezone.utc).isoformat()


def execute_job(directory,record,command):
    execution_started=perf_counter()
    try:
        record.update(status='running',started_at=utc());save_job(directory,record)
        result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120,
                              env={**os.environ,'RLADPATH_DATA_ROOT':str(ROOT),'RLADPATH_JOB_ID':record['run_id'],'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'})
        (directory/'stdout.txt').write_text(result.stdout,encoding='utf-8');(directory/'stderr.txt').write_text(result.stderr,encoding='utf-8')
        record['exit_code']=result.returncode;metadata=sorted((directory/'artifacts').rglob('run_metadata.json'))
        if metadata:record['artifact_dir']=metadata[-1].parent.relative_to(directory).as_posix()
        completed=metadata and json.loads(metadata[-1].read_text(encoding='utf-8')).get('status')=='completed'
        if result.returncode==0 and completed:
            report_path=metadata[-1].parent/'analysis_report.json'
            if report_path.is_file():
                report=json.loads(report_path.read_text(encoding='utf-8'))
                record['metrics']={'dijkstra_status':report.get('dijkstra',{}).get('status'),
                                   'rl_runs':len(report.get('runs',[])),
                                   'choke_candidates':len(report.get('security_choke_points',{}).get('ranking',[]))}
            record['result_manifest']='result_manifest.json'
            persist_result_manifest(directory,record)
            record['status']='completed'
        else:record['status']='failed'
        if record['status']=='failed':record['error']=result.stderr[-4000:] or 'No completed artifact returned'
    except Exception as exc:
        record.pop('result_manifest',None)
        record.update(status='failed',error={'type':type(exc).__name__,'message':str(exc)})
    finally:
        try:
            record['finished_at']=utc();record['execution_duration_seconds']=perf_counter()-execution_started;save_job(directory,record)
        finally:
            with LOCK:ACTIVE.discard(record['run_id'])
            SLOTS.release()


def _start_training(req:TrainingRequest,parent_analysis_id:str|None=None):
    if req.rewardProfile=='R3_SECURITY_AWARE_V1' and req.algorithm!='analysis':
        raise HTTPException(422,'R3_SECURITY_AWARE_V1 requires algorithm=analysis')
    registered,_=get_dataset_config(req.datasetId)
    readiness=rl_training_readiness(registered,1)
    if not readiness['trainingAvailable']:
        raise HTTPException(422,readiness['trainingUnavailableReason'])
    config_path,scenario,graph,actions=selected(req)
    if req.taskId and req.algorithm!='analysis':raise HTTPException(422,'Analysis tasks require algorithm=analysis')
    risk_path=None
    resolved_risk_profile=None
    if req.rewardProfile=='RISK_UTILITY_V1':
        if req.algorithm!='analysis' or req.gamma!=1:raise HTTPException(422,'Risk utility requires analysis and gamma=1')
        _,_,_,graph,actions=model(req.datasetId)
        if graph.graph.get('action_model_version')=='a3-capabilities-v2':
            raise HTTPException(422,'RiskEnv does not support A3 multi-dimensional state; risk reward remains disabled')
        profiles=[(path,config) for path,config in risk_profiles(req.datasetId) if config.get('profile_id')==req.riskProfileId]
        if len(profiles)!=1:raise HTTPException(422,'Select one dataset-scoped reviewed/synthetic risk profile')
        risk_path,risk_config=profiles[0];ready=risk_readiness(actions,req.datasetId,risk_config)
        if not ready['ready']:raise HTTPException(422,ready.get('reason','Risk parameters incomplete'))
    elif req.rewardProfile=='R3_SECURITY_AWARE_V1':
        if graph.graph.get('action_model_version')!='a3-capabilities-v2':
            raise HTTPException(422,'R3_SECURITY_AWARE_V1 requires an a3-capabilities-v2 dataset')
        readiness=_r3_readiness({**registered,'action_model_version':graph.graph.get('action_model_version')},actions)
        if not readiness['r3Supported']:
            raise HTTPException(422,readiness['r3UnavailableReason'])
        resolved_risk_profile=req.riskProfileId or 'balanced'
        try:
            from rladpath.risk_profiles import get_risk_profile
            get_risk_profile(resolved_risk_profile)
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    elif req.riskProfileId is not None:raise HTTPException(422,'riskProfileId requires a risk-aware reward profile')
    if not SLOTS.acquire(blocking=False):raise HTTPException(429,'One active and one queued job are permitted')
    run_id=uuid.uuid4().hex
    directory=JOBS_DIR/run_id
    planner_seconds = req.plannerSeconds
    max_states = req.maxStates
    if req.plannerPreset == 'quick':
        planner_seconds = 2.0
        max_states = 2000
    elif req.plannerPreset == 'standard':
        planner_seconds = 10.0
        max_states = 20000
    elif req.plannerPreset == 'deep':
        planner_seconds = 30.0
        max_states = 100000

    command=[sys.executable,str(CODE_ROOT/'run_pipeline.py'),'analyze' if req.algorithm=='analysis' else 'all',
             '--dataset-config',str(config_path),'--scenario-file',str(ROOT/scenario['path']),
             '--output-dir',str(directory/'artifacts'),'--exact-output-dir',
             '--seed',str(req.seed),'--seeds',str(req.seed),
             '--episodes',str(req.episodes),'--max-steps',str(req.maxSteps),'--alpha',str(req.alpha),'--gamma',str(req.gamma),
             '--planner-seconds',str(planner_seconds),'--training-seconds',str(req.trainingSeconds),'--max-states',str(max_states),
             '--exploration-strategy',req.explorationStrategy,
             '--reverse-episode-replay' if req.reverseEpisodeReplay else '--no-reverse-episode-replay']
    if risk_path:command+=['--reward-profile','RISK_UTILITY_V1','--risk-config',str(risk_path)]
    if resolved_risk_profile:
        command+=['--reward-profile','R3_SECURITY_AWARE_V1','--risk-profile-id',resolved_risk_profile]
    resolved_parameters={**req.model_dump(),'plannerSeconds':planner_seconds,'maxStates':max_states,
                         'riskProfileId':resolved_risk_profile if resolved_risk_profile else req.riskProfileId}
    imported=upload_record(registered)
    cache_meta=_GRAPH_CACHE_META.get(req.datasetId,{})
    record={'run_id':run_id,'analysis_id':run_id,'status':'queued','created_at':utc(),'parameters':req.model_dump(),
            'resolved_parameters':resolved_parameters,'resolved_scenario':scenario,'command':command,
            'command_role':'historical_audit_only_not_used_for_restart',
            'dataset_id':req.datasetId,'analysis_type':'attack_path_analysis','algorithm':req.algorithm,
            'dataset_sha256':(imported or {}).get('sha256') or cache_meta.get('source_hash'),
            'parser_version':PARSER_VERSION,'graph_schema_version':GRAPH_SCHEMA_VERSION,
            'algorithm_config_version':'existing-pipeline-contract-v1',
            'provenance':(imported or {}).get('sourceProvenance'),
            'parent_analysis_id':parent_analysis_id}
    try:
        save_job(directory,record)
        with LOCK:ACTIVE.add(run_id)
        EXECUTOR.submit(execute_job,directory,record,command)
    except Exception as exc:
        with LOCK:ACTIVE.discard(run_id)
        SLOTS.release()
        record.update(status='failed',error=str(exc),finished_at=utc());save_job(directory,record)
        raise
    return {**record}


@app.post('/api/training',status_code=202)
def start_training(req:TrainingRequest):
    return _start_training(req)


def job_directory(run_id):
    if not re.fullmatch('[0-9a-f]{32}',run_id):raise HTTPException(404,'Job not found')
    directory=JOBS_DIR/run_id
    if not (directory/'job.json').is_file():raise HTTPException(404,'Job not found')
    return directory


@app.get('/api/jobs/{run_id}')
def get_job(run_id:str):
    directory=job_directory(run_id)
    with JOB_IO_LOCK:record=json.loads((directory/'job.json').read_text(encoding='utf-8'))
    with LOCK:active=run_id in ACTIVE
    if record['status'] in ('queued','running') and not active:
        record.update(status='failed',finished_at=utc(),error='Worker interrupted; process restarted');save_job(directory,record)
    return record


@app.get('/api/jobs/{run_id}/result')
def get_job_result(run_id:str):
    directory=job_directory(run_id);result={'job':get_job(run_id),'artifacts':{}}
    artifact_dir=result['job'].get('artifact_dir')
    if artifact_dir:
        resolved=(directory/artifact_dir).resolve()
        if directory.resolve() not in resolved.parents:raise HTTPException(422,'Artifact directory escapes job root')
        metadata=resolved/'run_metadata.json'
        for name in ['run_metadata.json','graph_summary.json','shortest_path_result.json','learned_path.json','analysis_report.json']:
            path=metadata.parent/name
            if path.is_file():result['artifacts'][name]=json.loads(path.read_text(encoding='utf-8'))
    return result


def _history_record(analysis_id:str):
    directory=job_directory(analysis_id)
    with JOB_IO_LOCK:record=json.loads((directory/'job.json').read_text(encoding='utf-8'))
    return directory,record


@app.get('/api/analyses')
def list_analyses(offset:int=0,limit:int=50,dataset_id:str|None=None,analysis_type:str|None=None,
                  status:str|None=None,created_from:str|None=None,created_to:str|None=None):
    if offset<0 or limit<1 or limit>200:raise HTTPException(422,'Invalid pagination')
    rows=[]
    if JOBS_DIR.is_dir():
        for path in JOBS_DIR.glob('*/job.json'):
            try:record=json.loads(path.read_text(encoding='utf-8'));row=public_record(record)
            except (OSError,json.JSONDecodeError):continue
            if dataset_id and row['dataset_id']!=dataset_id:continue
            if analysis_type and row['analysis_type']!=analysis_type:continue
            if status and row['status']!=status:continue
            created=row.get('created_at') or ''
            if created_from and created<created_from:continue
            if created_to and created>created_to:continue
            rows.append(row)
    rows.sort(key=lambda row:row.get('created_at') or '',reverse=True)
    return {'items':rows[offset:offset+limit],'offset':offset,'limit':limit,'total':len(rows)}


@app.get('/api/analyses/{analysis_id}')
def get_analysis(analysis_id:str):
    _,record=_history_record(analysis_id)
    return public_record(record)


@app.get('/api/analyses/{analysis_id}/result')
def get_analysis_result(analysis_id:str):
    directory,record=_history_record(analysis_id)
    if record.get('status')!='completed':raise HTTPException(409,'Analysis is not completed')
    try:
        if not record.get('result_manifest'):
            # Backward-compatible migration: establish an integrity baseline once,
            # without recomputing any historical metric or rerunning the pipeline.
            metadata=Path(directory/record.get('artifact_dir','')/'run_metadata.json')
            if not metadata.is_file() or json.loads(metadata.read_text(encoding='utf-8')).get('status')!='completed':
                raise AnalysisHistoryError('Legacy result cannot establish a completed integrity baseline')
            record['result_manifest']='result_manifest.json'
            record['integrity_baseline_created_at']=utc()
            persist_result_manifest(directory,record);save_job(directory,record)
        artifact_dir,manifest=validate_result(directory,record)
    except AnalysisHistoryError as exc:raise HTTPException(422,str(exc)) from exc
    artifacts={}
    for name in ('run_metadata.json','graph_summary.json','shortest_path_result.json','learned_path.json','analysis_report.json'):
        path=artifact_dir/name
        if path.is_file():artifacts[name]=json.loads(path.read_text(encoding='utf-8'))
    return {'analysis':public_record(record),'result_manifest':manifest,'artifacts':artifacts}


@app.post('/api/analyses/{analysis_id}/rerun',status_code=202)
def rerun_analysis(analysis_id:str):
    _,record=_history_record(analysis_id)
    try:req=TrainingRequest(**record.get('parameters',{}))
    except Exception as exc:raise HTTPException(422,'Saved configuration cannot be rerun') from exc
    return _start_training(req,parent_analysis_id=analysis_id)


@app.delete('/api/analyses/{analysis_id}')
def delete_analysis(analysis_id:str):
    directory,record=_history_record(analysis_id)
    if record.get('status') in ('queued','running'):
        raise HTTPException(409,'An active analysis cannot be deleted')
    with LOCK:
        if analysis_id in ACTIVE:raise HTTPException(409,'An active analysis cannot be deleted')
    resolved=directory.resolve()
    if resolved.parent!=JOBS_DIR.resolve() or resolved.name!=analysis_id:
        raise HTTPException(422,'Invalid analysis storage location')
    try:
        shutil.rmtree(resolved)
    except OSError as exc:
        raise HTTPException(409,'Analysis could not be deleted') from exc
    return {'status':'deleted','analysis_id':analysis_id}


@app.get('/api/jobs/{run_id}/artifacts/{name}')
def download_artifact(run_id:str,name:str):
    allowed={'benchmark.csv','risk_matrix.csv','risk_training_history.csv','evaluation_checkpoints.csv','remediation.csv',
             'reward_trace.json','research_report.html','analysis_report.json','run_metadata.json','learned_path.json','shortest_path_result.json',
             'graph_summary.json','conversion_report.json','validation_report.json','nodes.json','edges.json','action_catalog.json',
             'security_parameters.json'}
    if name not in allowed and not re.fullmatch(r'(security_)?q_table_seed_-?\d+\.json',name):raise HTTPException(404,'Artifact not available for download')
    directory=job_directory(run_id);job=get_job(run_id)
    if not job.get('artifact_dir'):raise HTTPException(404,'Job has no saved artifacts')
    path=(directory/job['artifact_dir']/name).resolve()
    if directory.resolve() not in path.parents or not path.is_file():raise HTTPException(404,'Artifact not found')
    return FileResponse(path,filename=name)


class PathRequest(TrainingRequest):
    algorithm:Literal['dijkstra','untrained','random']='dijkstra'


@app.post('/api/path-analysis')
def path_analysis(req:PathRequest):
    if req.rewardProfile!='R1' or req.riskProfileId is not None:
        raise HTTPException(422,'Use an analysis job for modeled-risk evaluation; this endpoint serves R1 references')
    _,scenario,graph,actions=selected(req)
    try:
        env=AttackPathEnv(graph,actions,scenario['sourceId'],scenario['targetId'],req.maxSteps,scenario['goalMode'],
                          goal_spec=scenario['goalSpec'],action_model_version=graph.graph.get('action_model_version'))
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    if req.algorithm=='dijkstra':return plan(env,req.algorithm,max_states=req.maxStates,max_seconds=req.plannerSeconds)
    return evaluate(env,QLearningAgent(env,seed=req.seed) if req.algorithm=='untrained' else None,random_seed=req.seed,gamma=req.gamma)


V2_JOBS_DIR=ROOT/'outputs/v2/api_jobs'
V2_PROCS={}
V2_LOCK=Lock()
V2_GOALS=Literal['OBJECT_CONTROL','PRIVILEGE_REACHED','REPLICATION_REACHED','MEMBERSHIP_REACHED','TGS_ACQUIRED']


class V2AnalyzeRequest(BaseModel):
    """Train-in-place demo: the Q-table is trained for this uploaded graph with the locked experiment-V2 parameters."""
    model_config=ConfigDict(extra='forbid')
    datasetId:str=Field(min_length=1,max_length=200)
    entry:str=Field(min_length=1,max_length=256)
    target:str=Field(min_length=1,max_length=256)
    goalMode:V2_GOALS='OBJECT_CONTROL'
    horizon:int=Field(default=10,ge=1,le=12)
    simEpisodes:int=Field(default=2000,ge=200,le=20000)
    qEpisodes:int|None=Field(default=None,ge=30,le=3000)
    qSeeds:int=Field(default=3,ge=1,le=5)
    rolloutEpisodes:int=Field(default=3000,ge=200,le=20000)
    timeoutSeconds:int=Field(default=120,ge=10,le=300)
    verifyGroundTruth:bool=False
    waitSeconds:float=Field(default=0,ge=0,le=120)


def _v2_directory(job_id):
    if not re.fullmatch('[0-9a-f]{32}',job_id):raise HTTPException(404,'Job not found')
    return V2_JOBS_DIR/job_id


def _v2_read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None
    except (ValueError,OSError):
        return None  # being written right now: treat as not there yet


def _v2_reap(job_id):
    """Collect a finished worker so no zombie process or ResourceWarning is left behind."""
    with V2_LOCK:entry=V2_PROCS.pop(job_id,None)
    if entry is not None:
        try:entry[0].wait(timeout=15)
        except subprocess.TimeoutExpired:entry[0].kill();entry[0].wait(timeout=10)


def v2_status(job_id):
    directory=_v2_directory(job_id)
    request=_v2_read(directory/'request.json')
    if request is None:raise HTTPException(404,'Job not found')
    base={'jobId':job_id,'datasetId':request['datasetId'],'entry':request['entry'],'target':request['target'],
          'goalMode':request['goalMode'],'horizon':request['horizon'],'timeoutSeconds':request['timeoutSeconds']}
    result=_v2_read(directory/'result.json')
    if result is not None:
        _v2_reap(job_id)
        return {**base,'status':'completed','progress':{'phase':'Hoàn tất','fraction':1.0},'result':result}
    error=_v2_read(directory/'error.json')
    if error is not None:
        _v2_reap(job_id)
        return {**base,'status':'failed','error':{k:error[k] for k in ('code','message')}}
    with V2_LOCK:entry=V2_PROCS.get(job_id)
    progress=_v2_read(directory/'progress.json') or {'phase':'Đang khởi động','fraction':0.0}
    if entry is None:
        if datetime.now().timestamp()-directory.stat().st_mtime>request['timeoutSeconds']+15:
            return {**base,'status':'failed','error':{'code':'interrupted','message':'Worker không còn chạy và không để lại kết quả (API đã khởi động lại?).'}}
        return {**base,'status':'running','progress':progress}
    process,began=entry
    code=process.poll()
    elapsed=perf_counter()-began
    if code is None and elapsed>request['timeoutSeconds']+10:
        process.kill();process.wait(timeout=10);code=-9
        (directory/'error.json').write_text(json.dumps({'code':'timeout','message':
            f"Phân tích vượt giới hạn {request['timeoutSeconds']} giây và đã bị dừng."}),encoding='utf-8')
    if code is None:return {**base,'status':'running','progress':progress,'elapsedSeconds':round(elapsed,1)}
    with V2_LOCK:V2_PROCS.pop(job_id,None)
    result=_v2_read(directory/'result.json');error=_v2_read(directory/'error.json')
    if result is not None:return {**base,'status':'completed','progress':{'phase':'Hoàn tất','fraction':1.0},'result':result}
    if error is not None:return {**base,'status':'failed','error':{k:error[k] for k in ('code','message')}}
    log=(directory/'worker.log')
    tail=log.read_text(encoding='utf-8',errors='replace')[-400:] if log.is_file() else ''
    return {**base,'status':'failed','error':{'code':'worker_crashed','message':f'Worker kết thúc với mã {code} và không để lại kết quả. {tail}'}}


@app.post('/api/v2/analyze',status_code=202,deprecated=True)
def v2_analyze(req:V2AnalyzeRequest):
    """Deprecated: superseded by POST /api/analysis (RL_ADPATH_V2_2_UNIFIED). Kept functional, unchanged shape (R1/V3 "train in place")."""
    _,path,_,graph,_=model(req.datasetId)
    if req.entry not in graph or req.target not in graph:raise HTTPException(422,'Entry hoặc target không thuộc graph của dataset này')
    if req.entry==req.target:raise HTTPException(422,'Entry và target phải khác nhau')
    with V2_LOCK:
        for procs in (V2_PROCS,V22_PROCS):
            for job_id,(process,_) in list(procs.items()):
                if process.poll() is None:raise HTTPException(429,{'message':'Đang có một phân tích RL khác chạy; chờ nó xong rồi thử lại','jobId':job_id})
                procs.pop(job_id,None)
        job_id=uuid.uuid4().hex
        directory=_v2_directory(job_id);directory.mkdir(parents=True)
        request={**req.model_dump(),'configPath':str(path),'root':str(ROOT)}
        (directory/'request.json').write_text(json.dumps(request),encoding='utf-8')
        env={**os.environ,'PYTHONPATH':str(CODE_ROOT/'src')+os.pathsep+os.environ.get('PYTHONPATH','')}
        log=(directory/'worker.log').open('wb')
        try:
            process=subprocess.Popen([sys.executable,'-m','rladpath.experiment_v2.online',str(directory/'request.json'),str(directory)],
                                     cwd=str(CODE_ROOT),env=env,stdout=log,stderr=subprocess.STDOUT)
        finally:log.close()
        V2_PROCS[job_id]=(process,perf_counter())
    deadline=perf_counter()+req.waitSeconds
    while req.waitSeconds and perf_counter()<deadline and process.poll() is None:
        sleep(.05)
    return v2_status(job_id)


@app.get('/api/v2/analyze/{job_id}',deprecated=True)
def v2_analyze_status(job_id:str):
    """Deprecated: superseded by GET /api/analysis/{run_id}. Kept functional, unchanged shape."""
    return v2_status(job_id)


V22_JOBS_DIR=ROOT/'outputs/v2_2/api_jobs'
V22_PROCS={}
V22_TIMEOUT_SECONDS=600


class V22AnalyzeRequest(BaseModel):
    """Frozen V2.2 run. Either a registered task (`taskId` alone: everything else is fixed server-side, contract V2.2_CONTROLLED)
    or an entry/target on any uploaded dataset (`entry`+`target`: the same frozen configuration applied, contract V2.2_APPLIED).
    Reward, risk, Q-learning, seeds and episodes can never be chosen by the caller."""
    model_config=ConfigDict(extra='forbid')
    datasetId:str=Field(min_length=1,max_length=200)
    taskId:str|None=Field(default=None,min_length=1,max_length=100)
    entry:str|None=Field(default=None,min_length=1,max_length=256)
    target:str|None=Field(default=None,min_length=1,max_length=256)
    goalMode:V2_GOALS|None=None
    horizon:int|None=Field(default=None,ge=1,le=12)
    waitSeconds:float=Field(default=0,ge=0,le=120)

    @model_validator(mode='after')
    def _one_mode(self):
        free=[v for v in (self.entry,self.target,self.goalMode,self.horizon) if v is not None]
        if self.taskId is not None and free:raise ValueError('A registered task fixes entry, target, goal and horizon')
        if self.taskId is None and (self.entry is None or self.target is None):raise ValueError('Send taskId, or entry and target')
        return self

def _v22_directory(job_id):
    if not re.fullmatch('[0-9a-f]{32}',job_id):raise HTTPException(404,'Job not found')
    return V22_JOBS_DIR/job_id


def _v22_eligibility(dataset_id):
    from rladpath.experiment_v2 import controlled_v22
    config,_,_,graph,_=model(dataset_id)
    try:return controlled_v22.eligibility(dataset_id,config,graph)
    except controlled_v22.ControlledError as error:raise HTTPException(error.http,error.message) from error


def v22_status(job_id):
    directory=_v22_directory(job_id)
    request=_v2_read(directory/'request.json')
    if request is None:raise HTTPException(404,'Job not found')
    base={'jobId':job_id,'contract':'V2.2_CONTROLLED' if 'taskId' in request else 'V2.2_APPLIED','datasetId':request['datasetId'],
          'taskId':request.get('taskId','applied'),'entry':request.get('entry'),'target':request.get('target'),
          'timeoutSeconds':V22_TIMEOUT_SECONDS}

    def reap():
        with V2_LOCK:entry=V22_PROCS.pop(job_id,None)
        if entry is not None:
            try:entry[0].wait(timeout=15)
            except subprocess.TimeoutExpired:entry[0].kill();entry[0].wait(timeout=10)
    result=_v2_read(directory/'result.json')
    if result is not None:
        reap();return {**base,'status':'completed','progress':{'phase':'Hoàn tất','fraction':1.0},'result':result}
    error=_v2_read(directory/'error.json')
    if error is not None:
        reap();return {**base,'status':'failed','error':{k:error[k] for k in ('code','message')}}
    with V2_LOCK:entry=V22_PROCS.get(job_id)
    progress=_v2_read(directory/'progress.json') or {'phase':'Đang khởi động','fraction':0.0}
    if entry is None:
        if datetime.now().timestamp()-directory.stat().st_mtime>V22_TIMEOUT_SECONDS+15:
            return {**base,'status':'interrupted','error':{'code':'interrupted','message':'Worker không còn chạy và không để lại kết quả (API đã khởi động lại?).'}}
        return {**base,'status':'running','progress':progress}
    process,began=entry
    code=process.poll();elapsed=perf_counter()-began
    if code is None and elapsed>V22_TIMEOUT_SECONDS:
        process.kill();process.wait(timeout=10);code=-9
        (directory/'error.json').write_text(json.dumps({'code':'timeout','message':f'Phân tích vượt giới hạn {V22_TIMEOUT_SECONDS} giây và đã bị dừng.'}),encoding='utf-8')
    if code is None:return {**base,'status':'running','progress':progress,'elapsedSeconds':round(elapsed,1)}
    with V2_LOCK:V22_PROCS.pop(job_id,None)
    result=_v2_read(directory/'result.json');error=_v2_read(directory/'error.json')
    if result is not None:return {**base,'status':'completed','progress':{'phase':'Hoàn tất','fraction':1.0},'result':result}
    if error is not None:return {**base,'status':'failed','error':{k:error[k] for k in ('code','message')}}
    log=directory/'worker.log'
    tail=log.read_text(encoding='utf-8',errors='replace')[-400:] if log.is_file() else ''
    return {**base,'status':'failed','error':{'code':'worker_crashed','message':f'Worker kết thúc với mã {code} và không để lại kết quả. {tail}'}}


@app.get('/api/v2-2/datasets/{dataset_id}/tasks')
def v22_tasks(dataset_id:str):
    """Is this dataset one of the registered V2.2 controlled graphs, and which tasks may be run? Never falls back."""
    return _v22_eligibility(dataset_id)


@app.post('/api/v2-2/analyze',status_code=202,deprecated=True)
def v22_analyze(req:V22AnalyzeRequest):
    """Deprecated: superseded by POST /api/analysis (RL_ADPATH_V2_2_UNIFIED), which adds explicit analysis_level,
    ground-truth status and an adaptive gate that never reads a Q-table. Kept functional, unchanged shape.
    Start one frozen V2.2 task in a worker process. Output goes to outputs/v2_2/api_jobs/<job_id>/ only."""
    if req.taskId is not None:
        eligibility=_v22_eligibility(req.datasetId)
        if not eligibility['eligible']:raise HTTPException(422,{'message':eligibility['reason'],'contract':'V2.2_CONTROLLED'})
        if req.taskId not in {t['taskId'] for t in eligibility['tasks']}:
            raise HTTPException(422,f"Task {req.taskId!r} không thuộc dataset này (hợp lệ: {', '.join(t['taskId'] for t in eligibility['tasks'])})")
    else:
        _,_,_,graph,_=model(req.datasetId)
        if req.entry not in graph or req.target not in graph:raise HTTPException(422,'Entry hoặc target không thuộc graph của dataset này')
        if req.entry==req.target:raise HTTPException(422,'Entry và target phải khác nhau')
    _,path,_,_,_=model(req.datasetId)
    with V2_LOCK:
        for procs in (V2_PROCS,V22_PROCS):
            for job_id,(process,_) in list(procs.items()):
                if process.poll() is None:raise HTTPException(429,{'message':'Đang có một phân tích RL khác chạy; chờ nó xong rồi thử lại','jobId':job_id})
                procs.pop(job_id,None)
        job_id=uuid.uuid4().hex
        directory=_v22_directory(job_id);directory.mkdir(parents=True)
        payload={'datasetId':req.datasetId,'configPath':str(path),'root':str(ROOT)}
        payload.update({'taskId':req.taskId} if req.taskId is not None else
                       {'entry':req.entry,'target':req.target,'goalMode':req.goalMode or 'OBJECT_CONTROL','horizon':req.horizon or 8})
        (directory/'request.json').write_text(json.dumps(payload),encoding='utf-8')
        env={**os.environ,'PYTHONPATH':str(CODE_ROOT/'src')+os.pathsep+os.environ.get('PYTHONPATH','')}
        log=(directory/'worker.log').open('wb')
        try:
            process=subprocess.Popen([sys.executable,'-m','rladpath.experiment_v2.online_v22',str(directory/'request.json'),str(directory)],
                                     cwd=str(CODE_ROOT),env=env,stdout=log,stderr=subprocess.STDOUT)
        finally:log.close()
        V22_PROCS[job_id]=(process,perf_counter())
    deadline=perf_counter()+req.waitSeconds
    while req.waitSeconds and perf_counter()<deadline and process.poll() is None:sleep(.05)
    return v22_status(job_id)


@app.get('/api/v2-2/analyze/{job_id}',deprecated=True)
def v22_analyze_status(job_id:str):
    """Deprecated: superseded by GET /api/analysis/{run_id}. Kept functional, unchanged shape."""
    return v22_status(job_id)


@app.get('/api/v2-2/jobs')
def v22_jobs(limit:int=20):
    """History of controlled runs, newest first.

    The envelope names the contract this endpoint serves and each row keeps its own contract tag, so a controlled
    run is never mistaken for an applied/exploratory one."""
    rows=[]
    if V22_JOBS_DIR.is_dir():
        for directory in sorted((d for d in V22_JOBS_DIR.iterdir() if d.is_dir()),key=lambda d:d.stat().st_mtime,reverse=True)[:max(1,min(limit,100))]:
            request=_v2_read(directory/'request.json')
            if request is None:continue
            result=_v2_read(directory/'result.json');error=_v2_read(directory/'error.json')
            rows.append({'jobId':directory.name,'contract':'V2.2_CONTROLLED' if 'taskId' in request else 'V2.2_APPLIED',
                         'datasetId':request['datasetId'],'taskId':request.get('taskId','applied'),'entry':request.get('entry'),'target':request.get('target'),
                         'status':'completed' if result else 'failed' if error else 'running',
                         'finishedAt':datetime.fromtimestamp(directory.stat().st_mtime,timezone.utc).isoformat(),
                         'totalSeconds':(result or {}).get('totalSeconds'),
                         'policyClaim':((result or {}).get('claimScope') or {}).get('policyClaim'),
                         'chokePointClaim':((result or {}).get('claimScope') or {}).get('chokePointClaim')})
    return {'contract':'V2.2_CONTROLLED','family':'V2.2','jobs':rows}


UNIFIED_JOBS_DIR=ROOT/'outputs/v2_2/api_jobs'
UNIFIED_PROCS={}
UNIFIED_TIMEOUT_SECONDS=600
UNIFIED_CONTRACT='RL_ADPATH_V2_2_UNIFIED'


class UnifiedAnalyzeRequest(BaseModel):
    """RL_ADPATH_V2_2_UNIFIED: entry/target/horizon on any dataset. Reward, risk, Q-learning, seeds and episodes are
    never chosen by the caller; they come only from the frozen V2.2 configuration."""
    model_config=ConfigDict(extra='forbid')
    datasetId:str=Field(min_length=1,max_length=200)
    entry:str=Field(min_length=1,max_length=256)
    target:str=Field(min_length=1,max_length=256)
    goalMode:V2_GOALS='OBJECT_CONTROL'
    horizon:int=Field(default=8,ge=1,le=12)
    waitSeconds:float=Field(default=0,ge=0,le=120)


SCENARIOS_DIR=ROOT/'configs/scenarios'
DATA_QUALITY_DIR=Path(os.environ['RLADPATH_DATA_QUALITY_DIR']) if os.environ.get('RLADPATH_DATA_QUALITY_DIR') else ROOT/'outputs/data_quality'


class TaskSelectionFields(BaseModel):
    """How the task is chosen. Absent means `auto`; every other combination is refused before a run exists."""
    model_config=ConfigDict(extra='forbid')
    taskSelectionMode:Literal['auto','registered_scenario','user_selected_validated']='auto'
    scenarioId:str|None=Field(default=None,min_length=1,max_length=200)
    entry:str|None=Field(default=None,min_length=1,max_length=500)
    target:str|None=Field(default=None,min_length=1,max_length=500)
    goalMode:str|None=Field(default=None,min_length=1,max_length=64)
    horizon:int|None=None

    @model_validator(mode='after')
    def _combination(self):
        mode=self.taskSelectionMode
        given={name for name in ('scenarioId','entry','target','goalMode','horizon') if getattr(self,name) is not None}
        if mode=='auto':
            required,allowed=set(),set()
        elif mode=='registered_scenario':
            required,allowed={'scenarioId'},{'scenarioId'}
        else:
            required,allowed={'entry','target','goalMode','horizon'},{'entry','target','goalMode','horizon'}
        if required-given:raise ValueError(f'taskSelectionMode={mode} requires {sorted(required-given)}')
        if given-allowed:raise ValueError(f'taskSelectionMode={mode} does not accept {sorted(given-allowed)}')
        return self


class AutoDatasetAnalysisRequest(TaskSelectionFields):
    """Start the frozen auto workflow from an already-registered dataset."""
    datasetId:str=Field(min_length=1,max_length=200)
    analysisDepth:Literal['standard','deep']='standard'  # additive: absent means the standard profile


AUTO_RUNS_DIR=ROOT/'outputs/analysis_runs'


def _scenarios_fingerprint(items):
    return hashlib.sha256(json.dumps([[i['id'],i['version']] for i in items],sort_keys=True).encode()).hexdigest()[:16]


def data_quality_report_for(dataset_id):
    """The data-quality report of a registered dataset: the stored one when it is still valid for the current parser,
    source and scenarios, otherwise built now (no exact search) and stored atomically beside reports of other parsers."""
    config,_,manifest,graph,actions=model(dataset_id)
    imported=upload_record(config) or {}
    found=task_scope.registered_scenarios(dataset_id,graph,actions,SCENARIOS_DIR)['items']
    scenarios=_scenarios_fingerprint(found)
    source_sha=imported.get('sha256') or (manifest.get('integrity') or {}).get('source_zip_sha256')
    path=data_quality_report.report_path(DATA_QUALITY_DIR,dataset_id,PARSER_VERSION)
    expected=data_quality_report.inputs_fingerprint(source_sha,PARSER_VERSION,GRAPH_SCHEMA_VERSION,config['action_model_version'],scenarios)
    stored,_=data_quality_report.read_report(path)
    if stored is not None and stored.get('inputs_fingerprint')==expected:return stored
    try:
        loaded=load_dataset(config['dataset_dir'],config['manifest'])
    except (ValueError,OSError) as exc:
        body=data_quality_report.blocked_report(dataset_id,'source_invalid',exc)
    else:
        directory=Path(config['dataset_dir'])
        collector=collector_metadata({p.name:p.read_bytes() for p in directory.glob('*.json') if p.name!='manifest.json'})
        body=data_quality_report.build_report(
            loaded,graph,actions,dataset_id=dataset_id,members={k:Path(v).name for k,v in loaded.sources.items()},
            optional_present=[t for t in OPTIONAL_TYPES if any(directory.glob(f'*_{t}.json'))],
            source_zip_sha256=source_sha,source_zip_name=imported.get('sourceZipName') or (manifest.get('integrity') or {}).get('source_zip_name'),
            collector_version=collector.get('version'),schema_versions={r['file']:r['schema_version'] for r in collector['sources']},
            parser_version=PARSER_VERSION,graph_schema_version=GRAPH_SCHEMA_VERSION,action_model_version=config['action_model_version'],
            registered_scenarios=len(found),scenarios_fingerprint=scenarios)
    data_quality_report.write_report(path,body)
    return body


def _parser_versions(dataset_id):
    """What the upload recorded vs what the graph is built with now. The record of an old upload is never rewritten."""
    config,*_=model(dataset_id)
    recorded=(upload_record(config) or {}).get('parserVersion')
    return {'recordedParserVersion':recorded,'effectiveParserVersion':PARSER_VERSION,
            'parserVersionMismatch':bool(recorded and recorded!=PARSER_VERSION)}


def data_quality_block(dataset_id):
    """Additive fields for the dataset summary; a report that cannot be built never breaks the summary."""
    try:body=data_quality_report_for(dataset_id);quality=data_quality_report.summary_of(body)
    except Exception as exc:quality={'status':'unavailable','reason':type(exc).__name__}  # noqa: BLE001 - the summary must still load
    return {'dataQuality':quality,'dataQualityUrl':f'/api/datasets/{dataset_id}/data-quality',**_parser_versions(dataset_id)}


def _validated_task(dataset_id,req):
    """The task_scope validation record for an explicit request (graph from the registered dataset; nothing runs)."""
    _,_,_,graph,actions=model(dataset_id)
    if req.taskSelectionMode=='registered_scenario':
        return task_scope.resolve_scenario(dataset_id,graph,actions,SCENARIOS_DIR,req.scenarioId)
    return task_scope.validate_task(graph,actions,dataset_id,
                                    {'entry':req.entry,'target':req.target,'goal_mode':req.goalMode,'horizon':req.horizon},
                                    mode=req.taskSelectionMode)


def _task_manifest_fields(validation):
    """What a run records about its explicit task, from the validation record only."""
    entry,target=validation['entry'] or {},validation['target'] or {}
    return {'task_selection_mode':validation['mode'],'task':validation['task'],
            'scenario':validation.get('scenario'),'entry_assurance':entry.get('assurance'),
            'entry_evidence':entry.get('evidence'),'target_scope':target.get('target_scope'),
            'target_provenance':target.get('provenance'),
            'validation':{'valid':validation['valid'],'rejections':validation['rejections'],
                          'warnings':validation['warnings'],'claims':validation['claims']},
            'prescreen':validation['prescreen'],
            'selector_bypass_reason':f"explicit_task:{validation['mode']}"}
AUTO_PROCS={}
HEARTBEAT_DEFAULT_ALLOWANCE=120.0
# A stop that leaves a valid checkpoint and concludes nothing: the run is resumable, never failed and never completed.
RESUMABLE_ERROR_CODES=('paused','insufficient_disk','memory_pressure','checkpoint_write_failed','search_replay_failed')
AUTO_TIMEOUT_SECONDS=analysis_profiles.watchdog_seconds(analysis_profiles.resolve('standard'))
CANCEL_GRACE_SECONDS=60.0  # after a cancel request the worker may finish its current candidate, then it is killed
RECOVER_ON_STARTUP_ENV='RLADPATH_RECOVER_ON_STARTUP'


def _depth_fields(depth):
    """What a run records about its profile, so its deadline and watchdog never depend on later code or settings."""
    profile=analysis_profiles.resolve(depth)
    return {'analysis_depth':profile['depth'],'workflow_deadline_seconds':profile['workflow_deadline_seconds'],
            'commit_margin_seconds':profile['commit_margin_seconds'],
            'watchdog_seconds':analysis_profiles.watchdog_seconds(profile)}


def _strategy_fields(depth):
    """What an auto run records about its selection strategy. An exhaustive run has no absolute workflow deadline: the worker
    announces every attempt (heartbeat.json) and the watchdog supervises that attempt plus the commit margin."""
    profile=analysis_profiles.resolve(depth)
    return {'selection_strategy':candidate_universe.STRATEGY,'selector_version':candidate_universe.STRATEGY_VERSION,
            'candidate_universe_version':candidate_universe.UNIVERSE_VERSION,'no_absolute_deadline':True,
            'search_engine_version':resumable_search.ENGINE_VERSION,'checkpoint_schema':resumable_search.SCHEMA,'continuous_search':True,
            'slice_limits':profile['ladder'],'full_candidate_analysis':True,
            'analysis_stages':['reachability','routes','adaptive_gate','choke_points'],
            'commit_margin_seconds':profile['commit_margin_seconds'],'startup_grace_seconds':AUTO_TIMEOUT_SECONDS}


def _no_absolute_deadline(directory):
    return bool((_v2_read(Path(directory)/'manifest.json') or {}).get('no_absolute_deadline'))


def _watchdog_seconds_of(run_id):
    """The run's persisted watchdog (deadline + commit margin); a run that recorded none is a standard run."""
    manifest=_v2_read(AUTO_RUNS_DIR/run_id/'manifest.json') or {}
    value=manifest.get('watchdog_seconds')
    return float(value) if isinstance(value,(int,float)) and value>0 else AUTO_TIMEOUT_SECONDS


def _unified_directory(run_id):
    if not re.fullmatch('[0-9a-f]{32}',run_id):raise HTTPException(404,'Analysis not found')
    return UNIFIED_JOBS_DIR/run_id


def _auto_directory(run_id):
    if not re.fullmatch('[0-9a-f]{32}',run_id):raise HTTPException(404,'Analysis not found')
    return AUTO_RUNS_DIR/run_id


def _persist_terminal_error(directory,error):
    """Write a terminal verdict a reader inferred (crash/interruption) so it is not re-derived from memory."""
    try:
        if (directory/'error.json').is_file() or (directory/'result.json').is_file():return
        _write_json_atomic(directory/'error.json',error)
    except OSError:pass


def _seconds_since(timestamp):
    """Wall-clock seconds since an ISO timestamp the run itself recorded; None when it is missing or unreadable."""
    try:
        started=datetime.fromisoformat(str(timestamp))
        return round(max(0.0,(datetime.now(timezone.utc)-started).total_seconds()),1)
    except (TypeError,ValueError):
        return None


AUTO_WATCHDOG_INTERVAL=5.0
_AUTO_WATCHDOG={'thread':None}
_AUTO_WATCHDOG_LOCK=Lock()


def _iso_epoch(value):
    try:return datetime.fromisoformat(str(value)).timestamp()
    except (TypeError,ValueError):return None


def _absolute_deadline(directory):
    """(workflow_deadline_epoch, commit_margin_seconds) from what the run itself persisted, else None.

    The checkpoint's deadline_at wins; a run that has not written a checkpoint yet uses its manifest
    (started_at + workflow_deadline_seconds). A run with neither (an older artifact) has no absolute clock."""
    directory=Path(directory)
    manifest=_v2_read(directory/'manifest.json') or {}
    if manifest.get('no_absolute_deadline'):return None
    margin=manifest.get('commit_margin_seconds')
    if not isinstance(margin,(int,float)):margin=analysis_profiles.resolve('deep')['commit_margin_seconds'] if manifest.get('analysis_depth')=='deep' else None
    state,_=retry_checkpoint.read(directory/'checkpoint.json')
    if state is not None and margin is not None:return float(state['deadline_at']),float(margin)
    started,span=_iso_epoch(manifest.get('started_at')),manifest.get('workflow_deadline_seconds')
    if started is not None and isinstance(span,(int,float)) and margin is not None:return started+float(span),float(margin)
    return None


def _heartbeat_expired(directory,*,now_epoch=None):
    """(expired, explanation) for a run with no absolute deadline: the attempt the worker announced last must end within its own
    finite budget plus the commit margin. A heartbeat older than this worker's spawn is ignored; until the worker's first one, a startup
    grace measured from the spawn applies. Nothing here can lengthen a run: only a worker that keeps announcing new attempts survives."""
    directory=Path(directory)
    epoch=time() if now_epoch is None else now_epoch
    manifest=_v2_read(directory/'manifest.json') or {}
    margin=manifest.get('commit_margin_seconds') if isinstance(manifest.get('commit_margin_seconds'),(int,float)) else 60.0
    spawned=(_v2_read(directory/'worker.json') or {}).get('recorded_at_epoch')
    beat=_v2_read(directory/'heartbeat.json')
    due=beat.get('attempt_deadline_epoch') if isinstance(beat,dict) else None
    if isinstance(beat,dict) and not isinstance(due,(int,float)) and isinstance(beat.get('at'),(int,float)):
        due=float(beat['at'])+HEARTBEAT_DEFAULT_ALLOWANCE  # a beat from an older worker with no deadline: alive for a bounded time after ITS OWN timestamp
    fresh=isinstance(due,(int,float)) and (not isinstance(spawned,(int,float)) or float(beat.get('at') or 0)>=float(spawned))
    if fresh:
        allowance=float(beat.get('commit_margin_seconds',margin))
        return epoch>float(due)+allowance,(f'Một lượt kiểm tra vượt ngân sách đã công bố cộng {allowance:g} giây commit margin và đã bị dừng.')
    grace=float(manifest.get('startup_grace_seconds') or AUTO_TIMEOUT_SECONDS)
    base=float(spawned) if isinstance(spawned,(int,float)) else (_iso_epoch(manifest.get('started_at')) or epoch)
    return epoch>base+grace,f'Worker không công bố lượt kiểm tra nào trong {grace:g} giây khởi động và đã bị dừng.'


def _watchdog_expired(directory,began,*,now=None,now_epoch=None):
    """(expired, explanation). Absolute persisted deadline + commit margin when the run has one, so a resumed or
    adopted worker is never given a fresh window; the Popen start time only for artifacts without an absolute clock."""
    if _no_absolute_deadline(directory):return _heartbeat_expired(directory,now_epoch=now_epoch)
    absolute=_absolute_deadline(directory)
    if absolute is not None:
        deadline,margin=absolute
        return (time() if now_epoch is None else now_epoch)>deadline+margin,(
            f'Phân tích vượt thời hạn đã lưu cộng {margin:g} giây commit margin và đã bị dừng.')
    limit=_watchdog_seconds_of(directory.name)
    return (perf_counter() if now is None else now)-began>limit,f'Phân tích vượt giới hạn {limit:g} giây và đã bị dừng.'


def _enforce_auto_timeout(run_id,*,now=None,now_epoch=None):
    """Kill an auto worker that outlived its watchdog and persist the verdict atomically.

    The watchdog is the run's persisted workflow deadline plus its commit margin (see _watchdog_expired).
    Independent of polling: the watchdog thread calls this too. The kill happens first and the verdict is written
    only afterwards, so a worker that managed to commit result.json keeps it (no error.json over a result).
    Returns 'killed' or None."""
    with V2_LOCK:entry=AUTO_PROCS.get(run_id)
    if entry is None:return None
    process,began=entry
    if process.poll() is not None:return None
    expired,message=_watchdog_expired(AUTO_RUNS_DIR/run_id,began,now=now,now_epoch=now_epoch)
    if not expired:return None
    process.kill()
    try:process.wait(timeout=10)
    except subprocess.TimeoutExpired:pass
    _persist_terminal_error(AUTO_RUNS_DIR/run_id,{'code':'timeout','http':504,'message':message})
    return 'killed'


def _write_worker_record(directory,process):
    """Remember which OS process serves this run (pid + start token) so a later API process can recognise it, and
    never act on a pid that has since been recycled by something else."""
    pid=getattr(process,'pid',None)
    if not isinstance(pid,int):return
    try:_write_json_atomic(directory/'worker.json',{'pid':pid,'start_token':process_start_token(pid),
                                                    'recorded_at_epoch':time()})
    except OSError:pass


def _owned_worker_pid(directory):
    """The recorded pid when it is alive AND still the same process; otherwise None. Never raises."""
    record=_v2_read(directory/'worker.json') or {}
    pid,token=record.get('pid'),record.get('start_token')
    if not isinstance(pid,int) or token is None:return None
    return pid if process_start_token(pid)==token else None


def _kill_owned_worker(directory):
    """Terminate the run's own worker, only if the recorded identity still matches. True when something was killed."""
    pid=_owned_worker_pid(directory)
    if pid is None:return False
    token=process_start_token(pid)
    try:os.kill(pid,signal.SIGTERM)
    except OSError:return False
    deadline=perf_counter()+10
    while perf_counter()<deadline:  # confirm it is really gone before anyone records a verdict
        if process_start_token(pid)!=token:return True
        sleep(0.05)
    return False


def _worker_alive(run_id):
    """A live Popen this API started, else a verified orphan from an earlier API process. (alive, popen_or_None)"""
    entry=AUTO_PROCS.get(run_id)  # lock-free read: supervision must never wait on V2_LOCK
    if entry is not None and entry[0].poll() is None:return True,entry[0]
    return (_owned_worker_pid(AUTO_RUNS_DIR/run_id) is not None),None


def _request_cancel(run_id):
    """Ask a live auto worker to stop. Cooperative, durable and idempotent: the marker carries its own timestamp
    and the first request's timestamp is never replaced."""
    directory=AUTO_RUNS_DIR/run_id
    alive,_=_worker_alive(run_id)
    marker=directory/'cancel.requested'
    if (directory/'result.json').is_file() or (not alive and not marker.is_file()):raise HTTPException(409,'Phân tích không còn chạy để hủy.')
    if not marker.is_file():
        now=time()
        _write_json_atomic(marker,{'requested_at_epoch':now,'requested_at':datetime.fromtimestamp(now,timezone.utc).isoformat()})


def _cancel_epoch(marker):
    """When cancel was requested, from the marker itself (file time for a marker written without one)."""
    record=_v2_read(marker) or {}
    value=record.get('requested_at_epoch')
    if isinstance(value,(int,float)):return float(value)
    try:return marker.stat().st_mtime
    except OSError:return time()


def _enforce_auto_cancel(run_id,*,now=None):
    """Kill a worker that ignored a cancel request for CANCEL_GRACE_SECONDS, measured from the persisted request time
    (so an API restart neither forgets nor restarts the grace period). `now` is wall-clock epoch seconds.
    A committed result.json always wins and is never overwritten."""
    directory=AUTO_RUNS_DIR/run_id
    marker=directory/'cancel.requested'
    if not marker.is_file() or (directory/'result.json').is_file():return None
    alive,process=_worker_alive(run_id)
    if not alive:return None
    if (time() if now is None else now)-_cancel_epoch(marker)<=CANCEL_GRACE_SECONDS:return None
    if process is not None:
        process.kill()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:pass
    elif not _kill_owned_worker(directory):return None
    _persist_terminal_error(directory,{'code':'cancelled','http':409,'message':'Phân tích đã bị hủy theo yêu cầu.'})
    return 'killed'


_ORPHANS=set()
_ORPHAN_LOCK=Lock()  # guards only the id set; never held while reading artifacts or killing anything


def _register_orphan(run_id):
    with _ORPHAN_LOCK:_ORPHANS.add(run_id)


def _drop_orphan(run_id):
    with _ORPHAN_LOCK:_ORPHANS.discard(run_id)


def _orphan_ids():
    with _ORPHAN_LOCK:return sorted(_ORPHANS)


def _supervise_orphan(run_id,*,now_epoch=None):
    """One bounded, idempotent supervision step for a worker an earlier API process started.

    Acts only when worker.json still names a live process with the recorded start token; anything else is dropped
    without touching any process. Order: committed result/error -> identity -> cancel grace (persisted timestamp) ->
    persisted deadline + margin. The kill is confirmed before a verdict is written, and a result always wins.
    Returns 'done' | 'gone' | 'killed' | None (still supervised)."""
    directory=AUTO_RUNS_DIR/run_id
    if (directory/'result.json').is_file() or (directory/'error.json').is_file():
        _drop_orphan(run_id);return 'done'
    if _owned_worker_pid(directory) is None:
        _drop_orphan(run_id);return 'gone'
    marker=directory/'cancel.requested'
    now=time() if now_epoch is None else now_epoch
    cancelling=marker.is_file() and now-_cancel_epoch(marker)>CANCEL_GRACE_SECONDS
    expired=False
    if not cancelling:
        expired,message=_watchdog_expired(directory,perf_counter(),now_epoch=now)
        absolute=_absolute_deadline(directory)
        if absolute is None and not _no_absolute_deadline(directory):  # older artifact: the manifest start time is the only clock there is
            expired=(_seconds_since((_v2_read(directory/'manifest.json') or {}).get('started_at')) or 0)>_watchdog_seconds_of(run_id)
            message=f'Phân tích vượt giới hạn {_watchdog_seconds_of(run_id):g} giây và đã bị dừng.'
    if not (cancelling or expired):return None
    if (directory/'result.json').is_file():
        _drop_orphan(run_id);return 'done'
    if not _kill_owned_worker(directory):
        if _owned_worker_pid(directory) is None:_drop_orphan(run_id)
        return None
    if cancelling:_persist_terminal_error(directory,{'code':'cancelled','http':409,'message':'Phân tích đã bị hủy theo yêu cầu.'})
    else:_persist_terminal_error(directory,{'code':'timeout','http':504,'message':message})
    _drop_orphan(run_id)
    return 'killed'


def _supervise_orphans():
    """Every registered orphan, one step each. No V2_LOCK: ids come from the small registry lock only."""
    for run_id in _orphan_ids():
        try:_supervise_orphan(run_id)
        except Exception:pass  # noqa: BLE001 - one bad run must not stop the others


def classify_run(directory):
    """What happened to an auto run, from its artifacts only: completed | cancelled | running | running_orphan |
    resumable | fingerprint_mismatch | deadline_exhausted | crashed_unrecoverable. Never starts or kills anything."""
    directory=Path(directory)
    if (directory/'result.json').is_file():return {'classification':'completed'}
    error=_v2_read(directory/'error.json') or {}
    code=error.get('code')
    marker=(directory/'cancel.requested').is_file()
    if code=='cancelled':return {'classification':'cancelled','reason':'cancel_requested'}
    if code=='fingerprint_mismatch':return {'classification':'fingerprint_mismatch','fields':error.get('fields')}
    if code=='deadline_exhausted':return {'classification':'deadline_exhausted','reason':'deadline'}
    # A cancel marker is terminal only once the worker is gone: until then the run is still consuming resources.
    entry=AUTO_PROCS.get(directory.name)  # no V2_LOCK: resume_auto_run calls this while already holding it
    if entry is not None and entry[0].poll() is None:return {'classification':'cancelling' if marker else 'running'}
    if _owned_worker_pid(directory) is not None:return {'classification':'cancelling_orphan' if marker else 'running_orphan'}
    if marker:return {'classification':'cancelled','reason':'cancel_requested'}
    state,problem=retry_checkpoint.read(directory/'checkpoint.json')
    if problem=='missing':return {'classification':'crashed_unrecoverable','reason':'no_checkpoint'}
    if problem:return {'classification':'crashed_unrecoverable','reason':f'checkpoint_{problem}'}
    extra=state.get('extra') or {}
    open_ended=state.get('deadline_at') is None
    remaining=float('inf') if open_ended else state['deadline_at']-time()
    base={'checkpoint_at':state.get('saved_at'),'deadline_at':state.get('deadline_at'),'resume_count':state.get('resume_count',0),
          'attempts_committed':extra.get('attempts_committed',len(state.get('attempts') or [])),
          'remaining_seconds':None if open_ended else round(max(0.0,remaining),1),'no_absolute_deadline':open_ended,
          **({'selection_strategy':extra.get('strategy'),'stop_reason':extra.get('stop_reason')} if open_ended else {})}
    if remaining<=0:return {'classification':'deadline_exhausted','reason':'deadline',**base}
    if code not in (None,'worker_crashed','interrupted',*RESUMABLE_ERROR_CODES):return {'classification':'crashed_unrecoverable','reason':f'error_{code}',**base}
    return {'classification':'resumable',**base}


def recover_runs_one(directory):
    """Persist the certain terminal verdict of one run (cancelled / deadline) without touching any process."""
    found=classify_run(directory)
    if found['classification']=='cancelled':
        _persist_terminal_error(directory,{'code':'cancelled','http':409,'message':'Phân tích đã bị hủy theo yêu cầu.'})
    elif found['classification']=='deadline_exhausted':
        _persist_terminal_error(directory,{'code':'deadline_exhausted','http':504,'stop_reason':'deadline',
            'message':'Hết thời hạn của phân tích; kết quả tới đây là chưa kết luận (stop_reason=deadline).'})
    return found


def recover_runs():
    """After an API restart: classify every unfinished run and persist what is certain. A resumable run is left
    resumable and nothing is started, killed or retried here."""
    done={}
    if not AUTO_RUNS_DIR.is_dir():return done
    for directory in sorted(AUTO_RUNS_DIR.iterdir()):
        if not directory.is_dir() or not (directory/'manifest.json').is_file():continue
        found=classify_run(directory)
        kind=found['classification']
        if kind in ('completed','running','cancelling'):continue
        if kind in ('running_orphan','cancelling_orphan'):
            _register_orphan(directory.name)  # supervised by the watchdog; nothing is persisted while it still runs
            try:_write_json_atomic(directory/'recovery.json',{**found,'classified_at_epoch':time()})
            except OSError:pass
            done[directory.name]=found
            continue
        if kind=='cancelled':_persist_terminal_error(directory,{'code':'cancelled','http':409,'message':'Phân tích đã bị hủy theo yêu cầu.'})
        elif kind=='deadline_exhausted':_persist_terminal_error(directory,{'code':'deadline_exhausted','http':504,'stop_reason':'deadline',
            'message':'Hết thời hạn của phân tích; kết quả tới đây là chưa kết luận (stop_reason=deadline).'})
        elif kind=='crashed_unrecoverable':_persist_terminal_error(directory,{'code':'interrupted','http':500,
            'message':'Worker không còn chạy và không để lại kết quả (API đã khởi động lại?).','recovery_reason':found.get('reason')})
        try:_write_json_atomic(directory/'recovery.json',{**found,'classified_at_epoch':time()})
        except OSError:pass
        done[directory.name]=found
    return done


def resume_auto_run(run_id):
    """Explicitly resume one run from its checkpoint. Only a `resumable` run qualifies; a cancelled, completed,
    expired or unrecoverable run is refused. The persisted deadline is kept (a resume never buys more time)."""
    directory=_auto_directory(run_id)
    if not (directory/'manifest.json').is_file():raise HTTPException(404,'Analysis not found')
    with V2_LOCK:
        _assert_idle_locked()
        found=classify_run(directory)
        if found['classification']!='resumable':
            raise HTTPException(409,{'message':'Run này không thể tiếp tục.','classification':found['classification'],'reason':found.get('reason')})
        request=_v2_read(directory/'request.json')
        if request is None:raise HTTPException(409,'Không còn request.json của run này.')
        error=directory/'error.json'
        if error.is_file():error.replace(directory/'error.previous.json')  # a crash record is history, not a verdict
        return_payload={**request,'resume':True}
        _spawn_auto_worker_locked(run_id,directory,return_payload)
    return _auto_row(directory)


def _auto_watchdog_loop():
    while True:
        sleep(AUTO_WATCHDOG_INTERVAL)
        _watchdog_tick()


def _watchdog_tick():
    _supervise_orphans()  # first, and without V2_LOCK: an adopted worker must be supervised even if the lock is busy
    with V2_LOCK:
        auto_ids=list(AUTO_PROCS)
        manual_ids=list(UNIFIED_PROCS)
    for ids,supervise in ((auto_ids,_enforce_auto_timeout),(auto_ids,_enforce_auto_cancel),(manual_ids,_supervise_manual)):
        for run_id in ids:
            try:supervise(run_id)
            except Exception:pass  # noqa: BLE001 - keep supervising other owned workers


def _supervise_manual_locked(run_id,*,now=None):
    """Caller owns V2_LOCK. Persist before reaping; only kill the registered Popen.

    Wait for exit before persisting timeout: an atomically committed result wins the kill race.
    If kill/wait fails, retain the registration for the next supervising tick.
    """
    entry=UNIFIED_PROCS.get(run_id)
    if entry is None:return
    process,began=entry
    directory=UNIFIED_JOBS_DIR/run_id
    code=process.poll()
    expired=(perf_counter() if now is None else now)-began>UNIFIED_TIMEOUT_SECONDS
    if code is None and not expired:return
    if code is None:
        process.kill()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:return
        error={'code':'timeout','http':504,'message':f'Phân tích vượt giới hạn {UNIFIED_TIMEOUT_SECONDS} giây và đã bị dừng.'}
    else:
        error={'code':'worker_crashed','http':500,'message':f'Worker kết thúc với mã {code} mà không để lại kết quả.'}
    _persist_terminal_error(directory,error)
    UNIFIED_PROCS.pop(run_id,None)


def _supervise_manual(run_id,*,now=None):
    with V2_LOCK:_supervise_manual_locked(run_id,now=now)


def _ensure_auto_watchdog():
    """Start the single supervising thread once. Safe to call while holding V2_LOCK (it never takes it)."""
    with _AUTO_WATCHDOG_LOCK:
        thread=_AUTO_WATCHDOG['thread']
        if thread is None or not thread.is_alive():
            thread=Thread(target=_auto_watchdog_loop,name='rladpath-auto-watchdog',daemon=True)
            thread.start();_AUTO_WATCHDOG['thread']=thread


def _task_status(result,selection=None):
    """`selected` | `not_selected` | `legacy_unknown`, from explicit evidence only."""
    if not result:return None
    if result.get('task_status') in ('selected','not_selected'):return result['task_status']
    if result.get('diagnostic_candidate'):return 'not_selected'
    receipt=result.get('task_selection') or selection or {}
    if 'selected' in receipt:return 'selected' if receipt['selected'] else 'not_selected'
    mode=(result.get('workflow') or {}).get('mode')
    if mode=='manual':return 'selected'  # a pair the user specified is the task
    if result.get('analysis_level') not in ('inconclusive','unreachable') and (result.get('dataset') or {}).get('entry'):
        return 'selected'
    return 'legacy_unknown'


def _auto_row(directory,*,include_result=False):
    """One auto workflow run, read from its artifacts only. Never recomputes and never retrains."""
    manifest=_v2_read(directory/'manifest.json')
    if manifest is None:return None
    run_id=directory.name
    progress=_v2_read(directory/'progress.json') or {}
    result=_v2_read(directory/'result.json');error=_v2_read(directory/'error.json')
    with V2_LOCK:entry=AUTO_PROCS.get(run_id)
    if result is not None:status='completed'
    elif error is not None:status='resumable' if error.get('code') in RESUMABLE_ERROR_CODES else 'failed'
    elif entry is not None and entry[0].poll() is None:
        status='running'
        if _enforce_auto_timeout(run_id)=='killed':
            # Re-read after the kill: a result committed in the last moment wins over the timeout verdict.
            result=_v2_read(directory/'result.json');error=_v2_read(directory/'error.json')
            status='completed' if result is not None else 'failed'
    elif entry is not None:
        status='failed'
        if error is None:
            log=directory/'worker.log'
            tail=log.read_text(encoding='utf-8',errors='replace')[-400:] if log.is_file() else ''
            error={'code':'worker_crashed','http':500,
                   'message':f'Worker kết thúc mà không để lại kết quả. {tail}'}
            _persist_terminal_error(directory,error)  # the verdict must survive an API restart
    elif classify_run(directory)['classification'] in ('running_orphan','cancelling_orphan','resumable','cancelled','deadline_exhausted'):
        kind=classify_run(directory)['classification']
        if kind in ('running_orphan','cancelling_orphan'):
            status='running'
            _register_orphan(run_id)
            if _supervise_orphan(run_id)=='killed':status='failed'
        elif kind=='resumable':status='resumable'
        else:
            recover_runs_one(directory)
            status='failed'
        error=_v2_read(directory/'error.json') or error
    else:
        stale=datetime.now().timestamp()-directory.stat().st_mtime>_watchdog_seconds_of(run_id)+15
        status='interrupted' if stale else 'running'
        if stale and error is None:
            error={'code':'interrupted','http':500,
                   'message':'Worker không còn chạy và không để lại kết quả (API đã khởi động lại?).'}
            _persist_terminal_error(directory,error)
    if status in ('completed','failed','interrupted'):
        with V2_LOCK:popped=AUTO_PROCS.pop(run_id,None)
        if popped is not None:
            try:popped[0].wait(timeout=5)
            except subprocess.TimeoutExpired:pass
    selection=_v2_read(directory/'task_selection.json') or {}
    task_status=_task_status(result,selection)
    # Only a receipt (or an explicit marker) can say "no task was selected"; the level alone never does. A legacy
    # result without that evidence keeps what it stored and is flagged `legacy_unknown` (artifact is never rewritten).
    no_task=task_status=='not_selected'
    chosen={} if no_task else (result or {}).get('dataset') or (selection.get('selected') or {}) or {
        'entry':(manifest.get('task') or {}).get('entry'),'target':(manifest.get('task') or {}).get('target'),
        'goal_mode':(manifest.get('task') or {}).get('goal_mode'),'horizon':(manifest.get('task') or {}).get('horizon')}
    diagnostic=((result or {}).get('diagnostic_candidate') or (result or {}).get('dataset')) if no_task else None
    stored_chokes=len((result or {}).get('choke_points') or []) if result else None
    unverified=no_task or (task_status=='legacy_unknown' and (result or {}).get('analysis_level')=='inconclusive')         or ((result or {}).get('analysis_level')=='inconclusive' and not stored_chokes)
    methods=(result or {}).get('methods') or {}
    finished=datetime.fromtimestamp(directory.stat().st_mtime,timezone.utc).isoformat()
    row={'runId':run_id,'contractVersion':UNIFIED_CONTRACT,'mode':'auto',
         'datasetId':manifest.get('dataset_id'),'datasetReused':bool(manifest.get('dataset_reused')),
         'sourceFilename':manifest.get('source_filename'),'sourceZipSha256':manifest.get('source_zip_sha256'),
         'parentRunId':manifest.get('parent_run_id'),
         'entry':chosen.get('entry'),'target':chosen.get('target'),
         'entryName':chosen.get('entry_name'),'targetName':chosen.get('target_name'),
         'goalMode':chosen.get('goal_mode'),'horizon':chosen.get('horizon'),
         'status':status,'phase':progress.get('stage') or manifest.get('stage') or 'receiving_zip',
         'label':progress.get('label'),'fraction':progress.get('fraction',0.0),
         'progress':progress or None,'startedAt':manifest.get('started_at'),'finishedAt':finished,
         'elapsedSeconds':(result or {}).get('workflow',{}).get('elapsed_seconds')
                          if result is not None else _seconds_since(manifest.get('started_at')) if status=='running' else None,
         'timeoutSeconds':_watchdog_seconds_of(run_id),
         'analysisDepth':manifest.get('analysis_depth') or 'standard',
         'taskSelectionMode':manifest.get('task_selection_mode') or 'auto',
         'cancelRequested':(directory/'cancel.requested').is_file(),
         'selectionStrategy':manifest.get('selection_strategy'),'selectorVersion':manifest.get('selector_version'),
         'noAbsoluteDeadline':bool(manifest.get('no_absolute_deadline')),
         'surveyCoverage':((selection.get('coverage') or {}).get('exhaustive')
                           or (_v2_read(directory/'exhaustive_progress.json') or {}).get('coverage')) if manifest.get('selection_strategy') else None,
         'surveyProgress':_v2_read(directory/'exhaustive_progress.json') if manifest.get('selection_strategy') else None,
         'recovery':classify_run(directory),
         'retryProgress':_v2_read(directory/'retry_progress.json'),
         'analysisLevel':(result or {}).get('analysis_level'),
         'comparisonStatus':(result or {}).get('comparison_status'),
         'taskStatus':task_status if result else None,
         'evidenceLevel':(result or {}).get('evidence_level'),
         'selectionScope':selection.get('selection_scope') if selection else None,
         'selectionStopReason':selection.get('stop_reason') if selection else None,
         'selectionInconclusivePairs':selection.get('inconclusive_pairs') if selection else None,
         'selectionNotEvaluatedPairs':selection.get('not_evaluated_pairs') if selection else None,
         'selectionUnvisitedPairs':selection.get('unvisited_pairs') if selection else None,
         'chokePointCount':None if unverified else stored_chokes,
         'diagnosticCandidate':{k:diagnostic.get(k) for k in ('entry','entry_name','target','target_name')} if diagnostic else None,
         'qOverDp':(methods.get('q_learning') or {}).get('qOverDp'),
         'winTieLoss':(result or {}).get('win_tie_loss')}
    if error is not None and error.get('code') in RESUMABLE_ERROR_CODES:row['pauseReason']={k:error.get(k) for k in ('code','message')}
    elif error is not None:row['error']={k:error.get(k) for k in ('code','message')}
    if include_result and result is not None:row['result']=result
    return row


def unified_status(run_id):
    auto=_auto_directory(run_id)
    if (auto/'manifest.json').is_file():  # an auto workflow run; manual runs keep the shape below unchanged
        return _auto_row(auto,include_result=True)
    directory=_unified_directory(run_id)
    request=_v2_read(directory/'request.json')
    if request is None or 'taskId' in request:raise HTTPException(404,'Analysis not found')  # a V2.2_CONTROLLED/APPLIED job, not unified
    base={'runId':run_id,'contractVersion':UNIFIED_CONTRACT,'mode':'manual','datasetId':request['datasetId'],
          'entry':request.get('entry'),'target':request.get('target'),'timeoutSeconds':UNIFIED_TIMEOUT_SECONDS}

    _supervise_manual(run_id)
    result=_v2_read(directory/'result.json')
    if result is not None:
        return {**base,'status':'completed','progress':{'stage':'completed','phase':'Hoàn tất','label':'Hoàn tất','fraction':1.0},'result':result}
    error=_v2_read(directory/'error.json')
    if error is not None:
        return {**base,'status':'interrupted' if error.get('code')=='interrupted' else 'failed',
                'error':{k:error[k] for k in ('code','message')}}
    with V2_LOCK:entry=UNIFIED_PROCS.get(run_id)
    progress=_v2_read(directory/'progress.json') or {'phase':'Đang khởi động','fraction':0.0}
    if entry is None:
        age=_seconds_since(request.get('startedAt'))
        if age is None:age=datetime.now().timestamp()-directory.stat().st_mtime
        if age>UNIFIED_TIMEOUT_SECONDS+15:
            error={'code':'interrupted','message':'Không còn worker được API theo dõi và không có kết quả sau thời hạn.'}
            _persist_terminal_error(directory,error)
            result=_v2_read(directory/'result.json')
            if result is not None:return {**base,'status':'completed','result':result}
            return {**base,'status':'interrupted','error':error}
        return {**base,'status':'running','progress':progress}
    process,began=entry
    code=process.poll();elapsed=perf_counter()-began
    if code is None:return {**base,'status':'running','progress':progress,'elapsedSeconds':round(elapsed,1)}
    _supervise_manual(run_id)
    result=_v2_read(directory/'result.json');error=_v2_read(directory/'error.json')
    if result is not None:return {**base,'status':'completed','progress':{'phase':'Hoàn tất','fraction':1.0},'result':result}
    if error is not None:return {**base,'status':'failed','error':{k:error[k] for k in ('code','message')}}
    log=directory/'worker.log'
    tail=log.read_text(encoding='utf-8',errors='replace')[-400:] if log.is_file() else ''
    error={'code':'worker_crashed','message':f'Worker kết thúc với mã {code} và không để lại kết quả. {tail}'}
    _persist_terminal_error(directory,error)
    return {**base,'status':'failed','error':error}


@app.post('/api/analysis',status_code=202)
def unified_analyze(req:UnifiedAnalyzeRequest):
    """RL_ADPATH_V2_2_UNIFIED: enumerate -> counterfactual choke-point ground truth -> adaptive gate -> choose
    analysis_level -> optional method comparison. Output goes to outputs/v2_2/api_jobs/<run_id>/ only (shared with
    the legacy V2.2 endpoints, distinguished by the absence of 'taskId' in request.json)."""
    _,path,_,graph,_=model(req.datasetId)
    if req.entry not in graph or req.target not in graph:raise HTTPException(422,'Entry hoặc target không thuộc graph của dataset này')
    if req.entry==req.target:raise HTTPException(422,'Entry và target phải khác nhau')
    with V2_LOCK:
        _assert_idle_locked()
        run_id=uuid.uuid4().hex
        directory=_unified_directory(run_id);directory.mkdir(parents=True)
        payload={'datasetId':req.datasetId,'entry':req.entry,'target':req.target,'goalMode':req.goalMode,
                 'horizon':req.horizon,'configPath':str(path),'root':str(ROOT),
                 'startedAt':datetime.now(timezone.utc).isoformat()}
        (directory/'request.json').write_text(json.dumps(payload),encoding='utf-8')
        env={**os.environ,'PYTHONPATH':str(CODE_ROOT/'src')+os.pathsep+os.environ.get('PYTHONPATH','')}
        try:
            with (directory/'worker.log').open('wb') as log:
                process=subprocess.Popen([sys.executable,'-m','rladpath.experiment_v2.unified_v22',str(directory/'request.json'),str(directory)],
                                         cwd=str(CODE_ROOT),env=env,stdout=log,stderr=subprocess.STDOUT)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            _persist_admission_failure(directory,'worker_spawn_failed',500,f'{type(error).__name__}: {error}')
            raise HTTPException(500,'Không khởi chạy được worker phân tích; xem lịch sử để kiểm tra.') from error
        UNIFIED_PROCS[run_id]=(process,perf_counter())
        _ensure_auto_watchdog()
    deadline=perf_counter()+req.waitSeconds
    while req.waitSeconds and perf_counter()<deadline and process.poll() is None:sleep(.05)
    return unified_status(run_id)


@app.get('/api/analysis/history')
def unified_history(limit:int=20):
    """History of every unified run --- auto workflow and manual --- newest first, read from artifacts only.

    An auto run appears from the moment its directory exists, so an upload is visible while it is still
    importing or training. Opening a past run never retrains or recomputes it."""
    cap=max(1,min(limit,100))
    rows=[]
    if AUTO_RUNS_DIR.is_dir():
        for directory in sorted((d for d in AUTO_RUNS_DIR.iterdir() if d.is_dir()),key=lambda d:d.stat().st_mtime,reverse=True):
            if (directory/'history_tombstone.json').is_file():continue
            row=_auto_row(directory)
            if row is not None:rows.append(row)
    if UNIFIED_JOBS_DIR.is_dir():
        for directory in sorted((d for d in UNIFIED_JOBS_DIR.iterdir() if d.is_dir()),key=lambda d:d.stat().st_mtime,reverse=True):
            if (directory/'history_tombstone.json').is_file():continue
            request=_v2_read(directory/'request.json')
            if request is None or 'taskId' in request:continue  # a V2.2_CONTROLLED/APPLIED job, not unified
            lifecycle=unified_status(directory.name)
            result=_v2_read(directory/'result.json');error=_v2_read(directory/'error.json')
            dataset_view=(result or {}).get('dataset') or {}  # names are already resolved once in result.json; never reloaded/recomputed here
            progress=_v2_read(directory/'progress.json') or {}
            rows.append({'runId':directory.name,'contractVersion':UNIFIED_CONTRACT,'mode':'manual',
                         'datasetId':request['datasetId'],'datasetReused':None,'sourceFilename':None,
                         'sourceZipSha256':None,'parentRunId':None,
                         'entry':request.get('entry'),'target':request.get('target'),
                         'entryName':dataset_view.get('entry_name'),'targetName':dataset_view.get('target_name'),
                         'goalMode':request.get('goalMode'),'horizon':request.get('horizon'),
                         'status':lifecycle['status'],
                         'phase':progress.get('stage') or progress.get('phase') or 'running','label':progress.get('label') or progress.get('phase'),
                         'fraction':progress.get('fraction',0.0),
                         'startedAt':request.get('startedAt'),
                         'finishedAt':datetime.fromtimestamp(directory.stat().st_mtime,timezone.utc).isoformat(),
                         'elapsedSeconds':None,
                         'analysisLevel':(result or {}).get('analysis_level'),
                         'comparisonStatus':(result or {}).get('comparison_status'),
                         'taskStatus':'selected',
                         'chokePointCount':(len(result.get('choke_points') or [])
                                            if result and result.get('ground_truth_status')=='complete' else None),
                         'qOverDp':(((result or {}).get('methods') or {}).get('q_learning') or {}).get('qOverDp'),
                         'winTieLoss':(result or {}).get('win_tie_loss'),
                         **({'error':{k:error.get(k) for k in ('code','message')}} if error else {})})
    rows.sort(key=lambda row:row['finishedAt'] or '',reverse=True)
    return {'contractVersion':UNIFIED_CONTRACT,'runs':rows[:cap]}


def _spawn_auto_worker_locked(run_id,directory,payload):
    """Spawn the worker and register it. THE CALLER MUST ALREADY HOLD V2_LOCK; this never takes a lock itself.

    Keeping the Popen inside the caller's critical section is what makes admission atomic: there is no window
    between the busy check and the process becoming visible in AUTO_PROCS."""
    (directory/'request.json').write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    try:(directory/'heartbeat.json').unlink()
    except OSError:pass
    env={**os.environ,'PYTHONPATH':str(CODE_ROOT/'src')+os.pathsep+os.environ.get('PYTHONPATH','')}
    log=(directory/'worker.log').open('wb')
    try:
        process=subprocess.Popen([sys.executable,'-m','rladpath.experiment_v2.auto_analysis',
                                  str(directory/'request.json'),str(directory)],
                                 cwd=str(CODE_ROOT),env=env,stdout=log,stderr=subprocess.STDOUT)
    finally:log.close()
    AUTO_PROCS[run_id]=(process,perf_counter())
    _write_worker_record(directory,process)
    _ensure_auto_watchdog()  # the timeout must hold even if no browser ever polls this run
    return process


def start_auto_run(run_id,directory,payload,*,prepare=None):
    """The one place an auto run is admitted: busy check, run creation, spawn and registration under a single
    hold of V2_LOCK, so two concurrent requests can never both be accepted.

    `prepare()` creates the run directory/manifest inside the critical section for callers that have not created
    it yet (the upload flow already has a directory, because history must show the run from the first byte).
    A refusal or a spawn failure rolls the reservation back and persists error.json, so a run never reads as
    `running` without a worker behind it.
    """
    try:
        with V2_LOCK:
            _assert_idle_locked()
            if prepare is not None:prepare()
            return _spawn_auto_worker_locked(run_id,directory,payload)
    except HTTPException as refusal:
        _persist_admission_failure(directory,'admission_refused',refusal.status_code,str(refusal.detail))
        raise
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        with V2_LOCK:AUTO_PROCS.pop(run_id,None)
        _persist_admission_failure(directory,'worker_spawn_failed',500,f'{type(error).__name__}: {error}')
        raise HTTPException(500,f'Không khởi chạy được worker phân tích: {type(error).__name__}: {error}') from error


def _persist_admission_failure(directory,code,http,message):
    """Record why a run never started, but only when its directory exists and nothing was written yet."""
    try:
        if not directory.is_dir() or (directory/'error.json').is_file() or (directory/'result.json').is_file():return
        _write_json_atomic(directory/'error.json',{'code':code,'http':http,'message':message[:1000]})
    except OSError:pass


def _write_manifest(directory,manifest):
    (directory/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')


def _write_json_atomic(path, payload):
    """Publish a small JSON control record without exposing a partial file to readers."""
    temporary=path.with_name(path.name+'.tmp')
    temporary.write_text(json.dumps(payload,indent=2,ensure_ascii=False),encoding='utf-8')
    temporary.replace(path)


def _assert_idle_locked():
    """One RL analysis at a time across every API family. THE CALLER MUST ALREADY HOLD V2_LOCK.

    Raises 429 while any family still has a live worker, and reaps the finished ones it walks past."""
    for run_id in list(UNIFIED_PROCS):
        if UNIFIED_PROCS[run_id][0].poll() is not None:
            _supervise_manual_locked(run_id)
    for procs in (V2_PROCS,V22_PROCS,UNIFIED_PROCS,AUTO_PROCS):
        for job_id,(process,_) in list(procs.items()):
            if process.poll() is None:
                raise HTTPException(429,{'message':'Đang có một phân tích RL khác chạy; chờ nó xong rồi thử lại','jobId':job_id})
            procs.pop(job_id,None)


@app.post('/api/analysis/auto',status_code=202)
def auto_analysis_dataset(req:AutoDatasetAnalysisRequest):
    """Start the existing auto workflow for a registered dataset without re-uploading or importing it."""
    registered,path=get_dataset_config(req.datasetId)
    loaded,_,manifest,_,_=model(req.datasetId)  # load graph/backing now; fail before a run directory is created
    registered={**registered,**loaded}
    explicit=req.taskSelectionMode!='auto'
    validation=None
    if explicit:  # refused before any run directory exists; the old auto path below is untouched
        validation=_validated_task(req.datasetId,req)
        if not validation['valid']:
            raise HTTPException(422,{'message':'Task không hợp lệ: '+', '.join(validation['rejections']),
                                     'code':'task_validation_failed','rejections':validation['rejections'],
                                     'validation':validation})
    imported=upload_record(registered) or {}
    integrity=manifest.get('integrity') or {}
    source_filename=imported.get('sourceZipName') or integrity.get('source_zip_name')
    source_sha256=imported.get('sha256') or integrity.get('source_zip_sha256')
    run_id=uuid.uuid4().hex
    directory=_auto_directory(run_id)

    def prepare():
        directory.mkdir(parents=True)
        _write_manifest(directory,{'run_id':run_id,'contract_version':UNIFIED_CONTRACT,
                                   'workflow_version':'auto-analysis-workflow-v1','mode':'auto',
                                   'source_filename':source_filename,'source_zip_sha256':source_sha256,
                                   'dataset_id':req.datasetId,'dataset_reused':True,'parent_run_id':None,
                                   **(_depth_fields(req.analysisDepth) if req.analysisDepth!='standard' else {}),
                                   **({} if explicit else _strategy_fields(req.analysisDepth)),
                                   **(_task_manifest_fields(validation) if explicit else {}),
                                   'stage':REGISTERED_FIRST_STAGE,'workflow':REGISTERED_WORKFLOW,
                                   'started_at':datetime.now(timezone.utc).isoformat()})
        _write_json_atomic(directory/'progress.json',
                           {'stage':REGISTERED_FIRST_STAGE,'label':STAGE_LABELS[REGISTERED_FIRST_STAGE],
                            'fraction':REGISTERED_STAGE_FRACTION[REGISTERED_FIRST_STAGE],
                            'detail':{'dataset_id':req.datasetId},'workflow':'registered_dataset'})

    start_auto_run(run_id,directory,{'datasetId':req.datasetId,'configPath':str(path),'root':str(ROOT),
                                     'sourceFilename':source_filename,'sourceZipSha256':source_sha256,
                                     'datasetReused':True,'parentRunId':None,'workflow':'registered_dataset',
                                     **({'analysisDepth':req.analysisDepth} if req.analysisDepth!='standard' else {}),
                                     **({} if explicit else {'selectionStrategy':candidate_universe.STRATEGY}),
                                     **({'taskSelectionMode':req.taskSelectionMode,
                                         'task':{'entry':validation['task']['entry'],'target':validation['task']['target'],
                                                 'goalMode':validation['task']['goal_mode'],'horizon':validation['task']['horizon']},
                                         **({'scenarioId':req.scenarioId} if req.scenarioId else {}),
                                         'taskValidation':{'valid':True,'warnings':validation['warnings'],
                                                           'claims':validation['claims'],'prescreen':validation['prescreen']}}
                                        if explicit else {})},
                   prepare=prepare)
    return _auto_row(directory)


def _recover_runs_on_startup():
    """Classify runs a previous API process left behind. Opt-out only for tests that must not touch real runs."""
    if os.environ.get(RECOVER_ON_STARTUP_ENV,'1')=='0':return
    try:recover_runs()
    except Exception:pass  # noqa: BLE001 - recovery is best-effort; every run is still classified lazily on read


@app.get('/api/datasets/{dataset_id}/data-quality')
def data_quality(dataset_id:str):
    """The data-quality report (built on first read, then stored). A bad source is a `blocked_invalid_source` report, not an error."""
    get_dataset_config(dataset_id)
    body=data_quality_report_for(dataset_id)
    return {'report':body,'summary':data_quality_report.summary_of(body),**_parser_versions(dataset_id)}


@app.get('/api/datasets/{dataset_id}/task-candidates')
def task_candidates(dataset_id:str,kind:Literal['entries','targets','scenarios'],q:str|None=None,limit:int=Query(50,ge=1),
                    offset:int=Query(0,ge=0),selectable:bool=False,scope:str|None=None,assurance:str|None=None,
                    target:str|None=None):
    """Read-only candidates for choosing a task. Identifiers, types, assurance and provenance only: no exact analysis
    runs and no name is used to decide eligibility."""
    get_dataset_config(dataset_id)  # 404 for an unregistered dataset before anything is loaded
    _,_,_,graph,actions=model(dataset_id)
    if kind=='targets':
        if scope is not None and scope not in task_scope.SCOPE_ORDER:raise HTTPException(422,'Unknown target scope')
        return task_scope.list_targets(graph,q=q,limit=limit,offset=offset,scope=scope,selectable=selectable)
    if kind=='entries':
        if assurance is not None and assurance not in task_scope.ENTRY_ASSURANCES:raise HTTPException(422,'Unknown assurance')
        return task_scope.list_entries(graph,actions,q=q,limit=limit,offset=offset,assurance=assurance,target=target)
    found=task_scope.registered_scenarios(dataset_id,graph,actions,SCENARIOS_DIR)
    items=[item for item in found['items'] if not q or q.casefold() in f"{item['id']} {item['entry_name']} {item['target_name']}".casefold()]
    page=items[max(0,offset):max(0,offset)+max(1,min(limit,200))]
    return {'items':page,'total':len(items),'limit':max(1,min(limit,200)),'offset':max(0,offset),'rejected':found['rejected']}


@app.get('/api/datasets/{dataset_id}/task-recommendations')
def task_recommendations(dataset_id:str,level:str|None=None,limit:int=Query(task_recommendations_module.DEFAULT_LIMIT,ge=1),
                         offset:int=Query(0,ge=0)):
    """Read-only, lazily paged suggestions for the manual task mode, best first. Structural hints from the graph, identities, target
    provenance, entry assurance and a tightly bounded prescreen of the top few pairs only: never an exact analysis, never a learned
    quantity, never a name. Choosing a suggestion still goes through task-validation."""
    get_dataset_config(dataset_id)  # 404 for an unregistered dataset before anything is loaded
    _,_,_,graph,actions=model(dataset_id)
    try:return task_recommendations_module.page(graph,actions,level=level,limit=limit,offset=offset)
    except ValueError as error:raise HTTPException(422,str(error)) from error


@app.post('/api/datasets/{dataset_id}/task-validation')
def task_validation(dataset_id:str,req:TaskSelectionFields):
    """Validate an explicit task without creating a run. A task that fails validation is a 200 with valid=false."""
    if req.taskSelectionMode=='auto':raise HTTPException(422,'taskSelectionMode must be registered_scenario or user_selected_validated')
    get_dataset_config(dataset_id)
    return _validated_task(dataset_id,req)


@app.post('/api/analysis/{run_id}/resume',status_code=202)
def auto_analysis_resume(run_id:str):
    """Explicit user action: continue a resumable run from its checkpoint (never automatic)."""
    return resume_auto_run(run_id)


@app.post('/api/analysis/{run_id}/cancel',status_code=202)
def auto_analysis_cancel(run_id:str):
    """Cooperative cancel of a running auto analysis; the worker stops between candidates, or is killed after a grace period."""
    directory=_auto_directory(run_id)
    if not (directory/'manifest.json').is_file():raise HTTPException(404,'Analysis not found')
    _request_cancel(run_id)
    return _auto_row(directory)


@app.post('/api/analysis/upload',status_code=202)
async def auto_analysis_upload(request:Request):
    """One user action: stream a SharpHound ZIP and the backend does everything else.

    import (reusing the production intake) -> build graph -> auto-select entry/target/goal/horizon -> exact
    enumeration -> counterfactual choke-point ground truth -> adaptive gate -> Q-learning only if the gate
    passes. The caller may not choose a task: reward, risk, seeds, episodes, entry, target, goal and horizon all
    come from the frozen configuration and the structural selector.
    """
    started=perf_counter()
    if request.query_params:
        raise HTTPException(422,'Auto analysis takes no task parameters; the backend selects entry/target/goal/horizon')
    if request.headers.get('content-type','').split(';')[0]!='application/zip':
        raise HTTPException(415,'Send ZIP bytes with Content-Type: application/zip')
    try:
        name=safe_basename(unquote(request.headers.get('x-upload-filename','upload.zip')))
        if not name.lower().endswith('.zip'):raise ValueError('Expected ZIP filename')
        length=request.headers.get('content-length')
        if length is not None and (int(length)<0 or int(length)>MAX_UPLOAD_BYTES):
            raise HTTPException(413,'Upload exceeds byte limit')
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    with V2_LOCK:_assert_idle_locked()  # cheap early refusal; start_auto_run re-checks atomically before spawning
    if not UPLOAD_SLOT.acquire(False):raise HTTPException(429,'Another upload is being processed')
    run_id=uuid.uuid4().hex
    directory=_auto_directory(run_id);directory.mkdir(parents=True)
    manifest={'run_id':run_id,'contract_version':UNIFIED_CONTRACT,'workflow_version':'auto-analysis-workflow-v1',
              'mode':'auto','source_filename':name,'source_zip_sha256':None,'dataset_id':None,
              'dataset_reused':False,'parent_run_id':None,'stage':UPLOAD_FIRST_STAGE,'workflow':UPLOAD_WORKFLOW,
              **_strategy_fields('standard'),'started_at':datetime.now(timezone.utc).isoformat()}
    _write_manifest(directory,manifest)
    _write_json_atomic(directory/'progress.json',
                       {'stage':UPLOAD_FIRST_STAGE,'label':STAGE_LABELS[UPLOAD_FIRST_STAGE],
                        'fraction':UPLOAD_STAGE_FRACTION[UPLOAD_FIRST_STAGE],'detail':{'filename':name},
                        'workflow':UPLOAD_WORKFLOW})
    incoming=None
    try:
        _no_links(UPLOADS_DIR);UPLOADS_DIR.mkdir(parents=True,exist_ok=True)
        incoming=Path(tempfile.mkdtemp(prefix='.incoming-',dir=UPLOADS_DIR))
        source=incoming/name
        with source.open('xb') as stream:
            size=0
            async for chunk in request.stream():
                size+=len(chunk)
                if size>MAX_UPLOAD_BYTES:raise HTTPException(413,'Upload exceeds byte limit')
                stream.write(chunk)
        digest=await run_in_threadpool(compute_sha256,source)
        manifest.update(source_zip_sha256=digest,stage='importing_dataset')
        _write_manifest(directory,manifest)
        (directory/'source_receipt.json').write_text(json.dumps(
            {'source_filename':name,'source_zip_sha256':digest,'file_size':source.stat().st_size,
             'received_at':datetime.now(timezone.utc).isoformat(),
             'storage_reference':'server_managed_upload; the run references the registered dataset, it does not copy it'},
            indent=2,ensure_ascii=False),encoding='utf-8')
        reused=False
        try:
            dataset_id=await _admit_with_retry(source,started)
        except DuplicateUpload as exc:
            dataset_id,reused=exc.dataset_id,True  # byte-identical ZIP: reuse the dataset, never overwrite it
        clear_dataset_cache()
        _,path=get_dataset_config(dataset_id)
        manifest.update(dataset_id=dataset_id,dataset_reused=reused,stage='building_graph')
        _write_manifest(directory,manifest)
        start_auto_run(run_id,directory,{'datasetId':dataset_id,'configPath':str(path),'root':str(ROOT),
                                         'sourceFilename':name,'sourceZipSha256':digest,
                                         'datasetReused':reused,'parentRunId':None,'workflow':UPLOAD_WORKFLOW,
                                         'selectionStrategy':candidate_universe.STRATEGY})
        return _auto_row(directory)
    except HTTPException as exc:
        (directory/'error.json').write_text(json.dumps({'code':'upload_refused','http':exc.status_code,
            'message':str(exc.detail)},ensure_ascii=False),encoding='utf-8')
        raise
    except IntakeFilesystemError as exc:
        _write_json_atomic(directory/'error.json',{'http':503,**exc.detail()})
        raise HTTPException(503,exc.detail()) from exc
    except OSError as exc:
        detail=IntakeFilesystemError(exc,0,False).detail()
        _write_json_atomic(directory/'error.json',{'http':503,**detail})
        raise HTTPException(503,detail) from exc
    except (ValueError,subprocess.SubprocessError) as exc:
        (directory/'error.json').write_text(json.dumps({'code':'import_failed','http':422,
            'message':str(exc)[:1000]},ensure_ascii=False),encoding='utf-8')
        raise HTTPException(422,str(exc)) from exc
    finally:
        try:_cleanup_incoming(incoming)
        finally:UPLOAD_SLOT.release()


@app.post('/api/analysis/{run_id}/retry',status_code=202)
def auto_analysis_retry(run_id:str):
    """Re-run the same dataset as a NEW run. The parent run is never overwritten."""
    parent=_auto_directory(run_id)
    manifest=_v2_read(parent/'manifest.json')
    if manifest is None or not manifest.get('dataset_id'):raise HTTPException(404,'Analysis run not found')
    _,path=get_dataset_config(manifest['dataset_id'])
    child_id=uuid.uuid4().hex
    directory=_auto_directory(child_id)

    def prepare():
        # A retry reuses the registered dataset, so it starts on the registered-dataset stage list, and it gets
        # its own progress record rather than inheriting the parent's.
        directory.mkdir(parents=True)
        _write_manifest(directory,{**manifest,'run_id':child_id,'parent_run_id':run_id,'dataset_reused':True,
                                   **(_strategy_fields(manifest.get('analysis_depth') or 'standard')
                                      if manifest.get('task_selection_mode') in (None,'auto') else {}),
                                   'stage':REGISTERED_FIRST_STAGE,'workflow':REGISTERED_WORKFLOW,
                                   'started_at':datetime.now(timezone.utc).isoformat()})
        _write_json_atomic(directory/'progress.json',
                           {'stage':REGISTERED_FIRST_STAGE,'label':STAGE_LABELS[REGISTERED_FIRST_STAGE],
                            'fraction':REGISTERED_STAGE_FRACTION[REGISTERED_FIRST_STAGE],
                            'detail':{'dataset_id':manifest['dataset_id'],'parent_run_id':run_id},
                            'workflow':REGISTERED_WORKFLOW})
        if (parent/'source_receipt.json').is_file():
            (directory/'source_receipt.json').write_text((parent/'source_receipt.json').read_text(encoding='utf-8'),
                                                         encoding='utf-8')

    start_auto_run(child_id,directory,{'datasetId':manifest['dataset_id'],'configPath':str(path),
                                       'root':str(ROOT),'sourceFilename':manifest.get('source_filename'),
                                       'sourceZipSha256':manifest.get('source_zip_sha256'),
                                       'datasetReused':True,'parentRunId':run_id,'workflow':REGISTERED_WORKFLOW,
                                       **({'selectionStrategy':candidate_universe.STRATEGY}
                                          if manifest.get('task_selection_mode') in (None,'auto') else {})},
                   prepare=prepare)
    return _auto_row(directory)


def _unified_history_directory(run_id):
    """Resolve an auto/manual unified run, excluding legacy controlled jobs."""
    auto=_auto_directory(run_id)
    if (auto/'manifest.json').is_file():return auto,'auto'
    manual=_unified_directory(run_id)
    request=_v2_read(manual/'request.json')
    if request is not None and 'taskId' not in request:return manual,'manual'
    raise HTTPException(404,'Analysis not found')


@app.delete('/api/analysis/{run_id}/history')
def delete_unified_history(run_id:str):
    """Permanently delete a terminal unified run: its whole run directory and every artifact in it.

    Runs hidden earlier with a history_tombstone.json are deleted the same way. The dataset is not touched."""
    directory,mode=_unified_history_directory(run_id)
    procs=AUTO_PROCS if mode=='auto' else UNIFIED_PROCS
    def refuse_if_running():
        with V2_LOCK:
            active=procs.get(run_id)
            if active is not None and active[0].poll() is None:
                raise HTTPException(409,'A running analysis cannot be deleted')
    refuse_if_running()
    if not (directory/'history_tombstone.json').is_file():
        record=_auto_row(directory) if mode=='auto' else unified_status(run_id)
        if record is None:raise HTTPException(404,'Analysis not found')
        if record['status']=='running':raise HTTPException(409,'A running analysis cannot be deleted')
    refuse_if_running()
    with V2_LOCK:
        # only the run's own directory directly under its runs root, never a link pointing elsewhere
        if directory.is_symlink() or directory.name!=run_id or directory.resolve().parent!=directory.parent.resolve():
            raise HTTPException(400,'Refusing to delete an unexpected path')
        try:shutil.rmtree(directory)
        except OSError as exc:
            raise HTTPException(503,f'Could not delete run {run_id}: {exc.__class__.__name__}; retry later') from exc
        procs.pop(run_id,None)
    return {'status':'deleted','runId':run_id}


@app.get('/api/analysis/{run_id}')
def unified_analyze_status(run_id:str):
    return unified_status(run_id)


@app.get('/api/analysis/{run_id}/result')
def unified_analyze_result(run_id:str):
    """Reload a persisted unified result without recomputing anything."""
    record=unified_status(run_id)
    if record['status']!='completed':raise HTTPException(409,f"Analysis {run_id} is {record['status']}, not completed")
    return record['result']



@app.get('/api/review2/acceptance')
def get_review2_acceptance():
    current = ROOT / 'outputs/review2_acceptance/REVIEW2_ACCEPTANCE.json'
    p = current if current.is_file() else ROOT / 'outputs/review2_final/FINAL_ACCEPTANCE.json'
    if not p.is_file():
        raise HTTPException(404, 'Review 2 acceptance artifact not found')
    data = json.loads(p.read_text(encoding='utf-8'))
    if data.get('result_status') == 'superseded_by_audit':
        raise HTTPException(410, 'Review 2 acceptance was superseded by audit and is not a current result')
    audit_file = ROOT / 'outputs/review2_final/AUDIT_STATUS.json'
    if audit_file.is_file():
        data['audit_record'] = json.loads(audit_file.read_text(encoding='utf-8'))
    data['is_current_accepted_result'] = p == current
    return data


REVIEW2_RELEASE_ROOT = ROOT / 'outputs/review2_release'


def _review2_release():
    """Canonical Review 2 release (fail-closed): 404 when absent, 409 when any integrity check fails. No fallback."""
    from rladpath import review2_release
    try:
        return review2_release.load_current(REVIEW2_RELEASE_ROOT, ROOT)
    except FileNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except (ArtifactIntegrityError, ValueError, KeyError, OSError) as error:
        raise HTTPException(409, f'Review 2 release integrity check failed: {error}') from error


@app.get('/api/review2/current')
def get_review2_current():
    return _review2_release()


@app.get('/api/rl-development/current')
def get_rl_development_current():
    """Read-only development history (V2.1 -> V2.2 final -> V2.3 not promoted). Never trains or writes; a missing
    artifact becomes a `missing` stage inside a 200 response so the rest of the page still renders."""
    from rladpath import rl_development
    return rl_development.build(ROOT)


@app.get('/api/research/verified/current')
def get_verified_research():
    root = ROOT / 'outputs/research_verified'
    try:
        pointer, _, run_dir = validate_current(root)
        return json.loads((run_dir / pointer['summary']).read_text(encoding='utf-8'))
    except FileNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except (ArtifactIntegrityError, ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        raise HTTPException(409, str(error)) from error


@app.get('/api/research/verified/{run_id}/artifact')
def get_verified_artifact(run_id: str, path: str):
    if not run_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in run_id):
        raise HTTPException(422, 'Invalid run ID')
    publication_root = ROOT / 'outputs/research_verified'
    try:
        pointer, manifest, root = validate_current(publication_root)
    except FileNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except (ArtifactIntegrityError, ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        raise HTTPException(409, str(error)) from error
    if run_id != pointer['run_id']:
        raise HTTPException(410, 'Requested research run is superseded and is not published')
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root) or candidate.suffix not in ('.json', '.md', '.csv'):
        raise HTTPException(422, 'Invalid artifact path')
    if path not in manifest['files']:
        raise HTTPException(404, 'Artifact is not declared by the current manifest')
    if not candidate.is_file():
        raise HTTPException(404, 'Artifact not found')
    return FileResponse(candidate, filename=candidate.name)


@app.get('/api/review2/statistics')
def get_review2_statistics():
    p = ROOT / 'outputs/review2_final/statistics/final_test_statistics.json'
    if not p.is_file():
        raise HTTPException(404, 'Review 2 statistics artifact not found')
    raise HTTPException(410, 'Review 2 statistics were superseded by audit and are not current results')


@app.get('/api/review2/comparison')
def get_review2_comparison():
    p = ROOT / 'outputs/review2_final/comparisons/final_test_results.json'
    if not p.is_file():
        raise HTTPException(404, 'Review 2 comparison artifact not found')
    raise HTTPException(410, 'Review 2 comparison was superseded by audit and is not a current result')


@app.get('/api/review2/choke-points')
def get_review2_choke_points():
    p = ROOT / 'outputs/review2_final/choke_points/choke_intervention.json'
    if not p.is_file():
        raise HTTPException(404, 'Review 2 choke intervention artifact not found')
    return json.loads(p.read_text(encoding='utf-8'))


@app.get('/api/review2/amortized')
def get_review2_amortized():
    p = ROOT / 'outputs/review2_final/amortized/amortized_benchmark.json'
    if not p.is_file():
        raise HTTPException(404, 'Review 2 amortized benchmark artifact not found')
    return json.loads(p.read_text(encoding='utf-8'))


_LATEST_BENCHMARK_CACHE = {'key': None, 'data': None}


@app.get('/api/benchmark/latest')
def get_latest_benchmark():
    choke_root = ROOT / 'outputs/a3_candidate_benchmark_20261020'
    outputs_root = ROOT / 'outputs'

    def current_artifact(directory, filename):
        try:
            payload=json.loads((directory/filename).read_text(encoding='utf-8'))
            return payload.get('result_status')!='superseded_by_audit'
        except (OSError, ValueError):
            return False

    latest_choke_dir = None
    if choke_root.is_dir():
        candidates = sorted([p for p in choke_root.iterdir() if p.is_dir() and (p / 'choke_point_analysis.json').is_file()
                             and current_artifact(p,'choke_point_analysis.json')])
        if candidates:
            latest_choke_dir = candidates[-1]

    latest_amort_dir = None
    if outputs_root.is_dir():
        amort_candidates = sorted([p for p in outputs_root.glob('amortized_benchmark_*') if p.is_dir() and (p / 'benchmark_report.json').is_file()
                                   and current_artifact(p,'benchmark_report.json')])
        if amort_candidates:
            latest_amort_dir = amort_candidates[-1]

    latest_c_dir = None
    c_root = ROOT / 'outputs/checkpoint_c'
    if c_root.is_dir():
        c_candidates = sorted([p for p in c_root.iterdir() if p.is_dir() and (p / 'summary.json').is_file()])
        if c_candidates:
            latest_c_dir = c_candidates[-1]

    if not latest_choke_dir and not latest_amort_dir and not latest_c_dir:
        # The historical benchmark artifacts were removed by the reset; the only current result is the canonical release.
        release = _review2_release()
        return {'choke_point': None, 'amortized': None, 'checkpoint_c': None,
                'review2_release': {'run_id': release['run_id'], 'endpoint': '/api/review2/current',
                                    'summary': release['summary']}}

    cache_key = (
        latest_choke_dir.name if latest_choke_dir else None,
        latest_amort_dir.name if latest_amort_dir else None,
        latest_c_dir.name if latest_c_dir else None,
    )
    if _LATEST_BENCHMARK_CACHE['key'] == cache_key and _LATEST_BENCHMARK_CACHE['data'] is not None:
        return _LATEST_BENCHMARK_CACHE['data']

    result = {}
    if latest_choke_dir:
        analysis_path = latest_choke_dir / 'choke_point_analysis.json'
        report_path = latest_choke_dir / 'benchmark_report.json'
        result['choke_point'] = {
            'run_id': latest_choke_dir.name,
            'analysis': json.loads(analysis_path.read_text(encoding='utf-8')) if analysis_path.is_file() else None,
            'report': json.loads(report_path.read_text(encoding='utf-8')) if report_path.is_file() else None,
        }
    else:
        result['choke_point'] = None

    if latest_amort_dir:
        report_path = latest_amort_dir / 'benchmark_report.json'
        result['amortized'] = {
            'run_id': latest_amort_dir.name,
            'report': json.loads(report_path.read_text(encoding='utf-8')) if report_path.is_file() else None,
        }
    else:
        result['amortized'] = None

    if latest_c_dir:
        summary_path = latest_c_dir / 'summary.json'
        contract_path = latest_c_dir / 'comparison_contract.json'
        stability_path = latest_c_dir / 'training_seed_stability.json'
        models_path = latest_c_dir / 'per_training_seed_summary.json'
        result['checkpoint_c'] = {
            'run_id': latest_c_dir.name,
            'benchmark_type': 'synthetic_fixture',
            'calibrated': False,
            'summary': json.loads(summary_path.read_text(encoding='utf-8')) if summary_path.is_file() else None,
            'contract': json.loads(contract_path.read_text(encoding='utf-8')) if contract_path.is_file() else None,
            'stability': json.loads(stability_path.read_text(encoding='utf-8')) if stability_path.is_file() else None,
            'models': json.loads(models_path.read_text(encoding='utf-8')) if models_path.is_file() else None,
        }
    else:
        result['checkpoint_c'] = None

    _LATEST_BENCHMARK_CACHE['key'] = cache_key
    _LATEST_BENCHMARK_CACHE['data'] = result
    return result


@app.get('/api/checkpoint-c/latest')
def get_latest_checkpoint_c():
    c_root = ROOT / 'outputs/checkpoint_c'
    if not c_root.is_dir():
        raise HTTPException(404, 'No Checkpoint C output directory')
    current_ptr = c_root / 'current_checkpoint_c.json'
    run_dir = None
    if current_ptr.is_file():
        try:
            info = json.loads(current_ptr.read_text(encoding='utf-8'))
            target = Path(info['path'])
            if target.is_dir() and (target / 'summary.json').is_file():
                run_dir = target
        except Exception:
            pass
    if run_dir is None:
        candidates = sorted([p for p in c_root.iterdir() if p.is_dir() and (p / 'summary.json').is_file()])
        if not candidates:
            raise HTTPException(404, 'No Checkpoint C results found')
        run_dir = candidates[-1]

    summary = json.loads((run_dir / 'summary.json').read_text(encoding='utf-8'))
    contract = json.loads((run_dir / 'comparison_contract.json').read_text(encoding='utf-8'))
    stability = json.loads((run_dir / 'training_seed_stability.json').read_text(encoding='utf-8'))
    models = json.loads((run_dir / 'per_training_seed_summary.json').read_text(encoding='utf-8'))
    verdict = json.loads((run_dir / 'verdict.json').read_text(encoding='utf-8'))

    return {
        'run_id': summary.get('run_id'),
        'benchmark_id': summary.get('benchmark_id'),
        'benchmark_type': 'synthetic_fixture',
        'calibrated': False,
        'provenance_note': 'Synthetic multi-path benchmark for fair evaluation. A3 candidate snapshots are kept separate.',
        'verdict': verdict.get('verdict'),
        'contract': contract,
        'summary': summary,
        'primary_comparison': summary.get('primary_comparison', []),
        'internal_validation': summary.get('internal_validation', []),
        'stability': stability,
        'models': models,
    }


def _paper_evidence_run_dir():
    root = ROOT / 'outputs/paper_evidence'
    pointer = root / 'current.json'
    if not pointer.is_file():
        raise HTTPException(404, 'No paper evidence artifact is published')
    try:
        info = json.loads(pointer.read_text(encoding='utf-8'))
        relative = Path(info['relative_path'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Paper evidence pointer must be relative')
        run_dir = (root / relative).resolve()
        if root.resolve() not in run_dir.parents or not (run_dir / 'figure_manifest.json').is_file():
            raise ValueError('Invalid paper evidence pointer')
        manifest=json.loads((run_dir/'figure_manifest.json').read_text(encoding='utf-8'))
        required={'schema_version','run_id','benchmark_id','source_sha256','reward_fingerprint','artifacts','figures'}
        if not required.issubset(manifest) or manifest['schema_version']!='paper-evidence-manifest-v2':
            raise ValueError('Incomplete paper evidence manifest')
        if info.get('run_id')!=manifest.get('run_id') or run_dir.name!=manifest.get('run_id'):
            raise ValueError('Paper evidence run_id mismatch')
        return run_dir
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(409, f'Invalid paper evidence pointer: {exc}')


@app.get('/api/paper-evidence/latest')
def get_latest_paper_evidence():
    run_dir = _paper_evidence_run_dir()
    manifest = json.loads((run_dir / 'figure_manifest.json').read_text(encoding='utf-8'))
    summary_path = run_dir / 'summary.json'
    expected=manifest['artifacts'].get('summary.json')
    if not summary_path.is_file() or not expected or hashlib.sha256(summary_path.read_bytes()).hexdigest()!=expected:
        raise HTTPException(409,'Paper evidence summary integrity check failed')
    return {'run_id': manifest['run_id'], 'benchmark_id': manifest['benchmark_id'],
            'summary': json.loads(summary_path.read_text(encoding='utf-8')),
            'figures': manifest.get('figures', []),
            'downloads': ['raw/learning_curve_data.csv','raw/final_comparison.csv','raw/paired_differences.csv',
                          'tables/algorithm_comparison.csv','tables/convergence_summary.csv',
                          'tables/statistical_tests.csv','paper_evidence_report.md','figure_manifest.json']}


@app.get('/api/paper-evidence/artifact')
def get_paper_evidence_artifact(path: str):
    run_dir = _paper_evidence_run_dir()
    target = (run_dir / path).resolve()
    if run_dir not in target.parents or not target.is_file():
        raise HTTPException(422, 'Invalid paper evidence artifact path')
    if path != 'figure_manifest.json':
        manifest=json.loads((run_dir/'figure_manifest.json').read_text(encoding='utf-8'))
        normalized=target.relative_to(run_dir).as_posix()
        expected=manifest.get('artifacts',{}).get(normalized)
        if not expected:
            raise HTTPException(409, 'Artifact is not declared in manifest')
        actual=hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            raise HTTPException(409, 'Paper evidence artifact hash mismatch')
    return FileResponse(target)




# rl_final_integration_v1: versioned grounded-v2 endpoints live in their own module; nothing above is changed.
from rladpath.api import grounded_v2_api as _grounded_v2_api  # noqa: E402
app.include_router(_grounded_v2_api.router)
from rladpath.api import grounded_v4_api as _grounded_v4_api  # noqa: E402
app.include_router(_grounded_v4_api.router)
from rladpath.api import grounded_v4_overview_api as _grounded_v4_overview_api  # noqa: E402  Automatic dataset overview
app.include_router(_grounded_v4_overview_api.router)
from rladpath.api import grounded_v4_plan_api as _grounded_v4_plan_api  # noqa: E402  Automatic deep-analysis plan
app.include_router(_grounded_v4_plan_api.router)
from rladpath.api import grounded_v4_t2_research_api as _grounded_v4_t2_research_api  # noqa: E402  T2 vs C5 research view
app.include_router(_grounded_v4_t2_research_api.router)
from rladpath.api import goal_a_v4_report_evidence_api as _goal_a_v4_report_evidence_api  # noqa: E402  report Ch.4 / App. B numbers
app.include_router(_goal_a_v4_report_evidence_api.router)
from rladpath.api import rl_training_evidence_api as _rl_training_evidence_api  # noqa: E402
app.include_router(_rl_training_evidence_api.router)
from rladpath.api import rl_final_completion_api as _rl_final_completion_api  # noqa: E402
app.include_router(_rl_final_completion_api.router)
