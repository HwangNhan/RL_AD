# FINAL_HANDOFF — Demo Goal A V4: fixed H=8 + MyopicGreedyV1 (2026-11-09)

**Status: FIXED_H8_MYOPIC_GREEDY_ACCEPTED**

Demo contract `goal-a-v4-demo-fixed-h8-myopic-v1`: fixed H = 8, FULL_PROFILE, C5 frozen, 50,000 episodes, `greedy` = MyopicGreedyV1 (`myopic-greedy-v1`), `topology_greedy` = historical TopologyGreedy (`topology-greedy-lookahead-v1`). Nothing committed.

## Files changed
| File | Change |
|---|---|
| `src/rladpath/api/grounded_v4_demo_analysis.py` (new) | `MyopicGreedyV1`; `analyze_demo` = `analyze_research(FULL_PROFILE, H=8)` unchanged, plus MyopicGreedyV1 metrics and remediation on the same task build; `TopologyGreedyLookahead` = alias of `env.goal_a_v3.baselines.Greedy`. |
| `src/rladpath/api/grounded_v4_worker.py` | Calls `analyze_demo` instead of the adaptive `analyze(cap=8)`. |
| `src/rladpath/api/grounded_v4_api.py` | Cache key pins the demo contract; `_cached` fails closed on a missing or other contract or H ≠ 8; new module joins `_source_digest`.<br>Survey contract, request, history task, graph, md/csv/json exports carry horizon, contract and both greedy versions; method labels by contract. |
| `src/rladpath/api/grounded_v4_jobs.py` | `cache_key(contract=…)` → v2 key. Without it the v1 key is byte-identical. |
| `frontend/src/services/v4-demo-methods.ts` (new) | Labels and roles by contract. |
| `frontend/src/components/grounded-v4/V4ResultTabs.tsx`, `services/grounded-v4-demo.ts`, `pages/V4ReportsPage.tsx`, `pages/GroundedV4Page.tsx` | Five methods, "Horizon = 8", contract in Evidence and Deep Analysis Contract, legacy notice. |
| `frontend/src/services/rl-final-v4.ts`, `components/research-v4-sections.tsx`, `components/research-v4-descriptive.tsx`, `pages/PresentationV4Page.tsx` | Research label "Greedy" → "Topology Greedy" (labels only, no number changed). |
| Tests and ops gate script | See `TEST_REPORT.md`. |

No file under `env/goal_a_v4`, `env/goal_a_v3`, `experiment_v2`, `training` or `configs` was edited, so no source-lock amendment was needed.

## Answers
**1. Old worker horizon.**
- H = d* + 1: `analyze()` → `mdp.build_task()` sets `horizon = len(witness) + 1`.
- Stored Demo1 job `6cf6fc9e…`: d* = 3, H = 4; all four methods returned 50.327.

**2. New worker horizon.**
- H = 8 fixed, from `build_research_task` (FULL_PROFILE).
- Live Demo1 result: `horizon = 8`, `d_star = 3`.

**3. Any d*+1 path left in the demo?**
- No. The demo package (`grounded_v4_api`, `grounded_v4_worker`, `grounded_v4_demo_analysis`) no longer imports `analyze` or `build_task` (grep).
- `analyze()` still exists, unchanged, in the locked research package for its own tests.
- The `start_job` pre-check uses `build_goal_slice(..., 8)` + `shortest_witness(..., 8)` only to refuse pairs without a path.

**4. MyopicGreedyV1 definition.**
- At each state, over `real_legal_actions(state)` (STOP excluded), it picks the action with the largest
  `immediate_value(a) = Σ_outcome P(outcome | state, a) × reward(outcome)`.
- `P` and `reward` come from the environment's own `outcome_distribution` and `outcome`, i.e. the C5 reward of that single transition; no formula is re-implemented.
- No future value is added.
- Ties go to the smallest stable edge identity (`v3_edge_key`).
- After a failure, the failed action is no longer a real legal action, so the same rule re-chooses among the rest.
- With no real action left it returns None, and the exact evaluator applies STOP. STOP is never named by the policy and never appears in the graph, manifest, choke points or exports.

**5. Does it read future topology, Q, DP or reachability?**
- No. A stub environment that raises on any member other than `real_legal_actions`, `outcome_distribution`, `outcome` and `actions_dict` passes all policy tests.
- An AST check confirms the class uses no `base_env`, `successor`, shortest path, reachability, `solve`/`evaluate`, Q table or `decision_key`.
- Changing only the future does not change its first choice (test 5).

