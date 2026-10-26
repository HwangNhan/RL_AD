# RESET_NOTE

Date: 2026-10-24

## Why the reset
The pipeline is being reorganised. At the owner's request the contents of `outputs/` (the accessible parts) and
`evidence/` were deleted permanently so the work can be rebuilt from the retained sources, the registered A3 bundle and the
source code. This is a request to clear old results, not to hide or falsify them.

## What the old results said (recorded here only as a note)
- Official ADSynth choke-point test (run `20261024T021427Z`, frozen predictor config SHA-256
  `129a3417a2763e59e372c6ff8ab5633284904aa595cebf7b3bd3515da4889cfd`): verdict **`baseline_advantage`** on four locked test
  tasks. No statistical claim was made; Q-learning matched BFS/Dijkstra on Hit@3 and Recall@3 and was slightly lower on Precision@1.
- Q-learning was trained **separately for each task and seed** (fresh Q-table every time, 300 episodes, on that task's own
  environment). No Q-table was transferred between tasks or graphs.
- The graphs and tasks used in that run (train/development: seeds 2026102401 and the vul_1k seed-1 graph; test: seed 2026102411)
  have been seen. They are **no longer unopened holdouts**.

## Sources kept (outside the reset)
- `datasets/2026-10-23_14-13-33-683.json` (SHA-256 `1ee87de97772a90e6cde2c97d959ea90d397af5522090e04e59f68753adeaccb`) and
  `datasets/2026-10-23_14-14-25-886.json` (`041641348b41d5effe2ba262f7bf028f77795f1227f74120b7c08fce67187b50`): unchanged.
- `A3/A3_REAL_V2_COMPLETE_20261023/`: unchanged (130 indexed entries).
- `datasets/retained_sources/` with `manifest.json` (hashes, sizes, reasons, `training_eligible=false`):
  - `UP_fb3a07b7b4ca445d/2026-10-24_01-00-08-591.json` (ADSynth raw, seed 2026102401)
  - `UP_27664bdaa11547c5/2026-10-24_01-07-32-976.json` (ADSynth raw, seed 2026102411)
  - `UP_9a4eadbd396b4c5e/20261016011739_BloodHound.zip` (SharpHound ZIP, 2026-10-16)
  - `UP_43e41dd21ecb4860/adsynth_vul_1k.zip` and `UP_9ae74dfe117f4ef2/adsynth_vul_1k.zip` (older ADSynth conversions)

## What was deleted and can no longer be checked from this note alone
Everything else under `outputs/` that could be read and `evidence/` was deleted permanently (no backup, no recycle bin):
registered uploads and snapshots, protocol and ground-truth runs, predictor and sealed-test runs, A3 validation, Checkpoint C and
paper-evidence runs, graph caches and models. The detailed numbers cannot be verified from this note; they can only be
reproduced by rebuilding and re-running.

## Paths left in place because access was denied (not deleted, not inspected)
- `outputs/p1_snapshot_20261017/historical_A1_intake`
- `outputs/persistence_performance/20261022T151937630616Z/synthetic-source`

## Deletion scope
Only `outputs/` (accessible content) and `evidence/` content. Nothing else was removed.
