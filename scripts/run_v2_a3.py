"""A3 Real V2, ACL scenario, measured on three re-collected SharpHound snapshots (no graph-clone removal).

baseline (2026-10-23 18:24 +07) -> acl_abuse (18:32) -> restored (19:41). The restored state is a real collection,
so "no route to the goal" there is a measurement, not a simulation of removing a dependency. Kerberoast is used only to
quote the real Event 4769 for the parameter table; nothing here runs path-finding on the Kerberoast snapshots.
"""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

from rladpath.data.snapshot_importer import ImportLimits, import_snapshot  # noqa: E402
from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.experiment_v2 import choke as ck  # noqa: E402
from rladpath.experiment_v2 import choke_run  # noqa: E402
from rladpath.experiment_v2 import policies as pol  # noqa: E402
from rladpath.experiment_v2.action_table import load_table  # noqa: E402
from rladpath.experiment_v2.context import build_env, read_config  # noqa: E402
from rladpath.experiment_v2.data import load_model, sha256_file  # noqa: E402
from run_v2 import verify_lock  # noqa: E402
from verify_a3_v2_bundle import BUNDLE, verify  # noqa: E402

ENTRY = 'S-1-5-21-1466586123-1960960237-480500863-1139'
GROUP = 'S-1-5-21-1466586123-1960960237-480500863-1151'
DOMAIN = 'S-1-5-21-1466586123-1960960237-480500863'
HORIZON = 10
SNAPSHOTS = {'baseline': 'acl/raw/sharphound/baseline', 'acl_abuse': 'acl/raw/sharphound/acl_abuse',
             'restored': 'acl/raw/sharphound/restored'}
GOALS = {'replication': {'goal_mode': 'REPLICATION_REACHED', 'target': DOMAIN},
         'membership': {'goal_mode': 'MEMBERSHIP_REACHED', 'target': GROUP}}


def import_all(out_root):
    infos = {}
    for role, relative in SNAPSHOTS.items():
        directory = BUNDLE / 'scenarios' / relative
        manifest = json.loads((directory / 'snapshot-manifest.json').read_text(encoding='utf-8-sig'))
        entry = manifest['zip_files'][0]
        source = directory / entry['file_name']
        if sha256_file(source).lower() != entry['sha256'].lower():
            raise SystemExit(f'{role}: ZIP differs from its collector manifest')
        target = out_root / role
        if not (target / 'manifest.yaml').is_file():
            import_snapshot(source, target, stage='A3', snapshot_role=role, dataset_id=f'A3_REAL_V2_ACL_{role.upper()}',
                            metadata={'scenario_id': 'A3_REAL_V2_ACL_REPLICATION', 'collection': {
                                k: manifest['collection'][k] for k in ('collector_host', 'collector_account',
                                                                       'collection_methods', 'utc_started', 'utc_completed')
                                if manifest['collection'].get(k) is not None}}, limits=ImportLimits())
        infos[role] = {'dataset_dir': str(target / 'json'), 'manifest': str(target / 'manifest.yaml'),
                       'zip': entry['file_name'], 'zip_sha256': entry['sha256'].lower(),
                       'utc_started': manifest['collection']['utc_started'],
                       'utc_completed': manifest['collection']['utc_completed']}
    return infos


def ace_check(info):
    """Raw SharpHound ACEs on the target group for the entry principal, plus the modeled edge and actions."""
    found = []
    for path in sorted(Path(info['dataset_dir']).glob('*groups.json')):
        for obj in json.loads(path.read_text(encoding='utf-8-sig')).get('data', []):
            if obj['ObjectIdentifier'] == GROUP:
                found += [ace for ace in obj.get('Aces') or [] if ace['PrincipalSID'] == ENTRY]
    return found


