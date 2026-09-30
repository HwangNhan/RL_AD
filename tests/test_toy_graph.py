"""Unit tests for the toy AD attack graph pipeline.

Tests cover: graph structure, BFS/Dijkstra pathfinding,
path metrics, dead-end detection, and validation error handling.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import networkx as nx
import pytest

from src.graph_builder import (
    calculate_path_metrics,
    find_target_nodes,
    load_graph,
    validate_graph_data,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
TOY_GRAPH_PATH = ROOT_DIR / "datasets" / "toy" / "toy_ad_graph.json"

SOURCE = "U_NHAN"
TARGET = "G_DOMAIN_ADMINS"

EXPECTED_BFS_PATH = ["U_NHAN", "G_HELPDESK", "U_DAADMIN", "G_DOMAIN_ADMINS"]
EXPECTED_DIJKSTRA_PATH = [
    "U_NHAN",
    "G_HELPDESK",
    "U_ITADMIN",
    "G_ITADMINS",
    "C_SRV01",
    "U_DAADMIN",
    "G_DOMAIN_ADMINS",
]


@pytest.fixture
def graph() -> nx.MultiDiGraph:
    """Load the toy graph once per test."""
    return load_graph(TOY_GRAPH_PATH)


@pytest.fixture
def raw_data() -> dict:
    """Load raw JSON for mutation tests."""
    with open(TOY_GRAPH_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ----------------------------------------------------------------
# 1. Graph has exactly 9 nodes
# ----------------------------------------------------------------
class TestGraphStructure:
    def test_node_count(self, graph: nx.MultiDiGraph) -> None:
        assert graph.number_of_nodes() == 9

    # 2. Graph has exactly 9 edges
    def test_edge_count(self, graph: nx.MultiDiGraph) -> None:
        assert graph.number_of_edges() == 9

    # 3. Graph is a directed multigraph
    def test_is_directed_multigraph(self, graph: nx.MultiDiGraph) -> None:
        assert isinstance(graph, nx.MultiDiGraph)
        assert graph.is_directed()
        assert graph.is_multigraph()


# ----------------------------------------------------------------
# 4. G_DOMAIN_ADMINS is the target
# ----------------------------------------------------------------
class TestTargetNodes:
    def test_single_target(self, graph: nx.MultiDiGraph) -> None:
        targets = find_target_nodes(graph)
        assert targets == ["G_DOMAIN_ADMINS"]


# ----------------------------------------------------------------
# 5-7. BFS pathfinding
# ----------------------------------------------------------------
class TestBFS:
    # 5. Path exists
    def test_path_exists(self, graph: nx.MultiDiGraph) -> None:
        assert nx.has_path(graph, SOURCE, TARGET)

    # 6. BFS returns 3-step path
    def test_bfs_path(self, graph: nx.MultiDiGraph) -> None:
        path = nx.shortest_path(graph, SOURCE, TARGET)
        assert path == EXPECTED_BFS_PATH

    # 7. BFS cost=12.0, risk=1.05
    def test_bfs_metrics(self, graph: nx.MultiDiGraph) -> None:
        metrics = calculate_path_metrics(graph, EXPECTED_BFS_PATH)
        assert metrics["steps"] == 3
        assert metrics["total_cost"] == pytest.approx(12.0)
        assert metrics["total_risk"] == pytest.approx(1.05)


# ----------------------------------------------------------------
# 8-9. Dijkstra pathfinding
# ----------------------------------------------------------------
class TestDijkstra:
    # 8. Dijkstra returns 6-step path
    def test_dijkstra_path(self, graph: nx.MultiDiGraph) -> None:
        path = nx.dijkstra_path(graph, SOURCE, TARGET, weight="cost")
        assert path == EXPECTED_DIJKSTRA_PATH

    # 9. Dijkstra cost=10.0, risk=0.80
    def test_dijkstra_metrics(self, graph: nx.MultiDiGraph) -> None:
        metrics = calculate_path_metrics(graph, EXPECTED_DIJKSTRA_PATH)
        assert metrics["steps"] == 6
        assert metrics["total_cost"] == pytest.approx(10.0)
        assert metrics["total_risk"] == pytest.approx(0.80)


# ----------------------------------------------------------------
# 10. Dead-end detection
# ----------------------------------------------------------------
class TestDeadEnd:
    def test_ws01_is_dead_end(self, graph: nx.MultiDiGraph) -> None:
        assert graph.out_degree("C_WS01") == 0

    def test_dead_end_path(self, graph: nx.MultiDiGraph) -> None:
        path = nx.shortest_path(graph, SOURCE, "C_WS01")
        assert path == ["U_NHAN", "G_EMPLOYEES", "C_WS01"]


# ----------------------------------------------------------------
# 11-14. Validation error handling
# ----------------------------------------------------------------
class TestValidationErrors:
    # 11. Duplicate node ID
    def test_duplicate_node_id(self, raw_data: dict) -> None:
        bad = copy.deepcopy(raw_data)
        bad["nodes"].append({"id": "U_NHAN", "name": "dup", "type": "User"})
        with pytest.raises(ValueError, match="Duplicate node ID.*U_NHAN"):
            validate_graph_data(bad)

    # 12. Duplicate edge ID
    def test_duplicate_edge_id(self, raw_data: dict) -> None:
        bad = copy.deepcopy(raw_data)
        bad["edges"].append(
            {
                "id": "E01",
                "source": "U_NHAN",
                "target": "G_HELPDESK",
                "relation": "MemberOf",
                "cost": 1.0,
                "risk": 0.05,
            }
        )
        with pytest.raises(ValueError, match="Duplicate edge ID.*E01"):
            validate_graph_data(bad)

    # 13. Edge references non-existent node
    def test_edge_references_missing_node(self, raw_data: dict) -> None:
        bad = copy.deepcopy(raw_data)
        bad["edges"].append(
            {
                "id": "E99",
                "source": "U_NHAN",
                "target": "GHOST_NODE",
                "relation": "MemberOf",
                "cost": 1.0,
                "risk": 0.05,
            }
        )
        with pytest.raises(ValueError, match="non-existent target node.*GHOST_NODE"):
            validate_graph_data(bad)

    # 14. Negative cost / risk
    def test_negative_cost(self, raw_data: dict) -> None:
        bad = copy.deepcopy(raw_data)
        bad["edges"][0]["cost"] = -1.0
        with pytest.raises(ValueError, match="invalid cost"):
            validate_graph_data(bad)

    def test_negative_risk(self, raw_data: dict) -> None:
        bad = copy.deepcopy(raw_data)
        bad["edges"][0]["risk"] = -0.5
        with pytest.raises(ValueError, match="invalid risk"):
            validate_graph_data(bad)
