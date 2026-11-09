"""Isolated v4 upload intake and analysis routes (under construction)."""
import functools
import json
import hashlib
import logging
import os
import shutil
import traceback
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime,timezone
from urllib.parse import unquote
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
import psutil
from rladpath.data.snapshot_importer import ImportLimits, _no_links
from rladpath.env.goal_a_v3.model import entry_problem,target_problem
from rladpath.env.goal_a_v4.facts import facts_from_sharphound
from .grounded_v4_sharphound_policy import tolerate_dangling_base_containment
from rladpath.env.goal_a_v4.model import MODEL_VERSION
from rladpath.api.grounded_v4_selector import (GOAL_SATISFIED, INCONCLUSIVE, NO_PATH, SELECTOR_VERSION, SURVEY_SCHEMA,
                                               survey as survey_tasks)
from rladpath.env.goal_a_v3.model import SpaceExplosion
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.slice import build_goal_slice
from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE, PROFILE_VERSION, TaskIdentity, profile_digest
from rladpath.paths import CODE_ROOT, data_root
from rladpath.runtime.process_tree import MEMORY_MEASURE, JobTree
from .goal_a_v4_integrity import CONFIG_REL, IntegrityError, verify_release
from . import goal_a_v4_learning
from .goal_a_v4_descriptive import descriptive_table
from .grounded_v4_intake import inspect_upload_bytes
from .grounded_v4_jobs import cache_key, classify_termination
from .grounded_v4_demo_analysis import (DEMO_CONTRACT_VERSION, DEMO_HORIZON, GREEDY_VERSION, METHOD_KEYS,
                                        TOPOLOGY_GREEDY_VERSION)
from .grounded_v4_graph_membership import membership_provenance

router=APIRouter()
_SHA=re.compile(r'^[0-9a-f]{64}$')
_JOB=re.compile(r'^[0-9a-f]{32}$')
_LOCK=threading.RLock()
_WORKERS={}



def _facts(loaded):
    """Parse an upload after dropping only dangling Base ContainedBy references (see grounded_v4_sharphound_policy)."""
    view,warnings=tolerate_dangling_base_containment(loaded)
    return facts_from_sharphound(view),warnings

def _integrity_failure(error):
    return HTTPException(503,{'code':'results_integrity_failed','reason':error.reason})


@router.get('/api/research/goal-a-v4/status')
def research_status():
    """Same verifier as final-results; reports dataset V2 identity only after the whole chain verified. No V1/V2/V3 fallback."""
    try:
        verified=verify_release()
    except IntegrityError as error:
        return {'status':'INTEGRITY_FAILED','reason':error.reason,'datasetSha256':None,'modelVersion':MODEL_VERSION,
                'planSha256':None,'integrity':'failed','a3_used':False}
    lock=verified['lock']
    return {'status':'FINAL_RESULTS_READY','resultVersion':verified['served']['result_version'],
            'datasetSha256':lock['dataset_sha256'],'dataset':verified['full']['dataset'],'modelVersion':lock['model_version'],
            'planSha256':lock['plan_sha256'],'integrity':'verified','a3_used':False}


def _num(value):
    return None if value in (None,'') else float(value)


def _parse_training_config(config_bytes):
    import yaml as _yaml
    try:
        loaded=_yaml.safe_load(config_bytes.decode('utf-8'))
    except (UnicodeDecodeError,_yaml.YAMLError) as error:
        raise IntegrityError('config:unparseable') from error
    hp=(loaded or {}).get('hyper_parameters') if isinstance(loaded,dict) else None
    if not isinstance(hp,dict) or not hp:
        raise IntegrityError('config:no_hyper_parameters')
    return hp


