"""Build a read-only preflight for proposal_aligned_path_benchmark_v1.

Only the locked train and development graphs are opened for task qualification.
The holdout is mapped from registration receipts and remains unopened.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
from time import perf_counter

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.evaluation.adsynth_discovery import (  # noqa: E402
    ADSYNTH_ACTION_SECURITY_PARAMETERS,
    replay_paths,
    scheduled_pairs,
    stable_digest,
)
from rladpath.evaluation.choke_point_targets import entry_eligibility, target_eligibility  # noqa: E402
from rladpath.risk_profiles import resolve_action_security_parameters  # noqa: E402
from scripts.discover_choke_point_protocol_v2 import source_highvalue_map  # noqa: E402
from scripts.generate_choke_point_ground_truth import load_model  # noqa: E402

CONFIG = ROOT / "configs/evaluation/proposal_aligned_path_benchmark_v1.yaml"
OUTPUT_BASE = ROOT / "outputs/proposal_aligned_path_benchmark_v1/preflight"
DATASET_IDS = (
    "UP_efa823a54f6f4e44",
    "UP_8124cd85d630496b",
    "UP_fb3a07b7b4ca445d",
    "UP_27664bdaa11547c5",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relative(path: Path | str) -> str:
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def topology_fingerprint(closure: dict) -> str:
    fingerprints = closure["reload_fingerprints"]
    topology = {
        name: fingerprints[name]["registered_sha256"]
        for name in ("nodes.json", "edges.json")
    }
    return stable_digest(topology)


def dataset_mapping(dataset_id: str) -> dict:
    upload_dir = ROOT / "outputs/uploads" / dataset_id
    closure_path = upload_dir / "conversion/registration_closure.json"
    report_path = upload_dir / "conversion/adsynth_conversion_report.json"
    upload_path = upload_dir / "upload.json"
    config_path = ROOT / "configs/datasets" / f"{dataset_id}.yaml"
    closure, report, upload = read_json(closure_path), read_json(report_path), read_json(upload_path)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    manifest_path = ROOT / config["manifest"]
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    raw_path = ROOT / closure["raw_jsonl"]
    zip_path = ROOT / closure["registered_source_zip"]
    actual_raw_hash = sha256_file(raw_path)
    actual_zip_hash = sha256_file(zip_path)
    if actual_raw_hash != closure["raw_jsonl_sha256"]:
        raise ValueError(f"Raw hash mismatch for {dataset_id}")
    if actual_zip_hash != closure["registered_source_zip_sha256"]:
        raise ValueError(f"ZIP hash mismatch for {dataset_id}")
    if report.get("converter_version") is None:
        raise ValueError(f"Missing converter version for {dataset_id}")
    return {
        "dataset_id": dataset_id,
        "conversion_receipt": relative(closure_path),
        "conversion_receipt_sha256": sha256_file(closure_path),
        "converter_report": relative(report_path),
        "converter_report_sha256": sha256_file(report_path),
        "converter_version": report["converter_version"],
        "raw_source": relative(raw_path),
        "raw_sha256": actual_raw_hash,
        "converted_sharphound_zip": relative(zip_path),
        "zip_sha256": actual_zip_hash,
        "registered_dataset_id": upload["id"],
        "dataset_config": relative(config_path),
        "dataset_config_sha256": sha256_file(config_path),
        "normalized_graph": relative(config["dataset_dir"]),
        "normalized_manifest": relative(manifest_path),
        "backing_graph": relative(upload_dir / upload.get("graphArtifacts", "build")),
        "graph_artifact_hashes": {
            name: row["registered_sha256"]
            for name, row in closure["reload_fingerprints"].items()
        },
        "topology_fingerprint": topology_fingerprint(closure),
        "reload_equivalent": closure["reload_equivalent"],
        "provenance": {
            "source_type": manifest["provenance"]["source_type"],
            "empirical": manifest["provenance"]["empirical"],
            "source_sha256": manifest["provenance"]["source_sha256"],
            "upload_record": relative(upload_path),
        },
        "graph_opened_for_qualification": False,
    }


def security_parameters(action_id: str, action: dict):
    if action.get("type") == "SESSION_CREDENTIAL_ACCESS" or action.get("capability") == "HasSession":
        params = ADSYNTH_ACTION_SECURITY_PARAMETERS["HasSession"]
        provenance = {"resolved_by": "type", "canonical_type": "HasSession", "fallback_used": False}
    else:
        params, record = resolve_action_security_parameters(action, action_id=action_id)
        provenance = record["resolution_provenance"]
    return params, provenance


def path_metrics(path: list[str], actions: dict, contract: dict) -> dict:
    success, undetected, effort = 1.0, 1.0, 0.0
    parameter_records = []
    for action_id in path:
        action = actions[action_id]
        params, provenance = security_parameters(action_id, action)
        success *= params.success_probability
        undetected *= 1.0 - params.detection_probability
        effort += params.effort_cost
        parameter_records.append({
            "action_id": action_id,
            "action_type": action.get("type"),
            "capability": action.get("capability"),
            "effort_cost": params.effort_cost,
            "success_probability": params.success_probability,
            "detection_probability": params.detection_probability,
            "source": "modeled_assumption",
            "calibrated": False,
            "resolution_provenance": provenance,
        })
    detection = 1.0 - undetected
    score = (
        contract["goal_value"] * success
        - contract["effort_weight"] * effort
        - contract["detection_weight"] * detection
    )
    return {
        "path_length": len(path),
        "effort_cost": effort,
        "success_probability": success,
        "detection_probability": detection,
        "expected_value_score": score,
        "parameters": parameter_records,
    }


def route_family(path: list[str], actions: dict) -> str:
    semantic_steps = []
    for action_id in path:
        action = actions[action_id]
        semantic_steps.append({
            "type": action.get("type"),
            "capability": action.get("capability"),
            "source": action.get("actor", action.get("source")),
            "target": action.get("target"),
        })
    return stable_digest(semantic_steps)[:16]


def tradeoff_witness(metrics: list[dict], high_threshold: float, improvement: float):
    for short in sorted(metrics, key=lambda row: (row["path_length"], row["path_index"])):
        if short["detection_probability"] < high_threshold:
            continue
        for long in sorted(metrics, key=lambda row: (row["path_length"], row["path_index"])):
            if long["path_length"] <= short["path_length"]:
                continue
            stealthier = long["detection_probability"] <= short["detection_probability"] - improvement
            higher_value = long["expected_value_score"] > short["expected_value_score"]
            if stealthier or higher_value:
                return {
                    "short_path_index": short["path_index"],
                    "long_path_index": long["path_index"],
                    "short_detection_probability": short["detection_probability"],
                    "long_detection_probability": long["detection_probability"],
                    "short_expected_value_score": short["expected_value_score"],
                    "long_expected_value_score": long["expected_value_score"],
                    "longer_route_is_stealthier": stealthier,
                    "longer_route_has_higher_expected_value": higher_value,
                }
    return None


def qualify_split(split: str, split_config: dict, config: dict):
    dataset_id = split_config["dataset_id"]
    dataset_config_path = ROOT / "configs/datasets" / f"{dataset_id}.yaml"
    dataset_config, graph, actions = load_model(dataset_config_path)
    if dataset_config["action_model_version"] != config["action_model_version"]:
        raise ValueError(f"Action model mismatch for {dataset_id}")
    highvalue = source_highvalue_map(dataset_config)
    acted_on = {action["target"] for action in actions.values()}
    targets = sorted(
        node for node, data in graph.nodes(data=True)
        if node in acted_on and target_eligibility(node, data, highvalue.get(node, False))["eligible"]
    )
    q = config["qualification"]
    pairs, scheduling = scheduled_pairs(
        graph,
        actions,
        targets,
        [],
        seed=config["selection_seed"],
        max_pairs=q["max_pairs_per_split"],
        min_distance=1,
        max_distance=config["horizon"],
    )
    rows, qualified, used_attributes = [], [], {}
    decisions = Counter()
    started = perf_counter()
    for sequence, (entry, target, tier, estimated_distance) in enumerate(pairs, 1):
        if perf_counter() - started >= q["max_total_seconds_per_split"]:
            decisions["survey_time_limit"] += 1
            break
        if len(qualified) >= q["target_task_count_per_split"]:
            decisions["target_task_count_reached"] += 1
            break
        entry_meta = entry_eligibility(graph, entry, highvalue.get(entry, False), target)
        row = {
            "split": split,
            "dataset_id": dataset_id,
            "sequence": sequence,
            "entry": entry,
            "target": target,
            "estimated_distance": estimated_distance,
            "search_status": "not_run",
            "route_count": 0,
            "route_family_count": 0,
            "action_count": 0,
            "replay_passed": False,
            "hop_risk_tradeoff": False,
            "preferred_three_route_families": False,
            "qualified": False,
            "reason": "",
        }
        if not entry_meta["eligible"]:
            row["reason"] = "entry_gate"
            decisions[row["reason"]] += 1
            rows.append(row)
            continue
        env = AttackPathEnv(
            graph, actions, entry, target, config["horizon"], config["goal_mode"],
            action_model_version=config["action_model_version"],
        )
        if env.is_goal(env.initial_state()):
            row["reason"] = "goal_true_at_initial_state"
            decisions[row["reason"]] += 1
            rows.append(row)
            continue
        result = gt.enumerate_minimal_paths(env, {
            "max_states": q["max_states_per_pair"],
            "max_seconds": q["max_seconds_per_pair"],
            "max_raw_paths": q["max_raw_paths_per_pair"],
        })
        paths = [record["actions"] for record in result["paths"]]
        replay_records = replay_paths(env, paths) if paths else []
        replay_passed = bool(replay_records) and all(record["replay_success"] for record in replay_records)
        families = {route_family(path, actions) for path in paths}
        path_rows = []
        for path_index, path in enumerate(paths):
            metric = path_metrics(path, actions, config["modeled_attributes"]["expected_value_contract"])
            metric.update(path_index=path_index, action_path=path, route_family=route_family(path, actions))
            path_rows.append(metric)
            for parameter in metric.pop("parameters"):
                used_attributes[parameter["action_id"]] = parameter
        witness = tradeoff_witness(
            path_rows,
            q["high_detection_threshold"],
            q["minimum_detection_improvement"],
        )
        action_ids = {action_id for path in paths for action_id in path}
        row.update(
            search_status=result["status"],
            route_count=len(paths),
            route_family_count=len(families),
            action_count=len(action_ids),
            replay_passed=replay_passed,
            hop_risk_tradeoff=witness is not None,
            preferred_three_route_families=len(families) >= q["preferred_route_families"],
        )
        criteria = {
            "search_complete_reachable": result["status"] == "complete_reachable",
            "minimum_successful_routes": len(paths) >= q["minimum_successful_routes"],
            "minimum_route_families": len(families) >= q["minimum_route_families"],
            "all_routes_replay": replay_passed,
            "hop_risk_tradeoff": witness is not None,
        }
        failed = [name for name, passed in criteria.items() if not passed]
        row["qualified"] = not failed
        row["reason"] = "qualified" if not failed else ";".join(failed)
        decisions[row["reason"]] += 1
        rows.append(row)
        if row["qualified"]:
            qualified.append({
                "task_id": "pabv1_" + stable_digest({
                    "dataset_id": dataset_id,
                    "entry": entry,
                    "target": target,
                    "horizon": config["horizon"],
                })[:16],
                "dataset_id": dataset_id,
                "entry": entry,
                "target": target,
                "entry_name": graph.nodes[entry].get("name", entry),
                "target_name": graph.nodes[target].get("name", target),
                "goal_mode": config["goal_mode"],
                "horizon": config["horizon"],
                "route_count": len(paths),
                "route_family_count": len(families),
                "preferred_three_route_families": row["preferred_three_route_families"],
                "action_count": len(action_ids),
                "tradeoff_witness": witness,
                "paths": path_rows,
                "search_limits": {
                    "max_states": q["max_states_per_pair"],
                    "max_seconds": q["max_seconds_per_pair"],
                    "max_raw_paths": q["max_raw_paths_per_pair"],
                },
                "selection_uses_ground_truth_policy_label": False,
            })
    context = {
        "dataset_id": dataset_id,
        "graph_fingerprint": gt.graph_fingerprint(graph),
        "action_catalog_fingerprint": gt.catalog_fingerprint(actions),
        "catalog_action_count": len(actions),
        "graph_node_count": graph.number_of_nodes(),
        "graph_edge_count": graph.number_of_edges(),
        "entry_target_pairs_considered": len(rows),
        "qualified_task_count": len(qualified),
        "qualified_route_count": sum(task["route_count"] for task in qualified),
        "qualified_route_family_count": sum(task["route_family_count"] for task in qualified),
        "qualified_unique_action_count": len({
            action_id for task in qualified for path in task["paths"] for action_id in path["action_path"]
        }),
        "decisions": dict(sorted(decisions.items())),
        "scheduling": scheduling,
        "survey_seconds": perf_counter() - started,
    }
    return rows, qualified, context, used_attributes


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output-base", type=Path, default=OUTPUT_BASE)
    parser.add_argument("--run-id")
    args = parser.parse_args(argv)
    config_path = args.config if args.config.is_absolute() else ROOT / args.config
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if config["status"] != "draft_preflight" or config["test_opened"] is not False:
        raise ValueError("Preflight config must remain draft_preflight with test_opened=false")
    if config["splits"]["holdout"]["opened"] is not False:
        raise ValueError("Holdout must remain unopened")

    mappings = {dataset_id: dataset_mapping(dataset_id) for dataset_id in DATASET_IDS}
    for split in ("train", "development"):
        expected = config["splits"][split]
        actual = mappings[expected["dataset_id"]]
        raw_path = ROOT / expected["raw_path"]
        if sha256_file(raw_path) != expected["raw_sha256"]:
            raise ValueError(f"Canonical raw hash mismatch for {split}")
        if actual["raw_sha256"] != expected["raw_sha256"]:
            raise ValueError(f"Registration mapping mismatch for {split}")
    holdout_id = config["splits"]["holdout"]["dataset_id"]
    if "2026102411" not in mappings[holdout_id]["converted_sharphound_zip"]:
        raise ValueError("Holdout receipt does not prove seed 2026102411")

    all_rows, tasks, contexts, attributes = [], {}, {}, {}
    for split in ("train", "development"):
        rows, split_tasks, context, split_attributes = qualify_split(split, config["splits"][split], config)
        all_rows.extend(rows)
        tasks[split], contexts[split] = split_tasks, context
        attributes.update(split_attributes)
        mappings[context["dataset_id"]]["graph_opened_for_qualification"] = True
        mappings[context["dataset_id"]]["loaded_graph_fingerprint"] = context["graph_fingerprint"]
        mappings[context["dataset_id"]]["loaded_action_catalog_fingerprint"] = context["action_catalog_fingerprint"]

    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = (args.output_base if args.output_base.is_absolute() else ROOT / args.output_base) / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    source_mapping = {
        "schema_version": "rladpath.source-mapping.v1",
        "run_id": run_id,
        "raw_sources_verified": True,
        "datasets": mappings,
    }
    split_manifest = {
        "benchmark_id": config["benchmark_id"],
        "status": config["status"],
        "test_opened": False,
        "config": relative(config_path),
        "config_sha256": sha256_file(config_path),
        "splits": config["splits"],
        "excluded_sources": config["excluded_sources"],
        "qualified_tasks": tasks,
        "selection_basis": config["qualification"]["selection_basis"],
        "learned_or_planner_output_used": False,
    }
    modeled = {
        "schema_version": "rladpath.modeled-attributes.v1",
        "profile_version": config["modeled_attributes"]["profile_version"],
        "source": "modeled_assumption",
        "calibrated": False,
        "raw_adsynth_modified": False,
        "probabilities_inferred_from_events": False,
        "attributes": {
            "effort_cost": {"source": "modeled_assumption", "calibrated": False},
            "exploitability_success_probability": {"source": "modeled_assumption", "calibrated": False},
            "detection_probability": {"source": "modeled_assumption", "calibrated": False},
            "prerequisite": {"source": "modeled_assumption", "calibrated": False,
                             "derived_by": "a3-capabilities-v2 action preconditions"},
            "capability_transition": {"source": "modeled_assumption", "calibrated": False,
                                      "derived_by": "a3-capabilities-v2 transition semantics"},
        },
        "expected_value_contract": config["modeled_attributes"]["expected_value_contract"],
        "used_action_parameters": {key: attributes[key] for key in sorted(attributes)},
    }
    enough = all(contexts[split]["qualified_task_count"] > 0 for split in ("train", "development"))
    summary = {
        "benchmark_id": config["benchmark_id"],
        "run_id": run_id,
        "preflight_status": "ready_for_review" if enough else "qualification_blocked",
        "training_performed": False,
        "tuning_performed": False,
        "holdout_opened": False,
        "holdout_dataset_id": holdout_id,
        "raw_source_hashes_verified": True,
        "split_results": contexts,
        "baseline_contract": config["baselines"],
        "limits": {
            "qualification": config["qualification"],
            "scope": "bounded deterministic survey; not exhaustive across all entry-target pairs",
        },
        "review_gate": "Do not train or open holdout until this preflight is reviewed.",
    }
    write_json(run_dir / "source_mapping.json", source_mapping)
    write_json(run_dir / "split_manifest.json", split_manifest)
    with (run_dir / "task_qualification.csv").open("w", newline="", encoding="utf-8") as stream:
        fields = [
            "split", "dataset_id", "sequence", "entry", "target", "estimated_distance",
            "search_status", "route_count", "route_family_count", "action_count", "replay_passed",
            "hop_risk_tradeoff", "preferred_three_route_families", "qualified", "reason",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(all_rows)
    write_json(run_dir / "modeled_attributes.json", modeled)
    write_json(run_dir / "preflight_summary.json", summary)
    readme = f"""# Proposal-aligned path benchmark v1 — preflight {run_id}

