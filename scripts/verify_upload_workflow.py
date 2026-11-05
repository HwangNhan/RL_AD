"""Real local HTTP demo through the same endpoints used by the upload UI.

Registers the supplied ZIP and an unreviewed task; executes no AD operations.
"""
import argparse
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]


def run(source,output,entry=None,target=None):
    output.mkdir(parents=True,exist_ok=False)
    payload=source.read_bytes()
    record={'source':str(source),'sha256':hashlib.sha256(payload).hexdigest(),'http':[],
            'note':'Task chosen from an existing modeled AdminTo capability for demo; no independent ground truth asserted.'}
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    def request(method,path,body=None,headers=None):
        connection=HTTPConnection('127.0.0.1',port,timeout=120)
        connection.request(method,path,body=body,headers=headers or {})
        response=connection.getresponse();data=json.loads(response.read());connection.close()
        record['http'].append({'method':method,'path':path,'status':response.status,'response':data})
        if response.status>=400 and response.status!=409:raise RuntimeError(data)
        return response.status,data
    def post(path,data):
        return request('POST',path,json.dumps(data).encode(),{'Content-Type':'application/json'})[1]
    def start_server(log):
        command=[sys.executable,'-m','uvicorn','rladpath.api.service:app','--host','127.0.0.1','--port',str(port),'--interface','asgi3','--ws','none']
        record.setdefault('commands',[]).append(command)
        process=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                                 env={**os.environ,'PYTHONPATH':str(ROOT/'src'),'PYTHONDONTWRITEBYTECODE':'1'},
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            try:
                request('GET','/api/health');return process
            except (OSError,ValueError):
                if process.poll() is not None:raise RuntimeError('API process exited; see server log')
                time.sleep(.1)
        process.terminate();process.wait(timeout=10);raise RuntimeError('API startup timeout')
    process=None
    try:
        with (output/'server.log').open('w',encoding='utf-8') as log:
            process=start_server(log)
            status,dataset=request('POST','/api/datasets/upload',payload,
                                   {'Content-Type':'application/zip','X-Upload-Filename':source.name})
            dataset_id=dataset['id'] if status==201 else dataset['detail']['datasetId']
            _,summary=request('GET',f'/api/datasets/{dataset_id}')
            assert summary['sha256']==record['sha256']
            _,graph=request('GET',f'/api/datasets/{dataset_id}/graph')
            types={n['id']:n['type'] for n in graph['nodes']}
            candidate=next(a for a in graph['actions'] if a['type']=='ADMIN_ACCESS' and types.get(a['source']) in ('User','Group','Computer')
                           and (entry is None or a['source']==entry) and (target is None or a['target']==target))
            task=post(f'/api/datasets/{dataset_id}/tasks',{'name':'HTTP upload demo - unreviewed AdminTo task',
                      'sourceId':candidate['source'],'targetId':candidate['target'],'goalMode':'OBJECT_CONTROL',
                      'goalSpec':{},'maxSteps':10})
            job=post('/api/training',{'datasetId':dataset_id,'taskId':task['id'],'algorithm':'analysis',
                                     'sourceId':task['entry_node'],'targetId':task['target_node'],
                                     'episodes':30,'maxSteps':10,'seed':42})
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                _,job=request('GET','/api/jobs/'+job['run_id'])
                if job['status'] in ('completed','failed'):break
                time.sleep(.25)
            assert job['status']=='completed',job
            _,result=request('GET',f"/api/jobs/{job['run_id']}/result")
            report=result['artifacts']['analysis_report.json']
            assert report['dataset_id']==dataset_id and report['task_id']==task['id']
            record.update(dataset_id=dataset_id,task_id=task['id'],job_id=job['run_id'],
                          search_status=report['dijkstra']['status'],rl=report['runs'],remediation=report['remediation'])
            process.terminate();process.wait(timeout=10);process=None
            process=start_server(log)
            assert request('GET',f'/api/datasets/{dataset_id}')[1]['sha256']==record['sha256']
            assert any(t['id']==task['id'] for t in request('GET',f'/api/datasets/{dataset_id}/tasks')[1])
            assert request('GET',f"/api/jobs/{job['run_id']}")[1]['status']=='completed'
            record['restart_verified']=True
            record['artifact_directory']=str(ROOT/'outputs/api_jobs'/job['run_id']/job['artifact_dir'])
            sys.path.insert(0,str(ROOT/'src'))
            from rladpath.readiness import load_snapshot
            from rladpath.env.attack_path_env import AttackPathEnv
            from rladpath.agents.qlearning import QLearningAgent
            from rladpath.pipeline import load_q_table_model
            _,_,_,current_graph,actions=load_snapshot(ROOT/'configs/datasets'/f'{dataset_id}.yaml',ROOT)
            env=AttackPathEnv(current_graph,actions,task['entry_node'],task['target_node'],10,
                              task['goal_mode'],goal_spec=task['goal_spec'],action_model_version='a3-capabilities-v2')
            agent=QLearningAgent(env,seed=42)
            agent.q_table=load_q_table_model(Path(record['artifact_directory'])/'q_table_seed_42.json',env,
                                             expected_metadata=result['artifacts']['run_metadata.json'])
            evaluated=agent.evaluate()
            assert [a['action_id'] for a in evaluated['actions']]==report['runs'][0]['trained']['path']
            assert evaluated['success']==report['runs'][0]['trained']['success']
            record['model_policy_roundtrip_verified']=True
            assert hashlib.sha256(source.read_bytes()).hexdigest()==record['sha256']
            record['status']='passed'
    finally:
        if process is not None:
            process.terminate();process.wait(timeout=10)
        (output/'http_acceptance.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps({key:record[key] for key in ('status','dataset_id','task_id','job_id','search_status','restart_verified','artifact_directory')},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--entry',help='Stable ID chosen from the imported graph')
    parser.add_argument('--target',help='Stable computer ID for this AdminTo demo')
    args=parser.parse_args()
    run(args.zip.resolve(),args.output_dir.resolve(),args.entry,args.target)
