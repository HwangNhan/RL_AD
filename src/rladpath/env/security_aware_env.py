"""Security-Aware MDP V2 Environment with explicit stochastic and expected transition APIs."""
import math
import random
from decimal import Decimal
from typing import Dict, Any, Tuple, List, Optional
from rladpath.domain.security_state import SecurityAwareState
from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.risk_profiles import (
    ActionSecurityParameters,
    get_risk_profile,
    resolve_action_security_parameters,
)
from rladpath.rewards import validate_r3_config, reward_contract


class SecurityAwareEnv:
    """Security-aware reinforcement learning environment for Active Directory attack paths.

    Separates expected transitions (for baseline planners) from sampled transitions
    (for stochastic policy evaluation and RL training).
    Adheres strictly to the Markov property by storing all outcome history impacting
    preconditions/costs in SecurityAwareState.
    """

    def __init__(
        self,
        G,
        actions_dict: Dict[str, Any],
        entry_node: Optional[str] = None,
        target_node: Optional[str] = None,
        max_steps: int = 10,
        goal_mode: str = 'OBJECT_CONTROL',
        goal_spec: Optional[Dict[str, Any]] = None,
        action_security_params: Optional[Dict[str, ActionSecurityParameters]] = None,
        risk_profile_id: str = 'balanced',
        reward_config: Optional[Dict[str, Any]] = None,
        semantics_version: str = 'security-mdp-v2',
        seed: Optional[int] = 0,
        allow_default_action_parameters: bool = False,
    ):
        self.G = G
        self.actions_dict = actions_dict
        self.action_ids = sorted(actions_dict.keys())
        self.action_model_version = 'a3-capabilities-v2'
        self.is_a3 = True
        self.entry_node = entry_node
        self.target_node = target_node
        self.max_steps = max_steps
        self.goal_mode = goal_mode
        self.goal_spec = goal_spec
        if semantics_version not in ('security-mdp-v2', 'security-mdp-v3'):
            raise ValueError('Unknown security MDP semantics')
        self.semantics_version = semantics_version

        # Underlying AD deterministic semantics
        self.base_env = AttackPathEnv(
            G=G,
            actions_dict=actions_dict,
            entry_node=entry_node,
            target_node=target_node,
            max_steps=max_steps,
            goal_mode=goal_mode,
            goal_spec=goal_spec,
            action_model_version='a3-capabilities-v2',
        )

        self.action_security_params = action_security_params or {}
        self.allow_default_action_parameters = allow_default_action_parameters
        self.risk_profile = get_risk_profile(risk_profile_id)
        self._rng = random.Random(0 if seed is None else seed)
        self._action_parameter_cache = {}
        self._action_parameter_records = {}
        for action_id in self.action_ids:
            params, record = resolve_action_security_parameters(
                self.actions_dict[action_id],
                action_id=action_id,
                action_parameters=self.action_security_params,
                allow_default=self.allow_default_action_parameters,
            )
            self._action_parameter_cache[action_id] = params
            self._action_parameter_records[action_id] = record

        # R3 Reward config
        raw_r3 = reward_config or {'profile': 'R3_SECURITY_AWARE_V1'}
        self.reward_config = validate_r3_config(raw_r3)
        self.reward_contract_metadata = reward_contract(self)

        self.current_state: Optional[SecurityAwareState] = None

    def _number(self, value):
        return round(value, 4) if self.semantics_version == 'security-mdp-v2' else value

    def _remaining_budget(self, budget, cost):
        if self.semantics_version == 'security-mdp-v2':
            return max(0.0, round(budget-cost, 4))
        return max(0.0, float(Decimal(str(budget))-Decimal(str(cost))))

    def initial_state(
        self,
        entry_node: Optional[str] = None,
        initial_risk_budget: Optional[float] = None,
        alert_level: int = 0,
    ) -> SecurityAwareState:
        e = entry_node or self.entry_node
        ad_init = ADState(
            controlled_principals=frozenset({e}) if e is not None else frozenset(),
            added_memberships=frozenset(),
            obtained_tickets=frozenset(),
            remaining_steps=self.max_steps,
        )
        budget = initial_risk_budget if initial_risk_budget is not None else self.risk_profile['initial_risk_budget']
        return SecurityAwareState(
            ad_state=ad_init,
            alert_level=alert_level,
            remaining_risk_budget=float(budget),
            failed_actions=frozenset(),
            observed_outcomes=frozenset(),
        )

    def reset(self, seed: Optional[int] = None) -> SecurityAwareState:
        if seed is not None:
            self._rng.seed(seed)
        self.current_state = self.initial_state()
        return self.current_state

    def get_action_params(self, action_id: str) -> ActionSecurityParameters:
        if action_id not in self._action_parameter_cache:
            raise ValueError(f"Unknown action: {action_id}")
        return self._action_parameter_cache[action_id]

    def action_security_manifest(self) -> Dict[str, Any]:
        records = [dict(self._action_parameter_records[action_id]) for action_id in self.action_ids]
        return {
            'schema_version': 1,
            'risk_profile_id': self.risk_profile['profile_id'],
            'risk_profile_version': self.risk_profile['version'],
            'default_action_count': sum(
                1 for row in records if row['resolution_provenance']['fallback_used']
            ),
            'actions': records,
        }

    def legal_actions(self, state: SecurityAwareState) -> List[str]:
        """Returns valid action IDs from the current security-aware state."""
        base_legal = self.base_env.get_available_actions(state.ad_state)
        valid = []
        for a_id in base_legal:
            params = self.get_action_params(a_id)
            # If previously failed and not retryable, cannot attempt again
            if a_id in state.failed_actions and not params.retryable:
                continue
            valid.append(a_id)
        return sorted(valid)

    def is_goal(self, state: SecurityAwareState) -> bool:
        return self.base_env.is_goal(state.ad_state)

    def expected_transition(
        self,
        state: SecurityAwareState,
        action_id: str,
    ) -> Tuple[SecurityAwareState, float, bool, Dict[str, Any]]:
        """Deterministic expected transition for baseline planners (BFS, Dijkstra)."""
        if action_id not in self.actions_dict:
            raise ValueError(f"Unknown action: {action_id}")

        params = self.get_action_params(action_id)
        # Check base legality
        is_legal = action_id in self.legal_actions(state)
        if not is_legal:
            # Invalid action
            breakdown = {
                'goal_component': 0.0,
                'step_component': self.reward_config['step'],
                'effort_component': 0.0,
                'detection_component': 0.0,
                'failure_component': self.reward_config['failure_penalty'],
                'dead_end_component': 0.0,
                'budget_component': 0.0,
                'total': self._number(math.fsum((self.reward_config['step'], self.reward_config['failure_penalty']))),
            }
            return state, breakdown['total'], True, {'reward_breakdown': breakdown, 'status': 'invalid_action'}

        # Under expected semantics: action succeeds deterministically
        elapsed = self.max_steps - state.ad_state.remaining_steps
        next_ad, _, _, _, _ = self.base_env.transition(state.ad_state, action_id, elapsed)

        # Expected detection and effort costs
        effort_comp = -(params.effort_cost * self.reward_config['effort_weight'])
        detection_comp = -(params.detection_probability * params.alert_increment * self.reward_config['detection_weight'])
        step_comp = self.reward_config['step']

        expected_budget_consumed = params.effort_cost + (params.detection_probability * params.alert_increment)
        next_budget = self._remaining_budget(state.remaining_risk_budget, expected_budget_consumed)
        budget_comp = self.reward_config['budget_exhaustion_penalty'] if next_budget <= 0.0 and state.remaining_risk_budget > 0.0 else 0.0

        is_goal = self.base_env.is_goal(next_ad)
        goal_comp = self.reward_config['goal'] if is_goal else 0.0

        is_done = is_goal or next_ad.remaining_steps <= 0
        dead_end_comp = 0.0
        if not is_goal and next_ad.remaining_steps <= 0:
            dead_end_comp = self.reward_config['dead_end_penalty']

        breakdown = {
            'goal_component': goal_comp,
            'step_component': step_comp,
            'effort_component': effort_comp,
            'detection_component': detection_comp,
            'failure_component': 0.0,
            'dead_end_component': dead_end_comp,
            'budget_component': budget_comp,
            'total': self._number(math.fsum((goal_comp, step_comp, effort_comp, detection_comp, dead_end_comp, budget_comp))),
        }

        next_state = SecurityAwareState(
            ad_state=next_ad,
            alert_level=state.alert_level + (1 if params.detection_probability >= 0.5 else 0),
            remaining_risk_budget=next_budget,
            failed_actions=state.failed_actions,
            observed_outcomes=state.observed_outcomes,
        )

        return next_state, breakdown['total'], is_done, {'reward_breakdown': breakdown, 'is_goal': is_goal}

    def sampled_transition(
        self,
        state: SecurityAwareState,
        action_id: str,
        rng: random.Random,
    ) -> Tuple[SecurityAwareState, float, bool, Dict[str, Any]]:
        """Stochastic sampled transition for RL training and policy evaluation."""
        if action_id not in self.actions_dict:
            raise ValueError(f"Unknown action: {action_id}")

        params = self.get_action_params(action_id)
        is_legal = action_id in self.legal_actions(state)
        if not is_legal:
            breakdown = {
                'goal_component': 0.0,
                'step_component': self.reward_config['step'],
                'effort_component': 0.0,
                'detection_component': 0.0,
                'failure_component': self.reward_config['failure_penalty'],
                'dead_end_component': 0.0,
                'budget_component': 0.0,
                'total': self._number(math.fsum((self.reward_config['step'], self.reward_config['failure_penalty']))),
            }
            info = {
                'reward_breakdown': breakdown,
                'status': 'invalid_action',
                'detected': False,
                'success': False,
                'is_goal': False,
                'effort_cost': 0.0,
            }
            return state, breakdown['total'], True, info

        # 1. Roll success & 2. Roll detection (supports action-indexed CRN if provided)
        if hasattr(rng, 'draw_outcome'):
            elapsed = self.max_steps - state.ad_state.remaining_steps
            success = rng.draw_outcome(elapsed, action_id, 'success') < params.success_probability
            detected = rng.draw_outcome(elapsed, action_id, 'detection') < params.detection_probability
        else:
            success = rng.random() < params.success_probability
            detected = rng.random() < params.detection_probability

        # Update AD state
        if success:
            elapsed = self.max_steps - state.ad_state.remaining_steps
            next_ad, _, _, _, _ = self.base_env.transition(state.ad_state, action_id, elapsed)
            failure_comp = 0.0
            next_failed = state.failed_actions
        else:
            # Action failed: consumes 1 step budget without mutating domain permissions
            next_ad = ADState(
                controlled_principals=state.ad_state.controlled_principals,
                added_memberships=state.ad_state.added_memberships,
                obtained_tickets=state.ad_state.obtained_tickets,
                remaining_steps=max(0, state.ad_state.remaining_steps - 1),
            )
            failure_comp = self.reward_config['failure_penalty']
            next_failed = state.failed_actions | {action_id}

        # Detection effect
        next_outcomes = set(state.observed_outcomes)
        if detected:
            next_alert = state.alert_level + params.alert_increment
            detection_comp = -(params.alert_increment * self.reward_config['detection_weight'])
            next_outcomes.add(('detected', action_id))
        else:
            next_alert = state.alert_level
            detection_comp = 0.0

        # Effort effect
        effort_comp = -(params.effort_cost * self.reward_config['effort_weight'])
        consumed = params.effort_cost + (params.alert_increment if detected else 0.0)
        next_budget = self._remaining_budget(state.remaining_risk_budget, consumed)

        budget_comp = 0.0
        if next_budget <= 0.0 and state.remaining_risk_budget > 0.0:
            budget_comp = self.reward_config['budget_exhaustion_penalty']

        step_comp = self.reward_config['step']

        # Goal and termination
        is_goal = self.base_env.is_goal(next_ad)
        goal_comp = self.reward_config['goal'] if is_goal else 0.0

        is_done = is_goal or next_ad.remaining_steps <= 0 or (next_budget <= 0.0 and self.risk_profile.get('terminate_on_budget_exhaustion', False))
        dead_end_comp = 0.0
        if not is_goal and (next_ad.remaining_steps <= 0 or len(self.base_env.get_available_actions(next_ad)) == 0):
            dead_end_comp = self.reward_config['dead_end_penalty']

        total = self._number(math.fsum(
            (goal_comp, step_comp, effort_comp, detection_comp, failure_comp, dead_end_comp, budget_comp)
        ))

        breakdown = {
            'goal_component': goal_comp,
            'step_component': step_comp,
            'effort_component': effort_comp,
            'detection_component': detection_comp,
            'failure_component': failure_comp,
            'dead_end_component': dead_end_comp,
            'budget_component': budget_comp,
            'total': total,
        }

        next_state = SecurityAwareState(
            ad_state=next_ad,
            alert_level=next_alert,
            remaining_risk_budget=next_budget,
            failed_actions=frozenset(next_failed),
            observed_outcomes=frozenset(next_outcomes),
        )

        info = {
            'reward_breakdown': breakdown,
            'is_goal': is_goal,
            'success': success,
            'detected': detected,
            'effort_cost': params.effort_cost,
        }
        return next_state, total, is_done, info

    def step(self, action_id: str, rng: Optional[random.Random] = None) -> Tuple[SecurityAwareState, float, bool, Dict[str, Any]]:
        if self.current_state is None:
            self.current_state = self.initial_state()
        rng = rng or self._rng
        next_state, reward, done, info = self.sampled_transition(self.current_state, action_id, rng)
        self.current_state = next_state
        return next_state, reward, done, info
