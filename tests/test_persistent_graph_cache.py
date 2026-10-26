import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import networkx as nx
import yaml

from rladpath.data.integrity import compute_sha256
from rladpath.graph_cache import load_or_build


def source(tmp_path: Path):
    data = tmp_path / "data"
    data.mkdir()
    payload = data / "users.json"
    payload.write_text('{"data":[],"meta":{"type":"users","count":0,"version":6}}', encoding="utf-8")
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(yaml.safe_dump({"integrity": {"json_sha256": {payload.name: compute_sha256(payload)}}}), encoding="utf-8")
    return data, manifest


def graph():
    value = nx.MultiDiGraph(action_model_version="a3-capabilities-v2")
    value.add_node("U", name="user", type="User", tags=["a", "b"])
    value.add_node("G", name="group", type="Group")
    value.add_edge("U", "G", key="membership", relation="MemberOf", source="test")
    value.add_edge("U", "G", key="acl", relation="ACLCapability", rights="AddMember")
    value.add_edge("G", "U", relation="TestDefaultIntegerKey")
    return value


def assert_equivalent(left, right):
    assert dict(left.graph) == dict(right.graph)
    assert dict(left.nodes(data=True)) == dict(right.nodes(data=True))
    assert sorted(left.edges(keys=True, data=True)) == sorted(right.edges(keys=True, data=True))


def test_cache_miss_hit_restart_and_semantic_equivalence(tmp_path):
    data, manifest = source(tmp_path)
    cache = tmp_path / "cache"
    calls = 0
    def build():
        nonlocal calls
        calls += 1
        return graph()
    first, first_meta = load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                                      action_model_version="a3-capabilities-v2", cache_dir=cache, builder=build)
    second, second_meta = load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                                        action_model_version="a3-capabilities-v2", cache_dir=cache, builder=build)
    assert calls == 1
    assert first_meta["cache_status"] == "miss_rebuilt"
    assert second_meta["cache_status"] == "hit"
    assert_equivalent(first, second)


def test_version_change_and_corruption_rebuild_safely(tmp_path):
    data, manifest = source(tmp_path)
    cache = tmp_path / "cache"
    calls = 0
    def build():
        nonlocal calls
        calls += 1
        return graph()
    load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                  action_model_version="a3-capabilities-v2", cache_dir=cache, builder=build,
                  parser_version="parser-1", graph_schema_version="graph-1")
    load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                  action_model_version="a3-capabilities-v2", cache_dir=cache, builder=build,
                  parser_version="parser-2", graph_schema_version="graph-1")
    load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                  action_model_version="a3-capabilities-v2", cache_dir=cache, builder=build,
                  parser_version="parser-2", graph_schema_version="graph-2")
    assert calls == 3
    newest = max(cache.glob("*.json"), key=lambda path: path.stat().st_mtime_ns)
    newest.write_text('{"corrupt":true}', encoding="utf-8")
    _, meta = load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                            action_model_version="a3-capabilities-v2", cache_dir=cache, builder=build,
                            parser_version="parser-2", graph_schema_version="graph-2")
    assert calls == 4 and meta["cache_status"] == "miss_rebuilt"
    assert json.loads(newest.read_text(encoding="utf-8"))["metadata"]["integrity_status"] == "verified"


def test_concurrent_cache_access_builds_once(tmp_path):
    data, manifest = source(tmp_path)
    cache = tmp_path / "cache"
    calls = 0
    def build():
        nonlocal calls
        calls += 1
        return graph()
    def load():
        return load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                             action_model_version="a3-capabilities-v2", cache_dir=cache, builder=build)[0]
    with ThreadPoolExecutor(max_workers=4) as executor:
        graphs = list(executor.map(lambda _: load(), range(8)))
    assert calls == 1
    assert all(item.number_of_edges() == 3 for item in graphs)


def test_corrupted_source_is_detected_before_cache_use(tmp_path):
    data, manifest = source(tmp_path)
    cache = tmp_path / "cache"
    load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                  action_model_version="a3-capabilities-v2", cache_dir=cache, builder=graph)
    (data / "users.json").write_text("{}", encoding="utf-8")
    try:
        load_or_build(dataset_id="DS", dataset_dir=data, manifest_path=manifest,
                      action_model_version="a3-capabilities-v2", cache_dir=cache, builder=graph)
    except ValueError as exc:
        assert "Hash mismatch" in str(exc)
    else:
        raise AssertionError("Corrupted source was accepted")
