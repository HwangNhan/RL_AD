# Refactor plan

Only Phase 0 and Phase 1 are authorized for implementation in this increment. Later architecture is a migration plan, not completed work.

Target layers: domain, data, graph, environment, algorithms, experiments, analysis, artifacts, application, api, cli.

Phase 1: extract LoadedDataset into domain/objects; move loader implementation to data/loader, validator implementation to data/schema; move SHA-256 into data/integrity; move read_yaml/config_for into data/dataset_config and artifact identifier validation into domain/identifiers. Old names re-export the same functions/classes. Retain manifest read/create/verification logic and existing result formats.

Do not create empty algorithm/HTTP packages or unused speculative dataclasses. Additional domain types will be introduced when their consumers migrate.

Later sequence: graph/environment parity; algorithms consolidation; experiment/analysis split; application plus CLI/API adapters; dataset registry/public allowlist and A3 templates; documentation cleanup. Moving analysis.py to an analysis package must retain exports. Changing config locations must retain aliases and root-relative resolution. CLI warnings require tests because pytest treats warnings as errors.

Delete/archive in Phase 1: none. Deprecate old module locations in documentation only; retain imports without warning spam.

Tests: first fail new-import/identity/isolation/root-resolution tests; then full Python and frontend suites; KAP/E1/Toy all command, seed42, 100 episodes, horizon20 before and after; exact canonical comparison of graph/actions/BFS/Q-table/learned path artifacts. Existing golden tests cover historical R1. Investigate KAP list-order failure without editing recorded data.

Risk: old monkeypatch targets, class module paths, changed exception text, CWD behavior, timing-dependent output fields. Preserve signatures and errors, test aliases, compare scientific payload separately from timing/run IDs. No claim of universal parity beyond exercised scenarios.

Rollback: before/source_backup.zip contains exact pre-edit Python source/tests/scripts. Restore only changed files after reviewing concurrent edits, remove only newly added modules, retain failed evidence. Never reset repository or alter datasets.

Registry E1/KAP and collector entry are known policy problems scheduled for Phase 6, not silently corrected during data-layer parity. A3 is pending real data; no fabricated JSON or risk values.
