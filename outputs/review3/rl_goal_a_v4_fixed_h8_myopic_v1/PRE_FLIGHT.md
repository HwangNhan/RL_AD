# PRE_FLIGHT — fixed-H8 demo + MyopicGreedyV1 (2026-11-09)

## Workspace
- `C:\Users\NguyenNhan\Desktop\A1`, branch `tago` = `origin/tago` = `a04b4cc`. Working tree clean before this turn (read-only `git status`).
- Integrity snapshot: `integrity_before.json`, 6,487 scientific files (ADSynth V2 dataset + manifest, completion/correction/learning-repro/reward-sensitivity/pf-pd evidence trees, `src/rladpath/env`, `src/rladpath/training`, `configs`).
- `model_source_digest` = `158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719`; `verify_release()` OK, 615 runs.

## Processes, ports, locks before this turn
| Port | PID | Process |
|---|---|---|
| 8000 | 59820 | user's uvicorn `--reload` (parent `run_app.py`, PID 14420, started 09:53:12) |
| 5173 | 67180 | user's Vite (same `run_app.py`) |

- No demo worker was running. The demo store held 32 job folders and 14 cache entries.
- Regenerable files that **already existed**: `frontend/node_modules`, `frontend/dist`, `frontend/tsconfig.app.tsbuildinfo`, `frontend/tsconfig.node.tsbuildinfo`, 18 `__pycache__` folders under `src`/`tests`/`scripts`.
- `.pytest_cache` was absent.

## Demo1
- `C:\Users\NguyenNhan\Downloads\Demo1_BloodHound.zip`, SHA-256 `ffd4c550433b8bd7a74a5743e697bd068bf0e4c173f2226096f5e78a3643b480`.
- The same dataset is already in the demo store (`datasets/ffd4c550….json`). The ZIP was not modified.

## Verified defects
1. **Adaptive horizon.**
   - `grounded_v4_worker.execute` called `env.goal_a_v4.analysis.analyze()`, which calls `mdp.build_task()`. That sets `horizon = len(witness) + 1`.
   - Evidence: stored job `6cf6fc9e…` (RLD1.ENTRY → DOMAIN ADMINS): d* = 3, **H = 4**, and Q, Dijkstra, Greedy and DP all have return 50.327.
   - Stored job `05eb21f2…` (DUNG.USER): d* = 2, **H = 3**.
   - The survey and the UI announced H = 8.
2. **"Greedy" is not one-step.**
   - `env/goal_a_v3/baselines.Greedy` (subclass of `experiment_v2.traditional_baselines_v1.TopologyGreedy`) recursively checks bounded reachability (`reachable(successor, level)` for growing levels). That is a multi-step topology lookahead.

## Reusable code (locked, called unchanged)
- `env.goal_a_v4.mdp.build_research_task`: fixed H = 8, FULL_PROFILE.
- `env.goal_a_v4.analysis.analyze_research`: Q, Dijkstra, TopologyGreedy and DP on one environment.
- Environment API used by the new Greedy: `real_legal_actions`, `outcome_distribution`, `outcome` (reward from `GroundedEnv.outcome`, i.e. the environment's own C5 reward).
