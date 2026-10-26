"""Synthetic functional experiment; never presented as an AD lab collection."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import uuid
import networkx as nx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.analysis import analyze


def fixture(kind='choice'):
    graph=nx.MultiDiGraph()
    for node in ['S','A','B','C','D','G','T']:
        graph.add_node(node,name=node,type='Group' if node=='G' else 'Computer' if node=='T' else 'User')
    edges=[('S','A'),('S','B'),('S','D'),('B','C')]
    if kind!='unreachable':edges += [('G','T'),('C','T')]
    for source,target in edges:graph.add_edge(source,target,relation='ACLCapability',rights='GenericAll',source='synthetic fixture')
    graph.add_edge('A','G',relation='MemberOf',source='synthetic fixture')
    horizon={'choice':3,'tight':2,'unreachable':5,'insufficient':1}[kind]
    return AttackPathEnv(graph,build_action_candidates(graph),'S','T',horizon)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds',type=int,nargs='+',default=list(range(42,52)))
    parser.add_argument('--episodes',type=int,default=1000)
    args=parser.parse_args()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]
    out=ROOT/'outputs/choice_verification'/stamp;out.mkdir(parents=True,exist_ok=False)
    exported=[]
    for kind in ('choice','tight','unreachable','insufficient'):
        report=analyze(fixture(kind),args.seeds,args.episodes,max_states=500,max_seconds=2,max_paths=100,remediation_limit=6)
        report.update(source_type='synthetic_fixture',fixture=kind,protocol='fixed R1, alpha=.1, gamma=.9; no convergence threshold')
        (out/(kind+'.json')).write_text(json.dumps(report,indent=2),encoding='utf-8')
        exported.append({'id':kind,'source_type':'synthetic_fixture','analysis':report})
        print(kind,report['summary']['trained'])
    (out/'fixture_export.json').write_text(json.dumps({'schema':'synthetic-choice-research-v1','runs':exported},indent=2),encoding='utf-8')
    print('Artifacts:',out)


if __name__=='__main__':main()
