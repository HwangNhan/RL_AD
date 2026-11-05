# API contract — grounded-v2 (rl_final_integration_v1)

- **Module:** `src/rladpath/api/grounded_v2_api.py`, registered at the end of `service.py`.
- **V2.2 routes are unchanged.** `/api/analysis`, `/api/analysis/auto`, `/api/review2/*` and the other existing routes keep their old behaviour.

## Contract rules

- Every response with methods has **exactly** `methods.q_learning`, `methods.dijkstra` and `methods.greedy`.
- DP, random, BFS, replanning Dijkstra and weighted Dijkstra are **never** in `methods`.
- `dijkstra` is the traditional static fewest-hop Dijkstra:
  - cost = 1 per edge;
  - does not read ps/pf/pd;
  - static-abort on failure.
- `greedy` is the traditional topology-only Greedy:
  - chooses the legal action whose successor is closest to the goal by hop count;
  - ties are broken by stable edge identity;
  - does not read probabilities, reward, Q or DP.
- **Weighted Dijkstra (−ln ps):** returned only when `researchSupplementary: true`, under `metadata.researchSupplementary`. The default is `false`.
- **Exact DP:** used only as the **evaluator** for choke-point counterfactual removal. It is not a method.

## 1. `GET /api/research/rl-final-results`

Serves the frozen holdout evidence, read-only.

**Before responding, the endpoint verifies SHA-256** of these files against `FINAL_EVIDENCE_MANIFEST.json`:
- `main_benchmark.csv`
- `traditional_baseline_results.csv`
- `traditional_group_summary.csv`
- `plan.yaml` (baseline_alignment_v1)

**Failure responses:**
- `409 evidence_changed` when a SHA does not match.
- `503` when the manifest is missing.

```json
{
  "methods": {"q_learning": {"key": "...", "label": "Q-learning — học từ trải nghiệm", "values": {"expected_return": 50.5648, "...": 0}},
              "dijkstra": {"...": "...", "values": {"stored_path_bytes": 145.0, "...": 0}}, "greedy": {"...": "..."}},
  "comparison": [{"metric": "expected_return", "label": "Expected return", "direction": "higher", "unit": "",
                  "values": {"q_learning": 50.5648, "dijkstra": 37.7915, "greedy": 42.8133},
                  "vs": {"dijkstra": {"outcome": "q_wins", "diffFavourQ": 12.773, "ci95": [3.918, 21.629], "groupsWTL": [10, 0, 0], "tasksWTL": [..]},
                         "greedy":   {"outcome": "not_confirmed", "...": "..."}}}],
  "choke_points": {"scope": "counterfactual_on_graph_clone", "k": 3, "rows": ["choke_delta_V", "choke_delta_P_goal", "choke_coverage", "choke_goal_unreachable"], "note": "..."},
  "metadata": {"freezeDate": "...", "finalMethod": "...", "holdout": {"entries": 41, "manifests": [20261111, 20261112, 20261113], "q_seeds": [101, 102, 103, 104, 105], "groups": 10, "q_runs": 615},
               "winRule": "...", "amendment": {"...": "..."}, "qRetrained": false, "verifiedFiles": {"path": "sha256"},
               "strongComparatorNote": "...", "forbiddenClaims": ["..."], "figures": ["fig_*.png"]}
}
```

- **`outcome` values:** `q_wins`, `q_loses`, `not_confirmed` or `not_applicable`, as defined by the win rule locked before results.
- **Dijkstra warm latency** is the stored-path value (0.035 µs). It is recomputed with the official group aggregation because `main_benchmark.csv` rounds it to 0.

## 2. `GET /api/research/rl-final-results/figures/{name}`

- Accepts only names matching `fig_[a-z_]+\.(png|svg)`, inside the `figures/` folder, and not a symlink.
- Any other name returns 404.

## 3. `GET /api/analysis/grounded-v2/datasets/{datasetId}/endpoints?q=&limit=500`

```json
{"datasetId": "UP_…", "total": 342,
 "nodes": [{"id": "S-1-5-…", "name": "NHAN2.USER@AD.RLADPATH.COM", "type": "User"}],
 "suggestions": [{"sourceId": "…", "sourceName": "…", "targetId": "…", "targetName": "…", "goalMode": "…"}]}
```

## 4. `POST /api/analysis/grounded-v2` → 202

```json
{"datasetId": "UP_…", "entry": "<node id>", "target": "<node id>",
 "goalMode": "OBJECT_CONTROL|PRIVILEGE_REACHED|REPLICATION_REACHED|MEMBERSHIP_REACHED|TGS_ACQUIRED|TICKET_OBTAINED",
 "seed": null, "researchSupplementary": false, "waitSeconds": 0}
```

