import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from rladpath.data.snapshot_importer import verify_snapshot  # noqa: E402
import build_a3_real_v2_registry as builder  # noqa: E402
import verify_a3_v2_bundle as bundle  # noqa: E402
from register_a3_real_v2 import SNAPSHOTS  # noqa: E402

pytestmark = pytest.mark.skipif(not bundle.BUNDLE.is_dir(), reason='A3 Real V2 incoming bundle not present')


@pytest.fixture(scope='module')
def registry():
    return json.loads((ROOT / 'outputs/a3_real_v2/evidence_registry.json').read_text(encoding='utf-8'))


def test_bundle_is_fully_indexed_and_unmodified():
    report = bundle.verify()
    assert report['pass'], report
    # 130 indexed entries = 116 regular files + 14 nested SHA256.csv indexes.
    assert (report['indexed_files'], report['verified_files']) == (130, 130)
    assert report['indexed_non_sha256_csv'] == 116 and report['indexed_nested_sha256_csv'] == 14
    assert not (report['missing_files'] or report['hash_mismatches'] or report['unindexed_files'])


@pytest.mark.parametrize('dataset_id', [row[0] for row in SNAPSHOTS])
def test_each_snapshot_is_an_independent_verified_real_lab_dataset(dataset_id):
    config = yaml.safe_load((ROOT / f'configs/datasets/{dataset_id}.yaml').read_text(encoding='utf-8'))
    manifest = verify_snapshot(ROOT / Path(config['manifest']).parent)
    assert manifest['dataset_id'] == dataset_id and manifest['stage'] == 'A3'
    assert manifest['source_type'] == 'sharphound_zip'
    assert 'provenance' not in manifest  # never labelled synthetic_adsynth
    assert (config['evidence_class'], config['empirical']) == ('real_lab', True)
    assert manifest['ground_truth_review'] == 'pending_review'  # import does not certify review


def test_registry_links_six_datasets_to_scenarios_and_evidence(registry):
    assert registry['pass'] is True
    assert len(registry['datasets']) == 6
    assert len({d['source_zip_sha256'] for d in registry['datasets']}) == 6
    assert registry['bundle_integrity']['verified_files'] == 130
    acl, kerberoast = registry['scenarios']
    assert len(acl['datasets']) == len(kerberoast['datasets']) == 3
    assert acl['dc_event_evidence'] and kerberoast['dc_event_evidence'] and kerberoast['endpoint_evidence']
    assert all(len(e['sha256']) == 64 for e in acl['dc_event_evidence'])


def test_acl_acceptance(registry):
    acl = registry['scenarios'][0]['acceptance']
    assert acl['checks']['addmember_count_baseline_abuse_restored'] == [0, 1, 0]
    assert acl['checks']['abuse_path_matches_expected'] and acl['checks']['independent_replay_pass']
    assert acl['pass'] and 'No replication or DCSync operation was executed' in acl['claim']


def test_kerberoast_acceptance_and_no_choke_point_label(registry):
    scenario = registry['scenarios'][1]
    assert scenario['acceptance']['pass']
    checks = scenario['acceptance']['checks']
    assert (checks['baseline_kerberoast_actions'], checks['restored_kerberoast_actions']) == (0, 0)
    assert checks['event_record_id_matches_manifest'] and checks['credential_recovery'] is False
    assert scenario['choke_point_ground_truth'] == {
        'status': 'not_applicable', 'validation_role': 'action_and_event_corroboration'}


def test_rebuilt_registry_matches_stored_registry(registry):
    rebuilt, _ = builder.compute_registry()
    assert json.loads(json.dumps(rebuilt, sort_keys=True, default=str)) == registry


def test_rebuilding_the_registry_never_rewrites_the_official_artifact():
    """The stored registry is Review 2 evidence: running the comparison must leave its bytes untouched."""
    import hashlib
    official = ROOT / 'outputs/a3_real_v2/evidence_registry.json'
    report = ROOT / 'outputs/a3_real_v2/integrity_report.json'
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in (official, report) if path.is_file()}
    assert before, 'the official A3 registry must exist for this guarantee to mean anything'

    builder.compute_registry()

    after = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in before}
    assert after == before, 'computing the registry rewrote an official artifact'
