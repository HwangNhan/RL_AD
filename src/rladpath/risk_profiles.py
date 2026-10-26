"""Versioned risk profiles and action parameter resolution for the R3 MDP."""
from dataclasses import dataclass
import math
from typing import Dict, Any, Mapping, Optional, Tuple

VALID_PARAMETER_STATUSES = {
    'synthetic_fixture',
    'designed_ordinal_assumption',
    'reviewed_assumption',
    'lab_calibrated',
}


@dataclass(frozen=True)
class ActionSecurityParameters:
    """Security and operational parameters associated with an action transition."""
    success_probability: float
    detection_probability: float
    effort_cost: float
    alert_increment: int
    retryable: bool
    parameter_source: str
    parameter_status: str
    calibrated: bool
    evidence_level: str

    def __post_init__(self):
        if not math.isfinite(self.success_probability) or not (0.0 <= self.success_probability <= 1.0):
            raise ValueError(f"success_probability must be in [0, 1], got {self.success_probability}")
        if not math.isfinite(self.detection_probability) or not (0.0 <= self.detection_probability <= 1.0):
            raise ValueError(f"detection_probability must be in [0, 1], got {self.detection_probability}")
        if not math.isfinite(self.effort_cost) or self.effort_cost < 0.0:
            raise ValueError(f"effort_cost must be non-negative, got {self.effort_cost}")
        if self.alert_increment < 0:
            raise ValueError(f"alert_increment must be non-negative, got {self.alert_increment}")
        if self.parameter_status not in VALID_PARAMETER_STATUSES:
            raise ValueError(f"Invalid parameter_status: {self.parameter_status}; must be one of {VALID_PARAMETER_STATUSES}")
        if self.parameter_status == 'lab_calibrated' and not self.calibrated:
            raise ValueError("parameter_status 'lab_calibrated' requires calibrated=True and supporting empirical artifact")
        if self.calibrated and self.parameter_status != 'lab_calibrated':
            raise ValueError("calibrated=True requires parameter_status='lab_calibrated'")

    def to_dict(self) -> Dict[str, Any]:
        return {
            'success_probability': self.success_probability,
            'detection_probability': self.detection_probability,
            'effort_cost': self.effort_cost,
            'alert_increment': self.alert_increment,
            'retryable': self.retryable,
            'parameter_source': self.parameter_source,
            'parameter_status': self.parameter_status,
            'calibrated': self.calibrated,
            'evidence_level': self.evidence_level,
        }


# Ordinal designed parameters mapped by action type / capability
DEFAULT_ACTION_SECURITY_PARAMETERS: Dict[str, ActionSecurityParameters] = {
    'AddMember': ActionSecurityParameters(
        success_probability=0.95,
        detection_probability=0.45,
        effort_cost=2.0,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed ordinal assumption based on Event 4728 auditability",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="event_observable_4728",
    ),
    'Kerberoast': ActionSecurityParameters(
        success_probability=0.85,
        detection_probability=0.70,
        effort_cost=3.5,
        alert_increment=2,
        retryable=False,
        parameter_source="Designed ordinal assumption based on Event 4769 ticket requests",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="event_observable_4769",
    ),
    'WriteDacl': ActionSecurityParameters(
        success_probability=0.90,
        detection_probability=0.60,
        effort_cost=2.5,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed ordinal assumption based on Event 5136 directory change auditing",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="event_observable_5136",
    ),
    'GetChangesAll': ActionSecurityParameters(
        success_probability=0.80,
        detection_probability=0.90,
        effort_cost=5.0,
        alert_increment=3,
        retryable=False,
        parameter_source="Designed ordinal assumption based on Event 4662 directory service access",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="event_observable_4662",
    ),
    'GenericAll': ActionSecurityParameters(
        success_probability=0.92,
        detection_probability=0.50,
        effort_cost=2.0,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed ordinal assumption for object full control",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="designed_assumption",
    ),
    'GenericWrite': ActionSecurityParameters(
        success_probability=0.90,
        detection_probability=0.45,
        effort_cost=1.5,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed ordinal assumption for object property write",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="designed_assumption",
    ),
    'WriteOwner': ActionSecurityParameters(
        success_probability=0.90,
        detection_probability=0.55,
        effort_cost=2.0,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed ordinal assumption for ownership change",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="event_observable_5136",
    ),
    'Owns': ActionSecurityParameters(
        success_probability=0.95,
        detection_probability=0.35,
        effort_cost=1.0,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed ordinal assumption for existing ownership capability",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="designed_assumption",
    ),
    'AddKeyCredentialLink': ActionSecurityParameters(
        success_probability=0.88,
        detection_probability=0.60,
        effort_cost=2.5,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed ordinal assumption based on directory change auditability",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="event_observable_5136",
    ),
    'DEFAULT': ActionSecurityParameters(
        success_probability=0.90,
        detection_probability=0.35,
        effort_cost=1.5,
        alert_increment=1,
        retryable=True,
        parameter_source="Designed generic baseline parameter",
        parameter_status="designed_ordinal_assumption",
        calibrated=False,
        evidence_level="designed_assumption",
    ),
}


