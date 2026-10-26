"""Export graph CSV/Cypher or verify a manually imported Neo4j snapshot read-only."""
import argparse,json,os,sys,uuid
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from rladpath.readiness import load_snapshot
from rladpath.neo4j_bridge import export_bundle,read_bundle,read_http,digest

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    exp=sub.add_parser('export');exp.add_argument('--dataset-config',required=True)
    verify=sub.add_parser('verify');verify.add_argument('--bundle',required=True,type=Path)
    verify.add_argument('--url',default='http://127.0.0.1:7474');verify.add_argument('--user',default='neo4j');verify.add_argument('--database',default='neo4j')
    args=parser.parse_args()
    if args.command=='export':
        config,_,_,graph,_=load_snapshot(args.dataset_config,ROOT)
        out=ROOT/'outputs/neo4j_bridge'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8])
        meta=export_bundle(graph,out,config['dataset_id']);assert digest(read_bundle(out))==meta['graph_sha256']
        print('CSV round-trip verified; Neo4j database execution still pending. Artifacts:',out)
    else:
        password=os.environ.get('RLADPATH_NEO4J_PASSWORD')
        if not password:raise ValueError('Set RLADPATH_NEO4J_PASSWORD in this terminal; do not put credentials in CLI arguments')
        meta=json.loads((args.bundle/'bundle.json').read_text(encoding='utf-8'))
        graph=read_http(args.url,meta['snapshot_id'],args.user,password,args.database)
        result={'matches_export':digest(graph)==meta['graph_sha256'],'nodes':len(graph),'edges':graph.number_of_edges(),'mode':'read_only_http'}
        print(json.dumps(result));return 0 if result['matches_export'] else 1
    return 0

if __name__=='__main__':raise SystemExit(main())
