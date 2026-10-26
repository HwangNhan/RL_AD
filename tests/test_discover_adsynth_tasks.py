import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pytest
import yaml

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation.adsynth_discovery import (
    bounded_action_paths,
    discover_alternative_paths,
    fingerprint_inventory,
    parameterize_protocol_risk,
    qualify_task,
    scheduled_pairs,
    split_by_entry,
    split_protocol_by_entry,
)
from scripts import discover_adsynth_tasks as cli


def _two_path_fixture(*, direct=False):
    graph = nx.MultiDiGraph(action_model_version="a3-capabilities-v2")
    for node, kind in (("E", "User"), ("A", "Computer"), ("B", "Computer"),
                       ("T", "Computer")):
        graph.add_node(node, name=node, type=kind)
    actions = {
        "ea": {"id": "ea", "type": "ADMIN_ACCESS", "source": "E", "target": "A", "capability": "AdminTo"},
        "at": {"id": "at", "type": "ADMIN_ACCESS", "source": "A", "target": "T", "capability": "AdminTo"},
        "eb": {"id": "eb", "type": "ADMIN_ACCESS", "source": "E", "target": "B", "capability": "AdminTo"},
        "bt": {"id": "bt", "type": "ADMIN_ACCESS", "source": "B", "target": "T", "capability": "AdminTo"},
    }
    if direct:
        actions["et"] = {"id": "et", "type": "ADMIN_ACCESS", "source": "E", "target": "T", "capability": "AdminTo"}
    return graph, actions


def _env(graph, actions, *, horizon=4):
    return AttackPathEnv(graph, actions, "E", "T", horizon, "OBJECT_CONTROL",
                         action_model_version="a3-capabilities-v2")


def test_locked_protocol_risk_contract_parameterizes_by_action_semantics():
    protocol={'dataset_id':'ADSYNTH','run_id':'LOCKED','train_tasks':[
        {'task_id':'T','paths':[{'action_path':['session','admin']}],'risk_stratum':'unparameterized'}],
        'development_tasks':[],'test_tasks':[]}
    actions={
        'session':{'id':'session','type':'SESSION_CREDENTIAL_ACCESS','capability':'HasSession'},
        'admin':{'id':'admin','type':'ADMIN_ACCESS','capability':'AdminTo'},
    }
    risk=parameterize_protocol_risk(protocol,actions)
    assert risk['parameterized_task_count']==1
    assert risk['action_count']==2
    assert risk['actions']['session']['profile_version']=='adsynth-r3-action-risk-v1'
    assert risk['actions']['session']['resolution_provenance']['resolved_by']=='type'
    assert risk['actions']['admin']['resolution_provenance']['fallback_used'] is False
    assert protocol['train_tasks'][0]['risk_stratum']!='unparameterized'
    assert protocol['risk_contract']['fingerprint']==risk['fingerprint']
    assert risk['calibrated'] is False


def test_locked_protocol_risk_contract_rejects_unknown_action():
    protocol={'train_tasks':[{'paths':[{'action_path':['unknown']}]}],
              'development_tasks':[],'test_tasks':[]}
    with pytest.raises(ValueError,match='No security parameter mapping'):
        parameterize_protocol_risk(protocol,{'unknown':{'id':'unknown','type':'UNKNOWN'}})


def test_action_state_search_finds_and_replays_executable_paths():
    graph, actions = _two_path_fixture()
    result = bounded_action_paths(_env(graph, actions), max_states=100, max_seconds=2,
                                  max_paths_to_collect=3)
    assert result["status"] == "found"
    assert result["termination_reason"] == "path_limit_reached"
    assert len(result["paths"]) == 3
    assert ["ea", "at"] in result["paths"]
    assert ["eb", "bt"] in result["paths"]

    task, reason = qualify_task(graph, actions, dataset_id="synthetic", entry="E",
                                target="T", horizon=4, search_result=result)
    assert reason is None
    assert task["shortest_action_steps"] == 2
    assert task["declared_min_action_steps"] == 2
    assert task["tier"] == "tier_1"
    assert task["path_count"] == 3
    assert all(row["replay_success"] for row in task["paths"])


