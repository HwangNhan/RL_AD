"""Safe, versioned, persistent cache for validated NetworkX graphs."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from threading import Lock
from typing import Any, Callable

import networkx as nx

from rladpath.data.manifest import read_manifest, verify_manifest


CACHE_FORMAT_VERSION = "rladpath-graph-cache-v1"
PARSER_VERSION = "sharphound-loader-v3"  # v3: highvalue/admincount keep true/false/missing/invalid (no truthiness coercion)
# v2: AdminTo from local-group identity, not display name. v1: AdminTo from a group display name (superseded).
GRAPH_SCHEMA_VERSION = "capability-multidigraph-v1"
_LOCKS: dict[str, Lock] = {}
_LOCKS_GUARD = Lock()


class GraphCacheError(ValueError):
    pass


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def source_fingerprint(dataset_dir: Path, manifest_path: Path) -> str:
    ok, reason = verify_manifest(dataset_dir, manifest_path)
    if not ok:
        raise GraphCacheError(reason)
    manifest = read_manifest(manifest_path)
    inventory = manifest.get("integrity", {}).get("json_sha256") if manifest_path.suffix.lower() in (".yaml", ".yml") else manifest
    if not isinstance(inventory, dict) or not inventory:
        raise GraphCacheError("Dataset checksum inventory is unavailable")
    return _digest(dict(sorted(inventory.items())))


def cache_identity(*, source_hash: str, action_model_version: str, options: dict[str, Any] | None = None,
                   parser_version: str = PARSER_VERSION, graph_schema_version: str = GRAPH_SCHEMA_VERSION) -> tuple[str, dict[str, Any]]:
    context = {
        "source_hash": source_hash,
        "parser_version": parser_version,
        "graph_schema_version": graph_schema_version,
        "action_model_version": action_model_version,
        "options": options or {},
    }
    return _digest(context), context


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    raise GraphCacheError(f"Graph attribute is not JSON-safe: {type(value).__name__}")


def _payload(graph: nx.MultiDiGraph, supplement: Any = None) -> dict[str, Any]:
    return {
        "directed": True,
        "multigraph": True,
        "graph": _json_value(dict(graph.graph)),
        "nodes": [{"id": str(node), "attributes": _json_value(dict(attrs))} for node, attrs in graph.nodes(data=True)],
        "edges": [{"source": str(source), "target": str(target), "key": _json_value(key), "attributes": _json_value(dict(attrs))}
                  for source, target, key, attrs in graph.edges(keys=True, data=True)],
        "supplement": _json_value(supplement),
    }


def _restore(payload: dict[str, Any]) -> nx.MultiDiGraph:
    if payload.get("directed") is not True or payload.get("multigraph") is not True:
        raise GraphCacheError("Cached graph kind is incompatible")
    nodes, edges = payload.get("nodes"), payload.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list) or not isinstance(payload.get("graph"), dict):
        raise GraphCacheError("Cached graph payload is malformed")
    graph = nx.MultiDiGraph()
    graph.graph.update(payload["graph"])
    for row in nodes:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("attributes"), dict):
            raise GraphCacheError("Cached node is malformed")
        graph.add_node(row["id"], **row["attributes"])
    for row in edges:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("source", "target")) or not isinstance(row.get("key"), (str, int, float, bool)) or not isinstance(row.get("attributes"), dict):
            raise GraphCacheError("Cached edge is malformed")
        if row["source"] not in graph or row["target"] not in graph:
            raise GraphCacheError("Cached edge references a missing node")
        graph.add_edge(row["source"], row["target"], key=row["key"], **row["attributes"])
    return graph


def _lock_for(cache_key: str) -> Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(cache_key, Lock())


def _atomic_write(path: Path, envelope: dict[str, Any], token: int) -> None:
    temporary = path.with_suffix(f".{token}.tmp")
    try:
        temporary.write_bytes(_canonical(envelope))
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def load_or_build_bundle(*, dataset_id: str, dataset_dir: Path, manifest_path: Path, action_model_version: str,
                         cache_dir: Path, builder: Callable[[], Any], options: dict[str, Any] | None = None,
                         parser_version: str = PARSER_VERSION, graph_schema_version: str = GRAPH_SCHEMA_VERSION) -> tuple[nx.MultiDiGraph, dict[str, Any], Any]:
    source_hash = source_fingerprint(dataset_dir, manifest_path)
    cache_key, context = cache_identity(source_hash=source_hash, action_model_version=action_model_version,
                                        options=options, parser_version=parser_version,
                                        graph_schema_version=graph_schema_version)
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cache_key}.json"
    with _lock_for(cache_key):
        if path.is_file():
            try:
                envelope = json.loads(path.read_text(encoding="utf-8"))
                payload = envelope.get("payload")
                metadata = envelope.get("metadata")
                if not isinstance(payload, dict) or not isinstance(metadata, dict):
                    raise GraphCacheError("Cache envelope is malformed")
                if metadata.get("cache_format_version") != CACHE_FORMAT_VERSION or metadata.get("cache_key") != cache_key:
                    raise GraphCacheError("Cache version or identity mismatch")
                if metadata.get("context") != context or envelope.get("payload_sha256") != _digest(payload):
                    raise GraphCacheError("Cache integrity check failed")
                graph = _restore(payload)
                if graph.number_of_nodes() != metadata.get("graph_node_count") or graph.number_of_edges() != metadata.get("graph_edge_count"):
                    raise GraphCacheError("Cached graph counts do not match metadata")
                metadata["last_accessed_at"] = _utc()
                metadata["cache_status"] = "hit"
                _atomic_write(path, envelope, id(graph))
                return graph, metadata, payload.get("supplement")
            except (OSError, json.JSONDecodeError, GraphCacheError, TypeError, ValueError):
                # The validated source remains authoritative; incompatible cache is rebuilt.
                pass
        built = builder()
        graph, supplement = built if isinstance(built, tuple) and len(built) == 2 else (built, None)
        payload = _payload(graph, supplement)
        now = _utc()
        metadata = {
            "cache_key": cache_key,
            "dataset_id": dataset_id,
            "created_at": now,
            "last_accessed_at": now,
            "cache_format_version": CACHE_FORMAT_VERSION,
            "context": context,
            "source_hash": source_hash,
            "graph_node_count": graph.number_of_nodes(),
            "graph_edge_count": graph.number_of_edges(),
            "integrity_status": "verified",
            "cache_status": "miss_rebuilt",
        }
        envelope = {"metadata": metadata, "payload_sha256": _digest(payload), "payload": payload}
        _atomic_write(path, envelope, id(graph))
        return graph, metadata, supplement


def load_or_build(*, dataset_id: str, dataset_dir: Path, manifest_path: Path, action_model_version: str,
                  cache_dir: Path, builder: Callable[[], nx.MultiDiGraph], options: dict[str, Any] | None = None,
                  parser_version: str = PARSER_VERSION, graph_schema_version: str = GRAPH_SCHEMA_VERSION) -> tuple[nx.MultiDiGraph, dict[str, Any]]:
    graph, metadata, _ = load_or_build_bundle(dataset_id=dataset_id, dataset_dir=dataset_dir,
                                               manifest_path=manifest_path, action_model_version=action_model_version,
                                               cache_dir=cache_dir, builder=builder, options=options,
                                               parser_version=parser_version, graph_schema_version=graph_schema_version)
    return graph, metadata