@router.get('/api/research/goal-a-v4/final-results')
def final_results():
    """Read-only, integrity-checked V4 research results (served version: correction-1).

    Fails closed with one error shape; never returns partial metrics, never trains, never falls back to V1/V2/V3."""
    import csv as _csv,io as _io
    try:
        v=verify_release()
        hp=_parse_training_config(v['config_bytes'])
        served=v['served'];files=served['files'];manifest=served['manifest']
        invariants=json.loads(files['INVARIANTS.json']);repro=json.loads(files['REPRODUCIBILITY.json'])
        diagnostics=json.loads(files['DIAGNOSTICS.json'])
        remediation={r['method']:{k:_num(val) for k,val in r.items() if k!='method'}
                     for r in _csv.DictReader(_io.StringIO(files['REMEDIATION_SUMMARY.csv'].decode('utf-8')))}
        lock=v['lock'];full=v['full']
        methods=('q','dp','dijkstra','greedy')
        per_profile={}
        for name in ('ACL_PROFILE','KERBEROS_PROFILE','GPO_PROFILE','MIXED_PROFILE','FULL_PROFILE','ALL_PROFILES_SECONDARY'):
            d=v['descriptive'][name]
            per_profile[name]={'n_tasks':int(d['n_tasks']),'n_jobs':int(d['n_jobs']),'n_runs':int(d['n_runs']),
                'return_mean':{m:_num(d[f'{m}_return_mean']) for m in methods},
                'p_goal_mean':{m:_num(d[f'{m}_p_goal_mean']) for m in methods},
                'p_detected_mean':{m:_num(d[f'{m}_p_detected_mean']) for m in methods},
                'best_baseline_return_mean':_num(d['best_baseline_return_mean']),
                'diff':{'q_minus_best_baseline':_num(d['q_minus_best_baseline_mean']),'q_minus_dijkstra':_num(d['q_minus_dijkstra_mean']),
                        'q_minus_greedy':_num(d['q_minus_greedy_mean']),'dp_minus_q':_num(d['dp_minus_q_mean'])},
                'weighting':d['weighting']}
        statistics={}
        for name,s in v['statistics'].items():
            statistics[name]={'unit':s['unit'],'n_tasks':int(s['n_tasks']),'n_jobs':int(s['n_jobs']),'n_runs':int(s['n_runs']),
                'n_tasks_positive':int(s['n_tasks_diff_positive']),'n_tasks_negative':int(s['n_tasks_diff_negative']),
                'n_tasks_zero':int(s['n_tasks'])-int(s['n_tasks_nonzero']),
                'mean_diff':_num(s['mean_diff_task_level']),'median_diff':_num(s['median_diff_task_level']),
                'method':s['primary_method'] if s['primary_method']!='none' else None,
                'p':_num(s['primary_p']),'p_holm':_num(s['primary_p_holm']),
                'holm_family_size':int(s['holm_family_size']) if s['holm_family_size'] else None,
                'min_attainable_p':_num(s['min_attainable_p']),
                'ci95':[_num(s['ci95_low_t']),_num(s['ci95_high_t'])] if s['ci95_low_t'] else None,'ci_method':s['ci_method'] or None,
                'p_null_reason':s['p_null_reason'] or None,
                'sensitivity':{'wilcoxon_task_p':_num(s['secondary_wilcoxon_task_p']),
                               'wilcoxon_job_level_p':_num(s['sensitivity_job_level_wilcoxon_p']),
                               'job_level_note':s['sensitivity_job_level_note'] or None,
                               'legacy_seed_level_p':_num(s['legacy_seed_level_scipy_p'])}}
        inv_out={k:{'status':x['status'],'count':x.get('count'),'scope':x.get('scope'),'not_covered':x.get('not_covered')}
                 for k,x in invariants.items()}
        witness={'distinct':invariants['witness_replay']['distinct_witnesses'],'ok':invariants['witness_replay']['replayed_ok']}
        reproducibility={'runs_with_q_sha256':repro['runs_with_q_sha256'],'distinct_q_sha256':repro['distinct_q_sha256'],
                         'runs_of_615_repeated':repro['runs_of_615_independently_repeated'],
                         'repeat_identities_matched':repro['repeat_identities_matched'],'statement':repro['statement']}
        limitations=['Expected return is in reward units from the exact evaluator; it is not a probability.',
                     'DP is exact only within the registered experiment slice; no full-graph value equivalence is claimed.',
                     'Synthetic controlled dataset derived from frozen ADSynth V2; not a real environment; real SharpHound data not tested.',
                     'Statistics are a post-hoc correction (results were viewed before this analysis); not pre-registered.',
                     f"Unit of analysis is the task; FULL_PROFILE has {statistics['FULL_PROFILE']['n_tasks']} task(s), so it is descriptive only.",
                     repro['statement'],
                     diagnostics.get('learning_curve_note') or 'No learning curve stored.']
        body={'status':'FINAL_RESULTS_READY','integrity':'verified','a3_used':False,
            'resultVersion':served['result_version'],'analysisStatus':manifest['analysis_status'],
            'metric':'expected_return',
            'metricDefinition':'Expected return under the exact finite-horizon evaluator (reward units); not a probability. P(goal) is shown separately.',
            'datasetSha256':lock['dataset_sha256'],'dataset':full['dataset'],'modelVersion':lock['model_version'],
            'modelSha256':lock['model_source_digest'],'planSha256':lock['plan_sha256'],'fullPlanSha256':v['registry']['full_plan_sha256'],
            'sourceLockSha256':v['registry']['source_lock_sha256'],'configSha256':lock['config_sha256'],
            'horizon':full['horizon'],'episodes':full['episodes'],'manifestSeeds':full['manifest_seeds'],'qSeeds':full['q_seeds'],
            'runs':v['run_count'],'jobs':manifest['jobs'],'tasks':manifest['tasks'],
            'sliceClaim':full['slice_claim'],'valueEquivalenceClaimed':full['value_equivalence_claimed'],
            'profiles':['ACL_PROFILE','KERBEROS_PROFILE','GPO_PROFILE','MIXED_PROFILE','FULL_PROFILE'],
            'perProfile':per_profile,'statistics':statistics,'statEnvironment':manifest['stat_environment'],
            'invariants':inv_out,'witnessReplay':witness,'reproducibility':reproducibility,
            'remediation':remediation,'diagnostics':diagnostics,
            'trainingConfig':{'source':CONFIG_REL,'config_sha256':lock['config_sha256'],'hyper_parameters':hp},
            'sources':{'served':{'dir':served['dir'],'manifestSha256':served['manifest_sha256'],'resultVersion':served['result_version']},
                       'historical':{'dir':v['historical']['dir'],'manifestSha256':v['historical']['manifest_sha256'],
                                     'resultVersion':v['historical']['result_version'],
                                     'note':'original aggregation, integrity-verified for traceability; its statistics are superseded by the served version'}},
            'riskModel':'per-edge pf,pd ~ Uniform(0,0.2) simulation coefficients (NOT MITRE probabilities)',
            'descriptiveTable':descriptive_table(files['RUN_TABLE.csv']),
            'limitations':limitations}
    except IntegrityError as error:
        raise _integrity_failure(error) from error
    except (ValueError,KeyError,TypeError,AttributeError) as error:
        raise HTTPException(503,{'code':'results_integrity_failed','reason':'served_content_unreadable'}) from error
    return body


@router.get('/api/research/goal-a-v4/learning-repro')
def learning_repro():
    """Supplementary 15-run reproduction + checkpoint curves. Separate artifact set with its own pinned manifest; fails closed
    on its own (the 615 research endpoints are unaffected)."""
    try:return goal_a_v4_learning.payload()
    except goal_a_v4_learning.LearningIntegrityError as error:
        raise HTTPException(503,{'code':'learning_repro_integrity_failed','reason':error.reason}) from error
    except (OSError,ValueError,KeyError,TypeError,StopIteration) as error:
        raise HTTPException(503,{'code':'learning_repro_integrity_failed','reason':'content_unreadable'}) from error


def _source_digest():
    paths=list((CODE_ROOT/'src/rladpath/env/goal_a_v3').glob('*.py'))
    paths+=list((CODE_ROOT/'src/rladpath/env/goal_a_v4').glob('*.py'))
    paths += [CODE_ROOT/x for x in ('src/rladpath/env/grounded_transition_v2.py',
      'src/rladpath/env/reward_reference_fast_eval.py','src/rladpath/env/reward_reference_exact.py',
      'src/rladpath/training/q_trainer_counted.py','src/rladpath/training/state_keys.py',
      'src/rladpath/training/grounded_telemetry_v2.py','src/rladpath/experiment_v2/traditional_baselines_v1.py',
      'src/rladpath/experiment_v2/choke_ranking_v1.py','src/rladpath/graph/capability_graph.py',
      'src/rladpath/actions/action_model.py','src/rladpath/api/grounded_v4_worker.py',
      'src/rladpath/api/grounded_v4_sharphound_policy.py','src/rladpath/api/grounded_v4_demo_analysis.py')]
    return _object_digest({p.relative_to(CODE_ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))})


def _object_digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest()


def demo_contract_identity():
    """Pinned in every demo cache key: a result of another contract (e.g. the adaptive H=d*+1 demo) is never a hit."""
    return {'demo_contract_version':DEMO_CONTRACT_VERSION,'horizon':DEMO_HORIZON,'profile':'FULL_PROFILE',
            'greedy_version':GREEDY_VERSION,'topology_greedy_version':TOPOLOGY_GREEDY_VERSION}


def make_cache_identity(*,dataset_sha256,entry,target,config_sha256,source_sha256):
    profile_sha=profile_digest(TaskIdentity(dataset_sha256,MODEL_VERSION,PROFILE_VERSION,FULL_PROFILE,entry,target,8,20261104))
    return cache_key(dataset_sha256=dataset_sha256,model_version=MODEL_VERSION,goal='DOMAIN_ADMIN_PRIVILEGE_V3',
                     entry=entry,target=target,config_sha256=config_sha256,source_sha256=source_sha256,
                     horizon_cap=DEMO_HORIZON,seed=1,manifest_seed=20261104,profile_sha256=profile_sha,
                     contract=demo_contract_identity())


def _store_root():
    return data_root()/'outputs/review3/rl_goal_a_v4_gpo_final/upload_mode'


def _write_json(path,value):
    _no_links(path.parent);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name,suffix='.tmp')
    with os.fdopen(fd,'w',encoding='utf8',newline='\n') as f:
        json.dump(value,f,sort_keys=True,separators=(',',':'));f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)


def _dataset_path(dataset_id):
    if not _SHA.fullmatch(dataset_id):raise HTTPException(404,{'code':'dataset_not_found'})
    return _store_root()/'datasets'/(dataset_id+'.json')


