# Phase 0–1 walkthrough

This increment implements the first domain/data extraction. It does not claim the complete seven-phase architecture is finished.

## Changes

LoadedDataset now belongs to a pure domain module; loader IO, schema validation, SHA-256 integrity and dataset configuration have canonical data modules. Identifier validation is pure domain code. Existing import paths re-export the same function/class objects, retaining the CLI/API contract and exception behavior exercised by regression.

No algorithm, reward, environment, frontend, dataset or config change. No source file deleted. No dependency installed or added. Old source/tests/scripts are backed up in outputs/refactor_phase01/before/source_backup.zip. Newly added audit tools are under tools/.

Full mapping: FILE_MAPPING.md. Import inventory, module roles and responsibilities: SOURCE_AUDIT.md. Stage plan: REFACTOR_PLAN.md.

## Test-first and regression

Three new layer tests initially failed with ModuleNotFoundError, then the focused suite passed 33 tests. Final full suite: 209 passed, exit 0. Frontend typecheck/lint/test/build all exit 0. Before-run Python: 203 passed, three path-length-related failures caused by the audit runner's overly long Windows basetemp; the shorter output-scoped basetemp resolved them. Full logs, including unsuccessful attempts, are retained.

KAP portability: historical checksum evidence was not edited. The assertion now uses canonical_inventory/source_records, comparing content hash and size independently of ordering and separators. Existing six inventory tests exercise reordered input, Windows separators, real additions/removals/hash/size changes and normalization collisions. No checksum content is changed.

## Parity

ToyGraph, KAP and E1 run through the existing all CLI, seed42, 100 episodes, max_steps20, before and after. All six commands exit 0. Twenty-four JSON artifacts match: action_catalog, graph_summary, bfs_result, learned_path, q_table, training_history, scenario_validation and semantic_diff for each dataset. Only run_id/timestamp inside Q-table training_metadata are excluded from comparison; Q entries and all scientific metadata remain compared. Evidence: outputs/refactor_phase01/parity.json.

This establishes parity for those fixed runs plus existing R1 golden and synthetic-risk regression tests; it is not a universal convergence/optimality claim or a new full multi-seed experiment.

Dataset/config/raw inventories before and after have no changes. Existing historical output files are not cleanup targets. Tests may regenerate existing quality-report outputs as part of their current behavior; this task does not claim all output timestamps are immutable.

## Remaining work and migration risks

- Phase 1 introduces the actively consumed LoadedDataset and identifier domain contracts; full action/scenario/result models are deferred until their consumers migrate. Manifest verification remains in manifest.py, separate from byte hashing; no duplicate implementation was added.
- Configuration extraction preserves the current unversioned A1/Toy contract. A3 schema/version admission and all consumers using one config service remain follow-up work.
- E1 is still public/primary in its existing config, and the historical scenario still uses SH.COLLECTOR. These are recorded Phase 6 policy defects; do not use them as final experimental defaults or publish the private lab export.
- API still uses its current model/subprocess orchestration. Unified application service and new CLI/wrapper are Phase 5.
- Internal package allowlist, fixture alias, A3 pending templates and data archive README remain Phase 6.
- No A3 dataset was fabricated. On receipt of real A3: review collection comparability, manifest and source provenance, define explicit non-collector entry/target, complete and review dataset-scoped risk parameters, then run readiness and experiment gates.
- Static imports are not dynamic coverage; no unused module was deleted without full proof.

## Rollback

Restore only modified files from the before backup after checking for concurrent edits; remove only the newly introduced modules if rolling back. Keep input and evidence directories intact. Do not git reset or overwrite the workspace.
