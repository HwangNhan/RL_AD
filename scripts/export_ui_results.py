"""Export registered, verified pipeline runs for the read-only dataset UI."""
import argparse
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import compute_sha256
from rladpath.data.manifest import read_manifest
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.pipeline import ACTION_CATALOG_VERSION
from rladpath.data.dataset_config import load_dataset_config
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.pipeline import load_q_table_model
from rladpath.model_context import environment_context
from rladpath.agents.qlearning import QLearningAgent

CONFIGS = [('a1_b0.yaml', 'B0 · Baseline'), ('a1_asrep.yaml', 'V1 · AS-REP Roast'),
           ('a1_kerberoast.yaml', 'V2 · Kerberoast'),
           ('a1_local_admin.yaml', 'V3 · Local Admin'), ('toy.yaml', 'ToyGraph · Fixture'),
           ('a1_kap.yaml', 'KAP · Combined Demo'), ('synthetic_stealth.yaml','Synthetic · Stealth Tradeoff')]
META_FIELDS = ('dataset_id', 'scenario_id', 'stage', 'command', 'seed', 'alpha',
               'gamma', 'epsilon_start', 'epsilon_min', 'epsilon_decay', 'episodes',
               'max_steps', 'reward_profile', 'rewards', 'timestamp', 'quality',
               'warnings', 'status', 'environment', 'dataset_checksums', 'run_id', 'goal_mode',
               'action_catalog_version', 'reward_configuration_version', 'provenance','data_maturity','graph_source',
               'entry_node','target_node','goal_spec','state_schema_version','model_context_version',
               'training_seconds','evaluation_seconds')


def read_json(path):
    document = json.loads(path.read_text(encoding='utf-8'))
    return document['items'] if isinstance(document, dict) and 'items' in document else document


def configured_exports(root):
    """Keep known ordering; discover newly registered dataset configs without code edits."""
    labels=dict(CONFIGS);entries=[]
    paths=list((root/'configs/datasets').glob('*.yaml'))
    order={name:i for i,(name,_) in enumerate(CONFIGS)}
    for path in sorted(paths,key=lambda p:(order.get(p.name,len(order)),p.name)):
        config=yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        if isinstance(config,dict) and config.get('dataset_id') and config.get('ui_export') is True:
            entries.append((path.name,config.get('ui_label') or labels.get(path.name) or config['dataset_id']))
    return entries