def test_one_action_task_is_rejected_even_when_alternatives_exist():
    graph, actions = _two_path_fixture(direct=True)
    result = bounded_action_paths(_env(graph, actions), max_states=100, max_seconds=2,
                                  max_paths_to_collect=3)
    assert ["et"] in result["paths"]
    task, reason = qualify_task(graph, actions, dataset_id="synthetic", entry="E",
                                target="T", horizon=4, search_result=result)
    assert task is None
    assert reason == "one_action_or_too_short"


def test_search_and_entry_disjoint_split_are_deterministic():
    graph, actions = _two_path_fixture()
    first = bounded_action_paths(_env(graph, actions), max_states=100, max_seconds=2)
    second = bounded_action_paths(_env(graph, actions), max_states=100, max_seconds=2)
    assert first["paths"] == second["paths"]
    rows = []
    for entry_index in range(5):
        for tier_index, (tier, steps) in enumerate((("tier_1", 2), ("tier_2", 3), ("tier_3", 5))):
            rows.append({"task_id": f"t-{entry_index}-{tier_index}", "entry": f"E{entry_index}",
                         "target_type": "Group" if tier_index % 2 else "Computer",
                         "tier": tier, "risk_stratum": "low", "shortest_action_steps": steps})
    one = split_by_entry(copy.deepcopy(rows), max_development_tasks=3,
                         min_holdout_tasks=10, seed=17)
    two = split_by_entry(copy.deepcopy(rows), max_development_tasks=3,
                         min_holdout_tasks=10, seed=17)
    assert one == two
    development, holdout, info = one
    assert info["status"] == "completed"
    assert len(development) == 3 and len(holdout) == 12
    assert {row["entry"] for row in development}.isdisjoint(
        {row["entry"] for row in holdout})


def test_insufficient_split_does_not_lower_action_length_gate():
    rows = [{"task_id": f"t{i}", "entry": "same-entry", "target_type": "Computer",
             "tier": "tier_1", "risk_stratum": "low", "shortest_action_steps": 2}
            for i in range(12)]
    development, holdout, info = split_by_entry(rows, max_development_tasks=2,
                                                min_holdout_tasks=10, seed=1)
    assert development == [] and holdout == []
    assert info["status"] == "insufficient_tasks"
    assert all(row["shortest_action_steps"] >= 2 for row in rows)


def test_pair_timeout_is_inconclusive_not_unreachable():
    graph, actions = _two_path_fixture()

    class Clock:
        value = 0.0
        def __call__(self):
            self.value += 0.2
            return self.value

    result = bounded_action_paths(_env(graph, actions), max_states=100,
                                  max_seconds=0.25, clock=Clock())
    assert result["status"] == "inconclusive"
    assert result["termination_reason"] == "max_seconds"


def test_two_paths_then_resource_limit_is_qualified_incomplete_search():
    graph, actions = _two_path_fixture()
    result = bounded_action_paths(_env(graph, actions), max_states=3, max_seconds=2,
                                  min_paths_required=2, max_paths_to_collect=3)
    assert result["status"] == "found"
    assert result["search_complete"] is False
    assert result["termination_reason"] == "resource_limit_after_minimum_paths"
    assert len(result["paths"]) == 2
    task, reason = qualify_task(graph, actions, dataset_id="synthetic", entry="E",
                                target="T", horizon=4, search_result=result)
    assert reason is None and task["path_count"] == 2


def test_one_path_then_resource_limit_remains_inconclusive():
    graph, actions = _two_path_fixture()
    result = bounded_action_paths(_env(graph, actions), max_states=2, max_seconds=2,
                                  min_paths_required=2, max_paths_to_collect=3)
    assert result["status"] == "inconclusive"
    assert result["search_complete"] is False
    assert result["termination_reason"] == "max_states"
    assert len(result["paths"]) == 1


def test_fingerprint_inventory_changes_when_input_changes(tmp_path):
    dataset = tmp_path / "normalized"
    dataset.mkdir()
    data_file = dataset / "objects.json"
    manifest = dataset / "manifest.json"
    data_file.write_text('{"objects": []}', encoding="utf-8")
    manifest.write_text('{"dataset_id": "synthetic"}', encoding="utf-8")
    first = fingerprint_inventory(dataset, manifest)
    data_file.write_text('{"objects": [{"id": "x"}]}', encoding="utf-8")
    second = fingerprint_inventory(dataset, manifest)
    assert first["dataset_sha256"] != second["dataset_sha256"]
    assert first["normalized_artifact_sha256"] == second["normalized_artifact_sha256"]


