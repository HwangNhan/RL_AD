"""Run a configured list of pairs through the shared production analysis pipeline."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import os
from datetime import datetime,timezone
import uuid
import yaml

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    args=parser.parse_args()
    config=yaml.safe_load(args.config.read_text(encoding='utf-8'))
    pairs=config['pairs']
    if not pairs or len(pairs)>20:raise ValueError('Matrix requires 1..20 explicit pairs')
    out=ROOT/'outputs/research_matrix'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8])
    out.mkdir(parents=True,exist_ok=False);records=[]
    for pair in pairs:
        parameters={**config,**pair}
        command=[sys.executable,str(ROOT/'run_pipeline.py'),'analyze','--dataset-config',pair['dataset_config'],
                 '--scenario-file',pair['scenario_file'],'--output-dir',str(out/'artifacts')]
        for key in ['episodes','max_states','planner_seconds','training_seconds','max_paths','cost_config','reward_profile','risk_config',
                    'checkpoint_every','max_steps','alpha','gamma','epsilon_start','epsilon_min','epsilon_decay']:
            if key in parameters:command+=['--'+key.replace('_','-'),str(parameters[key])]
        for key in ['seeds','path_methods']:
            if key in parameters:command+=['--'+key.replace('_','-'),*[str(v) for v in parameters[key]]]
        try:
            result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=600,
                              env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'})
            records.append({'pair':pair,'command':command,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
        except (subprocess.TimeoutExpired,OSError) as exc:
            records.append({'pair':pair,'command':command,'exit_code':None,'error':{'type':type(exc).__name__,'message':str(exc)}})
        (out/'matrix.json').write_text(json.dumps({'config':config,'runs':records,'scope':'Separate per-pair rankings; no global probability claim'},indent=2),encoding='utf-8')
    print('Artifacts:',out)
    return int(any(r['exit_code']!=0 for r in records))

if __name__=='__main__':raise SystemExit(main())