def export_results(root=ROOT):
    runs, missing = [], []
    for config_name, label in configured_exports(root):
        config = load_dataset_config(root / 'configs/datasets' / config_name,root)
        candidates = []
        for path in (root / config['output_dir']).rglob('run_metadata.json'):
            meta = read_json(path)
            required = ['graph_summary.json', 'action_catalog.json', 'validation_report.json']
            baseline = config.get('ui_graph_only',config_name == 'a1_b0.yaml')
            if not baseline:
                required += ['learned_path.json', 'bfs_result.json', 'training_history.json', 'q_table.json']
            if (meta.get('schema_version') == 2 and meta.get('status') == 'completed' and meta.get('dataset_id') == config['dataset_id']
                    and meta.get('action_catalog_version') == config['action_model_version']
                    and meta.get('command') == ('build' if baseline else 'all')
                    and (not config.get('ui_run_id') or meta.get('run_id') == config['ui_run_id'])
                    and (not config.get('ui_scenario_id') or meta.get('scenario_id') == config['ui_scenario_id'])
                    and all((path.parent / f).is_file() for f in required)):
                candidates.append((meta['timestamp'], path, meta))
        if not candidates:
            missing.append(label)
            continue
        _, path, meta = max(candidates, key=lambda candidate: (candidate[0], str(candidate[1])))
        directory = path.parent
        data_dir = root / config['dataset_dir']
        actual = {p.name: compute_sha256(p) for p in data_dir.glob('*.json') if p.name != 'manifest.json'}
        if actual != meta['dataset_checksums']:
            raise ValueError(f'{label}: current dataset differs from saved run; rerun the pipeline first')
        graph = build_multigraph(load_dataset(data_dir, root / config['manifest']),action_model_version=config['action_model_version'])
        manifest = read_manifest(root / config['manifest'])
        high_values = config.get('high_value_targets', [])
        for high_value in high_values:
            if high_value['object_identifier'] not in graph:
                raise ValueError(f'{label}: configured high-value object not in graph')
        high_values = {item['object_identifier']: item['reason'] for item in high_values}
        summary = read_json(directory / 'graph_summary.json')
        actions = read_json(directory / 'action_catalog.json')
        expected_catalog = build_action_candidates(graph)
        if (len(actions)!=len(expected_catalog) or {action['id'] for action in actions}!=set(expected_catalog)
                or any(any(action.get(key)!=value for key,value in expected_catalog[action['id']].items()) for action in actions)):
            raise ValueError(f'{label}: saved action catalog differs from current graph semantics')
        if config['action_model_version']=='a3-capabilities-v2' and not baseline:
            matches=[yaml.safe_load(p.read_text(encoding='utf-8-sig')) for p in (root/'configs/scenarios').glob('*.yaml')]
            matches=[s for s in matches if s.get('dataset_id')==config['dataset_id'] and s.get('name')==meta['scenario_id']]
            if len(matches)!=1:raise ValueError(f'{label}: export requires one currently registered scenario')
            scenario=matches[0]
            entry,target=validate_scenario(scenario,config['dataset_id'],graph,expected_catalog)
            if 'ui_max_steps' not in config or 'ui_gamma' not in config:
                raise ValueError(f'{label}: A3 export requires configured ui_max_steps and ui_gamma')
            env=AttackPathEnv(graph,expected_catalog,entry,target,config['ui_max_steps'],scenario.get('goal_mode','OBJECT_CONTROL'),
                              goal_spec=resolve_and_validate_goal_spec(scenario,graph,entry,target))
            expected={**environment_context(env),'dataset_id':config['dataset_id'],'scenario_id':scenario['name'],
                      'dataset_checksums':actual,'gamma':config['ui_gamma'],
                      'reward_profile':'R1','reward_configuration_version':'R1-v1'}
            agent=QLearningAgent(env,gamma=config['ui_gamma']);agent.q_table=load_q_table_model(directory/'q_table.json',env,expected_metadata=expected)
            evaluated=agent.evaluate();saved=read_json(directory/'learned_path.json')
            if (evaluated['success']!=saved['success'] or evaluated['path_length']!=saved['path_length']
                    or [a['action_id'] for a in evaluated['actions']]!=[a['action_id'] for a in saved['actions']]):
                raise ValueError(f'{label}: saved path differs from loaded model policy')
        if (summary['nodes'] != graph.number_of_nodes() or summary['edges'] != graph.number_of_edges()
                or summary['actions'] != len(actions)):
            raise ValueError(f'{label}: graph/artifact counts do not match')
        run = {'label': label, 'id': config['dataset_id'], 'fixture': meta['stage'] == 'ToyGraph',
               'artifact_dir': directory.relative_to(root).as_posix(),
               'schema_version': 2,
               **({'eligible_for_a3': manifest['eligible_for_a3']} if 'eligible_for_a3' in manifest else {}),
               'metadata': {k: meta[k] for k in META_FIELDS if k in meta}, 'graph_summary': summary,
               'provenance': {'source_type': 'ToyGraph' if meta['stage'] == 'ToyGraph' else 'AD Lab',
                              'collection': manifest.get('collection'), 'availability': manifest.get('availability'),
                              'role': config.get('ui_role',manifest.get('role')), 'manifest_verified': True},
               'validation': {key: value for key, value in read_json(directory / 'validation_report.json').items()
                              if key not in ('manifest',)},
               'graph': {'nodes': [{'id': sid, 'name': attrs.get('name', sid), 'type': attrs.get('type', 'Unknown'),
                                    'high_value': sid in high_values, 'high_value_reason': high_values.get(sid)}
                                   for sid, attrs in graph.nodes(data=True)],
                         'edges': [{'id': 'edge-' + hashlib.sha256(json.dumps([source, target, key, attrs], sort_keys=True).encode()).hexdigest()[:24],
                                    'source': source, 'target': target, 'relation': attrs.get('relation', 'Unknown'),
                                    'capability': attrs.get('rights', attrs.get('capability', ''))}
                                   for source, target, key, attrs in graph.edges(keys=True, data=True)]},
               'actions': actions}
        if not baseline:
            for key, filename in [('path', 'learned_path.json'), ('bfs', 'bfs_result.json'),
                                  ('history', 'training_history.json')]:
                run[key] = read_json(directory / filename)
            q_table = read_json(directory / 'q_table.json')
            run['q_table'] = q_table['entries']
            run['bfs'].update(entry_node=run['path']['entry_node'], target_node=run['path']['target_node'],
                              entry_name=run['path']['entry_name'], target_name=run['path']['target_name'],
                              goal_mode=run['path']['goal_mode'])
        analyses=[];risk_analyses=[]
        for report_path in (root/config['output_dir']).rglob('analysis_report.json'):
            analysis_meta=read_json(report_path.parent/'run_metadata.json')
            if (analysis_meta.get('status')=='completed' and analysis_meta.get('command')=='analyze'
                    and analysis_meta.get('dataset_id')==config['dataset_id']
                    and analysis_meta.get('scenario_id')==meta.get('scenario_id')
                    and analysis_meta.get('dataset_checksums')==actual
                    and analysis_meta.get('action_catalog_version')==config['action_model_version']
                    and all(analysis_meta.get(k)==meta.get(k) for k in ('goal_spec','goal_mode','entry_node','target_node',
                                'max_steps','gamma','rewards','reward_configuration_version'))
                    and (not config.get('ui_analysis_run_id') or analysis_meta.get('run_id')==config['ui_analysis_run_id'])):
                if analysis_meta.get('reward_profile','R1')=='RISK_UTILITY_V1':
                    risk_analyses.append((analysis_meta['timestamp'],report_path))
                else:analyses.append((analysis_meta['timestamp'],report_path))
        if analyses:
            run['analysis']=read_json(max(analyses,key=lambda value:(value[0],str(value[1])))[1])
        if risk_analyses:
            run['risk_analysis']=read_json(max(risk_analyses,key=lambda value:(value[0],str(value[1])))[1])
        runs.append(run)
    if not runs:
        raise ValueError('No completed pipeline results found')
    return {'schema_version': 2, 'exported_at': datetime.now(timezone.utc).isoformat(),
            'source': 'Verified completed pipeline runs; saved results are static, new jobs use the local API', 'runs': runs, 'missing': missing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'frontend/public/data/dataset_results.json')
    parser.add_argument('--legacy-output',action='store_true',help='Write the historical A1 filename for archived UI compatibility')
    args = parser.parse_args()
    if args.legacy_output:args.output=ROOT/'frontend/public/data/a1_results.json'
    args.output = args.output.resolve()
    for protected in ('datasets', 'raw', 'json'):
        directory = (ROOT / protected).resolve()
        if args.output == directory or directory in args.output.parents:
            parser.error('UI export cannot write into protected dataset inputs')
    results = export_results()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'Exported {len(results["runs"])} verified runs to {args.output}')
    if results['missing']:
        print('No completed run for: ' + ', '.join(results['missing']))


if __name__ == '__main__':
    main()