def _read_dataset(dataset_id):
    path=_dataset_path(dataset_id)
    if not path.is_file():raise HTTPException(404,{'code':'dataset_not_found'})
    _no_links(path)
    try:
        data=json.loads(path.read_text(encoding='utf8'))
        if data['datasetSha256']!=dataset_id or data['loadedSha256']!=_object_digest(data['loaded']):raise ValueError('identity mismatch')
        return data
    except (OSError,ValueError,KeyError) as error:
        raise HTTPException(422,{'code':'dataset_corrupt'}) from error


@router.get('/api/analysis/grounded-v4/datasets')
def datasets():
    """List content-addressed uploads for the unified V4 data workspace."""
    root=_store_root()/'datasets'
    if not root.is_dir():return {'datasets':[]}
    rows=[]
    for path in sorted(root.glob('*.json')):
        dataset_id=path.stem
        if not _SHA.fullmatch(dataset_id):continue
        try:data=_read_dataset(dataset_id)
        except HTTPException:continue
        row={'datasetId':dataset_id,'datasetSha256':dataset_id,'counts':data['counts'],'mode':'upload'}
        if data.get('sourceZipName'):row['sourceZipName']=data['sourceZipName']
        rows.append(row)
    return {'datasets':rows}


@router.delete('/api/analysis/grounded-v4/datasets/{dataset_id}')
def delete_dataset(dataset_id:str):
    """Move one V4 upload to the local trash. Completed job artifacts remain readable."""
    path=_dataset_path(dataset_id)
    if not path.is_file():raise HTTPException(404,{'code':'dataset_not_found'})
    jobs=_store_root()/'jobs'
    if jobs.is_dir():
        for directory in jobs.iterdir():
            if not directory.is_dir() or _verified_result(directory) is not None:continue
            request=_request_record(directory)
            if request.get('dataset_id')==dataset_id:
                raise HTTPException(409,{'code':'dataset_in_use','analysisId':directory.name})
    transaction=uuid.uuid4().hex
    trash=_store_root()/'trash'/'datasets'/transaction
    _no_links(trash);trash.mkdir(parents=True,exist_ok=False)
    _write_json(trash/'metadata.json',{'transactionId':transaction,'datasetId':dataset_id,
      'deletedAt':datetime.now(timezone.utc).isoformat()})
    os.replace(path,trash/'dataset.json')
    _dataset_labels.cache_clear()
    return {'datasetId':dataset_id,'transactionId':transaction,'restorable':True}


@router.post('/api/analysis/grounded-v4/datasets/trash/{transaction_id}/restore')
def restore_dataset(transaction_id:str):
    if not _JOB.fullmatch(transaction_id):raise HTTPException(404,{'code':'trash_not_found'})
    trash=_store_root()/'trash'/'datasets'/transaction_id
    try:metadata=json.loads((trash/'metadata.json').read_text(encoding='utf8'))
    except (OSError,ValueError):raise HTTPException(404,{'code':'trash_not_found'})
    dataset_id=metadata.get('datasetId');source=trash/'dataset.json'
    if not isinstance(dataset_id,str) or not _SHA.fullmatch(dataset_id) or not source.is_file():
        raise HTTPException(422,{'code':'trash_corrupt'})
    target=_dataset_path(dataset_id)
    if target.exists():raise HTTPException(409,{'code':'dataset_exists'})
    try:
        value=json.loads(source.read_text(encoding='utf8'))
        if value['datasetSha256']!=dataset_id or value['loadedSha256']!=_object_digest(value['loaded']):raise ValueError
    except (OSError,ValueError,KeyError,TypeError) as error:
        raise HTTPException(422,{'code':'trash_corrupt'}) from error
    target.parent.mkdir(parents=True,exist_ok=True);os.replace(source,target)
    try:shutil.rmtree(trash)
    except OSError:pass
    _dataset_labels.cache_clear()
    return {'datasetId':dataset_id,'restored':True}


@router.post('/api/analysis/grounded-v4/upload',status_code=201)
async def upload(request:Request):
    if request.headers.get('content-type','').split(';')[0]!='application/zip':
        raise HTTPException(415,{'code':'unsupported_media_type'})
    data=bytearray();limits=ImportLimits()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>limits.max_archive_bytes:raise HTTPException(413,{'code':'zip_too_large'})
    try:inspected=inspect_upload_bytes(bytes(data),limits=limits)
    except ValueError as error:raise HTTPException(422,{'code':'invalid_zip','message':str(error)}) from error
    digest=inspected['sha256'];path=_dataset_path(digest)
    source_name=Path(unquote(request.headers.get('x-upload-filename',''))).name[:255]
    value={'datasetSha256':digest,'loaded':inspected['loaded'],'loadedSha256':_object_digest(inspected['loaded']),'counts':inspected['counts']}
    if source_name:value['sourceZipName']=source_name
    if not path.exists():_write_json(path,value)
    else:_read_dataset(digest)
    return {'datasetId':digest,'datasetSha256':digest,'counts':inspected['counts'],'mode':'upload'}


@router.get('/api/analysis/grounded-v4/datasets/{dataset_id}/endpoints')
def endpoints(dataset_id:str):
    data=_read_dataset(dataset_id)
    try:facts,warnings=_facts(data['loaded'])
    except (ValueError,KeyError,TypeError) as error:raise HTTPException(422,{'code':'dataset_unreadable','message':str(error)}) from error
    nodes=[{'id':p,'name':facts.base.names.get(p) or p,'type':t} for p,t in sorted(facts.base.types.items())]
    return {'datasetId':dataset_id,'datasetSha256':dataset_id,'counts':data['counts'],'nodes':nodes,
            'entries':[x['id'] for x in nodes if not entry_problem(facts.base,x['id'])],
            'targets':[x['id'] for x in nodes if not target_problem(facts.base,x['id'])],'topologyWarnings':warnings}


@router.get('/api/analysis/grounded-v4/datasets/{dataset_id}/survey')
def task_survey(dataset_id:str):
    """Topology-only deterministic V4 survey. No reward, Q table, DP value, or run outcome is read."""
    data=_read_dataset(dataset_id);source_sha=_source_digest()
    cache=_store_root()/'surveys'/dataset_id/(source_sha+'.json')
    if cache.is_file():
        try:
            value=json.loads(cache.read_text(encoding='utf8'))
            if (value.get('selectorVersion')==SELECTOR_VERSION and value.get('surveySchema')==SURVEY_SCHEMA
                    and value.get('datasetSha256')==dataset_id):return value
        except (OSError,ValueError):pass
    try:facts,warnings=_facts(data['loaded']);value=survey_tasks(facts)
    except (ValueError,KeyError,TypeError) as error:
        raise HTTPException(422,{'code':'dataset_unreadable','message':str(error)}) from error
    config=CODE_ROOT/'configs/grounded_v2_c5_freeze.yaml'
    value.update(datasetSha256=dataset_id,topologyWarnings=warnings,contract={'modelVersion':MODEL_VERSION,'profile':'FULL_PROFILE','horizon':8,
      'reward':'C5 frozen','configSha256':hashlib.sha256(config.read_bytes()).hexdigest(),'episodes':50000,
      'demoContractVersion':DEMO_CONTRACT_VERSION,'greedyVersion':GREEDY_VERSION,'topologyGreedyVersion':TOPOLOGY_GREEDY_VERSION})
    _write_json(cache,value);return value


class StartRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    datasetId:str=Field(min_length=64,max_length=64)
    entry:str=Field(min_length=1,max_length=256)
    target:str=Field(min_length=1,max_length=256)
    selectionMode:Literal['auto','manual']='manual'
    selectionProfile:str|None=Field(default=None,max_length=32)
    selectorVersion:str|None=Field(default=None,max_length=64)


def _job_dir(job_id):
    if not _JOB.fullmatch(job_id):raise HTTPException(404,{'code':'analysis_not_found'})
    path=_store_root()/'jobs'/job_id
    if not path.is_dir():raise HTTPException(404,{'code':'analysis_not_found'})
    _no_links(path)
    return path


def _verified_result(directory):
    try:
        result=json.loads((directory/'result.json').read_text(encoding='utf8'))
        marker=json.loads((directory/'result.sha256.json').read_text(encoding='utf8'))
        if marker['sha256']!=_object_digest(result):return None
        return result
    except (OSError,ValueError,KeyError):return None


def _cached(key):
    directory=_store_root()/'cache'/key
    if not directory.is_dir():return None
    result=_verified_result(directory)
    if result is None or result.get('cache_key')!=key:raise HTTPException(409,{'code':'cache_corrupt'})
    # fail closed: an entry under a contract key must carry the current demo contract and H=8
    if result.get('demo_contract_version')!=DEMO_CONTRACT_VERSION or result.get('horizon')!=DEMO_HORIZON:
        raise HTTPException(409,{'code':'cache_corrupt','reason':'demo_contract_mismatch'})
    return result


def _active_processes():
    active=[];jobs=_store_root()/'jobs'
    if not jobs.is_dir():return active
    for path in jobs.iterdir():
        if not path.is_dir() or not _JOB.fullmatch(path.name) or _verified_result(path) is not None:continue
        try:
            marker=json.loads((path/'worker.json').read_text(encoding='utf8'))
            proc=psutil.Process(marker['pid'])
            if abs(proc.create_time()-marker['created'])<0.1 and proc.is_running():active.append(path.name)
        except (OSError,ValueError,KeyError,psutil.Error):pass
    return active


# Production guard limits of the demo worker (unchanged values). Tests pass smaller limits by patching these names.
MEMORY_LIMIT_BYTES=3*1024**3
TIMEOUT_SECONDS=1800
POLL_SECONDS=.25
STOP_GRACE_SECONDS=5.0
_TREES={}
_ORPHANED=set()          # jobs whose monitor ended while job processes were still alive; kept registered for cleanup
_MONITOR_FAILED={}       # job id -> short failure record (in memory, so status is 'failed' even if error.json is unwritable)
_SHUTDOWN_LOCK=threading.Lock()  # serialises shutdown callers; never held by the monitor
_STARTING=set()          # job ids reserved by start_job while _spawn_worker runs outside _LOCK (keeps 'busy' correct)
_SHUTDOWN_EPOCH=[0]      # bumped by every shutdown; a start that sees it change before registering aborts itself
_LOG=logging.getLogger('rladpath.grounded_v4')


class WorkerSpawnFailed(Exception):
    def __init__(self,phase):
        super().__init__(phase);self.phase=phase


def _unmonitored_stop(proc):
    """Cleanup when no JobTree exists. Descendants are a one-off snapshot (PID + creation time, younger than the spawned
    process); the spawned process is stopped through its Popen handle, so a reused PID cannot be hit."""
    kids=[];enumerated=False
    try:
        root=psutil.Process(proc.pid);created=root.create_time()
        kids=[(c,c.create_time()) for c in root.children(recursive=True)]
        kids=[(c,t) for c,t in kids if t+0.05>=created];enumerated=True
    except psutil.Error:
        pass
    for child,stamp in kids:
        try:
            if abs(child.create_time()-stamp)<=0.05:child.kill()
        except psutil.Error:
            pass
    try:
        if proc.poll() is None:proc.kill()
        proc.wait(timeout=STOP_GRACE_SECONDS)
    except Exception:
        pass
    psutil.wait_procs([c for c,_ in kids],timeout=STOP_GRACE_SECONDS)
    alive=[c.pid for c,stamp in kids if _same_alive(c,stamp)]+([] if proc.poll() is not None else [proc.pid])
    return {'descendants_enumerated':enumerated,'killed_descendants':sorted(c.pid for c,_ in kids)},sorted(alive)


def _same_alive(proc,stamp):
    try:return proc.is_running() and abs(proc.create_time()-stamp)<=0.05 and proc.status()!=psutil.STATUS_ZOMBIE
    except psutil.Error:return False


def _abort_spawn(directory,phase,error,proc,tree):
    """The start chain failed before the monitor took over: stop what was created (bounded, escalating), confirm
    survivors, record the failure (log fallback), and keep any survivor registered for shutdown."""
    job_id=directory.name;stop=stop_error=None;exit_code=None
    if tree is not None:
        try:stop=tree.stop(STOP_GRACE_SECONDS)
        except Exception as exc:stop_error=''.join(traceback.format_exception(exc))
        try:
            if proc.poll() is None:proc.kill()
            exit_code=proc.wait(timeout=STOP_GRACE_SECONDS)
        except Exception:pass
        survivors=_alive_pids(tree)
        if survivors is not None and proc.poll() is None and proc.pid not in survivors:survivors=sorted([*survivors,proc.pid])
    elif proc is not None:
        stop,survivors=_unmonitored_stop(proc);exit_code=proc.poll()
    else:
        survivors=[]  # nothing was started
    detail={'code':'worker_spawn_failed','job':job_id,'phase':phase,'exception_type':type(error).__name__,
            'message':str(error),'traceback':''.join(traceback.format_exception(error)),
            'spawned_pid':proc.pid if proc is not None else None,
            'spawned_create_time':tree.root_create_time if tree is not None else None,
            'tree_confirmed':tree is not None,'tree_stop':stop,'stop_error':stop_error,'survivors':survivors,
            'exit_code':exit_code,'time_utc':datetime.now(timezone.utc).isoformat()}
    short={'code':'worker_spawn_failed','phase':phase,'message':f'{type(error).__name__}: {error}','survivors':survivors,
           'detail':'spawn_failure.json'}
    keep=survivors is None or bool(survivors)
    with _LOCK:
        _MONITOR_FAILED[job_id]=short
        if keep:  # not confirmed stopped: stays managed so shutdown / prune can still act on it
            if proc is not None:_WORKERS[job_id]=proc
            if tree is not None:_TREES[job_id]=tree
            _ORPHANED.add(job_id)
        else:
            _WORKERS.pop(job_id,None);_TREES.pop(job_id,None);_ORPHANED.discard(job_id)
    _LOG.error('worker_spawn_failed job=%s phase=%s survivors=%s\n%s',job_id,phase,survivors,detail['traceback'])
    for name,payload in (('spawn_failure.json',detail),('error.json',short)):
        try:
            if name=='error.json' and (directory/'error.json').exists():continue
            _write_json(directory/name,payload)
        except Exception as exc:
            _LOG.error('worker_spawn_failed job=%s: could not write %s: %r',job_id,name,exc)


