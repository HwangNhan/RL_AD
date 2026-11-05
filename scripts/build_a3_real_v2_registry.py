"""Build the A3 Real V2 evidence registry and run its acceptance checks (read-only on raw data).

Links the six registered snapshot datasets to their DC/endpoint evidence and the bundle
index, then checks the semantic expectations against the production graph, action model,
planner and replay. Nothing here executes or recommends any action on a directory.
"""
import csv
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.planning import plan, replay  # noqa: E402
from rladpath.readiness import load_snapshot  # noqa: E402
from rladpath.data.semantic_diff import compare_snapshots  # noqa: E402
from register_a3_real_v2 import SNAPSHOTS  # noqa: E402
from verify_a3_v2_bundle import BUNDLE, sha256, verify  # noqa: E402

OUT = ROOT / 'outputs/a3_real_v2'
HORIZON = 10
EXPECTED_ACL_SEQUENCE = ['ADD_MEMBER', 'DIRECTORY_REPLICATION_ACCESS']


def load(dataset_id):
    config, manifest, data, graph, actions = load_snapshot(f'configs/datasets/{dataset_id}.yaml', ROOT)
    return {'config': config, 'manifest': manifest, 'data': data, 'graph': graph, 'actions': actions}


def exact_addmember(snapshot, entry, target):
    return [(u, v) for u, v, d in snapshot['graph'].edges(data=True)
            if (u, v) == (entry, target) and d.get('relation') == 'ACLCapability' and d.get('rights') == 'AddMember']


def planned(snapshot, entry, domain):
    graph, actions = snapshot['graph'], snapshot['actions']
    env = AttackPathEnv(graph, actions, entry, domain, HORIZON, 'REPLICATION_REACHED',
                        action_model_version='a3-capabilities-v2')
    result = plan(env, 'dijkstra', max_states=20000, max_seconds=30)
    row = {'planner_status': result['status'], 'horizon': HORIZON, 'path': result.get('path')}
    if result['status'] == 'found':
        types = [actions[a]['type'] for a in result['path']]
        outcome = replay(env, result['path'])
        row.update(action_types=types, replay_success=outcome['success'],
                   replay_termination=outcome['termination_reason'])
    return row


def acl_acceptance(manifest, snapshots):
    scenario = next(s for s in manifest['scenarios'] if s['scenario_type'] == 'ACL_ABUSE')
    entry, target = scenario['entry_sid'], scenario['target_group_sid']
    domain = scenario['target_domain_sid']
    base, abuse, restored = (snapshots[k] for k in ('A3_REAL_V2_ACL_BASELINE', 'A3_REAL_V2_ACL_ABUSE',
                                                    'A3_REAL_V2_ACL_RESTORED'))
    counts = [len(exact_addmember(s, entry, target)) for s in (base, abuse, restored)]
    forward = compare_snapshots('A3_REAL_V2_ACL_BASELINE', 'A3_REAL_V2_ACL_ABUSE', base['data'], abuse['data'],
                                base['graph'], abuse['graph'], base['actions'], abuse['actions'],
                                base['manifest'], abuse['manifest'])
    back = compare_snapshots('A3_REAL_V2_ACL_BASELINE', 'A3_REAL_V2_ACL_RESTORED', base['data'], restored['data'],
                             base['graph'], restored['graph'], base['actions'], restored['actions'],
                             base['manifest'], restored['manifest'])
    replays = {name: planned(s, entry, domain) for name, s in
               (('baseline', base), ('acl_abuse', abuse), ('restored', restored))}
    abuse_replay = replays['acl_abuse']
    checks = {
        'addmember_count_baseline_abuse_restored': counts,
        'baseline_no_exact_addmember': counts[0] == 0,
        'abuse_exactly_one_addmember': counts[1] == 1,
        'restored_no_exact_addmember': counts[2] == 0,
        'abuse_adds_exactly_one_edge_and_one_action':
            len(forward['edges_added']) == 1 and len(forward['actions_added']) == 1
            and not forward['edges_removed'] and not forward['actions_removed'],
        'restored_has_no_security_delta':
            not any(back[k] for k in ('edges_added', 'edges_removed', 'actions_added', 'actions_removed',
                                      'nodes_added', 'nodes_removed', 'property_changes')),
        'added_action_types': sorted({a['type'] for a in forward['actions_added']}),
        'expected_path': EXPECTED_ACL_SEQUENCE,
        'abuse_path_matches_expected': abuse_replay.get('action_types') == EXPECTED_ACL_SEQUENCE,
        'independent_replay_pass': bool(abuse_replay.get('replay_success')),
        'baseline_unreachable_in_horizon': replays['baseline']['planner_status'] == 'unreachable',
        'restored_unreachable_in_horizon': replays['restored']['planner_status'] == 'unreachable',
    }
    return {'scenario_id': scenario['scenario_id'], 'entry_sid': entry, 'target_group_sid': target,
            'bridge_group_sid': scenario['bridge_group_sid'], 'target_domain_sid': domain,
            'replays': replays, 'checks': checks,
            'pass': all(v for k, v in checks.items() if isinstance(v, bool)),
            'claim': 'The modeled capability path reaches a replication-capable state within the declared '
                     'horizon. No replication or DCSync operation was executed.'}


