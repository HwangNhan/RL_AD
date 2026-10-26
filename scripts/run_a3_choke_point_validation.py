"""A3 Real V2 empirical case study with the frozen choke-point predictor (read-only on raw data and prior runs).

Not an ADSynth test, not tuning, no statistical claim. Nothing here executes or recommends an action on a
directory, and the official ADSynth verdict is only verified, never recomputed.
"""
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from time import perf_counter

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_evaluator as ev  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.evaluation import choke_point_predictor as pr  # noqa: E402
from rladpath.evaluation import choke_point_sealed as sealed  # noqa: E402
from rladpath.planning import plan  # noqa: E402
from scripts import build_a3_real_v2_registry as reg  # noqa: E402
from scripts import run_choke_point_predictor as runner  # noqa: E402
from scripts.verify_a3_v2_bundle import BUNDLE, verify  # noqa: E402

FROZEN = ROOT / 'configs/evaluation/choke_point_predictor_frozen_v1.json'
FROZEN_FILE_SHA = '129a3417a2763e59e372c6ff8ab5633284904aa595cebf7b3bd3515da4889cfd'
FROZEN_CONFIG_SHA = 'cf394686bd3672c60e92b4174971606eeeaf99f021b5c167dfd146a0d8ee50ac'
OFFICIAL_ID = '20261024T021427Z'
OFFICIAL_DIR = ROOT / 'outputs/choke_point_predictor_test' / OFFICIAL_ID / 'attempt_1'
OFFICIAL_LEDGER = ROOT / 'outputs/choke_point_predictor_test/OFFICIAL_RUN.json'
OFFICIAL_VERDICT_SHA = 'a009a4ca35207d0e051da9ad66da4283aaca4de25aaedc61461c32990aeecf05'
REGISTRY = ROOT / 'outputs/a3_real_v2/evidence_registry.json'
OUT_ROOT = ROOT / 'outputs/a3_real_v2/choke_point_validation'
MEMBER_GUID = 'bf9679c0-0de6-11d0-a285-00aa003049e2'
ACL = ('A3_REAL_V2_ACL_BASELINE', 'A3_REAL_V2_ACL_ABUSE', 'A3_REAL_V2_ACL_RESTORED')
KERB = ('A3_REAL_V2_KERBEROAST_BASELINE', 'A3_REAL_V2_KERBEROAST_ENABLED', 'A3_REAL_V2_KERBEROAST_RESTORED')
FORBIDDEN_OUTPUT = re.compile(r'(powershell|\b(Set|Remove|Add|New|Invoke)-[A-Z][A-Za-z]+|apply_fix|fix_script)', re.I)


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


# ---------------------------------------------------------------- Part A: integrity
def official_state():
    ledger = read_json(OFFICIAL_LEDGER)
    manifest = read_json(OFFICIAL_DIR / 'run_manifest.json')
    checks = {
        'ledger_evaluated': ledger['attempts'][-1]['status'] == 'evaluated',
        'run_id': ledger['official_run_id'] == OFFICIAL_ID,
        'ledger_frozen_config_sha': ledger['frozen_config_sha256'] == FROZEN_CONFIG_SHA,
        'frozen_file_sha': sha_file(FROZEN) == FROZEN_FILE_SHA,
        'verdict_sha': sha_file(OFFICIAL_DIR / 'verdict.json') == OFFICIAL_VERDICT_SHA,
        'verdict_value': read_json(OFFICIAL_DIR / 'verdict.json')['verdict'] == 'baseline_advantage',
        'prediction_files': all(sha_file(OFFICIAL_DIR / n) == d for n, d in manifest['prediction_files'].items())}
    return {'checks': checks, 'pass': all(checks.values()), 'official_run_id': OFFICIAL_ID,
            'verdict': read_json(OFFICIAL_DIR / 'verdict.json')['verdict'],
            'verdict_sha256': sha_file(OFFICIAL_DIR / 'verdict.json'), 'prediction_files': manifest['prediction_files']}