def _publish_cache(key,result):
    """All-or-nothing cache entry: both files are written into a staging folder, then one rename. A failure leaves no
    cache/<key> (a half-written entry would be reported as cache_corrupt). An existing entry is kept."""
    root=_store_root()/'cache';final=root/key
    staging=root/f'.staging-{key}-{uuid.uuid4().hex}'
    try:
        _write_json(staging/'result.json',result);_write_json(staging/'result.sha256.json',{'sha256':_object_digest(result)})
        try:os.rename(staging,final)
        except OSError:
            if not final.is_dir():raise
    finally:
        if staging.exists():shutil.rmtree(staging,ignore_errors=True)


def _alive_pids(tree):
    """Identity-checked live members (PID + creation time). None when the check itself fails (treated as not confirmed)."""
    try:return sorted(p.pid for p in tree.alive())
    except Exception:return None


def _monitor_failed(directory,proc,tree,error):
    """Supervision itself failed. Stop the job tree first (bounded, escalating), then record; recording errors never
    prevent the stop and fall back to the log. Returns the PIDs still alive (None = could not be confirmed)."""
    stop=stop_error=None
    try:stop=tree.stop(STOP_GRACE_SECONDS)
    except Exception as exc:
        stop_error=''.join(traceback.format_exception(exc))
        try:proc.kill()
        except Exception:pass
    try:proc.wait(timeout=STOP_GRACE_SECONDS)
    except Exception:pass
    survivors=_alive_pids(tree)
    detail={'code':'monitoring_failed','job':directory.name,'exception_type':type(error).__name__,'message':str(error),
            'traceback':''.join(traceback.format_exception(error)),'spawned_pid':proc.pid,
            'spawned_create_time':tree.root_create_time,'tree_stop':stop,'stop_error':stop_error,'survivors':survivors,
            'time_utc':datetime.now(timezone.utc).isoformat()}
    short={'code':'monitoring_failed','message':f'{type(error).__name__}: {error}','survivors':survivors,
           'detail':'monitor_failure.json'}
    with _LOCK:_MONITOR_FAILED[directory.name]=short
    _LOG.error('monitoring_failed job=%s survivors=%s\n%s',directory.name,survivors,detail['traceback'])
    for name,payload in (('monitor_failure.json',detail),('error.json',short)):
        try:
            if name=='error.json' and (directory/'error.json').exists():continue  # keep the worker's own error record
            _write_json(directory/name,payload)
        except Exception as exc:
            _LOG.error('monitoring_failed job=%s: could not write %s: %r',directory.name,name,exc)
    return survivors


def _release(job_id,tree,survivors=None):
    """Unregister a job only when no job process is alive; otherwise keep it (shutdown can still find and stop it)."""
    alive=_alive_pids(tree)
    if alive is None:alive=survivors if survivors else ['unconfirmed']
    with _LOCK:
        if alive:_ORPHANED.add(job_id)
        else:
            _WORKERS.pop(job_id,None);_TREES.pop(job_id,None);_ORPHANED.discard(job_id)


def _prune_orphaned():
    """Drop registered orphans whose processes have since ended (cheap identity check, no waiting, no retry loop)."""
    with _LOCK:entries=[(job_id,_TREES.get(job_id)) for job_id in list(_ORPHANED)]
    for job_id,tree in entries:
        if tree is None:  # start failed before a JobTree existed: only the Popen handle can be checked
            with _LOCK:
                proc=_WORKERS.get(job_id)
                if proc is None or proc.poll() is not None:_WORKERS.pop(job_id,None);_ORPHANED.discard(job_id)
        elif _alive_pids(tree)==[]:
            _release(job_id,tree)


def _worker_command(request):
    return [sys.executable,'-u','-X','faulthandler','-m','rladpath.api.grounded_v4_worker',str(request)]


def _spawn_worker(directory):
    """Spawn the (locked) demo worker and supervise its whole process tree (rladpath.runtime.process_tree.JobTree):
    in a Windows venv the spawned PID is a launcher and the work runs in its child."""
    request=directory/'request.json'
    env=os.environ.copy();env['PYTHONPATH']=str(CODE_ROOT/'src')+os.pathsep+env.get('PYTHONPATH','')
    env['PYTHONUNBUFFERED']='1';env['PYTHONFAULTHANDLER']='1';env['PYTHONDONTWRITEBYTECODE']='1'
    flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    with _LOCK:epoch=_SHUTDOWN_EPOCH[0]
    proc=tree=created=None;phase='open_logs'
    def watch():
        began=time.monotonic();peak=0;reason=None;guard=None;tree_stop=None;samples=incomplete=0;survivors=None
        try:
            while proc.poll() is None:
                sample=tree.sample();samples+=1;incomplete+=0 if sample['complete'] else 1
                peak=max(peak,sample['peak_sum_bytes'])
                if peak>=MEMORY_LIMIT_BYTES:reason='memory_guard'
                elif time.monotonic()-began>=TIMEOUT_SECONDS:reason='timeout'
                if reason:
                    guard={'source':reason,'pid':proc.pid,'peak_tree_bytes':peak,'memory_limit_bytes':MEMORY_LIMIT_BYTES,
                           'timeout_seconds':TIMEOUT_SECONDS,'elapsed_seconds':time.monotonic()-began}
                    _write_json(directory/'termination.json',guard)
                    tree_stop=tree.stop(STOP_GRACE_SECONDS);break
                time.sleep(POLL_SECONDS)
            try:code=proc.wait(timeout=STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:proc.kill();code=proc.wait(timeout=STOP_GRACE_SECONDS)
            leftover=tree.stop(STOP_GRACE_SECONDS)  # descendants still alive after the spawned process ended
            if reason is None:
                try:
                    marker=json.loads((directory/'termination.json').read_text(encoding='utf8'))
                    if marker.get('pid')==proc.pid and marker.get('source')=='external_termination':reason='external_termination'
                except (OSError,ValueError):pass
            result=_verified_result(directory)
            try:error=json.loads((directory/'error.json').read_text(encoding='utf8'))
            except (OSError,ValueError):error=None
            classification=classify_termination(code,reason,result is not None,error)
            if code==0 and result is not None:  # publish before exit.json: a failed publish must not look completed
                request_data=json.loads(request.read_text(encoding='utf8'))
                _publish_cache(request_data['cache_key'],result)
            _write_json(directory/'exit.json',{'exit_code':code,'termination_source':classification,
                                               'peak_rss_bytes':peak,'memory_measure':MEMORY_MEASURE,
                                               'monitoring':{'samples':samples,'incomplete_samples':incomplete},
                                               'process_identity':{'spawned_pid':proc.pid,'spawned_create_time':created,
                                                                   'members_seen':tree.members_seen()},
                                               'guard_action':guard,'tree_stop':tree_stop,'leftover_stop':leftover,
                                               'elapsed_seconds':time.monotonic()-began})
            if not (code==0 and result is not None) and not (directory/'error.json').exists():
                _write_json(directory/'error.json',{'code':reason or 'worker_failed','exit_code':code})
        except BaseException as error:  # supervision failed: never abandon the job's processes
            survivors=_monitor_failed(directory,proc,tree,error)
        finally:
            _release(directory.name,tree,survivors)
    # Ownership: until the monitor thread has started, this function cleans up (_abort_spawn); afterwards watch() does.
    try:
        with (directory/'stdout.log').open('xb') as stdout,(directory/'stderr.log').open('xb') as stderr:
            phase='popen'
            proc=subprocess.Popen(_worker_command(request),cwd=CODE_ROOT,env=env,stdout=stdout,stderr=stderr,creationflags=flags)
        phase='job_tree';tree=JobTree(proc.pid);created=tree.root_create_time
        phase='worker_json'
        _write_json(directory/'worker.json',{'pid':proc.pid,'created':created,'started':datetime.now(timezone.utc).isoformat()})
        phase='register'
        with _LOCK:
            if _SHUTDOWN_EPOCH[0]!=epoch:
                phase='shutdown_during_start';raise RuntimeError('API shutdown started while the worker was starting')
            _WORKERS[directory.name]=proc;_TREES[directory.name]=tree
        phase='monitor_start'
        threading.Thread(target=watch,name='v4-worker-monitor',daemon=True).start()
    except BaseException as error:
        _abort_spawn(directory,phase,error,proc,tree)
        if isinstance(error,Exception):raise WorkerSpawnFailed(phase) from error
        raise


def stop_workers_on_shutdown():
    """Cancel path: stop each running job's whole process tree (bounded waits, escalation, survivors recorded)."""
    with _SHUTDOWN_LOCK:  # one shutdown at a time: concurrent callers must not replace the same files together
        with _LOCK:
            _SHUTDOWN_EPOCH[0]+=1  # a start that has not registered yet will abort itself
            workers=[(job_id,proc,_TREES.get(job_id),job_id in _ORPHANED) for job_id,proc in _WORKERS.items()]
        for job_id,proc,tree,orphaned in workers:  # _LOCK is not held while processes are stopped
            # a spawned process that already exited can still have live descendants (e.g. after a monitor failure)
            if proc.poll() is not None and (tree is None or _alive_pids(tree)==[]):continue
            directory=_store_root()/'jobs'/job_id
            marker={'source':'external_termination','actor':'api_shutdown','pid':proc.pid}
            try:
                if not orphaned:_write_json(directory/'termination.json',marker)  # read by the live monitor only
            except Exception as exc:
                _LOG.error('shutdown job=%s: could not write termination.json: %r',job_id,exc)
            stopped=tree.stop(STOP_GRACE_SECONDS) if tree is not None else None
            if tree is None:proc.terminate()  # no tree recorded (should not happen for spawned workers): old behaviour
            try:proc.wait(timeout=STOP_GRACE_SECONDS)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=STOP_GRACE_SECONDS)
            try:  # separate file: termination.json may be open in the monitor thread (Windows replace race)
                _write_json(directory/'shutdown_stop.json',{**marker,'tree_stop':stopped,'orphaned_before_shutdown':orphaned})
            except Exception as exc:
                _LOG.error('shutdown job=%s: could not write shutdown_stop.json: %r stop=%s',job_id,exc,stopped)
            if orphaned:  # its monitor ended (or never started); nobody else unregisters it
                if tree is not None:_release(job_id,tree)
                elif proc.poll() is not None:
                    with _LOCK:_WORKERS.pop(job_id,None);_ORPHANED.discard(job_id)