def kerberoast_acceptance(manifest, snapshots):
    scenario = next(s for s in manifest['scenarios'] if s['scenario_type'] == 'KERBEROAST')
    entry, service = scenario['entry_sid'], scenario['service_account_sid']
    base, enabled, restored = (snapshots[k] for k in ('A3_REAL_V2_KERBEROAST_BASELINE',
                                                      'A3_REAL_V2_KERBEROAST_ENABLED',
                                                      'A3_REAL_V2_KERBEROAST_RESTORED'))

    def kerberoast(snapshot):
        return [a for a in snapshot['actions'].values() if a['type'] == 'KERBEROAST']

    forward = compare_snapshots('A3_REAL_V2_KERBEROAST_BASELINE', 'A3_REAL_V2_KERBEROAST_ENABLED',
                                base['data'], enabled['data'], base['graph'], enabled['graph'],
                                base['actions'], enabled['actions'], base['manifest'], enabled['manifest'])
    back = compare_snapshots('A3_REAL_V2_KERBEROAST_BASELINE', 'A3_REAL_V2_KERBEROAST_RESTORED',
                             base['data'], restored['data'], base['graph'], restored['graph'],
                             base['actions'], restored['actions'], base['manifest'], restored['manifest'])
    spn_changes = [c for c in forward['property_changes'] if c['node'] == service]
    with open(BUNDLE / 'evidence/kerberoast/dc/kerberoast/tgs-events-20261023-200230/matched-4769.csv',
              newline='', encoding='utf-8-sig') as handle:
        event = next(csv.DictReader(handle))
    enabled_actions = kerberoast(enabled)
    checks = {
        'baseline_kerberoast_actions': len(kerberoast(base)),
        'enabled_kerberoast_actions': len(enabled_actions),
        'enabled_kerberoast_targets': sorted({a['target'] for a in enabled_actions}),
        'restored_kerberoast_actions': len(kerberoast(restored)),
        'baseline_no_kerberoast_action': not kerberoast(base),
        'enabled_single_service_account_target': {a['target'] for a in enabled_actions} == {service},
        'enabled_entry_has_kerberoast_action': sum(a['source'] == entry for a in enabled_actions) == 1,
        'enabled_adds_only_the_spn_property_change':
            [c['property'] for c in spn_changes] != [] and len(forward['property_changes']) == len(spn_changes)
            and not forward['edges_added'] and not forward['edges_removed'],
        'restored_has_no_security_delta':
            not any(back[k] for k in ('edges_added', 'edges_removed', 'actions_added', 'actions_removed',
                                      'nodes_added', 'nodes_removed', 'property_changes')),
        'event_id_4769': event['EventId'] == '4769',
        'event_record_id_matches_manifest': int(event['RecordId']) == scenario['tgs_event_record_id'],
        'event_service_matches': event['ServiceName'] == scenario['service_account'],
        'event_service_sid_matches': event['ServiceSid'] == service,
        'event_requester_matches': event['TargetUserName'].split('@')[0] == 'nhan2.user',
        'event_status_success': event['Status'] == scenario['ticket_status'],
        'credential_recovery': False,
    }
    return {'scenario_id': scenario['scenario_id'], 'entry_sid': entry, 'service_account_sid': service,
            'spn_property_changes': spn_changes, 'event': {k: event[k] for k in (
                'EventId', 'RecordId', 'TargetUserName', 'ServiceName', 'ServiceSid', 'Status',
                'TicketEncryptionType')},
            'checks': checks,
            'pass': all(v for k, v in checks.items() if isinstance(v, bool) and k != 'credential_recovery')
            and checks['credential_recovery'] is False,
            'choke_point_ground_truth_status': 'not_applicable',
            'validation_role': 'action_and_event_corroboration',
            'claim': 'Event 4769 corroborates a successful TGS request. It does not show credential '
                     'recovery, account control or privilege escalation.'}