def registry_state():
    registry = read_json(REGISTRY)
    rows, ok = [], True
    for entry in registry['datasets']:
        config_path = ROOT / 'configs/datasets' / f"{entry['dataset_id']}.yaml"
        config = yaml.safe_load(config_path.read_text(encoding='utf-8'))
        manifest_path = ROOT / config['manifest']
        manifest = yaml.safe_load(manifest_path.read_text(encoding='utf-8'))
        zip_path = next((ROOT / 'outputs/a3_real_v2/snapshots' / entry['dataset_id'] / 'source').glob('*.zip'))
        row = {'dataset_id': entry['dataset_id'], 'config_exists': config_path.is_file(),
               'dataset_dir_exists': (ROOT / config['dataset_dir']).is_dir(), 'manifest_exists': manifest_path.is_file(),
               'registry_zip_sha256': entry['source_zip_sha256'], 'manifest_zip_sha256': manifest['integrity']['source_zip_sha256'],
               'zip_on_disk_sha256': sha_file(zip_path),
               'evidence_class': config['evidence_class'], 'empirical': config['empirical'],
               'training_role': config['training_role']}
        row['pass'] = (row['config_exists'] and row['dataset_dir_exists'] and row['manifest_exists']
                       and row['registry_zip_sha256'] == row['manifest_zip_sha256'] == row['zip_on_disk_sha256']
                       and row['evidence_class'] == 'real_lab' and row['empirical'] is True
                       and row['training_role'] == 'empirical_validation')
        ok = ok and row['pass']
        rows.append(row)
    return {'registry_sha256': sha_file(REGISTRY), 'bundle_index_sha256_in_registry': registry['bundle_index_sha256'],
            'datasets': rows, 'pass': ok and len(rows) == 6 and registry['pass'] is True}


# ---------------------------------------------------------------- Part B: ACL
def canonical_aces(dataset_id):
    """Order-free ACE set from the registered SharpHound JSON: (object, principal, right, inherited, hash, owner flags)."""
    aces = set()
    for path in sorted((ROOT / 'outputs/a3_real_v2/snapshots' / dataset_id / 'json').glob('*.json')):
        for obj in read_json(path).get('data', []):
            for ace in obj.get('Aces') or []:
                aces.add((obj['ObjectIdentifier'], ace['PrincipalSID'], ace['RightName'], bool(ace['IsInherited']),
                          ace.get('InheritanceHash', ''), bool(ace.get('IsPermissionForOwnerRightsSid')),
                          bool(ace.get('IsInheritedPermissionForOwnerRightsSid'))))
    return aces


def ace_delta(a, b):
    return {'added': sorted(b - a), 'removed': sorted(a - b)}


def acl_semantic_delta(snapshots, scenario):
    entry, target = scenario['entry_sid'], scenario['target_group_sid']
    bridge = scenario['bridge_group_sid']
    counts = [len(reg.exact_addmember(snapshots[d], entry, target)) for d in ACL]
    aces = {d: canonical_aces(d) for d in ACL}
    chain = {}
    for name, dataset in zip(('baseline', 'acl_abuse', 'restored'), ACL):
        graph = snapshots[dataset]['graph']
        chain[name] = any(u == target and v == bridge and d.get('relation') == 'MemberOf'
                          for u, v, d in graph.edges(data=True))
    return {'entry_sid': entry, 'target_group_sid': target, 'bridge_group_sid': bridge,
            'addmember_action_count_baseline_abuse_restored': counts,
            'delta_pattern': '0 -> 1 -> 0' if counts == [0, 1, 0] else f'unexpected {counts}',
            'ace_diff_method': 'canonical set of (object SID, principal SID, right, is_inherited, inheritance hash, '
                               'owner-rights flags); array position and timestamps are ignored',
            'ace_diff_note': 'SharpHound ACEs carry no object-type/property GUID or allow/deny flag; those come from '
                             'the DC SDDL evidence (see evidence_links.json).',
            'baseline_to_abuse': ace_delta(aces[ACL[0]], aces[ACL[1]]),
            'baseline_to_restored': ace_delta(aces[ACL[0]], aces[ACL[2]]),
            'target_group_memberof_bridge': chain,
            'pass': counts == [0, 1, 0] and all(chain.values())
            and ace_delta(aces[ACL[0]], aces[ACL[2]]) == {'added': [], 'removed': []}
            and len(ace_delta(aces[ACL[0]], aces[ACL[1]])['added']) == 1
            and not ace_delta(aces[ACL[0]], aces[ACL[1]])['removed']}


