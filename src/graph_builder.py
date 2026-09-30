"""Graph builder for AD attack graphs.

Loads JSON graph data, validates it, builds a networkx MultiDiGraph,
and provides utilities for path analysis (metrics, target discovery).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx


def load_graph(path: str | Path) -> nx.MultiDiGraph:
    """Load an AD attack graph from a JSON file.

    Args:
        path: Path to the JSON file containing graph data.

    Returns:
        A networkx MultiDiGraph with node/edge attributes preserved.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the data fails validation.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Graph file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    validate_graph_data(data)
    return _build_graph(data)


def validate_graph_data(data: dict[str, Any]) -> None:
    """Validate raw JSON graph data before building the graph.

    Checks:
        - Required top-level keys (nodes, edges).
        - No duplicate node IDs.
        - No duplicate edge IDs.
        - Edge source/target reference existing nodes.
        - cost and risk are non-negative numbers.

    Raises:
        ValueError: On any validation failure with a clear message.
    """
    if "nodes" not in data:
        raise ValueError("Graph data missing 'nodes' key.")
    if "edges" not in data:
        raise ValueError("Graph data missing 'edges' key.")

    # --- Node validation ---
    node_ids: set[str] = set()
    for node in data["nodes"]:
        nid = node.get("id")
        if nid is None:
            raise ValueError(f"Node missing 'id': {node}")
        if nid in node_ids:
            raise ValueError(f"Duplicate node ID: '{nid}'")
        node_ids.add(nid)

    # --- Edge validation ---
    edge_ids: set[str] = set()
    for edge in data["edges"]:
        eid = edge.get("id")
        if eid is None:
            raise ValueError(f"Edge missing 'id': {edge}")
        if eid in edge_ids:
            raise ValueError(f"Duplicate edge ID: '{eid}'")
        edge_ids.add(eid)

        src = edge.get("source")
        tgt = edge.get("target")
        if src not in node_ids:
            raise ValueError(
                f"Edge '{eid}' references non-existent source node: '{src}'"
            )
        if tgt not in node_ids:
            raise ValueError(
                f"Edge '{eid}' references non-existent target node: '{tgt}'"
            )

        cost = edge.get("cost", 0)
        risk = edge.get("risk", 0)
        if not isinstance(cost, (int, float)) or cost < 0:
            raise ValueError(
                f"Edge '{eid}' has invalid cost: {cost} (must be non-negative number)"
            )
        if not isinstance(risk, (int, float)) or risk < 0:
            raise ValueError(
                f"Edge '{eid}' has invalid risk: {risk} (must be non-negative number)"
            )


def _build_graph(data: dict[str, Any]) -> nx.MultiDiGraph:
    """Build a MultiDiGraph from validated data (internal helper)."""
    G = nx.MultiDiGraph()

    for node in data["nodes"]:
        nid = node["id"]
        attrs = {k: v for k, v in node.items() if k != "id"}
        G.add_node(nid, **attrs)

    for edge in data["edges"]:
        eid = edge["id"]
        attrs = {k: v for k, v in edge.items() if k not in ("id", "source", "target")}
        attrs["edge_id"] = eid
        G.add_edge(edge["source"], edge["target"], key=eid, **attrs)

    return G


def get_path_edges(
    graph: nx.MultiDiGraph, path: list[str]
) -> list[dict[str, Any]]:
    """Get edge data for each consecutive pair in a node path.

    For multi-edges, selects the edge with the lowest cost.

    Args:
        graph: The attack graph.
        path: Ordered list of node IDs.

    Returns:
        List of edge attribute dicts (one per step).

    Raises:
        ValueError: If no edge exists between consecutive nodes.
    """
    edges: list[dict[str, Any]] = []
    for u, v in zip(path[:-1], path[1:]):
        edge_data = graph.get_edge_data(u, v)
        if not edge_data:
            raise ValueError(f"No edge from '{u}' to '{v}' in graph.")
        # Pick the edge with lowest cost among parallel edges
        best_key = min(edge_data, key=lambda k: edge_data[k].get("cost", 0))
        chosen = dict(edge_data[best_key])
        chosen["_from"] = u
        chosen["_to"] = v
        edges.append(chosen)
    return edges


def calculate_path_metrics(
    graph: nx.MultiDiGraph, path: list[str]
) -> dict[str, float]:
    """Calculate aggregate metrics for a path through the graph.

    Args:
        graph: The attack graph.
        path: Ordered list of node IDs.

    Returns:
        Dict with keys: steps, total_cost, total_risk.
    """
    edges = get_path_edges(graph, path)
    total_cost = sum(e.get("cost", 0) for e in edges)
    total_risk = sum(e.get("risk", 0) for e in edges)
    return {
        "steps": len(edges),
        "total_cost": total_cost,
        "total_risk": total_risk,
    }


def find_target_nodes(graph: nx.MultiDiGraph) -> list[str]:
    """Return IDs of all nodes where is_target is True.

    Args:
        graph: The attack graph.

    Returns:
        List of target node IDs.
    """
    return [n for n, d in graph.nodes(data=True) if d.get("is_target", False)]