def _trainable_preflight(facts,entry,target,horizon=8):
    """Same first step as env.goal_a_v4.mdp.build_task (bounded goal slice + shortest witness, default state limit), run
    before any job folder or worker exists. Returns None when the pair has a witness of length >= 1; otherwise the structured
    reason the pair is not a path-learning task. Read-only: no reward, Q table, DP value or prior outcome is used."""
    base={'entry':entry,'target':target,'horizon':horizon}
    try:
        probe,_=build_goal_slice(facts,entry,target,horizon)
        witness,searched=shortest_witness(probe,horizon)
    except SpaceExplosion as error:
        return {**base,'taskStatus':INCONCLUSIVE,'reasonCode':'state_limit_exceeded','searchedStates':None,'message':str(error)}
    except (RuntimeError,ValueError) as error:
        return {**base,'taskStatus':INCONCLUSIVE,'reasonCode':'slice_build_failed','searchedStates':None,'message':str(error)}
    if witness is None:
        return {**base,'taskStatus':NO_PATH,'reasonCode':'search_completed_without_witness','searchedStates':searched}
    if len(witness)==0:
        return {**base,'taskStatus':GOAL_SATISFIED,'reasonCode':'goal_holds_in_initial_state','searchedStates':searched,'dStar':0}
    return None


@router.post('/api/analysis/grounded-v4',status_code=202)
def start_job(req:StartRequest):
    data=_read_dataset(req.datasetId)
    try:facts,_=_facts(data['loaded'])
    except (ValueError,KeyError,TypeError) as error:raise HTTPException(422,{'code':'dataset_unreadable','message':str(error)}) from error
    if entry_problem(facts.base,req.entry) or target_problem(facts.base,req.target):
        raise HTTPException(422,{'code':'bad_endpoints'})
    # Fail closed: Q-learning starts only for a pair with a witness of length >= 1. No job folder, no worker, no cache lookup
    # for a pair with no path within H=8, a goal already satisfied at the start, or an inconclusive search.
    refusal=_trainable_preflight(facts,req.entry,req.target)
    if refusal is not None:
        raise HTTPException(409,{'code':'task_not_trainable','trainingStarted':False,**refusal})
    config=CODE_ROOT/'configs/grounded_v2_c5_freeze.yaml';config_sha=hashlib.sha256(config.read_bytes()).hexdigest()
    source_sha=_source_digest()
    identity=make_cache_identity(dataset_sha256=req.datasetId,entry=req.entry,target=req.target,config_sha256=config_sha,source_sha256=source_sha)
    with _LOCK:
        cached=_cached(identity)
        if cached is None and _ORPHANED:_prune_orphaned()
        if cached is None and (_WORKERS or _STARTING or _active_processes()):raise HTTPException(429,{'code':'busy'})
        job_id=uuid.uuid4().hex;directory=_store_root()/'jobs'/job_id
        _no_links(directory);directory.mkdir(parents=True,exist_ok=False)
        names=dict(facts.base.names)
        request={'dataset_id':req.datasetId,'dataset_path':str(_dataset_path(req.datasetId)),
                 'entry':req.entry,'target':req.target,'cache_key':identity,'config_sha256':config_sha,'source_sha256':source_sha,
                 'selection_mode':req.selectionMode,'manifest_seed':20261104,'q_seed':1,'episodes':50000,
                 'horizon':DEMO_HORIZON,'demo_contract_version':DEMO_CONTRACT_VERSION,'greedy_version':GREEDY_VERSION,
                 'topology_greedy_version':TOPOLOGY_GREEDY_VERSION,
                 'selection_profile':req.selectionProfile,'selector_version':req.selectorVersion,
                 'entry_name':names.get(req.entry),'target_name':names.get(req.target),'source_zip_name':data.get('sourceZipName'),
                 'started':datetime.now(timezone.utc).isoformat()}
        _write_json(directory/'request.json',request)
        if cached is not None:
            _write_json(directory/'result.json',cached);_write_json(directory/'result.sha256.json',{'sha256':_object_digest(cached)})
            _write_json(directory/'progress.json',{'stage':'complete','cache':'hit'})
            return {'analysisId':job_id,'status':'completed','cache':'hit','result':cached}
        _write_json(directory/'progress.json',{'stage':'queued','cache':'miss'})
        _STARTING.add(job_id)  # reservation: the spawn below runs without _LOCK (it may wait for processes to stop)
    try:_spawn_worker(directory)
    except WorkerSpawnFailed as error:  # _spawn_worker already stopped what it started and recorded the failure
        raise HTTPException(500,{'code':'worker_spawn_failed'}) from error
    finally:
        with _LOCK:_STARTING.discard(job_id)
    return {'analysisId':job_id,'status':'queued','cache':'miss'}


