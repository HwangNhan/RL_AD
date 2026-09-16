"""Synthetic AD attack-path MDP. Install: python -m pip install gymnasium numpy.

Techniques are abstract graph transitions, not executable network operations.
Observations expose the full attacker state and edge availability. The external
time limit truncates at max_steps; invalid actions consume a turn, not AD state.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, Enum
import json
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import gymnasium as gym
from gymnasium import spaces
import numpy as np

DEFAULT_GRAPH_PATH = Path(__file__).resolve().parent / "datasets" / "ad_graph_synthetic.json"


class Privilege(IntEnum):
    """Ordered privilege levels used by the synthetic model."""

    GUEST = 0
    USER = 1
    LOCAL_ADMIN = 2
    SYSTEM = 3
    DOMAIN_ADMIN = 4


class Credential(str, Enum):
    """Symbolic credentials; these contain no real secrets."""

    DOMAIN_USER_HASH = "domain_user_hash"
    KERBEROS_TGT = "kerberos_tgt"
    NTLM_HASH_ADMIN = "ntlm_hash_admin"
    REPLICATION_RIGHTS = "replication_rights"


@dataclass(frozen=True)
class ADAction:
    """Prerequisites and explicit effects of one abstract technique.

    Detection ends the episode before effects, with reward -100. By default
    detection is disabled. Privilege gains never downgrade existing access.
    """

    source_node: str
    target_node: str
    technique_name: str
    req_privilege: Privilege = Privilege.GUEST
    req_credentials: frozenset[Credential] = field(default_factory=frozenset)
    granted_privilege: Privilege = Privilege.USER
    granted_credentials: frozenset[Credential] = field(default_factory=frozenset)
    detection_probability: float = 0.0
    exploitability_score: float = 0.0
    mitre_id: str = "UNMAPPED"

    @property
    def detection_prob(self) -> float:
        """Dataset-facing alias; preserve the existing Python constructor API."""
        return self.detection_probability

    def __post_init__(self) -> None:
        """Normalize immutable credentials and validate action parameters."""
        if not all((self.source_node, self.target_node, self.technique_name)):
            raise ValueError("Node and technique names must be nonempty")
        object.__setattr__(self, "req_privilege", Privilege(self.req_privilege))
        object.__setattr__(self, "granted_privilege", Privilege(self.granted_privilege))
        for name in ("req_credentials", "granted_credentials"):
            object.__setattr__(self, name, frozenset(Credential(c) for c in getattr(self, name)))
        for field_name in ("detection_probability", "exploitability_score"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
                raise ValueError(f"{field_name} must be numeric in [0, 1]")
        if not isinstance(self.mitre_id, str) or not self.mitre_id.strip():
            raise ValueError("mitre_id must be a nonempty string")


@dataclass
class ADState:
    """Attacker position, persistent checkpoints, privileges and credentials."""

    current_node: str
    controlled_nodes: Set[str] = field(default_factory=set)
    node_privileges: Dict[str, int] = field(default_factory=dict)
    credentials_held: Set[Credential] = field(default_factory=set)


class ADActionManager:
    """Stable action IDs and mutable defender-controlled edge availability.

    Blocking a (source, target) pair blocks every technique on that pair.
    """

    def __init__(self, actions: List[ADAction],
                 active_edges: Set[Tuple[str, str]] | None = None,
                 *, entry_node: str, target_node: str) -> None:
        """Store action ordering and the initial edge configuration."""
        if not actions:
            raise ValueError("At least one action is required")
        self.actions = tuple(actions)
        self.entry_node = entry_node
        self.target_node = target_node
        all_edges = {(a.source_node, a.target_node) for a in actions}
        self.active_edges = set(all_edges if active_edges is None else active_edges)
        if not self.active_edges <= all_edges:
            raise ValueError("active_edges contains unknown edges")
        self.initial_active_edges = frozenset(self.active_edges)

    def check_prerequisite(self, state: ADState, action: ADAction) -> bool:
        """Require prerequisites plus a new node, higher privilege or credential."""
        return (
            (action.source_node, action.target_node) in self.active_edges
            and (action.source_node in state.controlled_nodes
                 or action.source_node == state.current_node)
            and state.node_privileges.get(action.source_node, Privilege.GUEST)
            >= action.req_privilege
            and action.req_credentials <= state.credentials_held
            and (action.target_node not in state.controlled_nodes
                 or action.granted_privilege > state.node_privileges.get(action.target_node, Privilege.GUEST)
                 or bool(action.granted_credentials - state.credentials_held))
        )

    def get_action_mask(self, state: ADState) -> np.ndarray:
        """Return one independent int8 mask entry per action."""
        return np.array([self.check_prerequisite(state, a) for a in self.actions],
                        dtype=np.int8)


def load_graph_from_json(json_path: str) -> ADActionManager:
    """Load UTF-8 JSON; array order defines stable action IDs.

    Required action fields mirror ADAction, except detection_prob maps to
    detection_probability. Privileges use enum names, credentials enum values.
    Optional active_edges is a list of [source, target]; omission enables all
    edges, while an empty list deliberately represents an initial deadlock.
    Relative paths are resolved against the caller's working directory.
    """
    def name(value: Any) -> str:
        """Validate a nonempty identifier."""
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Expected a nonempty string")
        return value

    def credentials(value: Any) -> frozenset[Credential]:
        """Validate a JSON array of credential values."""
        if not isinstance(value, list):
            raise ValueError("Credentials must be arrays")
        return frozenset(Credential(name(c)) for c in value)

    try:
        with Path(json_path).open(encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("Graph must be an object")
        required = {"entry_node", "target_node", "actions"}
        if not required <= data.keys() or data.keys() - required - {"active_edges"}:
            raise ValueError("Missing or unknown graph fields")
        entry, target = name(data["entry_node"]), name(data["target_node"])
        if entry == target:
            raise ValueError("entry_node and target_node must differ")
        if not isinstance(data["actions"], list) or not data["actions"]:
            raise ValueError("actions must be a nonempty array")
        actions = []
        fields = {"source_node", "target_node", "technique_name", "req_privilege",
                  "req_credentials", "granted_privilege", "granted_credentials", "detection_prob"}
        for index, row in enumerate(data["actions"]):
            if (not isinstance(row, dict) or not fields <= row.keys()
                    or row.keys() - fields - {"exploitability_score", "mitre_id"}):
                raise ValueError(f"actions[{index}] has missing or unknown fields")
            probability = row["detection_prob"]
            if isinstance(probability, bool) or not isinstance(probability, (int, float)):
                raise ValueError(f"actions[{index}].detection_prob must be numeric")
            actions.append(ADAction(
                source_node=name(row["source_node"]), target_node=name(row["target_node"]),
                technique_name=name(row["technique_name"]),
                req_privilege=Privilege[name(row["req_privilege"])],
                req_credentials=credentials(row["req_credentials"]),
                granted_privilege=Privilege[name(row["granted_privilege"])],
                granted_credentials=credentials(row["granted_credentials"]),
                detection_probability=float(probability),
                exploitability_score=row.get("exploitability_score", 0.0),
                mitre_id=name(row.get("mitre_id", "UNMAPPED"))))
        edges = None
        if "active_edges" in data:
            raw_edges = data["active_edges"]
            if not isinstance(raw_edges, list):
                raise ValueError("active_edges must be an array")
            edges = set()
            for edge in raw_edges:
                if not isinstance(edge, list) or len(edge) != 2:
                    raise ValueError("Each active edge must be [source, target]")
                edges.add((name(edge[0]), name(edge[1])))
        return ADActionManager(actions, edges, entry_node=entry, target_node=target)
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"Invalid graph JSON {json_path}: {exc}") from exc


class ADAttackEnv(gym.Env):
    """Gymnasium environment with deterministic effects and seeded detection.

    Each environment owns a copy of its manager. reset() restores its initial
    edges. Defender code may remove pairs from env.action_manager.active_edges
    between steps; masks are recomputed to avoid stale information. No hidden
    defender history is modeled. Deadlocks terminate with reward -100. Initial
    deadlocks are rejected because reset cannot return a termination flag.
    During training, update defender edges inside step, before its final mask,
    rather than asynchronously between observation and policy sampling.
    """

    metadata = {"render_modes": []}

    def __init__(self, action_manager: ADActionManager | str | Path | None = None,
                 target_node: str | None = None, max_steps: int = 50,
                 *, json_path: str | Path | None = None) -> None:
        """Build fixed numeric observation encodings and discrete actions."""
        super().__init__()
        if json_path is not None:
            if action_manager is not None:
                raise ValueError("Pass either action_manager or json_path, not both")
            action_manager = load_graph_from_json(str(json_path))
        elif isinstance(action_manager, (str, Path)):
            action_manager = load_graph_from_json(str(action_manager))
        if not isinstance(action_manager, ADActionManager):
            raise TypeError("Provide a JSON path or an ADActionManager")
        if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps <= 0:
            raise ValueError("max_steps must be a positive integer")
        self.action_manager = ADActionManager(
            list(action_manager.actions), action_manager.active_edges,
            entry_node=action_manager.entry_node, target_node=action_manager.target_node)
        self.entry_node = action_manager.entry_node
        self.target_node = action_manager.target_node if target_node is None else target_node
        self.max_steps = max_steps
        self.nodes = tuple(sorted({self.entry_node, self.target_node} | {
            n for a in self.action_manager.actions for n in (a.source_node, a.target_node)}))
        self.node_to_index = {n: i for i, n in enumerate(self.nodes)}
        self.credentials = tuple(Credential)
        self.action_space = spaces.Discrete(len(self.action_manager.actions))
        self.observation_space = spaces.Dict({
            "current_node": spaces.Discrete(len(self.nodes)),
            "controlled_nodes": spaces.MultiBinary(len(self.nodes)),
            "node_privileges": spaces.Box(0, 4, shape=(len(self.nodes),), dtype=np.int8),
            "credentials_held": spaces.MultiBinary(len(self.credentials)),
            "active_edges": spaces.MultiBinary(int(self.action_space.n)),
        })
        self.state = ADState(current_node=self.entry_node, controlled_nodes={self.entry_node})
        self.step_count = 0
        self._episode_done = True
        self.info: Dict[str, Any] = {}

    def _get_obs(self) -> Dict[str, Any]:
        """Encode complete AD state and edge flags into fresh arrays."""
        return {
            "current_node": self.node_to_index[self.state.current_node],
            "controlled_nodes": np.array([n in self.state.controlled_nodes for n in self.nodes], dtype=np.int8),
            "node_privileges": np.array([self.state.node_privileges.get(n, 0) for n in self.nodes], dtype=np.int8),
            "credentials_held": np.array([c in self.state.credentials_held for c in self.credentials], dtype=np.int8),
            "active_edges": np.array([(a.source_node, a.target_node) in self.action_manager.active_edges
                                      for a in self.action_manager.actions], dtype=np.int8),
        }

    def action_masks(self) -> np.ndarray:
        """Expose fresh boolean valid-action flags to sb3-contrib MaskablePPO.

        Use MultiInputPolicy for this Dict observation. Fail explicitly if an
        external edge mutation created a deadlock before policy sampling.
        """
        if self._episode_done:
            raise gym.error.ResetNeeded("Call reset() before requesting policy masks")
        mask = self.action_manager.get_action_mask(self.state).astype(bool)
        if not mask.any():
            raise RuntimeError("Deadlock before policy sampling; apply defender changes inside step")
        return mask

    def _get_info(self, **events: Any) -> Dict[str, Any]:
        """Return a fresh mask and diagnostic episode information."""
        mask = self.action_manager.get_action_mask(self.state)
        self.info = {"action_mask": mask.copy(), "step_count": self.step_count,
                     "deadlock": not bool(mask.any()), "is_success": False,
                     "detected": False, "intercepted_by_soc": False,
                     "invalid_action": False, **events}
        return {**self.info, "action_mask": mask}

    def reset(self, seed: int | None = None, options: Dict[str, Any] | None = None
              ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Reset to the dataset entry node and restore edges; seed the RNG."""
        super().reset(seed=seed)
        self.action_manager.active_edges = set(self.action_manager.initial_active_edges)
        self.state = ADState(current_node=self.entry_node, controlled_nodes={self.entry_node},
                             node_privileges={n: int(Privilege.GUEST) for n in self.nodes})
        self.step_count = 0
        if not self.action_manager.get_action_mask(self.state).any():
            self._episode_done = True
            raise ValueError("Initial state has no valid actions; fix the graph before training")
        self._episode_done = False
        return self._get_obs(), self._get_info()

    def step(self, action: int) -> Tuple[Dict[str, Any], float, bool, bool, Dict[str, Any]]:
        """Apply a masked action and return the five-value Gymnasium tuple."""
        if self._episode_done:
            raise gym.error.ResetNeeded("Call reset() before stepping a new episode")
        if isinstance(action, (bool, np.bool_)) or not self.action_space.contains(action):
            raise ValueError(f"Action must be an integer in [0, {self.action_space.n})")
        self.step_count += 1
        truncated = self.step_count >= self.max_steps
        current_info = self._get_info()
        if current_info["deadlock"]:
            self._episode_done = True
            return self._get_obs(), -100.0 + self._timeout_penalty(truncated), True, truncated, self._get_info(
                termination_reason="deadlock")
        if current_info["action_mask"][action] == 0:
            self._episode_done = truncated
            return self._get_obs(), -100.0 + self._timeout_penalty(truncated), False, truncated, self._get_info(invalid_action=True)
        selected = self.action_manager.actions[action]
        # Use the seeded Gymnasium generator, never the global numpy RNG.
        detected = bool(self.np_random.random() < selected.detection_prob)
        success = False
        if not detected:
            self.state.current_node = selected.target_node
            self.state.controlled_nodes.add(selected.target_node)
            self.state.node_privileges[selected.target_node] = max(
                self.state.node_privileges[selected.target_node], int(selected.granted_privilege))
            self.state.credentials_held.update(selected.granted_credentials)
            success = (self.target_node in self.state.controlled_nodes or
                       any(p >= Privilege.DOMAIN_ADMIN for p in self.state.node_privileges.values()))
        deadlock = not bool(self.action_manager.get_action_mask(self.state).any())
        terminated = success or detected or deadlock
        step_reward = -1.0 - 10.0 * selected.detection_prob + 2.0 * selected.exploitability_score
        reward = 100.0 if success else (-100.0 if detected or deadlock else step_reward)
        reward += self._timeout_penalty(truncated)
        self._episode_done = terminated or truncated
        return self._get_obs(), reward, terminated, truncated, self._get_info(
            is_success=success, detected=detected, intercepted_by_soc=detected,
            technique=selected.technique_name, mitre_id=selected.mitre_id,
            termination_reason=("success" if success else "detected" if detected else
                                "deadlock" if deadlock else "time_limit" if truncated else None))

    def _timeout_penalty(self, truncated: bool) -> float:
        """Charge unfinished target capture at the limit, including invalid steps.

        Target is configurable. Domain Admin alone does not exempt this penalty
        if the target node remains uncontrolled at the time limit.
        """
        return -200.0 if truncated and self.target_node not in self.state.controlled_nodes else 0.0


