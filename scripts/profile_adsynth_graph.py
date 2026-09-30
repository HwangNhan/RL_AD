#!/usr/bin/env python3
"""Profile an ADSynth JSONL dataset."""

import argparse
import hashlib
import json
import sys
import warnings
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import networkx as nx

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.adsynth_loader import load_adsynth_jsonl


def find_domain_admin_nodes(graph: nx.MultiDiGraph) -> list[str]:
    """Identify Domain Admin groups by the exact objectid suffix, not name or ID."""
    targets = []
    for node_id, attrs in graph.nodes(data=True):
        objectid = attrs.get("objectid")
        if (attrs.get("node_type") == "Group"
                and isinstance(objectid, str) and objectid.endswith("-512")):
            targets.append(node_id)
            name = attrs.get("name")
            if not isinstance(name, str) or not name.startswith("DOMAIN ADMINS@"):
                warnings.warn(
                    f"Domain Admin target {node_id!r} has unexpected name {name!r}; "
                    "expected a name starting with 'DOMAIN ADMINS@'. "
                    "Target retained based on Group type and objectid suffix '-512'.",
                    UserWarning,
                    stacklevel=2,
                )
    if not targets:
        raise ValueError(
            "No Domain Admin targets found: expected node_type='Group' "
            "with a string objectid ending exactly in '-512'."
        )
    return targets


def find_nodes_reaching_targets(
    graph: nx.MultiDiGraph,
    target_ids: Iterable[str],
    include_targets: bool = False,
) -> set[str]:
    """Union directed ancestors, excluding all target nodes unless requested."""
    targets = set(target_ids)
    for target in targets:
        if target not in graph:
            raise ValueError(f"Target {target!r} does not exist in graph")
    reachable = set()
    for target in targets:
        reachable.update(nx.ancestors(graph, target))
    return reachable | targets if include_targets else reachable - targets


