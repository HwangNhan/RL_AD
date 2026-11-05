"""Training-only action elimination for large AD action spaces (R3).

On an ad_r3 task the first state has 78 legal actions and a uniformly random policy reaches the goal with probability 1.0e-6 (measured,
outputs/review3/training/EXPLORATION_PROBE.md), so epsilon-greedy / count-based Q-learning sees no reward for ~10^6 episodes.

`GoalFilteredEnv` wraps a security-aware environment and, ONLY in what the learner is offered (`legal_actions`), drops an action
when even its successful outcome leads to an AD state from which no sequence of successful actions reaches the goal within the
remaining steps. The test uses the graph structure only (the same knowledge the planners have): no probability, no reward, no DP.
* In a state where no legal action can still reach the goal, nothing is dropped, so the filtered list is empty exactly when the
  original one is (dead-end handling is unchanged).
* Transitions, rewards and terminal conditions are the wrapped environment's own; evaluation is done on the UNWRAPPED environment
  against its exact DP, so any cost of the filter shows up in Q/DP.
* Failed non-retryable actions are ignored by the reachability test (over-approximation): it can keep a useless action, never drop
  a useful one.
Literature: action elimination in tabular RL (Even-Dar, Mannor & Mansour, JMLR 7, 2006); environment-signalled elimination in large
action spaces (Zahavy et al., NeurIPS 2018); invalid-action masking (Huang & Ontanon, FLAIRS 2022).
"""
from __future__ import annotations


class GoalFilteredEnv:
    """Transparent proxy: everything is the wrapped env's except `legal_actions`."""

    def __init__(self, env):
        self._env = env
        self._reach = {}
        self._useful = {}  # ad_state -> frozenset of base-available actions whose success can still reach the goal
        self.stats = {'calls': 0, 'filtered_calls': 0, 'offered': 0, 'original': 0}

    def __getattr__(self, name):
        return getattr(self._env, name)

    def can_reach(self, ad_state):
        """True if successful actions alone can reach the goal from `ad_state` within its remaining steps."""
        cached = self._reach.get(ad_state)
        if cached is not None:
            return cached
        base = self._env.base_env
        if base.is_goal(ad_state):
            result = True
        elif ad_state.remaining_steps <= 0:
            result = False
        else:
            elapsed = base.max_steps - ad_state.remaining_steps
            result = any(self.can_reach(base.transition(ad_state, a, elapsed)[0]) for a in base.get_available_actions(ad_state))
        self._reach[ad_state] = result
        return result

    def useful(self, state, action_id):
        base = self._env.base_env
        elapsed = base.max_steps - state.ad_state.remaining_steps
        return self.can_reach(base.transition(state.ad_state, action_id, elapsed)[0])

    def legal_actions(self, state):
        legal = self._env.legal_actions(state)
        if state.ad_state.remaining_steps <= 0 or self._env.base_env.is_goal(state.ad_state):
            return legal  # terminal state (the trainer still asks): the wrapped env's answer, unchanged
        useful = self._useful.get(state.ad_state)
        if useful is None:  # depends only on the AD state; the learner revisits the same states many times
            # over every base-available action, not `legal`: `legal` already lacks this episode's failed non-retryable actions
            available = self._env.base_env.get_available_actions(state.ad_state)
            useful = self._useful[state.ad_state] = frozenset(a for a in available if self.useful(state, a))
        kept = [a for a in legal if a in useful]
        self.stats['calls'] += 1
        self.stats['original'] += len(legal)
        if not kept:
            self.stats['offered'] += len(legal)
            return legal
        self.stats['filtered_calls'] += 1
        self.stats['offered'] += len(kept)
        return kept
