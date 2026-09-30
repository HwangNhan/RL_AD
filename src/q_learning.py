"""Tabular Q-Learning implementation for ADPathEnv."""

import csv
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import gymnasium as gym
import numpy as np


class QLearningAgent:
    """Tabular Q-Learning agent."""

    def __init__(
        self,
        action_space_size: int,
        alpha: float = 0.1,
        gamma: float = 0.95,
        epsilon: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay: float = 0.995,
        seed: int = 42,
    ) -> None:
        """Initialize the Q-Learning agent.

        Args:
            action_space_size: Number of possible actions.
            alpha: Learning rate.
            gamma: Discount factor.
            epsilon: Initial exploration rate.
            epsilon_min: Minimum exploration rate.
            epsilon_decay: Decay rate for epsilon.
            seed: Random seed.
        """
        if not isinstance(action_space_size, (int, np.integer)) or action_space_size <= 0:
            raise ValueError("action_space_size must be a positive integer.")
        if not (0 < alpha <= 1):
            raise ValueError("alpha must be in (0, 1].")
        if not (0 <= gamma <= 1):
            raise ValueError("gamma must be in [0, 1].")
        if not (0 <= epsilon <= 1):
            raise ValueError("epsilon must be in [0, 1].")
        if not (0 <= epsilon_min <= 1):
            raise ValueError("epsilon_min must be in [0, 1].")
        if epsilon_min > epsilon:
            raise ValueError("epsilon_min cannot be greater than epsilon.")
        if not (0 < epsilon_decay <= 1):
            raise ValueError("epsilon_decay must be in (0, 1].")
        if not isinstance(seed, (int, np.integer)):
            raise ValueError("seed must be an integer.")

        self.action_space_size = action_space_size
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.seed = seed

        self.rng = np.random.default_rng(seed)
        self.q_table: dict[tuple[int, int], float] = defaultdict(float)

    def get_q_value(self, state: int, action: int) -> float:
        """Get the Q-value for a state-action pair."""
        return float(self.q_table.get((state, action), 0.0))

    def set_q_value(self, state: int, action: int, value: float) -> None:
        """Set the Q-value for a state-action pair."""
        self.q_table[(state, action)] = value

    def best_action(self, state: int, valid_actions: list[int]) -> int:
        """Find the best action among valid actions, breaking ties randomly."""
        if not valid_actions:
            raise ValueError("No valid actions provided.")
            
        max_q = float("-inf")
        best_acts = []
        for a in valid_actions:
            q = self.get_q_value(state, a)
            if q > max_q:
                max_q = q
                best_acts = [a]
            elif q == max_q:
                best_acts.append(a)
                
        return int(self.rng.choice(best_acts))

    def select_action(self, state: int, valid_actions: list[int], training: bool = True) -> int:
        """Select an action using epsilon-greedy policy."""
        if not valid_actions:
            raise ValueError("Cannot select action from empty valid_actions.")
            
        if training and self.rng.random() < self.epsilon:
            return int(self.rng.choice(valid_actions))
        return self.best_action(state, valid_actions)

    def update(
        self,
        state: int,
        action: int,
        reward: float,
        next_state: int,
        next_valid_actions: list[int],
        terminated: bool,
        truncated: bool,
    ) -> float:
        """Perform Bellman update and return the new Q-value."""
        current_q = self.get_q_value(state, action)
        
        if terminated or truncated or not next_valid_actions:
            max_next_q = 0.0
        else:
            max_next_q = max(self.get_q_value(next_state, a) for a in next_valid_actions)
            
        new_q = current_q + self.alpha * (reward + self.gamma * max_next_q - current_q)
        self.set_q_value(state, action, new_q)
        return new_q

    def decay_epsilon(self) -> float:
        """Decay epsilon."""
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)
        return self.epsilon

    def save(
        self,
        filepath: str | Path,
        index_to_node: dict[int, str],
        action_to_edge: dict[int, dict[str, Any]],
        dataset_path: str = "",
        dataset_sha256: str = "",
    ) -> None:
        """Save Q-table to a JSON file."""
        q_values = []
        for (s, a), v in sorted(self.q_table.items()):
            if v != 0.0:
                q_values.append({
                    "state_id": index_to_node[s],
                    "edge_id": action_to_edge[a]["edge_id"],
                    "value": v
                })
                
        data = {
            "schema_version": "1.0",
            "dataset_path": dataset_path,
            "dataset_sha256": dataset_sha256,
            "agent": {
                "action_space_size": int(self.action_space_size),
                "alpha": self.alpha,
                "gamma": self.gamma,
                "epsilon": float(self.epsilon),
                "epsilon_min": float(self.epsilon_min),
                "epsilon_decay": float(self.epsilon_decay),
                "seed": int(self.seed)
            },
            "node_mapping": index_to_node,
            "action_mapping": {a: d["edge_id"] for a, d in action_to_edge.items()},
            "q_values": q_values,
        }
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    @classmethod
    def from_json(
        cls,
        filepath: str | Path,
        node_to_index: dict[str, int],
        edge_to_action: dict[str, int],
        expected_dataset_sha256: str | None = None,
    ) -> "QLearningAgent":
        """Load Q-table from a JSON file and return a new QLearningAgent."""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        if data.get("schema_version") != "1.0":
            raise ValueError("Invalid or unsupported schema version.")
            
        if expected_dataset_sha256 and data.get("dataset_sha256") != expected_dataset_sha256:
            raise ValueError("Dataset SHA-256 mismatch.")
            
        agent_conf = data.get("agent", {})
        agent = cls(
            action_space_size=agent_conf.get("action_space_size", len(edge_to_action)),
            alpha=agent_conf.get("alpha", 0.1),
            gamma=agent_conf.get("gamma", 0.95),
            epsilon=agent_conf.get("epsilon", 1.0),
            epsilon_min=agent_conf.get("epsilon_min", 0.05),
            epsilon_decay=agent_conf.get("epsilon_decay", 0.995),
            seed=agent_conf.get("seed", 42),
        )
        
        # Validate mappings match exactly
        file_node_mapping = data.get("node_mapping", {})
        file_action_mapping = data.get("action_mapping", {})
        
        if len(file_node_mapping) != len(node_to_index):
            raise ValueError("Node mapping size mismatch.")
        if len(file_action_mapping) != len(edge_to_action):
            raise ValueError("Action mapping size mismatch.")
            
        # Reconstruct table
        for item in data.get("q_values", []):
            s_idx = node_to_index.get(item["state_id"])
            a_idx = edge_to_action.get(item["edge_id"])
            if s_idx is None or a_idx is None:
                raise ValueError(f"State '{item['state_id']}' or Edge '{item['edge_id']}' not found in current environment mapping.")
            agent.q_table[(s_idx, a_idx)] = float(item["value"])
            
        return agent


