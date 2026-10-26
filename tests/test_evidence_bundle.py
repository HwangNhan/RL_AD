"""Tests for evidence bundle importing, cryptographic integrity verification, and dual-layer rollback."""
import json
import pytest
from pathlib import Path
from rladpath.paths import data_root
from rladpath.data.evidence_importer import load_evidence_bundle, evaluate_dual_layer_rollback


def test_production_importer_rejects_synthetic_fixture():
    root = Path(data_root())
    fixture_path = root / 'tests' / 'generated_evidence_fixtures' / 'A3_20261018_01'
    # Default is allow_synthetic=False: must reject
    with pytest.raises(ValueError, match="Production evidence importer rejected bundle"):
        load_evidence_bundle(fixture_path, allow_synthetic=False)


def test_test_mode_accepts_fixture():
    root = Path(data_root())
    fixture_path = root / 'tests' / 'generated_evidence_fixtures' / 'A3_20261018_01'
    manifest = load_evidence_bundle(fixture_path, allow_synthetic=True)

    assert manifest['configuration_id'] == 'A3_20261018_01'
    assert manifest['evidence_class'] == 'synthetic_fixture'
    assert manifest['empirical'] is False
    assert len(manifest['files']) == 9
    assert all('verified_sha256' in f for f in manifest['files'])

    # Verify linked snapshots match A3
    linked = manifest['linked_snapshots']
    assert linked['baseline']['source_zip_sha256'] == '38f70fbd5ed4ca3e1a1cf738ca5318f26340a4dfeab925e0ee5167f847057b7d'
    assert linked['acl_abuse']['source_zip_sha256'] == '835df651ac2b71bf290d52c3040ae439f92e3ef8f6544992069fffe4bd5ab0e5'
    assert linked['kerberoast']['source_zip_sha256'] == '27b8bf1928f4b7780a69de461bee84c818396befc88ca040e84f69efc3cf2c11'
    assert linked['restored']['source_zip_sha256'] == 'ebdc3f8dd6a958f3a8d83b6501f33986a6ceef394ea0f7ab4f189ab6a2da2902'


def test_tampered_evidence_file_rejected(tmp_path):
    bundle = tmp_path / 'fake_bundle'
    bundle.mkdir()
    fake_file = bundle / 'evidence.txt'
    fake_file.write_text('content1', encoding='utf-8')
    manifest = {
        'configuration_id': 'TEST',
        'empirical': True,
        'independently_verified': True,
        'files': [{'relative_path': 'evidence.txt', 'sha256': 'wrong_hash'}]
    }
    (bundle / 'evidence-manifest.json').write_text(json.dumps(manifest), encoding='utf-8')

    with pytest.raises(ValueError, match="Evidence file integrity failure"):
        load_evidence_bundle(bundle, allow_synthetic=True)


def test_synthetic_fixture_cannot_elevate_rollback():
    semantic_checks = [
        {'role': 'restored', 'expected_action_present': False, 'direct_membership_present': False}
    ]
    # Even if collection consistency were reported as equivalent:
    consistency_equivalent = {'status': 'equivalent'}
    synthetic_bundle = {
        'configuration_id': 'A3_20261018_01',
        'bundle_path': '/path',
        'evidence_class': 'synthetic_fixture',
        'empirical': False,
        'independently_verified': False,
        'files': [
            {'relative_path': 'dc/VerifyRestored/test.json'},
            {'relative_path': 'events/acl_abuse/events.json'}
        ]
    }

    result = evaluate_dual_layer_rollback(semantic_checks, consistency_equivalent, synthetic_bundle)
    assert result['semantic_restore_status'] == 'probes_restored_in_scope'
    assert result['operational_evidence_status'] == 'not_independently_verified'
    assert result['status'] == 'inconclusive_collection_mismatch'
    assert result['global_rollback_claim'] is False


def test_evaluate_dual_layer_rollback_status_empirical():
    semantic_checks = [
        {'role': 'restored', 'expected_action_present': False, 'direct_membership_present': False}
    ]
    consistency_inconclusive = {'status': 'inconclusive'}
    bundle = {
        'configuration_id': 'A3_20261018_01',
        'bundle_path': '/path',
        'empirical': True,
        'independently_verified': True,
        'files': [
            {'relative_path': 'dc/VerifyRestored/test.json'},
            {'relative_path': 'events/acl_abuse/events.json'},
            {'relative_path': 'dc/test.txt'}
        ]
    }

    result = evaluate_dual_layer_rollback(semantic_checks, consistency_inconclusive, bundle)
    assert result['semantic_restore_status'] == 'probes_restored_in_scope'
    assert result['operational_evidence_status'] == 'evidence_bundle_verified'
    assert result['status'] == 'inconclusive_collection_mismatch'
    assert result['global_rollback_claim'] is False
    assert result['event_absence_used_as_evidence'] is False
