# TEST_REPORT — fixed-H8 demo + MyopicGreedyV1 (2026-11-09)

## Red first
- `tests/test_goal_a_v4_demo_fixed_h8.py` was written before any implementation. The first run failed at collection with `ImportError: cannot import name 'grounded_v4_demo_analysis'` (`red_phase1_collection.log`).
- **Limitation:** the red state was a missing module, so the individual assertions were not each seen failing on their own.
- These tests exercise the old behaviour directly, so it is proven by tests rather than only by the red log:
  - `test_demo_result_horizon_is_8_whatever_d_star` asserts that the adaptive `analyze()` gives H = d* + 1 (3 and 4).
  - The cache test asserts that a stored adaptive H = 4 result under the old key is **not** a hit.

## New tests
**Backend:** `tests/test_goal_a_v4_demo_fixed_h8.py`, 19 tests, all pass. Synthetic fixtures are in `tests/goal_a_v4_demo_fixtures.py` (d* = 2, d* = 3 and a two-route task).

| # | Contract | Test |
|---|---|---|
| 1 | horizon == 8 for d* = 2 and d* = 3 | `test_demo_result_horizon_is_8_whatever_d_star[2,3]` |
| 2 | survey contract H == worker result H; worker uses `analyze_demo`, not `analyze` | `test_survey_contract_horizon_equals_worker_result_horizon`, `test_worker_calls_the_fixed_h8_demo_analysis_not_the_adaptive_one` |
| 3 | all methods: same manifest, facts, profile, H = 8 (5 exact evaluations with one identical signature); every method ≤ DP | `test_all_five_methods_are_evaluated_on_the_same_manifest_facts_and_h8` |
| 4 | one-step expected immediate reward | `test_myopic_value_is_the_one_step_expected_reward_only` |
| 5 | changing only the future keeps the first choice | `test_changing_only_the_future_does_not_change_the_first_choice` |
| 6 | changing immediate probabilities or reward can change it | `test_changing_immediate_probabilities_or_rewards_can_change_the_choice` |
| 7 | deterministic tie-break by edge identity, independent of order | `test_ties_are_broken_by_stable_edge_identity_independent_of_order` |
| 8 | no Q / DP / reachability / topology distance: a stub env raises on any other member, plus an AST check of the class | stub-based tests + `test_myopic_source_reads_no_q_dp_reachability_or_topology_distance` |
| 9 | re-choice after failure; None (evaluator applies STOP) when no real action is left; STOP absent from actions, remediation, witness, plan | `test_after_a_failure_…`, `test_stop_never_appears_as_an_edge_in_the_demo_result` |
| 10 | TopologyGreedy metrics and remediation identical to `analyze_research`'s `greedy`; Q, Dijkstra and DP and the Q SHA identical too | `test_topology_greedy_is_the_unchanged_historical_baseline` |
| 11 | cache key pins the contract; old adaptive result not a hit; entry without the current contract or H = 8 → 409 `cache_corrupt`; current entry → hit, no worker | `test_cache_identity_…`, `test_a_cache_entry_without_the_current_contract_fails_closed[3 cases]`, `test_a_current_contract_cache_entry_is_a_hit_without_a_worker` |
| 12 | history and json/csv/md exports carry horizon = 8, contract, both greedy versions; graph overlays for all five methods | `test_history_and_exports_state_horizon_and_both_greedy_versions` |

**Frontend:** `frontend/src/test/v4-demo-fixed-h8.test.tsx`, 5 tests, all pass.

| # | Contract | What is checked |
|---|---|---|
| 13 | UI never calls Myopic Greedy "Topology Greedy" | Five rows with the exact labels and roles and "Horizon = 8 for every method". No "topology only", no one-step wording, no verdict words. Remediation rows name both greedies. Evidence tab shows the contract. An older result is labelled Topology Greedy, never Myopic, with its H = 4 notice. Graph overlay labels follow the contract. |
| 14 | Research 615 shows its Greedy as "Topology Greedy" | `v4-final-results.test.tsx`: column header "Topology Greedy", and no bare "Greedy" header. Numbers unchanged. |

## Existing tests updated (contract changes only; no test removed, skipped or weakened)
- `tests/test_goal_a_v4_worker.py`: the monkeypatch target was renamed `analyze` → `analyze_demo`, because the worker now calls the demo analysis. Assertions are unchanged.
- `tests/test_goal_a_v4_upload_api.py::test_completed_cache_history_and_exports_survive_process_state_reset` and `tests/test_goal_a_v4_monitor_failure.py::test_success_publishes_complete_cache_only`: their cached result now carries `horizon: 8` and the current contract. A cache entry without it fails closed by design (contract 11). The purpose (cache hit survives restart; atomic publish) is unchanged.
- `frontend/src/test/v4-final-results.test.tsx`: expects "Topology Greedy" instead of "Greedy" (contract 14) and adds the no-bare-"Greedy" assertion.
- `scripts/run_rl_goal_a_v4_ops_release_tests.py`: the current ops gate now also runs `test_goal_a_v4_demo_fixed_h8.py` and `test_goal_a_v4_selector.py`.

## Gates
| Gate | Result | Log |
|---|---|---|
| New backend tests | 19 passed | — |
| V4 ops release gate (37 modules: Results API, Demo API, integrity paths, learning, worker/monitor/spawn, selector, fixed-H8) | **303 passed, 9 skipped, exit 0** | `ops_gate.log` |
| Demo API + Results API + fixed-H8, after the real Demo1 job | 52 passed, 1 skipped | — |
| Vitest, sequential | **487 passed / 0 failed / 0 skipped** (66 files) | `fe_vitest_seq.log` |
| Vitest, default | **487 / 0 / 0** | `fe_vitest_default.log` |
| `tsc -b --noEmit` | pass | `fe_tsc.log` |
| `eslint .` | pass | `fe_lint.log` |
| `npm run build` | pass (chunk-size warning only) | `fe_build.log` |
| Browser UAT, 1440 + 390 px | pass | `uat/uat_demo1_h8.json`, PNGs |

## Skips (not counted as passed)
- **8 symlink tests** (`test_goal_a_v4_integrity_paths.py` × 4, `test_goal_a_v4_learning_paths.py` × 4): `WinError 1314`, no symlink privilege on this machine.
- **1 Demo API test** (`test_goal_a_v4_demo_api.py:124`, "stored cache key belongs to a different source digest"): the fixture takes the first completed job in the store, which is an older job.
  - The same behaviour (cache hit, no worker) is covered by `test_a_current_contract_cache_entry_is_a_hit_without_a_worker` and was observed live on Demo1.

## Environment note
- Direct `pytest` runs need `--basetemp` with a short temp path. The default `.runtime/pytest` returns `WinError 5` (access denied, pre-existing).
- The ops gate script sets its own basetemp.
