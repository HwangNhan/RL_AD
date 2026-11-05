"""GD3: one centralised place defines the standard and deep analysis profiles."""
import copy

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import analysis_profiles as profiles
from rladpath.experiment_v2 import auto_analysis
from rladpath.experiment_v2 import auto_task_selection as sel


def test_standard_profile_is_exactly_todays_behaviour():
    p = profiles.resolve('standard')
    assert p['depth'] == 'standard' and p['deep_retry'] is False
    assert [(r['round'], r['max_states'], r['max_seconds']) for r in p['ladder']] == [(1, 20000, 8.0)]
    assert p['workflow_deadline_seconds'] == 840.0 and p['commit_margin_seconds'] == 60.0
    assert profiles.watchdog_seconds(p) == 900.0
    assert p['final_analysis_budget_seconds'] is None and p['final_analysis_limits'] is None


def test_the_standard_profile_matches_the_selector_defaults_and_existing_constants():
    p = profiles.resolve('standard')
    assert p['ladder'][0]['max_states'] == sel.DEFAULT_BUDGETS['max_states_per_pair']
    assert p['ladder'][0]['max_seconds'] == sel.DEFAULT_BUDGETS['max_seconds_per_pair']
    assert auto_analysis.WORKFLOW_BUDGET_SECONDS == p['workflow_deadline_seconds']
    from rladpath.api import service
    assert service.AUTO_TIMEOUT_SECONDS == profiles.watchdog_seconds(p)


def test_deep_ladder_is_the_approved_one():
    p = profiles.resolve('deep')
    assert [(r['round'], r['max_states'], r['max_seconds']) for r in p['ladder']] == [
        (1, 20000, 8.0), (2, 75000, 30.0), (3, 150000, 90.0), (4, 300000, 300.0)]
    assert p['deep_retry'] is True


def test_deep_round_one_is_the_standard_round():
    assert profiles.resolve('deep')['ladder'][0] == profiles.resolve('standard')['ladder'][0]


def test_deep_deadline_margin_and_watchdog():
    p = profiles.resolve('deep')
    assert p['workflow_deadline_seconds'] == 4 * 3600.0
    assert p['commit_margin_seconds'] == 120.0
    assert profiles.watchdog_seconds(p) == p['workflow_deadline_seconds'] + 120.0


def test_deep_reserves_its_own_budget_for_the_selected_task_final_analysis():
    p = profiles.resolve('deep')
    assert 0 < p['final_analysis_budget_seconds'] < p['workflow_deadline_seconds']
    assert profiles.selection_deadline_seconds(p) == p['workflow_deadline_seconds'] - p['final_analysis_budget_seconds']
    limits = p['final_analysis_limits']
    assert limits['max_states'] == 300000 and limits['max_raw_paths'] == 300000 and limits['max_seconds'] == 300.0
    assert profiles.selection_deadline_seconds(profiles.resolve('standard')) is None


def test_ladder_limits_are_explicit_dicts_and_never_touch_the_module_defaults():
    before = dict(gt.DEFAULT_LIMITS)
    for depth in ('standard', 'deep'):
        for rnd in profiles.resolve(depth)['ladder']:
            limits = profiles.limits_of(rnd)
            assert set(limits) == {'max_states', 'max_seconds', 'max_raw_paths'}
            assert limits['max_raw_paths'] == limits['max_states']
    assert gt.DEFAULT_LIMITS == before


def test_a_resolved_profile_is_a_copy_so_callers_cannot_mutate_the_central_one():
    p = profiles.resolve('deep')
    p['ladder'][1]['max_states'] = 1
    p['workflow_deadline_seconds'] = 1
    assert profiles.resolve('deep')['ladder'][1]['max_states'] == 75000
    assert profiles.resolve('deep')['workflow_deadline_seconds'] == 14400.0


def test_ladder_is_strictly_increasing():
    ladder = profiles.resolve('deep')['ladder']
    assert [r['round'] for r in ladder] == [1, 2, 3, 4]
    for a, b in zip(ladder, ladder[1:]):
        assert b['max_states'] > a['max_states'] and b['max_seconds'] > a['max_seconds']


@pytest.mark.parametrize('bad', ['', 'DEEP', 'fast', None, 4, 'standard | deep'])
def test_an_unknown_depth_is_refused_not_defaulted(bad):
    with pytest.raises(ValueError):
        profiles.resolve(bad)


def test_default_depth_is_standard():
    assert profiles.resolve(None, default=True)['depth'] == 'standard'
    assert profiles.DEFAULT_DEPTH == 'standard'


def test_the_worst_case_estimate_is_reported_not_hidden():
    """Round-by-round enumeration + gate DP for every shortlisted pair, plus round 1 and the final reserve."""
    est = profiles.worst_case_seconds(profiles.resolve('deep'), pairs=12)
    assert est['retry_seconds'] == 12 * 2 * (30 + 90 + 300)
    assert est['total_seconds'] == est['selection_round_one_seconds'] + est['retry_seconds'] + est['final_analysis_seconds']
    assert est['fits_workflow_deadline'] in (True, False) and 'margin_seconds' in est


def test_the_worst_case_uses_the_production_round_one_cap_of_360_seconds():
    from rladpath.experiment_v2 import auto_task_selection as sel
    est = profiles.worst_case_seconds(profiles.resolve('deep'), pairs=12)
    assert est['selection_round_one_seconds'] == sel.DEFAULT_BUDGETS['max_total_seconds'] == 360.0
    assert est['total_seconds'] == 360 + 12 * 2 * (30 + 90 + 300) + 3600 == 14040.0
    assert est['fits_workflow_deadline'] is True and est['margin_seconds'] == 360.0
    assert sel.DEFAULT_BUDGETS['max_pairs'] == 12