_STOP_ACTION_ID='__GOAL_A_V3_VOLUNTARY_STOP__'
_DEMO_NOTE='Uploaded-dataset demo result; not part of the 615 registered research runs.'


def _request_record(directory):
    try:return json.loads((directory/'request.json').read_text(encoding='utf8'))
    except (OSError,ValueError):return {}


@functools.lru_cache(maxsize=8)
def _dataset_labels(dataset_id):
    """Names/types of a stored upload. Safe to cache: the store is content-addressed and _read_dataset re-verifies it."""
    data=_read_dataset(dataset_id)
    facts,_=_facts(data['loaded'])
    return dict(facts.base.names),dict(facts.base.types)


def _labels(dataset_id):
    try:return _dataset_labels(dataset_id)
    except (HTTPException,ValueError,KeyError,TypeError):return {},{}


def _task_identity(directory):
    request=_request_record(directory)
    stored=_verified_result(directory) or {}
    dataset_id=request.get('dataset_id')
    names,_=_labels(dataset_id) if isinstance(dataset_id,str) and _SHA.fullmatch(dataset_id) else ({},{})
    entry=request.get('entry');target=request.get('target')
    return {'datasetSha256':dataset_id,'entry':entry,'target':target,
            'entryName':request.get('entry_name') or names.get(entry),'targetName':request.get('target_name') or names.get(target),
            'sourceZipName':request.get('source_zip_name'),
            'selectionMode':request.get('selection_mode','manual'),
            'selectionProfile':request.get('selection_profile'),'selectorVersion':request.get('selector_version'),
            'configSha256':request.get('config_sha256'),'profile':'FULL_PROFILE','modelVersion':MODEL_VERSION,
            'started':request.get('started'),'manifestSeed':request.get('manifest_seed'),'qSeed':request.get('q_seed'),
            'episodes':request.get('episodes'),
            # None for analyses made before the fixed-H8 contract: their 'greedy' is the historical TopologyGreedy
            'horizon':request.get('horizon') or stored.get('horizon'),
            'demoContractVersion':request.get('demo_contract_version') or stored.get('demo_contract_version'),
            'greedyVersion':request.get('greedy_version') or stored.get('greedy_version'),
            'topologyGreedyVersion':request.get('topology_greedy_version') or stored.get('topology_greedy_version')}


@router.get('/api/analysis/grounded-v4/{analysis_id}')
def status(analysis_id:str):
    directory=_job_dir(analysis_id)
    result=_verified_result(directory)
    task=_task_identity(directory)
    try:progress=json.loads((directory/'progress.json').read_text(encoding='utf8'))
    except (OSError,ValueError):progress={'stage':'unknown'}
    try:exit_record=json.loads((directory/'exit.json').read_text(encoding='utf8'))
    except (OSError,ValueError):exit_record={}
    base={'analysisId':analysis_id,'mode':'demo','partOfRegistered615':False,'task':task}
    if result is not None and (progress.get('cache')=='hit' or
                               (exit_record.get('exit_code')==0 and exit_record.get('termination_source')=='completed')):
        return {**base,'status':'completed','result':result,'cache':progress.get('cache','miss')}
    if (directory/'error.json').is_file():
        try:error=json.loads((directory/'error.json').read_text(encoding='utf8'))
        except (OSError,ValueError):error={'code':'error_unreadable'}
        return {**base,'status':'failed','error':error}
    if analysis_id in _MONITOR_FAILED:  # error.json could not be written: still never report 'running'
        return {**base,'status':'failed','error':_MONITOR_FAILED[analysis_id]}
    active=analysis_id in _WORKERS or analysis_id in _STARTING or analysis_id in _active_processes()
    return {**base,'status':'running' if active else 'interrupted','progress':progress}


@router.get('/api/analysis/grounded-v4/history/list')
def history():
    root=_store_root()/'jobs'
    if not root.is_dir():return {'analyses':[]}
    paths=[p for p in root.iterdir() if p.is_dir() and _JOB.fullmatch(p.name)]
    def started(path):
        return str(_request_record(path).get('started',''))
    paths.sort(key=lambda path:(started(path),path.name),reverse=True)
    rows=[]
    for path in paths:
        row=status(path.name)
        # History is a list of pointers; the full result is fetched by id when a row is opened.
        row.pop('result',None)
        rows.append(row)
    return {'analyses':rows}


@router.delete('/api/analysis/grounded-v4/history/{analysis_id}')
def delete_history(analysis_id:str):
    """Soft-delete one terminal upload-analysis job; active work is never removed."""
    directory=_job_dir(analysis_id)
    current=status(analysis_id)
    if current.get('status') in ('queued','running'):
        raise HTTPException(409,{'code':'analysis_in_progress'})
    transaction=uuid.uuid4().hex
    trash_root=_store_root()/'trash'/'history';trash_root.mkdir(parents=True,exist_ok=True)
    destination=trash_root/transaction
    if destination.exists():raise HTTPException(409,{'code':'trash_collision'})
    os.replace(directory,destination)
    _write_json(destination/'trash.json',{'transactionId':transaction,'analysisId':analysis_id,
      'deletedAt':datetime.now(timezone.utc).isoformat()})
    return {'analysisId':analysis_id,'transactionId':transaction,'deleted':True,'restorable':True}


def _completed(analysis_id):
    row=status(analysis_id);result=row.get('result')
    if result is None:raise HTTPException(409,{'code':'result_not_ready'})
    return row,result


def _membership_block(task,result):
    """Supporting-MemberOf provenance from the snapshot pinned by the analysis' dataset SHA. Fail-closed: a missing or
    unreadable snapshot yields provenanceStatus 'snapshot_unavailable' and no fabricated edge."""
    dataset_sha=task.get('datasetSha256')
    if not (isinstance(dataset_sha,str) and _SHA.fullmatch(dataset_sha)):
        return membership_provenance(None,{},result,task.get('entry'),task.get('target'),dataset_sha),{}
    try:
        data=_read_dataset(dataset_sha);facts,_=_facts(data['loaded'])   # _read_dataset re-verifies the content digest
        loaded=data['loaded']
    except (HTTPException,ValueError,KeyError,TypeError):
        facts,loaded=None,{}
    return membership_provenance(facts,loaded,result,task.get('entry'),task.get('target'),dataset_sha),loaded


