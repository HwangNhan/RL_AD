# Phase 1 acceptance

Phase 2 is not started. This is a freeze of the bounded Phase 1 extraction, not acceptance of the entire proposed architecture.

Evidence directory: `outputs/refactor_phase01/acceptance_20261016T121614Z`. Gate: **PASS**.

## Git

[
  {
    "command": [
      "git",
      "status",
      "--short"
    ],
    "exit_code": null,
    "error": "git executable unavailable; command not started"
  },
  {
    "command": [
      "git",
      "diff",
      "--stat"
    ],
    "exit_code": null,
    "error": "git executable unavailable; command not started"
  },
  {
    "command": [
      "git",
      "diff",
      "--name-status"
    ],
    "exit_code": null,
    "error": "git executable unavailable; command not started"
  }
]

No .git metadata: True. No commit was created.

## Checks

| Command | Exit |
|---|---|
| `C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe -m pytest -q --basetemp=C:\Users\NguyenNhan\Desktop\A1\outputs\t50ecf` | 0 |
| `npm.cmd run typecheck` | 0 |
| `npm.cmd run lint` | 0 |
| `npm.cmd run test` | 0 |
| `npm.cmd run build` | 0 |
| `C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/toy.yaml --scenario-file configs/scenarios/toy.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\acceptance_20261016T121614Z\pipelines\toy` | 0 |
| `C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\acceptance_20261016T121614Z\pipelines\kap` | 0 |
| `C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/a1_enterprise.yaml --scenario-file configs/scenarios/enterprise_session_path.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\acceptance_20261016T121614Z\pipelines\e1` | 0 |
| `python -m pytest -q` (exact request) | 1 |

Full logs: checks.json and pytest_exact.json. The controlled suite uses a short output-scoped basetemp to avoid Windows path length/cache permission issues; exact-command failure, if any, remains recorded and is not called a pass.

## Compatibility and parity

All eight moved symbols are identical objects across old/new imports: True. Each has exactly one top-level implementation in src: True. manifest.py imports hashing from data/integrity.py. Manifest and pipeline retain their other responsibilities; they are not claimed to be pure re-export modules.

Toy/KAP/E1: all command, seed42, 100 episodes, horizon20, same protocol as walkthrough. Compared 24 artifacts against the pre-refactor baseline, excluding only Q-table metadata run_id/timestamp: True. No convergence or RL superiority claim.

352 source/test/script/config/dataset/raw/frontend files checked before/after acceptance; changed: []. Historical outputs were not deleted. Existing tests may regenerate quality report outputs.

## Files for a separate checkpoint

Compared with recorded pre-refactor Python inventory (not a Git diff):

Modified:
- `src/rladpath/data/dataset_loader.py`
- `src/rladpath/data/manifest.py`
- `src/rladpath/data/validator.py`
- `src/rladpath/pipeline.py`
- `tests/test_kap_dataset.py`

Added:
- `src/rladpath/data/dataset_config.py`
- `src/rladpath/data/integrity.py`
- `src/rladpath/data/loader.py`
- `src/rladpath/data/schema.py`
- `src/rladpath/domain/identifiers.py`
- `src/rladpath/domain/objects.py`
- `src/rladpath/domain/__init__.py`
- `tests/test_phase01_layers.py`

Audit tooling/documentation to include:
- `tools/freeze_phase1.py`
- `tools/refactor_phase01.py`
- `tools/report_refactor_phase01.py`
- `docs/refactor/FILE_MAPPING.md`
- `docs/refactor/REFACTOR_PLAN.md`
- `docs/refactor/REFACTOR_WALKTHROUGH.md`
- `docs/refactor/REMOVED_OR_DEPRECATED.md`
- `docs/refactor/SOURCE_AUDIT.md`
- `docs/refactor/SOURCE_TREE_AND_CYCLES.md`
- `docs/refactor/TEST_RESULTS_AFTER.md`
- `docs/refactor/TEST_RESULTS_BEFORE.md`

## Next milestone

Stop architecture work. Prepare reviewed A3 ground truth with real identities and provenance; collect an immutable vulnerable snapshot; confirm at least two multi-step low-privilege-to-Tier-0 paths in BloodHound and NetworkX/BFS before RL. No A3 data or unverified risk values created here. Existing GPO object support does not establish executable GPO abuse support.

## Checkpoint

Private internal checkpoint: `RL-ADPath_Phase1_acceptance_20261016T121614Z.zip`. Allowlisted source, tests, scripts, tools, docs, configs, frontend source/config/public exports, datasets and raw provenance. Includes lab data; not a public demo. Excludes outputs, caches, node_modules, dist and test temp folders. Archive entries are verified byte-for-byte and listed with SHA-256 in checkpoint_inventory.json alongside this acceptance evidence.
