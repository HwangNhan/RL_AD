"""Unit tests verifying reward specification completeness, provenance, and sensitivity (Section 5)."""
import pytest
from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.training.reward_specification import specification


def create_test_env():
    graph, actions, params, meta = create_security_aware_benchmark_graph()
    return SecurityAwareEnv(
        graph,
        actions,
        meta['entry_node'],
        meta['target_node'],
        max_steps=6,
        action_security_params=params,
        semantics_version='security-mdp-v3',
    )


def test_reward_specification_has_all_14_required_fields():
    env = create_test_env()
    spec = specification(env, gamma=0.9)
    assert 'components' in spec
    assert len(spec['components']) >= 7

    required_fields = {
        'component_id',
        'meaning',
        'unit',
        'sign',
        'formula',
        'value_or_estimation_method',
        'source_type',
        'source_reference',
        'evidence_artifact',
        'applicable_scope',
        'uncertainty',
        'calibration_status',
        'sensitivity_range',
        'rationale',
    }

    for comp in spec['components']:
        missing = required_fields - set(comp.keys())
        assert not missing, f"Component {comp.get('component_id')} is missing required fields: {missing}"
        assert comp['sign'] in ('positive', 'negative')
        assert comp['source_type'] in ('model_assumption', 'designed_objective', 'measured_metric')
        assert isinstance(comp['sensitivity_range'], list)
        assert len(comp['sensitivity_range']) == 2
        # Sensitivity range must cover 0.5x and 2.0x
        val = comp['value_or_estimation_method']
        assert comp['sensitivity_range'] == [val * 0.5, val * 2.0]


def test_reward_specification_observability_not_empirical_siem():
    """Verifies that detection is documented as synthetic sampled detection, not empirical SIEM."""
    env = create_test_env()
    spec = specification(env, gamma=0.9)
    detection_comp = next(c for c in spec['components'] if c['component_id'] == 'detection')
    assert 'Synthetic sampled detection' in detection_comp['meaning']
    assert 'not empirical SIEM' in detection_comp['meaning']
    assert detection_comp['calibration_status'] == 'model assumption'
    assert spec['operational_calibration'] is False


def test_reward_specification_horizon_analysis():
    """Verifies horizon analysis evaluates discounted return for path lengths without division by zero."""
    env = create_test_env()
    spec = specification(env, gamma=0.9)
    assert 'horizon_analysis' in spec
    rows = spec['horizon_analysis']
    assert len(rows) > 0
    for r in rows:
        assert 'length' in r
        assert 'r1_discounted_goal_return' in r
        assert 'r3_no_detection_no_failure_min_effort_return' in r
        assert r['r1_discounted_goal_return'] <= 100.0


def test_reward_specification_invalid_action_masking():
    """Verifies invalid actions are guarded and documented as masked during policy execution."""
    env = create_test_env()
    spec = specification(env, gamma=0.9)
    assert 'invalid_action' in spec
    assert 'Masked during training/evaluation' in spec['invalid_action']


def test_reward_specification_candidate_quality_metric_separation():
    """Verifies candidate quality uses independent reachability, not reward or sampled coverage."""
    env = create_test_env()
    spec = specification(env, gamma=0.9)
    assert 'metric_separation' in spec
    assert 'independent reachability validation' in spec['metric_separation']
