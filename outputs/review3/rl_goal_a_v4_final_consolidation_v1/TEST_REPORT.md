# TEST_REPORT — Goal A V4 final consolidation (MemberOf graph) 2026-11-09

## Red first (Phase 1)
`tests/test_goal_a_v4_graph_membership.py` was written before the production code. The module `grounded_v4_graph_membership`
did not exist, so the first run failed at import (collection error) — the red state. The old `graph()` endpoint emitted only
`result.actions`, so the API-level test `test_graph_emits_supporting_memberof_from_the_pinned_snapshot` asserts fields
(`graphSchemaVersion`, `contextEdges`, `overlayContext`) that the old payload did not have.

## New backend tests — `tests/test_goal_a_v4_graph_membership.py` (9) + 1 in `test_goal_a_v4_demo_api.py`
| Contract | Test |
|---|---|
| Demo1-shape → 2 supporting MemberOf edges (svc→group permission, da→DA goal); member→group; stable id; datasetSHA + edgeKey | `test_demo1_shape_emits_two_supporting_memberof_edges` |
| Nested membership → each direct edge, no transitive shortcut | `test_nested_membership_emits_each_direct_edge_without_a_transitive_shortcut` |
| Shortest-then-SID tie-break, deterministic | `test_shortest_then_sid_tie_break_is_deterministic`, `test_chain_search_picks_fewest_edges_then_lexicographic` |
| Membership created by ADD_MEMBER tagged `state_added` + producer, not shown before its producer | `test_membership_created_by_add_member_is_tagged_and_not_shown_before_its_producer` |
| No trajectory / missing snapshot → fail closed, no fabricated goal edge | `test_no_trajectory_yields_no_edges_and_is_not_marked_complete`, `test_missing_snapshot_fails_closed` |
| MemberOf never among actions / choke / d* | `test_memberof_never_appears_among_actions_choke_or_d_star` |
| Module reads no Q/DP/reward/training (import + AST identifier check) | `test_module_reads_no_q_dp_reward_or_training` |
| API graph payload: schema + contextEdges + overlayContext + membership nodes; MemberOf not in action edges or choke | `test_graph_emits_supporting_memberof_from_the_pinned_snapshot` (demo_api) |

## New frontend tests — `frontend/src/test/v4-demo-graph.test.tsx` (+2)
- `overlaysFor` associates each path overlay with its supporting + goal membership ids; choke overlays get none; a payload without context edges yields empty `contextIds`.
- The graph renders the MemberOf legend (`Supporting AD relation — not an RL action`) and a separate count line `3 actions · 2 MemberOf supporting relations` that states MemberOf does not change d*.

## Fixture skip removed (Phase 5)
`tests/test_goal_a_v4_demo_api.py::test_cache_hit_does_not_spawn_trainer` was rewritten to build its own deterministic
current-contract cache entry (monkeypatched store + synthetic facts). It no longer depends on a real stored job and no
longer skips on a source-digest mismatch. The demo-api module now has 0 skips.

## Gates
| Gate | Result | Log |
|---|---|---|
| New graph-membership tests | 9 passed | — |
| V4 ops release gate (38 modules; Results/Demo/integrity/launcher/selector/fixed-H8/graph-membership) | **314 passed, 8 skipped, exit 0** | `ops_gate.log` |
| Demo/Results/fixed-H8/graph-membership, after the real Demo UAT | 63 passed, 0 skipped | — |
| Vitest, sequential | **489 passed / 0 failed / 0 skipped** (66 files) | `fe_vitest_seq.log` |
| Vitest, default | **489 / 0 / 0** | `fe_vitest_default.log` |
| `tsc -b --noEmit` · `eslint .` · `npm run build` | pass · pass · pass (chunk-size warning only) | `fe_tsc.log`, `fe_lint.log`, `fe_build.log` |
| Counterfactuals Demo1/Demo2 (independent facts rebuild) | pass | `DEMO1_VALIDATION.json`, `DEMO2_VALIDATION.json` |
| Browser UAT, 1440 + 390 px | pass | `uat/uat_membership.json`, `BROWSER_UAT.json`, `screenshots/` |

## Skips (not counted as passed)
- **8 symlink tests** (`test_goal_a_v4_integrity_paths.py` ×4, `test_goal_a_v4_learning_paths.py` ×4): `WinError 1314`, no symlink-create privilege on this machine. Environmental only; the OS refuses the real symlink, so the test cannot run. Not faked, security not disabled.
- No internal/old-job skip remains.

## Environment note
Direct `pytest` runs need `--basetemp` with a short path; the default `.runtime/pytest` returns `WinError 5` (pre-existing). The ops gate script sets its own basetemp.