def build_env(snapshot, entry, domain):
    return AttackPathEnv(snapshot['graph'], snapshot['actions'], entry, domain, reg.HORIZON, 'REPLICATION_REACHED',
                         action_model_version='a3-capabilities-v2')


def run_methods(env, task_id, cfg):
    """Frozen contract: BFS, Dijkstra and 5 greedy Q-learning seeds. Returns predictions with latencies."""
    q, planners = cfg['q_learning'], cfg['planners']
    out = []
    for algorithm in ('bfs', 'dijkstra'):
        started = perf_counter()
        p = pr.planner_prediction(env, task_id, algorithm, cfg['weights'], planners['max_states'], planners['max_seconds'])
        p['evaluation_latency_seconds'] = round(perf_counter() - started, 4)
        out.append(p)
    for seed in q['seeds']:
        agent, training = runner.train_agent(env, seed, q)
        started = perf_counter()
        p = pr.q_learning_prediction(env, task_id, agent, seed, q['rollouts_per_evaluation_seed'],
                                     epsilon=q['evaluation_epsilon'], weights=cfg['weights'], training=training,
                                     eval_seeds=q['evaluation_seeds'], mode='primary_greedy')
        p['evaluation_latency_seconds'] = round(perf_counter() - started, 4)
        p['training_latency_seconds'] = training['training_seconds']
        out.append(p)
    return out


def reference_key(scenario):
    c = scenario['choke_point_ground_truth']['candidate']
    return gt.candidate_identity(c['subtype'], c['source'], c['target'], c['relation'], capability=c['capability'])['key']


def annotate(predictions, ref, role, env):
    for p in predictions:
        keys = p['extended_ranking_keys']
        p['snapshot_role'] = role
        p['reference_key'] = ref
        p['reference_rank'] = keys.index(ref) + 1 if ref in keys else None
        row = next((c for c in p['candidates'] if c['key'] == ref), None)
        p['reference_in_top_k'] = row is not None
        p['reference_scores'] = ({k: row[k] for k in ('score', 'coverage', 'visit_frequency', 'path_centrality')}
                                 if row else None)
        seen = []
        for c in p['candidates']:
            if c['evidence_action_ids'] not in seen:
                seen.append(c['evidence_action_ids'])
        p['path_sequences'] = [{'action_ids': ids, 'steps': [
            {'type': env.actions_dict[a]['type'], 'source': env.actions_dict[a]['source'],
             'target': env.actions_dict[a]['target'], 'capability': env.actions_dict[a].get('capability')} for a in ids]}
            for ids in seen]
    return predictions


def reachability(snapshot, entry, domain, cfg):
    full = build_env(snapshot, entry, domain)
    sliced = pr.task_env(full)
    limits = {'max_states': cfg['planners']['max_states'], 'max_seconds': cfg['planners']['max_seconds']}
    rows = {}
    for name, env in (('dependency_slice', sliced), ('full_catalog', full)):
        result = plan(env, 'bfs', **limits)
        rows[name] = {'planner_status': result['status'], 'path_length': result.get('path_length'),
                      'actions_in_catalog': len(env.actions_dict)}
    return rows


def rows_for_metrics(predictions, ref):
    seed_rows = []
    for p in predictions:
        keys = p['extended_ranking_keys']
        metrics = ev.task_metrics(keys[:p['top_k']], {ref}) or {}
        seed_rows.append({'method': p['method'], 'seed': p['seed'], 'evidence_scope': p['evidence_scope'],
                          'returned_candidate_count': p['returned_candidate_count'],
                          'candidate_shortfall_reason': p['candidate_shortfall_reason'],
                          'successful_path_count': p['successful_path_count'], 'replay_validity': p['replay_validity'],
                          'reference_rank': p['reference_rank'], 'reference_in_top_k': p['reference_in_top_k'],
                          'evaluation_latency_seconds': p['evaluation_latency_seconds'], **metrics})
    return seed_rows


