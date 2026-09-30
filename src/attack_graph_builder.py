"""Build an independent ADSynth graph using an explicit direct-edge MVP policy."""

import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlparse

import networkx as nx

from src.adsynth_analysis import find_domain_admin_nodes


def stable_id_key(value: str) -> tuple:
    """Numeric IDs first, followed by text IDs; ties retain their exact spelling."""
    return (0, int(value), value) if value.isdigit() else (1, 0, value)


def _compile_policy(policy: dict) -> tuple[dict, set]:
    if not isinstance(policy, dict) or policy.get("version") != "1.0":
        raise ValueError("Policy must be an object with version '1.0'")
    rules = policy.get("rules")
    if not isinstance(rules, list) or not rules:
        raise ValueError("Policy rules must be a nonempty list")
    index, relations = {}, set()
    for i, rule in enumerate(rules, 1):
        prefix = f"Policy rule {i}"
        if not isinstance(rule, dict):
            raise ValueError(f"{prefix} must be an object")
        for field in ("relation", "classification", "rationale", "source_url"):
            if not isinstance(rule.get(field), str) or not rule[field].strip():
                raise ValueError(f"{prefix}: missing or invalid {field}")
        if rule["classification"] not in {"direct", "conditional", "structural", "unsupported"}:
            raise ValueError(f"{prefix}: invalid classification")
        source = urlparse(rule["source_url"])
        if (source.scheme != "https" or source.netloc != "bloodhound.specterops.io"
                or not source.path.startswith("/resources/edges/")):
            raise ValueError(f"{prefix}: source_url must be an official SpecterOps edge URL")
        for field in ("allowed_source_types", "allowed_target_types"):
            values = rule.get(field)
            if (not isinstance(values, list) or not values
                    or any(not isinstance(v, str) or not v or v == "*" for v in values)
                    or len(set(values)) != len(values)):
                raise ValueError(f"{prefix}: {field} must contain unique explicit type strings")
        relations.add(rule["relation"])
        for source_type in rule["allowed_source_types"]:
            for target_type in rule["allowed_target_types"]:
                key = (rule["relation"], source_type, target_type)
                if key in index:
                    raise ValueError(f"{prefix}: overlapping endpoint rule {key}")
                index[key] = rule
    return index, relations


def load_relation_policy(path: str | Path) -> dict:
    """Read and validate policy schema and unambiguous endpoint combinations."""
    with Path(path).open(encoding="utf-8") as stream:
        policy = json.load(stream)
    _compile_policy(policy)
    return policy


def _check_graph(graph: nx.MultiDiGraph) -> None:
    if not isinstance(graph, nx.MultiDiGraph):
        raise ValueError("Expected a networkx.MultiDiGraph")
    if any(not isinstance(n, str) for n in graph):
        raise ValueError("ADSynth node IDs must be strings")


def _classified_edges(graph, index, relations):
    edges = sorted(graph.edges(keys=True, data=True), key=lambda e: (
        stable_id_key(e[0]), stable_id_key(e[1]), str(e[2])))
    for u, v, key, attrs in edges:
        relation = attrs.get("relation")
        source_type = graph.nodes[u].get("node_type")
        target_type = graph.nodes[v].get("node_type")
        rule = index.get((relation, source_type, target_type))
        classification = (rule["classification"] if rule else
                          "endpoint_mismatch" if relation in relations else "unsupported")
        yield u, v, key, attrs, classification, rule


def _copied_attributes(attrs: dict) -> dict:
    copied = deepcopy(attrs)
    # Phase 4A stores source JSON properties under 'properties'. Keep that field
    # as well as the explicit raw_properties name, without touching the source.
    if "raw_properties" not in copied:
        copied["raw_properties"] = deepcopy(attrs.get("properties", {}))
    return copied


def _edge_attributes(attrs: dict) -> dict:
    copied = _copied_attributes(attrs)
    copied.update(policy_classification="direct", policy_rule_version="1.0")
    return copied


