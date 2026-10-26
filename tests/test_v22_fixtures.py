from pathlib import Path

import pytest
import yaml

from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import fixtures_v22 as fx
from rladpath.experiment_v2 import v22
from rladpath.experiment_v2.policies import dijkstra_weight

CFG = v22.read_config()
TABLE, P_MAX = v22.load_table22(v22.ROOT / CFG['data']['action_table'])


@pytest.fixture(scope='module')
def reports():
    return {name: v22.fixture_report(CFG, TABLE, P_MAX, make()) for name, make in fx.FIXTURES.items()}


def best(report, kind):
    options = [s for s in report['switches'] if s['valid'] and s['type'] == kind]
    assert options, f'no valid {kind}'
    return max(options, key=lambda s: (s['occupancy'], s['regret'] or 0.0))


# ---- the risk model itself
def test_detection_formula_is_clipped_and_per_action():
    assert v22.detection_probability(0.15, 3.0, 0, 0.95) == pytest.approx(0.15)
    assert v22.detection_probability(0.15, 3.0, 1, 0.95) == pytest.approx(0.60)
    assert v22.detection_probability(0.15, 3.0, 2, 0.95) == 0.95          # clipped at p_max
    assert v22.detection_probability(0.15, 0.2, 2, 0.95) == pytest.approx(0.21)
    assert v22.detection_probability(0.0, 3.0, 5, 0.95) == 0.0


def test_table_is_uncalibrated_and_every_row_has_its_own_sensitivity():
    meta = yaml.safe_load((v22.ROOT / 'configs/v2_2_action_risk.yaml').read_text(encoding='utf-8'))
    assert meta['calibrated'] is False and meta['parameter_status'] == 'designed_ordinal_assumption'
    assert len({row['alert_sensitivity'] for row in meta['actions']}) > 1  # not one shared factor
    assert all(row['provenance'] == 'v2_2_designed_assumption' for row in meta['actions'])


def test_table_without_sensitivity_is_rejected(tmp_path):
    bad = tmp_path / 't.yaml'
    bad.write_text(yaml.safe_dump({'version': 'x', 'calibrated': False, 'parameter_status': 's', 'p_max': 0.9, 'actions': [
        {'type': 'ADMIN_ACCESS', 'capability': 'AdminTo', 'success_probability': .9, 'detection_probability': .1,
         'effort_cost': 1, 'alert_increment': 1, 'retryable': True, 'mitre_technique': 'T', 'windows_event_id': '1',
         'provenance': 'p'}]}), encoding='utf-8')
    with pytest.raises(ValueError, match='alert_sensitivity'):
        v22.load_table22(bad)


def test_older_tables_and_configs_are_untouched_by_v22():
    old = yaml.safe_load((v22.ROOT / 'configs/v2_action_risk.yaml').read_text(encoding='utf-8'))
    assert all('alert_sensitivity' not in row for row in old['actions'])


def test_static_dijkstra_reads_the_initial_alert_only(reports):
    env = reports['alert_switch']['env']
    admin = next(a for a, d in env.actions_dict.items() if d['capability'] == 'AdminTo')
    assert dijkstra_weight(env, admin, 0) < dijkstra_weight(env, admin, 1)  # the replanning variant sees this, static does not


# ---- Tier 1 fixtures: exact computations only, no Q-learning
@pytest.mark.parametrize('name', list(fx.FIXTURES))
def test_every_fixture_replays_and_keeps_the_traditional_baseline_roles(name, reports):
    r = reports[name]
    assert r['replay_ok']
    assert len(r['bfs_path']) == r['min_hops']          # BFS = fewest hops
    assert r['static_is_min_cost']                      # static Dijkstra = cheapest at the initial alert level
    assert r['gap'] >= ag.MIN_ADAPTIVE_VALUE_GAP        # DP - static Dijkstra, exact


def test_alert_switch_fixture(reports):
    r = reports['alert_switch']
    s = best(r, 'alert_switch')
    assert s['both_actions_legal'] and s['regret'] >= ag.MIN_REGRET
    assert s['depth'] >= ag.MIN_SWITCH_DEPTH and s['witness_length'] >= ag.MIN_SWITCH_WITNESS_PATH_LENGTH and s['occupancy'] > 0
    assert s['occupancy'] >= v22.MIN_MEANINGFUL_OCCUPANCY
    assert len({st['alert'] for st in s['states']}) == 2 and {len(st['failed']) for st in s['states']} == {0}


def test_failure_value_fixture_passes_the_written_criteria_but_only_with_a_tiny_occupancy(reports):
    r = reports['failure_value_switch']
    s = best(r, 'failure_value_switch')
    assert s['both_actions_legal'] and s['regret'] >= ag.MIN_REGRET
    assert s['depth'] >= ag.MIN_SWITCH_DEPTH and s['witness_length'] >= ag.MIN_SWITCH_WITNESS_PATH_LENGTH and s['occupancy'] > 0
    assert {len(st['failed']) for st in s['states']} == {0, 1} or s['states'][0]['failed'] != s['states'][1]['failed']
    # Documented limitation, not hidden: the switch exists and is exercised, but only with probability ~2e-5.
    assert s['occupancy'] < v22.MIN_MEANINGFUL_OCCUPANCY


def test_failure_recovery_fixture_is_secondary_only(reports):
    r = reports['failure_recovery_switch']
    s = best(r, 'failure_recovery_switch')
    assert not s['both_actions_legal'] and s['regret'] is None
    assert s['depth'] >= ag.MIN_SWITCH_DEPTH and s['witness_length'] >= ag.MIN_SWITCH_WITNESS_PATH_LENGTH and s['occupancy'] > 0
    assert r['valid_by_type']['alert_switch'] == 0 and r['valid_by_type']['failure_value_switch'] == 0


def test_audit_task22_classifies_the_three_fixtures():
    rows = {}
    for name, make in fx.FIXTURES.items():
        f = make()
        task = {'entry': f['entry'], 'target': f['target'], 'horizon': f['horizon'], 'task_id': name}
        rows[name] = v22.audit_task22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task, name)
    assert rows['alert_switch']['eligible_primary'] and rows['alert_switch']['switch_type'] == 'alert_switch'
    assert rows['alert_switch']['meaningful_occupancy']
    assert rows['failure_recovery_switch']['eligible_secondary'] and not rows['failure_recovery_switch']['eligible_primary']
    assert all(rows[n]['adaptive_value_gap'] >= 1.0 for n in rows)
    assert all(rows[n]['internal_candidates'] >= 1 for n in rows)
    assert set(ag.AUDIT_FIELDS) <= set(rows['alert_switch'])
