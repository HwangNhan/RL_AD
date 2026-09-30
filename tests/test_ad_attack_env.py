"""Unit tests for the ADPathEnv Gymnasium environment."""

from pathlib import Path

import gymnasium as gym
import networkx as nx
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from src.ad_attack_env import ADPathEnv
from src.graph_builder import load_graph

ROOT_DIR = Path(__file__).resolve().parent.parent
TOY_GRAPH_PATH = ROOT_DIR / "datasets" / "toy" / "toy_ad_graph.json"


@pytest.fixture
def graph() -> nx.MultiDiGraph:
    """Load the toy graph once per test."""
    return load_graph(TOY_GRAPH_PATH)


@pytest.fixture
def env(graph: nx.MultiDiGraph) -> ADPathEnv:
    """Create a standard ADPathEnv for tests."""
    return ADPathEnv(graph=graph)


class TestEnvInitialization:
    def test_gym_api_compliance(self, env: ADPathEnv) -> None:
        """22. Environment passes check_env()"""
        check_env(env.unwrapped)

    def test_validation_errors(self, graph: nx.MultiDiGraph) -> None:
        with pytest.raises(ValueError, match="Start node 'INVALID' not found"):
            ADPathEnv(graph, start_node="INVALID")
        with pytest.raises(ValueError, match="Target node 'INVALID' not found"):
            ADPathEnv(graph, target_node="INVALID")
        with pytest.raises(ValueError, match="must have is_target=True"):
            ADPathEnv(graph, target_node="U_NHAN")  # Not a target
        
        with pytest.raises(ValueError, match="max_steps must be a positive integer"):
            ADPathEnv(graph, max_steps=0)
        with pytest.raises(ValueError, match="max_steps must be a positive integer"):
            ADPathEnv(graph, max_steps=1.5)
        with pytest.raises(ValueError, match="max_steps must be a positive integer"):
            ADPathEnv(graph, max_steps=True)
            
        empty_graph = nx.MultiDiGraph()
        with pytest.raises(ValueError, match="must have at least one node and one edge"):
            ADPathEnv(empty_graph)

    def test_observation_space(self, env: ADPathEnv) -> None:
        """2. Observation belongs to observation_space"""
        obs, _ = env.reset()
        assert env.observation_space.contains(obs)
        assert isinstance(obs, (int, np.integer))

    def test_action_space_mask(self, env: ADPathEnv) -> None:
        """3. Action mask has correct shape and dtype"""
        _, info = env.reset()
        mask = info["action_mask"]
        assert mask.shape == (env.action_space.n,)
        assert mask.dtype == np.int8


class TestResetAndMasking:
    def test_reset_state(self, env: ADPathEnv) -> None:
        """1. reset() starts at U_NHAN"""
        obs, info = env.reset()
        assert info["node_id"] == "U_NHAN"
        assert info["step_count"] == 0
        assert info["total_cost"] == 0.0
        assert info["total_risk"] == 0.0
        assert info["path"] == ["U_NHAN"]
        assert info["termination_reason"] is None

    def test_valid_actions_at_start(self, env: ADPathEnv) -> None:
        """4. At U_NHAN, only E01 and E08 are valid"""
        _, info = env.reset()
        valid_actions = info["valid_actions"]
        mask = info["action_mask"]
        
        # Check action mapped to E01 and E08 are the only ones valid
        e01_action = env.edge_to_action["E01"]
        e08_action = env.edge_to_action["E08"]
        
        assert set(valid_actions) == {e01_action, e08_action}
        assert mask[e01_action] == 1
        assert mask[e08_action] == 1
        assert np.sum(mask) == 2


