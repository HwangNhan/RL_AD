"""Synthetic sensitivity and negative controls using production risk/transition code."""
import argparse,json,sys,uuid
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from rladpath.readiness import load_snapshot
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.actions.action_model import build_action_candidates
from rladpath.risk_analysis import risk_benchmark
from rladpath.reporting import write_research_tables,write_csv


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--seeds',nargs='+',type=int,default=[42,43,44])
    parser.add_argument('--episodes',type=int,default=1000)
    parser.add_argument('--dataset-config',type=Path,required=True,help='Caller-generated synthetic dataset config')
    parser.add_argument('--risk-config',type=Path,required=True,help='Explicit synthetic risk assumptions')
    args=parser.parse_args()
    _,_,_,graph,actions=load_snapshot(args.dataset_config,ROOT)
    profile=yaml.safe_load((args.risk_config).read_text())
    out=ROOT/'outputs/stealth_sensitivity'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
    summaries=[]
    for name,factor,horizon in [('risk_zero',0,3),('risk_half',.5,3),('risk_default',1,3),('risk_high',1.5,3),('budget_one',1,1),('unreachable',1,3)]:
        g=deepcopy(graph);config=deepcopy(profile);config['profile_id']+='-'+name
        for row in [*config['by_type'].values(),*config['by_action'].values()]:row['detection_probability']*=factor
        if name=='unreachable':
            for u,v,key in list(g.in_edges('T',keys=True)):g.remove_edge(u,v,key)
        a=build_action_candidates(g);config['by_action']={k:v for k,v in config['by_action'].items() if k in a}
        env=AttackPathEnv(g,a,'S','T',horizon)
        report=risk_benchmark(env,config,'SYNTHETIC_STEALTH',seeds=args.seeds,episodes=args.episodes,remediation_limit=0)
        report.update(dataset_id='SYNTHETIC_STEALTH',data_maturity='synthetic_fixture',experiment=name)
        case=out/name;case.mkdir();(case/'analysis_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');write_research_tables(case,report)
        summaries.append({'experiment':name,'detection_multiplier':factor,'horizon':horizon,
                          'trained_success_rate':report['summary']['trained']['success_rate'],
                          'successful_length_mean':report['summary']['trained']['successful_path_length']['mean'],
                          'reference_status':report['exact_utility_reference']['status'],
                          'seed_count':len(report['runs'])})
    (out/'sensitivity.json').write_text(json.dumps({'source_type':'synthetic_fixture','protocol':'Fixed seeds/episodes; varies only declared detection multiplier or negative-control graph/horizon','results':summaries},indent=2),encoding='utf-8')
    write_csv(out/'sensitivity.csv',summaries,list(summaries[0]));print('Artifacts:',out);print(json.dumps(summaries,indent=2))

if __name__=='__main__':main()
