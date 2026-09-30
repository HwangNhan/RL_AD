"""Endpoint policy, immutable projection, deterministic analysis and dataset tests."""

import json
from copy import deepcopy
from pathlib import Path

import networkx as nx
import pytest

from scripts.analyze_attack_graph import analyze_graph
from src.adsynth_loader import load_adsynth_jsonl
from src.attack_graph_builder import (
    build_attack_graph,
    load_relation_policy,
    summarize_filtering,
    validate_attack_graph,
)

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets/adsynth/raw/vul_1k_seed_1.jsonl"
POLICY = ROOT / "config/attack_relations_v1.json"
PRINCIPALS = ["User", "Computer", "Group", "Compromised"]
COMPUTER_RIGHTS = ["AdminTo", "CanRDP", "CanPSRemote", "ExecuteDCOM", "SQLAdmin",
                   "ReadLAPSPassword", "AllowedToAct", "AllowedToDelegate"]
ACL_RIGHTS = ["GenericAll", "GenericWrite", "WriteDacl", "WriteOwner", "Owns", "AllExtendedRights"]


@pytest.fixture
def policy():
    return load_relation_policy(POLICY)


def make_graph(source_type="User", target_type="Group", relation="MemberOf"):
    graph = nx.MultiDiGraph()
    graph.graph["source"] = {"name": "fixture"}
    graph.add_node("source", node_type=source_type, labels=["Base", source_type],
                   enabled=True, owned=False, properties={"nested": [1]})
    graph.add_node("destination", node_type=target_type, properties={"name": "fixture"})
    graph.add_node("isolated", node_type="User", enabled=True, owned=False)
    graph.add_node("target-x", node_type="Group", objectid="S-1-5-21-123-512",
                   name="DOMAIN ADMINS@FIXTURE", properties={"objectid": "S-1-5-21-123-512"})
    graph.add_edge("source", "destination", key="edge-id", relation=relation,
                   properties={"isacl": False, "nested": {"items": [1]}})
    return graph


@pytest.mark.parametrize("source_type", PRINCIPALS)
def test_memberof_valid_endpoint(policy, source_type):
    graph = make_graph(source_type=source_type)
    attack = build_attack_graph(graph, policy)
    assert set(attack.edges(keys=True)) == {("source", "destination", "edge-id")}


@pytest.mark.parametrize("source_type,target_type", [("User", "Computer"), ("OU", "Group")])
def test_memberof_mismatch(policy, source_type, target_type):
    graph = make_graph(source_type, target_type)
    assert build_attack_graph(graph, policy).number_of_edges() == 0
    assert summarize_filtering(graph, policy)["excluded_by_reason"]["endpoint_mismatch"] == 1


@pytest.mark.parametrize("source_type,target_type,relation", [
    ("OU", "User", "Contains"), ("Domain", "OU", "Contains"),
    ("Container", "GPO", "Contains"), ("GPO", "OU", "GpLink"), ("GPO", "Domain", "GpLink"),
])
def test_structural_edges_excluded(policy, source_type, target_type, relation):
    graph = make_graph(source_type, target_type, relation)
    assert build_attack_graph(graph, policy).number_of_edges() == 0
    assert summarize_filtering(graph, policy)["excluded_by_reason"]["structural"] == 1


def test_has_session_direction_and_anomaly(policy):
    graph = make_graph("Computer", "User", "HasSession")
    graph.add_edge("destination", "source", key="reversed", relation="HasSession", properties={})
    attack = build_attack_graph(graph, policy)
    assert attack.has_edge("source", "destination", "edge-id")
    assert not attack.has_edge("destination", "source")
    anomalies = summarize_filtering(graph, policy)["endpoint_anomalies"]
    assert len(anomalies) == 1
    assert anomalies[0]["edge_id"] == "reversed"
    assert (anomalies[0]["source_type"], anomalies[0]["target_type"]) == ("User", "Computer")


@pytest.mark.parametrize("relation", COMPUTER_RIGHTS)
@pytest.mark.parametrize("source_type", PRINCIPALS)
def test_computer_rights_direct(policy, source_type, relation):
    graph = make_graph(source_type, "Computer", relation)
    assert build_attack_graph(graph, policy).number_of_edges() == 1


@pytest.mark.parametrize("relation", ACL_RIGHTS)
@pytest.mark.parametrize("target_type", ["User", "Group", "Computer"])
def test_acl_rights_direct(policy, relation, target_type):
    graph = make_graph("User", target_type, relation)
    assert build_attack_graph(graph, policy).number_of_edges() == 1


@pytest.mark.parametrize("target_type", ["OU", "Domain", "Container", "GPO"])
@pytest.mark.parametrize("relation", ACL_RIGHTS + COMPUTER_RIGHTS + ["ForceChangePassword", "AddMember", "AddSelf"])
def test_scope_permissions_conditional(policy, relation, target_type):
    graph = make_graph("Group", target_type, relation)
    assert build_attack_graph(graph, policy).number_of_edges() == 0
    assert summarize_filtering(graph, policy)["excluded_by_reason"]["conditional"] == 1


