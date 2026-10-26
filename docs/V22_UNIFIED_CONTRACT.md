# RL_ADPATH_V2_2_UNIFIED

Single public result contract for V2.2 analysis. V2.2 is the Review 2 primary evidence; V2.3 is preserved but not
promoted (see `outputs/v2_3/ARCHIVE_MANIFEST.json`). This contract replaces ad-hoc fields like `reward_profile: "R1"` with
one explicit `analysis_level`, so a caller never has to guess what kind of result it got.

JSON Schema: `schemas/v22_unified_result.schema.json`. Example: `schemas/examples/v22_unified_result.example.json`.

## Top-level shape

```json
{
  "contract_version": "RL_ADPATH_V2_2_UNIFIED",
  "run_id": "...",
  "analysis_level": "adaptive_comparison",
  "ground_truth_status": "complete",
  "comparison_status": "eligible",
  "dataset": {},
  "integrity": {},
  "graph_summary": {},
  "routes": [],
  "adaptive_gate": {},
  "methods": {},
  "choke_points": [],
  "limitations": [],
  "artifact_manifest": {}
}
```

Every response — whatever `analysis_level` — carries `contract_version` and `analysis_level`, so a caller never has to
infer the result's shape from which fields happen to be present.

## The pipeline

```
load dataset
→ validate dataset/entry/target
→ build normalized graph/action catalog
→ enumerate successful minimal paths (exact, src/rladpath/evaluation/choke_point_ground_truth.py)
→ compute counterfactual choke-point ground truth (same module; one dependency removed per candidate on a graph clone)
→ run the adaptive-opportunity gate (src/rladpath/experiment_v2/adaptive_gate.py, structural_v22.py via v22.audit_task22)
→ choose analysis_level from the search/enumeration/gate outcome
→ run method comparison (Q-learning/BFS/Dijkstra); scope claims by the gate outcome
→ emit risk matrix, reward diagnostics and graph-clone remediation impact
→ persist the unified result
```

Nothing here is a new algorithm: path enumeration, counterfactual removal, the adaptive gate, and the Q/BFS/Dijkstra/DP
policies all reuse the existing V2.2 modules (`choke_point_ground_truth`, `adaptive_gate`, `v22`, `pilot_v22`,
`tuning_v22`, `policies`, `choke`, `choke_run`). The unified layer only chooses, labels, and assembles.

## `analysis_level`

| Level | Meaning | Required |
|---|---|---|
| `adaptive_comparison` | A path exists AND the adaptive-opportunity gate passed (the dataset has a state where the optimal action genuinely changes with alert/failure, with enough value gap: `adaptive_gate.MIN_ADAPTIVE_VALUE_GAP`, `MIN_SWITCH_DEPTH`, `MIN_SWITCH_WITNESS_PATH_LENGTH`). | `methods` has `q_learning`, `bfs`, `dijkstra` (all three), a shared evaluator name, replay status, risk/Q config provenance. |
| `path_and_choke_point` | A path exists but the gate did NOT pass (no state where the optimal action changes enough). | `adaptive_gate.pass=false`, `comparison_status="exploratory_not_eligible"`, and exploratory Q-learning/BFS/Dijkstra evidence. It must not be presented as an RL-superiority claim. |
| `unreachable` | Exact path enumeration completed and found no path from entry to target within horizon/goal_mode. | `ground_truth_status="complete"`, `routes=[]`. |
| `inconclusive` | The search hit its time/state/path budget before it could decide reachability, or choke-point enumeration did not complete. | `ground_truth_status` is `"inconclusive"` (never `"complete"`), and the result MUST NOT claim `unreachable` or `no choke point`. |

The gate is read-only with respect to learning: it never looks at a Q-table, a trained policy's outcome, a win/loss
label, or an official/known metric. It only uses graph structure, exact DP (`adaptive_gate.solve_with_action_values`),
exact static-Dijkstra value, and exact occupancy, under the already-frozen V2.2 risk model
(`configs/v2_2_risk_freeze.yaml`, `configs/v2_2_action_risk.yaml`).

## `comparison_status`

One of: `eligible` (gate passed, method comparison ran and is in `methods`), `exploratory_not_eligible` (methods ran
for capstone evidence but the gate failed, so no superiority claim is permitted), `not_eligible` (legacy gate-failed
result with no comparison), `not_run` (comparison intentionally skipped, e.g. `unreachable`/`inconclusive`),
`inconclusive` (comparison was attempted but could not be scored, e.g. a planner budget ran out). No other string value
is valid.

## `methods`

Present when `comparison_status` is `"eligible"` or `"exploratory_not_eligible"`. Each entry under `methods.q_learning` /
`methods.bfs` / `methods.dijkstra` shares:

