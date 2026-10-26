"""Tests for strict state typing per model version and blocking RISK_UTILITY_V1 on A3."""
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.risk import RiskEnv, RiskProfile


def _make_graph(version="a3-capabilities-v2"):
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = version
    G.add_node("U1", type="User", name="U1", domain_sid="D1", enabled=True)
    G.add_node("U2", type="User", name="U2", domain_sid="D1", enabled=True, hasspn=True, serviceprincipalnames=["svc/t"])
    G.add_node("D1", type="Domain", name="D1")
    return G


def test_a3_environment_strictly_rejects_frozenset():
    G = _make_graph("a3-capabilities-v2")
    actions = {
        "act1": {"id": "act1", "type": "KERBEROAST", "source": "U1", "target": "U2", "capability": "hasspn"}
    }
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="U2", max_steps=10, goal_mode="TGS_ACQUIRED")

    legacy_state = frozenset({"U1"})
    with pytest.raises(TypeError, match="A3 environment requires ADState"):
        env.transition(legacy_state, "act1", 0)

    with pytest.raises(TypeError, match="A3 environment requires ADState"):
        env.get_available_actions(legacy_state)

    with pytest.raises(TypeError, match="A3 environment requires ADState"):
        env.is_goal(legacy_state)

    with pytest.raises(TypeError, match="A3 environment requires ADState"):
        env.get_effective_privileges(legacy_state)


def test_a1_environment_strictly_rejects_adstate():
    G = _make_graph("a1-capabilities-v2")
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "U1", "target": "U2", "capability": "GenericAll"}
    }
    env = AttackPathEnv(G, actions, entry_node="U1", target_node="U2", max_steps=10, goal_mode="OBJECT_CONTROL")

    ad_state = ADState(controlled_principals=frozenset({"U1"}), remaining_steps=10)
    with pytest.raises(TypeError, match="A1 environment requires frozenset/set"):
        env.transition(ad_state, "act1", 0)

    with pytest.raises(TypeError, match="A1 environment requires frozenset/set"):
        env.get_available_actions(ad_state)

    with pytest.raises(TypeError, match="A1 environment requires frozenset/set"):
        env.is_goal(ad_state)

    with pytest.raises(TypeError, match="A1 environment requires frozenset/set"):
        env.get_effective_privileges(ad_state)


def test_riskenv_strictly_rejects_a3_environment():
    G = _make_graph("a3-capabilities-v2")
    actions = {
        "act1": {"id": "act1", "type": "KERBEROAST", "source": "U1", "target": "U2", "capability": "hasspn"}
    }
    base_env = AttackPathEnv(G, actions, entry_node="U1", target_node="U2", max_steps=10, goal_mode="TGS_ACQUIRED")

    profile_dict = {
        "schema_version": 1,
        "profile_id": "prof1",
        "status": "synthetic_fixture",
        "allowed_dataset_ids": ["SYNTHETIC_DATA"],
        "assumption": "independent_stationary_actions",
        "parameter_source": "test",
        "weights": {"effort": 1.0, "detection": 1.0, "goal_value": 100.0, "failure_penalty": 10.0},
        "by_type": {
            "KERBEROAST": {"success_probability": 0.9, "detection_probability": 0.1, "effort": 1.0}
        }
    }
    profile = RiskProfile(profile_dict, actions, "SYNTHETIC_DATA")

    with pytest.raises(ValueError, match="RiskEnv does not support A3"):
        RiskEnv(base_env, profile)