def run_demo() -> None:
    """Run one seeded episode, uniformly sampling only currently valid actions."""
    env = ADAttackEnv(json_path=DEFAULT_GRAPH_PATH)
    obs, info = env.reset(seed=42)
    policy_rng = np.random.default_rng(42)
    terminated = truncated = False
    total_reward = 0.0
    print(f"Start: {env.state.current_node}; mask={info['action_mask'].tolist()}")
    while not (terminated or truncated):
        mask = info["action_mask"]
        valid_actions = np.nonzero(mask == 1)[0]
        if not len(valid_actions):
            raise RuntimeError("No valid action: configure a defender recovery action or reset")
        action = int(policy_rng.choice(valid_actions))
        obs, reward, terminated, truncated, info = env.step(action)
        total_reward += reward
        technique = env.action_manager.actions[action].technique_name
        print(f"step={env.step_count:02d} action={action} ({technique}) "
              f"node={env.state.current_node} reward={reward:+.1f} "
              f"privileges={env.state.node_privileges} "
              f"credentials={sorted(c.value for c in env.state.credentials_held)} "
              f"mask={info['action_mask'].tolist()} terminated={terminated} truncated={truncated}")
    print(f"Finished: success={info['is_success']} detected={info['detected']} "
          f"total_reward={total_reward:+.1f}")
    env.close()


if __name__ == "__main__":
    from gymnasium.utils.env_checker import check_env

    validation_env = ADAttackEnv(json_path=DEFAULT_GRAPH_PATH)
    check_env(validation_env.unwrapped, skip_render_check=True)
    validation_env.close()
    print("Gymnasium environment check passed!")
    run_demo()