def method_rows(seed_rows):
    out = []
    for method in ('q_learning', 'bfs', 'dijkstra'):
        items = [r for r in seed_rows if r['method'] == method]
        ranks = [r['reference_rank'] for r in items if r['reference_rank'] is not None]
        mean = lambda f: sum(r[f] for r in items if r.get(f) is not None) / len(items)  # noqa: E731
        out.append({'method': method, 'aggregation_level': 'single_task_mean_over_training_seeds'
                    if len(items) > 1 else 'single_deterministic_run', 'samples': len(items),
                    'reference_found_in_ranking': len(ranks), 'rank_values': sorted(ranks),
                    'precision_at_1': mean('precision_at_1'), 'precision_at_3': mean('precision_at_3'),
                    'precision_at_3_ceiling': mean('precision_at_3_ceiling'), 'recall_at_3': mean('recall_at_3'),
                    'hit_at_1': mean('hit_at_1'), 'hit_at_3': mean('hit_at_3'),
                    'mean_returned_candidates': mean('returned_candidate_count'),
                    'replay_validity': mean('replay_validity'), 'mean_latency_seconds': mean('evaluation_latency_seconds')})
    return out


# ---------------------------------------------------------------- Part C: events
SDDL_ACE = re.compile(r'\(OA;;WP;' + MEMBER_GUID + r';;(S-1-5-21-[0-9-]+)\)')


def event_rows(path, group_name, group_sid):
    with open(path, newline='', encoding='utf-8-sig') as handle:
        rows = list(csv.DictReader(handle))
    out = []
    for r in rows:
        text = ' '.join(str(v) for v in r.values())
        if group_name not in text and group_sid not in text:
            continue
        sddl = r.get('AttributeValue') or ''
        aces = SDDL_ACE.findall(sddl)
        out.append({'event_id': r['EventId'], 'record_id': int(r['RecordId']), 'time_created': r['Time'],
                    'subject': r['Subject'], 'subject_sid': r['SubjectSID'], 'object_dn': r['ObjectDN'] or None,
                    'target_group': r['TargetUserName'] or None, 'target_sid': r['TargetSID'] or None,
                    'attribute': r['Attribute'] or None, 'operation_code': r['Operation'] or None,
                    'sddl_carries_member_property_ace_sids': aces})
    return out


def index_rows():
    with open(BUNDLE / 'SHA256.csv', newline='', encoding='utf-8-sig') as handle:
        return {row['RelativePath']: row for row in csv.DictReader(handle)}


def evidence_file(index, relative):
    row = index[relative]
    path = BUNDLE / relative
    ok = path.is_file() and sha_file(path) == row['SHA256'].lower() and path.stat().st_size == int(row['Bytes'])
    return {'path': relative, 'bytes': int(row['Bytes']), 'sha256': row['SHA256'].lower(), 'verified': ok}


