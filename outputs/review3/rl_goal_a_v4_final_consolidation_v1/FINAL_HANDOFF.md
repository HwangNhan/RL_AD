# FINAL_HANDOFF — Goal A V4 final consolidation (MemberOf graph) 2026-11-09

**Status: FINAL_CODE_UAT_ACCEPTED**

Presentation/provenance only: the demo graph now shows supporting MemberOf relations for the stored trajectory, while
MemberOf stays a supporting AD relation (never an RL action). No change to the algorithm, the fixed-H8 contract,
MyopicGreedyV1, TopologyGreedy, the two Demo ZIPs, the scientific datasets, or the 615 runs. Nothing committed.

## Answers
**1. Where were the two ZIPs, and their SHAs?**
`C:\Users\NguyenNhan\Downloads\Ban_giao_sua_MemberOf_ML\datasets`.
- Demo1: `Demo1/Demo1_BloodHound.zip`, SHA `ffd4c550433b8bd7a74a5743e697bd068bf0e4c173f2226096f5e78a3643b480`.
- Demo2: `Demo2/Demo2_BloodHound.zip`, SHA `0cd16471577e4219febbd61dd717d97a8fa34048df923a9e06946c124a477232`.
Both match the handoff `manifest.json`. (`DEMO_INPUT_INVENTORY.json`.)

**2. Which is Demo1 / Demo2, on what basis?** By content, not file order: each ZIP's folder name, its `ticket.json`
(`Demo`, `RunId`, `EntrySID`, `GoalSID`) and the README SHA all agree. Demo1 entry `rld1.entry` (RID 1178), Demo2 entry
`rld2.entry` (RID 1184); both target Domain Admins (RID 512).

