"""Read-only dataset/scenario/risk gate; optional null-valued template in outputs."""
import argparse,json,sys,uuid
from datetime import datetime,timezone
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from rladpath.readiness import preflight,load_snapshot,pending_profile


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-config',required=True)
    parser.add_argument('--scenario-files',nargs='+',required=True)
    parser.add_argument('--risk-config')
    parser.add_argument('--max-states',type=int,default=2000)
    parser.add_argument('--planner-seconds',type=float,default=2)
    parser.add_argument('--max-steps',type=int,default=100)
    parser.add_argument('--emit-risk-template',action='store_true')
    parser.add_argument('--require-research-ready',action='store_true')
    parser.add_argument('--require-r1-ready',action='store_true',help='Require scenario expectations within horizon; no risk profile required')
    args=parser.parse_args()
    config=yaml.safe_load(Path(args.risk_config).read_text(encoding='utf-8')) if args.risk_config else None
    report=preflight(args.dataset_config,args.scenario_files,ROOT,config,args.max_states,args.planner_seconds,args.max_steps)
    out=ROOT/'outputs/preflight'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
    (out/'readiness_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    if args.emit_risk_template:
        dataset,_,_,_,actions=load_snapshot(args.dataset_config,ROOT)
        (out/'risk.pending.yaml').write_text(yaml.safe_dump(pending_profile(dataset['dataset_id'],actions),sort_keys=False),encoding='utf-8')
    print(report['dataset_id'],report['status']);print('Artifacts:',out)
    return 2 if ((args.require_research_ready and not report['research_ready']) or
                 (args.require_r1_ready and not report['gates']['r1_ready'])) else 0

if __name__=='__main__':raise SystemExit(main())