def train_q_learning(
    env: gym.Env,
    agent: QLearningAgent,
    episodes: int,
    metrics_path: str | Path | None = None,
) -> tuple[QLearningAgent, list[dict[str, Any]]]:
    """Train the Q-Learning agent."""
    if not isinstance(episodes, int) or isinstance(episodes, bool) or episodes <= 0:
        raise ValueError("episodes must be a positive integer")
        
    history = []
    
    for episode in range(1, episodes + 1):
        # We don't seed env on every step to allow full stochasticity if any,
        # but env logic here is deterministic except for starting state. 
        # For full reproducibility as requested:
        obs, info = env.reset(seed=agent.seed + episode)
        
        done = False
        episode_reward = 0.0
        
        while not done:
            valid_actions = info["valid_actions"]
            if not valid_actions:
                break
                
            action = agent.select_action(obs, valid_actions, training=True)
            next_obs, reward, terminated, truncated, next_info = env.step(action)
            
            agent.update(
                state=obs,
                action=action,
                reward=reward,
                next_state=next_obs,
                next_valid_actions=next_info["valid_actions"],
                terminated=terminated,
                truncated=truncated,
            )
            
            episode_reward += reward
            obs = next_obs
            info = next_info
            done = terminated or truncated
            
        epsilon_used = agent.epsilon
        agent.decay_epsilon()
        
        success = info["termination_reason"] == "target_reached"
        metrics = {
            "episode": episode,
            "success": success,
            "steps": info["step_count"],
            "total_reward": episode_reward,
            "total_cost": info["total_cost"],
            "total_risk": info["total_risk"],
            "epsilon_used": epsilon_used,
            "epsilon_after_decay": agent.epsilon,
            "termination_reason": info["termination_reason"],
            "path": info["path"],
        }
        history.append(metrics)
        
    if metrics_path:
        # Write CSV
        keys = ["episode", "success", "steps", "total_reward", "total_cost", 
                "total_risk", "epsilon_used", "epsilon_after_decay", "termination_reason", "path"]
        with open(metrics_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for row in history:
                row_copy = dict(row)
                row_copy["path"] = "->".join(row_copy["path"])
                writer.writerow(row_copy)
                
    return agent, history


def evaluate_greedy_policy(
    env: gym.Env,
    agent: QLearningAgent,
    seed: int = 42,
) -> dict[str, Any]:
    """Evaluate the agent using a greedy policy (no exploration)."""
    obs, info = env.reset(seed=seed)
    done = False
    episode_reward = 0.0
    
    while not done:
        valid_actions = info["valid_actions"]
        if not valid_actions:
            break
            
        action = agent.select_action(obs, valid_actions, training=False)
        obs, reward, terminated, truncated, info = env.step(action)
        episode_reward += reward
        done = terminated or truncated
        
    success = info["termination_reason"] == "target_reached"
    return {
        "success": success,
        "path": info["path"],
        "steps": info["step_count"],
        "total_reward": episode_reward,
        "total_cost": info["total_cost"],
        "total_risk": info["total_risk"],
        "termination_reason": info["termination_reason"],
    }
