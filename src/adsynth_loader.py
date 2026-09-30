"""ADSynth JSONL graph loader."""

import json
from pathlib import Path
import networkx as nx


def load_adsynth_jsonl(path: str | Path) -> nx.MultiDiGraph:
    """Load an ADSynth JSONL file into a MultiDiGraph.

    Validates that:
    - The file is not empty.
    - Each line is a valid JSON object.
    - Nodes and relationships have all required fields.
    - Node and relationship IDs are unique.
    - Relationships only reference existing nodes.

    Args:
        path: Path to the JSONL file.

    Returns:
        A networkx MultiDiGraph containing the dataset.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    nodes = []
    edges = []
    node_ids = set()
    edge_ids = set()

    with open(path, 'r', encoding='utf-8') as f:
        is_empty = True
        for line_num, line in enumerate(f, start=1):
            line = line.strip()
            is_empty = False
            try:
                record = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"Line {line_num}: Invalid JSON - {e}")

            if not isinstance(record, dict):
                raise ValueError(f"Line {line_num}: Record is not a JSON object")

            rec_type = record.get("type")
            if rec_type == "node":
                nid_raw = record.get("id")
                if type(nid_raw) not in (str, int) or nid_raw == "":
                    raise ValueError(f"Line {line_num}: Node missing 'id'")
                nid = str(nid_raw)
                if nid in node_ids:
                    raise ValueError(f"Line {line_num}: Duplicate node ID '{nid}'")
                if "labels" not in record or not isinstance(record["labels"], list) or not record["labels"]:
                    raise ValueError(f"Line {line_num}: Node missing 'labels' list")
                if any(not isinstance(label, str) or not label for label in record["labels"]):
                    raise ValueError(f"Line {line_num}: Node labels must be nonempty strings")
                if "properties" not in record or not isinstance(record["properties"], dict):
                    raise ValueError(f"Line {line_num}: Node missing 'properties' dictionary")
                node_ids.add(nid)
                record["id"] = nid
                nodes.append(record)
            elif rec_type == "relationship":
                eid_raw = record.get("id")
                if type(eid_raw) not in (str, int) or eid_raw == "":
                    raise ValueError(f"Line {line_num}: Relationship missing 'id'")
                eid = str(eid_raw)
                if eid in edge_ids:
                    raise ValueError(f"Line {line_num}: Duplicate relationship ID '{eid}'")
                if not isinstance(record.get("label"), str) or not record["label"]:
                    raise ValueError(f"Line {line_num}: Relationship missing 'label'")
                if not isinstance(record.get("start"), dict) or type(record["start"].get("id")) not in (str, int) or record["start"]["id"] == "":
                    raise ValueError(f"Line {line_num}: Relationship missing 'start.id'")
                if not isinstance(record.get("end"), dict) or type(record["end"].get("id")) not in (str, int) or record["end"]["id"] == "":
                    raise ValueError(f"Line {line_num}: Relationship missing 'end.id'")
                if not isinstance(record.get("properties", {}), dict):
                    raise ValueError(f"Line {line_num}: Relationship properties must be a dictionary")
                edge_ids.add(eid)
                record["id"] = eid
                record["start"]["id"] = str(record["start"]["id"])
                record["end"]["id"] = str(record["end"]["id"])
                edges.append((line_num, record))
            else:
                raise ValueError(f"Line {line_num}: Unknown record type '{rec_type}'")

    if is_empty:
        raise ValueError("Line 1: File is empty")

    # Validate dangling references
    for line_num, edge in edges:
        start_id = edge["start"]["id"]
        end_id = edge["end"]["id"]
        if start_id not in node_ids:
            raise ValueError(f"Line {line_num}: Dangling start reference '{start_id}'")
        if end_id not in node_ids:
            raise ValueError(f"Line {line_num}: Dangling end reference '{end_id}'")

    # Build graph
    G = nx.MultiDiGraph()
    for node in nodes:
        nid = node["id"]
        attrs = node["properties"].copy()
        attrs["labels"] = node["labels"]
        attrs["node_type"] = node["labels"][-1]
        attrs["properties"] = node["properties"].copy()
        G.add_node(nid, **attrs)

    for _, edge in edges:
        start_id = edge["start"]["id"]
        end_id = edge["end"]["id"]
        eid = edge["id"]
        attrs = edge.get("properties", {}).copy()
        attrs["relation"] = edge["label"]
        attrs["properties"] = edge.get("properties", {}).copy()
        G.add_edge(start_id, end_id, key=eid)
        G.edges[start_id, end_id, eid].update(attrs)

    return G
