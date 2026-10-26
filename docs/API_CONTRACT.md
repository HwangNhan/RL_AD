# Analysis API contract — design only, v2

No FastAPI server is implemented in this stabilization. The React provider reads
the version 2 export. Missing API capabilities remain unavailable; no placeholder
endpoint returns fabricated results.

## Shared vocabulary

Use ObjectIdentifier/SID as internal node IDs, stable action IDs, explicit
`OBJECT_CONTROL` / `PRIVILEGE_REACHED`, `directly_controlled_nodes`, and effective
membership closure. Membership is not an attack action. Dataset source type,
maturity stage, collection quality and run status are separate fields.

Use schema version 2 for current artifacts. Future incompatible contracts require
a version increment and an adapter; do not silently coerce missing metrics to 0.
Display `N/A` for unavailable metrics. `null` can mean not applicable; explain it
per field. Detection risk, if introduced, is **modeled**, not IDS/EDR telemetry.

## Future endpoints

| Endpoint | Request / response | Prerequisite |
|---|---|---|
| GET /api/health | version, capabilities, API availability | Real API service |
| GET /api/datasets | IDs, source_type, maturity, quality, graph/path availability | Registry adapter |
| GET /api/datasets/{id} | provenance, collector, time, methods, completeness, availability, validation, allowed/disallowed claims | Authorized dataset |
| GET /api/datasets/{id}/graph | graph version, stable edge IDs, nodes, relations, high_value/reason, pagination/filter scope | Bounded graph serialization |
| GET /api/datasets/{id}/sources | Candidate node IDs from validated scenarios, with virtual source support | Scenario registry |
| GET /api/datasets/{id}/targets | Candidate IDs, goal modes, high-value reasons | Target config |
| POST /api/path-analysis | Exact query below; returns run/job ID | Validated execution worker |
| POST /api/training | dataset, scenario, goal, seed, reward config/version, parameters, budget | Resource-limited worker |
| GET /api/runs/{run_id} | queued/running/completed/failed, structured error, immutable input references | Durable run store |
| GET /api/runs/{run_id}/metrics | training versus evaluation metrics, provenance, units | Persisted artifacts |
| POST /api/choke-points/analyze | Path-set/version, affected pairs and metrics | Meaningful multi-path corpus |
| POST /api/remediation/simulate | Baseline graph version, clone change set, algorithms | Graph clone engine |
| GET /api/experiments | Experiment IDs, statuses and input versions | Experiment store |
| GET /api/experiments/{id} | Reproducibility manifest, seeds, before/after metrics | Experiment artifacts |

Example future path-analysis request:

```json
{
  "schema_version": 2,
  "dataset_id": "TOYGRAPH",
  "source_id": "fixture-user",
  "target_id": "fixture-domain",
  "goal_mode": "OBJECT_CONTROL",
  "algorithm": "qlearning",
  "scenario_id": "Toy_Positive",
  "seed": 42,
  "reward_profile": "R1",
  "reward_configuration_version": "R1-v1"
}
```

The example IDs are illustrative schema values, not results. Validate actual IDs
against the selected dataset. A precomputed query must match dataset, source,
target and algorithm exactly. No matching result returns an empty result with
`dynamic_execution_available: false`; it must not substitute another path.

## Errors, lifecycle and access

Future service errors use `{schema_version, code, message, details, run_id}`.
Unknown dataset/node/run: 404; invalid scenario/model/config: 422; conflicting
immutable version: 409; accepted long-running job: 202. Unsupported/unimplemented
capabilities must be explicit; they must never report success with placeholder
metrics. Workers persist failed status on exceptions and retain per-run history.

Lab datasets require authenticated, authorized internal access. Public demos use
the synthetic package only. Do not expose arbitrary filesystem paths or accept
unbounded training/graph requests. Import files read-only. Remediation applies to
a graph clone, never AD or the baseline graph. Deployment/authentication and
worker/storage implementation are future work, not delivered API capabilities.

## Provider migration

Keep the same typed DataProvider interface in React. Replace ArtifactDataProvider
with an API provider after endpoint tests pass. Preserve ID-based highlights,
explicit loading/error/partial/empty states, exact query matching and the user's
dataset/path selection. Restore persisted selections only when their IDs still
exist; invalidate them when export versions or datasets change.
