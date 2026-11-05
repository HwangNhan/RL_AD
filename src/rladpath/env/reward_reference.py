"""reward_reference_v1: reward profiles with a published precedent, kept apart from the historical R3_SECURITY_AWARE_V1.

Source (verified 2026-11-01, PDFs hashed in outputs/reward_reference_v1/<ts>/source_ledger.md):
Rigaki, Lukas, Catania & Garcia, "Out of the Cage: How Stochastic Parrots Win in Cyber Security Environments", ICAART 2024,
vol. 3, pp. 774-781, DOI 10.5220/0012391800003636, section 3.1, paragraph "Reward Function": three non-exclusive parts,
-1 for any step, +100 for reaching the goal (terminal), -50 when the defender detects the agent (terminal).
These are SIMULATION WEIGHTS with a research precedent, not measured costs and not a calibrated SOC.

Profiles
* `base` (ready): +100 goal, -1 per action actually taken; NO defender. Its environment (`ReferenceBaseEnv`) is a new
  environment profile, approved 2026-11-01: detection never happens, the alert level stays 0, nothing is blocked.
  Everything else is the V2.2 environment's: success probabilities, a failed action still uses one step, a failed
  non-retryable action is not offered again, horizon, graph and actions.
* `defender` (NOT READY): base + -50 when the defender ends the episode. RL-ADPath's detection model (alert threshold,
  per-action detection probabilities) is a project assumption, not NetSecGame's StochasticDefenderWithThreshold, so the
  profile is refused (`ProfileNotReady`). Proposed for later approval: detection beats a goal reached on the same step
  (arXiv:2308.12086 as fetched 2026-11-01, p.4 section 3.1: "the priority is given to the defender"; this sentence is not
  in the ICAART text), step total -51.

Project conventions (NOT stated verbatim in the paper): the step cost and the terminal reward add on the same step
(goal step +99, defender step -51; the paper calls the parts "non-exclusive"); a failed action costs only the step (the
arXiv version says the step reward is given regardless of success); no extra penalty for a dead end or for running out
of horizon; stopping without an action costs nothing; a computation timeout is `inconclusive`, never an MDP outcome.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from rladpath.domain.security_state import SecurityAwareState
from rladpath.domain.state import ADState
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import v22

SOURCE = 'Rigaki et al., ICAART 2024, DOI 10.5220/0012391800003636, sec. 3.1 "Reward Function"'
PROFILES = {
    'base': {'name': 'reward_reference_v1_base', 'status': 'ready', 'goal': 100.0, 'step': -1.0, 'defender_terminal': None,
             'source': SOURCE},
    'defender': {'name': 'reward_reference_v1_defender', 'status': 'not_ready', 'goal': 100.0, 'step': -1.0,
                 'defender_terminal': -50.0, 'source': SOURCE,
                 'blocked_reason': 'no verified defender model: RL-ADPath detection probabilities and alert threshold are project '
                                   'assumptions, not NetSecGame StochasticDefenderWithThreshold parameters'},
}


class ProfileNotReady(RuntimeError):
    """The profile exists but may not be used (missing verified parameters)."""


def profile(name, _allow_not_ready=False):
    if name not in PROFILES:
        raise ValueError(f'unknown reward_reference profile {name!r}')
    spec = PROFILES[name]
    if spec['status'] != 'ready' and not _allow_not_ready:
        raise ProfileNotReady(f"{spec['name']}: {spec['blocked_reason']}")
    return spec


def transition_reward(name, action_taken, reached_goal=False, defender_terminated=False, action_succeeded=True,
                      dead_end=False, horizon_exhausted=False, _allow_not_ready=False) -> Dict[str, float]:
    """Reward of one transition as a breakdown whose parts sum to `total`.

    `action_succeeded`, `dead_end` and `horizon_exhausted` are accepted so callers state them, and deliberately add nothing.
    `_allow_not_ready` exists only for the fixture arithmetic test of the blocked defender profile.
    """
    spec = profile(name, _allow_not_ready)
    if not action_taken and (reached_goal or defender_terminated):
        raise ValueError('a goal or a defender termination needs an action on that step')
    if defender_terminated and spec['defender_terminal'] is None:
        raise ValueError(f"{spec['name']} has no defender")
    step = spec['step'] if action_taken else 0.0
    defender = spec['defender_terminal'] if defender_terminated else 0.0
    goal = spec['goal'] if reached_goal and not defender_terminated else 0.0  # proposed: the defender has priority
    return {'goal': goal, 'step': step, 'defender': defender, 'total': goal + step + defender}


def timeout_result(stage, seconds):
    """A computation that ran out of time is not an MDP outcome: no reward, no terminal state, no failure."""
    return {'status': 'inconclusive', 'reason': 'computation_timeout', 'stage': stage, 'seconds': seconds,
            'reward': None, 'terminal': None}


class ReferenceBaseEnv(v22.SecurityAwareEnvV22):
    """V2.2 environment without a defender, rewarded by `reward_reference_v1_base`.

    The parent's reward_config / v3 settings are still validated at construction but never read for rewards: every
    method that returns a reward is overridden here (`outcome`, `abandon`, `sampled_transition`, `expected_transition`).
    """
    reward_profile = 'base'

    def detection_probability(self, action_id: str, alert_level: int) -> float:
        return 0.0

    def outcome_distribution(self, state, action_id) -> List[Tuple[float, bool, bool]]:
        p_s = self.get_action_params(action_id).success_probability
        return [(p_s, True, False), (1.0 - p_s, False, False)]

    def outcome(self, state: SecurityAwareState, action_id: str, success: bool, detected: bool
                ) -> Tuple[SecurityAwareState, float, bool, Dict[str, Any]]:
        if detected:
            raise ValueError('reward_reference_v1_base has no defender: detection cannot occur')
        elapsed = self.max_steps - state.ad_state.remaining_steps
        if success:
            next_ad = self.base_env.transition(state.ad_state, action_id, elapsed)[0]
            failed = state.failed_actions
        else:  # same as the V2.2 environment: the state does not change, one step is used
            next_ad = ADState(controlled_principals=state.ad_state.controlled_principals,
                              added_memberships=state.ad_state.added_memberships,
                              obtained_tickets=state.ad_state.obtained_tickets,
                              remaining_steps=max(0, state.ad_state.remaining_steps - 1))
            failed = state.failed_actions | {action_id}
        next_state = SecurityAwareState(ad_state=next_ad, alert_level=state.alert_level,
                                        remaining_risk_budget=state.remaining_risk_budget,
                                        failed_actions=frozenset(failed), observed_outcomes=frozenset())
        is_goal = self.base_env.is_goal(next_ad)
        horizon = not is_goal and next_ad.remaining_steps <= 0
        dead_end = not is_goal and not horizon and not self.legal_actions(next_state)
        breakdown = transition_reward(self.reward_profile, action_taken=True, reached_goal=is_goal, action_succeeded=success,
                                      dead_end=dead_end, horizon_exhausted=horizon)
        done = is_goal or horizon or dead_end
        terminal_reason = 'goal' if is_goal else 'horizon' if horizon else 'dead_end' if dead_end else None
        return next_state, breakdown['total'], done, {'is_goal': is_goal, 'success': success, 'detected': False, 'blocked': False,
                                                      'effort_cost': self.get_action_params(action_id).effort_cost,
                                                      'dead_end': dead_end, 'terminal_reason': terminal_reason,
                                                      'reward_breakdown': breakdown}

    def abandon(self, state: SecurityAwareState) -> Tuple[float, bool]:
        """Stopping without an action: no action, no step cost, no terminal penalty."""
        return transition_reward(self.reward_profile, action_taken=False)['total'], True

    def sampled_transition(self, state, action_id, rng):
        if action_id not in self.actions_dict or action_id not in self.legal_actions(state):
            raise ValueError(f'illegal action {action_id!r}: reward_reference_v1 gives no reward for it, the caller must not choose it')
        p_s = self.get_action_params(action_id).success_probability
        if hasattr(rng, 'draw_outcome'):
            u = rng.draw_outcome(self.max_steps - state.ad_state.remaining_steps, action_id, 'success')
        else:
            u = rng.random()
        return self.outcome(state, action_id, u < p_s, False)

    def expected_transition(self, state, action_id):
        raise NotImplementedError('reward_reference_v1 defines no expected-transition reward')


def make_reference_env(name, cfg, table, p_max, graph, actions, task):
    """Same dependency slice and action parameters as `v22.make_env22`; reward and defender from the profile."""
    profile(name)  # refuses a profile that is not ready
    mode = task.get('goal_mode', 'OBJECT_CONTROL')
    sliced = gt.dependency_slice(graph, actions, task['target'], mode)
    security, sensitivity = v22.resolve22(table, sliced)
    v3 = {k: cfg['env'][k] for k in ('alert_threshold', 'soc_block_penalty', 'abandon_uses_dead_end_penalty')}
    return ReferenceBaseEnv(graph, sliced, task['entry'], task['target'], task['horizon'], security, sensitivity, p_max,
                            goal_mode=mode, v3=v3, reward_config=dict(cfg['reward']))