**6. Is the old TopologyGreedy intact?**
- Yes. The code is unchanged (env and experiment files byte-identical, `integrity_after.json`).
- Its demo numbers equal `analyze_research`'s `greedy` exactly (test 10).
- It is the Greedy of the 615 research runs; the research UI now labels it "Topology Greedy".

**7. Demo1 numbers** (RLD1.ENTRY → DOMAIN ADMINS, d* = 3, H = 8, from `DEMO1_RESULT.json`):

| Method | Return | P(goal) | P(detected) | Expected actions |
|---|---|---|---|---|
| Q-learning | 56.493795 | 0.715960 | 0.242970 | 2.953715 |
| Dijkstra | 50.327237 | 0.616949 | 0.179521 | 2.391559 |
| Myopic Greedy | 56.403083 | 0.715960 | 0.244550 | 2.965385 |
| Topology Greedy (historical lookahead) | 56.493795 | 0.715960 | 0.242970 | 2.953715 |
| DP | 56.493795 | 0.715960 | 0.242970 | 2.953715 |

- Q SHA-256 `5f8ab2de1c9ce99f72ca11fe004eb7822b2640b9eed8e172ecf1241b17b4a00b`; manifest SHA `23a52268…`; witness replay passed.
- Worker 52.0 s (click to completed in the browser: 53.9 s); peak process-tree RSS 78,368,768 B (74.7 MiB); exit 0, `completed`.
- Production guards unchanged (3 GiB, 1,800 s).

**8. Does Q exceed DP?**
- No. Q = DP (DP − Q = 0.0).
- Myopic ≤ DP and Topology Greedy ≤ DP are also checked in code, and every method passes.

**9. Cache miss / hit.**
- **Miss:** job `3a91fc34…`, exactly one worker.
- **Hit:** the same request at 390 px gave job `ce8b635c…`, `cache hit`, 0 workers, only `progress/request/result/result.sha256` (no `worker.json`), identical result.
- **After both:** 0 worker processes alive.
- The old H = 4 job of the same task was not reused (new v2 key, fail-closed check).

**10. Browser UAT.**
- **Pass**, on a temporary backend :8011 + Vite :5174, both stopped afterwards.
- **Selection:**
  - Demo1 opened from the store.
  - Automatic shows 2 cards (RLD1.ENTRY d* = 3, DUNG.USER d* = 2).
  - Manual search finds RLD1.ENTRY with "Train and Compare".
  - Deep Analysis Contract reads "Horizon = 8 for every method · goal-a-v4-demo-fixed-h8-myopic-v1 · …".
- **Results:** H = 8; five rows with the required labels and roles; history lists both jobs and reopens the result at 1440 and 390 px.
- **Exports:** json/csv/md return 200 and contain the contract, both versions and horizon 8.
- **Checks:** 0 horizontal overflow at 1440 and 390 px (comparison, remediation, history, reopened result); 0 JS errors; 0 verdict words; one POST per run only. The result says it is not part of the 615.

**11. Scientific files changed?**
- None. 6,487 files: 0 changed, 0 added, 0 removed (`integrity_before.json` vs `integrity_after.json`).
- Identical by group: dataset V2, FULL_PLAN_V4, SOURCE_LOCK_V4, RESULTS_MANIFEST, 1,230 rows and markers, corrected results, learning-repro, reward and pf/pd sensitivity, env source, configs.
- `model_source_digest` 158786…f719; `verify_release` OK with 615 runs.

**12. Was the 615 retrained or edited?** No.

**13. Remaining errors, skips, blockers.**
- No failing test.
- 9 skips: 8 symlink tests (`WinError 1314`) and 1 Demo API test whose fixture picks an older job (behaviour covered elsewhere; see `TEST_REPORT.md`).
- Red-first was a collection failure, not per-assertion (see `TEST_REPORT.md`).
- The user's own app (:8000 with `--reload`) was not restarted by this turn. Restart `run_app.py` to be sure it serves this code, since its reload has hung before.
- Older stored demo results stay readable and are labelled "Topology Greedy (historical lookahead)" with an "H = d*+1" notice.

**14. Usable for the demo?**
- Yes, for uploaded demo tasks under this contract.
- Demo numbers remain demo results, not research results.

## Store and cleanup
- **Demo store:** this turn added 2 job folders (`3a91fc34…` miss, `ce8b635c…` hit) and 1 cache entry. Nothing in the store was deleted.
- **Stopped or removed:** temporary processes (:8011, :5174, Edge :9224) and this turn's temp folders (pytest basetemps, two `a1g_*` ops-gate folders).
- **Pre-existing, left untouched:** `node_modules`, `dist`, `*.tsbuildinfo` and the 18 `__pycache__` folders (no new ones).
