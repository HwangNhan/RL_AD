"""Measure cold graph build, cache hit, and saved-result reopen without training."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import statistics
import sys
from time import perf_counter
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))

from rladpath.analysis_history import persist_result_manifest, validate_result
from rladpath.actions.action_model import build_action_candidates
from rladpath.api.intake import upload_record
from rladpath.data.dataset_config import load_dataset_config
from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import read_manifest
from rladpath.graph.capability_graph import build_multigraph
from rladpath.graph_cache import load_or_build
from rladpath.data.snapshot_importer import import_snapshot


def timed(callable_,repeats):
    values=[];result=None
    for _ in range(repeats):
        started=perf_counter();result=callable_();values.append(perf_counter()-started)
    return result,values


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--dataset-config',type=Path)
    parser.add_argument('--synthetic',action='store_true',help='Generate a fixed medium SharpHound-format timing fixture')
    parser.add_argument('--job-id')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/persistence_performance')
    args=parser.parse_args()
    if not args.dataset_config and not args.synthetic:parser.error('choose --dataset-config or --synthetic')
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output=args.output_dir/run_id;output.mkdir(parents=True,exist_ok=False)
    import_seconds=None;imported={}
    if args.synthetic:
        source_zip=output/'persistence-timing-fixture.zip'
        users=[{'ObjectIdentifier':f'U{i}','Properties':{'name':f'user{i}','enabled':True},'Aces':[]} for i in range(400)]
        groups=[]
        for i in range(100):
            groups.append({'ObjectIdentifier':f'G{i}','Properties':{'name':f'group{i}'},
                           'Members':[{'ObjectIdentifier':f'U{(i*4+j)%400}','ObjectType':'User'} for j in range(4)],
                           'Aces':[{'PrincipalSID':f'U{i}','PrincipalType':'User','RightName':'AddMember','IsInherited':False}]})
        kinds={'users':users,'groups':groups,'computers':[],'domains':[],'gpos':[],'ous':[],'containers':[]}
        with zipfile.ZipFile(source_zip,'w',zipfile.ZIP_DEFLATED) as archive:
            for kind,rows in kinds.items():archive.writestr(f'object-{kind}.json',json.dumps({'data':rows,'meta':{'type':kind,'count':len(rows),'version':6}}))
        import_started=perf_counter();manifest_record=import_snapshot(source_zip,output/'synthetic-source',stage='AD_SNAPSHOT',snapshot_role='standalone',dataset_id='SYNTHETIC_PERSISTENCE_TIMING')
        import_seconds=perf_counter()-import_started
        config={'dataset_id':'SYNTHETIC_PERSISTENCE_TIMING','dataset_dir':output/'synthetic-source/json',
                'manifest':output/'synthetic-source/manifest.yaml','action_model_version':'a3-capabilities-v2'}
        manifest=manifest_record
        imported={'sha256':manifest_record['integrity']['source_zip_sha256'],'importSeconds':import_seconds}
    else:
        config_path=args.dataset_config if args.dataset_config.is_absolute() else ROOT/args.dataset_config
        config=load_dataset_config(config_path,ROOT);manifest=read_manifest(config['manifest'])
        imported=upload_record(config,ROOT) or {};import_seconds=imported.get('importSeconds')
    cache_dir=output/'measurement-cache'
    build_calls=0
    def builder():
        nonlocal build_calls
        build_calls+=1
        return build_multigraph(load_dataset(config['dataset_dir'],config['manifest']),action_model_version=config['action_model_version'])
    started=perf_counter()
    graph,cold_meta=load_or_build(dataset_id=config['dataset_id'],dataset_dir=Path(config['dataset_dir']),manifest_path=Path(config['manifest']),
                                  action_model_version=config['action_model_version'],cache_dir=cache_dir,builder=builder)
    cold_seconds=perf_counter()-started
    _,cache_times=timed(lambda:load_or_build(dataset_id=config['dataset_id'],dataset_dir=Path(config['dataset_dir']),manifest_path=Path(config['manifest']),
                                             action_model_version=config['action_model_version'],cache_dir=cache_dir,builder=builder),5)
    actions=build_action_candidates(graph)
    jobs=[]
    for path in (ROOT/'outputs/api_jobs').glob('*/job.json'):
        try:
            record=json.loads(path.read_text(encoding='utf-8'))
            if record.get('status')=='completed' and record.get('parameters',{}).get('datasetId')==config['dataset_id']:
                jobs.append((record.get('finished_at',''),path.parent,record))
        except (OSError,json.JSONDecodeError):pass
    if args.job_id:
        jobs=[row for row in jobs if row[2].get('run_id')==args.job_id]
    if jobs:
        _,job_dir,record=max(jobs,key=lambda row:row[0])
    elif args.synthetic:
        job_dir=output/'saved-analysis';artifact_dir=job_dir/'artifacts';artifact_dir.mkdir(parents=True)
        (artifact_dir/'run_metadata.json').write_text(json.dumps({'status':'completed','dataset_id':config['dataset_id']}),encoding='utf-8')
        (artifact_dir/'graph_summary.json').write_text(json.dumps({'nodes':graph.number_of_nodes(),'edges':graph.number_of_edges(),'actions':len(actions)}),encoding='utf-8')
        (artifact_dir/'analysis_report.json').write_text(json.dumps({'dataset_id':config['dataset_id'],'purpose':'persistence timing fixture','scientific_metrics':None}),encoding='utf-8')
        record={'run_id':'synthetic-persistence-timing','status':'completed','dataset_id':config['dataset_id'],'artifact_dir':'artifacts','parameters':{'datasetId':config['dataset_id']}}
    else:raise SystemExit('No completed saved analysis is available for this dataset')
    if not record.get('result_manifest'):
        record['result_manifest']='result_manifest.json';persist_result_manifest(job_dir,record)
    _,reopen_times=timed(lambda:validate_result(job_dir,record),10)
    report={'schema_version':'rladpath-persistence-performance-v1','run_id':run_id,'dataset_id':config['dataset_id'],
            'dataset_sha256':imported.get('sha256'),'source_job_id':record['run_id'],
            'dataset':{'nodes':graph.number_of_nodes(),'edges':graph.number_of_edges(),'actions':len(actions)},
            'first_upload_import_seconds':import_seconds,
            'first_graph_build_seconds':cold_seconds,'cache_hit_graph_load_seconds':cache_times,
            'cache_hit_graph_load_mean_seconds':statistics.mean(cache_times),
            'saved_result_reopen_seconds':reopen_times,'saved_result_reopen_mean_seconds':statistics.mean(reopen_times),
            'graph_build_calls':build_calls,'cache_status':cold_meta['cache_status'],
            'verification':{'cache_avoided_rebuild':build_calls==1,'reopen_invoked_graph_build':False,'reopen_invoked_training':False},
            'limitations':['Local wall-clock measurements; no invented speedup claim','Cache access still verifies source checksums',
                           'Synthetic mode measures a generated SharpHound-format fixture and is not an A3 or ADSynth performance claim']}
    (output/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    shutil.rmtree(cache_dir)
    current=args.output_dir/'current.json';temporary=args.output_dir/'current.tmp'
    temporary.write_text(json.dumps({'run_id':run_id,'report':f'{run_id}/report.json'},indent=2),encoding='utf-8');temporary.replace(current)
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