def build(role, info, cfg, table):
    graph, actions, _ = load_model(info)
    edges = [d for u, v, d in graph.edges(data=True) if u == ENTRY and v == GROUP and d.get('relation') == 'ACLCapability']
    addmember_actions = [a for a in actions.values() if a['type'] == 'ADD_MEMBER' and a['source'] == ENTRY
                         and a['target'] == GROUP and a.get('capability') == 'AddMember']
    return graph, actions, {'nodes': len(graph), 'edges': graph.number_of_edges(), 'actions': len(actions),
                            'entry_to_group_acl_edges': [d.get('rights') for d in edges],
                            'addmember_actions_entry_to_group': len(addmember_actions)}


def goal_task(name):
    g = GOALS[name]
    return {'task_id': f'a3_acl_{name}', 'entry': ENTRY, 'target': g['target'], 'horizon': HORIZON,
            'goal_mode': g['goal_mode'], 'target_name': name}


def pathfinding(cfg, table, graph, actions, task, seeds, q):
    env = build_env(cfg, table, graph, actions, task)
    bl = cfg['baselines']
    rows = {}
    started = perf_counter()
    bfs = pol.static_bfs_path(env, bl['planner_max_states'], bl['planner_max_seconds'])
    dj = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'], bl['planner_max_states'],
                                  bl['planner_max_seconds'])
    full_env = AttackPathEnv(graph, actions, ENTRY, task['target'], HORIZON, task['goal_mode'],
                             action_model_version='a3-capabilities-v2')
    from rladpath.planning import plan
    full_bfs = plan(full_env, 'bfs', max_states=bl['planner_max_states'], max_seconds=bl['planner_max_seconds'])
    enumeration = gt.enumerate_minimal_paths(full_env, cfg['choke']['ground_truth_limits'])
    describe = lambda path: [(actions[a]['type'], actions[a].get('capability')) for a in (path or [])]  # noqa: E731
    rows['planners'] = {'bfs_status': bfs['status'], 'bfs_path': describe(bfs.get('path')),
                        'dijkstra_status': dj['status'], 'dijkstra_path': describe(dj.get('path')),
                        'bfs_status_full_catalog': full_bfs['status'], 'slice_actions': len(env.actions_dict),
                        'catalog_actions': len(actions)}
    rows['exact_enumeration'] = {'status': enumeration['status'], 'minimal_paths': len(enumeration['paths']),
                                 'routes': [describe(p['actions']) for p in enumeration['paths']]}
    results = {}
    results['bfs'] = pol.evaluate(env, pol.StaticPath(env, bfs.get('path'), 'bfs'), seeds)
    results['dijkstra'] = pol.evaluate(env, pol.StaticPath(env, dj.get('path'), 'dijkstra'), seeds)
    dp = pol.exact_dp(env, cfg['exact_dp']['max_states'])
    results['exact_dp'] = pol.evaluate(env, pol.TablePolicy(env, dp['table']), seeds)
    qs = []
    for seed in q['train_seeds']:
        table_q, _ = pol.train_q(env, seed, q)
        qs.append(pol.evaluate(env, pol.QPolicy(env, table_q), seeds))
    rows['simulation'] = {name: {'mean_return': r['mean_return'], 'goal_rate': r['goal_rate'],
                                 'blocked_rate': r['blocked_rate'], 'mean_steps': r['mean_steps']}
                          for name, r in results.items()}
    rows['simulation']['q_learning'] = {'mean_return': statistics.fmean(r['mean_return'] for r in qs),
                                        'goal_rate': statistics.fmean(r['goal_rate'] for r in qs),
                                        'blocked_rate': statistics.fmean(r['blocked_rate'] for r in qs),
                                        'mean_steps': statistics.fmean(r['mean_steps'] for r in qs),
                                        'seed_means': [r['mean_return'] for r in qs]}
    rows['dp_expected_return'] = dp['value']
    rows['dp_states'] = dp['states']
    rows['seconds'] = round(perf_counter() - started, 1)
    return env, full_env, rows, dp