class TestStepLogic:
    def test_valid_step(self, env: ADPathEnv) -> None:
        """5. Choosing E01 transitions to G_HELPDESK"""
        env.reset()
        e01_action = env.edge_to_action["E01"]
        obs, reward, terminated, truncated, info = env.step(e01_action)
        
        assert info["node_id"] == "G_HELPDESK"
        assert info["path"] == ["U_NHAN", "G_HELPDESK"]
        assert reward == -1.0
        assert not terminated
        assert not truncated
        assert info["step_count"] == 1
        assert info["total_cost"] == 1.0
        assert info["total_risk"] == 0.05
        
        """6. After E01, valid actions are updated correctly"""
        # G_HELPDESK has E02 and E07
        e02_action = env.edge_to_action["E02"]
        e07_action = env.edge_to_action["E07"]
        assert set(info["valid_actions"]) == {e02_action, e07_action}

    def test_invalid_step(self, env: ADPathEnv) -> None:
        """7. Invalid action preserves state, 8. Rewards -10, 9. Doesn't add cost/risk"""
        env.reset()
        # E04 is from G_ITADMINS to C_SRV01 (invalid from start U_NHAN)
        invalid_action = env.edge_to_action["E04"]
        
        obs, reward, terminated, truncated, info = env.step(invalid_action)
        
        assert info["node_id"] == "U_NHAN"
        assert info["path"] == ["U_NHAN"]
        assert reward == -10.0
        assert not terminated
        assert not truncated
        assert info["step_count"] == 1
        assert info["total_cost"] == 0.0
        assert info["total_risk"] == 0.0

    def test_target_reached(self, env: ADPathEnv) -> None:
        """10. E01 -> E07 -> E06 reaches target"""
        env.reset()
        env.step(env.edge_to_action["E01"])
        env.step(env.edge_to_action["E07"])
        obs, reward, terminated, truncated, info = env.step(env.edge_to_action["E06"])
        
        assert info["node_id"] == "G_DOMAIN_ADMINS"
        
        """11. Reaching target returns +100.0"""
        assert reward == 100.0
        
        """12. terminated=True"""
        assert terminated is True
        assert truncated is False
        assert info["termination_reason"] == "target_reached"
        
        """13. Cost is 12.0, 14. Risk is 1.05"""
        assert info["total_cost"] == pytest.approx(12.0)
        assert info["total_risk"] == pytest.approx(1.05)
        
        """19. terminated and truncated are not both true"""
        assert not (terminated and truncated)

    def test_target_reached_long_path(self, env: ADPathEnv) -> None:
        """7. E01 -> E02 -> E03 -> E04 -> E05 -> E06 reaches target"""
        env.reset()
        for edge in ["E01", "E02", "E03", "E04", "E05", "E06"]:
            obs, reward, terminated, truncated, info = env.step(env.edge_to_action[edge])
            
        assert info["node_id"] == "G_DOMAIN_ADMINS"
        assert reward == 100.0
        assert terminated is True
        assert truncated is False
        assert info["step_count"] == 6
        assert info["total_cost"] == pytest.approx(10.0)
        assert info["total_risk"] == pytest.approx(0.80)

    def test_invalid_action_max_steps(self, env: ADPathEnv) -> None:
        """8. Invalid action hitting max_steps returns -20.0"""
        env.max_steps = 1
        env.reset()
        # Take invalid action
        invalid_action = env.edge_to_action["E04"]
        obs, reward, terminated, truncated, info = env.step(invalid_action)
        
        assert reward == -20.0
        assert truncated is True
        assert info["termination_reason"] == "max_steps"

    def test_dead_end(self, env: ADPathEnv) -> None:
        """15. E08 -> E09 ends at C_WS01"""
        env.reset()
        env.step(env.edge_to_action["E08"])
        obs, reward, terminated, truncated, info = env.step(env.edge_to_action["E09"])
        
        assert info["node_id"] == "C_WS01"
        
        """16. C_WS01 gives -20.0"""
        assert reward == -20.0
        assert terminated is True
        assert truncated is False
        
        """17. C_WS01 termination reason is dead_end"""
        assert info["termination_reason"] == "dead_end"

    def test_max_steps_truncation(self, env: ADPathEnv) -> None:
        """18. Reaching max_steps returns truncated=True"""
        env.max_steps = 2
        env.reset()
        
        env.step(env.edge_to_action["E01"])
        obs, reward, terminated, truncated, info = env.step(env.edge_to_action["E02"])
        
        assert not terminated
        assert truncated is True
        assert reward == -20.0
        assert info["termination_reason"] == "max_steps"

    def test_step_after_done(self, env: ADPathEnv) -> None:
        """20. Calling step after episode ends raises error"""
        env.reset()
        env.step(env.edge_to_action["E08"])
        env.step(env.edge_to_action["E09"])  # Dead end
        
        with pytest.raises(RuntimeError, match="Cannot call step"):
            env.step(env.edge_to_action["E01"])

    def test_reproducibility(self, env: ADPathEnv) -> None:
        """21. Same seed produces same rollouts"""
        def run_episode(seed: int) -> list:
            obs, info = env.reset(seed=seed)
            rng = np.random.default_rng(seed)
            history = []
            done = False
            while not done:
                valid_actions = info["valid_actions"]
                if not valid_actions:
                    break
                action = int(rng.choice(valid_actions))
                obs, reward, terminated, truncated, info = env.step(action)
                history.append((action, reward, info["node_id"]))
                done = terminated or truncated
            return history

        history1 = run_episode(123)
        history2 = run_episode(123)
        assert history1 == history2
