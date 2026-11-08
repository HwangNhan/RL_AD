# RL-ADPath – research prototype

RL-ADPath analyses attack paths and ranks choke points on **simulated** Active Directory graphs.
It is not a production system, and no modeled action executes against AD.

- **Start here:** [`docs/PROJECT_MAP.md`](docs/PROJECT_MAP.md) — where the code, dataset, results and tests live, and how to run everything.
- **Official results:** [`outputs/OFFICIAL_EVIDENCE_INDEX.md`](outputs/OFFICIAL_EVIDENCE_INDEX.md) and [`outputs/README.md`](outputs/README.md).
- **Method:** goal-aware filtered Q-learning (frozen C5) vs static fewest-hop Dijkstra, topology Greedy, and exact DP (exact within the registered experiment slice).
- **Main pages:** `/rl-final-results` (locked 615-run research results) and `/grounded` (one-task demo on an uploaded SharpHound-shaped ZIP).
- **Status:**
  - Bộ nghiên cứu Goal A V4 gồm 615 lượt trên 41 task.
  - Kết quả hiện phục vụ là `goal-a-v4-correction-1`.
  - Phân tích hậu nghiệm sử dụng đơn vị task và hiệu chỉnh Holm; FULL chỉ trình bày thống kê mô tả.
  - The research dataset is ADSynth-derived and synthetic: `REAL_SHARPHOUND_EXTERNAL_NOT_TESTED`.
  - Correction report: [`outputs/review3/rl_goal_a_v4_correction_v1/FINAL_HANDOFF.md`](outputs/review3/rl_goal_a_v4_correction_v1/FINAL_HANDOFF.md). Statistics addendum: [`outputs/review3/rl_goal_a_v4_final_fixes_v1/STATISTICAL_METHOD_ADDENDUM.md`](outputs/review3/rl_goal_a_v4_final_fixes_v1/STATISTICAL_METHOD_ADDENDUM.md).
- **A3:** removed from the workspace (not used by V4; `a3_used: false`). The `"A3"` strings in code are dataset-stage labels, not that folder.

The sections below are **historical** (earlier V1–V3 / A3 / V2.2 stages), kept for reference only.

## Open the application

    python -m pip install -r requirements.txt
    cd frontend
    npm.cmd ci
    cd ..
    python run_app.py --check
    python run_app.py --open

Tested with Python 3.14.8, Node 24.21.0 and npm 11.19.0 on Windows 11. Other versions have not been tried.

The requirements are split into three files:
- `requirements.txt` is the app runtime.
- `requirements-dev.txt` adds the tests.
- `requirements-analysis.txt` adds numpy and scipy. It is needed only to reproduce the correction-1 statistics; write the output to a new folder, never into `corrected_results/`.

`--check` reports Ready only after these pass: Python packages, an isolated import of the API, the read-only V4 results integrity check, the frontend dependencies, and both ports.

Windows notes:
- In a `venv`, `python.exe` is a launcher that starts the real interpreter as a child process.
  - The current gate supports both a base interpreter and a venv: `python scripts/run_rl_goal_a_v4_ops_release_tests.py`. It uses `rladpath.runtime.supervisor`, which tracks the whole process tree.
  - The historical, locked gate `scripts/run_rl_goal_a_v4_release_tests.py` passes only on a base interpreter. In a venv, 6 of its worker-observability tests fail, because the locked V3 worker compares the launcher's PID.
- Keep the repository path short (under about 100 characters) or enable long paths. The demo cache paths are about 155 characters below the repository root.

Statistics wording: [`outputs/review3/rl_goal_a_v4_final_fixes_v1/STATISTICAL_METHOD_ADDENDUM.md`](outputs/review3/rl_goal_a_v4_final_fixes_v1/STATISTICAL_METHOD_ADDENDUM.md) explains what the correction-1 p-values do and do not show.

Use existing installed dependencies when available. UI: http://127.0.0.1:5173/grounded;
local API: port 8000. Ctrl+C stops the processes owned by the launcher.
Demo steps: `outputs/review3/rl_final_integration_v1/release_uat_v1/DEMO_RUNBOOK.md`.

## Legacy A3 and V2.2 workflows (historical)

Everything below documents earlier stages and is kept for reference.

Saved A3 results come from frontend/public/data/dataset_results.json, exported from
pinned fresh runs. The Data sources page also provides the live ZIP upload, task,
graph and analysis workflow described below. ACL is the saved-preview default. Current A3 defaults:
seed 42, 30 episodes, horizon 10. Baseline/restored are graph-only, without invented
training tasks or automatic target substitution.

## Re-run the tasks

    python run_pipeline.py all --dataset-config configs/datasets/a3_acl_abuse.yaml --scenario-file configs/scenarios/a3_acl_addmember.yaml --episodes 30 --max-steps 10 --seed 42
    python run_pipeline.py all --dataset-config configs/datasets/a3_kerberoast.yaml --scenario-file configs/scenarios/a3_kerberoast_tgs.yaml --episodes 30 --max-steps 10 --seed 42
    python scripts/run_research_matrix.py --config configs/research_matrix.yaml

