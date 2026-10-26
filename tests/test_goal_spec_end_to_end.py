"""Tests for end-to-end goal_spec normalization, validation, environment cloning, and model context matching."""
from pathlib import Path
import json
import pytest
import networkx as nx

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.scenarios import resolve_and_validate_goal_spec, validate_scenario


def _setup_goal_spec_graph():
    G = nx.MultiDiGraph()
    G.graph["action_model_version"] = "a3-capabilities-v2"
    G.add_node("U_ENTRY", type="User", name="U_ENTRY@AD", domain_sid="DOM", enabled=True)
    G.add_node("U_OTHER", type="User", name="U_OTHER@AD", domain_sid="DOM", enabled=True)
    G.add_node("G_DIRECT", type="Group", name="G_DIRECT@AD", domain_sid="DOM")
    G.add_node("G_NESTED", type="Group", name="G_NESTED@AD", domain_sid="DOM")
    G.add_node("NOT_A_GROUP", type="User", name="NOT_A_GROUP@AD", domain_sid="DOM")
    G.add_node("DOM", type="Domain", name="DOM")

    # U_OTHER is in G_DIRECT
    G.add_edge("U_OTHER", "G_DIRECT", relation="MemberOf")
    # G_NESTED is member of G_DIRECT
    G.add_edge("G_NESTED", "G_DIRECT", relation="MemberOf")

    return G


def test_goal_spec_validation_rejects_misspelled_mode_or_non_group():
    G = _setup_goal_spec_graph()

    # 1. Misspelled membership mode like "efffective"
    scen_bad_mode = {
        "name": "scen_bad_mode",
        "dataset_id": "TEST",
        "entry_node": "U_ENTRY",
        "target_node": "G_DIRECT",
        "goal_mode": "MEMBERSHIP_REACHED",
        "goal_spec": {
            "member_sid": "U_ENTRY",
            "group_sid": "G_DIRECT",
            "membership_mode": "efffective"  # typo!
        },
        "expected_reachable": True,
        "status": "functional_test_only"
    }
    with pytest.raises(ValueError, match="membership_mode"):
        resolve_and_validate_goal_spec(scen_bad_mode, G, "U_ENTRY", "G_DIRECT")

    # 2. group_sid pointing to a User node, NOT a Group!
    scen_non_group = {
        "name": "scen_non_group",
        "dataset_id": "TEST",
        "entry_node": "U_ENTRY",
        "target_node": "NOT_A_GROUP",
        "goal_mode": "MEMBERSHIP_REACHED",
        "goal_spec": {
            "member_sid": "U_ENTRY",
            "group_sid": "NOT_A_GROUP",
            "membership_mode": "direct"
        },
        "expected_reachable": True,
        "status": "functional_test_only"
    }
    with pytest.raises(ValueError, match="Group"):
        resolve_and_validate_goal_spec(scen_non_group, G, "U_ENTRY", "NOT_A_GROUP")

    # 3. Conflict between target_node and group_sid
    scen_conflict = {
        "name": "scen_conflict",
        "dataset_id": "TEST",
        "entry_node": "U_ENTRY",
        "target_node": "G_DIRECT",
        "goal_mode": "MEMBERSHIP_REACHED",
        "goal_spec": {
            "member_sid": "U_ENTRY",
            "group_sid": "G_NESTED",  # conflicts with target_node G_DIRECT!
            "membership_mode": "direct"
        },
        "expected_reachable": True,
        "status": "functional_test_only"
    }
    with pytest.raises(ValueError, match="conflict|mismatch"):
        resolve_and_validate_goal_spec(scen_conflict, G, "U_ENTRY", "G_DIRECT")


def test_env_clone_preserves_goal_spec_and_all_invariants():
    G = _setup_goal_spec_graph()
    actions = {"dummy": {"id": "dummy", "type": "CONTROL_OBJECT", "source": "U_ENTRY", "target": "U_OTHER", "capability": "GenericAll"}}
    goal_spec = {"member_sid": "U_ENTRY", "group_sid": "G_DIRECT", "membership_mode": "effective"}
    env = AttackPathEnv(
        G, actions,
        entry_node="U_ENTRY", target_node="G_DIRECT",
        max_steps=7, goal_mode="MEMBERSHIP_REACHED",
        goal_spec=goal_spec
    )

    assert hasattr(env, "clone"), "AttackPathEnv must implement clone() helper"
    cloned = env.clone()

    assert cloned.entry_node == env.entry_node
    assert cloned.target_node == env.target_node
    assert cloned.max_steps == env.max_steps
    assert cloned.goal_mode == env.goal_mode
    assert cloned.goal_spec == env.goal_spec
    assert cloned.action_model_version == env.action_model_version


