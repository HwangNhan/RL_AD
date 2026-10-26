import yaml

from rladpath.experiment_v2 import fixtures_v22 as fx
from rladpath.experiment_v2 import v22

STATUS = yaml.safe_load((v22.ROOT / 'configs/v2_2_fixture_status.yaml').read_text(encoding='utf-8'))
CFG = v22.read_config()
TABLE, P_MAX = v22.load_table22(v22.ROOT / CFG['data']['action_table'])


def test_only_alert_switch_supports_a_primary_claim():
    assert STATUS['primary_claims'] == ['alert_switch']
    assert set(STATUS['fixtures']) == set(fx.FIXTURES)
    excluded = {n for n, f in STATUS['fixtures'].items() if f['excluded_from_primary_claims']}
    assert excluded == {'failure_value_switch', 'failure_recovery_switch'}
    assert STATUS['fixtures']['failure_value_switch']['status'] == 'diagnostic_low_occupancy'


def test_depth_counts_failed_attempts_and_witness_counts_successful_actions():
    report = v22.fixture_report(CFG, TABLE, P_MAX, fx.failure_value_switch())
    switch = max((s for s in report['switches'] if s['valid'] and s['type'] == 'failure_value_switch'),
                 key=lambda s: s['occupancy'])
    controlled = len(switch['ad_identity'][0])
    successful_prefix = controlled - 1                   # every control action adds exactly one principal
    failed_attempts = switch['depth'] - successful_prefix
    assert switch['depth'] == 7 and switch['witness_length'] == 6
    assert failed_attempts == 5                          # why depth > witness, and why the occupancy is ~2e-5
    assert switch['occupancy'] < v22.MIN_MEANINGFUL_OCCUPANCY


def test_the_primary_fixture_needs_no_failed_attempt():
    report = v22.fixture_report(CFG, TABLE, P_MAX, fx.alert_switch())
    switch = max((s for s in report['switches'] if s['valid'] and s['type'] == 'alert_switch'), key=lambda s: s['occupancy'])
    assert switch['depth'] - (len(switch['ad_identity'][0]) - 1) == 0
