"""Gymnasium environment for Active Directory Attack Path Discovery."""

from __future__ import annotations

from typing import Any

import gymnasium as gym
import networkx as nx
import numpy as np


class ADPathEnv(gym.Env):
    """Gymnasium environment simulating an attack path in Active Directory."""

    metadata = {}

    def __init__(
        self,
        graph: nx.MultiDiGraph,
        start_node: str = "U_NHAN",
        target_node: str = "G_DOMAIN_ADMINS",
        max_steps: int = 10,
    ) -> None:
        """Initialize the ADPathEnv.

        Args:
            graph: The networkx MultiDiGraph representing the AD network.
            start_node: ID of the starting node.
            target_node: ID of the target node.
            max_steps: Maximum number of steps per episode.

        Raises:
            ValueError: If nodes are missing, max_steps <= 0, graph is empty,
                or target node is not marked as a target.
        """
        super().__init__()

        # --- Validation ---
        if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
            raise ValueError("Graph must have at least one node and one edge.")
        if start_node not in graph:
            raise ValueError(f"Start node '{start_node}' not found in graph.")
        if target_node not in graph:
            raise ValueError(f"Target node '{target_node}' not found in graph.")
        if not graph.nodes[target_node].get("is_target", False):
            raise ValueError(f"Target node '{target_node}' must have is_target=True.")
        if (
            isinstance(max_steps, bool)
            or not isinstance(max_steps, int)
            or max_steps <= 0
        ):
            raise ValueError("max_steps must be a positive integer.")

        self.graph = graph
        self.start_node = start_node
        self.target_node = target_node
        self.max_steps = max_steps

        # --- Mappings ---
        # Sort nodes and edges for stable indexing
        sorted_nodes = sorted(list(graph.nodes()))
        self.node_to_index = {n: i for i, n in enumerate(sorted_nodes)}
        self.index_to_node = {i: n for i, n in enumerate(sorted_nodes)}

        # Edge structure: (u, v, key, data)
        # We need the 'key' (which is edge_id in our toy graph)
        sorted_edges = sorted(
            list(graph.edges(keys=True, data=True)),
            key=lambda e: e[2]  # Sort by edge key (edge_id)
        )
        
        self.edge_to_action = {e[2]: i for i, e in enumerate(sorted_edges)}
        self.action_to_edge = {
            i: {
                "source": e[0],
                "target": e[1],
                "edge_id": e[2],
                **e[3]
            }
            for i, e in enumerate(sorted_edges)
        }

        # --- Spaces ---
        self.observation_space = gym.spaces.Discrete(graph.number_of_nodes())
        self.action_space = gym.spaces.Discrete(graph.number_of_edges())

        # --- State variables ---
        self.current_node: str = start_node
        self.step_count: int = 0
        self.total_cost: float = 0.0
        self.total_risk: float = 0.0
        self.path: list[str] = [start_node]
        self.termination_reason: str | None = None
        self._episode_ended: bool = False

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Reset the environment to the starting state."""
        super().reset(seed=seed, options=options)

        self.current_node = self.start_node
        self.step_count = 0
        self.total_cost = 0.0
        self.total_risk = 0.0
        self.path = [self.start_node]
        self.termination_reason = None
        self._episode_ended = False

        obs = self.node_to_index[self.current_node]
        info = self._get_info()

        return obs, info

    def step(self, action: int) -> tuple[int, float, bool, bool, dict[str, Any]]:
        """Take a step in the environment."""
        if self._episode_ended:
            raise RuntimeError("Cannot call step() after episode has ended. Call reset().")

        # Validate action bounds
        if not self.action_space.contains(action):
            raise ValueError(f"Action {action} is out of bounds for action_space.")

        self.step_count += 1
        valid_actions = self.get_valid_actions()

        if action not in valid_actions:
            # Invalid action
            terminated = False
            truncated = self.step_count >= self.max_steps
            if truncated:
                reward = -20.0
                self.termination_reason = "max_steps"
                self._episode_ended = True
            else:
                reward = -10.0
            
            obs = self.node_to_index[self.current_node]
            info = self._get_info()
            return obs, reward, terminated, truncated, info

        # Valid action
        edge_data = self.action_to_edge[action]
        next_node = edge_data["target"]
        
        self.current_node = next_node
        self.path.append(next_node)
        self.total_cost += float(edge_data.get("cost", 0.0))
        self.total_risk += float(edge_data.get("risk", 0.0))

        # Check termination conditions
        if next_node == self.target_node:
            reward = 100.0
            terminated = True
            truncated = False
            self.termination_reason = "target_reached"
            self._episode_ended = True
        elif self.graph.out_degree(next_node) == 0:
            reward = -20.0
            terminated = True
            truncated = False
            self.termination_reason = "dead_end"
            self._episode_ended = True
        elif self.step_count >= self.max_steps:
            reward = -20.0
            terminated = False
            truncated = True
            self.termination_reason = "max_steps"
            self._episode_ended = True
        else:
            reward = -1.0
            terminated = False
            truncated = False

        obs = self.node_to_index[self.current_node]
        info = self._get_info()

        return obs, reward, terminated, truncated, info

    def get_valid_actions(self) -> list[int]:
        """Get a list of valid action indices from the current node."""
        valid_actions = []
        for _, _, key in self.graph.out_edges(self.current_node, keys=True):
            if key in self.edge_to_action:
                valid_actions.append(self.edge_to_action[key])
        return sorted(valid_actions)

    def get_action_mask(self) -> np.ndarray:
        """Get a boolean mask of valid actions.
        
        Returns:
            np.ndarray of shape (action_space.n,) with dtype np.int8.
            1 indicates valid, 0 indicates invalid.
        """
        mask = np.zeros(self.action_space.n, dtype=np.int8)
        valid_actions = self.get_valid_actions()
        mask[valid_actions] = 1
        return mask

    def _get_info(self) -> dict[str, Any]:
        """Compile the info dictionary for reset and step."""
        return {
            "node_id": self.current_node,
            "node_name": self.graph.nodes[self.current_node].get("name", self.current_node),
            "target_id": self.target_node,
            "path": list(self.path),
            "step_count": self.step_count,
            "total_cost": self.total_cost,
            "total_risk": self.total_risk,
            "action_mask": self.get_action_mask(),
            "valid_actions": self.get_valid_actions(),
            "termination_reason": self.termination_reason,
        }
