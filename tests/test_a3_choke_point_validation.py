import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

from rladpath.evaluation import choke_point_predictor as pr  # noqa: E402
from rladpath.planning import plan, replay  # noqa: E402
from scripts import run_a3_choke_point_validation as val  # noqa: E402
from scripts.verify_a3_v2_bundle import verify  # noqa: E402

RUNS = sorted(p for p in (ROOT / 'outputs/a3_real_v2/choke_point_validation').glob('*/validation_manifest.json'))
needs_run = pytest.mark.skipif(not RUNS, reason='A3 choke-point validation has not been run')


def load(name):
    return json.loads((RUNS[-1].parent / name).read_text(encoding='utf-8'))


@pytest.fixture(scope='module')
def snapshots():
    from scripts import build_a3_real_v2_registry as reg
    return {d: reg.load(d) for d in (*val.ACL, *val.KERB)}


def test_bundle_integrity_is_130_of_130_and_matches_the_registry():
    report = verify()
    registry = json.loads(val.REGISTRY.read_text(encoding='utf-8-sig'))
    assert report['pass'] and report['verified_files'] == 130 == report['indexed_files']
    assert report['index_sha256'] == registry['bundle_index_sha256']


def test_registry_has_six_valid_real_lab_validation_datasets():
    state = val.registry_state()
    assert state['pass'] and len(state['datasets']) == 6
    assert all(d['evidence_class'] == 'real_lab' and d['empirical'] is True
               and d['training_role'] == 'empirical_validation' for d in state['datasets'])


def test_official_adsynth_artifacts_and_ledger_are_unchanged():
    # Historical regression. The 2026-10 reset removed outputs/choke_point_predictor_test; that artifact is not
    # recreated. Present -> it must still be byte-verified; absent -> the check must fail closed, never pass.
    if val.OFFICIAL_LEDGER.is_file():
        state = val.official_state()
        assert state['pass'], state['checks']
        assert state['verdict'] == 'baseline_advantage' and state['official_run_id'] == '20261024T021427Z'
    else:
        with pytest.raises(FileNotFoundError):
            val.official_state()


