"""Domain Admin identification and full-graph reachability tests."""

import json

import networkx as nx
import pytest

from scripts.profile_adsynth_graph import (
    find_domain_admin_nodes,
    find_nodes_reaching_targets,
    profile_dataset,
)


def test_enabled_requires_literal_true(tmp_path, capsys):
    records = [{
        "type": "node", "id": "target", "labels": ["Group"],
        "properties": {"objectid": "S-1-5-21-512", "name": "DOMAIN ADMINS@EXAMPLE.COM"},
    }]
    values = [True, [True], [False], None, False, 1, "true"]
    for i, enabled in enumerate(values):
        records.append({
            "type": "node", "id": f"user-{i}", "labels": ["User"],
            "properties": {"name": f"USER-{i}", "enabled": enabled, "owned": False},
        })
    records.append({"type": "node", "id": "missing", "labels": ["User"],
                    "properties": {"name": "MISSING", "owned": False}})
    path = tmp_path / "enabled.jsonl"
    path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    profile_dataset(path, verbose=True)
    output = capsys.readouterr().out
    assert "Enabled non-owned users (node_type=User, enabled=True, owned!=True): 1" in output
    assert "Preliminary start candidates (low-privilege) (1):" in output
    candidates = [json.loads(line)["id"] for line in output.splitlines()
                  if line.startswith('{') and '"name": "USER-' in line]
    assert candidates == ["user-0"]
    for category in ["bool True: 1", "bool False: 1", "list [True]: 1",
                     "list [False]: 1", "missing/None: 2", "int 1: 1", "str 'true': 1"]:
        assert category in output
    assert "Only enabled is True" in output
    assert "Do not use bool(value): bool([False]) is True" in output


def test_domain_admin_arbitrary_id():
    graph = nx.MultiDiGraph()
    graph.add_node("target-x", node_type="Group", objectid="S-1-5-21-123-512",
                   name="DOMAIN ADMINS@EXAMPLE.COM")
    assert find_domain_admin_nodes(graph) == ["target-x"]


@pytest.mark.parametrize("name", ["Renamed group", "DOMAIN ADMINS", "", None])
def test_domain_admin_name_only_warns(name):
    graph = nx.MultiDiGraph()
    graph.add_node("target-x", node_type="Group", objectid="S-1-5-21-123-512", name=name)
    with pytest.warns(UserWarning, match="unexpected name"):
        assert find_domain_admin_nodes(graph) == ["target-x"]


@pytest.mark.parametrize("objectid", ["S-1-5-21-513", "S-1-5-21-5120",
                                       "S-1-5-21-512 ", "512", 512, None])
def test_name_and_dataset_id_do_not_override_objectid(objectid):
    graph = nx.MultiDiGraph()
    graph.add_node("70", node_type="Group", objectid=objectid,
                   name="DOMAIN ADMINS@EXAMPLE.COM")
    with pytest.raises(ValueError, match="No Domain Admin targets found"):
        find_domain_admin_nodes(graph)


@pytest.mark.parametrize("node_type", ["User", "Computer", None])
def test_non_group_not_target(node_type):
    graph = nx.MultiDiGraph()
    graph.add_node("target-x", node_type=node_type, objectid="S-1-5-21-123-512")
    with pytest.raises(ValueError, match="No Domain Admin targets found"):
        find_domain_admin_nodes(graph)


def test_no_target():
    with pytest.raises(ValueError, match="No Domain Admin targets found"):
        find_domain_admin_nodes(nx.MultiDiGraph())


def test_single_target_reachability():
    graph = nx.MultiDiGraph([("a", "b"), ("b", "target-x"), ("target-x", "downstream")])
    graph.add_node("isolated")
    assert find_nodes_reaching_targets(graph, ["target-x"]) == {"a", "b"}
    assert find_nodes_reaching_targets(graph, ["target-x"], True) == {"a", "b", "target-x"}


