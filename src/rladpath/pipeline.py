"""A1 command orchestration and truthful, isolated output artifacts."""
from collections import Counter
import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid
from time import perf_counter
import yaml

from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import read_manifest, resolve_manifest, compute_sha256
from rladpath.data.validator import validate_dataset_schema, is_builtin_placeholder
from rladpath.data.quality import dataset_quality
from rladpath.data.semantic_diff import compare_snapshots
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.domain.state import ADState
from rladpath.domain.capabilities import supports_self_add, ticket_target
from rladpath.rewards import reward_contract
from rladpath.paths import stored_path, source_fingerprint
from rladpath.model_context import environment_context, validate_context, validate_model_context
from rladpath.agents.qlearning import QLearningAgent
from rladpath.reachability import shortest_action_path
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec, expected_actions, validate_returned_path

ARTIFACT_SCHEMA_VERSION = 2
ACTION_CATALOG_VERSION = 'a1-capabilities-v2'


from rladpath.data.dataset_config import read_yaml, config_for
from rladpath.graph_cache import load_or_build_bundle
from rladpath.domain.identifiers import artifact_id


def save_json(directory, name, data):
    Path(directory).mkdir(parents=True, exist_ok=True)
    data = {**data, 'schema_version': ARTIFACT_SCHEMA_VERSION} if isinstance(data, dict) else {
        'schema_version': ARTIFACT_SCHEMA_VERSION, 'items': data}
    (Path(directory) / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n',
                                       encoding='utf-8')


