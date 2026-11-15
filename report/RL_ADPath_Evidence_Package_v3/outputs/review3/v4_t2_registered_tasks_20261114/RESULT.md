# T2 on the 615 registered identities: result (2026-11-14)

- **Plan:** PLAN.md, SHA d96f8ff9…, hashed before the first run.
- **Runs:** 615 runs with 8 workers, 62,819 s of run time.
- **Gate: PASSED 615/615.**
  - At episode 50,000 the T2 Q digest equals the locked C5 Q digest for all 615 identities.
  - DP, Dijkstra and Topology Greedy equal the locked rows.
  - 0 runs have T2 > DP.

## Results

| Comparison | Result |
|---|---|
| Mean return, all 41 tasks | T2 48.518, C5 47.558, DP 48.707 |
| DP − T2 vs DP − C5 | 0.189 vs 1.149 |
| T2 vs C5, task level | 30 wins, 11 draws, 0 losses |

**Holm-adjusted p (permutation), by comparison:**

| Comparison | ACL | GPO | MIXED | KERBEROS |
|---|---|---|---|---|
| T2 − Dijkstra | 0.0078 | 0.0078 | 0.0078 | 0.50 (−0.093) |
| T2 − best baseline | 0.0156 | 0.0078 | 0.0117 | 0.50 |
| T2 − C5 | 0.0117 | 0.0625 | 0.0078 | 0.125 |

**Initial STOP:** 51 GPO runs. In 50 of them DP = 0, so stopping is optimal. In 1 run DP = 4.188, a loss of 4.188.

**Fallback:** median 0. Maximum 0.381 (MIXED) and 0.433 (FULL).

**Outputs:** SUMMARY.json, T2_ROWS.csv, T2_TASKS.csv, runs/*.jsonl.
