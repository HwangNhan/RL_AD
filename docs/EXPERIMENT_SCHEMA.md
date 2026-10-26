# Experiment and artifact schemas

## Implemented in this stabilization

Python artifacts use `schema_version: 2`. Mapping artifacts carry the version at
the root; list artifacts (`action_catalog.json`, `training_history.json`) use
`{schema_version: 2, items: [...]}`. CSV history remains a tabular companion to
the versioned JSON history, with a `schema_version` column on every CSV row.
The React aggregate also uses schema version 2 and
normalizes artifact list envelopes into arrays. Historical artifacts remain
untouched and are excluded from current export selection.

| Artifact | Meaning |
|---|---|
| run_metadata.json | Runtime lifecycle, run_id, command, completed/failed status, structured error; input identity/version fields retained for compatibility |
| validation_report.json | Integrity/schema validation, object counts, checksums, reconciliation rules |
| graph_summary.json | Node/edge/action counts and type/relation counts, not raw object count |
| action_catalog.json | Stable modeled action ID/type/source/target/capability and display names |
| scenario_validation.json | Dataset/entry/target identity, goal mode, reachability result, validation status |
| bfs_result.json | Reachability and shortest modeled action-count path using the shared transition |
| training_history.json / .csv | Per-episode return, length, success, epsilon, termination |
| q_table.json | `metadata_kind: immutable_training_metadata`, `training_metadata`, entries keyed by direct controlled-state/action ID; no mutable `running` status inside the saved model |
| learned_path.json | Separate greedy evaluation with epsilon 0; explicit goal mode, endpoint IDs, actions, reward and BFS comparison |
| semantic_diff.json | Versioned per-run snapshot comparison; complete history retained |
| latest_semantic_diff.json | Explicit latest pointer/summary at snapshot output level; never replaces per-run history |
| quality_reports/{run_id}/dataset_quality.json / .csv | Versioned quality reports with preserved history; explicit latest_dataset_quality companions |

Training metadata is an immutable copy of input and hyperparameter fields.
Runtime status belongs to run_metadata; dataset provenance contains source type,
collector, host availability, role, quality and checksums. Saved model loading
requires matching dataset ID, scenario ID, seed, R1 profile/configuration version,
goal mode, action catalog version, max_steps and dataset checksums. Reject unknown,
duplicate, nonfinite or unavailable state/action entries. Version 1 models require
retraining; do not infer goal semantics from an old model.

The source action catalog version is `a1-capabilities-v1`; R1 configuration is
`R1-v1`. Goal changes are tracked separately by goal_mode. B0 is a completed
graph-only build, not a failed training run. Current exporter selects the latest
completed version 2 `build` run for B0 and `all` run for each functional fixture.

## Future experiment record (not implemented)

Required identity fields: experiment_id, schema_version, dataset release ID,
snapshot ID, source_type, maturity_stage, dataset checksums, collection condition
ID, graph/action catalog versions, scenario version, exact expected_actions,
source/target IDs and goal mode. Preserve code commit if available, interpreter,
dependency lock hash and configuration digest.

Execution fields: algorithm/version, seed list, train/evaluation protocol,
reward profile and reward_configuration_version, full reward config, modeled
cost/risk config and units/version, episode and step budgets, action masking,
state encoding, split strategy, UTC timestamps and runtime status/error.

Metrics must distinguish training from held-out evaluation. Store success count
and denominator, modeled path lengths/costs/risks, termination reasons, memory
and runtime measurement protocol, reachable source-target coverage and uncertainty
across seeds. Missing measurement stays absent; a metric denominator of zero is
not a 0% result. A path frequency is not attack success probability.

Before/after records reference an immutable baseline graph digest, cloned graph
digest, simulated change set and unchanged algorithm/config/seed suite. Store
reachability changes per source-target pair and high-value target coverage. A
posture score requires an independently versioned formula and tests before use.

Acceptance gates and collection consistency evidence are separate from metrics.
An experiment record cannot by itself promote an A1/KAP candidate to A2/A3.
