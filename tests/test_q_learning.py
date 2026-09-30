"""Unit tests for Tabular Q-Learning Phase 3."""

import json
from pathlib import Path

import networkx as nx
import numpy as np
import pytest

from src.ad_attack_env import ADPathEnv
from src.graph_builder import load_graph
from src.q_learning import QLearningAgent, train_q_learning, evaluate_greedy_policy

ROOT_DIR = Path(__file__).resolve().parent.parent
TOY_GRAPH_PATH = ROOT_DIR / "datasets" / "toy" / "toy_ad_graph.json"


@pytest.fixture
def graph() -> nx.MultiDiGraph:
    return load_graph(TOY_GRAPH_PATH)


@pytest.fixture
def env(graph: nx.MultiDiGraph) -> ADPathEnv:
    return ADPathEnv(graph=graph)


class TestQLearningAgent:
    def test_validation_constructor(self) -> None:
        """1. Validation constructor."""
        with pytest.raises(ValueError, match="action_space_size must be a positive integer"):
            QLearningAgent(0)
        with pytest.raises(ValueError, match="alpha must be in"):
            QLearningAgent(10, alpha=1.5)
        with pytest.raises(ValueError, match="epsilon_min cannot be greater than epsilon"):
            QLearningAgent(10, epsilon=0.1, epsilon_min=0.5)

    def test_default_q_value_no_mutation(self) -> None:
        """2. Default Q-value is 0 and does not mutate table."""
        agent = QLearningAgent(10)
        assert len(agent.q_table) == 0
        assert agent.get_q_value(0, 0) == 0.0
        assert len(agent.q_table) == 0

    def test_set_get_q_value(self) -> None:
        """3. Set/get Q-value."""
        agent = QLearningAgent(10)
        agent.set_q_value(0, 1, 5.5)
        assert agent.get_q_value(0, 1) == 5.5

    def test_bellman_update_specific(self) -> None:
        """4. Bellman update exact numbers."""
        agent = QLearningAgent(10, alpha=0.1, gamma=0.95)
        agent.set_q_value(0, 1, 2.0)
        
        # Next state has some valid actions with max Q = 4.0
        agent.set_q_value(1, 0, 4.0)
        agent.set_q_value(1, 1, 1.0)
        
        new_q = agent.update(
            state=0,
            action=1,
            reward=-1.0,
            next_state=1,
            next_valid_actions=[0, 1],
            terminated=False,
            truncated=False
        )
        # new_q = 2 + 0.1 * (-1 + 0.95 * 4 - 2) = 2 + 0.1 * (-1 + 3.8 - 2) = 2 + 0.1 * 0.8 = 2.08
        assert new_q == pytest.approx(2.08)
        assert agent.get_q_value(0, 1) == pytest.approx(2.08)

    def test_terminal_update_no_bootstrap(self) -> None:
        """5. Terminal update does not bootstrap."""
        agent = QLearningAgent(10, alpha=0.1)
        agent.set_q_value(0, 1, 0.0)
        
        agent.set_q_value(1, 0, 100.0) # Should be ignored because terminated
        
        new_q = agent.update(
            state=0,
            action=1,
            reward=100.0,
            next_state=1,
            next_valid_actions=[0],
            terminated=True,
            truncated=False
        )
        # new_q = 0 + 0.1 * (100 + 0 - 0) = 10.0
        assert new_q == pytest.approx(10.0)

    def test_truncated_update_no_bootstrap(self) -> None:
        """6. Truncated update does not bootstrap."""
        agent = QLearningAgent(10, alpha=0.1)
        agent.set_q_value(0, 1, 0.0)
        
        agent.set_q_value(1, 0, 50.0) # Should be ignored because truncated
        
        new_q = agent.update(
            state=0,
            action=1,
            reward=-20.0,
            next_state=1,
            next_valid_actions=[0],
            terminated=False,
            truncated=True
        )
        assert new_q == pytest.approx(-2.0)

    def test_greedy_valid_only(self) -> None:
        """7. Greedy only picks valid actions."""
        agent = QLearningAgent(10)
        agent.set_q_value(0, 1, 10.0)
        agent.set_q_value(0, 2, 20.0) # 2 is max, but not in valid_actions
        agent.set_q_value(0, 3, 5.0)
        
        act = agent.select_action(0, [1, 3], training=False)
        assert act == 1

    def test_exploration_valid_only(self) -> None:
        """8. Exploration only picks valid actions."""
        agent = QLearningAgent(10, epsilon=1.0) # Always explore
        
        acts = set()
        for _ in range(100):
            acts.add(agent.select_action(0, [1, 3], training=True))
            
        assert acts.issubset({1, 3})
        assert len(acts) == 2

    def test_tie_breaking(self) -> None:
        """9. Tie-breaking is reproducible with seed."""
        agent1 = QLearningAgent(10, seed=123, epsilon=0.0, epsilon_min=0.0)
        agent2 = QLearningAgent(10, seed=123, epsilon=0.0, epsilon_min=0.0)
        
        act1 = agent1.select_action(0, [0, 1, 2], training=False)
        act2 = agent2.select_action(0, [0, 1, 2], training=False)
        
        assert act1 == act2

    def test_epsilon_decay(self) -> None:
        """10. Epsilon decay logic, 11. Minimum bound."""
        agent = QLearningAgent(10, epsilon=1.0, epsilon_min=0.1, epsilon_decay=0.5)
        
        e1 = agent.decay_epsilon()
        assert e1 == 0.5
        
        e2 = agent.decay_epsilon()
        assert e2 == 0.25
        
        e3 = agent.decay_epsilon()
        assert e3 == 0.125
        
        e4 = agent.decay_epsilon()
        assert e4 == 0.1 # Hit min bound
        
        e5 = agent.decay_epsilon()
        assert e5 == 0.1


