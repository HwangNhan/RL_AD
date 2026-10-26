# Persistent dataset cache and analysis history

Uploaded SharpHound ZIPs remain registered through the existing YAML registry and server-managed upload directory. SHA-256 deduplication keeps the existing `409` response with the stable existing dataset ID and never overwrites source bytes.

The graph cache uses JSON schema `rladpath-graph-cache-v1`. Its key covers the validated source inventory, parser version, graph schema version, action-model version, and construction options. Every read verifies the source manifest and cache payload SHA-256. Missing, corrupt, or incompatible entries rebuild from the validated source. The cache never uses pickle.

Completed API jobs are the durable analysis history. New jobs receive an immutable configuration snapshot and a SHA-256 manifest for every result artifact. Opening `/api/analyses/{analysis_id}/result` validates those bytes and performs no graph build, training, planning, or remediation. Legacy completed jobs establish a one-time integrity baseline when first opened; this proves later integrity, not the state of the artifact before migration.

`POST /api/analyses/{analysis_id}/rerun` creates a new ID and records `parent_analysis_id`. It reuses the saved request parameters while leaving the earlier result unchanged.

The local API has no authentication or per-user isolation. Dataset and history access is therefore scoped to the local application instance. API responses expose stable IDs and provenance but never internal storage paths.

Performance can be reproduced without training:

```powershell
python scripts/measure_persistence_performance.py --dataset-config configs/datasets/UP_9ae74dfe117f4ef2.yaml
```

If historical upload ACLs prevent reading that dataset, a deterministic medium synthetic timing fixture can be used without changing any registered dataset:

```powershell
python scripts/measure_persistence_performance.py --synthetic
```

Measured run `20261022T151937630616Z` used a fixed synthetic SharpHound-format dataset with 502 nodes, 500 edges, and 100 actions. Import took 0.499153 s; cold graph construction and cache persistence took 0.042012 s; five cache loads averaged 0.036196 s; ten saved-result integrity checks averaged 0.005026 s. The builder ran once, and reopening invoked neither graph construction nor training. These local timings are evidence that work was skipped, not a speedup claim for A3, ADSynth, or enterprise data. The registered `UP_9ae74dfe117f4ef2` measurement could not run because Windows denied read access to its historical manifest.
