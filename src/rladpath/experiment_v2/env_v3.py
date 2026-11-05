"""Security-aware environment V3: stochastic actions with a state-dependent defensive response.

Differences from SecurityAwareEnv V2 (which is left untouched):
* the detection probability grows with the current alert level: p = min(1, p_base * (1 + k * alert_level));
* when the alert level reaches `alert_threshold` the defence blocks the operation: the episode ends with a penalty;
* the risk budget is not part of the dynamics (it stays constant), so the Markov state is
  (controlled set, alert level, non-retryable failed actions, remaining steps).
All parameters are modeled assumptions (calibrated = false).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from rladpath.domain.security_state import SecurityAwareState
from rladpath.domain.state import ADState
from rladpath.env.security_aware_env import SecurityAwareEnv

DEFAULT_V3 = {'k_alert': 0.5, 'alert_threshold': 3, 'soc_block_penalty': 50.0, 'abandon_uses_dead_end_penalty': True}


class SecurityAwareEnvV3(SecurityAwareEnv):
    is_v3 = True

    def __init__(self, G, actions_dict, entry_node, target_node, max_steps, action_security_params,
                 goal_mode='OBJECT_CONTROL', goal_spec=None, v3=None, reward_config=None):
        super().__init__(G, actions_dict, entry_node, target_node, max_steps, goal_mode, goal_spec,
                         action_security_params=action_security_params, reward_config=reward_config,
                         semantics_version='security-mdp-v3', allow_default_action_parameters=False)
        self.v3 = {**DEFAULT_V3, **(v3 or {})}
        if self.v3['k_alert'] < 0 or int(self.v3['alert_threshold']) < 1 or self.v3['soc_block_penalty'] < 0:
            raise ValueError('invalid V3 environment parameters')
        self.alert_threshold = int(self.v3['alert_threshold'])

    # ---- model ------------------------------------------------------------------------------------------------
    def detection_probability(self, action_id: str, alert_level: int) -> float:
        base = self.get_action_params(action_id).detection_probability
        return min(1.0, base * (1.0 + self.v3['k_alert'] * alert_level))

    def outcome(self, state: SecurityAwareState, action_id: str, success: bool, detected: bool
                ) -> Tuple[SecurityAwareState, float, bool, Dict[str, Any]]:
        """Pure transition for one realised (success, detected) pair; shared by simulation and exact DP."""
        params = self.get_action_params(action_id)
        cfg = self.reward_config
        elapsed = self.max_steps - state.ad_state.remaining_steps
        if success:
            next_ad = self.base_env.transition(state.ad_state, action_id, elapsed)[0]
            failed = state.failed_actions
            failure = 0.0
        else:
            next_ad = ADState(controlled_principals=state.ad_state.controlled_principals,
                              added_memberships=state.ad_state.added_memberships,
                              obtained_tickets=state.ad_state.obtained_tickets,
                              remaining_steps=max(0, state.ad_state.remaining_steps - 1))
            failed = state.failed_actions | {action_id}
            failure = cfg['failure_penalty']
        alert = state.alert_level + (params.alert_increment if detected else 0)
        detection = -(params.alert_increment * cfg['detection_weight']) if detected else 0.0
        effort = -(params.effort_cost * cfg['effort_weight'])
        is_goal = self.base_env.is_goal(next_ad)
        blocked = (not is_goal) and alert >= self.alert_threshold
        goal = cfg['goal'] if is_goal else 0.0
        next_state = SecurityAwareState(ad_state=next_ad, alert_level=alert,
                                        remaining_risk_budget=state.remaining_risk_budget,
                                        failed_actions=frozenset(failed), observed_outcomes=frozenset())
        legal_next = [] if (is_goal or blocked) else self.legal_actions(next_state)
        dead = 0.0
        if not is_goal and not blocked and (next_ad.remaining_steps <= 0 or not legal_next):
            dead = cfg['dead_end_penalty']
        soc = -self.v3['soc_block_penalty'] if blocked else 0.0
        reward = math.fsum((goal, cfg['step'], effort, detection, failure, dead, soc))
        done = is_goal or blocked or next_ad.remaining_steps <= 0 or not legal_next
        return next_state, reward, done, {'is_goal': is_goal, 'success': success, 'detected': detected,
                                           'blocked': blocked, 'effort_cost': params.effort_cost,
                                           'dead_end': dead != 0.0}

    def outcome_distribution(self, state, action_id) -> List[Tuple[float, bool, bool]]:
        params = self.get_action_params(action_id)
        p_s = params.success_probability
        p_d = self.detection_probability(action_id, state.alert_level)
        return [(p_s * p_d, True, True), (p_s * (1 - p_d), True, False),
                ((1 - p_s) * p_d, False, True), ((1 - p_s) * (1 - p_d), False, False)]

    def abandon(self, state: SecurityAwareState) -> Tuple[float, bool]:
        """A policy that stops without reaching the goal: terminal with the dead-end penalty (config)."""
        return (self.reward_config['dead_end_penalty'] if self.v3['abandon_uses_dead_end_penalty'] else 0.0), True

    def sampled_transition(self, state, action_id, rng):
        if action_id not in self.actions_dict:
            raise ValueError(f'Unknown action: {action_id}')
        if action_id not in self.legal_actions(state):
            return super().sampled_transition(state, action_id, rng)
        params = self.get_action_params(action_id)
        elapsed = self.max_steps - state.ad_state.remaining_steps
        if hasattr(rng, 'draw_outcome'):
            u_success = rng.draw_outcome(elapsed, action_id, 'success')
            u_detect = rng.draw_outcome(elapsed, action_id, 'detection')
        else:
            u_success, u_detect = rng.random(), rng.random()
        success = u_success < params.success_probability
        detected = u_detect < self.detection_probability(action_id, state.alert_level)
        return self.outcome(state, action_id, success, detected)

    def decision_key(self, state: SecurityAwareState):
        return (state.ad_state.canonical_sort_key(), state.alert_level,
                tuple(sorted(a for a in state.failed_actions if not self.get_action_params(a).retryable)))
