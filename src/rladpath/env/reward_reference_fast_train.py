"""Faster training environment for Q-learning on reward_reference_v1_base. Experimental, plan r4, 2026-11-02.

Approved by the user 2026-11-02 ("Chọn phương án làm plan r4 để tăng tốc train Q trước"). The pilot trains with
`v23.train(GoalFilteredEnv(env), ...)`; the trainer (locked `training/q_trainer.py`) only touches `initial_state`,
`max_steps`, `is_goal`, `legal_actions`, `decision_key` / `is_v3` and `sampled_transition(state, action, rng)`. Two of
those go through the locked `AttackPathEnv.transition`, which rescans the available actions of the current and the next AD
state only to fill its `info` (cache full at 10 000 states; ~1 600 actions per remaining-1 state at H = d* + 1):
* `GoalFilteredEnv.legal_actions` -> `can_reach` / `useful` call `base.transition(...)[0]` for every available action;
* `ReferenceBaseEnv.sampled_transition` -> `outcome(success=True)` calls `base.transition(...)[0]`.

`FastTrainEnv(env)` is `GoalFilteredEnv(env)` with exactly those calls replaced by `reward_reference_exact.successor_ad`
(equal to `transition(...)[0]` for an available action, tested); nothing else:
* `legal_actions`: GoalFilteredEnv.legal_actions line by line (same lists, same order, same `stats` counters), with
  `reward_reference_fast_eval.FastGoalFilter.can_reach` (tested equal to GoalFilteredEnv.can_reach) and `successor_ad`;
* `sampled_transition`: same legality check (unfiltered `env.legal_actions`), same success probability, the SAME single
  `rng.random()` draw (or `rng.draw_outcome(...)` when the rng has it), same `u < p` test, and the same
  (next_state, reward, done, info) as `ReferenceBaseEnv.outcome`, `info` dict included;
* every other attribute is the wrapped env's (decision_key, initial_state, max_steps, is_goal, outcome, ...).
No action is removed or added, the RNG is consumed identically, the Q-learning algorithm and its tie-breaks are untouched.
"""
from __future__ import annotations

from rladpath.domain.security_state import SecurityAwareState
from rladpath.domain.state import ADState
from rladpath.env import reward_reference as rr
from rladpath.env import reward_reference_exact as rx
from rladpath.env import reward_reference_fast_eval as fe


class FastTrainEnv:
    """Transparent proxy: `GoalFilteredEnv(env)` for the trainer, without the base env's info rescans."""

    def __init__(self, env):
        rx._check(env)
        if type(env).sampled_transition is not rr.ReferenceBaseEnv.sampled_transition:
            raise TypeError('FastTrainEnv replicates ReferenceBaseEnv.sampled_transition only')
        self._env = env
        self._filter = fe.FastGoalFilter(env)  # its can_reach (successor function, tested equal to GoalFilteredEnv's)
        self._useful = {}
        self.stats = {'calls': 0, 'filtered_calls': 0, 'offered': 0, 'original': 0}

    def __getattr__(self, name):
        return getattr(self._env, name)

    def legal_actions(self, state):
        """GoalFilteredEnv.legal_actions (same list, same order, same stats)."""
        legal = self._env.legal_actions(state)
        base = self._env.base_env
        if state.ad_state.remaining_steps <= 0 or base.is_goal(state.ad_state):
            return legal
        useful = self._useful.get(state.ad_state)
        if useful is None:  # as GoalFilteredEnv: over every base-available action, per AD state
            useful = self._useful[state.ad_state] = frozenset(
                a for a in base.get_available_actions(state.ad_state)
                if self._filter.can_reach(rx.successor_ad(base, state.ad_state, a)))
        kept = [a for a in legal if a in useful]
        self.stats['calls'] += 1
        self.stats['original'] += len(legal)
        if not kept:
            self.stats['offered'] += len(legal)
            return legal
        self.stats['filtered_calls'] += 1
        self.stats['offered'] += len(kept)
        return kept

    def sampled_transition(self, state, action_id, rng):
        """ReferenceBaseEnv.sampled_transition with the successor function (same rng draw, same 4-tuple)."""
        env = self._env
        if action_id not in env.actions_dict or action_id not in env.legal_actions(state):
            raise ValueError(f'illegal action {action_id!r}: reward_reference_v1 gives no reward for it, the caller must not choose it')
        p_s = env.get_action_params(action_id).success_probability
        if hasattr(rng, 'draw_outcome'):
            u = rng.draw_outcome(env.max_steps - state.ad_state.remaining_steps, action_id, 'success')
        else:
            u = rng.random()
        return outcome(env, state, action_id, u < p_s)


def outcome(env, state, action_id, success):
    """ReferenceBaseEnv.outcome(state, action_id, success, False) for a legal action, with its full info dict."""
    ad = state.ad_state
    if success:
        next_ad = rx.successor_ad(env.base_env, ad, action_id)
        failed = state.failed_actions
    else:
        next_ad = ADState(controlled_principals=ad.controlled_principals, added_memberships=ad.added_memberships,
                          obtained_tickets=ad.obtained_tickets, remaining_steps=max(0, ad.remaining_steps - 1))
        failed = state.failed_actions | {action_id}
    next_state = SecurityAwareState(ad_state=next_ad, alert_level=state.alert_level,
                                    remaining_risk_budget=state.remaining_risk_budget,
                                    failed_actions=frozenset(failed), observed_outcomes=frozenset())
    is_goal = env.base_env.is_goal(next_ad)
    horizon = not is_goal and next_ad.remaining_steps <= 0
    dead_end = not is_goal and not horizon and not env.legal_actions(next_state)
    breakdown = rr.transition_reward(env.reward_profile, action_taken=True, reached_goal=is_goal, action_succeeded=success,
                                     dead_end=dead_end, horizon_exhausted=horizon)
    done = is_goal or horizon or dead_end
    terminal_reason = 'goal' if is_goal else 'horizon' if horizon else 'dead_end' if dead_end else None
    return next_state, breakdown['total'], done, {'is_goal': is_goal, 'success': success, 'detected': False, 'blocked': False,
                                                  'effort_cost': env.get_action_params(action_id).effort_cost,
                                                  'dead_end': dead_end, 'terminal_reason': terminal_reason,
                                                  'reward_breakdown': breakdown}
