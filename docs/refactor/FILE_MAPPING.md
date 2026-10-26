# Phase 1 file mapping

| Before | Canonical location | Compatibility |
|---|---|---|
| data/dataset_loader.py:LoadedDataset | domain/objects.py | class re-export |
| data/dataset_loader.py:load_dataset | data/loader.py | function re-export; same required/optional types |
| data/validator.py | data/schema.py | both public functions re-exported |
| data/manifest.py:compute_sha256 | data/integrity.py | function re-export |
| pipeline.py:read_yaml,config_for | data/dataset_config.py | function re-export |
| pipeline.py:artifact_id | domain/identifiers.py | function re-export |

No old module removed. No API route, CLI flag, artifact version, dataset identifier or algorithm relocated yet. Manifest read/verify/create remain together; their IO dependencies make extracting all of manifest into domain inappropriate.

Tests: added test_phase01_layers.py; corrected canonical comparisons in test_kap_dataset.py. Existing six inventory tests exercise reversed ordering, Windows separators, content/size changes and normalization collisions.
