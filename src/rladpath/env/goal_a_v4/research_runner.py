"""Run one pre-registered V4 research task against a locked dataset/plan."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

import yaml
from rladpath.paths import CODE_ROOT
from .analysis import analyze_research, model_source_digest
from .facts import facts_from_adsynth
from .model import MODEL_VERSION
from .task_profiles import PROFILE_VERSION,TaskIdentity,profile_digest

CONFIG_SHA='e499e2b525221b64d4374c99c19793fa8ed195f07aa28b7fefd2667b0496a0af'


def _sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_task(dataset,plan_path,index,manifest_seed,plan_sha256):
    if _sha(plan_path)!=plan_sha256:raise ValueError('plan digest mismatch')
    plan=json.loads(Path(plan_path).read_text(encoding='utf8'))
    if _sha(dataset)!=plan['dataset_sha256']:raise ValueError('dataset digest mismatch')
    if plan['model_version']!=MODEL_VERSION or plan['profile_version']!=PROFILE_VERSION or plan['horizon']!=8:
        raise ValueError('unsupported model or horizon')
    if not isinstance(index,int) or not 0<=index<len(plan['tasks']):raise ValueError('invalid task index')
    row=plan['tasks'][index]
    if row['horizon']!=8 or row['dataset_sha256']!=plan['dataset_sha256']:raise ValueError('task identity mismatch')
    identity=TaskIdentity(plan['dataset_sha256'],MODEL_VERSION,PROFILE_VERSION,row['profile'],row['entry'],row['target'],8,manifest_seed)
    if row['profile_sha256_by_manifest'].get(str(manifest_seed))!=profile_digest(identity):raise ValueError('profile digest mismatch')
    return row


def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--dataset',required=True);p.add_argument('--plan',required=True)
    p.add_argument('--plan-sha256',required=True);p.add_argument('--model-sha256',required=True);p.add_argument('--task-index',type=int,required=True)
    p.add_argument('--manifest-seed',type=int,required=True,choices=(20261104,20261105,20261106))
    p.add_argument('--q-seed',type=int,required=True,choices=(1,101,102,103,104,105));p.add_argument('--episodes',type=int,required=True)
    p.add_argument('--output',required=True);args=p.parse_args(argv)
    if args.episodes not in range(10,101) and args.episodes!=50000:raise ValueError('episodes must be 10–100 diagnostic or 50000')
    if model_source_digest()!=args.model_sha256:raise ValueError('model source digest mismatch')
    task=validate_task(args.dataset,args.plan,args.task_index,args.manifest_seed,args.plan_sha256)
    config=CODE_ROOT/'configs/grounded_v2_c5_freeze.yaml'
    if _sha(config)!=CONFIG_SHA:raise ValueError('frozen config mismatch')
    hp=yaml.safe_load(config.read_text(encoding='utf8'))['hyper_parameters']
    facts,_=facts_from_adsynth(args.dataset)
    result=analyze_research(facts,task['entry'],task['target'],dataset_sha256=task['dataset_sha256'],profile=task['profile'],
                            manifest_seed=args.manifest_seed,q_seed=args.q_seed,hp=hp,episodes=args.episodes)
    if result.get('model_sha256')!=args.model_sha256:raise ValueError('model source changed during job')
    result.update(plan_sha256=args.plan_sha256,config_sha256=CONFIG_SHA,task_index=args.task_index,
                  diagnostic=args.episodes!=50000,dataset_source='ADSynth-derived synthetic V2',a3_used=False)
    output=Path(args.output)
    if output.exists():raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=output.parent,prefix='.'+output.name,suffix='.tmp')
    with os.fdopen(fd,'w',encoding='utf8',newline='\n') as f:
        json.dump(result,f,sort_keys=True,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(tmp,output)
    print('completed',args.task_index,'profile',task['profile'],'q_sha256',result.get('q_sha256'))


if __name__=='__main__':main()