ACTION_SECURITY_ALIASES = {
    'ADD_MEMBER': 'AddMember',
    'AddMember': 'AddMember',
    'KERBEROAST': 'Kerberoast',
    'Kerberoast': 'Kerberoast',
    'hasspn': 'Kerberoast',
    'GenericAll': 'GenericAll',
    'GenericWrite': 'GenericWrite',
    'WriteDacl': 'WriteDacl',
    'WriteOwner': 'WriteOwner',
    'Owns': 'Owns',
    'AddKeyCredentialLink': 'AddKeyCredentialLink',
    'DIRECTORY_REPLICATION_ACCESS': 'GetChangesAll',
    'GetChangesAll': 'GetChangesAll',
    'GetChanges+GetChangesAll': 'GetChangesAll',
    'ADMIN_ACCESS': 'GenericAll',
    'AdminTo': 'GenericAll',
    'ASREP_ROAST': 'Kerberoast',
    'asrep_roast': 'Kerberoast',
}


def canonical_action_security_type(value: Optional[str]) -> Optional[str]:
    """Return the explicit R3 parameter key for a supported A3 alias."""
    if not isinstance(value, str):
        return None
    return ACTION_SECURITY_ALIASES.get(value)


def _parameter_record(params: Any) -> Dict[str, Any]:
    """Serialize the parameter protocol used by planners and test doubles."""
    if hasattr(params, 'to_dict'):
        return params.to_dict()
    fields = (
        'success_probability', 'detection_probability', 'effort_cost',
        'alert_increment', 'retryable', 'parameter_source',
        'parameter_status', 'calibrated', 'evidence_level',
    )
    return {field: getattr(params, field, None) for field in fields}


def resolve_action_security_parameters(
    action: Mapping[str, Any],
    *,
    action_id: Optional[str] = None,
    action_parameters: Optional[Mapping[str, ActionSecurityParameters]] = None,
    allow_default: bool = False,
) -> Tuple[ActionSecurityParameters, Dict[str, Any]]:
    """Resolve one action without silently accepting an unknown production action.

    Resolution order is an exact action-id override followed by the action's type,
    action_type, and capability aliases. DEFAULT is available only when a caller
    opts into it explicitly (for compatibility experiments, never production R3).
    """
    parameters = action_parameters or {}
    resolved_action_id = action_id or action.get('id') or action.get('action_id')
    candidates = (
        ('type', action.get('type')),
        ('action_type', action.get('action_type')),
        ('capability', action.get('capability')),
    )

    params = parameters.get(resolved_action_id) if resolved_action_id is not None else None
    resolved_by = 'action_id' if params is not None else None
    canonical_type = None
    matched_field = None
    if params is None:
        for field, raw_value in candidates:
            canonical = canonical_action_security_type(raw_value)
            if canonical is None:
                continue
            candidate_params = parameters.get(canonical, DEFAULT_ACTION_SECURITY_PARAMETERS.get(canonical))
            if candidate_params is not None:
                params = candidate_params
                canonical_type = canonical
                matched_field = field
                resolved_by = field
                break

    fallback_used = False
    if params is None and allow_default:
        params = parameters.get('DEFAULT', DEFAULT_ACTION_SECURITY_PARAMETERS['DEFAULT'])
        resolved_by = 'DEFAULT'
        fallback_used = True
    if params is None:
        raise ValueError(
            f"No security parameter mapping for action {resolved_action_id!r}; "
            f"type={action.get('type')!r}, action_type={action.get('action_type')!r}, "
            f"capability={action.get('capability')!r}"
        )

    record = {
        'action_id': resolved_action_id,
        'source': action.get('source', action.get('source_sid')),
        'target': action.get('target', action.get('target_sid')),
        'action_type': action.get('type', action.get('action_type')),
        'capability': action.get('capability', action.get('action_type')),
        **_parameter_record(params),
        'resolution_provenance': {
            'resolved_by': resolved_by,
            'matched_field': matched_field,
            'canonical_type': canonical_type,
            'fallback_used': fallback_used,
        },
    }
    return params, record


