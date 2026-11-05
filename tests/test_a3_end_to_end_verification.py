"""Comprehensive end-to-end integration and verification tests for A3 snapshots and standalone pipeline."""
from pathlib import Path
import pytest
import yaml

from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.planning import plan, replay
from rladpath.scenarios import validate_scenario, validate_returned_path
from rladpath.readiness import preflight
from rladpath.data.semantic_diff import compare_snapshots
from rladpath.data.manifest import read_manifest
from rladpath.domain.state import ADState

ROOT = Path(__file__).resolve().parents[1]


def v2_paths(dataset_id):
    """Backing directories of an active A3 Real V2 snapshot (must exist; no silent skip)."""
    config = yaml.safe_load((ROOT / f"configs/datasets/{dataset_id}.yaml").read_text(encoding="utf-8"))
    dataset_dir, manifest_path = ROOT / config["dataset_dir"], ROOT / config["manifest"]
    assert dataset_dir.is_dir() and manifest_path.is_file(), dataset_id
    return dataset_dir, manifest_path


def test_a3_acl_abuse_addmember_semantics():
    dataset_dir, manifest_path = v2_paths("A3_REAL_V2_ACL_ABUSE")

    data = load_dataset(dataset_dir, manifest_path)
    graph = build_multigraph(data, action_model_version="a3-capabilities-v2")
    actions = build_action_candidates(graph)

    scenario_file = ROOT / "configs/scenarios/a3_real_v2_acl_addmember.yaml"
    scenario = yaml.safe_load(scenario_file.read_text(encoding="utf-8"))

    entry, target = validate_scenario(scenario, scenario["dataset_id"], graph, actions)
    env = AttackPathEnv(graph, actions, entry, target, max_steps=10, goal_mode="MEMBERSHIP_REACHED")

    plan_result = plan(env, max_states=100)
    assert plan_result["status"] == "found"
    assert plan_result["reachable"] is True
    assert plan_result["path_length"] == 1

    action_id = plan_result["path"][0]
    action = env.actions_dict[action_id]
    assert action["type"] == "ADD_MEMBER"
    assert action["capability"] == "AddMember"
    assert action["source"] == "S-1-5-21-1466586123-1960960237-480500863-1139"  # NHAN2.USER
    assert action["target"] == "S-1-5-21-1466586123-1960960237-480500863-1151"  # GG_A3_ACL_TARGET

    # Replay transition and verify dynamic state
    init_state = env.initial_state()
    next_state, reward, term, trunc, info = env.transition(init_state, action_id, 0)

    assert term is True
    assert info["valid_action"] is True
    assert (entry, target) in next_state.added_memberships
    # Target group is NOT directly in controlled_principals
    assert target not in next_state.controlled_principals
    # But membership is reflected in effective privileges
    eff = env.get_effective_privileges(next_state)
    assert target in eff

    validate_returned_path(scenario, env, plan_result["path"])


def test_a3_kerberoast_tgs_no_account_control():
    dataset_dir, manifest_path = v2_paths("A3_REAL_V2_KERBEROAST_ENABLED")

    data = load_dataset(dataset_dir, manifest_path)
    graph = build_multigraph(data, action_model_version="a3-capabilities-v2")
    actions = build_action_candidates(graph)

    scenario_file = ROOT / "configs/scenarios/a3_real_v2_kerberoast_tgs.yaml"
    scenario = yaml.safe_load(scenario_file.read_text(encoding="utf-8"))

    entry, target = validate_scenario(scenario, scenario["dataset_id"], graph, actions)
    env = AttackPathEnv(graph, actions, entry, target, max_steps=10, goal_mode="TGS_ACQUIRED")

    plan_result = plan(env, max_states=100)
    assert plan_result["status"] == "found"
    assert plan_result["reachable"] is True
    assert plan_result["path_length"] == 1

    action_id = plan_result["path"][0]
    action = env.actions_dict[action_id]
    assert action["type"] == "KERBEROAST"
    assert action["capability"] == "hasspn"
    assert action["target"] == "S-1-5-21-1466586123-1960960237-480500863-1116"  # SVC_SQL

    # Replay transition and verify TGS acquired without account control
    init_state = env.initial_state()
    next_state, reward, term, trunc, info = env.transition(init_state, action_id, 0)

    assert term is True
    assert target in next_state.obtained_tickets
    # CRITICAL: Target account is NOT controlled
    assert target not in next_state.controlled_principals
    assert env.is_goal(next_state) is True

    # If goal mode were OBJECT_CONTROL, next_state is NOT a goal!
    obj_env = AttackPathEnv(graph, actions, entry, target, max_steps=10, goal_mode="OBJECT_CONTROL")
    assert obj_env.is_goal(next_state) is False

    validate_returned_path(scenario, env, plan_result["path"])


def test_a3_restored_vs_baseline_semantic_diff():
    for scenario in ("ACL", "KERBEROAST"):
        _assert_restored_matches_baseline(scenario)


def _assert_restored_matches_baseline(scenario):
    base_dir, base_path = v2_paths(f"A3_REAL_V2_{scenario}_BASELINE")
    rest_dir, rest_path = v2_paths(f"A3_REAL_V2_{scenario}_RESTORED")

    base_manifest = read_manifest(base_path)
    rest_manifest = read_manifest(rest_path)
    base_data = load_dataset(base_dir, base_path)
    rest_data = load_dataset(rest_dir, rest_path)

    base_graph = build_multigraph(base_data, action_model_version="a3-capabilities-v2")
    rest_graph = build_multigraph(rest_data, action_model_version="a3-capabilities-v2")
    base_actions = build_action_candidates(base_graph)
    rest_actions = build_action_candidates(rest_graph)

    diff = compare_snapshots(base_manifest["dataset_id"], rest_manifest["dataset_id"],
                             base_data, rest_data, base_graph, rest_graph,
                             base_actions, rest_actions,
                             base_manifest, rest_manifest)

    # Identical structure after restoration
    assert diff["nodes_added"] == []
    assert diff["nodes_removed"] == []
    assert diff["edges_added"] == []
    assert diff["edges_removed"] == []
    assert diff["actions_added"] == []
    assert diff["actions_removed"] == []
    # Only volatile property changes allowed (lastlogon)
    for v in diff["volatile_property_changes"]:
        assert v["property"] in ("lastlogon", "lastlogontimestamp")


def test_a3_preflight_gates():
    cfg_acl = ROOT / "configs/datasets/A3_REAL_V2_ACL_ABUSE.yaml"
    scen_acl = [ROOT / "configs/scenarios/a3_real_v2_acl_addmember.yaml"]
    rep_acl = preflight(cfg_acl, scen_acl, ROOT)
    assert rep_acl["gates"]["r1_ready"] is True
    assert rep_acl["scenarios"][0]["expectation_met"] is True

    cfg_kerb = ROOT / "configs/datasets/A3_REAL_V2_KERBEROAST_ENABLED.yaml"
    scen_kerb = [ROOT / "configs/scenarios/a3_real_v2_kerberoast_tgs.yaml"]
    rep_kerb = preflight(cfg_kerb, scen_kerb, ROOT)
    assert rep_kerb["gates"]["r1_ready"] is True
    assert rep_kerb["scenarios"][0]["expectation_met"] is True