def profile_dataset(path: Path, verbose: bool = False) -> None:
    # 1. SHA-256
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256.update(chunk)
    hash_str = sha256.hexdigest()

    # Strict loading rejects duplicate IDs and dangling endpoints before profiling.
    graph = load_adsynth_jsonl(path)
    total_records = graph.number_of_nodes() + graph.number_of_edges()
    dup_ids = 0
    dangling_refs = 0
    self_loops = nx.number_of_selfloops(graph)

    # Statistics
    node_types = Counter([d.get("node_type") for _, d in graph.nodes(data=True)])
    relations = Counter([d.get("relation") for _, _, d in graph.edges(data=True)])

    endpoint_types = Counter()
    for u, v, d in graph.edges(data=True):
        u_type = graph.nodes[u].get("node_type", "Unknown")
        v_type = graph.nodes[v].get("node_type", "Unknown")
        rel = d.get("relation", "Unknown")
        endpoint_types[f"{u_type} -[{rel}]-> {v_type}"] += 1

    highvalue_nodes = [n for n, d in graph.nodes(data=True) if d.get("highvalue") is True]
    domain_admins = find_domain_admin_nodes(graph)

    enabled_non_owned_users = []
    preliminary_low_privilege_candidates = []
    user_enabled_values = Counter()
    
    for n, d in graph.nodes(data=True):
        if d.get("node_type") == "User":
            enabled = d.get("enabled")
            category = ("missing/None" if enabled is None
                        else f"{type(enabled).__name__} {enabled!r}")
            user_enabled_values[category] += 1
        if d.get("node_type") == "User" and d.get("enabled") is True and d.get("owned") is not True:
            enabled_non_owned_users.append(n)
            if d.get("highvalue") is not True and d.get("admincount") is not True:
                preliminary_low_privilege_candidates.append(n)
                
    highvalue_nodes.sort(key=lambda x: int(x) if x.isdigit() else x)
    enabled_non_owned_users.sort(key=lambda x: int(x) if x.isdigit() else x)
    preliminary_low_privilege_candidates.sort(key=lambda x: int(x) if x.isdigit() else x)
    domain_admins.sort(key=lambda x: int(x) if x.isdigit() else x)

    # Structural reachability on all directed relationships, excluding the target.
    reachable = find_nodes_reaching_targets(graph, domain_admins)
    reachable_including_targets = find_nodes_reaching_targets(
        graph, domain_admins, include_targets=True
    )

    print(f"Dataset: {path.name}")
    print(f"SHA-256: {hash_str}")
    print("\n--- Raw Dataset Counts ---")
    print(f"Total records: {total_records}")
    print(f"Nodes: {graph.number_of_nodes()}")
    print(f"Edges: {graph.number_of_edges()}")
    print(f"Duplicate IDs: {dup_ids}")
    print(f"Dangling references: {dangling_refs}")
    print(f"Self-loops: {self_loops}")

    print("\n--- Node Types ---")
    for nt, c in node_types.most_common():
        print(f"  {nt}: {c}")

    print("\n--- User.enabled types and values (node_type=User) ---")
    for category, count in user_enabled_values.items():
        print(f"  {category}: {count}")
    print("WARNING: Only enabled is True is treated as an enabled account. "
          "Do not use bool(value): bool([False]) is True. "
          "List values and missing/None are not treated as enabled; raw values are preserved.")

    print("\n--- Relation Types ---")
    for rel, c in relations.most_common():
        print(f"  {rel}: {c}")

    print("\n--- Endpoint Types ---")
    for ep, c in endpoint_types.most_common():
        print(f"  {ep}: {c}")

    print("\n--- Key Nodes ---")
    def describe(node_id):
        return {"id": node_id, **graph.nodes[node_id]}
        
    def print_samples(items, title, describe_fn=describe):
        print(f"{title} ({len(items)}):")
        to_print = items if verbose else items[:10]
        for n in to_print:
            print(json.dumps(describe_fn(n), ensure_ascii=True, sort_keys=True))
        if not verbose and len(items) > 10:
            print(f"... and {len(items) - 10} more. Use --verbose to see all.")

    print_samples(highvalue_nodes, "Highvalue nodes")
    
    print("Domain Admins nodes:")
    for n in domain_admins:
        d = graph.nodes[n]
        da_desc = {k: d.get(k) for k in ["name", "objectid", "domain", "node_type"] if k in d}
        da_desc["id"] = n
        print(json.dumps(da_desc, ensure_ascii=True, sort_keys=True))

    print(f"\nEnabled non-owned users (node_type=User, enabled=True, owned!=True): {len(enabled_non_owned_users)}")
    print(f"Preliminary low-privilege candidates (excluding highvalue/admincount): {len(preliminary_low_privilege_candidates)}")
    diff = len(enabled_non_owned_users) - len(preliminary_low_privilege_candidates)
    print(f"Difference ({diff}) is due to users having highvalue or admincount properties.")
    print("These are still preliminary candidates, not final start nodes.")

    print_samples(
        preliminary_low_privilege_candidates,
        "Preliminary start candidates (low-privilege)",
        lambda n: {"id": n, "name": graph.nodes[n].get("name")}
    )
    
    print(f"\nFull-graph nodes capable of reaching at least one Domain Admin, "
          f"excluding targets: {len(reachable)}")
    print(f"Full-graph nodes capable including targets: {len(reachable_including_targets)}")
    print("WARNING: The full graph is not yet an attack-only graph. "
          "Structural reachability does not establish executable attack paths.")
    print("Duplicate IDs and dangling references are zero because strict validation succeeded.")



def main() -> None:
    parser = argparse.ArgumentParser(description="Profile ADSynth JSONL graph.")
    parser.add_argument("--dataset", type=str, required=True, help="Path to JSONL dataset")
    parser.add_argument("--verbose", action="store_true", help="Print all samples instead of max 10")
    args = parser.parse_args()

    profile_dataset(Path(args.dataset), args.verbose)


if __name__ == "__main__":
    main()