def build(write=False):
    """Derive the A3 evidence registry. Read-only by default: the official artifact is only written when the CLI
    explicitly asks for it, so a test that calls this can never change `outputs/a3_real_v2/evidence_registry.json`.
    """
    integrity = verify()
    if not integrity['pass']:
        raise SystemExit('Bundle integrity failed')
    manifest = json.loads((BUNDLE / 'manifests/dataset-manifest.json').read_text(encoding='utf-8-sig'))
    with open(BUNDLE / 'SHA256.csv', newline='', encoding='utf-8-sig') as handle:
        index = {row['RelativePath']: row for row in csv.DictReader(handle)}
    snapshots = {dataset_id: load(dataset_id) for dataset_id, *_ in SNAPSHOTS}

    def evidence(prefix):
        return [{'path': p, 'bytes': int(r['Bytes']), 'sha256': r['SHA256'].lower()}
                for p, r in sorted(index.items()) if p.startswith(prefix) and not p.endswith('SHA256.csv')]

    datasets = []
    for dataset_id, scenario, role, _, scenario_id in SNAPSHOTS:
        config = yaml.safe_load((ROOT / f'configs/datasets/{dataset_id}.yaml').read_text(encoding='utf-8'))
        sm = snapshots[dataset_id]['manifest']
        datasets.append({'dataset_id': dataset_id, 'scenario_id': scenario_id, 'snapshot_role': role,
                         'stage': 'A3', 'source_type': 'sharphound_zip', 'evidence_class': config['evidence_class'],
                         'empirical': config['empirical'], 'manifest': config['manifest'],
                         'source_zip_name': sm['integrity']['source_zip_name'],
                         'source_zip_sha256': sm['integrity']['source_zip_sha256']})
    acl = acl_acceptance(manifest, snapshots)
    kerberoast = kerberoast_acceptance(manifest, snapshots)
    registry = {
        'registry_version': 1, 'bundle_id': manifest['dataset_id'],
        'bundle': integrity['bundle'], 'bundle_index_sha256': integrity['index_sha256'],
        'bundle_integrity': {k: integrity[k] for k in (
            'indexed_files', 'verified_files', 'missing_files', 'size_mismatches', 'hash_mismatches',
            'unindexed_files', 'pass')},
        'datasets': datasets,
        'scenarios': [
            {'scenario_id': acl['scenario_id'], 'type': 'ACL_ABUSE', 'datasets': [d['dataset_id'] for d in datasets
                                                                                if d['scenario_id'] == acl['scenario_id']],
             'dc_event_evidence': evidence('scenarios/acl/raw/dc-evidence/'),
             'semantic_expectations': {k: v for k, v in manifest['semantic_expectations'].items() if k.startswith('acl')},
             'choke_point_ground_truth': {
                 'status': 'reference_label',
                 'scope': 'internal_dependency',
                 'candidate': {'kind': 'transition_dependency', 'subtype': 'permission_dependency',
                               'source': acl['entry_sid'],
                               'target': acl['target_group_sid'], 'relation': 'ACLCapability',
                               'capability': 'AddMember'},
                 'basis': 'Lab design: controlled AddMember ACE; corroborated by SharpHound delta and DC events.'},
             'acceptance': acl},
            {'scenario_id': kerberoast['scenario_id'], 'type': 'KERBEROAST',
             'datasets': [d['dataset_id'] for d in datasets if d['scenario_id'] == kerberoast['scenario_id']],
             'dc_event_evidence': evidence('evidence/kerberoast/dc/'),
             'endpoint_evidence': evidence('evidence/kerberoast/endpoint/'),
             'semantic_expectations': {k: v for k, v in manifest['semantic_expectations'].items()
                                       if k.startswith('kerberos')},
             'choke_point_ground_truth': {'status': 'not_applicable',
                                          'validation_role': 'action_and_event_corroboration'},
             'acceptance': kerberoast},
        ],
        'pass': integrity['pass'] and acl['pass'] and kerberoast['pass'],
    }
    if write:
        publish_registry(registry, integrity)
    return registry, integrity


def compute_registry():
    """Pure: derive the registry from the snapshots and write nothing. This is what tests may call."""
    return build(write=False)


def publish_registry(registry, integrity, output=OUT):
    """Write the official registry. Only the CLI does this; importing this module never publishes anything."""
    output.mkdir(parents=True, exist_ok=True)
    (output / 'integrity_report.json').write_text(json.dumps(integrity, indent=2), encoding='utf-8')
    (output / 'evidence_registry.json').write_text(json.dumps(registry, indent=2, sort_keys=True), encoding='utf-8')
    return {'registry': str(output / 'evidence_registry.json'),
            'integrity_report': str(output / 'integrity_report.json')}


if __name__ == '__main__':
    result, integrity_report = compute_registry()
    publish_registry(result, integrity_report)
    print(json.dumps({'pass': result['pass'], 'acl': result['scenarios'][0]['acceptance']['checks'],
                      'kerberoast': result['scenarios'][1]['acceptance']['checks']}, indent=2, default=str))
    sys.exit(0 if result['pass'] else 1)
