"""Immutable, hashable security-aware state representation for MDP V2."""
from dataclasses import dataclass, field
from typing import Dict, Any, Tuple
from rladpath.domain.state import ADState


@dataclass(frozen=True)
class SecurityAwareState:
    """Markov state incorporating underlying AD entities, alert level, and risk budget."""
    ad_state: ADState
    alert_level: int = 0
    remaining_risk_budget: float = 10.0
    failed_actions: frozenset[str] = field(default_factory=frozenset)
    observed_outcomes: frozenset[Tuple[str, str]] = field(default_factory=frozenset)

    def __post_init__(self):
        if not isinstance(self.ad_state, ADState):
            raise TypeError(f"ad_state must be an ADState instance, got {type(self.ad_state)}")
        if not isinstance(self.alert_level, int) or self.alert_level < 0:
            raise ValueError(f"alert_level must be a non-negative integer, got {self.alert_level}")
        if not isinstance(self.remaining_risk_budget, (int, float)):
            raise ValueError(f"remaining_risk_budget must be numeric, got {self.remaining_risk_budget}")
        # Ensure remaining_risk_budget is float for consistency
        object.__setattr__(self, 'remaining_risk_budget', float(self.remaining_risk_budget))
        if not isinstance(self.failed_actions, frozenset):
            object.__setattr__(self, 'failed_actions', frozenset(self.failed_actions))
        if not isinstance(self.observed_outcomes, frozenset):
            object.__setattr__(self, 'observed_outcomes', frozenset(self.observed_outcomes))

    @property
    def remaining_steps(self) -> int:
        return self.ad_state.remaining_steps

    @property
    def controlled_principals(self) -> frozenset[str]:
        return self.ad_state.controlled_principals

    @property
    def added_memberships(self) -> frozenset[Tuple[str, str]]:
        return self.ad_state.added_memberships

    @property
    def obtained_tickets(self) -> frozenset[str]:
        return self.ad_state.obtained_tickets

    def canonical_sort_key(self) -> tuple:
        """Deterministic sort key for Q-table row serialization."""
        return (
            self.ad_state.canonical_sort_key(),
            self.alert_level,
            self.remaining_risk_budget,
            tuple(sorted(self.failed_actions)),
            tuple(sorted(self.observed_outcomes)),
        )

    def to_canonical(self) -> Dict[str, Any]:
        """Stable, deterministic serialization dictionary with schema version."""
        return {
            'security_state_schema_version': 1,
            'ad_state': self.ad_state.to_canonical(),
            'alert_level': self.alert_level,
            'remaining_risk_budget': self.remaining_risk_budget,
            'failed_actions': sorted(self.failed_actions),
            'observed_outcomes': sorted(list(self.observed_outcomes)),
        }

    @classmethod
    def from_canonical(cls, record: Dict[str, Any]) -> 'SecurityAwareState':
        if not isinstance(record, dict):
            raise ValueError("Record must be a dictionary")
        if record.get('security_state_schema_version') != 1:
            raise ValueError(f"Invalid schema version; expected 1, got {record.get('security_state_schema_version')}")

        ad_state = ADState.from_canonical(record['ad_state'])
        alert_level = int(record['alert_level'])
        remaining_risk_budget = float(record['remaining_risk_budget'])
        failed_actions = frozenset(record.get('failed_actions', []))
        raw_outcomes = record.get('observed_outcomes', [])
        observed_outcomes = frozenset((item[0], item[1]) for item in raw_outcomes)

        return cls(
            ad_state=ad_state,
            alert_level=alert_level,
            remaining_risk_budget=remaining_risk_budget,
            failed_actions=failed_actions,
            observed_outcomes=observed_outcomes,
        )
