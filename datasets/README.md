# Research dataset

`ad_final_adsynth_v2.jsonl` (SHA-256 5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7) is the only research dataset of RL-ADPath.

It is a synthetic ADSynth graph (seed 20261107) with 387 nodes and 1,702 edges. Of these edges, 80 are labeled augmentation edges (`synthetic_controlled_augmentation: true`). The graph's provenance, parameters and manifest are in the files next to it.

The demonstration inputs, Demo1 and Demo2, are SharpHound collections from the team's lab. They are stored in the application's data root, not in this folder.

Older datasets were moved out of the project on 2026-11-14 to `Desktop/A1_historical_evidence/removed_datasets_2026-11-14/` (MANIFEST.tsv lists their paths and SHA-256 values). These are ADSynth V1, R3, the Review 2 graphs, A3, the V2 build candidates and the synthetic test ZIPs.
