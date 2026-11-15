# Table Decision Matrix

Input: 76 captioned tables. Output: 47 captioned tables (42 after concision, plus 5 added in revisions 2, 4 and 5). Tables are numbered globally; the old numbers below refer to the input DOCX.

## 1. Removed (inventory, out of scope of an academic report)

| Removed content | Reason |
|---|---|
| API endpoint tables (Ch4, old Appendix B.2) | Inventory (spec) |
| JSON field / export schema tables | Inventory (spec) |
| Cache-key and job-store tables | Inventory (spec) |
| Test-suite and test-count tables | Inventory (spec) |
| File / module / traceability tables (old Appendix C) | Inventory (spec) |
| Evidence-layer table (old 31) | Replaced by a reference to §5.14 |
| Survey statuses (old 20) | Described in prose in §4.7 |
| Enabling facts (old 11) | Merged into Table 2 |

## 2. Converted to prose (numbers kept verbatim)

| Old | Content | Now |
|---|---|---|
| 33 | RQ → section map | First paragraph of §5.1 |
| 36 | How to read the differences | §5.5 |
| 40 | K-round candidates K0–K3 | §5.7.2 |
| 44 | OOS by stratum | §5.8.1 |
| 45 | Demo-readiness conditions D1–D7 | §5.8.2 |
| 48 | (merged duplicate of Demo metrics) | §5.9 |
| 53 | Demo2 C5 / K1 / T2 comparison | §5.10.2 |
| 54 | T2 checkpoint returns, Demo2 | §5.10.2 + Figure 13 |
| 60 | Sensitivity regimes | §5.12.3 |
| 63 | Verification coverage of the Demo jobs | §5.13 |
| 67 | Contributions | Bullet list in §6.3 |

## 3. Moved to the appendix

| Old | New | Reason |
|---|---|---|
| 42 | Table 43 (App. B.2) | Per-task development detail; non-confirmatory |
| 50 | Table 44 (App. B.3) | Detailed decision trace |

## 4. Kept in the main text (Tables 2–20, 22–41) and Appendix A (Table 42)

Kept: RQ table, action types, profiles, notation, reward, hyper-parameters, methods, metrics, components, state, T2 contract, selector key, Demo operation order, edge classes, environment, task sets, all result tables (615 study, development, OOS, readiness, rounds, three Demos, statistics, sensitivity, verification, remediation, validation), threats, RQ answers, limitations, future work.

Each kept table carries numbers that are cited in the text and are not repeated elsewhere.

## 5. Added in revision 2

| New | Content | Reason |
|---|---|---|
| Table 1 (§2.5) | Comparison of the reviewed AD studies with RL-ADPath (attacker model, main method, output for the defender) | A literature review needs a structured comparison; every cell is a property stated in the cited work (CITATION_AUDIT.md §4) |
| Table 21 (§5.6.6, revision 4) | Probability-weighted static planner vs Q, fixed Dijkstra and DP, per profile | New supplementary result (REPORT_REVISION_LOG.md §8) |
| Table 4 (§3.3.2, revision 5) | Action types → verified MITRE ATT&CK techniques → documented audit events | Proposal: MITRE-based technique scoring (sourced, no invented probabilities) |
| Table 38 (§5.13.4, revision 5) | Technique risk matrix (likelihood = DP attempts, impact = ΔP(goal) if blocked) | Proposal: quantitative risk matrix |
| Table 41 (§6.3.1, revision 5) | Registered proposal vs delivered results | Proposal alignment |