@router.get('/api/analysis/grounded-v4/{analysis_id}/graph')
def graph(analysis_id:str):
    """Read-only presentation adapter over a stored result + its stored upload. Never retrains, never edits the model."""
    row,result=_completed(analysis_id)
    task=row['task'];names,types=_labels(task['datasetSha256'] or '')
    actions=result.get('actions') or {}
    if _STOP_ACTION_ID in actions:raise HTTPException(500,{'code':'stop_in_action_manifest'})
    membership,_=_membership_block(task,result)
    edges=[];node_ids=set(x for x in (task['entry'],task['target']) if x)
    for aid,edge in sorted(actions.items()):
        scope=[x for x in (edge.get('scope_path') or []) if isinstance(x,str)]
        edges.append({'id':aid,'type':edge.get('type'),'source':edge.get('source'),'target':edge.get('target'),
                      'capability':edge.get('capability'),'scope_path':scope})
        node_ids.update(x for x in (edge.get('source'),edge.get('target')) if isinstance(x,str))
    node_ids.update(membership['contextNodeIds'])
    known=set(actions)
    def ids(values):return [x for x in (values or []) if x in known and x!=_STOP_ACTION_ID]
    removed={m:ids((result.get('remediation') or {}).get(m,{}).get('removed')) for m in _methods(result)}
    return {'analysisId':analysis_id,'mode':'demo','partOfRegistered615':False,'note':_DEMO_NOTE,
            'graphSchemaVersion':membership['graphSchemaVersion'],
            'datasetSha256':task['datasetSha256'],'entry':task['entry'],'target':task['target'],'horizon':result.get('horizon'),
            'demoContractVersion':result.get('demo_contract_version'),
            'nodes':[{'id':n,'name':names.get(n) or n,'type':types.get(n,'Unknown')} for n in sorted(node_ids)],
            'edges':edges,'contextEdges':membership['contextEdges'],
            'overlayContext':membership['overlayContext'],'provenanceStatus':membership['provenanceStatus'],
            'membershipComplete':membership['membershipComplete'],
            'overlays':{'witness':ids(result.get('witness')),'dijkstra_path':ids(result.get('dijkstra_path')),
                        'removed_by_occupancy':removed},
            'policyTraces':{'q':None,'dp':None,'greedy':None,
                            'reason':'The stored result keeps the Q-table SHA-256 and exact-evaluation metrics only; no step-by-step '
                                     'Q, DP or Greedy trajectory was saved, so no per-method path is drawn for them.'},
            'stopIsEdge':False}


def _methods(result):
    """Method keys present in a stored result, in display order (older results have no 'topology_greedy')."""
    present=set(result.get('metrics') or {})|set(result.get('remediation') or {})
    return [m for m in METHOD_KEYS if m in present]


def _method_labels(result):
    """Before the fixed-H8 contract, 'greedy' WAS the historical TopologyGreedy: label it so, never as Myopic."""
    current=result.get('demo_contract_version')==DEMO_CONTRACT_VERSION
    names={'q':'Q-learning','dijkstra':'Dijkstra','dp':'DP','topology_greedy':'Topology Greedy (historical lookahead)',
           'greedy':'Myopic Greedy' if current else 'Topology Greedy (historical lookahead)'}
    return [(m,names[m]) for m in _methods(result)]


_FORMULA_PREFIX=('=','+','-','@','\t','\r')


def _cell(value):
    """CSV cell: numbers stay numeric; text that a spreadsheet would execute as a formula is neutralised."""
    if value is None:return ''
    if isinstance(value,bool):return 'true' if value else 'false'
    if isinstance(value,(int,float)):return repr(value) if isinstance(value,float) else str(value)
    text=str(value)
    return "'"+text if text.startswith(_FORMULA_PREFIX) else text


def _export_header(row,result):
    task=row['task']
    return {'mode':'demo','part_of_registered_615':False,'note':_DEMO_NOTE,'analysis_id':row['analysisId'],
            'dataset_sha256':task['datasetSha256'],'entry':task['entry'],'entry_name':task['entryName'],
            'target':task['target'],'target_name':task['targetName'],'model_version':result.get('model_version'),
            'profile':task.get('profile','FULL_PROFILE'),'selection_mode':task.get('selectionMode'),
            'selection_profile':task.get('selectionProfile'),'selector_version':task.get('selectorVersion'),
            'c5_config_sha256':task.get('configSha256'),
            'horizon':result.get('horizon'),'d_star':result.get('d_star'),'manifest_seed':result.get('manifest_seed'),
            'q_seed':result.get('q_seed'),'episodes':result.get('episodes'),'q_sha256':result.get('q_sha256'),
            'cache_key':result.get('cache_key'),'demo_contract_version':result.get('demo_contract_version'),
            'greedy_version':result.get('greedy_version'),'topology_greedy_version':result.get('topology_greedy_version'),
            'method_labels':{m:label for m,label in _method_labels(result)}}


@router.get('/api/analysis/grounded-v4/{analysis_id}/export')
def export(analysis_id:str,format:str='json'):
    row,result=_completed(analysis_id)
    header=_export_header(row,result)
    if format=='json':
        # Result fields stay at the top level (existing consumers); identity fields are added. Overlapping keys
        # (horizon, model_version, seeds, q_sha256, cache_key) carry the same value in both.
        return {**result,**header}
    if format=='md':
        lines=['# Uploaded task — demo result','','> '+_DEMO_NOTE,'','| Field | Value |','|---|---|']
        lines+=[f'| {k} | `{str(v).replace("|","/")}` |' for k,v in header.items() if k not in ('note','method_labels')]
        lines+=['','| Method | Key | Expected return | P(goal) | P(detected) | Expected actions |','|---|---|---|---|---|---|']
        for m,label in _method_labels(result):
            x=(result.get('metrics') or {}).get(m,{})
            lines.append(f"| {label} | {m} | {x.get('return')} | {x.get('p_goal')} | {x.get('p_detected')} | {x.get('expected_real_actions')} |")
        lines+=['','## Witness topology (existence proof, not a policy)','']
        for i,aid in enumerate(result.get('witness') or [],1):
            e=(result.get('actions') or {}).get(aid,{})
            lines.append(f"{i}. {e.get('type')}: {e.get('source')} → {e.get('target')} ({e.get('capability')})")
        lines+=['','```json',json.dumps(result,indent=2,sort_keys=True),'```','']
        return Response('\n'.join(lines),media_type='text/markdown; charset=utf-8',
                        headers={'Content-Disposition':f'attachment; filename="demo_{analysis_id}.md"'})
    if format=='csv':
        import csv,io
        identity=['mode','part_of_registered_615','dataset_sha256','entry','target','model_version','profile',
                  'selection_mode','selection_profile','selector_version','c5_config_sha256','horizon','analysis_id',
                  'demo_contract_version','greedy_version','topology_greedy_version']
        fields=identity+['record','method','metric','value','step','action_id','action_type','source','target_node','capability']
        stream=io.StringIO(newline='');writer=csv.writer(stream,lineterminator='\n');writer.writerow(fields)
        base=[header[k] for k in identity]
        for m in _methods(result):
            for metric,value in sorted(((result.get('metrics') or {}).get(m) or {}).items()):
                writer.writerow([_cell(x) for x in base+['metric',m,metric,value,'','','','','','']])
        actions=result.get('actions') or {}
        def steps(record,method,ids):
            for i,aid in enumerate(ids or [],1):
                e=actions.get(aid,{})
                writer.writerow([_cell(x) for x in base+[record,method,'','',i,aid,e.get('type'),e.get('source'),e.get('target'),e.get('capability')]])
        steps('witness_step','',result.get('witness'))
        steps('dijkstra_path_step','dijkstra',result.get('dijkstra_path'))
        for m in _methods(result):
            steps('removed_by_occupancy',m,((result.get('remediation') or {}).get(m) or {}).get('removed'))
        return Response(stream.getvalue(),media_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition':f'attachment; filename="demo_{analysis_id}.csv"'})
    raise HTTPException(422,{'code':'bad_export_format'})