**3. Has the main app loaded the new code?** Yes. The app was running at preflight (user's `run_app.py`, PID 14420). It was
stopped (verified A1 by parentage) and restarted with `python run_app.py`. `:8000` now serves fixed H=8, MyopicGreedyV1 and
`graphSchemaVersion=grounded-v4-graph-membership-v1` (verified on the live survey contract and a live `graph` call). The app
is left running.

**4. Does the demo still use d*+1?** No. The demo path uses the fixed-H8 analysis; the survey and every demo result are H=8.

**5. Real H of survey and worker?** H=8 for both (survey contract `horizon=8`; Demo1/Demo2 results `horizon=8`).

**6. Is MyopicGreedyV1 still one-step?** Yes — unchanged; its tests pass.

**7. Did TopologyGreedy change?** No — byte-identical (env/experiment files unchanged in `integrity_after.json`).

**8. Why was the old graph broken?** `graph()` built edges only from `result.actions`. MemberOf is not an action, so the
relations `svc → admin group` and `da → Domain Admins` were missing and the route looked cut. The snapshot has the
membership and the model already used it; the defect was purely visualization/provenance.

**9. Which snapshot is membership read from?** The upload snapshot pinned by the analysis' `datasetSha256`; `_read_dataset`
re-verifies its content digest before use. No fallback to another dataset, the newest ZIP, or another analysis.

**10. Any fabricated direct membership?** No. Every edge is a direct `member_of` from the verified snapshot (or a
`state_added` membership created by an `ADD_MEMBER` in the trajectory, tagged with its producer). Nested chains emit each
direct edge; no transitive shortcut. Fail-closed on a missing snapshot.

**11. Did MemberOf become an RL action?** No. `edgeClass=supporting_relation`, `isAction=false`, separate `contextEdges`
list and id namespace (`membership:…`). It is never in `result.actions`, the manifest, the Q-table, d*, the expected action
count, or the choke/remediation candidates (tests + UAT confirm).

**12. Demo1 action / supporting edges?** Shortest path: **3 actions + 2 MemberOf** = 5 edges. Supporting: `rld1.svc →
GG_RLD1_W02_ADM` (permission), `rld1.da → Domain Admins` (goal). Continuous entry→Domain Admins. d* = 3.

**13. Demo2 action / supporting edges?** Shortest path (via `rld2.alt`): **3 actions + 2 MemberOf** = 5 edges. Supporting:
`rld2.alt → GG_RLD2_W02_ADM` (permission), `rld2.da → Domain Admins` (goal). Continuous. d* = 3.

**14. Demo1 — remove session WIN02→rld1.da?** Path is lost: `no_path_within_horizon` at H=8 (independent facts rebuild, not
a frontend hide). `DEMO1_VALIDATION.json` → `E1`.

**15. Demo2 — remove ACL ops→svc?** Path remains via `rld2.alt`, still d* = 3. `DEMO2_VALIDATION.json` → `E2`.

**16. Demo2 — remove session WIN02→rld2.da?** Path is lost: `no_path_within_horizon` at H=8 (from the original graph,
independent of E2). `DEMO2_VALIDATION.json` → `E3`.

**17. Overlay Only / Focus / Fit keep the intermediate group?** Yes. Overlay Only keeps the overlay's action edges, its
supporting MemberOf relations and every endpoint (incl. the intermediate admin group); Focus/Zoom/Fit include the
membership nodes and edges. UAT at 1440 and 390: `overlay_view=path`, counts `3 actions · 2 MemberOf supporting relations`,
0 horizontal overflow.

**18. Cache miss/hit?** Yes. Demo2 first run was an uncached **cache miss**: exactly 1 worker, 17.2 s, peak tree RSS 74.1
MiB, exit 0, H=8 (job `8927dc65…`). The Demo2 re-run and Demo1 were **cache hits**, 0 workers. No H=4 cache reused (the cache
key pins the demo contract). (`CACHE_UAT.json`.)

**19. Internal fixture skip removed?** Yes — `test_cache_hit_does_not_spawn_trainer` is now deterministic; demo-api has 0 skips.

**20. Remaining environmental skips?** 8 (the symlink tests, `WinError 1314`). Not faked; the OS refuses the symlink.

**21. Browser UAT at 1440/390?** Pass. Schema `grounded-v4-graph-membership-v1`, provenance complete, 3 actions + 2 MemberOf,
continuous route, intermediate group kept, MemberOf legend present, 5 methods with Horizon = 8, 0 JS errors, 0 overflow,
one POST per training action, history reopens both, md/csv/json exports carry horizon 8 + the contract, both demo results
`partOfRegistered615=false`. (`BROWSER_UAT.json`, `screenshots/`.)

**22. ZIP SHAs unchanged?** Yes — identical before and after (answer 1).

**23. Scientific files or 615 changed?** No. 6,487 files: 0 changed, 0 added, 0 removed. By group: ADSynth V2, FULL_PLAN_V4,
SOURCE_LOCK_V4, RESULTS_MANIFEST, 1,230 rows/markers, corrected_results, learning-repro, reward and pf/pd sensitivity, env
source, configs all byte-identical. `model_source_digest` 158786…f719; `verify_release` OK, 615 runs.

**24. Any blocker before source audit / commit?** No functional blocker. Notes: (a) nothing is committed — this turn and the
prior fixed-H8 turn are both uncommitted; (b) the restarted `run_app.py` is left running per preflight; its `--reload` has
hung once historically, so if backend edits stop taking effect, restart it; (c) Demo2's measured metrics are reported as-is
(Q does not beat the baselines on Demo2) — no gate forces Q to win.

## Demo metrics (read from the real results; H=8, d*=3)
| Method | Demo1 return | Demo2 return |
|---|---|---|
| Q-learning | 56.4938 | 13.8781 |
| Dijkstra | 50.3272 | 24.3299 |
| Myopic Greedy | 56.4031 | 10.4185 |
| Topology Greedy (historical lookahead) | 56.4938 | 27.3943 |
| DP | 56.4938 | 27.3943 |
Demo1 matches the reference table exactly (regression check). Every method ≤ DP on both.

## Deliverables (this folder only)
`PRE_FLIGHT.md`, `DEMO_INPUT_INVENTORY.json`, `CHANGE_REPORT.md`, `API_GRAPH_CONTRACT.json`, `TEST_REPORT.md`,
`DEMO1_VALIDATION.json`, `DEMO2_VALIDATION.json`, `CACHE_UAT.json`, `BROWSER_UAT.json`, `integrity_before.json`,
`integrity_after.json`, `FINAL_HANDOFF.md`, `uat/uat_membership.json`, and `screenshots/` (demo1/demo2 at 1440 & 390,
comparison_h8_1440). Gate logs (`ops_gate.log`, `fe_*.log`) are kept alongside.

## Store & cleanup
- Demo store gained 3 jobs (Demo1 hit, Demo2 miss, Demo2 hit) and Demo2's dataset + cache; nothing was deleted.
- Stopped/removed: the UAT's headless Edge and this turn's temp folders (pytest basetemps, one ops-gate temp). No orphan
  worker, no leftover lock, port 9224 free.
- Left running: the restarted main app on `:8000`/`:5173` (running at preflight). Pre-existing `node_modules`, `dist`,
  `*.tsbuildinfo` and the 18 `__pycache__` folders were left untouched.