def get_action_security_params(action_type: str, custom_params: Optional[Dict[str, ActionSecurityParameters]] = None) -> ActionSecurityParameters:
    if custom_params and action_type in custom_params:
        return custom_params[action_type]
    return DEFAULT_ACTION_SECURITY_PARAMETERS.get(action_type, DEFAULT_ACTION_SECURITY_PARAMETERS['DEFAULT'])


# Versioned designed profiles. The probabilities are model assumptions, not
# estimates derived from Windows event counts.
BENCHMARK_RISK_PROFILES: Dict[str, Dict[str, Any]] = {
    'low_risk_preference': {
        'version': 'r3-risk-profile-v1',
        'profile_id': 'low_risk_preference',
        'initial_risk_budget': 15.0,
        'detection_penalty_weight': 8.0,
        'effort_penalty_weight': 1.0,
        'budget_exhaustion_penalty': -25.0,
        'alert_threshold': 4,
        'description': 'High aversion to detection; strongly prefers stealthier longer paths over noisy short paths',
        'empirical': False,
        'calibrated': False,
        'parameter_status': 'designed_ordinal_assumption',
        'probabilities_inferred_from_events': False,
        'terminate_on_budget_exhaustion': False,
    },
    'balanced': {
        'version': 'r3-risk-profile-v1',
        'profile_id': 'balanced',
        'initial_risk_budget': 10.0,
        'detection_penalty_weight': 4.0,
        'effort_penalty_weight': 1.0,
        'budget_exhaustion_penalty': -20.0,
        'alert_threshold': 3,
        'description': 'Balanced trade-off between effort, detection exposure, and step length',
        'empirical': False,
        'calibrated': False,
        'parameter_status': 'designed_ordinal_assumption',
        'probabilities_inferred_from_events': False,
        'terminate_on_budget_exhaustion': False,
    },
    'strict_risk_budget': {
        'version': 'r3-risk-profile-v1',
        'profile_id': 'strict_risk_budget',
        'initial_risk_budget': 5.0,
        'detection_penalty_weight': 5.0,
        'effort_penalty_weight': 1.5,
        'budget_exhaustion_penalty': -35.0,
        'alert_threshold': 2,
        'description': 'Strict operational risk budget; exceeding budget incurs severe terminal penalty',
        'empirical': False,
        'calibrated': False,
        'parameter_status': 'designed_ordinal_assumption',
        'probabilities_inferred_from_events': False,
        'terminate_on_budget_exhaustion': True,
    },
}


def get_risk_profile(profile_id: str) -> Dict[str, Any]:
    """Return a validated copy; typoed profile IDs never become balanced."""
    if profile_id not in BENCHMARK_RISK_PROFILES:
        raise ValueError(f"Unknown risk profile: {profile_id}")
    profile = dict(BENCHMARK_RISK_PROFILES[profile_id])
    for field in ('initial_risk_budget', 'detection_penalty_weight', 'effort_penalty_weight'):
        value = profile[field]
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f"Risk profile {profile_id} has invalid {field}: {value}")
    penalty = profile['budget_exhaustion_penalty']
    if not isinstance(penalty, (int, float)) or not math.isfinite(penalty) or penalty >= 0:
        raise ValueError(f"Risk profile {profile_id} has invalid budget_exhaustion_penalty: {penalty}")
    if not isinstance(profile['alert_threshold'], int) or profile['alert_threshold'] < 0:
        raise ValueError(f"Risk profile {profile_id} has invalid alert_threshold")
    if profile.get('calibrated') is not False:
        raise ValueError(f"Risk profile {profile_id} must remain explicitly uncalibrated")
    return profile