def test_tampered_or_missing_evidence_is_rejected(tmp_path):
    bundle = tmp_path / 'bundle'
    bundle.mkdir()
    (bundle / 'a.txt').write_text('evidence', encoding='utf-8')
    good = hashlib.sha256(b'evidence').hexdigest()
    with open(bundle / 'SHA256.csv', 'w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['RelativePath', 'Bytes', 'SHA256'])
        writer.writerow(['a.txt', 8, good])
    assert verify(bundle)['pass']
    (bundle / 'a.txt').write_text('evidenc!', encoding='utf-8')
    assert not verify(bundle)['pass'] and verify(bundle)['hash_mismatches'] == ['a.txt']
    (bundle / 'a.txt').unlink()
    assert verify(bundle)['missing_files'] == ['a.txt']
    index = {'a.txt': {'SHA256': good, 'Bytes': '8'}}
    assert val.evidence_file(index, 'a.txt')['verified'] is False  # not under the real bundle -> not verified


def test_acl_delta_is_zero_one_zero_with_canonical_ace_difference(snapshots):
    manifest = json.loads((val.BUNDLE / 'manifests/dataset-manifest.json').read_text(encoding='utf-8-sig'))
    scenario = next(s for s in manifest['scenarios'] if s['scenario_type'] == 'ACL_ABUSE')
    delta = val.acl_semantic_delta(snapshots, scenario)
    assert delta['addmember_action_count_baseline_abuse_restored'] == [0, 1, 0] and delta['pass']
    added = delta['baseline_to_abuse']['added']
    assert len(added) == 1 and added[0][1] == scenario['entry_sid'] and added[0][2] == 'AddMember'
    assert added[0][0] == scenario['target_group_sid'] and not delta['baseline_to_abuse']['removed']
    assert delta['baseline_to_restored'] == {'added': [], 'removed': []}
    assert all(delta['target_group_memberof_bridge'].values())


def test_canonical_ace_set_ignores_array_order(tmp_path):
    a = {('o', 'p', 'AddMember', False, '', False, False), ('o', 'q', 'Owns', False, '', False, False)}
    assert val.ace_delta(a, set(reversed(sorted(a)))) == {'added': [], 'removed': []}


def test_reference_candidate_is_the_canonical_addmember_permission_dependency():
    registry = json.loads(val.REGISTRY.read_text(encoding='utf-8-sig'))
    scenario = next(s for s in registry['scenarios'] if s['scenario_id'] == 'A3_REAL_V2_ACL_REPLICATION')
    key = val.reference_key(scenario)
    parts = key.split('|')
    assert parts[:2] == ['transition_dependency', 'permission_dependency'] and parts[4:6] == ['ACLCapability', 'AddMember']
    assert scenario['choke_point_ground_truth']['scope'] == 'internal_dependency'


def test_controls_create_no_candidate_and_inconclusive_is_not_unreachable(snapshots):
    manifest = json.loads((val.BUNDLE / 'manifests/dataset-manifest.json').read_text(encoding='utf-8-sig'))
    scenario = next(s for s in manifest['scenarios'] if s['scenario_type'] == 'ACL_ABUSE')
    entry, domain = scenario['entry_sid'], scenario['target_domain_sid']
    for dataset in (val.ACL[0], val.ACL[2]):
        env = pr.task_env(val.build_env(snapshots[dataset], entry, domain))
        prediction = pr.planner_prediction(env, 't', 'dijkstra')
        assert prediction['outcome'] == 'unreachable' and prediction['candidates'] == []
    abuse = pr.task_env(val.build_env(snapshots[val.ACL[1]], entry, domain))
    limited = pr.planner_prediction(abuse, 't', 'dijkstra', max_states=1)
    assert limited['outcome'] == 'inconclusive' and limited['candidate_shortfall_reason'] == 'planner_inconclusive'


def test_acl_abuse_path_replays_and_contains_the_expected_actions(snapshots):
    manifest = json.loads((val.BUNDLE / 'manifests/dataset-manifest.json').read_text(encoding='utf-8-sig'))
    scenario = next(s for s in manifest['scenarios'] if s['scenario_type'] == 'ACL_ABUSE')
    env = pr.task_env(val.build_env(snapshots[val.ACL[1]], scenario['entry_sid'], scenario['target_domain_sid']))
    result = plan(env, 'dijkstra')
    assert result['status'] == 'found' and replay(env, result['path'])['success']
    assert [env.actions_dict[a]['type'] for a in result['path']] == ['ADD_MEMBER', 'DIRECTORY_REPLICATION_ACCESS']


@needs_run
def test_run_artifacts_pass_the_acceptance_gate_without_statistical_claims():
    manifest = load('validation_manifest.json')
    assert manifest['acceptance_pass'] is True and all(manifest['acceptance_gate'].values())
    assert manifest['statistical_claims'] == 'none' and manifest['validation_role'] == 'empirical_case_study'
    assert manifest['no_evidence_padding'] is True and manifest['raw_data_modified'] is False
    assert manifest['official_adsynth_artifact_modified'] is False and manifest['published'] is False
    assert manifest['frozen_config']['file_sha256'] == val.FROZEN_FILE_SHA and len(manifest['dataset_ids']) == 6


@needs_run
def test_acl_predictions_are_greedy_replay_valid_and_unpadded():
    rows = [json.loads(line) for line in (RUNS[-1].parent / 'acl_predictions.jsonl').read_text(encoding='utf-8').splitlines()]
    abuse = [r for r in rows if r['snapshot_role'] == 'acl_abuse']
    assert {r['method'] for r in abuse} == {'q_learning', 'dijkstra'}
    assert all(r['replay_validity'] == 1.0 and r['reference_rank'] is not None for r in abuse)
    assert all(r['returned_candidate_count'] <= 3 and r['no_evidence_padding'] is True for r in abuse)
    q = [r for r in abuse if r['method'] == 'q_learning']
    assert len(q) == 5 and all(r['evaluation_epsilon'] == 0.0 and r['action_counts']['exploration'] == 0 for r in q)
    controls = [r for r in rows if r['snapshot_role'] != 'acl_abuse']
    assert controls and all(r['candidates'] == [] and r['successful_path_count'] == 0 for r in controls)


@needs_run
def test_kerberoast_is_corroboration_only_without_choke_point_metrics():
    k = load('kerberoast_corroboration.json')
    assert k['pass'] and k['credential_recovery'] is False and k['choke_point_metrics_computed'] is False
    assert k['choke_point_ground_truth_status'] == 'not_applicable'
    assert k['validation_role'] == 'action_and_event_corroboration'
    assert k['event_4769']['RecordId'] == '17092280' and k['event_4769']['Status'] == '0x0'
    assert k['event_4769']['ServiceName'] == 'svc_sql'
    summary = load('validation_summary.json')
    assert 'precision_at_1' not in json.dumps(summary['kerberoast'])


@needs_run
def test_event_evidence_is_hash_verified_and_limits_are_stated():
    e = load('evidence_links.json')
    assert e['all_files_verified'] and e['ace_matches_modeled_capability']
    assert {'4737', '5136'} <= set(e['event_ids_present']) and e['limitations']
    assert any('does not name nhan2.user' in line for line in e['limitations'])


@needs_run
def test_no_remediation_output_in_artifacts():
    for path in RUNS[-1].parent.iterdir():
        if path.suffix in ('.json', '.jsonl', '.md', '.csv'):
            assert val.FORBIDDEN_OUTPUT.search(path.read_text(encoding='utf-8')) is None, path.name


@needs_run
def test_artifact_sha256_index_is_complete_and_correct():
    folder = RUNS[-1].parent
    with open(folder / 'SHA256.csv', newline='', encoding='utf-8') as handle:
        rows = {r['RelativePath']: r for r in csv.DictReader(handle)}
    files = {p.name for p in folder.iterdir() if p.is_file() and p.name != 'SHA256.csv'}
    assert set(rows) == files
    for name, row in rows.items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == row['SHA256'], name
