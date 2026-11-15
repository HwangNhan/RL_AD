# Full re-run and number audit: result (2026-11-14)

| Part | What was re-executed or recomputed | Result |
|---|---|---|
| Registered study | 615/615 runs (C5, 50,000 episodes, ADSynth V2), 8 workers | **ACCEPTED**: Q SHA 615/615, rows identical 615/615, max metric difference 0.0, 0 runs with Q > DP; 15,340.9 s of run time, peak RSS 67,006,464 B (`logs/REPRODUCTION_SUMMARY.json`) |
| Verified chokes | contract on the 41 tasks (no training) | 0 non-timing differences from the locked evidence: 67 chokes, 18 cut sets, 290 candidates, 243 + 126 remediation proofs (`choke/`) |
| p_f/p_d sensitivity | 30 runs (narrow, wide) | rows identical to the locked analysis (`pfpd/`) |
| Reward sensitivity | 45 runs (det −25, det −100, step −5) | rows identical to the locked analysis (`reward/`) |
| Number audit, registered study | Tables 37, 38, 39 and 59 (including the permutation, Holm and Wilcoxon p-values, recomputed independently) | 136/136 cells equal (`audit_tables.py`, `AUDIT_rerun.json`) |
| Number audit, development | Tables 41 and 42 | 132/132 cells equal (`audit_dev_tables.py`) |
| Number audit, OOS, Demo, chokes, sensitivity | Table 43 and the OOS strata text; Tables 46, 49 and 52; Tables 62 and 64; Table 61 | all equal; Table 61 30/30 cells |

**Not re-executed, by decision:**
- the K, K4 and T2 development training runs;
- the OOS training runs;
- the Demo jobs.

Their numbers were audited against the locked result files instead.

**Report change:** one row "Full re-run (2026-11-14)" was added to the validation table (EN and VI). No number of the report changed.