Each run creates a unique directory and starts with an empty Q-table. Repeat with
seeds 43/44. To reload, use collect-paths with the same dataset/scenario/horizon and
--model-file PATH_TO_NEW_Q_TABLE. Incomplete historical A3 models require retraining.

For a fresh verified train/save/load/collect/analysis workflow and UI publication:

    python scripts/verify_registered_runs.py --report-dir outputs/verification_repeat
    python scripts/export_ui_results.py

Choose a NEW report directory. The verification helper updates run pins; an ordinary
all run preserves existing pins until explicitly republished. Current artifacts:
[CURRENT_RUN_INDEX.json](docs/CURRENT_RUN_INDEX.json).

Both current tasks have one-action solutions. A TGS does not imply password
recovery or service-account control. Path/witness coverage is not a global choke
point. Completed search can establish blocked_within_horizon only for the stated
snapshot/entry/target/goal/horizon; exhausted search remains inconclusive. Action
and permission aliases are one independent intervention. SPN removal is simulation
on a graph clone, not an operational AD change or recommendation.

## Tests and history

    python -m pytest -q
    cd frontend
    npm.cmd run typecheck
    npm.cmd run lint
    npm.cmd run test
    npm.cmd run build

The current pytest profile runs A3, importer, algorithms, model/goal, security and
tests with generated temporary inputs. Historical-data/config modules and one historical-path
cases are explicitly delegated, not counted as passed or silently skipped. All
original tests/assertions remain. Pytest/cache files use .runtime/, excluded from
packaging. Synthetic inputs/configs are created by tests in temporary directories only.
See [fixture cleanup evidence](docs/FIXTURE_CLEANUP_20261019.md).

To exercise historical assertions/golden with CURRENT backend and generated temporary fixtures:

    python scripts/run_legacy_regression.py --output-dir C:\Users\NguyenNhan\Desktop\R4 --generated-fixtures

Choose a NEW SHORT path outside this repository (Windows path limits apply).
The helper verifies archive SHA-256, restores isolated historical inputs, overlays
current backend source and records the actual exit code. The old frontend asset
integration assertion also remains, with a separate vitest.legacy.config.ts to
run from a restored historical frontend. Current npm test includes the actual A3
export instead; neither profile treats excluded historical tests as passed.

Archive/restoration information: [WORKSPACE_ARCHIVE_INDEX.json](docs/WORKSPACE_ARCHIVE_INDEX.json).
Cleanup, run/test results and Windows ACL-blocked paths:
[A3 workspace handoff](docs/A3_WORKSPACE_HANDOFF_20261018.md).
Old report links work when extracted with their original relative directory layout.

## New SharpHound ZIPs

Open **Nguồn dữ liệu** (`/data-sources`) and use **Upload ZIP → task → phân tích trực tiếp**:

1. Select one SharpHound ZIP and click **Upload và import** (128 MiB maximum).
2. Review the new dataset ID, SHA-256, validation, provenance and live graph.
3. Search objects by name/ID, select entry and target, goal and goal specification,
   and horizon; click **Tạo task phân tích**. No expected outcome is required.
4. Select the saved task, episodes and seed; click **Chạy Dijkstra / RL và remediation**.
5. Inspect the job run ID, paths/replay, training/evaluation time, coverage and
   before/after remediation, then download the report and fresh Q-table.

The live dataset selector on this page controls the upload workflow. The global
selector and other existing pages retain the explicitly labeled saved A3 previews.
Live uploads/results do not depend on the static export. Registrations and tasks
persist on disk; selecting a previously run task resumes its saved job ID in this
browser. Interrupted running jobs are reported failed after an API restart.
Duplicate ZIP bytes return HTTP 409 with the existing dataset ID; no overwrite.
Only standalone ZIPs are supported; nested collections are rejected. Metadata
identifies arbitrary JSON filenames, explicit schema versions 5/6 are admitted;
absent versions stay unknown and are checked structurally. Collection review and
ground truth remain pending. No AD operations execute.

See [upload handoff/API contract](docs/UPLOAD_WORKFLOW_20261019.md) for exact API,
test evidence, demo IDs and limits. Existing CLI intake remains available:

    python scripts/import_snapshot.py --help

Import into a NEW snapshot directory, verify its receipt/manifest, register a dataset
YAML and, when justified, a scenario YAML. API/exporter discover configs; there is
no four-ID allowlist. UI opt-in requires ui_export and either ui_graph_only or a task
with ui_scenario_id, ui_max_steps, ui_gamma and published run pins. Keep unknown
provenance unknown. Do not merge snapshots or hardcode object IDs into algorithms.
Q-learning, rewards, state/goal semantics and general importer remain unchanged.
