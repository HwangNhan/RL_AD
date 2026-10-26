"""Semantic rollback assessment; collection gates remain separate from scope probes."""
import json,sys,argparse
from pathlib import Path
import yaml
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from rladpath.paths import data_root
from rladpath.readiness import load_snapshot
from rladpath.data.semantic_diff import compare_snapshots
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.scenarios import action_matches
from rladpath.planning import plan
from rladpath.data.evidence_importer import load_evidence_bundle, evaluate_dual_layer_rollback


def run(output,root=None):
 root=Path(root or data_root());output=Path(output)
 snapshots={}
 for path in (root/'configs/datasets').glob('*.yaml'):
  config=yaml.safe_load(path.read_text(encoding='utf-8'))
  if config.get('stage')=='A3':snapshots[config['snapshot_role']]=load_snapshot(path,root)
 before=snapshots['baseline'];comparisons=[]
 for role in ('acl_abuse','kerberoast','restored'):
  after=snapshots[role]
  diff=compare_snapshots(before[0]['dataset_id'],after[0]['dataset_id'],before[2],after[2],before[3],after[3],before[4],after[4],before[1],after[1])
  diff['snapshot_role']=role;comparisons.append(diff)
 checks=[]
 for path in sorted((root/'configs/scenarios').glob('a3*.yaml')):
  scenario=yaml.safe_load(path.read_text());source,target=scenario['entry_node'],scenario['target_node']
  for role,(_,manifest,_,graph,actions) in snapshots.items():
   env=AttackPathEnv(graph,actions,source,target,10,scenario['goal_mode'],scenario.get('goal_spec'))
   checks.append({'scenario':scenario['name'],'role':role,'entry':source,'target':target,
    'expected_action_present':any(action_matches(a,spec) for a in actions.values() for spec in scenario['expected_actions']),
    'direct_membership_present':env.is_member(source,target,env.initial_state()) if scenario['goal_mode']=='MEMBERSHIP_REACHED' else None,
    'target_spns':graph.nodes[target].get('serviceprincipalnames',[]),'planner':plan(env,max_states=2000,max_seconds=1)})

 consistency=next(d for d in comparisons if d['snapshot_role']=='restored')['machine_comparison']['collection_consistency']

 evidence_path = root / 'A3' / 'evidence' / 'A3_20261018_01'
 bundle = None
 if evidence_path.exists():
  try:
   bundle = load_evidence_bundle(evidence_path)
  except Exception as e:
   print(f"Warning: could not load evidence bundle: {e}")

 result = evaluate_dual_layer_rollback(checks, consistency, bundle)
 for name,value in [('snapshot_comparison.json',comparisons),('rollback_assessment.json',result)]:
  with (output/name).open('w',encoding='utf-8') as stream:json.dump(value,stream,indent=2,ensure_ascii=False)
 print(result['status'])

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path)
 run(parser.parse_args().output)