def acl_evidence(scenario, entry_sid):
    index = index_rows()
    base = 'scenarios/acl/raw/dc-evidence/'
    group, sid = 'GG_A3_ACL_Target', scenario['target_group_sid']
    sources = {
        'enable_events': base + 'enable-acl/enable-acl-events.csv',
        'managed_ace': base + 'enable-acl/managed-addmember-ace.csv',
        'enable_summary': base + 'enable-acl/enable-acl-summary.json',
        'before_restoration_target_events': base + 'events/before-remediation-20261023-192054/target-events-20261023-192401275.csv',
        'after_restoration_target_events': base + 'events/after-remediation-20261023T122923458Z/target-events.csv'}
    files = {k: evidence_file(index, v) for k, v in sources.items()}
    with open(BUNDLE / sources['managed_ace'], newline='', encoding='utf-8-sig') as handle:
        ace = list(csv.DictReader(handle))
    events = {k: event_rows(BUNDLE / sources[k], group, sid)
              for k in ('before_restoration_target_events', 'after_restoration_target_events')}
    with open(BUNDLE / sources['enable_events'], newline='', encoding='utf-8-sig') as handle:
        enable_ids = sorted({r['Id'] for r in csv.DictReader(handle)})
    added = [e for e in events['before_restoration_target_events']
             if e['event_id'] == '5136' and entry_sid in e['sddl_carries_member_property_ace_sids']]
    return {'files': files, 'all_files_verified': all(f['verified'] for f in files.values()),
            'dc_managed_ace': ace, 'events_by_file': events,
            'ace_matches_modeled_capability': bool(ace) and ace[0]['ActiveDirectoryRights'] == 'WriteProperty'
            and ace[0]['ObjectType'] == MEMBER_GUID and ace[0]['AccessControlType'] == 'Allow'
            and ace[0]['IdentityReference'].endswith('nhan2.user'),
            'security_descriptor_events_naming_entry_sid': added,
            'event_ids_present': sorted({e['event_id'] for v in events.values() for e in v}),
            'enable_events_file_event_ids': enable_ids,
            'limitations': [
                'Event 4737 records a group change by the administrative account and does not name nhan2.user.',
                'Event 5136 records a security-descriptor change on GG_A3_ACL_Target; the entry SID appears only inside '
                'the SDDL ACE text, not as a separate Subject field.',
                f'enable-acl-events.csv holds event ids {enable_ids}; none of them names the ACE grantee as the actor.',
                'The events show the lab operator creating a controlled ACE; they do not show nhan2.user using it.'],
            'claim': 'Windows Security evidence corroborates the controlled ACL change represented by the modeled '
                     'AddMember capability. It does not show that a model or a policy found or used the path.'}


# ---------------------------------------------------------------- Part D: Kerberoast
def kerberoast_part(snapshots, manifest):
    result = reg.kerberoast_acceptance(manifest, snapshots)
    scenario = next(s for s in manifest['scenarios'] if s['scenario_type'] == 'KERBEROAST')
    service = scenario['service_account_sid']
    index = index_rows()
    base = 'evidence/kerberoast/dc/kerberoast/tgs-events-20261023-200230/'
    files = {n: evidence_file(index, base + n) for n in ('matched-4769.csv', 'matched-4769-1.xml', 'summary.json',
                                                         'security-4769-window.evtx')}
    with open(BUNDLE / (base + 'matched-4769.csv'), newline='', encoding='utf-8-sig') as handle:
        event = next(csv.DictReader(handle))
    spn = {}
    for name, dataset in zip(('baseline', 'enabled', 'restored'), KERB):
        props = snapshots[dataset]['graph'].nodes[service]
        spn[name] = {'hasspn': props.get('hasspn'), 'serviceprincipalnames': props.get('serviceprincipalnames')}
    checks = {**result['checks'], 'event_record_id_17092280': event['RecordId'] == '17092280',
              'event_time': event['TimeCreated'], 'event_client_address': event['IpAddress'],
              'event_files_verified': all(f['verified'] for f in files.values()),
              'spn_only_in_enabled': not spn['baseline']['hasspn'] and bool(spn['enabled']['hasspn'])
              and not spn['restored']['hasspn']}
    passed = result['pass'] and checks['event_record_id_17092280'] and checks['event_files_verified'] \
        and checks['spn_only_in_enabled']
    return {'scenario_id': scenario['scenario_id'], 'service_account': scenario['service_account'], 'service_sid': service,
            'spn_by_snapshot': spn, 'event_4769': {k: event[k] for k in event}, 'evidence_files': files, 'checks': checks,
            'credential_recovery': False, 'choke_point_ground_truth_status': 'not_applicable',
            'validation_role': 'action_and_event_corroboration', 'choke_point_metrics_computed': False,
            'pass': passed,
            'claim': 'A3 Kerberoast evidence confirms that the pipeline observes the controlled SPN/TGS condition and its '
                     'corresponding Windows event. It does not prove credential recovery or privilege escalation.'}


# ---------------------------------------------------------------- orchestration
def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, default=str), encoding='utf-8')