def save_q_table_model(model_path, q_table, metadata):
    """Save Q-table checkpoint with schema version, immutable metadata, and canonical state records."""
    if metadata.get('action_catalog_version') == 'a3-capabilities-v2':
        validate_context(metadata)
    model_path = Path(model_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)

    entries = []
    for (state, aid), value in sorted(
        q_table.items(),
        key=lambda item: (item[0][0].canonical_sort_key() if isinstance(item[0][0], ADState) else sorted(item[0][0]), item[0][1])
    ):
        entries.append({
            'state': state.to_canonical() if isinstance(state, ADState) else sorted(state),
            'action_id': aid,
            'value': float(value)
        })

    model_data = {
        'schema_version': ARTIFACT_SCHEMA_VERSION,
        'training_metadata': dict(metadata),
        'metadata_kind': 'immutable_training_metadata',
        'entries': entries
    }
    model_path.write_text(json.dumps(model_data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def load_q_table_model(model_path, env, actions=None, expected_metadata=None, expected_action_model_version=None):
    """Load and deeply validate a Q-table model against environment, graph, budget, and context.

    Note: Verification of graph presence verifies node existence and typing, but does NOT prove
    dynamic reachability from initial state.
    """
    model_path = Path(model_path)
    if not model_path.exists():
        raise FileNotFoundError(f"Model file not found: {model_path}")

    model = json.loads(model_path.read_text(encoding='utf-8'))
    if not isinstance(model, dict):
        raise ValueError("Invalid saved Q-table format: expected JSON object")
    if type(model.get('schema_version')) is not int or model['schema_version'] not in (1, 2, ARTIFACT_SCHEMA_VERSION):
        raise ValueError("Invalid saved Q-table schema_version")
    if not isinstance(model.get('training_metadata'), dict) or not isinstance(model.get('entries'), list):
        raise ValueError("Invalid saved Q-table structure: missing training_metadata or entries")

    tm = model['training_metadata']
    model_action_ver = tm.get('action_model_version') or tm.get('action_catalog_version')
    if model_action_ver == 'a3-domain-auth-v1':
        raise ValueError("Action model 'a3-domain-auth-v1' is deprecated and unsupported; upgrade to 'a3-capabilities-v2' and retrain.")
    if expected_action_model_version and model_action_ver != expected_action_model_version:
        raise ValueError(f"Action model version mismatch: expected {expected_action_model_version}, got {model_action_ver}")

    if actions is None:
        actions = env.actions_dict

    is_a3 = getattr(env, 'is_a3', False)
    if is_a3:
        validate_model_context(tm, env, expected_metadata)
    elif expected_metadata is not None:
        for field in ('dataset_id', 'scenario_id', 'seed', 'reward_profile', 'goal_mode',
                      'action_catalog_version', 'max_steps', 'dataset_checksums', 'reward_configuration_version'):
            if field in expected_metadata and tm.get(field) != expected_metadata[field]:
                raise ValueError(f"Saved model mismatch for {field}: expected {expected_metadata[field]}, got {tm.get(field)}")
        if 'goal_spec' in expected_metadata and 'goal_spec' in tm and expected_metadata['goal_spec'] != tm['goal_spec']:
            raise ValueError('Saved model mismatch for goal_spec')

    q_table = {}
    seen_entries = set()

    for idx, row in enumerate(model['entries']):
        if not isinstance(row, dict):
            raise ValueError(f"Entry {idx} is not a valid dict")
        aid = row.get('action_id')
        if not isinstance(aid, str) or not aid or aid not in actions:
            raise ValueError(f"Entry {idx} references unknown action_id: {aid}")
        val = row.get('value')
        if type(val) is bool or not isinstance(val, (int, float)) or not math.isfinite(val):
            raise ValueError(f"Entry {idx} has invalid non-finite or boolean value: {val}")
        val = float(val)

        if is_a3:
            raw_state = row.get('state')
            if not isinstance(raw_state, dict):
                raise ValueError(f"Entry {idx} has invalid A3 state; expected dict")
            # Schema validation precedes hashing or graph lookup of untrusted IDs.
            state_obj = ADState.from_canonical(raw_state)
            cp = state_obj.controlled_principals
            ot = state_obj.obtained_tickets
            am_tuples = state_obj.added_memberships

            # Budget bounds and type validation
            rem = raw_state.get('remaining_steps')
            if type(rem) is not int or rem < 0:
                raise ValueError(f"Entry {idx} has invalid remaining_steps: {rem}; must be non-negative integer")
            if rem > env.max_steps:
                raise ValueError(f"Entry {idx} remaining_steps ({rem}) exceeds max_steps ({env.max_steps})")
            if rem == 0:
                raise ValueError(f"Entry {idx} has zero remaining budget; cannot take decision actions")

            # Graph semantic validation (node existence and types)
            for sid in cp:
                if sid not in env.G:
                    raise ValueError(f"Entry {idx} state references unknown node in graph: {sid}")
                kind = env.G.nodes[sid].get('type')
                if kind not in ('User', 'Computer', 'Group', 'Domain', 'Virtual'):
                    raise ValueError(f'Entry {idx} invalid controlled_principal type: {sid}')
                if kind == 'Domain' and not any(a.get('type') == 'DIRECTORY_REPLICATION_ACCESS' and a.get('target') == sid for a in actions.values()):
                    raise ValueError(f'Entry {idx} invalid controlled Domain: {sid}')
                if kind == 'Virtual' and sid != env.entry_node:
                    raise ValueError(f'Entry {idx} invalid controlled Virtual: {sid}')
            for sid in ot:
                if sid not in env.G:
                    raise ValueError(f"Entry {idx} state references unknown ticket node in graph: {sid}")
                if not ticket_target(env.G, sid) or not any(a.get('type') == 'KERBEROAST' and a.get('target') == sid for a in actions.values()):
                    raise ValueError(f'Entry {idx} invalid obtained_tickets target: {sid}')
            for u, g in am_tuples:
                if u not in env.G or g not in env.G:
                    raise ValueError(f"Entry {idx} membership references unknown node: {u} -> {g}")
                if not supports_self_add(env.G, u):
                    raise ValueError(f'Entry {idx} membership principal has unsupported actor type: {u}')
                if env.G.nodes[g].get('type') != 'Group':
                    raise ValueError(f"Entry {idx} membership target {g} is not a Group (got {env.G.nodes[g].get('type')})")

            state_obj = ADState.from_canonical(raw_state)
        else:
            raw_state = row.get('state')
            if (not isinstance(raw_state, list)
                    or not raw_state
                    or not all(isinstance(node, str) and node for node in raw_state)
                    or len(raw_state) != len(set(raw_state))):
                raise ValueError(f"Entry {idx} contains unknown or invalid state list")
            if not set(raw_state) <= set(env.G):
                raise ValueError(f"Entry {idx} references unknown node in graph")
            state_obj = frozenset(raw_state)

        key = (state_obj, aid)
        if key in seen_entries:
            raise ValueError(f"Duplicate Q-table entry for state-action: {key}")
        if env.is_goal(state_obj):
            raise ValueError(f"Entry {idx} state is already at goal; terminal states cannot take actions")
        avail = env.get_available_actions(state_obj)
        if aid not in avail:
            raise ValueError(f"Entry {idx} action {aid} is not available in state")

        seen_entries.add(key)
        q_table[key] = val

    return q_table


def commit_for(root):
    git = shutil.which('git')
    if not git:
        return None
    result = subprocess.run([git, 'rev-parse', 'HEAD'], cwd=root, capture_output=True,
                            text=True, timeout=10)
    return result.stdout.strip() if result.returncode == 0 else None


def describe_action(action, graph):
    return {**action, 'source_sid': action['source'], 'target_sid': action['target'],
            'source_name': graph.nodes[action['source']].get('name', action['source']),
            'target_name': graph.nodes[action['target']].get('name', action['target'])}


def run(args, root):
    pipeline_clock=perf_counter()
    is_r3 = args.reward_profile == 'R3_SECURITY_AWARE_V1'
    if is_r3 and args.command != 'analyze':
        raise ValueError('R3_SECURITY_AWARE_V1 requires command analyze')
    if is_r3 and (args.risk_config or args.cost_config or args.model_file):
        raise ValueError('R3_SECURITY_AWARE_V1 cannot use legacy --risk-config, --cost-config, or --model-file')
    if is_r3:
        args.risk_profile_id = args.risk_profile_id or 'balanced'
    elif getattr(args,'risk_profile_id',None) is not None:
        raise ValueError('--risk-profile-id requires --reward-profile R3_SECURITY_AWARE_V1')
    if args.reward_profile=='RISK_UTILITY_V1' and (args.command!='analyze' or not args.risk_config or args.gamma!=1):
        raise ValueError('RISK_UTILITY_V1 requires analyze, --risk-config and --gamma 1')
    if args.reward_profile=='R1' and args.risk_config:
        raise ValueError('--risk-config requires explicit --reward-profile RISK_UTILITY_V1')
    if args.reward_profile=='RISK_UTILITY_V1' and (args.cost_config or args.model_file):
        raise ValueError('Risk analysis derives its log-cost baseline from risk inputs and trains fresh; do not mix --cost-config or --model-file')
    if not 0<=args.remediation_limit<=20:raise ValueError('--remediation-limit must be in 0..20')
    config = config_for(args, root)
    if is_r3 and config['action_model_version'] != 'a3-capabilities-v2':
        raise ValueError('R3_SECURITY_AWARE_V1 requires action_model_version a3-capabilities-v2')
    manifest = read_manifest(config['manifest'])
    if Path(config['manifest']).suffix in ('.yaml', '.yml'):
        if manifest.get('dataset_id') != config['dataset_id'] or manifest.get('stage') != config['stage']:
            raise ValueError('Dataset config/manifest identity mismatch')
    load_clock=perf_counter()
    data = None
    data_summary = None
    def summarize(loaded):
        allowed={'GenericAll','GenericWrite','WriteDacl','WriteOwner','Owns','AddKeyCredentialLink','GetChanges','GetChangesAll','GetChangesInFilteredSet'}
        if config.get('action_model_version') in ('a3-capabilities-v2','a3-domain-auth-v1'):allowed.add('AddMember')
        unmodeled=Counter()
        for obj_type,objects in loaded.items():
            for obj in objects:
                for ace in obj.get('Aces',[]):
                    right=ace.get('RightName')
                    if right and right not in allowed:unmodeled[right]+=1
        return {'validated_counts':dict(loaded.validated_counts),
                'known_builtin_reconciliation_records':sum(is_builtin_placeholder(t,o) for t,objects in loaded.items() for o in objects),
                'gpo_count':len(loaded.get('gpos',[])),'container_count':len(loaded.get('containers',[])),
                'unmodeled_ace_counts':dict(sorted(unmodeled.items()))}
    graph_clock=perf_counter()
    if args.command=='analyze' and not args.neo4j_bundle:
        def build_cached():
            loaded=load_dataset(config['dataset_dir'],config['manifest']);validate_dataset_schema(loaded)
            return build_multigraph(loaded,action_model_version=config['action_model_version']),summarize(loaded)
        graph,cache_meta,data_summary=load_or_build_bundle(dataset_id=config['dataset_id'],dataset_dir=Path(config['dataset_dir']),
                    manifest_path=Path(config['manifest']),action_model_version=config['action_model_version'],
                    cache_dir=root/'outputs/graph_cache',builder=build_cached,
                    options={'profile':'pipeline-analysis-v1'})
        graph_source='validated_graph_cache_'+cache_meta['cache_status']
    else:
        data=load_dataset(config['dataset_dir'], config['manifest']);validate_dataset_schema(data)
        data_summary=summarize(data)
        graph=build_multigraph(data,action_model_version=config['action_model_version'])
        graph_source='validated_sharphound_json'
    load_seconds=perf_counter()-load_clock
    print('Validation passed.')
    quality = dataset_quality(manifest)
    warnings = list(quality['limitations'])
    if quality['quality_status'] == 'biased_collection':
        warnings.insert(0, 'biased_collection: B0 versus V3 comparison is limited')
    for warning in warnings:
        print(f'WARNING: {warning}')
    if args.neo4j_bundle:
        if config['stage']=='A3':
            raise ValueError('A3 admission currently requires direct validated JSON; Neo4j model-version parity is not approved')
        from rladpath.neo4j_bridge import read_http,digest
        bundle=json.loads(Path(args.neo4j_bundle).read_text(encoding='utf-8'))
        if bundle.get('dataset_id')!=config['dataset_id'] or bundle.get('graph_sha256')!=digest(graph):
            raise ValueError('Neo4j bundle differs from current dataset graph')
        password=os.environ.get('RLADPATH_NEO4J_PASSWORD')
        if not password:raise ValueError('Set RLADPATH_NEO4J_PASSWORD for read-only Neo4j graph input')
        db_graph=read_http(args.neo4j_url,bundle['snapshot_id'],args.neo4j_user,password,args.neo4j_database)
        if digest(db_graph)!=bundle['graph_sha256']:raise ValueError('Neo4j graph differs from verified dataset; no fallback')
        graph=db_graph;graph_source='neo4j_http_verified_against_source'
    actions = build_action_candidates(graph)
    graph_seconds=perf_counter()-graph_clock
    print(f'Graph: {graph.number_of_nodes()} nodes, {graph.number_of_edges()} edges, {len(actions)} actions')
    scenario = None
    env = None
    scenario_id = 'NO_SCENARIO'
    if args.command not in ('validate', 'build'):
        if not args.scenario_file:
            raise ValueError('--scenario-file is required for this command')
        scenario = read_yaml(root / args.scenario_file)
        if scenario.get('kind')=='analysis_task' and args.command!='analyze':
            raise ValueError('Analysis tasks require analyze; scenario test commands require independent ground truth')
        entry, target = validate_scenario(scenario, config['dataset_id'], graph, actions)
        scenario_id = artifact_id(scenario['name'])
        if scenario['status'] == 'biased_collection' and quality['quality_status'] != 'biased_collection':
            raise ValueError('Scenario biased_collection status conflicts with dataset provenance')
        if quality['quality_status'] == 'biased_collection' and scenario['status'] != 'biased_collection':
            raise ValueError('V3 scenario must retain biased_collection status')
        goal_spec = resolve_and_validate_goal_spec(scenario, graph, entry, target)
        if is_r3:
            env = SecurityAwareEnv(
                graph, actions, entry, target, args.max_steps,
                scenario.get('goal_mode', 'OBJECT_CONTROL'), goal_spec=goal_spec,
                risk_profile_id=args.risk_profile_id,
                reward_config={'profile': 'R3_SECURITY_AWARE_V1'},
                semantics_version='security-mdp-v3', seed=args.seed,
            )
        else:
            env = AttackPathEnv(graph, actions, entry, target, args.max_steps,
                                scenario.get('goal_mode', 'OBJECT_CONTROL'),
                                goal_spec=goal_spec,
                                action_model_version=config.get('action_model_version'))
        if args.reward_profile == 'RISK_UTILITY_V1' and (getattr(env, 'is_a3', False) or config.get('action_model_version') in ('a3-capabilities-v2', 'a3-domain-auth-v1')):
            raise ValueError("RiskEnv does not support A3 multi-dimensional state model; use A1 action model or R1 reward profile.")
    if args.episodes < 1:
        raise ValueError('--episodes must be positive')
    if args.command == 'collect-paths' and not args.model_file:
        raise ValueError('collect-paths requires --model-file from a previous train/all run')
    exp_strat = getattr(args, 'exploration_strategy', 'type_balanced')
    rev_rep = getattr(args, 'reverse_episode_replay', True)
    agent = QLearningAgent(env, args.alpha, args.gamma, args.epsilon_start, args.epsilon_min,
                           args.epsilon_decay, seed=args.seed,
                           exploration_strategy=exp_strat, reverse_episode_replay=rev_rep) if env and not is_r3 else None
    timestamp = datetime.now(timezone.utc)
    run_id = timestamp.strftime('%Y%m%dT%H%M%S%fZ') + '_' + uuid.uuid4().hex[:8]
    # API upload/job directories are already unique transactional run roots.  Writing
    # directly to them avoids exceeding the legacy Windows MAX_PATH limit while the
    # normal CLI keeps its dataset/scenario/seed/run hierarchy.
    out = (Path(config['output_dir']) if getattr(args, 'exact_output_dir', False) else
           Path(config['output_dir']) / config['dataset_id'] / scenario_id / f'seed_{args.seed}' / run_id)
    for protected in (root / 'datasets', root / 'raw', Path(config['dataset_dir']), Path(config['manifest']).parent):
        if out.resolve() == protected.resolve() or protected.resolve() in out.resolve().parents:
            raise ValueError(f'Artifact destination is inside protected input: {out}')
    out.mkdir(parents=True, exist_ok=False)
    try:
        checksums = {p.name: compute_sha256(p) for p in sorted(Path(config['dataset_dir']).glob('*.json'))
                     if p.name != 'manifest.json'}
        metadata = {'schema_version': ARTIFACT_SCHEMA_VERSION, 'run_id': run_id,
                    'goal_mode': env.goal_mode if env else None,
                    'goal_spec': env.goal_spec if env else {},
                    'action_catalog_version': config['action_model_version'],
                    'action_model_version': config['action_model_version'],
                    'reward_configuration_version': ('R1-v1' if args.reward_profile=='R1' else
                        'risk-utility-v1' if args.reward_profile=='RISK_UTILITY_V1' else 'r3-security-aware-v1'),
                    'data_maturity':config.get('collection_status','provisional_lab_extract' if config['stage']=='A1' else 'synthetic_fixture'),
                    'dataset_id': config['dataset_id'], 'scenario_id': scenario_id,
                    'graph_source':graph_source,
                    'stage': config['stage'], 'command': args.command, 'seed': args.seed,
                    'alpha': args.alpha, 'gamma': args.gamma,
                    'epsilon_start': args.epsilon_start, 'epsilon_min': args.epsilon_min,
                    'epsilon_decay': args.epsilon_decay, 'episodes': args.episodes if args.command in ('train', 'all', 'analyze') else 0,
                    'max_steps': args.max_steps, 'reward_profile': args.reward_profile,
                    'rewards': {'goal': 100, 'step': -1, 'dead_end': -10, 'invalid_action': -5},
                    'timestamp': timestamp.isoformat(), 'git_commit': commit_for(root),
                    'implementation_fingerprint':source_fingerprint(),'job_id':os.environ.get('RLADPATH_JOB_ID'),
                    'dataset_config': stored_path(root,args.dataset_config) if args.dataset_config else None, 'dataset_dir': stored_path(root,config['dataset_dir']),
                    'snapshot_role':config.get('snapshot_role'),'source_sha256':manifest.get('integrity',{}).get('source_zip_sha256'),
                    'cost_profile_version':(read_yaml(root/args.cost_config).get('version') if args.cost_config else 'unit-action-v1'),
                    'dataset_checksums': checksums, 'quality': quality, 'warnings': warnings,
                    'status': 'running', 'environment': 'Custom RL Environment',
                    'shortest_path_respects_max_steps': True,
                    'provenance': {'collection': manifest.get('collection'),
                                   'availability': manifest.get('availability'), 'role': manifest.get('role'),
                                   'source_declaration': manifest.get('provenance'),
                                   'source_type': manifest.get('provenance', {}).get('source_type') or
                                       ('ToyGraph' if config['stage'] == 'ToyGraph' else 'AD Lab')}}
        if is_r3:
            security_parameters = env.action_security_manifest()
            from rladpath.training.security_model import digest as security_digest
            metadata.update({
                'entry_node': env.entry_node, 'target_node': env.target_node,
                'state_schema_version': 1,
                'environment_semantics_version': env.semantics_version,
                'risk_profile_id': env.risk_profile['profile_id'],
                'reward_contract': env.reward_contract_metadata,
                'reward_fingerprint': env.reward_contract_metadata['fingerprint'],
                'risk_parameter_fingerprint': security_digest({
                    'risk_profile': env.risk_profile,
                    'action_parameters': security_parameters,
                }),
                'training_seeds': args.seeds,
                'hyperparameters': {
                    'episodes': args.episodes, 'alpha': args.alpha, 'gamma': args.gamma,
                    'epsilon_start': args.epsilon_start, 'epsilon_min': args.epsilon_min,
                    'epsilon_decay': args.epsilon_decay,
                    'exploration': exp_strat, 'exploration_strategy': exp_strat,
                    'reverse_episode_replay': rev_rep, 'reverse_replay_enabled': rev_rep,
                    'reverse_replay_passes': 1 if rev_rep else 0,
                    'replay_mode': 'reverse_episode' if rev_rep else 'none',
                },
                'rng_protocol': 'split-v1',
            })
        elif env and env.is_a3:
            metadata.update(environment_context(env))
            metadata['reward_contract']=reward_contract(env)
        save_json(out, 'run_metadata.json', metadata)
        validation = {'passed': True, 'dataset_id': config['dataset_id'], 'manifest': str(config['manifest']),
                      'validated_object_counts': data_summary['validated_counts'], 'dataset_checksums': checksums,
                      'known_builtin_reconciliation_records': data_summary['known_builtin_reconciliation_records'],
                      'sites_modeled': False}
        save_json(out, 'validation_report.json', validation)
        data_nodes = sum(1 for _, d in graph.nodes(data=True) if d.get('type') != 'Virtual')
        virtual_nodes = sum(1 for _, d in graph.nodes(data=True) if d.get('type') == 'Virtual')
        node_types = dict(sorted(Counter(d['type'] for _, d in graph.nodes(data=True)).items()))
        relations = dict(sorted(Counter(d['relation'] for _, _, d in graph.edges(data=True)).items()))
        action_types = dict(sorted(Counter(a['type'] for a in actions.values()).items()))

        save_json(out, 'graph_summary.json', {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(),
                                             'actions': len(actions),
                                             'data_nodes': data_nodes, 'virtual_nodes': virtual_nodes,
                                             'node_types': node_types,
                                             'relations': relations,
                                             'action_types': action_types})

        nodes_list = []
        for n, d in sorted(graph.nodes(data=True), key=lambda x: str(x[0])):
            nodes_list.append({
                'id': n,
                'name': d.get('name'),
                'type': d.get('type'),
                'is_virtual': d.get('type') == 'Virtual',
                'enabled': d.get('enabled'),
                'hasspn': d.get('hasspn'),
                'serviceprincipalnames': d.get('serviceprincipalnames', []),
                'dontreqpreauth': d.get('dontreqpreauth'),
                'admincount': d.get('admincount'),
                'domain_sid': d.get('domain_sid')
            })
        save_json(out, 'nodes.json', nodes_list)

        edges_list = []
        for u, v, k, d in sorted(graph.edges(keys=True, data=True), key=lambda x: (str(x[0]), str(x[1]), str(x[2]))):
            edges_list.append({
                'source': u,
                'target': v,
                'key': k,
                'relation': d.get('relation'),
                'source_data': d.get('source'),
                'rights': d.get('rights'),
                'categories': d.get('categories'),
                'condition': d.get('condition')
            })
        save_json(out, 'edges.json', edges_list)

        unmodeled_ace_counts = data_summary['unmodeled_ace_counts']

        conversion_report = {
            'dataset_id': config['dataset_id'],
            'raw_object_counts': data_summary['validated_counts'],
            'modeled_node_counts': node_types,
            'modeled_edge_counts': relations,
            'supported_relations': ['MemberOf', 'AdminTo', 'ACLCapability', 'HasSession', 'DCSyncCapability'],
            'unsupported_or_omitted_relations': [
                {'relation': 'GPO_Links', 'status': 'omitted', 'count': data_summary['gpo_count'], 'reason': 'GPO object imported; GPO abuse transition not modeled'},
                {'relation': 'Container_Containment', 'status': 'omitted', 'count': data_summary['container_count'], 'reason': 'Structural container hierarchy not modeled as attack capability'},
                {'relation': 'Unmodeled_ACEs', 'status': 'ignored', 'count': sum(unmodeled_ace_counts.values()), 'by_right': dict(sorted(unmodeled_ace_counts.items())), 'reason': 'ACE rights without modeled escalation semantics ignored'}
            ],
            'conversion_scope': 'Modeled capability graph subset; does not claim complete 100% BloodHound entity coverage.'
        }
        save_json(out, 'conversion_report.json', conversion_report)
        save_json(out, 'action_catalog.json', [describe_action(actions[k], graph) for k in sorted(actions)])

        def complete(status='completed'):
            metadata['status'] = status
            metadata['performance']={'load_validate_seconds':load_seconds,'graph_action_build_seconds':graph_seconds,
                                     'pipeline_seconds':perf_counter()-pipeline_clock,'memory_bytes':None,
                                     'raw_objects':sum(data_summary['validated_counts'].values()),'filtered_nodes':len(graph),
                                     'filtered_edges':graph.number_of_edges(),'raw_edges':None,
                                     'raw_edge_note':'SharpHound nested relationships have no one-to-one raw graph edge count'}
            save_json(out, 'run_metadata.json', metadata)
            print(f'Artifacts: {out}')

        if args.command in ('validate', 'build'):
            complete()
            return
        if args.command == 'analyze':
            from rladpath.analysis import analyze
            if is_r3:
                from rladpath.training.r3_analysis import run_r3_analysis
                report = run_r3_analysis(
                    env, out, dataset_id=config['dataset_id'], dataset_checksums=checksums,
                    scenario_id=scenario_id, seeds=args.seeds, episodes=args.episodes,
                    alpha=args.alpha, gamma=args.gamma,
                    epsilon_start=args.epsilon_start, epsilon_min=args.epsilon_min,
                    epsilon_decay=args.epsilon_decay, max_states=args.max_states,
                    planner_seconds=args.planner_seconds,
                    exploration_strategy=exp_strat,
                    reverse_episode_replay=rev_rep,
                )
                metadata.update({
                    'evaluation_seed_count_per_model': report['summary']['evaluation_seed_count_per_model'],
                    'evaluation_seeds_by_training_seed': {
                        str(row['seed']): row['evaluation_seeds'] for row in report['runs']
                    },
                    'replay_validation': {
                        'all_trace_replays_verified': report['summary']['all_trace_replays_verified'],
                        'representative_seed': report['representative_seed'],
                        'representative_path_length': report['representative_path_length'],
                    },
                })
                save_json(out, 'security_parameters.json', report['security_parameters'])
                save_json(out, 'reward_trace.json', report.pop('reward_trace'))
            elif args.reward_profile=='RISK_UTILITY_V1':
                from rladpath.risk_analysis import risk_benchmark
                report=risk_benchmark(env,read_yaml(args.risk_config),config['dataset_id'],seeds=args.seeds,episodes=args.episodes,
                                      checkpoint_every=args.checkpoint_every,max_states=args.max_states,max_seconds=args.planner_seconds,
                                      training_seconds=args.training_seconds,alpha=args.alpha,epsilon_start=args.epsilon_start,
                                      epsilon_min=args.epsilon_min,epsilon_decay=args.epsilon_decay,
                                      max_paths=args.max_paths,path_methods=args.path_methods,remediation_limit=args.remediation_limit)
                metadata['risk_profile_sha256']=report['risk_model']['sha256']
                metadata['rewards']={'profile':'risk-utility-v1','weights':report['risk_model']['weights']}
            else:
                def persist_analysis_model(seed, trained_agent, training):
                    training_metadata={**metadata,'seed':seed,'task_id':scenario_id,
                                       'training_seconds':training['training_seconds'],
                                       'recorded_episodes':training['recorded_episodes'],
                                       'exploration_strategy':exp_strat,
                                       'reverse_episode_replay':rev_rep}
                    save_q_table_model(out/f'q_table_seed_{seed}.json',trained_agent.q_table,training_metadata)
                report = analyze(env, seeds=args.seeds, episodes=args.episodes,
                             cost_config=read_yaml(args.cost_config) if args.cost_config else None,
                             max_states=args.max_states, max_seconds=args.planner_seconds,
                             max_paths=args.max_paths, training_seconds=args.training_seconds,
                             alpha=args.alpha, gamma=args.gamma, epsilon_start=args.epsilon_start,
                               epsilon_min=args.epsilon_min, epsilon_decay=args.epsilon_decay,
                               path_methods=args.path_methods,remediation_limit=args.remediation_limit,
                               model_sink=persist_analysis_model if scenario.get('kind')=='analysis_task' else None,
                               exploration_strategy=exp_strat, reverse_episode_replay=rev_rep)
            report.update(dataset_id=config['dataset_id'], scenario_id=scenario_id, run_id=run_id,
                          provenance=metadata['provenance'], quality=quality, dataset_checksums=checksums,
                          data_maturity=metadata['data_maturity'],graph_source=graph_source)
            report['performance']={'load_validate_seconds':load_seconds,'graph_action_build_seconds':graph_seconds,
                                   'raw_objects':sum(data_summary['validated_counts'].values()),'memory_bytes':None,'raw_edges':None}
            if scenario.get('kind')=='analysis_task':
                report.update(task_id=scenario_id,task_kind='analysis_task',ground_truth=None)
            if is_r3:
                report.update(job_id=metadata['job_id'],
                              implementation_fingerprint=metadata['implementation_fingerprint']['sha256'],
                              source_sha256=metadata['source_sha256'], state_schema_version=1)
            if env.is_a3 and not is_r3:
                report.update(job_id=metadata['job_id'],implementation_fingerprint=metadata['implementation_fingerprint']['sha256'],task_id=scenario_id,snapshot_role=config.get('snapshot_role'),source_sha256=metadata['source_sha256'],run_id=run_id,reward_contract=reward_contract(env),cost_profile_version=metadata['cost_profile_version'],state_schema_version=1)
                save_json(out,'reward_trace.json',{'reward_contract':reward_contract(env),'runs':[{'seed':r['seed'],'steps':r.get('reward_trace',[])} for r in report['runs']]})
            save_json(out, 'analysis_report.json', report)
            if args.reward_profile=='RISK_UTILITY_V1':
                from rladpath.risk import RiskProfile,model_context
                profile=RiskProfile(read_yaml(args.risk_config),actions,config['dataset_id'])
                context=model_context(env,profile,config['dataset_id'],checksums)
                for row in report['runs']:
                    if 'q_table' in row:
                        save_json(out,'risk_q_table_seed_'+str(row['seed'])+'.json',{'risk_model_schema_version':1,
                                  'seed':row['seed'],'context':context,'entries':row['q_table']})
            if not is_r3:
                from rladpath.reporting import write_research_tables
                write_research_tables(out,report)
            complete()
            return
        reachable, shortest_path = shortest_action_path(env)
        shortest_path_result = {'reachable': reachable, 'path_length': len(shortest_path) if reachable else None,
                      'actions': [describe_action(actions[k], graph) for k in shortest_path],
                      'max_steps': env.max_steps, 'respects_max_steps': True}
        scenario_valid = reachable == scenario['expected_reachable']
        if scenario_valid:
            validate_returned_path(scenario, env, shortest_path)
        save_json(out, 'scenario_validation.json', {**scenario, 'entry_sid': entry, 'target_sid': target,
                                                   'shortest_path_reachable': reachable, 'passed': scenario_valid,
                                                   'goal_mode': env.goal_mode,
                                                   'expected_action_in_catalog': True})
        save_json(out, 'shortest_path_result.json', shortest_path_result)
        print(f'Shortest-path reachable: {reachable}; action length: {shortest_path_result["path_length"]}')
        if not scenario_valid:
            complete('failed')
            raise ValueError(f'Scenario reachability mismatch: expected {scenario["expected_reachable"]}, observed {reachable}')
        if args.command in ('check-scenarios', 'baseline'):
            complete()
            return

        if args.command == 'collect-paths':
            agent.q_table = load_q_table_model(args.model_file, env, actions, expected_metadata=metadata)
            metadata['model_file'] = str(Path(args.model_file).resolve())
            model_raw = json.loads(Path(args.model_file).read_text(encoding='utf-8'))
            metadata['training_parameters'] = model_raw['training_metadata']
        else:
            print(f'Training Q-learning: seed={args.seed}, episodes={args.episodes}, R1')
            training_clock=perf_counter()
            agent.train(args.episodes)
            if env.is_a3:metadata['training_seconds']=perf_counter()-training_clock
            save_json(out, 'training_history.json', agent.history)
            with (out / 'training_history.csv').open('w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=['schema_version', *agent.history[0]])
                writer.writeheader()
                writer.writerows({'schema_version': ARTIFACT_SCHEMA_VERSION, **row} for row in agent.history)
            tm = {k: v for k, v in metadata.items() if k not in ('status', 'warnings', 'provenance')}
            save_q_table_model(out / 'q_table.json', agent.q_table, tm)
        if args.command == 'train':
            complete()
            return

        evaluation_clock=perf_counter()
        result = agent.evaluate()
        if env.is_a3:metadata['evaluation_seconds']=perf_counter()-evaluation_clock
        for step in result['actions']:
            action = actions[step['action_id']]
            step.update(describe_action(action, graph))
        optimal = (result['path_length'] == len(shortest_path)) if result['success'] and reachable else None
        if result['success'] == scenario['expected_reachable']:
            expected_seen = validate_returned_path(scenario, env, [a['action_id'] for a in result['actions']])
        else:
            from rladpath.planning import replay
            from rladpath.scenarios import action_matches
            replay(env, [a['action_id'] for a in result['actions']])
            expected_seen = all(any(action_matches(a,spec) for a in result['actions'])
                                for spec in expected_actions(scenario, graph))
        explanation = None
        if result['success'] and not expected_seen:
            explanation = ('Target is already controlled in initial state; no action is needed.'
                           if result['path_length'] == 0 else
                           'A different modeled capability reaches the target; expected action was not exercised.')
        learned = {**result, 'goal_mode': env.goal_mode, 'dataset_id': config['dataset_id'], 'scenario_id': scenario_id,
                   'entry_node': entry, 'target_node': target, 'entry_name': graph.nodes[entry]['name'],
                   'target_name': graph.nodes[target]['name'], 'seed': args.seed,
                   'reward_profile': args.reward_profile, 'shortest_path_length': shortest_path_result['path_length'],
                   'optimal_against_shortest_path': optimal, 'expected_action_seen': expected_seen,
                   'expected_action_explanation': explanation}
        save_json(out, 'learned_path.json', learned)
        base_manifest = manifest
        base_data, base_graph, base_actions = data, graph, actions
        if config.get('baseline_dir'):
            base_manifest_path = resolve_manifest(config['baseline_dir'])
            base_manifest = read_manifest(base_manifest_path)
            base_data = load_dataset(config['baseline_dir'], base_manifest_path)
            base_graph = build_multigraph(base_data, action_model_version=config.get('action_model_version', 'a1-capabilities-v2'))
            base_actions = build_action_candidates(base_graph)
        diff = compare_snapshots(base_manifest.get('dataset_id', config['dataset_id']), config['dataset_id'],
                                 base_data, data, base_graph, graph, base_actions, actions,
                                 base_manifest, manifest)
        save_json(out, 'semantic_diff.json', diff)
        save_json(config['output_dir'], 'latest_semantic_diff.json', diff)
        print(f'Learned path: success={result["success"]}, length={result["path_length"]}, optimal_against_shortest_path={optimal}')
        if result['success'] != scenario['expected_reachable']:
            complete('failed')
            raise ValueError('Greedy rollout did not match scenario expectation')
        if explanation:
            print(f'Expected action: {explanation}')
        complete()
    except Exception as exc:
        failed = locals().get('metadata', {'run_id': run_id, 'dataset_id': config['dataset_id']})
        failed.update(status='failed', error={'type': type(exc).__name__, 'message': str(exc)})
        save_json(out, 'run_metadata.json', failed)
        raise
