"""GD7.1 (historical layer): the V2.2 artifacts of 2026-10-24/27 are immutable history.

They were produced while AdminTo could be inferred from a local-group display name. These tests only prove that history is intact,
that its legacy provenance is recorded, and that the current runtime never takes an expected value from it. They never recompute
the parser-v3 graph and compare it with a legacy number.
"""
import hashlib
import json
from pathlib import Path

import pytest

from rladpath.experiment_v2 import reconciliation_v3 as recon

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = ['outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json', 'outputs/v2_2/extension/20261024T100057Z/extension_result.json',
              'outputs/v2_2/V2_2_VERDICT.json']


def sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


@pytest.fixture(scope='module')
def plan():
    return recon.validate_plan()


@pytest.mark.parametrize('rel', HISTORICAL)
def test_each_historical_artifact_exists_and_is_exactly_the_one_the_plan_locked(plan, rel):
    assert (ROOT / rel).is_file()
    assert sha(rel) == plan['historical_baseline']['artifacts'][rel]


def test_the_plan_records_that_the_history_belongs_to_the_legacy_builder(plan):
    history = plan['historical_baseline']
    assert history['builder_semantics'].startswith('legacy: AdminTo inferred from local-group display names')
    assert 'never an expected value for the parser-v3 runtime' in history['role']
    assert set(history['artifacts']) == set(HISTORICAL)


def test_the_historical_artifacts_keep_their_original_structure_and_are_not_rewritten_with_v3_numbers():
    extension = json.loads((ROOT / HISTORICAL[1]).read_text(encoding='utf-8'))
    confirmation = json.loads((ROOT / HISTORICAL[0]).read_text(encoding='utf-8'))
    assert {c['cluster'] for c in extension['q_validation']} >= {'t5_late_branch', 't6_nested_switch'}
    assert any(c['cluster'] == 't1_admin_vs_acl' for c in confirmation['clusters'])
    assert not any('parser_version' in json.dumps(doc) and 'sharphound-loader-v3' in json.dumps(doc) for doc in (extension, confirmation))


def test_the_reconciliation_artifact_lives_outside_every_historical_location(plan):
    path = recon.artifact_path(plan)
    for place in ('outputs/v2_2', 'outputs/v2_1', 'outputs/v2_3'):
        assert (ROOT / place).resolve() not in path.resolve().parents
    assert path.is_file()
    for rel in HISTORICAL:
        assert path.resolve() != (ROOT / rel).resolve()


def test_the_artifact_records_the_legacy_provenance_the_cause_and_that_it_is_not_official():
    body = recon.load_artifact()
    assert body['purpose'] == 'runtime_compatibility_v3' and body['publication_decision'] is None
    assert body['legacy_baseline_provenance']['builder_semantics'].startswith('legacy')
    assert body['differences_vs_historical']['cause'] == 'removal of name-based AdminTo inference (graph semantics legacy -> parser v3)'
    assert 'official replacement' not in body['purpose']
    assert body['legacy_baseline_provenance']['artifacts_locked_by_plan'] == {rel: sha(rel) for rel in HISTORICAL}


def test_every_task_has_a_claim_migration_with_unchanged_thresholds():
    body = recon.load_artifact()
    assert set(body['claim_migration']) == set(body['tasks']) == {'t1_admin_vs_acl', 't2_two_step_prefix', 't3_admin_vs_acl_variant',
                                                                   't4_three_routes', 't5_late_branch', 't6_nested_switch'}
    assert all(c['thresholds_changed'] is False and c['historical_claim_scope'] == 'legacy_builder' for c in body['claim_migration'].values())


def test_the_controlled_runtime_tests_take_no_expected_value_from_a_historical_artifact():
    source = (ROOT / 'tests/test_v22_controlled_api.py').read_text(encoding='utf-8')
    code = source.split('LOCKED = ')[0] + source.split("FORBIDDEN_FIELDS")[1]            # the LOCKED list only guards integrity
    for name in ('extension_result.json', 'confirmation_result.json', 'EXTENSION', 'CONFIRMATION'):
        assert name not in code, name
    assert 'reconciliation_v3' in source and 'load_artifact' in source


def test_the_runtime_modules_never_read_a_historical_artifact_for_expected_values():
    for rel in ('src/rladpath/experiment_v2/online_v22.py', 'src/rladpath/experiment_v2/controlled_v22.py'):
        text = (ROOT / rel).read_text(encoding='utf-8')
        assert 'extension_result' not in text and 'confirmation_result' not in text, rel
