import hashlib
import json
from pathlib import Path

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt

ROOT = Path(__file__).resolve().parents[1]
RUNS = sorted((ROOT / 'outputs/choke_point_ground_truth').glob('*/manifest.json'))
pytestmark = pytest.mark.skipif(not RUNS, reason='ground-truth artifact not generated')


@pytest.fixture(scope='module')
def run():
    manifest = json.loads(RUNS[-1].read_text(encoding='utf-8'))
    rows = json.loads((RUNS[-1].parent / 'ground_truth.json').read_text(encoding='utf-8'))
    return manifest, rows


def test_artifact_hashes_and_contract_fingerprint(run):
    manifest, rows = run
    assert hashlib.sha256((RUNS[-1].parent / 'ground_truth.json').read_bytes()).hexdigest() == \
        manifest['files']['ground_truth.json']
    contract = ROOT / manifest['contract']
    assert hashlib.sha256(contract.read_bytes()).hexdigest() == manifest['contract_sha256']
    protocol = ROOT / manifest['protocol']
    assert hashlib.sha256(protocol.read_bytes()).hexdigest() == manifest['protocol_sha256']
    assert all(r['contract_sha256'] == manifest['contract_sha256'] for r in rows)


def test_no_test_split_labels_exist(run):
    manifest, rows = run
    assert manifest['test_split_generated'] is False
    assert {r['split'] for r in rows} <= {'train', 'development', 'a3_real_v2'}


def test_adsynth_rows_carry_required_fingerprints_and_isolation(run):
    _, rows = run
    for row in (r for r in rows if r['split'] in ('train', 'development')):
        assert len(row['graph_fingerprint']) == 64 and len(row['action_catalog_fingerprint']) == 64
        assert row['clone_isolation']['source_unchanged'] is True
        assert row['limits']['max_states'] and row['horizon'] == 10
        if row['ground_truth_status'] == 'complete':
            assert row['replay_all_passed'] is True
        else:
            assert row['candidates'] == []  # inconclusive tasks carry no labels
        assert {c['identity']['subtype'] for c in row['candidates']} <= set(gt.SUBTYPES)
        assert all(c['identity']['kind'] == 'transition_dependency' for c in row['candidates'])


def test_a3_acl_labels_and_kerberoast_not_applicable(run):
    _, rows = run
    acl = next(r for r in rows if r['task_id'] == 'A3_REAL_V2_ACL_REPLICATION')
    by = {(c['identity']['relation'], c['identity']['capability']): c for c in acl['candidates']}
    assert by[('ACLCapability', 'AddMember')]['label'] == 'hard_internal_choke_point'
    assert by[('MemberOf', None)]['identity']['subtype'] == 'observed_relation'
    assert by[('MemberOf', None)]['label'] == 'hard_internal_choke_point'
    replication = by[('DCSyncCapability', 'GetChanges+GetChangesAll')]
    assert replication['scope'] == gt.TERMINAL and replication['label'] == 'hard_terminal_transition'
    assert 'no replication or dcsync executed' in acl['claim'].lower()
    kerberoast = next(r for r in rows if r['task_id'] == 'A3_REAL_V2_KERBEROAST_TGS')
    assert kerberoast['ground_truth_status'] == 'not_applicable' and kerberoast['credential_recovery'] is False
    assert kerberoast['validation_role'] == 'action_and_event_corroboration'