def build_attack_graph(full_graph: nx.MultiDiGraph, policy: dict) -> nx.MultiDiGraph:
    """Deep-copy only direct edges, their endpoints, and all Domain Admin targets."""
    _check_graph(full_graph)
    index, relations = _compile_policy(policy)
    targets = find_domain_admin_nodes(full_graph)
    kept = [edge for edge in _classified_edges(full_graph, index, relations)
            if edge[4] == "direct"]
    nodes = set(targets)
    for u, v, *_ in kept:
        nodes.update((u, v))
    attack_graph = nx.MultiDiGraph()
    attack_graph.graph.update(deepcopy(full_graph.graph))
    for node in sorted(nodes, key=stable_id_key):
        attack_graph.add_node(node, **_copied_attributes(full_graph.nodes[node]))
    for u, v, key, attrs, _, _ in kept:
        attack_graph.add_edge(u, v, key=key)
        attack_graph.edges[u, v, key].update(_edge_attributes(attrs))
    validate_attack_graph(attack_graph, full_graph, policy)
    return attack_graph


def validate_attack_graph(
    attack_graph: nx.MultiDiGraph, full_graph: nx.MultiDiGraph, policy: dict,
) -> None:
    """Raise ValueError on policy, metadata, provenance, or node/edge-set drift."""
    _check_graph(full_graph)
    _check_graph(attack_graph)
    index, relations = _compile_policy(policy)
    expected_edges = {(u, v, key): attrs
                      for u, v, key, attrs, classification, _
                      in _classified_edges(full_graph, index, relations)
                      if classification == "direct"}
    if set(attack_graph.edges(keys=True)) != set(expected_edges):
        raise ValueError("Attack graph edges do not match the direct policy projection")
    expected_nodes = set(find_domain_admin_nodes(full_graph))
    for u, v, _ in expected_edges:
        expected_nodes.update((u, v))
    if set(attack_graph) != expected_nodes:
        raise ValueError("Attack graph must contain only retained endpoints and Domain Admin targets")
    for node in expected_nodes:
        if attack_graph.nodes[node] != _copied_attributes(full_graph.nodes[node]):
            raise ValueError(f"Node {node!r}: source attributes were not preserved")
    for edge, attrs in expected_edges.items():
        if attack_graph.edges[edge] != _edge_attributes(attrs):
            raise ValueError(f"Edge {edge!r}: source attributes or policy metadata changed")


def summarize_filtering(full_graph: nx.MultiDiGraph, policy: dict) -> dict:
    """Return deterministic counts and every endpoint mismatch, without truncation."""
    _check_graph(full_graph)
    index, relations = _compile_policy(policy)
    kept_relations, kept_endpoints, excluded_endpoints = Counter(), Counter(), Counter()
    excluded = dict.fromkeys(("structural", "conditional", "unsupported", "endpoint_mismatch"), 0)
    anomalies = []
    for u, v, key, attrs, classification, _ in _classified_edges(full_graph, index, relations):
        relation = attrs.get("relation")
        source_type, target_type = full_graph.nodes[u].get("node_type"), full_graph.nodes[v].get("node_type")
        if classification == "direct":
            kept_relations[relation] += 1
            kept_endpoints[relation, source_type, target_type] += 1
        else:
            excluded[classification] += 1
            excluded_endpoints[classification, relation, source_type, target_type] += 1
        if classification == "endpoint_mismatch":
            anomalies.append({
                "edge_id": key, "source": u, "target": v, "relation": relation,
                "source_type": source_type, "target_type": target_type,
                "reason": "No rule matches both endpoint types; direction left unchanged.",
                "raw_properties": deepcopy(attrs.get("raw_properties", attrs.get("properties", {}))),
            })
    return {
        "kept_edges": sum(kept_relations.values()),
        "excluded_edges": sum(excluded.values()),
        "kept_by_relation": dict(sorted(kept_relations.items())),
        "kept_by_relation_and_endpoint": [
            dict(relation=r, source_type=s, target_type=t, count=count)
            for (r, s, t), count in sorted(kept_endpoints.items(), key=lambda item: repr(item[0]))],
        "excluded_by_reason": excluded,
        "excluded_by_reason_relation_and_endpoint": [
            dict(reason=reason, relation=r, source_type=s, target_type=t, count=count)
            for (reason, r, s, t), count in sorted(excluded_endpoints.items(), key=lambda item: repr(item[0]))],
        "endpoint_anomalies": anomalies,
    }
