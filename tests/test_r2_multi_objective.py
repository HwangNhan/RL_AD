"""Tests for R2_MULTI_OBJECTIVE_V1 reward contract, parameter provenance, and sensitivity ablation."""
import pytest
from rladpath.rewards import reward_contract, validate_r2_config
from test_security_scoped_remediation import security_fixture
from rladpath.agents.qlearning import QLearningAgent


def test_r2_config_validation():
    # Valid default config
    cfg = validate_r2_config({'profile': 'R2_MULTI_OBJECTIVE_V1'})
    assert cfg['profile'] == 'R2_MULTI_OBJECTIVE_V1'
    assert cfg['step'] == -1.0
    assert cfg['goal'] == 100.0
    assert cfg['action_cost_enabled'] is True
    assert cfg['detection_proxy_enabled'] is True

    # Invalid profile
    with pytest.raises(ValueError, match="Profile must be 'R2_MULTI_OBJECTIVE_V1'"):
        validate_r2_config({'profile': 'INVALID'})

    # Invalid step
    with pytest.raises(ValueError, match="Sensitivity step must be finite"):
        validate_r2_config({'profile': 'R2_MULTI_OBJECTIVE_V1', 'step': 2.0})

    # Invalid goal
    with pytest.raises(ValueError, match="Goal reward must be finite and positive"):
        validate_r2_config({'profile': 'R2_MULTI_OBJECTIVE_V1', 'goal': -10.0})


def test_r2_reward_contract_metadata():
    env = security_fixture('direct')
    r2_env = env.with_reward({'profile': 'R2_MULTI_OBJECTIVE_V1', 'step': -1.0})
    contract = reward_contract(r2_env)

    assert contract['profile'] == 'R2_MULTI_OBJECTIVE_V1'
    assert contract['version'] == 'r2-multi-objective-v1'
    assert contract['calibrated'] is False
    assert contract['probabilities_inferred_from_events'] is False

    params = contract['parameters']
    assert params['goal']['status'] == 'designed'
    assert params['action_cost']['status'] == 'designed_ordinal_assumption'
    assert params['detection_proxy']['status'] == 'designed_proxy'
    assert params['detection_proxy']['evidence_level'] == 'event_observable'
    assert 4769 in params['detection_proxy']['events_supporting_observability']
    assert 4728 in params['detection_proxy']['events_supporting_observability']


def test_r2_reward_breakdown_components():
    env = security_fixture('direct')
    r2_env = env.with_reward({
        'profile': 'R2_MULTI_OBJECTIVE_V1',
        'step': -1.0,
        'action_cost_enabled': True,
        'detection_proxy_enabled': True,
        'detection_proxy_penalty': -2.0
    })

    # 1. Invalid action
    invalid_breakdown = r2_env.reward_breakdown(False, False, False)
    assert invalid_breakdown['total'] == -5.0
    assert invalid_breakdown['invalid_component'] == -5.0

    # 2. Ordinary step with GenericAll (default cost 1.0, not noisy)
    action_normal = {'type': 'GenericAll', 'source': 'U', 'target': 'G'}
    norm_breakdown = r2_env.reward_breakdown(True, False, False, action_normal)
    # total = 0 (goal) + -1.0 (step) + -1.0 (cost) + 0 (risk) = -2.0
    assert norm_breakdown['step_component'] == -1.0
    assert norm_breakdown['action_cost_component'] == -1.0
    assert norm_breakdown['risk_proxy_component'] == 0.0
    assert norm_breakdown['total'] == -2.0

    # 3. Noisy action Kerberoast (cost 2.5, proxy -2.0)
    action_kerb = {'type': 'Kerberoast', 'source': 'U', 'target': 'S'}
    kerb_breakdown = r2_env.reward_breakdown(True, False, False, action_kerb)
    # total = 0 (goal) + -1.0 (step) + -2.5 (cost) + -2.0 (risk) = -5.5
    assert kerb_breakdown['action_cost_component'] == -2.5
    assert kerb_breakdown['risk_proxy_component'] == -2.0
    assert kerb_breakdown['total'] == -5.5

    # 4. Goal reached with AddMember (goal 100, step -1.0, cost -2.0, proxy -2.0)
    action_goal = {'type': 'AddMember', 'source': 'U', 'target': 'T'}
    goal_breakdown = r2_env.reward_breakdown(True, True, False, action_goal)
    assert goal_breakdown['goal_component'] == 100.0
    assert goal_breakdown['action_cost_component'] == -2.0
    assert goal_breakdown['risk_proxy_component'] == -2.0
    assert goal_breakdown['total'] == 100.0 - 1.0 - 2.0 - 2.0


def test_r2_step_ablation_and_toggles():
    env = security_fixture('direct')

    # Ablation: step = -0.25
    env_mild = env.with_reward({'profile': 'R2_MULTI_OBJECTIVE_V1', 'step': -0.25, 'action_cost_enabled': False, 'detection_proxy_enabled': False})
    action = {'type': 'GenericAll', 'source': 'U', 'target': 'G'}
    b_mild = env_mild.reward_breakdown(True, False, False, action)
    assert b_mild['step_component'] == -0.25
    assert b_mild['action_cost_component'] == 0.0
    assert b_mild['risk_proxy_component'] == 0.0
    assert b_mild['total'] == -0.25

    # Ablation: step = -4.0
    env_heavy = env.with_reward({'profile': 'R2_MULTI_OBJECTIVE_V1', 'step': -4.0, 'action_cost_enabled': False, 'detection_proxy_enabled': False})
    b_heavy = env_heavy.reward_breakdown(True, False, False, action)
    assert b_heavy['step_component'] == -4.0
    assert b_heavy['total'] == -4.0


def test_r2_training_and_replay_consistency():
    env = security_fixture('direct')
    r2_env = env.with_reward({'profile': 'R2_MULTI_OBJECTIVE_V1', 'step': -1.0})
    agent = QLearningAgent(r2_env, seed=42)
    agent.train(5)
    result = agent.evaluate()
    assert result['total_reward'] is not None
    # Verify sum of step breakdowns equals total reward
    assert sum(s['reward_breakdown']['total'] for s in result['actions']) == result['total_reward']