def choke_ranking(cfg, graph, env, full_env, dp, task, seeds, q):
    """Rankings on the acl_abuse graph; exact ground truth from enumeration. No removal is simulated."""
    label = gt.label_task(full_env, **cfg['choke']['ground_truth_limits'])
    positives = ck.positives_from_label(label) if label['ground_truth_status'] == 'complete' else set()
    parts = []
    for seed in q['train_seeds']:
        table_q, _ = pol.train_q(env, seed, q)
        parts.append(ck.rollout_evidence(env, pol.QPolicy(env, table_q), seeds))
    bl = cfg['baselines']
    bfs = pol.static_bfs_path(env, bl['planner_max_states'], bl['planner_max_seconds']).get('path')
    dj = pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'], bl['planner_max_states'],
                                  bl['planner_max_seconds']).get('path')
    rankings = {'q_learning': ck.ranking_from_evidence(env.base_env, choke_run.merge_evidence(parts)),
                'dp_policy': ck.ranking_from_evidence(env.base_env, ck.rollout_evidence(env, pol.TablePolicy(env, dp['table']),
                                                                                       seeds)),
                'bfs': ck.ranking_from_evidence(env.base_env, [{'actions': bfs, 'weight': 1}] if bfs else []),
                'dijkstra': ck.ranking_from_evidence(env.base_env, [{'actions': dj, 'weight': 1}] if dj else [])}
    dg = ck.dependency_graph(graph, env.actions_dict)
    identities = ck.identities_of(dg)
    target = task['target']
    rankings['betweenness_entry_target'] = ck._scores_to_ranking(ck.entry_target_betweenness(dg, ENTRY, target), identities)
    cut = ck.minimum_cut_keys(dg, ENTRY, target, uncuttable_target=target)
    rankings['min_cut'] = ck._scores_to_ranking({k: 1.0 for k in cut}, identities)
    rankings = {k: choke_run.internal(v, target) for k, v in rankings.items()}
    metrics = {k: ck.score_ranking(v, positives, cfg['choke']['topk']) for k, v in rankings.items()}
    show = lambda r: {'rank': r['rank'], 'relation': r['identity']['relation'], 'capability': r['identity']['capability'],  # noqa: E731
                      'source': r['identity']['source'], 'target': r['identity']['target'], 'key': r['key']}
    return {'ground_truth_status': label['ground_truth_status'], 'minimal_paths': label['successful_path_count'],
            'positives': sorted(positives),
            'candidates': [{'key': c['identity']['key'], 'scope': c['scope'], 'label': c['label'], 'coverage': c['coverage']}
                           for c in label['candidates']],
            'rankings': {k: [show(r) for r in v[:5]] for k, v in rankings.items()}, 'metrics': metrics}


def event_4769():
    index = {}
    with open(BUNDLE / 'SHA256.csv', newline='', encoding='utf-8-sig') as handle:
        index = {r['RelativePath']: r for r in csv.DictReader(handle)}
    relative = 'evidence/kerberoast/dc/kerberoast/tgs-events-20261023-200230/matched-4769.csv'
    path = BUNDLE / relative
    verified = sha256_file(path) == index[relative]['SHA256'].lower()
    with open(path, newline='', encoding='utf-8-sig') as handle:
        event = next(csv.DictReader(handle))
    return {'source_file': relative, 'sha256': index[relative]['SHA256'].lower(), 'hash_verified': verified,
            'event': event, 'use': 'reference for the KERBEROAST row of the action-risk table only (Event 4769 is the '
                                   'observable); not used for path-finding or for any probability',
            'observed_vs_table': {'service_ticket_status': event['Status'], 'ticket_encryption_type': event['TicketEncryptionType'],
                                  'table_row': {'mitre_technique': 'T1558.003', 'windows_event_id': '4769'}},
            'note': 'one successful request; it carries no detection probability and does not calibrate the table'}