@pytest.mark.parametrize("relation,target_type", [
    ("ForceChangePassword", "User"), ("AddMember", "Group"), ("AddSelf", "Group"),
])
def test_password_and_membership_direct(policy, relation, target_type):
    assert build_attack_graph(make_graph("User", target_type, relation), policy).number_of_edges() == 1


@pytest.mark.parametrize("relation", ["GetChanges", "GetChangesAll"])
def test_replication_rights_never_direct(policy, relation):
    graph = make_graph("Group", "Domain", relation)
    assert build_attack_graph(graph, policy).number_of_edges() == 0
    assert summarize_filtering(graph, policy)["excluded_by_reason"]["conditional"] == 1


def test_replication_pair_does_not_invent_dcsync(policy):
    graph = make_graph("Group", "Domain", "GetChanges")
    graph.add_edge("source", "destination", key="replicate-all", relation="GetChangesAll")
    assert build_attack_graph(graph, policy).number_of_edges() == 0
    assert summarize_filtering(graph, policy)["excluded_by_reason"]["conditional"] == 2


@pytest.mark.parametrize("relation", COMPUTER_RIGHTS + ACL_RIGHTS + ["ForceChangePassword", "AddMember", "AddSelf"])
def test_invalid_permission_source_rejected(policy, relation):
    graph = make_graph("GPO", "Computer", relation)
    assert build_attack_graph(graph, policy).number_of_edges() == 0
    assert summarize_filtering(graph, policy)["excluded_by_reason"]["endpoint_mismatch"] == 1


def test_unknown_relation_unsupported(policy):
    graph = make_graph(relation="UnknownRelation")
    assert build_attack_graph(graph, policy).number_of_edges() == 0
    assert summarize_filtering(graph, policy)["excluded_by_reason"]["unsupported"] == 1


def test_no_mutation_and_preserves_keys_properties_and_targets(policy):
    graph = make_graph()
    graph.add_edge("source", "destination", key="parallel", relation="MemberOf",
                   properties={"key": "raw-key"}, raw_properties={"original": [1]})
    graph.add_edge("destination", "destination", key="self-loop", relation="MemberOf", properties={})
    before = deepcopy(graph)
    attack = build_attack_graph(graph, policy)
    summarize_filtering(graph, policy)
    assert nx.utils.graphs_equal(graph, before)
    assert set(attack) == {"source", "destination", "target-x"}
    assert attack.degree("target-x") == 0
    assert attack.number_of_edges() == 3
    for u, v, key, attrs in attack.edges(keys=True, data=True):
        original = graph.edges[u, v, key]
        assert attrs["relation"] == original["relation"]
        assert attrs["properties"] == original["properties"]
        assert attrs["raw_properties"] == original.get("raw_properties", original["properties"])
        assert attrs["policy_classification"] == "direct"
        assert attrs["policy_rule_version"] == "1.0"
        assert not {"cost", "risk", "detection_probability"} & attrs.keys()
    for _, attrs in attack.nodes(data=True):
        assert not {"cost", "risk", "detection_probability"} & attrs.keys()
    attack.nodes["source"]["properties"]["nested"].append(2)
    attack.edges["source", "destination", "edge-id"]["raw_properties"]["nested"]["items"].append(2)
    attack.edges["source", "destination", "parallel"]["raw_properties"]["original"].append(2)
    attack.graph["source"]["name"] = "changed"
    assert nx.utils.graphs_equal(graph, before)


@pytest.mark.parametrize("change", ["edge", "missing-edge", "extra-node", "missing-target", "metadata", "properties", "cost"])
def test_validator_detects_drift(policy, change):
    graph = make_graph()
    attack = build_attack_graph(graph, policy)
    if change == "edge":
        attack.add_edge("destination", "source", key="new", relation="MemberOf")
    elif change == "missing-edge":
        attack.remove_edge("source", "destination", "edge-id")
    elif change == "extra-node":
        attack.add_node("extra")
    elif change == "missing-target":
        attack.remove_node("target-x")
    else:
        attrs = attack.edges["source", "destination", "edge-id"]
        if change == "metadata":
            attrs["policy_rule_version"] = "2.0"
        elif change == "properties":
            attrs["raw_properties"] = {}
        else:
            attrs["cost"] = 1
    with pytest.raises(ValueError):
        validate_attack_graph(attack, graph, policy)


@pytest.mark.parametrize("change", ["version", "classification", "source_url", "missing", "overlap", "empty-types"])
def test_policy_validation(tmp_path, policy, change):
    if change == "version":
        policy["version"] = "2.0"
    elif change == "missing":
        del policy["rules"][0]["rationale"]
    elif change == "overlap":
        policy["rules"].append(deepcopy(policy["rules"][0]))
    elif change == "empty-types":
        policy["rules"][0]["allowed_source_types"] = []
    else:
        policy["rules"][0][change] = "invalid"
    path = tmp_path / "bad-policy.json"
    path.write_text(json.dumps(policy), encoding="utf-8")
    with pytest.raises(ValueError):
        load_relation_policy(path)


