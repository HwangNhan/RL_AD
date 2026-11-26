"""Future one-worker stratified smoke; importing this module never trains."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid

from rladpath.paths import CODE_ROOT
from .analysis import model_source_digest


def select_smoke(plan):
    tasks=plan['tasks'];counts={'ACL_PROFILE':2,'KERBEROS_PROFILE':2,'GPO_PROFILE':1,'MIXED_PROFILE':1}
    indices=[]
    for profile,count in counts.items():
        found=[i for i,row in enumerate(tasks) if row['profile']==profile]
        if len(found)<count:raise ValueError('insufficient profile tasks for smoke')
        indices.extend(found[:count])
    seeds=(20261104,20261105,20261106,20261104,20261105,20261106)
    return [{'task_index':index,'manifest_seed':seeds[i],'q_seed':1,'episodes':50000} for i,index in enumerate(indices)]


def _sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def _atomic_json(path,data):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name,suffix='.tmp')
    with os.fdopen(fd,'w',encoding='utf8',newline='\n') as stream:
        json.dump(data,stream,indent=2,sort_keys=True);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    os.replace(tmp,path)


def main(argv=None):
    parser=argparse.ArgumentParser();parser.add_argument('--dataset',type=Path,required=True);parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--plan-sha256',required=True);parser.add_argument('--model-sha256',required=True);parser.add_argument('--output-dir',type=Path,required=True)
    args=parser.parse_args(argv)
    if _sha(args.plan)!=args.plan_sha256 or model_source_digest()!=args.model_sha256:raise ValueError('locked source or plan mismatch')
    plan=json.loads(args.plan.read_text(encoding='utf8'))
    if _sha(args.dataset)!=plan['dataset_sha256']:raise ValueError('dataset digest mismatch')
    selected=select_smoke(plan);args.output_dir.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(CODE_ROOT/'scripts'))
    from rl_goal_a_v3_worker import run_observed
    results=[]
    for item in selected:
        index=item['task_index'];seed=item['manifest_seed'];row=args.output_dir/f'task_{index}_{seed}.json';marker=row.with_suffix('.sha256.json')
        def valid():
            try:
                value=json.loads(row.read_text(encoding='utf8'));record=json.loads(marker.read_text(encoding='utf8'))
                task=plan['tasks'][index]
                return (record['sha256']==_sha(row) and value['status']=='complete' and value['task_index']==index
                        and value['plan_sha256']==args.plan_sha256 and value['model_sha256']==args.model_sha256
                        and value['dataset_sha256']==plan['dataset_sha256'] and value['profile']==task['profile']
                        and value['manifest_seed']==seed and value['q_seed']==1 and value['episodes']==50000
                        and value['horizon']==8 and value['full_witness_replay'] is True)
            except (OSError,ValueError,KeyError):return False
        if row.exists() or marker.exists():
            if not valid():raise RuntimeError('partial or invalid smoke row; preserve and inspect')
            results.append({'task_index':index,'manifest_seed':seed,'row':str(row),'resumed':True});continue
        attempt=args.output_dir/(f'attempt_{index}_{seed}_'+uuid.uuid4().hex)
        command=[sys.executable,str(Path(__file__).with_name('research_entry.py')),'--dataset',str(args.dataset.resolve()),
                 '--plan',str(args.plan.resolve()),'--plan-sha256',args.plan_sha256,'--model-sha256',args.model_sha256,
                 '--task-index',str(index),'--manifest-seed',str(seed),'--q-seed','1','--episodes','50000','--output',str(row.resolve())]
        observed=run_observed(command,attempt,timeout_seconds=1800,memory_limit_bytes=3*1024**3,heartbeat_interval=1,
                              extra_env={'PYTHONPATH':str(CODE_ROOT/'src'),'PYTHONDONTWRITEBYTECODE':'1'})
        if observed['termination_source']!='completed' or observed['peak_rss_bytes']>2.7*1024**3 or not row.is_file():
            raise RuntimeError('smoke worker failed resource or completion gate; inspect '+str(attempt))
        _atomic_json(marker,{'sha256':_sha(row),'peak_rss_bytes':observed['peak_rss_bytes'],'elapsed_seconds':observed['elapsed_seconds']})
        if not valid():raise RuntimeError('smoke row invariant failed')
        results.append({'task_index':index,'manifest_seed':seed,'row':str(row),'resumed':False})
        print('completed',len(results),'of',len(selected),flush=True)
    first=selected[0];index=first['task_index'];seed=first['manifest_seed']
    reference=args.output_dir/f'task_{index}_{seed}.json'
    repeat=args.output_dir/f'repeat_{index}_{seed}.json';repeat_marker=repeat.with_suffix('.sha256.json')
    if repeat.exists() or repeat_marker.exists():
        try:
            saved=json.loads(repeat.read_text(encoding='utf8'));mark=json.loads(repeat_marker.read_text(encoding='utf8'))
            if mark['sha256']!=_sha(repeat) or saved['plan_sha256']!=args.plan_sha256 or saved['model_sha256']!=args.model_sha256:
                raise ValueError('repeat identity mismatch')
        except (OSError,ValueError,KeyError) as error:raise RuntimeError('invalid repeat; preserve and inspect') from error
    else:
        attempt=args.output_dir/(f'repeat_attempt_{index}_{seed}_'+uuid.uuid4().hex)
        command=[sys.executable,str(Path(__file__).with_name('research_entry.py')),'--dataset',str(args.dataset.resolve()),
                 '--plan',str(args.plan.resolve()),'--plan-sha256',args.plan_sha256,'--model-sha256',args.model_sha256,
                 '--task-index',str(index),'--manifest-seed',str(seed),'--q-seed','1','--episodes','50000','--output',str(repeat.resolve())]
        observed=run_observed(command,attempt,timeout_seconds=1800,memory_limit_bytes=3*1024**3,heartbeat_interval=1,
                              extra_env={'PYTHONPATH':str(CODE_ROOT/'src'),'PYTHONDONTWRITEBYTECODE':'1'})
        if observed['termination_source']!='completed' or observed['peak_rss_bytes']>2.7*1024**3 or not repeat.is_file():
            raise RuntimeError('repeat failed resource or completion gate; inspect '+str(attempt))
        _atomic_json(repeat_marker,{'sha256':_sha(repeat),'peak_rss_bytes':observed['peak_rss_bytes'],'elapsed_seconds':observed['elapsed_seconds']})
    first_result=json.loads(reference.read_text(encoding='utf8'));repeat_result=json.loads(repeat.read_text(encoding='utf8'))
    if first_result['q_sha256']!=repeat_result['q_sha256']:raise RuntimeError('smoke reproducibility mismatch')
    _atomic_json(args.output_dir/'SMOKE_RESULT.json',{'status':'complete','tasks':results,'plan_sha256':args.plan_sha256,
        'model_sha256':args.model_sha256,'dataset_sha256':plan['dataset_sha256'],'q_sha_reproduced':True,'a3_used':False})


if __name__=='__main__':main()