This is a read-only preflight. No Q-learning training or tuning was run. The holdout graph
`{holdout_id}` (ADSynth seed 2026102411) was mapped from registration provenance only and was not loaded.

Train uses `UP_efa823a54f6f4e44` (raw 14-13); development uses `UP_8124cd85d630496b`
(raw 14-14). Task selection uses bounded structural path enumeration, replay, and the disclosed
uncalibrated modeled attributes. It does not use learned policy output or a ground-truth path as policy input.

The survey is bounded by the limits in `preflight_summary.json`. A qualified task has at least two
replay-valid semantic route families plus a shorter/high-detection versus longer/stealthier-or-higher-value
tradeoff. Three route families are preferred and reported separately.

BFS is minimum-hop, Dijkstra uses static additive effort cost, and Q-learning remains a state-dependent
policy. All must later use the same graph, entry, target, goal, horizon, and evaluator.
"""
    (run_dir / "README.md").write_text(readme, encoding="utf-8")
    hash_rows = []
    for path in sorted(run_dir.iterdir(), key=lambda item: item.name):
        if path.name == "SHA256.csv":
            continue
        hash_rows.append({"relative_path": relative(path), "sha256": sha256_file(path), "bytes": path.stat().st_size})
    with (run_dir / "SHA256.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("relative_path", "sha256", "bytes"))
        writer.writeheader()
        writer.writerows(hash_rows)
    print(json.dumps({"run_dir": relative(run_dir), **summary}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
