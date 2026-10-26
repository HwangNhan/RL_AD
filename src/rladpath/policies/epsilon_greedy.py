"""Exploration policies and schedules for Tabular Q-learning.

Provides standard epsilon-greedy, count-based visit-frequency preference,
and adaptive discovery-guided decay schedules.
"""
import random
from typing import Dict, List, Any, Optional, Tuple, Set


class EpsilonGreedyPolicy:
    """Standard epsilon-greedy exploration policy with fixed geometric decay."""

    def __init__(
        self,
        epsilon_start: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay: float = 0.985,
        seed: int = 42,
        rng: Optional[random.Random] = None,
        decay_mode: str = 'fixed',
    ):
        if not 0 <= epsilon_start <= 1 or not 0 <= epsilon_min <= 1:
            raise ValueError('Invalid epsilon bounds: must be in [0, 1]')
        if epsilon_min > epsilon_start:
            epsilon_min = epsilon_start
        if not 0 < epsilon_decay <= 1:
            raise ValueError('epsilon_decay must be in (0, 1]')
        if decay_mode not in ('fixed', 'adaptive', 'discovery_guided'):
            raise ValueError(f'Unsupported decay_mode: {decay_mode}')

        self.epsilon_start = epsilon_start
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.epsilon = epsilon_start
        self.decay_mode = decay_mode
        self.seed = seed
        self.rng = rng if rng is not None else random.Random(seed)
        
        # Diagnostics
        self.random_selections = 0
        self.exploit_selections = 0
        self.last_choice_was_random = False
        self.has_reached_goal = False

    def select_action(
        self,
        state: Any,
        available_actions: List[str],
        q_table: Dict[Tuple[Any, str], float],
        epsilon: Optional[float] = None
    ) -> Optional[str]:
        if not available_actions:
            return None
        available = sorted(available_actions)
        curr_eps = self.epsilon if epsilon is None else epsilon

        if curr_eps > 0 and self.rng.random() < curr_eps:
            self.random_selections += 1
            self.last_choice_was_random = True
            return self._explore(state, available)
        
        self.exploit_selections += 1
        self.last_choice_was_random = False
        return self._exploit(state, available, q_table, is_eval=(curr_eps == 0))

    def _explore(self, state: Any, available: List[str]) -> str:
        """Uniform random exploration across available actions."""
        return self.rng.choice(available)

    def _exploit(
        self,
        state: Any,
        available: List[str],
        q_table: Dict[Tuple[Any, str], float],
        is_eval: bool = False
    ) -> str:
        """Greedy exploitation of maximum Q-value."""
        maximum = max(q_table.get((state, a), 0.0) for a in available)
        best = [a for a in available if q_table.get((state, a), 0.0) == maximum]
        return best[0] if is_eval else self.rng.choice(best)

    def record_step(self, state: Any, action: str, next_state: Any, reached_goal: bool = False):
        """Hook to record transition observations."""
        if reached_goal:
            self.has_reached_goal = True

    def end_episode(self, new_states_discovered: int = 0):
        """Update epsilon according to configured schedule."""
        if self.decay_mode == 'adaptive':
            # Hold exploration high until goal is first reached, then decay quickly
            if self.has_reached_goal:
                self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)
            else:
                self.epsilon = max(0.5, self.epsilon * 0.999)
        elif self.decay_mode == 'discovery_guided':
            # Decay faster if new states are being discovered, slower if stagnating
            decay = self.epsilon_decay if new_states_discovered > 0 else 0.999
            self.epsilon = max(self.epsilon_min, self.epsilon * decay)
        else:
            self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    @property
    def random_ratio(self) -> float:
        total = self.random_selections + self.exploit_selections
        return self.random_selections / total if total > 0 else 0.0


class TypeBalancedExplorationPolicy(EpsilonGreedyPolicy):
    """Uniform legal type, then uniform legal action within that type.

    Only exploration differs. No target, state, SID or reference-path preference.
    Each legal action has probability 1 / (number of legal types * type size)
    conditional on exploring.
    """
    def __init__(self, *, action_types, **kwargs):
        super().__init__(**kwargs)
        self.action_types = dict(action_types)

    def _explore(self, state, available):
        groups = {}
        for aid in available:
            groups.setdefault(self.action_types[aid], []).append(aid)
        chosen_type = self.rng.choice(sorted(groups))
        return self.rng.choice(groups[chosen_type])


class CountBasedExplorationPolicy(EpsilonGreedyPolicy):
    """Count-based exploration policy prioritizing least-visited (s, a) pairs.
    
    When exploring, filters actions with the minimum visit count N(s, a).
    When exploiting, resolves Q-value ties in favor of least-visited actions.
    """

    def __init__(
        self,
        epsilon_start: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay: float = 0.985,
        seed: int = 42,
        rng: Optional[random.Random] = None,
        decay_mode: str = 'fixed',
    ):
        super().__init__(
            epsilon_start=epsilon_start,
            epsilon_min=epsilon_min,
            epsilon_decay=epsilon_decay,
            seed=seed,
            rng=rng,
            decay_mode=decay_mode,
        )
        self.action_counts: Dict[Tuple[Any, str], int] = {}

    def get_visit_count(self, state: Any, action: str) -> int:
        return self.action_counts.get((state, action), 0)

    def _explore(self, state: Any, available: List[str]) -> str:
        """Prioritizes actions with minimum visit count N(s, a)."""
        min_v = min(self.get_visit_count(state, a) for a in available)
        candidates = [a for a in available if self.get_visit_count(state, a) == min_v]
        return self.rng.choice(candidates)

    def _exploit(
        self,
        state: Any,
        available: List[str],
        q_table: Dict[Tuple[Any, str], float],
        is_eval: bool = False
    ) -> str:
        """Greedy exploitation with visit-count tie-breaking."""
        maximum = max(q_table.get((state, a), 0.0) for a in available)
        best = [a for a in available if q_table.get((state, a), 0.0) == maximum]
        if len(best) > 1 and not is_eval:
            min_v = min(self.get_visit_count(state, a) for a in best)
            candidates = [a for a in best if self.get_visit_count(state, a) == min_v]
            return self.rng.choice(candidates)
        return best[0] if is_eval else self.rng.choice(best)

    def record_step(self, state: Any, action: str, next_state: Any, reached_goal: bool = False):
        super().record_step(state, action, next_state, reached_goal)
        pair = (state, action)
        self.action_counts[pair] = self.action_counts.get(pair, 0) + 1
