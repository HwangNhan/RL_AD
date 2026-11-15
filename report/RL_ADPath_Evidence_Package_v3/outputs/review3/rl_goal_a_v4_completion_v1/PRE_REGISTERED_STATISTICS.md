# PRE_REGISTERED_STATISTICS (locked before 615 run, before any aggregate is viewed)

## Unit and grouping
- Research unit: one `(dataset SHA, model version, profile version, profile, entry, target, H=8, manifest seed)` identity, evaluated by all four methods (Q, Dijkstra, Greedy, DP) on the same environment/manifest.
- 41 tasks × 3 manifest seeds = 123 jobs; × 5 Q seeds (101–105) = 615 Q runs.
- Report per profile: ACL, KERBEROS, GPO, MIXED, FULL. Aggregate across profiles is reported only as a secondary, clearly-labeled view.

## Primary metric
- Expected return under the exact evaluator, per method. Q return averaged over the 5 Q seeds per job. DP is the exact optimum within the registered slice (upper bound).

## Decision rule (per profile)
For each profile, compare Q against the best traditional baseline (max of Dijkstra, Greedy) across that profile's jobs:
- Paired comparison by job (same identity). Report mean return gap (Q − best baseline) and the paired Wilcoxon signed-rank test (two-sided) across jobs×seeds, plus the count of jobs where Q ≥ best baseline.
- **Q_ADVANTAGE_CONFIRMED** for a profile iff mean(Q) > mean(best baseline) AND Wilcoxon p < 0.05 AND Q is never > DP (invariant).
- **BASELINE_ADVANTAGE_CONFIRMED** iff mean(best baseline) > mean(Q) AND p < 0.05.
- **RULE_NOT_MET** otherwise; the report must name which condition failed (e.g. p ≥ 0.05, or means tied).
- No vague "unconfirmed" — one of the three explicit states only.

## Invariants (fail the run if violated)
- Q return ≤ DP + 1e-9 for every run.
- No NaN/Inf in any metric.
- STOP never appears as a graph/manifest/choke/export/remediation edge.
- Every reported witness replays on the full V4 model.

## Honesty constraints
- All raw per-run results retained, including unfavorable and RULE_NOT_MET.
- DP called exact only within the registered experiment slice.
- Uniform(0,0.2) per-edge pf/pd are simulation coefficients, never "MITRE probabilities".
- No reward/horizon/profile/seed/task change after any result is viewed; amendments (if forced) are pre-registered before re-running.
