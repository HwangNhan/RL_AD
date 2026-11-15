# Full re-run of the registered 615-run study (2026-11-14)

**Purpose:** re-execute all 615 registered runs on ADSynth V2 (C5, 50,000 episodes) and compare each one with the locked row. The user asked for the report numbers to be re-checked from fresh computation.

**Script:** `rerun615.py` is an unchanged copy of `scripts/r3_probes/v4_closure_repro615.py`; only the output folder differs.
- Plan: REPRODUCTION_PLAN.json, SHA 85c45249…, read-only.
- Config: grounded_v2_c5_freeze.yaml, SHA e499e2b5….
- Dataset: ADSynth V2, SHA 5859eabe….

**Acceptance (fixed before the run):** 615/615 complete, Q SHA equal, rows identical, 0 runs with Q > DP.
