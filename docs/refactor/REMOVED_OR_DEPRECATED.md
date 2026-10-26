# Removed or deprecated — Phase 1

Deleted files: none. Archived data/output: none.

Old data.dataset_loader and data.validator locations remain compatibility facades; new consumers should use data.loader and data.schema. Manifest.compute_sha256 and pipeline configuration/identifier exports remain available. No runtime warning is emitted, avoiding warning-as-error regressions.

Keep all production graph/environment/algorithm/analysis/API modules until their own phase has parity tests. Keep scripts: standalone CLI entrypoints cannot be classified dead from absence of imports alone. E1/KAP registry and source release policy remain Phase 6 migration tasks.