**Request rules:**
- The body uses `extra='forbid'`, so a field such as `methods` is rejected with 422.
- `seed`: optional, `0 ≤ seed ≤ 2³¹−2`. Seeds 101–105 are rejected with 422 `holdout_seed`.
- If `seed` is omitted, it is derived deterministically: `sha256('grounded-v2-q-seed' | datasetSha256 | configSha256 | entry | target | goalMode)`.
- `entry` and `target` must be in the graph and must differ, otherwise 422 `bad_endpoints`.
- Only one analysis runs at a time; a second request gets 429 `busy`.

**The ZIP is not sent here.** It goes through the existing `POST /api/datasets/upload`, which:
- validates the ZIP (size, path traversal, links, JSON type);
- unzips it and builds the graph;
- returns 201 `{id}`, or 409 `{datasetId}` when the ZIP was already registered (no overwrite).

The response has the same shape as endpoint 5.

## 5. `GET /api/analysis/grounded-v2/{analysisId}`

`analysisId` must be 32 hex characters; anything else returns 404.

```json
{"analysisId": "…", "status": "running|completed|failed|interrupted", "datasetId": "…", "datasetName": "…",
 "entry": "…", "target": "…", "entryName": "…", "targetName": "…", "goalMode": "…", "startedAt": "…",
 "progress": {"phase": "Đang train Q-learning C5 (50.000 episode)", "fraction": 0.2}, "elapsedSeconds": 1.2,
 "error": {"code": "no_path|bad_endpoints|holdout_seed|frozen_config_violated|worker_error|worker_crashed|interrupted", "message": "…"},
 "result": {"contract_version": "grounded-v2-analysis-v1", "methods": {}, "comparison": {}, "choke_points": {}, "metadata": {}}}
```

### Fields of `result`

**`methods.<key>`:**
- `key`, `label`, `description`, `reads`
- `expected_return`, `p_goal`, `p_detected`, `expected_actions` (exact evaluation)
- `cold_latency_s`, `warm_latency_s`, `serving_ram_bytes`, `training_seconds`
- `route {steps[], reaches_goal}`: the path taken when every step succeeds
- Only in `q_learning`: `seed`, `episodes`, and `cache {key, status: miss|hit|corrupt_retrained, corrupt_reason, states, training_seconds}`
- Only in `dijkstra`: `stored_path_bytes`, `execution: static_abort`

**`comparison`:**
- `scope: single_task_descriptive`
- `rows[] {metric, label, direction, values, best[], q_vs{dijkstra|greedy: {favour_q, outcome: q_better|q_worse|tie}}}`
- `strengths[]`, `limitations[]`
- No confidence interval: a single task.

**`choke_points`:**
- `k = 3`, `scope`, `note`, `paddingNote`, `status: complete|inconclusive`, `reason`
- `methods.<key> {top3[] (each with padding: bool), padded, delta_V, delta_P_goal, delta_P_detected, alternative_edge_coverage, goal_unreachable_after}`

**`metadata`:**
- `analysisVersion`, `datasetId`, `datasetSha256`, `datasetName`, `createdAt`, `seed`, `seedSource`
- `task {entry, target, goal_mode, entryName, targetName, dStar, horizon = dStar + 1}`
- `manifest {seed, sha256, edgeCount, distribution}`
- `reward`
- `config {sha256, files, hyperParameters, episodes = 50000}`
- `graph {nodes, edges, actions, sliceActions}`
- `thesisEvidence: false`, `holdoutIncluded: false`
- `researchSupplementary`, `timings`, `wallSeconds`

## 6. `GET /api/analysis/grounded-v2/history?limit=50`

- Returns `{"analyses": [ … ]}`, newest first.
- Each row has the status fields plus `returns{q_learning, dijkstra, greedy}`, `cache` and `chokeStatus`.

## 7. `GET /api/analysis/grounded-v2/{analysisId}/export?format=json|csv|md`

- Returns an `attachment` download of `grounded_v2_<id>.<format>`.
- Returns 409 when the analysis is not finished.
- Any other format returns 422.

## Storage (under `RLADPATH_DATA_ROOT`, default = repo)

- **Analyses:** `outputs/grounded_v2/analyses/<id>/`
  - files: `request.json`, `progress.json`, `result.json` or `error.json`, `worker.log`
- **Q-table cache:** `outputs/grounded_v2/q_cache/<sha256>.json.gz` plus `.meta.json`
  - Stored as JSON only; nothing is unpickled.
  - The key is computed from dataset SHA + config SHA + task + seed + manifest SHA + version.
  - Loading checks:
    - the name pattern;
    - that the file is inside the allow-listed directory;
    - that no symlink or junction is involved;
    - the meta schema;
    - the file size (≤ 256 MiB compressed, ≤ 1 GiB after gunzip);
    - the SHA-256;
    - the payload schema and the state count.
  - If any check fails, the result is `corrupt_retrained`: the error is reported and Q is retrained.
