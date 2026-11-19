# Holdout dataset provenance (ad_holdout_adsynth_v1)

Purpose: confirmatory holdout only for the frozen T2 policy (future-work item F1). Not used for development, tuning or task design.

- Generator: the same ADSynth checkout and the same raw_config as ADSynth V2 (`ad_final_adsynth_v2_params.json`); only the seed differs: 20261118 (V2: 20261107). Topology follows the seed; uuid4 object ids and timestamps are not seed-controlled.
- Augmentation: the unchanged V2 builder function `augment` (`scripts/build_ad_final_adsynth_v2.py`), seed 20261118; 80 tagged controlled-augmentation edges, as in V2.
- Size: 387 nodes, 1,688 relationships.
- SHA-256 (`ad_holdout_adsynth_v1.jsonl`): ac98eb99c2d196a1c16f76c9e8f3939d7b05b81601dbe4d29ee8662639169c94 (identical copy of `outputs/review3/rl_goal_a_v4_holdout_v1/adsynth_holdout.jsonl`).
- Generation receipt, raw file, task plan (41 tasks, frozen selection rule), locked plan and runner: `outputs/review3/rl_goal_a_v4_holdout_v1/`.
- Simulation coefficients are not empirical exploit probabilities; no real system was modified.