- the same dataset, graph, action catalog, entry, target, horizon, goal mode;
- the same risk/reward evaluator (`SecurityAwareEnvV22`, frozen `configs/v2_2.yaml`);
- the same replay contract (`nominal_replay` validity).

Roles are never blurred:

- **BFS** minimizes hop count (`policies.static_bfs_path`).
- **Dijkstra** minimizes static additive cost (`policies.static_dijkstra_path`, `dijkstra_weight`).
- **Q-learning** maximizes discounted, state-dependent expected return (Candidate C config,
  `configs/v2_2_q_config_frozen_v1.yaml`).
- **`methods.exact_dp`**, when present, is an **oracle / diagnostic upper bound**, never a baseline Q-learning "must
  beat." `methods.exact_dp.role` is always `"oracle"`.

Because the three live methods optimize different objectives, the result never collapses them into one score without
saying so. In the exploratory case, `win_tie_loss` is descriptive seed evidence only and the UI displays an explicit
warning that it cannot support an RL-superiority claim.

## `choke_points`

Each candidate is the same `candidate_identity` shape ground truth already uses
(`choke_point_ground_truth.candidate_identity`): `kind`, `subtype`, `source`, `target`, `relation`, `capability?`.
Every candidate carries:

```json
{"identity": {...}, "scope": "internal_dependency", "coverage": 1.0,
 "counterfactual": {"status": "complete_unreachable", "paths_after_removal": 0},
 "removal_reachability": "unreachable", "ground_truth_status": "complete",
 "label": "hard_internal_choke_point", "replay_evidence": {"all_paths_replayed": true}}
```

`label` is `"hard_internal_choke_point"` / `"hard_terminal_transition"` **only** when:

1. successful-path enumeration completed (`ground_truth_status == "complete"`);
2. the dependency appears in the exact-enumeration candidate rows;
3. the counterfactual removal ran to completion (`counterfactual.status` is `complete_reachable` or
   `complete_unreachable`, never `inconclusive`);
4. after removal, the entry can no longer reach the target (`complete_unreachable`, coverage was `1.0`);
5. the graph and action catalog used for both the original and the counterfactual run are confirmed unchanged
   (`clone_isolation.source_unchanged`);
6. the original witness paths all replay successfully.

A candidate with high coverage whose removal still leaves the target reachable is **never** called a hard choke point —
at most `"high_impact_dependency"`. A candidate whose counterfactual did not finish is labelled `"inconclusive"`, never
promoted to a choke-point verdict.

## Fail-closed rules carried over from the rest of the codebase

- A search that exhausts its state/time/path budget is reported as `inconclusive` (or the task-level
  `analysis_level: "inconclusive"`), never silently reinterpreted as `unreachable`.
- No request field lets a caller choose reward, risk model, seeds, episodes, or Q hyperparameters: those come only from
  the frozen `configs/v2_2_risk_freeze.yaml` / `configs/v2_2_q_config_frozen_v1.yaml`.
- The server never falls back from V2.2 to R1/R3 and relabels the result as V2.2; a dataset/task outside the known
  controlled set is refused with a clear reason (see `experiment_v2/controlled_v22.py`), the same fail-closed contract
  this unifies around.

## Auto Analysis Workflow (optional sections)

`POST /api/analysis/upload` takes a SharpHound ZIP and nothing else: the backend imports it (reusing
`api/intake.admit`, which never overwrites a byte-identical dataset), builds the graph, **selects the task itself**,
and then runs exactly the pipeline above. The caller cannot choose entry, target, goal mode, horizon, seed, episode
count, reward or risk profile — a query string on that endpoint is refused with 422.

A run of that workflow adds capstone evidence sections. They remain optional for compatibility: a manual `POST /api/analysis`
run omits them, and no existing consumer may require them.

| Section | Meaning |
|---|---|
| `workflow` | `workflow_version`, `mode: "auto"`, source filename/hash, `dataset_reused`, `parent_run_id` (set when the run is a retry), the stage list and elapsed seconds. |
| `task_selection` | The selection receipt (also written to `task_selection.json`). `uses_q_table_or_outcomes` is `false` by construction. Carries the pairs considered, per-reason rejection counts, the search budgets actually used, the deterministic `tie_break_digest`, and `outcome` ∈ `selected` / `unreachable` / `inconclusive` / `no_eligible_target`. |
| `training_summary` | Frozen Q configuration, locked seeds, per-seed exact values, Q/DP, replay validity, first-success/Q-table metrics and compact reward checkpoints. Reward stability is labelled exploratory, never proof of mathematical convergence. |
| `evidence_summary` | Integrity hashes, artifact manifest, ground-truth status, choke-point counts, replay flags and the limitations list. |
| `graph_provenance` | Lossless Neo4j bridge hash and local round-trip. With `RLADPATH_NEO4J_URL` and password configured, the snapshot is merged under an immutable `snapshot_id`, read back and hash-verified; otherwise the status is explicitly `bundle_ready_not_connected`. |
| `risk_matrix` | Compact per-technique/capability matrix from the frozen V2.2 designed assumptions, including success, detection, effort and MITRE labels. |
| `remediation_analysis` | Exact before/after minimal-path counts from counterfactual graph clones and scoped percentage reduction. It never changes live AD. |

