#!/usr/bin/env python3
"""Analyze the Phase 4B direct-edge MVP without environment changes or training."""

import argparse
import hashlib
import json
import sys
from collections import deque
from pathlib import Path

import networkx as nx

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.adsynth_analysis import find_domain_admin_nodes, find_nodes_reaching_targets
from src.adsynth_loader import load_adsynth_jsonl
from src.attack_graph_builder import build_attack_graph, load_relation_policy, stable_id_key, summarize_filtering


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _bfs_path(graph: nx.MultiDiGraph, start: str, targets: set[str]) -> dict:
    """Shortest unweighted path; ties use sorted neighbor IDs and edge keys."""
    queue = deque([start])
    parent = {start: None}
    while queue:
        node = queue.popleft()
        if node in targets:
            path = [node]
            while parent[path[-1]] is not None:
                path.append(parent[path[-1]])
            path.reverse()
            steps = []
            for u, v in zip(path, path[1:]):
                key = min(graph[u][v], key=str)
                steps.append({"source": u, "target": v, "edge_id": key,
                              "relation": graph[u][v][key]["relation"]})
            return {"start": start, "target": node, "nodes": path,
                    "edges": steps, "shortest_path_length": len(steps)}
        for neighbor in sorted(graph.successors(node), key=stable_id_key):
            if neighbor not in parent:
                parent[neighbor] = node
                queue.append(neighbor)
    raise ValueError(f"No path from {start!r} to any Domain Admin target")


def analyze_graph(full_graph: nx.MultiDiGraph, policy: dict) -> dict:
    """Produce a reproducible JSON-compatible report, counting candidates in full graph."""
    attack_graph = build_attack_graph(full_graph, policy)
    targets = sorted(find_domain_admin_nodes(full_graph), key=stable_id_key)
    full_reaching = find_nodes_reaching_targets(full_graph, targets)
    attack_reaching = find_nodes_reaching_targets(attack_graph, targets)
    # Preserve Phase 4A candidate semantics; do not coerce list-valued enabled.
    enabled = {n for n, d in full_graph.nodes(data=True)
               if d.get("node_type") == "User" and d.get("enabled") is True
               and d.get("owned") is not True}
    low_privilege = {n for n in enabled
                     if full_graph.nodes[n].get("highvalue") is not True
                     and full_graph.nodes[n].get("admincount") is not True}
    reachable_candidates = sorted(low_privilege & attack_reaching, key=stable_id_key)
    return {
        "model": "MVP based on direct-edge policy; not a complete BloodHound simulation",
        "policy_version": policy["version"],
        "path_metric": "Unweighted BFS minimum edge count; not cost/risk optimal paths",
        "limitations": [
            "Direct classification is a modeling assumption, not proof of executable exploitation.",
            "No scope expansion, DCSync composition, session freshness or host-control state is modeled.",
            "Only enabled is True qualifies; bool([False]) is True and must not be used.",
            "Candidates are preliminary; low privilege excludes only highvalue/admincount is True.",
            "No costs, risks, detection probabilities or RL training are introduced.",
        ],
        "full_graph": {"nodes": full_graph.number_of_nodes(), "edges": full_graph.number_of_edges(),
                       "self_loops": nx.number_of_selfloops(full_graph)},
        "attack_graph": {"nodes": attack_graph.number_of_nodes(), "edges": attack_graph.number_of_edges(),
                         "self_loops": nx.number_of_selfloops(attack_graph)},
        "filtering": summarize_filtering(full_graph, policy),
        "domain_admin_targets": [{"id": n, "name": full_graph.nodes[n].get("name"),
                                  "objectid": full_graph.nodes[n]["objectid"]} for n in targets],
        "candidate_criteria": {
            "enabled_non_owned": "node_type == User, enabled is True, owned is not True (Phase 4A semantics)",
            "preliminary_low_privilege": "enabled_non_owned and highvalue is not True and admincount is not True",
            "population": "Full graph, including candidates removed from attack graph as isolated nodes",
        },
        "enabled_non_owned_users": len(enabled),
        "preliminary_low_privilege_users": len(low_privilege),
        "low_privilege_users_reaching_targets": len(reachable_candidates),
        "low_privilege_users_not_reaching_targets": len(low_privilege - attack_reaching),
        "reachable_start_candidate_ids": reachable_candidates,
        "start_candidate_samples": [{"id": n, "name": full_graph.nodes[n].get("name")}
                                    for n in reachable_candidates[:10]],
        "bfs_paths": [_bfs_path(attack_graph, n, set(targets)) for n in reachable_candidates[:10]],
        "reachability_comparison": {
            "definition": "Union of ancestors of all targets; excludes all target nodes",
            "full_graph_nodes": len(full_reaching),
            "attack_graph_nodes": len(attack_reaching),
            "full_graph_nodes_including_targets": len(full_reaching | set(targets)),
            "attack_graph_nodes_including_targets": len(attack_reaching | set(targets)),
            "full_graph_low_privilege_users": len(low_privilege & full_reaching),
            "attack_graph_low_privilege_users": len(low_privilege & attack_reaching),
            "low_privilege_users_losing_reachability": len(low_privilege & (full_reaching - attack_reaching)),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() in {args.dataset.resolve(), args.policy.resolve()}:
        parser.error("--output must not overwrite the dataset or policy")
    report = analyze_graph(load_adsynth_jsonl(args.dataset), load_relation_policy(args.policy))
    report["inputs"] = {"dataset": args.dataset.as_posix(), "dataset_sha256": _sha256(args.dataset),
                        "policy": args.policy.as_posix(), "policy_sha256": _sha256(args.policy)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True) + "\n",
                           encoding="utf-8")
    summary = {key: report[key] for key in (
        "model", "full_graph", "attack_graph", "enabled_non_owned_users",
        "preliminary_low_privilege_users", "low_privilege_users_reaching_targets",
        "low_privilege_users_not_reaching_targets", "reachability_comparison")}
    summary["excluded_by_reason"] = report["filtering"]["excluded_by_reason"]
    summary["kept_by_relation"] = report["filtering"]["kept_by_relation"]
    print(json.dumps(summary, indent=2, sort_keys=True))
    print(f"Full report (all endpoint anomalies and up to 10 BFS paths): {args.output}")


if __name__ == "__main__":
    main()
