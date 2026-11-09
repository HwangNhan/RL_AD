# CHANGE_REPORT — Goal A V4 final consolidation (MemberOf graph) 2026-11-09

Presentation/provenance only. No change to Goal A state/transition/reward, the action model, the trainer, the fixed-H8
contract, MyopicGreedyV1, TopologyGreedy, Q/Dijkstra/DP, or any scientific dataset/result. The two Demo ZIPs are read-only.

## This turn's changes (MemberOf graph)
| File | Change |
|---|---|
| `src/rladpath/api/grounded_v4_graph_membership.py` (new) | `membership_provenance(...)`: supporting MemberOf edges for a stored trajectory. Imports only `collections` and `env.goal_a_v4.model` (V4Base, for the topology-only replay). Reads no reward/Q/DP/training. |
| `src/rladpath/api/grounded_v4_api.py` | `graph()` now adds `graphSchemaVersion`, `contextEdges`, `overlayContext`, `provenanceStatus`, `membershipComplete`, and merges membership endpoint nodes into `nodes`. New `_membership_block(task,result)` reads the snapshot pinned by the dataset SHA (re-verified by `_read_dataset`) and fails closed. `edges`, `overlays`, action ids unchanged. The membership module is deliberately NOT added to `_source_digest` (presentation only), so stored training results stay cache-valid. |
| `frontend/src/services/grounded-v4-demo.ts` | `ContextEdge`/`OverlayContext` types; `DemoGraph` gains `contextEdges`/`overlayContext`/`provenanceStatus`/`membershipComplete`; `Overlay` gains `contextIds`; `overlaysFor` associates each path overlay with its supporting + goal membership ids; `MEMBEROF_COLOR`/`MEMBEROF_LEGEND`. |
| `frontend/src/components/grounded-v4/V4DemoGraph.tsx` | Renders MemberOf as dashed, neutral, member→group, labelled, not numbered. Overlay Only keeps the supporting edges and their endpoint nodes (intermediate groups). Focus/Zoom/Fit include membership nodes+edges. Legend entry `MemberOf — Supporting AD relation — not an RL action`. Separate count line `N actions · M MemberOf supporting relations`. |
| `tests/goal_a_v4_membership_fixtures.py` (new), `tests/test_goal_a_v4_graph_membership.py` (new) | 9 provenance unit tests. |
| `tests/test_goal_a_v4_demo_api.py` | +1 API graph-membership test; the `test_cache_hit_does_not_spawn_trainer` fixture rewritten to be deterministic (no more internal skip). |
| `frontend/src/test/v4-demo-graph.test.tsx` | +2 membership tests; existing tests assert `contextIds` is empty when the payload has none. |
| `scripts/run_rl_goal_a_v4_ops_release_tests.py` | Current gate also runs `test_goal_a_v4_graph_membership.py`. |

## Carried over from the fixed-H8 / MyopicGreedyV1 turn (uncommitted; not re-touched here except the graph/label edits above)
`grounded_v4_demo_analysis.py`, `grounded_v4_worker.py`, `grounded_v4_jobs.py`, the H=8/Myopic parts of `grounded_v4_api.py`,
`v4-demo-methods.ts`, `v4-demo-fixed-h8.test.tsx`, `goal_a_v4_demo_fixtures.py`, `test_goal_a_v4_demo_fixed_h8.py`,
label-only edits in `research-v4-*.tsx`, `rl-final-v4.ts`, `PresentationV4Page.tsx`, `V4ResultTabs.tsx`, `V4ReportsPage.tsx`,
`GroundedV4Page.tsx`, and the fixed-H8 test-data updates in `test_goal_a_v4_worker.py`, `test_goal_a_v4_upload_api.py`,
`test_goal_a_v4_monitor_failure.py`. Both turns remain uncommitted (no commit this session).

## Not modified
`env/goal_a_v4/*`, `env/goal_a_v3/*`, `experiment_v2/*`, `training/*`, `graph/capability_graph.py`, `configs/*`, the ADSynth
dataset, FULL_PLAN_V4, SOURCE_LOCK_V4, RESULTS_MANIFEST, the 615 rows/markers, corrected_results, learning-repro, the
reward and pf/pd sensitivity evidence, and the two Demo ZIPs.