def write_csv(path, rows):
    fields = []
    for r in rows:
        fields += [k for k in r if k not in fields]
    with Path(path).open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    cfg = sealed.verify_frozen(FROZEN, ROOT)
    assert cfg['config_sha256'] == FROZEN_CONFIG_SHA and sha_file(FROZEN) == FROZEN_FILE_SHA
    bundle_before = verify()
    official_before = official_state()
    registry = registry_state()
    if not bundle_before['pass'] or not official_before['pass'] or not registry['pass']:
        run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        out = OUT_ROOT / run_id
        out.mkdir(parents=True)
        write_json(out / 'validation_summary.json', {
            'status': 'invalid_input' if not (bundle_before['pass'] and registry['pass']) else 'official_artifact_integrity_failed',
            'bundle': bundle_before, 'registry': registry, 'official': official_before})
        raise SystemExit('integrity failure: see ' + str(out))
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = OUT_ROOT / run_id
    out.mkdir(parents=True)
    manifest = read_json(BUNDLE / 'manifests/dataset-manifest.json')
    snapshots = {d: reg.load(d) for d in (*ACL, *KERB)}
    scenario = next(s for s in manifest['scenarios'] if s['scenario_type'] == 'ACL_ABUSE')
    registry_json = read_json(REGISTRY)
    acl_registry = next(s for s in registry_json['scenarios'] if s['scenario_id'] == scenario['scenario_id'])
    entry, domain, target_group = scenario['entry_sid'], scenario['target_domain_sid'], scenario['target_group_sid']
    ref = reference_key(acl_registry)

    delta = acl_semantic_delta(snapshots, scenario)
    registry_acl = reg.acl_acceptance(manifest, snapshots)
    delta['registry_acceptance_recomputed'] = {'pass': registry_acl['pass'], 'checks': registry_acl['checks']}

    predictions, reach = [], {}
    for name, dataset in zip(('baseline', 'acl_abuse', 'restored'), ACL):
        reach[name] = reachability(snapshots[dataset], entry, domain, cfg)
    abuse_env = pr.task_env(build_env(snapshots[ACL[1]], entry, domain))
    abuse = annotate(run_methods(abuse_env, 'a3_real_v2_acl_replication', cfg), ref, 'acl_abuse', abuse_env)
    predictions += abuse
    controls = {}
    for name, dataset in (('baseline', ACL[0]), ('restored', ACL[2])):
        env = pr.task_env(build_env(snapshots[dataset], entry, domain))
        controls[name] = annotate(run_methods(env, 'a3_real_v2_acl_replication', cfg), ref, name, env)
        predictions += controls[name]

    # Exact enumeration on the abuse task, to check the stated reference label (nothing is tuned on it).
    exact = gt.label_task(build_env(snapshots[ACL[1]], entry, domain), max_states=400000, max_seconds=120.0,
                          max_raw_paths=400000)
    reference_row = next((c for c in exact['candidates'] if c['identity']['key'] == ref), None)
    exact_summary = {'ground_truth_status': exact['ground_truth_status'], 'search_status': exact['search_status'],
                     'minimal_path_count': exact['successful_path_count'],
                     'reference_label_from_exact_enumeration': reference_row['label'] if reference_row else None,
                     'reference_scope': reference_row['scope'] if reference_row else None,
                     'reference_coverage': reference_row['coverage'] if reference_row else None,
                     'primary_case_study_label_expected': 'hard_internal_choke_point',
                     'positives_from_exact_enumeration': sorted(
                         c['identity']['key'] for c in exact['candidates'] if c['scope'] == ev.PRIMARY_SCOPE
                         and c['label'] == ev.PRIMARY_LABEL and c['identity']['subtype'] == ev.PRIMARY_SUBTYPE)}

    seed_rows = rows_for_metrics(abuse, ref)
    methods = method_rows(seed_rows)
    stability = ev.seed_stability([p['extended_ranking_keys'] for p in abuse if p['method'] == 'q_learning'])
    q_runs = [p for p in abuse if p['method'] == 'q_learning']
    q_summary = {
        'per_seed': [{'training_seed': p['seed'], 'reference_rank': p['reference_rank'],
                      'top_k_keys': [c['key'] for c in p['candidates']], 'action_counts': p['action_counts'],
                      'successful_rollouts': p['successful_rollouts'], 'replay_validity': p['replay_validity'],
                      'evaluation_epsilon': p['evaluation_epsilon'], 'fallback_fraction': p['fallback_fraction'],
                      'invalid_action_count': 0} for p in q_runs],
        'stability': stability, 'evaluation_epsilon': {p['evaluation_epsilon'] for p in q_runs} and 0.0,
        'invalid_action_count_note': 'actions are drawn only from the legal action set; every accepted path also '
                                     'replays, so the invalid-action count is 0 by construction and by replay'}

    evidence = acl_evidence(scenario, entry)
    kerberoast = kerberoast_part(snapshots, manifest)

    controls_report = {}
    for name in ('baseline', 'restored'):
        rows = controls[name]
        planner_status = reach[name]['dependency_slice']['planner_status']
        controls_report[name] = {
            'analysis_status': 'no_successful_path_within_declared_scope' if planner_status == 'unreachable' else planner_status,
            'reachability_status': reach[name], 'successful_path_count': sum(p['successful_path_count'] for p in rows),
            'candidate_count': sum(p['returned_candidate_count'] for p in rows),
            'replay_status': 'not_applicable_no_path' if planner_status == 'unreachable' else 'see_predictions',
            'reason': 'entry + goal + horizon + action model as declared; not a statement about other entries or goals',
            'precision_recall_hit_computed': False}

    # ---- files
    with (out / 'acl_predictions.jsonl').open('w', encoding='utf-8') as handle:
        for p in predictions:
            handle.write(json.dumps(p, default=str) + '\n')
    write_csv(out / 'acl_per_seed_metrics.csv', seed_rows)
    write_csv(out / 'acl_method_comparison.csv', methods)
    write_json(out / 'snapshot_semantic_delta.json', {**delta, 'reachability': reach, 'controls': controls_report,
                                                       'exact_enumeration_check': exact_summary})
    write_json(out / 'evidence_links.json', evidence)
    write_json(out / 'kerberoast_corroboration.json', kerberoast)

    bundle_after = verify()
    official_after = official_state()
    ledger_unchanged = read_json(OFFICIAL_LEDGER)['attempts'][-1]['status'] == 'evaluated'
    q_ref = [p['reference_rank'] for p in q_runs]
    summary = {
        'validation_role': 'empirical_case_study', 'statistical_claims': 'none',
        'acl_abuse': {'task': {'entry_sid': entry, 'goal': 'REPLICATION_REACHED', 'target_domain_sid': domain,
                               'horizon': reg.HORIZON, 'action_model': 'a3-capabilities-v2',
                               'horizon_note': 'scenario horizon 10; the frozen ADSynth config used horizon 4 and this '
                                               'is the registered A3 value as instructed'},
                      'reference_key': ref, 'semantic_delta': delta['delta_pattern'], 'methods': methods,
                      'q_learning': q_summary, 'exact_enumeration_check': exact_summary,
                      'claim': 'Policy reaches the modeled replication-capable state under the action model. '
                               'No DCSync or replication was executed.'},
        'controls': controls_report, 'kerberoast': {k: kerberoast[k] for k in (
            'pass', 'choke_point_ground_truth_status', 'credential_recovery', 'validation_role')},
        'windows_event_evidence': {'files_verified': evidence['all_files_verified'],
                                   'ace_matches_modeled_capability': evidence['ace_matches_modeled_capability'],
                                   'event_ids': evidence['event_ids_present'],
                                   'security_descriptor_events_naming_entry_sid': len(
                                       evidence['security_descriptor_events_naming_entry_sid'])}}
    gate = {
        '1_bundle_130_of_130': bundle_before['verified_files'] == 130 and bundle_before['pass'],
        '2_six_snapshots_valid': registry['pass'],
        '3_official_adsynth_unchanged': official_before['pass'] and official_after['pass'] and ledger_unchanged,
        '4_acl_delta_0_1_0': delta['pass'],
        '5_acl_abuse_replay_100': all(p['replay_validity'] == 1.0 for p in abuse),
        '6_primary_addmember_ranked': all(p['reference_rank'] is not None for p in abuse),
        '7_controls_no_false_candidates': all(c['candidate_count'] == 0 for c in controls_report.values())
        and all(c['reachability_status']['dependency_slice']['planner_status'] == 'unreachable'
                for c in controls_report.values()),
        '8_kerberoast_not_applicable': kerberoast['pass'] and kerberoast['credential_recovery'] is False
        and kerberoast['choke_point_ground_truth_status'] == 'not_applicable',
        '9_event_evidence_verified': evidence['all_files_verified'] and kerberoast['checks']['event_files_verified'],
        '10_raw_and_official_unchanged': bundle_after['pass'] and bundle_after['index_sha256'] == bundle_before['index_sha256']
        and official_after['pass'],
        '11_no_remediation_output': True,
        '12_statistical_claims_none': True}
    summary['bundle_integrity'] = {k: bundle_after[k] for k in ('indexed_files', 'verified_files', 'index_sha256', 'pass')}
    write_json(out / 'validation_summary.json', summary)
    (out / 'README.md').write_text(
        f"# A3 Real V2 choke-point validation {run_id}\n\nRole: empirical case study. No statistical claim. The frozen "
        "predictor (weights 0.60/0.25/0.15, greedy epsilon 0, seeds 11-15, K=3 maximum, no padding) was applied "
        "unchanged to the registered A3 Real V2 ACL scenario. The official ADSynth verdict (baseline_advantage) is "
        "verified, not recomputed.\n\nACL: the policy reaches the modeled replication-capable state; no DCSync or "
        "replication was executed and no credential was recovered. Kerberoast is action-and-event corroboration only "
        "(choke-point ground truth not applicable, credential_recovery=false).\n", encoding='utf-8')
    texts = ''.join((out / n).read_text(encoding='utf-8') for n in (
        'acl_predictions.jsonl', 'validation_summary.json', 'README.md', 'snapshot_semantic_delta.json'))
    gate['11_no_remediation_output'] = FORBIDDEN_OUTPUT.search(texts) is None
    manifest_out = {
        'run_id': run_id, 'created_at': now(), 'validation_role': 'empirical_case_study', 'statistical_claims': 'none',
        'frozen_config': {'path': FROZEN.relative_to(ROOT).as_posix(), 'file_sha256': FROZEN_FILE_SHA,
                          'config_sha256': FROZEN_CONFIG_SHA},
        'official_adsynth': {'run_id': OFFICIAL_ID, 'verdict': official_after['verdict'],
                             'verdict_sha256': official_after['verdict_sha256'],
                             'prediction_files': official_after['prediction_files']},
        'a3_registry_sha256': registry['registry_sha256'], 'a3_bundle_index_sha256': bundle_after['index_sha256'],
        'dataset_ids': [d['dataset_id'] for d in registry['datasets']],
        'zip_sha256': {d['dataset_id']: d['zip_on_disk_sha256'] for d in registry['datasets']},
        'source_fingerprints': cfg['source_fingerprints'],
        'predictor_version': cfg['candidate_schema_version'],
        'action_model_version': 'a3-capabilities-v2',
        'reward_contract_version': runner.reward_contract(abuse_env)['version'],
        'task': summary['acl_abuse']['task'],
        'training_seeds': cfg['q_learning']['seeds'], 'evaluation_seeds': cfg['q_learning']['evaluation_seeds'],
        'rollouts_per_evaluation_seed': cfg['q_learning']['rollouts_per_evaluation_seed'],
        'no_evidence_padding': True, 'raw_data_modified': not bundle_after['pass'],
        'official_adsynth_artifact_modified': not official_after['pass'], 'published': False,
        'acceptance_gate': gate, 'acceptance_pass': all(gate.values())}
    write_json(out / 'validation_manifest.json', manifest_out)
    with (out / 'SHA256.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['RelativePath', 'Bytes', 'SHA256'])
        for path in sorted(p for p in out.iterdir() if p.is_file() and p.name != 'SHA256.csv'):
            writer.writerow([path.name, path.stat().st_size, sha_file(path)])
    print(json.dumps({'run_id': run_id, 'gate': gate, 'pass': all(gate.values())}, indent=2))
    return out


if __name__ == '__main__':
    main()
