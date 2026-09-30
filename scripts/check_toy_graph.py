#!/usr/bin/env python3
"""Check the toy AD attack graph pipeline.

Loads the toy graph, prints statistics, runs BFS and Dijkstra pathfinding,
and verifies dead-end detection. This script is meant for manual inspection
before running the full test suite.
"""

from __future__ import annotations

import sys
from pathlib import Path

import networkx as nx

# Allow running from repo root: python scripts/check_toy_graph.py
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.graph_builder import (
    calculate_path_metrics,
    find_target_nodes,
    get_path_edges,
    load_graph,
)

DATASET_PATH = ROOT_DIR / "datasets" / "toy" / "toy_ad_graph.json"

SOURCE = "U_NHAN"
TARGET = "G_DOMAIN_ADMINS"


def print_separator(title: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


def print_path_detail(graph: nx.MultiDiGraph, path: list[str]) -> None:
    """Print each step of a path in readable format."""
    edges = get_path_edges(graph, path)
    for e in edges:
        src_name = graph.nodes[e["_from"]].get("name", e["_from"])
        tgt_name = graph.nodes[e["_to"]].get("name", e["_to"])
        rel = e.get("relation", "?")
        print(f"  {src_name} --[{rel}]--> {tgt_name}")


def main() -> None:
    # --- Load graph ---
    print_separator("Loading toy graph")
    G = load_graph(DATASET_PATH)
    print(f"  Nodes : {G.number_of_nodes()}")
    print(f"  Edges : {G.number_of_edges()}")
    print(f"  Type  : {type(G).__name__}")

    # --- Target nodes ---
    targets = find_target_nodes(G)
    print(f"  Target: {targets}")

    # --- Connectivity ---
    print_separator(f"Path check: {SOURCE} -> {TARGET}")
    has = nx.has_path(G, SOURCE, TARGET)
    print(f"  has_path = {has}")

    if not has:
        print("  No path exists. Aborting.")
        sys.exit(1)

    # --- BFS (shortest by hop count) ---
    print_separator("BFS shortest path (fewest edges)")
    bfs_path = nx.shortest_path(G, SOURCE, TARGET)
    print(f"  Path: {' -> '.join(bfs_path)}")
    print_path_detail(G, bfs_path)
    bfs_metrics = calculate_path_metrics(G, bfs_path)
    print(f"  Steps      = {bfs_metrics['steps']}")
    print(f"  Total cost = {bfs_metrics['total_cost']}")
    print(f"  Total risk = {bfs_metrics['total_risk']}")

    # --- Dijkstra (lowest cost) ---
    print_separator("Dijkstra shortest path (lowest cost)")
    dij_path = nx.dijkstra_path(G, SOURCE, TARGET, weight="cost")
    print(f"  Path: {' -> '.join(dij_path)}")
    print_path_detail(G, dij_path)
    dij_metrics = calculate_path_metrics(G, dij_path)
    print(f"  Steps      = {dij_metrics['steps']}")
    print(f"  Total cost = {dij_metrics['total_cost']}")
    print(f"  Total risk = {dij_metrics['total_risk']}")

    # --- Dead-end detection ---
    print_separator("Dead-end detection")
    dead_end = "C_WS01"
    out_deg = G.out_degree(dead_end)
    print(f"  Node '{dead_end}' out-degree = {out_deg}")
    if out_deg == 0:
        print(f"  '{dead_end}' is a DEAD-END (no outgoing edges).")
    else:
        print(f"  '{dead_end}' is NOT a dead-end.")

    # Show the dead-end path
    dead_path = nx.shortest_path(G, SOURCE, dead_end)
    print(f"  Path to dead-end: {' -> '.join(dead_path)}")
    print_path_detail(G, dead_path)

    print_separator("Pipeline check complete")


if __name__ == "__main__":
    main()