### Auto task selection rules (`experiment_v2/auto_task_selection.py`)

The selector is structural and deterministic. It may read graph structure, the locked entry/target semantics, a
lower-bound distance (for *ordering* only), exact enumeration, exact counterfactual ground truth, and an injected
adaptive-gate verdict (itself exact DP/occupancy). It may never read a Q-table, a trained policy, a Q-learning
result, Q/DP, win/tie/loss, a stored ground-truth test label or an official benchmark artifact.

- **Entry** must pass `choke_point_targets.entry_eligibility`: a `User`/`Computer`, enabled, not marked high value,
  not already inside a Tier-0 or high-privilege closure, different from the target, and holding at least one
  outgoing action.
- **Target** must pass `choke_point_targets.target_eligibility`, which works from SID/RID identity and source
  metadata, never from a display name. Commodity principals (`Domain Users`, `Users`, `Guests`, well-known SIDs…)
  are excluded there, so they can never be selected.
- **Goal mode** follows the target's security class: `tier0_group`/`high_privilege_group`/`source_highvalue_object`
  → `OBJECT_CONTROL`; `domain_object` → `REPLICATION_REACHED`; a roastable account with a real `KERBEROAST` action
  → `TGS_ACQUIRED`.
- **Horizon** is a fixed function of that class (8, or 10 for a domain object), clamped to 1–12, and is never tuned
  against a result.
- **Two phases**: a bounded structural shortlist (budgets `max_targets`, `max_entries_per_target`, `max_pairs`),
  then exact verification per candidate under `min(budget, choke_point_ground_truth.DEFAULT_LIMITS)`.
- **Priority**: search complete → reachable → hard choke point with a completed counterfactual → adaptive gate
  passed → route count → target class → `stable_digest` tie-break. An adaptive task is preferred but never at the
  cost of discarding every reachable task: when no candidate passes the gate the best reachable one is still
  selected and the result is `path_and_choke_point`.
- A budget-exhausted search is reported `inconclusive`; only a *completed* search with no path is `unreachable`.

### Run directory

Each auto run owns `outputs/analysis_runs/<run_id>/` holding `manifest.json`, `source_receipt.json`,
`progress.json`, `task_selection.json`, `training_summary.json`, `result.json`, `evidence.json`, `neo4j_bridge/`, `worker.log` and
`error.json` when it fails. The run *references* the canonical dataset (id, ZIP hash, config path) and never copies
the ZIP, the normalized graph or a Q-table into itself. `GET /api/analysis/history` lists these runs from the moment
the directory exists — including `running`, `failed` and `interrupted` ones — and reopening a run only reads
artifacts. `POST /api/analysis/{run_id}/retry` starts a **new** run with `parent_run_id` set; nothing is overwritten.

### Progress stages

`progress.json` carries a machine-readable `stage`, a Vietnamese `label`, a `fraction` derived from the stage really
reached, and a `detail` object (e.g. `{"seed_index": 3, "seed_total": 5, "seed": 23}` while training). Stages:
`receiving_zip`, `validating_zip`, `importing_dataset`, `building_graph`, `verifying_graph_provenance`, `discovering_task`, `enumerating_paths`,
`validating_choke_points`, `checking_adaptive_gate`, `training`, `evaluating_baselines`, `replaying`,
`committing_evidence`, `completed`.

### Route step node ids

Route steps now also carry optional `source_id`/`target_id` (the graph node identifiers behind
`source_name`/`target_name`) so a graph view can map a step onto real nodes. Both are optional; a consumer written
against the earlier contract keeps working.

## Deprecated (kept, not removed, during migration)

`POST /api/v2/analyze`, `GET /api/v2/analyze/{job_id}` (the free-form R1/V3 "train in place" demo) and
`POST /api/v2-2/analyze` with a free `entry`/`target` body (the "applied, no registered ground truth" variant) remain
functional. Their responses are tagged `"analysis_level": "inconclusive"` is not used for them; they instead report
their own `evaluationContract` (`"V2.2_CONTROLLED"` / `"V2.2_APPLIED"` / none) unchanged, with a `"deprecated": true`
marker added where the unified endpoint supersedes them. See `GET /api/analysis/*` for the unified surface.
