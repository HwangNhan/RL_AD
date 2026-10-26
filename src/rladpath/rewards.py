"""Versioned designed objectives, not measured attack/detection probabilities."""
import hashlib, json, math
from typing import Dict, Any, Optional

DEFAULT_ACTION_COSTS = {
    'GenericAll': 1.0,
    'GenericWrite': 1.0,
    'WriteOwner': 1.2,
    'WriteDacl': 1.5,
    'AddMember': 2.0,
    'ADD_MEMBER': 2.0,
    'Kerberoast': 2.5,
    'KERBEROAST': 2.5,
    'hasspn': 2.5,
    'default': 1.0
}


def validate_r2_config(config: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(config, dict) or config.get('profile') != 'R2_MULTI_OBJECTIVE_V1':
        raise ValueError("Profile must be 'R2_MULTI_OBJECTIVE_V1'")

    step = config.get('step', -1.0)
    if type(step) not in (int, float) or not math.isfinite(step) or not -100 <= step < 0:
        raise ValueError("Sensitivity step must be finite in [-100, 0)")

    goal = config.get('goal', 100.0)
    if type(goal) not in (int, float) or not math.isfinite(goal) or goal <= 0:
        raise ValueError("Goal reward must be finite and positive")

    invalid = config.get('invalid_action', -5.0)
    if type(invalid) not in (int, float) or not math.isfinite(invalid) or invalid >= 0:
        raise ValueError("Invalid action penalty must be finite and negative")

    dead_end = config.get('dead_end', -10.0)
    if type(dead_end) not in (int, float) or not math.isfinite(dead_end) or dead_end >= 0:
        raise ValueError("Dead end penalty must be finite and negative")

    action_cost_enabled = bool(config.get('action_cost_enabled', True))
    detection_proxy_enabled = bool(config.get('detection_proxy_enabled', True))
    detection_proxy_penalty = float(config.get('detection_proxy_penalty', -2.0))

    action_weights = dict(config.get('action_weights', DEFAULT_ACTION_COSTS))

    return {
        'profile': 'R2_MULTI_OBJECTIVE_V1',
        'step': float(step),
        'goal': float(goal),
        'invalid_action': float(invalid),
        'dead_end': float(dead_end),
        'action_cost_enabled': action_cost_enabled,
        'detection_proxy_enabled': detection_proxy_enabled,
        'detection_proxy_penalty': detection_proxy_penalty,
        'action_weights': action_weights
    }


def validate_r3_config(config: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(config, dict) or config.get('profile') != 'R3_SECURITY_AWARE_V1':
        raise ValueError("Profile must be 'R3_SECURITY_AWARE_V1'")

    goal = float(config.get('goal', 100.0))
    if goal <= 0 or not math.isfinite(goal):
        raise ValueError("Goal reward must be positive and finite")

    step = float(config.get('step', -1.0))
    if step >= 0 or not math.isfinite(step):
        raise ValueError("Step penalty must be negative and finite")

    effort_weight = float(config.get('effort_weight', 1.0))
    if not math.isfinite(effort_weight) or effort_weight < 0:
        raise ValueError("effort_weight must be non-negative")

    detection_weight = float(config.get('detection_weight', 4.0))
    if not math.isfinite(detection_weight) or detection_weight < 0:
        raise ValueError("detection_weight must be non-negative")

    failure_penalty = float(config.get('failure_penalty', -5.0))
    if not math.isfinite(failure_penalty) or failure_penalty >= 0:
        raise ValueError("failure_penalty must be negative")

    dead_end_penalty = float(config.get('dead_end_penalty', -10.0))
    if not math.isfinite(dead_end_penalty) or dead_end_penalty >= 0:
        raise ValueError("dead_end_penalty must be negative")

    budget_exhaustion_penalty = float(config.get('budget_exhaustion_penalty', -20.0))
    if not math.isfinite(budget_exhaustion_penalty) or budget_exhaustion_penalty >= 0:
        raise ValueError("budget_exhaustion_penalty must be negative")

    return {
        'profile': 'R3_SECURITY_AWARE_V1',
        'version': 'r3-security-aware-v1',
        'goal': goal,
        'step': step,
        'effort_weight': effort_weight,
        'detection_weight': detection_weight,
        'failure_penalty': failure_penalty,
        'dead_end_penalty': dead_end_penalty,
        'budget_exhaustion_penalty': budget_exhaustion_penalty,
        'calibrated': False,
    }


def validate_sensitivity(config):
    if not isinstance(config, dict) or set(config) != {'profile', 'step'} or config['profile'] != 'GOAL_STEP_SENSITIVITY_V1':
        raise ValueError('Explicit GOAL_STEP_SENSITIVITY_V1 step-only configuration required')
    step = config['step']
    if type(step) not in (int, float) or not math.isfinite(step) or not -100 <= step < 0:
        raise ValueError('Sensitivity step must be finite in [-100,0)')
    return dict(config)


def reward_contract(env=None):
    experimental = getattr(env, 'reward_config', None)
    profile = experimental.get('profile') if isinstance(experimental, dict) else None

    if profile == 'R3_SECURITY_AWARE_V1':
        validated = validate_r3_config(experimental)
        parameters = {
            'goal': {
                'value': validated['goal'],
                'status': 'designed',
                'calibrated': False,
            },
            'step': {
                'value': validated['step'],
                'status': 'designed',
                'calibrated': False,
            },
            'effort': {
                'weight': validated['effort_weight'],
                'status': 'designed_ordinal_assumption',
                'calibrated': False,
            },
            'detection': {
                'weight': validated['detection_weight'],
                'status': 'designed_ordinal_assumption',
                'probabilities_inferred_from_events': False,
                'calibrated': False,
            },
            'failure': {
                'value': validated['failure_penalty'],
                'status': 'designed',
                'calibrated': False,
            },
            'dead_end': {
                'value': validated['dead_end_penalty'],
                'status': 'designed',
                'calibrated': False,
            },
            'budget_exhaustion': {
                'value': validated['budget_exhaustion_penalty'],
                'status': 'designed',
                'calibrated': False,
            },
        }
        return {
            'profile': 'R3_SECURITY_AWARE_V1',
            'version': 'r3-security-aware-v1',
            'parameter_status': 'designed_ordinal_assumption',
            'calibrated': False,
            'objective': 'maximize expected security-aware return',
            'formula': (
                'R = goal_component + step_component + effort_component + '
                'detection_component + failure_component + dead_end_component + budget_component'
            ),
            'parameters': parameters,
            'probabilities_inferred_from_events': False,
            'fingerprint': hashlib.sha256(
                json.dumps(validated, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
            ).hexdigest(),
        }

    if profile == 'R2_MULTI_OBJECTIVE_V1':
        validated = validate_r2_config(experimental)
        weights = {
            'goal': validated['goal'],
            'step': validated['step'],
            'dead_end': validated['dead_end'],
            'invalid_action': validated['invalid_action'],
            'action_cost_enabled': validated['action_cost_enabled'],
            'detection_proxy_enabled': validated['detection_proxy_enabled'],
            'detection_proxy_penalty': validated['detection_proxy_penalty'],
            'action_weights': validated['action_weights']
        }
        parameters = {
            'goal': {
                'value': validated['goal'],
                'source': 'designed objective',
                'status': 'designed',
                'evidence_level': 'model_assumption',
                'calibrated': False,
                'sensitivity_range': [50.0, 200.0]
            },
            'step': {
                'value': validated['step'],
                'source': 'designed path parsimony penalty',
                'status': 'designed',
                'evidence_level': 'model_assumption',
                'calibrated': False,
                'sensitivity_range': [-4.0, -0.25]
            },
            'action_cost': {
                'enabled': validated['action_cost_enabled'],
                'source': 'ordinal capability effort model',
                'status': 'designed_ordinal_assumption',
                'evidence_level': 'modeled_ordinal_assumption',
                'calibrated': False,
                'weights': validated['action_weights']
            },
            'detection_proxy': {
                'enabled': validated['detection_proxy_enabled'],
                'value': validated['detection_proxy_penalty'],
                'source': 'designed ordinal assumption',
                'status': 'designed_proxy',
                'evidence_level': 'event_observable',
                'calibrated': False,
                'events_supporting_observability': [4728, 4729, 4769, 5136],
                'interpretation': (
                    'Event IDs confirm operational observability in Windows Event Logs. '
                    'They do NOT represent empirical detection probabilities and are not directly '
                    'mapped 1:1 into reward numerals.'
                )
            },
            'invalid_action': {
                'value': validated['invalid_action'],
                'source': 'safety constraint violation penalty',
                'status': 'designed',
                'evidence_level': 'model_assumption',
                'calibrated': False
            },
            'dead_end': {
                'value': validated['dead_end'],
                'source': 'unfruitful exploration penalty',
                'status': 'designed',
                'evidence_level': 'model_assumption',
                'calibrated': False
            }
        }
        return {
            'profile': 'R2_MULTI_OBJECTIVE_V1',
            'version': 'r2-multi-objective-v1',
            'compatibility_alias': None,
            'formula': 'R = R_goal - C_action - C_step - C_risk - C_invalid - C_dead_end',
            'weights': weights,
            'parameters': parameters,
            'parameter_status': 'designed multi-objective',
            'evidence_status': 'model assumption with event observability corroboration',
            'parameter_source': 'R2 multi-objective formulation: step penalty + action cost + detection proxy',
            'priority': ['invalid', 'additive_multi_objective'],
            'aggregation': 'additive multi-objective components',
            'purpose': 'Balance goal attainment, operational effort, and detection exposure proxy',
            'calibrated': False,
            'probabilities_inferred_from_events': False,
            'fingerprint': hashlib.sha256(json.dumps(weights, sort_keys=True).encode()).hexdigest()
        }

    weights = {
        'goal': getattr(env, 'GOAL_REWARD', 100.0),
        'step': getattr(env, 'STEP_PENALTY', -1.0),
        'dead_end': getattr(env, 'DEAD_END_PENALTY', -10.0),
        'invalid_action': getattr(env, 'INVALID_ACTION_PENALTY', -5.0)
    }
    return {
        'profile': 'GOAL_STEP_SENSITIVITY_V1' if experimental else 'R1_GOAL_STEP_V1',
        'version': 'goal-step-sensitivity-v1' if experimental else 'R1-v1',
        'compatibility_alias': 'R1' if not experimental else None,
        'weights': weights,
        'parameter_status': 'designed objective',
        'evidence_status': 'model assumption',
        'parameter_source': 'Explicit step-weight ablation of R1; no empirical risk calibration' if experimental else 'AttackPathEnv historical designed constants; preserved numerical baseline',
        'priority': ['invalid', 'goal', 'dead_end', 'ordinary_step'],
        'aggregation': 'exclusive branch, not additive penalties',
        'purpose': 'Guide goal-reaching policy; intervention reachability is evaluated independently',
        'calibrated': False,
        'probabilities_inferred_from_events': False,
        'fingerprint': hashlib.sha256(json.dumps(weights, sort_keys=True).encode()).hexdigest()
    }