class TestTrainingIntegration:
    def test_training_updates_qtable(self, env: ADPathEnv) -> None:
        """12. Training updates Q-table, 13. Invalid actions have no Q."""
        agent = QLearningAgent(env.action_space.n, epsilon=1.0, epsilon_decay=0.9, epsilon_min=0.01)
        agent, history = train_q_learning(env, agent, episodes=10)
        
        # Check q-table is populated
        assert len(agent.q_table) > 0
        
        # Ensure invalid actions (e.g. from U_NHAN, action E04) were not taken/updated
        u_nhan_idx = env.node_to_index["U_NHAN"]
        e04_idx = env.edge_to_action["E04"]
        invalid_pair = (u_nhan_idx, e04_idx)
        
        assert invalid_pair not in agent.q_table
        assert agent.get_q_value(u_nhan_idx, e04_idx) == 0.0
        assert invalid_pair not in agent.q_table

    def test_greedy_policy_after_training(self, env: ADPathEnv) -> None:
        """14. After training, greedy reaches target. 15. Avoids dead-end. 16. Steps=3."""
        agent = QLearningAgent(env.action_space.n, seed=42)
        agent, _ = train_q_learning(env, agent, episodes=2000) # Should be enough to converge
        
        res = evaluate_greedy_policy(env, agent)
        assert res["success"] is True
        assert res["steps"] == 3
        # Should be BFS path
        assert res["path"] == ["U_NHAN", "G_HELPDESK", "U_DAADMIN", "G_DOMAIN_ADMINS"]
        
        """17. Eval doesn't change Q-table. 18. Eval doesn't change epsilon."""
        q_table_before = dict(agent.q_table)
        eps_before = agent.epsilon
        evaluate_greedy_policy(env, agent)
        assert dict(agent.q_table) == q_table_before
        assert agent.epsilon == eps_before

    def test_training_reproducibility(self, env: ADPathEnv) -> None:
        """19. Same seed -> same Q-table, 20. Same metrics."""
        agent1 = QLearningAgent(env.action_space.n, seed=99)
        agent2 = QLearningAgent(env.action_space.n, seed=99)
        
        _, hist1 = train_q_learning(env, agent1, episodes=50)
        _, hist2 = train_q_learning(env, agent2, episodes=50)
        
        assert agent1.q_table == agent2.q_table
        # Compare metrics exactly
        for h1, h2 in zip(hist1, hist2):
            assert h1 == h2

    def test_save_load_roundtrip(self, env: ADPathEnv, tmp_path: Path) -> None:
        """21. Save/load JSON round-trip."""
        agent1 = QLearningAgent(env.action_space.n, seed=42)
        train_q_learning(env, agent1, episodes=50)
        
        filepath = tmp_path / "qtable.json"
        agent1.save(filepath, env.index_to_node, env.action_to_edge, "dummy_path", "dummy_hash")
        
        """22. Artifact JSON is parseable and valid."""
        with open(filepath, "r") as f:
            data = json.load(f)
            assert data["schema_version"] == "1.0"
            assert len(data["q_values"]) > 0
            assert data["agent"]["seed"] == 42
            
        agent2 = QLearningAgent.from_json(filepath, env.node_to_index, env.edge_to_action, "dummy_hash")
        
        # Ensure q_table matches precisely
        assert dict(agent1.q_table) == dict(agent2.q_table)
        assert agent1.epsilon_decay == agent2.epsilon_decay
        
        # Ensure greedy policy is identical
        res1 = evaluate_greedy_policy(env, agent1)
        res2 = evaluate_greedy_policy(env, agent2)
        assert res1 == res2
        
    def test_from_json_validation(self, env: ADPathEnv, tmp_path: Path) -> None:
        """Test strict validation in from_json."""
        filepath = tmp_path / "invalid.json"
        
        # Bad schema
        with open(filepath, "w") as f:
            json.dump({"schema_version": "2.0"}, f)
        with pytest.raises(ValueError, match="schema version"):
            QLearningAgent.from_json(filepath, env.node_to_index, env.edge_to_action)
            
        # Bad hash
        with open(filepath, "w") as f:
            json.dump({"schema_version": "1.0", "dataset_sha256": "abc"}, f)
        with pytest.raises(ValueError, match="Dataset SHA-256 mismatch"):
            QLearningAgent.from_json(filepath, env.node_to_index, env.edge_to_action, expected_dataset_sha256="def")
            
        # Bad node mapping size
        with open(filepath, "w") as f:
            json.dump({
                "schema_version": "1.0", 
                "node_mapping": {"0": "U_NHAN"} # incomplete
            }, f)
        with pytest.raises(ValueError, match="Node mapping size mismatch"):
            QLearningAgent.from_json(filepath, env.node_to_index, env.edge_to_action)

    def test_episodes_validation(self, env: ADPathEnv) -> None:
        """Test episodes must be positive integer."""
        agent = QLearningAgent(env.action_space.n)
        with pytest.raises(ValueError, match="episodes must be a positive integer"):
            train_q_learning(env, agent, episodes=0)
        with pytest.raises(ValueError, match="episodes must be a positive integer"):
            train_q_learning(env, agent, episodes=-5)
        with pytest.raises(ValueError, match="episodes must be a positive integer"):
            train_q_learning(env, agent, episodes=True) # type: ignore

    def test_csv_metrics(self, env: ADPathEnv, tmp_path: Path) -> None:
        """23. Training metrics CSV has exact episode counts."""
        agent = QLearningAgent(env.action_space.n, seed=42)
        csv_path = tmp_path / "metrics.csv"
        
        _, hist = train_q_learning(env, agent, episodes=10, metrics_path=csv_path)
        
        with open(csv_path, "r") as f:
            lines = f.readlines()
        
        # 1 header + 10 episodes
        assert len(lines) == 11
        assert "episode,success" in lines[0]
