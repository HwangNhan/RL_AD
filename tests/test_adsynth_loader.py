"""Unit tests for ADSynth loader."""

import json
from pathlib import Path

import pytest

from src.adsynth_loader import load_adsynth_jsonl

ROOT_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def valid_jsonl(tmp_path: Path) -> Path:
    p = tmp_path / "valid.jsonl"
    data = [
        {"type": "node", "id": 1, "labels": ["Base", "User"], "properties": {"name": "U1"}},
        {"type": "node", "id": "2", "labels": ["Group"], "properties": {"name": "G1"}},
        {"type": "relationship", "id": 100, "start": {"id": 1}, "end": {"id": "2"}, "label": "MemberOf", "properties": {"is_acl": False}}
    ]
    with open(p, "w", encoding="utf-8") as f:
        for item in data:
            f.write(json.dumps(item) + "\n")
    return p


def test_load_valid(valid_jsonl: Path) -> None:
    G = load_adsynth_jsonl(valid_jsonl)
    assert G.number_of_nodes() == 2
    assert G.number_of_edges() == 1
    assert "1" in G
    assert "2" in G
    assert G.nodes["1"]["node_type"] == "User"
    assert G.nodes["2"]["node_type"] == "Group"

    edges = list(G.edges(data=True))
    assert edges[0][0] == "1"
    assert edges[0][1] == "2"
    assert edges[0][2]["relation"] == "MemberOf"
    assert edges[0][2]["is_acl"] is False


def test_duplicate_node(tmp_path: Path) -> None:
    p = tmp_path / "dup_node.jsonl"
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"type": "node", "id": 1, "labels": ["User"], "properties": {}}\n')
        f.write('{"type": "node", "id": "1", "labels": ["Group"], "properties": {}}\n')
    with pytest.raises(ValueError, match="Duplicate node ID"):
        load_adsynth_jsonl(p)


def test_duplicate_edge(tmp_path: Path) -> None:
    p = tmp_path / "dup_edge.jsonl"
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"type": "node", "id": 1, "labels": ["User"], "properties": {}}\n')
        f.write('{"type": "node", "id": 2, "labels": ["Group"], "properties": {}}\n')
        f.write('{"type": "relationship", "id": 100, "start": {"id": 1}, "end": {"id": 2}, "label": "L1"}\n')
        f.write('{"type": "relationship", "id": 100, "start": {"id": 1}, "end": {"id": 2}, "label": "L2"}\n')
    with pytest.raises(ValueError, match="Duplicate relationship ID"):
        load_adsynth_jsonl(p)


def test_dangling_reference(tmp_path: Path) -> None:
    p = tmp_path / "dangling.jsonl"
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"type": "node", "id": 1, "labels": ["User"], "properties": {}}\n')
        f.write('{"type": "relationship", "id": 100, "start": {"id": 1}, "end": {"id": 2}, "label": "L1"}\n')
    with pytest.raises(ValueError, match="Dangling end reference"):
        load_adsynth_jsonl(p)


def test_empty_file(tmp_path: Path) -> None:
    p = tmp_path / "empty.jsonl"
    p.touch()
    with pytest.raises(ValueError, match="File is empty"):
        load_adsynth_jsonl(p)


def test_malformed_json(tmp_path: Path) -> None:
    p = tmp_path / "bad.jsonl"
    with open(p, "w", encoding="utf-8") as f:
        f.write('{type: node}\n')
    with pytest.raises(ValueError, match="Invalid JSON"):
        load_adsynth_jsonl(p)


def test_missing_field(tmp_path: Path) -> None:
    p = tmp_path / "missing.jsonl"
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"type": "node", "id": 1, "properties": {}}\n')
    with pytest.raises(ValueError, match="missing 'labels'"):
        load_adsynth_jsonl(p)