def test_report_deterministic_bfs_and_candidate_population(policy):
    graph = make_graph()
    graph.add_edge("destination", "target-x", key="z", relation="MemberOf", properties={})
    graph.add_edge("destination", "target-x", key="a", relation="MemberOf", properties={})
    graph.add_node("2", node_type="User", enabled=[True], owned=False)
    graph.add_node("3", node_type="User", enabled=True, owned=True)
    graph.add_node("4", node_type="User", enabled=True, owned=False, highvalue=True)
    graph.add_node("5", node_type="User", enabled=True, owned=False, admincount=True)
    for n in ["2", "3", "4", "5"]:
        graph.add_edge(n, "target-x", key=f"e-{n}", relation="MemberOf", properties={})
    reordered = nx.MultiDiGraph()
    reordered.add_nodes_from(reversed(list(graph.nodes(data=True))))
    reordered.add_edges_from(reversed(list(graph.edges(keys=True, data=True))))
    first, second = analyze_graph(graph, policy), analyze_graph(reordered, policy)
    assert first == second
    assert first["enabled_non_owned_users"] == 4
    assert first["preliminary_low_privilege_users"] == 2
    assert first["low_privilege_users_reaching_targets"] == 1
    assert first["low_privilege_users_not_reaching_targets"] == 1  # Pruned isolated user still counted.
    path = first["bfs_paths"][0]
    assert path["nodes"] == ["source", "destination", "target-x"]
    assert path["shortest_path_length"] == 2
    assert path["edges"][-1]["edge_id"] == "a"
    assert first["filtering"]["kept_edges"] + first["filtering"]["excluded_edges"] == graph.number_of_edges()


def test_multiple_targets_union_and_shortest_target(policy):
    graph = make_graph()
    graph.add_node("target-y", node_type="Group", objectid="S-1-5-21-456-512", name="DOMAIN ADMINS@OTHER")
    graph.add_edge("source", "target-y", key="short", relation="MemberOf")
    graph.add_edge("destination", "target-x", key="long", relation="MemberOf")
    report = analyze_graph(graph, policy)
    assert len(report["domain_admin_targets"]) == 2
    assert report["reachability_comparison"]["attack_graph_nodes"] == 2
    assert report["bfs_paths"][0]["target"] == "target-y"
    assert report["bfs_paths"][0]["shortest_path_length"] == 1


def test_bfs_sample_cap_and_numeric_order(policy):
    graph = make_graph()
    for i in reversed(range(12)):
        node = str(i)
        graph.add_node(node, node_type="User", enabled=True, owned=False)
        graph.add_edge(node, "target-x", key=f"direct-{i}", relation="MemberOf")
    report = analyze_graph(graph, policy)
    assert report["reachable_start_candidate_ids"] == [str(i) for i in range(12)]
    assert [path["start"] for path in report["bfs_paths"]] == [str(i) for i in range(10)]


@pytest.mark.skipif(not DATASET.exists(), reason="ADSynth dataset not installed")
def test_integration_real_dataset(policy):
    graph = load_adsynth_jsonl(DATASET)
    before = deepcopy(graph)
    attack = build_attack_graph(graph, policy)
    report = analyze_graph(graph, policy)
    assert graph.number_of_nodes() == 1107 and graph.number_of_edges() == 7128
    assert "70" in attack and attack.nodes["70"]["objectid"].endswith("-512")
    assert attack.number_of_nodes() == 973 and attack.number_of_edges() == 5787
    assert nx.utils.graphs_equal(graph, before)
    assert len(report["bfs_paths"]) <= 10
    targets = [target["id"] for target in report["domain_admin_targets"]]
    for path in report["bfs_paths"]:
        assert path["target"] in targets
        assert path["shortest_path_length"] == min(
            nx.shortest_path_length(attack, path["start"], t)
            for t in targets if nx.has_path(attack, path["start"], t))
    assert report["filtering"]["kept_edges"] + report["filtering"]["excluded_edges"] == 7128
    assert report["filtering"]["excluded_by_reason"] == {
        "structural": 1106, "conditional": 224, "unsupported": 0, "endpoint_mismatch": 11,
    }
    assert report["enabled_non_owned_users"] == 469
    assert report["preliminary_low_privilege_users"] == 421
    assert report["low_privilege_users_reaching_targets"] == 147
    assert report["reachability_comparison"]["attack_graph_nodes"] == 163
    assert (report["low_privilege_users_reaching_targets"] + report["low_privilege_users_not_reaching_targets"]
            == report["preliminary_low_privilege_users"])