@pytest.mark.parametrize("include_targets", [False, True])
def test_multiple_targets_union_and_target_exclusion(include_targets):
    graph = nx.MultiDiGraph([
        ("shared", "target-x"), ("shared", "target-y"),
        ("a", "target-x"), ("b", "target-y"),
        ("target-x", "target-y"), ("target-y", "target-x"),
    ])
    graph.add_edge("shared", "target-x")  # Parallel edges must not inflate counts.
    expected = {"shared", "a", "b"}
    if include_targets:
        expected |= {"target-x", "target-y"}
    assert find_nodes_reaching_targets(
        graph, ["target-x", "target-y", "target-x"], include_targets
    ) == expected


@pytest.mark.parametrize("include_targets", [False, True])
def test_missing_target(include_targets):
    graph = nx.MultiDiGraph()
    graph.add_node("present")
    with pytest.raises(ValueError, match="Target 'missing' does not exist in graph"):
        find_nodes_reaching_targets(graph, ["present", "missing"], include_targets)


def test_profile_uses_sid_targets_and_union(tmp_path, capsys):
    records = [
        {"type": "node", "id": node_id, "labels": ["Group"],
         "properties": {"objectid": sid, "name": "DOMAIN ADMINS@EXAMPLE.COM"}}
        for node_id, sid in [("target-x", "S-1-5-21-1-512"),
                             ("target-y", "S-1-5-21-2-512"), ("a", "S-1-5-21-1-513")]
    ]
    records += [
        {"type": "relationship", "id": f"edge-{i}", "label": "MemberOf",
         "start": {"id": "a"}, "end": {"id": target}}
        for i, target in enumerate(["target-x", "target-y"])
    ]
    path = tmp_path / "graph.jsonl"
    path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    profile_dataset(path)
    output = capsys.readouterr().out
    assert "Preliminary start candidates (low-privilege) (0):" in output
    assert "Full-graph nodes capable of reaching at least one Domain Admin, excluding targets: 1" in output
    assert "Full-graph nodes capable including targets: 3" in output
    assert "not yet an attack-only graph" in output


def test_profile_verbose_and_candidates(tmp_path, capsys):
    records = []
    # Create 15 low-privilege candidates
    for i in range(1, 16):
        records.append({
            "type": "node", "id": str(i), "labels": ["User"],
            "properties": {"name": f"U{i}", "enabled": True, "owned": False}
        })
    # Create 5 high-value but enabled non-owned users
    for i in range(16, 21):
        records.append({
            "type": "node", "id": str(i), "labels": ["User"],
            "properties": {"name": f"HU{i}", "enabled": True, "owned": False, "highvalue": True}
        })
    # Create 1 Domain Admin
    records.append({
        "type": "node", "id": "target", "labels": ["Group"],
        "properties": {"objectid": "S-1-5-21-512", "name": "DOMAIN ADMINS@EXAMPLE.COM"}
    })
    path = tmp_path / "graph.jsonl"
    path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    
    # Test default output (max 10)
    profile_dataset(path, verbose=False)
    out1 = capsys.readouterr().out
    assert "Enabled non-owned users (node_type=User, enabled=True, owned!=True): 20" in out1
    assert "Preliminary low-privilege candidates (excluding highvalue/admincount): 15" in out1
    assert "Difference (5) is due to users having highvalue or admincount properties." in out1
    assert "These are still preliminary candidates, not final start nodes." in out1
    assert "Preliminary start candidates (low-privilege) (15):" in out1
    assert "... and 5 more. Use --verbose to see all." in out1
    assert out1.count('"name": "U') == 10  # printed exactly 10 low-privilege candidates
    
    # Test verbose output
    profile_dataset(path, verbose=True)
    out2 = capsys.readouterr().out
    assert "... and 5 more. Use --verbose to see all." not in out2
    assert out2.count('"name": "U') == 15  # printed all 15 low-privilege candidates