def test_no_synthetic_cost_risk(valid_jsonl: Path) -> None:
    G = load_adsynth_jsonl(valid_jsonl)
    edges = list(G.edges(data=True))
    assert "cost" not in edges[0][2]
    assert "risk" not in edges[0][2]


def test_integration_adsynth() -> None:
    path = ROOT_DIR / "datasets" / "adsynth" / "raw" / "vul_1k_seed_1.jsonl"
    if not path.exists():
        pytest.skip("Dataset not found")

    G = load_adsynth_jsonl(path)
    assert G.number_of_nodes() == 1107
    assert G.number_of_edges() == 7128
    assert "70" in G
    assert G.nodes["70"].get("name") == "DOMAIN ADMINS@TESTLAB.LOCALE"

@pytest.mark.parametrize("record", [[], None, 1, "node", {"type": "other"}, {},
    {"type": "node", "id": [], "labels": ["User"], "properties": {}},
    {"type": "node", "id": "1", "labels": [None], "properties": {}},
    {"type": "node", "id": "1", "labels": [], "properties": {}},
    {"type": "node", "id": "1", "labels": ["User"], "properties": None},
])
def test_invalid_record_reports_line(tmp_path, record):
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Line 1:"):
        load_adsynth_jsonl(path)


@pytest.mark.parametrize("field", ["id", "labels", "properties"])
def test_missing_node_fields(tmp_path, field):
    record = {"type": "node", "id": "1", "labels": ["User"], "properties": {}}
    del record[field]
    path = tmp_path / "missing.jsonl"
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="Line 1:"):
        load_adsynth_jsonl(path)


@pytest.mark.parametrize("field,value", [("id", None), ("label", None),
    ("start", None), ("start", []), ("start", {}), ("start", {"id": None}),
    ("end", None), ("end", []), ("end", {}), ("end", {"id": None}),
    ("properties", []), ("properties", None)])
def test_invalid_relationship_fields(tmp_path, field, value):
    record = {"type": "relationship", "id": "e", "label": "MemberOf",
              "start": {"id": "1"}, "end": {"id": "2"}}
    record[field] = value
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="Line 1:"):
        load_adsynth_jsonl(path)


@pytest.mark.parametrize("endpoint", ["start", "end"])
def test_dangling_endpoints_line(valid_jsonl, endpoint):
    records = [json.loads(line) for line in valid_jsonl.read_text().splitlines()]
    records[-1][endpoint]["id"] = "missing"
    valid_jsonl.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    with pytest.raises(ValueError, match=f"Line 3: Dangling {endpoint}"):
        load_adsynth_jsonl(valid_jsonl)


def test_preserves_parallel_edges_direction_properties(valid_jsonl):
    records = [json.loads(line) for line in valid_jsonl.read_text().splitlines()]
    records[0]["properties"].update({"labels": "original", "node_type": "original"})
    edge = dict(records[-1], id="101", properties={"key": "source", "relation": "original", "nested": {"a": [1]}})
    records.append(edge)
    # Relationships can precede nodes in the export.
    records = records[2:] + records[:2]
    valid_jsonl.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    graph = load_adsynth_jsonl(valid_jsonl)
    assert graph.is_multigraph() and graph.is_directed()
    assert set(graph["1"]["2"]) == {"100", "101"}
    assert not graph.has_edge("2", "1")
    assert graph.nodes["1"]["labels"] == ["Base", "User"]
    assert graph.nodes["1"]["properties"]["node_type"] == "original"
    assert graph["1"]["2"]["101"]["properties"] == edge["properties"]
    for _, attrs in graph.nodes(data=True):
        assert not {"cost", "risk", "detection_probability"} & attrs.keys()
    for _, _, attrs in graph.edges(data=True):
        assert not {"cost", "risk", "detection_probability"} & attrs.keys()


def test_blank_line_rejected(valid_jsonl):
    with valid_jsonl.open("a", encoding="utf-8") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="Line 4: Invalid JSON"):
        load_adsynth_jsonl(valid_jsonl)
