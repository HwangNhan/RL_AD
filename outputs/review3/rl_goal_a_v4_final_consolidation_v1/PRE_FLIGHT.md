# PRE_FLIGHT — Goal A V4 final consolidation (MemberOf graph) 2026-11-09

## Workspace & baseline
- `C:\Users\NguyenNhan\Desktop\A1`, branch `tago` = `origin/tago` = `a04b4cc` (last commit). The working tree already carried the uncommitted **fixed-H8 + MyopicGreedyV1** turn (see `git_status_before.txt`); this turn builds on it.
- `integrity_before.json`: 6,487 scientific files. `model_source_digest` = `158786…f719`. `verify_release()` OK, 615 runs.
- Regenerable files present at preflight (left as-is on cleanup): `frontend/node_modules`, `frontend/dist`, `frontend/tsconfig.app.tsbuildinfo`, `frontend/tsconfig.node.tsbuildinfo`, 18 `__pycache__` folders. `.pytest_cache` absent.

## App at preflight (running)
| Port | PID | Process | Started |
|---|---|---|---|
| — | 14420 | `python run_app.py` (A1) | 09:53:12 |
| 8000 | 59820 | child uvicorn `--reload` | 09:53:12 |
| 5173 | 67180 | child vite | 09:53:12 |

The app was running at preflight, so per the task it is left running after UAT. No demo worker was running. Demo store: 34 jobs, 15 cache entries.

## Demo inputs (see DEMO_INPUT_INVENTORY.json)
- Folder `C:\Users\NguyenNhan\Downloads\Ban_giao_sua_MemberOf_ML\datasets`.
- **Demo1** = `Demo1/Demo1_BloodHound.zip`, SHA `ffd4c550…3643b480`; entry `rld1.entry` (RID 1178), goal account `rld1.da` (1181).
- **Demo2** = `Demo2/Demo2_BloodHound.zip`, SHA `0cd16471…a477232`; entry `rld2.entry` (RID 1184), goal account `rld2.da` (1188), `rld2.ops` (1185), `rld2.svc` (1186).
- Mapping basis: each ZIP sits in a folder named Demo1/Demo2, with `ticket.json`/`collection.json` naming the Demo, RunId, EntrySID, GoalSID and the expected witness; `README.md` and `manifest.json` list the SHAs. The folder-name, ticket `Demo` field and SHA all agree, so the mapping is by content, not file order.
- The handoff `manifest.json` SHAs match the files on disk (verified). The two ZIPs are read-only inputs; never modified.

## Verified before changing code (by test and by direct replay)
- Demo worker uses fixed H=8 (survey contract and the fixed-H8 tests). The adaptive `analyze()` with H=d*+1 is no longer on the demo path.
- MyopicGreedyV1 is one-step (its tests pass unchanged).
- TopologyGreedy implementation byte-identical (env/experiment files unchanged in `integrity_before.json`).
- A stored H=4 (old adaptive) cache is not served for an H=8 request (contract-pinned cache key).
- 615 integrity OK.

## Root cause of the broken graph (confirmed)
`GET /api/analysis/grounded-v4/{id}/graph` built edges only from `result.actions`. MemberOf is not an action, so the membership relations that connect `svc -> admin group` and `da -> Domain Admins` were absent and the drawn route looked broken. The snapshot has the membership (`facts.member_of`, from `Groups.Members` + `PrimaryGroupSID`), and the model already used it for effective rights and goal membership — the defect is purely in the graph/visualization provenance.