def main():
    cfg = read_config()
    digest = verify_lock(cfg)
    report = verify()
    if not report['pass']:
        raise SystemExit('A3 bundle integrity failed')
    table = load_table(ROOT / cfg['data']['action_table'])
    supplement = load_table(ROOT / 'configs/v2_action_risk_a3.yaml')
    if set(table['rows']) & set(supplement['rows']):
        raise SystemExit('the A3 supplement must not override locked rows')
    table = {**table, 'rows': {**table['rows'], **supplement['rows']}}
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = ROOT / cfg['data']['output_root'] / 'a3' / run_id
    out.mkdir(parents=True)
    infos = import_all(ROOT / cfg['data']['output_root'] / 'a3_snapshots')
    seeds = [cfg['evaluation']['seed_base'] + i for i in range(cfg['evaluation']['episodes'])]
    q = cfg['q_learning']
    data, per_role = {}, {}
    for role in ('baseline', 'acl_abuse', 'restored'):
        graph, actions, summary = build(role, infos[role], cfg, table)
        aces = ace_check(infos[role])
        summary['raw_ace_entry_on_group'] = [{k: a[k] for k in ('RightName', 'IsInherited', 'PrincipalType')} for a in aces]
        summary['raw_addmember_ace_count'] = sum(a['RightName'] == 'AddMember' for a in aces)
        per_role[role] = {'graph': summary, 'collection': {k: infos[role][k] for k in ('zip', 'zip_sha256', 'utc_started',
                                                                                     'utc_completed')}}
        data[role] = (graph, actions)
        print(role, summary, flush=True)
    counts = [per_role[r]['graph']['raw_addmember_ace_count'] for r in ('baseline', 'acl_abuse', 'restored')]
    action_counts = [per_role[r]['graph']['addmember_actions_entry_to_group'] for r in ('baseline', 'acl_abuse', 'restored')]
    checks = {'raw_addmember_ace_count_baseline_abuse_restored': counts,
              'modeled_addmember_actions_baseline_abuse_restored': action_counts,
              'pass': counts == [0, 1, 0] and action_counts == [0, 1, 0]}
    results = {}
    for goal in GOALS:
        task = goal_task(goal)
        results[goal] = {}
        for role in ('acl_abuse', 'restored', 'baseline'):
            graph, actions = data[role]
            env, full_env, rows, dp = pathfinding(cfg, table, graph, actions, task, seeds, q)
            results[goal][role] = rows
            print(goal, role, rows['planners']['bfs_status'], rows['exact_enumeration'], flush=True)
            if role == 'acl_abuse' and goal == 'replication':
                choke = choke_ranking(cfg, graph, env, full_env, dp, task, seeds[:cfg['choke']['rollout_episodes']], q)
    reachable_abuse = results['replication']['acl_abuse']['exact_enumeration']['status'] == 'complete_reachable'
    unreachable_after = all(results[g][r]['exact_enumeration']['status'] == 'complete_unreachable'
                            and results[g][r]['planners']['bfs_status'] == 'unreachable'
                            and results[g][r]['planners']['bfs_status_full_catalog'] == 'unreachable'
                            and results[g][r]['simulation']['q_learning']['goal_rate'] == 0.0
                            for g in GOALS for r in ('restored', 'baseline'))
    verdict = {'ace_delta_0_1_0': checks['pass'], 'abuse_reachable_in_horizon': reachable_abuse,
               'restored_and_baseline_unreachable_in_horizon': unreachable_after,
               'measurement_kind': 'three re-collected SharpHound snapshots (real data), not a graph-clone simulation',
               'collections_local_plus7': ['2026-10-23 18:24:46', '2026-10-23 18:32:46', '2026-10-23 19:41:26'],
               'horizon': HORIZON, 'entry': ENTRY, 'goals': GOALS, 'config_sha256': digest}
    (out / 'a3_acl_results.json').write_text(json.dumps({'verdict': verdict, 'ace_checks': checks, 'snapshots': per_role,
                                                         'pathfinding': results, 'choke_on_acl_abuse': choke}, indent=1,
                                                        default=str), encoding='utf-8')
    (out / 'event_4769_reference.json').write_text(json.dumps(event_4769(), indent=1), encoding='utf-8')
    print(json.dumps(verdict, indent=1))
    print(out)


if __name__ == '__main__':
    main()