def test_membership_goal_preserves_specific_member_when_other_user_controlled():
    G = _setup_goal_spec_graph()
    actions = {}
    env = AttackPathEnv(
        G, actions,
        entry_node="U_ENTRY", target_node="G_DIRECT",
        max_steps=10, goal_mode="MEMBERSHIP_REACHED",
        goal_spec={"member_sid": "U_ENTRY", "group_sid": "G_DIRECT", "membership_mode": "direct"}
    )
    # Controlling U_ENTRY and U_OTHER (who is already in G_DIRECT)
    state = ADState(
        controlled_principals=frozenset({"U_ENTRY", "U_OTHER"}),
        added_memberships=frozenset(),
        remaining_steps=10
    )
    # Goal is U_ENTRY -> G_DIRECT. U_OTHER's membership must NOT trigger success!
    assert env.is_goal(state) is False


def test_membership_goal_custom_member_different_from_entry():
    G = _setup_goal_spec_graph()
    actions = {}
    # A custom member is supported; the target must agree with the goal group.
    env = AttackPathEnv(
        G, actions,
        entry_node="U_ENTRY", target_node="G_DIRECT",
        max_steps=10, goal_mode="MEMBERSHIP_REACHED",
        goal_spec={"member_sid": "U_OTHER", "group_sid": "G_DIRECT", "membership_mode": "direct"}
    )
    # U_OTHER is in G_DIRECT by default graph
    state = ADState(controlled_principals=frozenset({"U_ENTRY"}), remaining_steps=10)
    assert env.is_goal(state) is True


def test_membership_goal_rejects_conflicting_target():
    with pytest.raises(ValueError, match='conflict'):
        AttackPathEnv(_setup_goal_spec_graph(), {}, 'U_ENTRY', 'DOM', 10, 'MEMBERSHIP_REACHED',
                      goal_spec={'member_sid': 'U_OTHER', 'group_sid': 'G_DIRECT'})


def test_qtable_rejects_modified_goal_spec_even_with_same_scenario_id(tmp_path):
    G = _setup_goal_spec_graph()
    actions = {
        "act1": {"id": "act1", "type": "CONTROL_OBJECT", "source": "U_ENTRY", "target": "U_OTHER", "capability": "GenericAll"}
    }
    # Trained with membership_mode="direct"
    train_metadata = {
        "schema_version": 1,
        "dataset_id": "SYNTHETIC_DATA",
        "scenario_id": "test_scenario",
        "seed": 42,
        "reward_profile": "R1",
        "goal_mode": "MEMBERSHIP_REACHED",
        "goal_spec": {"member_sid": "U_ENTRY", "group_sid": "G_DIRECT", "membership_mode": "direct"},
        "action_catalog_version": "a3-capabilities-v2",
        "state_schema_version": 1,
        "max_steps": 10,
        "dataset_checksums": {"synthetic": "a" * 64},
        "reward_configuration_version": "R1-v1"
    }
    train_metadata.update(model_context_version=1, entry_node='U_ENTRY', target_node='G_DIRECT',
                          gamma=.9, rewards={'goal':100,'step':-1,'dead_end':-10,'invalid_action':-5})
    train_metadata['goal_spec'].update(goal_mode='MEMBERSHIP_REACHED',target='G_DIRECT')

    model_data = {
        "schema_version": 1,
        "training_metadata": train_metadata,
        "metadata_kind": "immutable_training_metadata",
        "entries": [
            {
                "state": {
                    "state_schema_version": 1,
                    "controlled_principals": ["U_ENTRY"],
                    "added_memberships": [],
                    "obtained_tickets": [],
                    "remaining_steps": 10
                },
                "action_id": "act1",
                "value": 10.0
            }
        ]
    }
    model_file = tmp_path / "q_table.json"
    model_file.write_text(json.dumps(model_data))

    # Environment now configured with membership_mode="effective"!
    current_metadata = dict(train_metadata)
    current_metadata["goal_spec"] = {"member_sid": "U_ENTRY", "group_sid": "G_DIRECT", "membership_mode": "effective"}
    current_metadata['goal_spec'].update(goal_mode='MEMBERSHIP_REACHED',target='G_DIRECT')

    env = AttackPathEnv(
        G, actions,
        entry_node="U_ENTRY", target_node="G_DIRECT",
        max_steps=10, goal_mode="MEMBERSHIP_REACHED",
        goal_spec=current_metadata["goal_spec"]
    )

    from rladpath.pipeline import load_q_table_model
    with pytest.raises(ValueError, match="goal_spec"):
        load_q_table_model(model_file, env, actions, current_metadata)
