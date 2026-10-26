import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = sorted((ROOT / 'outputs/v2/a3').glob('*/a3_acl_results.json'))
needs_run = pytest.mark.skipif(not RESULTS, reason='A3 ACL real-data run not present')


def load():
    return json.loads(RESULTS[-1].read_text(encoding='utf-8'))


def test_supplement_table_never_overrides_the_locked_table():
    from rladpath.experiment_v2.action_table import load_table
    locked = load_table(ROOT / 'configs/v2_action_risk.yaml')
    supplement = load_table(ROOT / 'configs/v2_action_risk_a3.yaml')
    assert not set(locked['rows']) & set(supplement['rows'])
    assert supplement['parameter_status'] == 'designed_ordinal_assumption' and supplement['rows']


@needs_run
def test_ace_delta_is_zero_one_zero_in_the_raw_sharphound_json_and_the_graph():
    data = load()
    assert data['ace_checks']['raw_addmember_ace_count_baseline_abuse_restored'] == [0, 1, 0]
    assert data['ace_checks']['modeled_addmember_actions_baseline_abuse_restored'] == [0, 1, 0]
    assert data['verdict']['measurement_kind'].startswith('three re-collected SharpHound snapshots')


@needs_run
def test_abuse_is_reachable_and_restored_and_baseline_are_unreachable_with_complete_enumeration():
    data = load()
    for goal in ('replication', 'membership'):
        abuse = data['pathfinding'][goal]['acl_abuse']
        assert abuse['exact_enumeration']['status'] == 'complete_reachable' and abuse['exact_enumeration']['minimal_paths'] == 1
        for role in ('restored', 'baseline'):
            row = data['pathfinding'][goal][role]
            assert row['exact_enumeration']['status'] == 'complete_unreachable'
            assert row['planners']['bfs_status'] == row['planners']['bfs_status_full_catalog'] == 'unreachable'
            assert all(m['goal_rate'] == 0.0 for m in row['simulation'].values())
    assert data['verdict']['horizon'] == 10


@needs_run
def test_choke_ranking_puts_addmember_first_and_no_removal_was_simulated():
    data = load()
    choke = data['choke_on_acl_abuse']
    assert choke['ground_truth_status'] == 'complete' and len(choke['positives']) == 1
    assert choke['positives'][0].endswith('|ACLCapability|AddMember||')
    assert all(m['first_positive_rank'] == 1 for m in choke['metrics'].values())
    source = (ROOT / 'scripts/run_v2_a3.py').read_text(encoding='utf-8')
    assert 'counterfactual_env' not in source and 'remediate' not in source.replace('no graph-clone', '')


@needs_run
def test_kerberoast_event_is_only_quoted_and_its_file_hash_was_verified():
    event = json.loads((RESULTS[-1].parent / 'event_4769_reference.json').read_text(encoding='utf-8'))
    assert event['hash_verified'] is True and event['event']['RecordId'] == '17092280' and event['event']['Status'] == '0x0'
    assert 'not used for path-finding' in event['use']