def _publishable_run(tmp_path):
    base = tmp_path / "runs"
    run = base / "run-1"
    run.mkdir(parents=True)
    tasks = [{"task_id": "dev", "entry": "E0"}]
    holdout = [{"task_id": f"h{i}", "entry": f"E{i + 1}"} for i in range(10)]
    protocol = {"protocol_version": "adsynth-action-state-v2", "dataset_id": "synthetic",
                "run_id": "run-1", "status": "completed", "seed": 4,
                "entry_disjoint": True,
                "task_counts": {"total": 11, "development": 1, "holdout": 10},
                "development_tasks": tasks, "holdout_tasks": holdout}
    payloads = {
        "task_candidates.json": tasks + holdout,
        "task_candidates.csv": "task_id\ndev\n",
        "rejected_summary.json": {},
        "locked_task_protocol.json": protocol,
    }
    for name, payload in payloads.items():
        path = run / name
        if isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(json.dumps(payload), encoding="utf-8")
    files = {name: hashlib.sha256((run / name).read_bytes()).hexdigest()
             for name in payloads}
    manifest = {"run_id": "run-1", "files": files}
    (run / "discovery_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return base, run, protocol, manifest


def test_publish_pointer_and_config_resolve_to_existing_completed_run(tmp_path):
    base, run, protocol, manifest = _publishable_run(tmp_path)
    config = tmp_path / "protocol.yaml"
    cli.publish(run, base, config, protocol, manifest)
    pointer = json.loads((base / "current.json").read_text(encoding="utf-8"))
    assert pointer["status"] == "completed"
    assert (base / pointer["relative_path"] / "discovery_manifest.json").is_file()
    published = yaml.safe_load(config.read_text(encoding="utf-8"))
    artifact = Path(published["artifact"])
    if not artifact.is_absolute():
        artifact = cli.ROOT / artifact
    assert artifact.is_file()
    assert published["artifact_sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()


def test_publish_refuses_insufficient_run_without_mutating_registry(tmp_path):
    base, run, protocol, manifest = _publishable_run(tmp_path)
    protocol["status"] = "insufficient_tasks"
    config = tmp_path / "protocol.yaml"
    before = {path: path.read_bytes() for path in cli.ROOT.glob("configs/evaluation/*") if path.is_file()}
    with pytest.raises(ValueError, match="did not pass"):
        cli.publish(run, base, config, protocol, manifest)
    assert not (base / "current.json").exists()
    assert not config.exists()
    assert before == {path: path.read_bytes() for path in before}


def test_invalid_registry_is_replaced_without_deleting_history(tmp_path):
    base, run, _, _ = _publishable_run(tmp_path)
    (base / "current.json").write_text(json.dumps({"run_id": "run-1",
        "relative_path": "run-1", "status": "completed"}), encoding="utf-8")
    assert cli.registry_is_valid(base) is False
    config = tmp_path / "protocol.yaml"
    cli.invalidate_registry(base, config, "failed new gate")
    pointer = json.loads((base / "current.json").read_text(encoding="utf-8"))
    assert pointer == {"status": "unavailable", "reason": "failed new gate",
                       "previous_run_id": "run-1", "relative_path": None}
    assert run.is_dir()
    assert yaml.safe_load(config.read_text(encoding="utf-8"))["artifact"] is None

    cli.invalidate_registry(base, config, "still no valid run")
    pointer = json.loads((base / "current.json").read_text(encoding="utf-8"))
    assert pointer["previous_run_id"] == "run-1"


def test_cli_defaults_do_not_publish_or_target_repository_output(tmp_path):
    args = cli.arguments(["--output-dir", str(tmp_path)])
    assert args.publish_protocol is False
    assert args.output_dir == tmp_path
    assert args.min_action_steps == 2
    assert (args.train_tasks, args.development_tasks, args.test_tasks) == (8, 4, 4)
    assert args.max_tasks == 16
    assert args.min_paths_required == 2
    assert args.max_paths_to_collect == 3


def test_target_expansion_rule_is_independent_of_learning_results():
    graph, actions = _two_path_fixture()
    graph.add_node("DA", name="DOMAIN ADMINS@LAB", type="Group")
    graph.add_node("OPS", name="BACKUP OPERATORS@LAB", type="Group")
    graph.add_node("ORDINARY", name="ORDINARY GROUP@LAB", type="Group")
    actions.update({
        "to-da": {"id": "to-da", "type": "ADMIN_ACCESS", "source": "A", "target": "DA"},
        "to-ops": {"id": "to-ops", "type": "ADMIN_ACCESS", "source": "A", "target": "OPS"},
        "to-ordinary": {"id": "to-ordinary", "type": "ADMIN_ACCESS", "source": "A", "target": "ORDINARY"},
    })
    primary, expanded, policy = cli.target_pool(graph, actions)
    assert "DA" in primary
    assert "OPS" in expanded
    assert policy["centrality_measure"] == "capability in-degree"


def test_pair_scheduler_interleaves_target_tiers_and_is_deterministic():
    graph, actions = _two_path_fixture()
    graph.add_node("P", name="DOMAIN ADMINS@LAB", type="Group")
    graph.add_node("X", name="BACKUP OPERATORS@LAB", type="Group")
    actions.update({
        "ap": {"id": "ap", "type": "ADMIN_ACCESS", "source": "A", "target": "P"},
        "bp": {"id": "bp", "type": "ADMIN_ACCESS", "source": "B", "target": "P"},
        "ax": {"id": "ax", "type": "ADMIN_ACCESS", "source": "A", "target": "X"},
        "bx": {"id": "bx", "type": "ADMIN_ACCESS", "source": "B", "target": "X"},
    })
    first, audit = scheduled_pairs(graph, actions, ["P"], ["X"], seed=12,
                                   max_pairs=10, min_distance=2, max_distance=4)
    second, _ = scheduled_pairs(graph, actions, ["P"], ["X"], seed=12,
                                max_pairs=10, min_distance=2, max_distance=4)
    assert first == second
    assert [row[2] for row in first[:2]] == ["primary", "expanded"]
    assert audit["scheduled_by_target_tier"]["primary"] > 0
    assert audit["scheduled_by_target_tier"]["expanded"] > 0


def test_insufficient_run_preserves_unassigned_qualified_candidates(tmp_path):
    candidate = {"task_id": "candidate-1", "entry": "E", "entry_name": "E",
                 "entry_type": "User", "target": "T", "target_name": "T",
                 "target_type": "Computer", "goal_mode": "OBJECT_CONTROL", "horizon": 10,
                 "path_count": 2, "declared_min_action_steps": 2,
                 "shortest_action_steps": 3, "max_action_steps": 4,
                 "tier": "tier_2", "risk_stratum": "low", "replay_verified": True}
    context = {"dataset_id": "synthetic", "run_id": "failed-run",
               "limits": {"min_action_steps": 2}, "fingerprints": {},
               "action_model_version": "a3-capabilities-v2", "reward_fingerprint": "reward",
               "target_policy": {}}
    protocol, manifest = cli.write_run(
        tmp_path, SimpleNamespace(seed=7), context, [candidate], {"inconclusive": 2}, 3,
        "insufficient_tasks", "global_timeout", 1.5,
        {"status": "insufficient_tasks", "entry_disjoint": True})
    assert protocol["task_counts"]["total"] == 1
    assert protocol["task_counts"]["by_shortest_action_steps"] == {"3": 1}
    assert protocol["development_tasks"] == [] and protocol["holdout_tasks"] == []
    stored = json.loads((tmp_path / "task_candidates.json").read_text(encoding="utf-8"))
    assert stored == [candidate]
    assert manifest["status"] == "insufficient_tasks"


def _qualified_rows(count=16):
    return [{"task_id": f"task-{i:02d}", "entry": f"E{i:02d}",
             "target": f"T{i % 5}", "target_type": "Computer",
             "tier": "tier_1", "risk_stratum": "low",
             "shortest_action_steps": 2, "path_count": 2,
             "replay_verified": True}
            for i in range(count)]


def test_protocol_split_is_exact_entry_disjoint_and_deterministic():
    rows = _qualified_rows()
    first, first_info = split_protocol_by_entry(copy.deepcopy(rows), seed=99)
    second, second_info = split_protocol_by_entry(copy.deepcopy(rows), seed=99)
    assert first == second and first_info == second_info
    assert {name: len(values) for name, values in first.items()} == {
        "train": 8, "development": 4, "test": 4}
    entry_sets = [{row["entry"] for row in first[name]}
                  for name in ("train", "development", "test")]
    assert entry_sets[0].isdisjoint(entry_sets[1])
    assert entry_sets[0].isdisjoint(entry_sets[2])
    assert entry_sets[1].isdisjoint(entry_sets[2])
    pairs = [(row["entry"], row["target"])
             for values in first.values() for row in values]
    assert len(pairs) == len(set(pairs)) == 16


def test_protocol_split_stays_insufficient_until_exact_feasibility():
    split, info = split_protocol_by_entry(_qualified_rows(15), seed=4)
    assert info["status"] == "insufficient_tasks"
    assert info["shortage"] == 1
    assert all(not rows for rows in split.values())
    split, info = split_protocol_by_entry(_qualified_rows(16), seed=4)
    assert info["status"] == "completed"


def test_duplicate_pair_cannot_fill_protocol():
    rows = _qualified_rows(15)
    duplicate = dict(rows[0], task_id="different-id")
    split, info = split_protocol_by_entry(rows + [duplicate], seed=4)
    assert info["status"] == "insufficient_tasks"
    assert all(not values for values in split.values())


def test_replay_failure_rejects_candidate():
    graph, actions = _two_path_fixture()
    result = {"status": "found", "search_complete": True,
              "termination_reason": "state_space_exhausted", "limit_reason": None,
              "paths": [["missing-action"], ["ea", "at"]],
              "expanded_states": 3, "transitions": 3,
              "horizon_cutoffs": 0, "seconds": 0.1}
    task, reason = qualify_task(graph, actions, dataset_id="synthetic", entry="E",
                                target="T", horizon=4, search_result=result)
    assert task is None and reason == "one_action_or_too_short"
    result["paths"][0] = ["ea", "missing-action"]
    task, reason = qualify_task(graph, actions, dataset_id="synthetic", entry="E",
                                target="T", horizon=4, search_result=result)
    assert task is None and reason == "replay_failed"


def test_diagnostic_writer_never_mutates_locked_protocol(tmp_path):
    base = tmp_path / "runs"; run = base / "diag"; run.mkdir(parents=True)
    pointer = base / "current.json"; pointer.write_text('{"run_id":"locked"}', encoding="utf-8")
    config = tmp_path / "protocol.yaml"; config.write_text("status: completed\n", encoding="utf-8")
    before = (pointer.read_bytes(), config.read_bytes())
    context = {"run_id": "diag", "dataset_id": "synthetic", "split_counts": {
        "train": 8, "development": 4, "test": 4}, "limits": {},
        "action_model_version": "a3-capabilities-v2", "reward_fingerprint": "reward",
        "fingerprints": {"dataset_sha256": "dataset", "source_zip_sha256": "zip",
                          "discovery_source_sha256": "source"},
        "seed": 1, "target_policy": {}, "diagnostic_gate": {}}
    cli.write_diagnostic_run(run, context=context, counters={}, candidates=[], rejected=[],
        trace=[], replay_results=[], status="diagnostic_fail", termination_reason="timeout",
        runtime=1.0, split_info={"status": "insufficient_tasks"})
    assert (pointer.read_bytes(), config.read_bytes()) == before
    assert {path.name for path in run.iterdir()} == {
        "discovery_manifest.json", "counters.json", "candidate_tasks.json",
        "rejected_tasks.json", "scheduler_trace.csv", "replay_results.json"}
    manifest = json.loads((run / "discovery_manifest.json").read_text(encoding="utf-8"))
    assert manifest["published"] is False
    assert set(manifest["fingerprints"]) >= {"dataset_sha256", "source_zip_sha256",
                                                "discovery_source_sha256",
                                                "protocol_contract_sha256"}


def test_inconclusive_rejected_metrics_remain_nullable():
    row = cli.rejected_task_record(sequence=1, entry="E", target="T",
        target_tier="primary", estimated_action_distance=2, reason="inconclusive",
        search_result={"status": "inconclusive", "search_complete": False,
                       "limit_reason": "max_states", "paths": [["ea"]]})
    assert row["paths_found"] == 1
    assert row["shortest_action_steps"] is None


def test_sliced_exact_search_finds_alternative_paths_and_full_replay():
    graph, actions = _two_path_fixture()
    # Irrelevant ticket-like branch must not enter the target dependency slice.
    graph.add_node("Z", name="Z", type="User")
    actions["irrelevant"] = {"id": "irrelevant", "type": "ADMIN_ACCESS",
                              "source": "E", "target": "Z"}
    env = _env(graph, actions)
    result = discover_alternative_paths(env, max_states=100, max_seconds=2)
    assert result["status"] == "found"
    assert len(result["paths"]) >= 2
    assert result["slice_action_count"] < result["full_action_count"]
    assert all(row["replay_success"] for row in
               __import__("rladpath.evaluation.adsynth_discovery", fromlist=["replay_paths"])
               .replay_paths(env, result["paths"]))


def test_diagnostic_gate_does_not_require_resource_limited_example():
    counters = {name: 0 for name in cli.COUNTER_NAMES}
    counters.update(primary_pairs_evaluated=1, expanded_pairs_evaluated=1)
    candidate = {"shortest_action_steps": 2,
                 "paths": [{"replay_success": True, "action_path": ["a", "b"]},
                           {"replay_success": True, "action_path": ["c", "d"]}],
                 "search": {"status": "found", "search_complete": True,
                            "termination_reason": "alternatives_verified"}}
    checks, passed = cli.diagnostic_gate(counters, [candidate],
                                          {"status": "insufficient_tasks"})
    assert passed is True
    assert "resource_limited_minimum_paths_recognized" not in checks


def test_published_adsynth_protocol_integrity_and_properties():
    root = Path(__file__).resolve().parents[1]
    current_ptr = root / "outputs/adsynth_task_discovery/current.json"
    assert current_ptr.is_file(), "current.json must exist"
    pointer = json.loads(current_ptr.read_text(encoding="utf-8"))
    assert pointer["status"] == "completed"
    assert pointer["validated"] is True

    run_dir = root / "outputs/adsynth_task_discovery" / pointer["relative_path"]
    protocol_path = run_dir / "protocol.json"
    assert protocol_path.is_file()
    assert hashlib.sha256(protocol_path.read_bytes()).hexdigest() == pointer["protocol_sha256"]

    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    assert cli.validate_protocol(protocol) is True
    assert protocol["task_counts"] == {"total": 16, "train": 8, "development": 4, "test": 4}
    assert len(protocol["train_tasks"]) == 8
    assert len(protocol["development_tasks"]) == 4
    assert len(protocol["test_tasks"]) == 4

    all_tasks = protocol["train_tasks"] + protocol["development_tasks"] + protocol["test_tasks"]
    assert len({t["entry"] for t in all_tasks}) == 16, "Must have zero entry leakage"
    assert len({(t["entry"], t["target"]) for t in all_tasks}) == 16, "Must have 16 unique pairs"
    assert sum(t["shortest_action_steps"] >= 3 for t in all_tasks) >= 4, "Must have at least 4 tasks >= 3 steps"
    assert len({t["target"] for t in all_tasks}) >= 2, "Must have at least 2 distinct targets"
    assert all(t["replay_verified"] is True for t in all_tasks)
    assert all(all(p["replay_success"] is True for p in t["paths"]) for t in all_tasks)

    manifest_path = run_dir / "discovery_manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "completed"

    integrity_path = run_dir / "integrity.json"
    assert integrity_path.is_file()
    integrity = json.loads(integrity_path.read_text(encoding="utf-8"))
    assert integrity["verified"] is True
    assert integrity["tasks"] == 16
    assert integrity["entry_leakage"] == 0

