"""Seeded tabular Q-learning and separate, read-only greedy evaluation."""
import random
from typing import Optional, Dict, Any, List
from rladpath.policies.epsilon_greedy import (
    EpsilonGreedyPolicy,
    CountBasedExplorationPolicy,
    TypeBalancedExplorationPolicy,
)


class QLearningAgent:
    def __init__(
        self,
        env,
        alpha: float = 0.1,
        gamma: float = 0.9,
        ep_start: float = 1.0,
        ep_min: float = 0.05,
        ep_decay: float = 0.995,
        seed: int = 42,
        rng: Optional[random.Random] = None,
        exploration_strategy: str = 'epsilon_greedy',
        decay_mode: str = 'fixed',
        exploration_policy=None,
        reverse_episode_replay: bool = False,
    ):
        if not 0 < alpha <= 1 or not 0 <= gamma <= 1:
            raise ValueError('alpha must be in (0,1], gamma in [0,1]')
        if not 0 <= ep_min <= ep_start <= 1 or not 0 < ep_decay <= 1:
            raise ValueError('Invalid epsilon parameters')
        if exploration_strategy not in ('epsilon_greedy', 'count_based', 'type_balanced'):
            raise ValueError(f"Invalid exploration_strategy: '{exploration_strategy}'. Expected epsilon_greedy, count_based or type_balanced.")
        if decay_mode not in ('fixed', 'adaptive', 'discovery_guided'):
            raise ValueError(f"Invalid decay_mode: '{decay_mode}'. Must be 'fixed', 'adaptive', or 'discovery_guided'.")

        self.env = env
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon_start = ep_start
        self.epsilon = ep_start
        self.epsilon_min = ep_min
        self.epsilon_decay = ep_decay
        self.seed = seed
        self.rng = rng if rng is not None else random.Random(seed)
        self.exploration_strategy = exploration_strategy
        self.decay_mode = decay_mode
        if type(reverse_episode_replay) is not bool:
            raise ValueError('reverse_episode_replay must be boolean')
        self.reverse_episode_replay = reverse_episode_replay

        # Initialize exploration policy
        if exploration_policy is not None:
            self.policy = exploration_policy
        elif exploration_strategy == 'type_balanced':
            self.policy = TypeBalancedExplorationPolicy(
                action_types={aid:action['type'] for aid,action in env.actions_dict.items()},
                epsilon_start=ep_start,epsilon_min=ep_min,epsilon_decay=ep_decay,
                seed=seed,rng=self.rng,decay_mode=decay_mode)
        elif exploration_strategy == 'count_based':
            self.policy = CountBasedExplorationPolicy(
                epsilon_start=ep_start,
                epsilon_min=ep_min,
                epsilon_decay=ep_decay,
                seed=seed,
                rng=self.rng,
                decay_mode=decay_mode,
            )
        elif exploration_strategy == 'epsilon_greedy':
            self.policy = EpsilonGreedyPolicy(
                epsilon_start=ep_start,
                epsilon_min=ep_min,
                epsilon_decay=ep_decay,
                seed=seed,
                rng=self.rng,
                decay_mode=decay_mode,
            )

        self.q_table: Dict[Any, float] = {}
        self.history: List[Dict[str, Any]] = []
        self.visited_states = set()
        self.first_success_episode: Optional[int] = None
        self.total_noop_steps: int = 0
        self.environment_steps: int = 0
        self.online_q_updates: int = 0
        self.replay_q_updates: int = 0
        self.last_episode_transitions = {}

    def choose_action(self, state, available_actions, epsilon=None):
        return self.policy.select_action(state, available_actions, self.q_table, epsilon=epsilon)

    def _q_update(self, transition, *, replay=False):
        state, action = transition['state'], transition['action']
        current_q = self.q_table.get((state, action), 0.0)
        if transition['terminated'] or transition['truncated']:
            target_q = transition['reward']
        else:
            maximum = max((self.q_table.get((transition['next_state'], aid), 0.0)
                           for aid in transition['next_available']), default=0.0)
            target_q = transition['reward'] + self.gamma * maximum
        self.q_table[(state, action)] = current_q + self.alpha * (target_q-current_q)
        if replay:
            self.replay_q_updates += 1
        else:
            self.online_q_updates += 1

    def _reverse_episode_update(self, transitions):
        """One reverse Bellman pass over recorded transitions; no environment calls."""
        for transition in reversed(tuple(transitions)):
            self._q_update(transition, replay=True)

    def training_update_metadata(self):
        return {'reverse_episode_replay':self.reverse_episode_replay,
                'reverse_replay_passes':1 if self.reverse_episode_replay else 0,
                'environment_steps':self.environment_steps,
                'online_q_updates':self.online_q_updates,
                'replay_q_updates':self.replay_q_updates,
                'total_q_updates':self.online_q_updates+self.replay_q_updates}

    def train(self, num_episodes, *, step_observer=None):
        if num_episodes < 1:
            raise ValueError('num_episodes must be positive')
        for _ in range(num_episodes):
            state, info = self.env.reset()
            self.visited_states.add(state)
            total, length = 0.0, 0
            ep_noops = 0
            ep_random = 0
            ep_exploit = 0
            states_before_ep = len(self.visited_states)
            episode_transitions = []
            success = info['reached_target']
            reason = 'goal' if success else 'dead_end' if info['dead_end'] else 'ongoing'
            if info['dead_end']:
                total = self.env.DEAD_END_PENALTY
            while not success and reason == 'ongoing':
                available = self.env.get_available_actions()
                action = self.choose_action(state, available)
                if self.policy.last_choice_was_random:
                    ep_random += 1
                else:
                    ep_exploit += 1

                next_state, reward, terminated, truncated, step_info = self.env.step(action)
                self.environment_steps += 1
                if next_state == state:
                    ep_noops += 1
                    self.total_noop_steps += 1
                self.visited_states.add(next_state)

                total += reward
                length += 1
                # Cache the legal set already needed online. Replay stays pure and
                # does not call env.step or mutate environment caches/state.
                next_available = (() if terminated or truncated
                                  else tuple(self.env.get_available_actions()))
                transition = {'state':state,'action':action,'reward':reward,
                              'next_state':next_state,'terminated':terminated,
                              'truncated':truncated,'next_available':next_available}
                episode_transitions.append(transition)
                if step_observer is not None:
                    step_observer(episode=len(self.history)+1, step=length, state=state,
                                  action=action, next_state=next_state, available=tuple(available),
                                  reward=reward, random_choice=self.policy.last_choice_was_random)
                self._q_update(transition)

                success = step_info['reached_target']
                self.policy.record_step(state, action, next_state, reached_goal=success)
                state = next_state
                reason = step_info['termination_reason']
                if terminated or truncated:
                    break

            self.last_episode_transitions = {
                (row['state'],row['action']):row for row in episode_transitions}
            if self.reverse_episode_replay:
                self._reverse_episode_update(episode_transitions)

            if success and self.first_success_episode is None:
                self.first_success_episode = len(self.history) + 1

            new_discovered = len(self.visited_states) - states_before_ep
            self.policy.end_episode(new_states_discovered=new_discovered)
            self.epsilon = self.policy.epsilon
            self.history.append({
                'episode': len(self.history) + 1,
                'episode_return': total,
                'episode_length': length,
                'success': bool(success),
                'epsilon': self.epsilon,
                'termination_reason': reason,
                'noop_count': ep_noops,
                'random_choices': ep_random,
                'exploit_choices': ep_exploit,
                'unique_states_cumulative': len(self.visited_states),
            })
        return self.history

    def evaluate(self, max_steps=None):
        # Use the same pure transition as the planners; preserve the training environment.
        limit = self.env.max_steps if max_steps is None else min(max_steps, self.env.max_steps)
        if limit < 1:
            raise ValueError('evaluation max_steps must be positive')
        state = self.env.initial_state() if hasattr(self.env, 'initial_state') else frozenset({self.env.entry_node})
        visited, path, total = {state}, [], 0.0
        reason = 'goal' if self.env.is_goal(state) else 'ongoing'
        for depth in range(limit):
            if reason != 'ongoing':
                break
            available = self.env.get_available_actions(state)
            if not available:
                reason = 'dead_end'
                total += self.env.DEAD_END_PENALTY
                break
            action = self.choose_action(state, available, epsilon=0)
            next_state, reward, terminated, truncated, info = self.env.transition(state, action, depth)
            total += reward
            path.append(info)
            reason = info['termination_reason']
            if terminated or truncated:
                state = next_state
                break
            if next_state in visited:
                reason = 'loop_detected'
                state = next_state
                break
            visited.add(next_state)
            state = next_state
        if reason == 'ongoing':
            reason = 'max_steps'
        return {
            'success': self.env.is_goal(state),
            'termination_reason': reason,
            'total_reward': total,
            'path_length': len(path),
            'actions': path,
            'evaluation_epsilon': 0.0,
        }
