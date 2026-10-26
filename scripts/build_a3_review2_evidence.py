"""A3 Real V2 evidence for the Review 2 release (offline, read-only on the A3 bundle and on the lab).

* bundle integrity is re-verified (130/130);
* the ACL and Kerberoast acceptance checks are recomputed in memory with the existing functions of
  scripts/build_a3_real_v2_registry.py and compared with the stored evidence registry (which is not rewritten);
* the ACL choke-point ranking of the existing V2 A3 validation (scripts/run_v2_a3.py, locked configs/v2.yaml) is computed per
  Q-learning training seed so the rank of the AddMember dependency can be reported seed by seed.
Nothing touches the lab, nothing is executed against a directory, and nothing claims that replication (DCSync) was executed.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

import build_a3_real_v2_registry as registry_builder  # noqa: E402
import run_v2_a3 as a3  # noqa: E402
from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.experiment_v2 import choke as ck, choke_run, policies as pol  # noqa: E402
from rladpath.experiment_v2.action_table import load_table  # noqa: E402
from rladpath.experiment_v2.context import build_env, read_config  # noqa: E402
from rladpath.experiment_v2.data import sha256_file  # noqa: E402
from run_v2 import verify_lock  # noqa: E402
from verify_a3_v2_bundle import verify  # noqa: E402

REGISTRY = ROOT / 'outputs/a3_real_v2/evidence_registry.json'
OUT_ROOT = ROOT / 'outputs/a3_real_v2/review2_validation'


def addmember_key(identities):
    keys = [k for k, i in identities.items() if i.get('capability') == 'AddMember' and i['source'] == a3.ENTRY
            and i['target'] == a3.GROUP]
    if len(keys) != 1:
        raise SystemExit(f'expected exactly one AddMember dependency, found {len(keys)}')
    return keys[0]


def per_seed_ranking(cfg, table):
    infos = a3.import_all(ROOT / cfg['data']['output_root'] / 'a3_snapshots')
    graph, actions, _ = a3.build('acl_abuse', infos['acl_abuse'], cfg, table)
    task = a3.goal_task('replication')
    env = build_env(cfg, table, graph, actions, task)
    full = AttackPathEnv(graph, actions, a3.ENTRY, task['target'], a3.HORIZON, task['goal_mode'],
                         action_model_version='a3-capabilities-v2')
    label = gt.label_task(full, **cfg['choke']['ground_truth_limits'])
    positives = ck.positives_from_label(label)
    identities = ck.identities_of(ck.dependency_graph(graph, env.actions_dict))
    key = addmember_key(identities)
    addmember_label = next(c['label'] for c in label['candidates'] if c['identity']['key'] == key)
    seeds = [cfg['evaluation']['seed_base'] + i for i in range(cfg['choke']['rollout_episodes'])]
    rows = []
    for seed in cfg['q_learning']['train_seeds']:
        q_table, _ = pol.train_q(env, seed, cfg['q_learning'])
        ranking = choke_run.internal(ck.ranking_from_evidence(env.base_env, ck.rollout_evidence(env, pol.QPolicy(env, q_table), seeds)),
                                     task['target'])
        rank = next((r['rank'] for r in ranking if r['key'] == key), None)
        rows.append({'training_seed': seed, 'addmember_rank': rank, 'ranking_length': len(ranking),
                     'top1': ranking[0]['identity']['capability'] if ranking else None})
        print('seed', seed, 'AddMember rank', rank, flush=True)
    bl = cfg['baselines']
    baselines = {}
    for name, path in (('bfs', pol.static_bfs_path(env, bl['planner_max_states'], bl['planner_max_seconds']).get('path')),
                       ('static_dijkstra', pol.static_dijkstra_path(env, bl['dijkstra_lambda'], bl['dijkstra_effort_weight'],
                                                                    bl['planner_max_states'], bl['planner_max_seconds']).get('path'))):
        ranking = choke_run.internal(ck.ranking_from_evidence(env.base_env, [{'actions': path, 'weight': 1}] if path else []),
                                     task['target'])
        baselines[name] = next((r['rank'] for r in ranking if r['key'] == key), None)
    return {'task': {k: task[k] for k in ('entry', 'target', 'goal_mode', 'horizon')}, 'addmember_key': key,
            'addmember_ground_truth_label': addmember_label, 'ground_truth_status': label['ground_truth_status'],
            'positives': sorted(positives), 'per_seed': rows, 'baseline_addmember_rank': baselines,
            'q_rank_1_seeds': sum(1 for r in rows if r['addmember_rank'] == 1), 'seeds_total': len(rows)}


def main():
    cfg = read_config()
    lock_digest = verify_lock(cfg)
    before = verify()
    stored = json.loads(REGISTRY.read_text(encoding='utf-8'))
    manifest = json.loads((registry_builder.BUNDLE / 'manifests/dataset-manifest.json').read_text(encoding='utf-8-sig'))
    snapshots = {dataset_id: registry_builder.load(dataset_id) for dataset_id, *_ in registry_builder.SNAPSHOTS}
    acl = registry_builder.acl_acceptance(manifest, snapshots)
    kerberoast = registry_builder.kerberoast_acceptance(manifest, snapshots)
    table = load_table(ROOT / cfg['data']['action_table'])
    supplement = load_table(ROOT / 'configs/v2_action_risk_a3.yaml')
    table = {**table, 'rows': {**table['rows'], **supplement['rows']}}
    ranking = per_seed_ranking(cfg, table)
    after = verify()
    stored_acl = stored['scenarios'][0]['acceptance']['checks']
    stored_kerb = stored['scenarios'][1]['acceptance']['checks']
    assertions = {
        'bundle_integrity_130_of_130': before['pass'] and (before['indexed_files'], before['verified_files']) == (130, 130)
        and after['pass'],
        'acl_addmember_delta_0_1_0': acl['checks']['addmember_count_baseline_abuse_restored'] == [0, 1, 0],
        'modeled_path_addmember_then_replication': acl['checks']['expected_path'] == ['ADD_MEMBER', 'DIRECTORY_REPLICATION_ACCESS']
        and acl['checks']['abuse_path_matches_expected'],
        'addmember_hard_internal_choke_point': ranking['addmember_ground_truth_label'] == 'hard_internal_choke_point',
        'q_rank_1_all_seeds': ranking['q_rank_1_seeds'] == ranking['seeds_total'] == 5,
        'baseline_and_restored_unreachable_in_declared_horizon': acl['checks']['baseline_unreachable_in_horizon']
        and acl['checks']['restored_unreachable_in_horizon'],
        'kerberoast_actions_0_19_0': (kerberoast['checks']['baseline_kerberoast_actions'], kerberoast['checks']['enabled_kerberoast_actions'],
                                      kerberoast['checks']['restored_kerberoast_actions']) == (0, 19, 0),
        'event_4769_record_17092280': kerberoast['event']['EventId'] == '4769' and kerberoast['event']['RecordId'] == '17092280',
        'credential_recovery_false': kerberoast['checks']['credential_recovery'] is False,
        'kerberoast_choke_ground_truth_not_applicable': stored['scenarios'][1]['choke_point_ground_truth']['status'] == 'not_applicable',
        'no_dcsync_execution_claim': 'No replication or DCSync operation was executed' in acl['claim'],
        'recomputed_checks_equal_stored_registry': acl['checks'] == stored_acl and kerberoast['checks'] == stored_kerb}
    record = {'kind': 'a3_review2_validation', 'offline': True, 'lab_touched': False,
              'v2_config_sha256': lock_digest, 'evidence_registry': {'path': REGISTRY.relative_to(ROOT).as_posix(),
                                                                     'sha256': sha256_file(REGISTRY)},
              'bundle_integrity': {k: after[k] for k in ('indexed_files', 'verified_files', 'missing_files', 'hash_mismatches', 'pass')},
              'acl': {'checks': acl['checks'], 'claim': acl['claim']}, 'acl_choke_ranking': ranking,
              'kerberoast': {'checks': kerberoast['checks'], 'event': kerberoast['event'], 'claim': kerberoast['claim'],
                             'role': 'action and event corroboration only; no choke-point ground truth'},
              'assertions': assertions, 'pass': all(assertions.values())}
    record['bundle_modified'] = False if before['index_sha256'] == after['index_sha256'] and after['pass'] else True
    out = OUT_ROOT / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    path = out / 'a3_validation.json'
    path.write_text(json.dumps(record, indent=1, default=str), encoding='utf-8')
    print(json.dumps(assertions, indent=1), record['pass'], path)
    return 0 if record['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
