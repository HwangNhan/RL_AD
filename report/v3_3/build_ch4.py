"""Assemble the shortened Chapter 4 of v3.3. Every data table is copied verbatim (caption + rows) from the v3.2 Chapter 4;
only the prose is rewritten and shortened. Section numbers 4.1-4.13 are kept so cross-references stay valid."""
from pathlib import Path

SRC = Path('report/v3_2/md/CHAPTER_4_DRAFT.md').read_text(encoding='utf8').split('\n')
OUT = Path('report/v3_3/md/CHAPTER_4_DRAFT.md')


def tbl(caption_start, rows=None):
    i = [k for k, ln in enumerate(SRC) if ln.startswith(caption_start)]
    assert len(i) == 1, caption_start
    i = i[0]
    j = i + 2
    assert SRC[j].startswith('|'), caption_start
    block = [SRC[i], '']
    while j < len(SRC) and SRC[j].startswith('|'):
        block.append(SRC[j])
        j += 1
    if rows is not None:                       # keep header, separator and the listed data rows
        block = block[:4] + [r for r in block[4:] if any(r.startswith('| ' + x + ' |') for x in rows)]
    return '\n'.join(block)


T = {}
for key in ['Table 34:', 'Table 35:', 'Table 4.?k:', 'Table 37:', 'Table 38:', 'Table 39:', 'Table 5.?t:', 'Table 5.?u:', 'Table 4.?s:',
            'Table 47:', 'Table 59:', 'Table 5.?d:', 'Table 5.?v:', 'Table 62:', 'Table 5.?r:', 'Table 64:', 'Table 61:', 'Table 4.?ov:',
            'Table 4.?pl:', 'Table 4.?dr:', 'Table 4.?fa:', 'Table 4.?fr:', 'Table 51:', 'Table 65:']:
    T[key] = tbl(key)
T['Table 34:'] = tbl('Table 34:', ['Operating system', 'Python / key packages', 'Node / frontend', 'Worker guards', 'Runs of 2026-11-14', 'Code freeze'])

md = f'''# CHAPTER 4 - EXPERIMENTS AND RESULTS

## 4.1. Experimental Objectives and Scope

The experiments answer the three research questions of Section 1.4: **RQ1** (an explicit, reproducible MDP) in Sections 4.3 and 4.4, with the system validation of Section 4.12.4; **RQ2** (tabular Q-learning against shortest-path baselines and the exact optimum) in Sections 4.5–4.8 and 4.11; and **RQ3** (verified choke points and the coverage-aware automatic analysis) in Sections 4.9, 4.10 and 4.12. Section 4.13 summarizes the answers. Five strands of evidence are reported separately and never pooled: the original C5 study (Sections 4.5, 4.8.1–4.8.2 and the analyses built on its rows), the paired T2 evaluation (Sections 4.6 and 4.8.3), the development evidence (Section 4.7.2, Appendix B), the OOS evidence (Section 4.8.4, Appendix B) and the engineering Demo (Section 4.12). All returns are in C5 Frozen reward units unless a sensitivity regime is named; tables name C5 or T2, and “Q” is used only for statements that hold for both. Every number comes from the evidence records listed in Appendices A and E.

## 4.2. Hardware and Software Environment

{T['Table 34:']}

All results were obtained on Windows; cross-platform reproduction was not measured (Section 5.7).

## 4.3. Dataset and Task Statistics

The research dataset is the ADSynth V2 graph of Section 3.3 (387 nodes, 1,702 edges, 80 labeled augmentation edges). Table 35 lists the task sets and Table 4.?k the structure of the 41 registered tasks.

{T['Table 35:']}

{T['Table 4.?k:']}

KERBEROS and GPO tasks are chains in which every route passes through the same few actions; ACL, MIXED and FULL offer alternative routes or technique families. The universes are small (3 to 341 states), which makes exact DP and exact verification feasible. The 41 tasks are 41 entry accounts in one graph and the 3 manifests are 3 probability draws on each, so the 615 runs per configuration are not 615 independent environments.

## 4.4. Data and Model Validation

- **Re-execution of the C5 study (2026-11-14).** All 615 C5 runs were re-executed: the Q SHA matched in 615/615 runs, the result rows were identical in 615/615 runs, the maximum metric difference was 0.0, and no run had Q > DP. The verification of the 41 tasks and both sensitivity analyses (30 and 45 runs) were recomputed with identical results, and every number of the registered-study, development, OOS, statistical, sensitivity, choke and remediation tables was recomputed from the result files by independent code without a difference.
- **Learning reproduction.** 15 of the 615 runs (first task of each profile, 3 manifests, Q seed 101) were re-run with 51 checkpoints per run; all reproduced the original Q SHA and result row, and an on/off gate showed that recording does not change training. The intermediate Q-tables of the original 615 runs were not recorded, so no full learning trajectory of those runs is claimed.
- **T2 reproduction gate.** The T2 Q-table at episode 50,000 had the Q digest of the stored C5 row of the same identity in 615/615 runs; DP, Dijkstra and Topology Greedy reproduced the stored values within 10⁻⁹ (615/615); no run had T2 > DP.
- **Invariant.** Q ≤ DP held in every evaluated run: 615 C5 runs, 615 T2 runs, 420 development runs, 294 OOS runs and all Demo jobs.

## 4.5. Original C5 Study

The registered study ran the frozen C5 configuration on 41 tasks under 3 manifests and 5 Q seeds (615 runs) and evaluated the learned policy, the fixed Dijkstra plan, Topology Greedy and DP exactly in every run. The corrected analysis differs from the first publication only in the statistical unit (the task); the run rows are unchanged. The design is balanced, so run- and task-weighted means coincide.

{T['Table 37:']}

Figure 4.?ca plots these means together with T2 on the same identities (Section 4.6). Only methods of the registered comparison are shown; Topology Greedy is labeled historical, Myopic Greedy is not part of the 615-run comparison, FULL has one task and is descriptive only, and no interval is drawn because the source defines none for these means.

![Figure 4.?ca: Mean expected return by profile in the registered study (C5 and T2 on the same 615 identities; Dijkstra and the historical Topology Greedy baseline; DP optimum). FULL: n = 1, descriptive only](fig:qa_chart01_expected_return_by_profile)

{T['Table 38:']}

{T['Table 39:']}

Figure 4.?td shows the task-level differences C5 − Dijkstra by profile.

![Figure 4.?td: Task-level C5 − Dijkstra in the original C5 study, by profile](fig:fig5_2_task_q_minus_dijkstra)

The results depend on task structure. On the multi-route profiles (ACL, MIXED, FULL), C5 wins every task against the fixed plan and reaches the goal more often (MIXED 0.829 against 0.686); part of this gain reflects the baseline’s rule of stopping after a failure, and against Topology Greedy, which also re-plans, the gain is smaller. On KERBEROS, where both baselines coincide with DP, C5 can only match the optimum; it does so on 6 tasks and stays below it on 4 (mean −1.08), an unfavorable result caused by estimation error. On GPO, C5’s mean is above Dijkstra’s while its P(goal) and P(detected) are both lower, because, like DP, it often stops instead of attempting a risky chain. C5 never exceeds the optimum: DP − C5 is 1.149 on average, and the task mean equals DP on 11 of 41 tasks.

## 4.6. Supplementary Paired Evaluation of T2 on the Same 615 Identities

T2 was evaluated on exactly the same 615 identities (tasks, manifests, Q seeds, environment, evaluator and inference) under the analysis plan written before its first run on these tasks. The 41 tasks were not used to develop T2, but they belong to the same graph, so this is a paired evaluation, not an external holdout. The reproduction gate passed on all 615 identities (Section 4.4).

{T['Table 5.?t:']}

{T['Table 5.?u:']}

At the task level T2 is at least as good as C5 on every one of the 41 tasks (30 wins, 11 draws, 0 losses, tolerance 10⁻⁹; Figure 4.?ce); these counts compare task means of 15 paired runs and do not mean that T2 is better in every run. The mean DP gap falls from 1.149 to 0.189 (Figure 4.?cb), and the task mean equals DP on 19 of 41 tasks against 11 for C5 (Figure 4.?cd). T2 is above Dijkstra on all 10 GPO tasks (C5: 7 of 10) and remains slightly below the single optimal route on 2 KERBEROS tasks (−0.093 on average). In 51 GPO runs T2 stops at the initial state; in 50 of them DP’s value is 0, and in one it is 4.188. Its fallback rate reaches 0.381 (MIXED) and 0.433 (FULL) in single runs of the largest tasks; these per-run maxima are not comparable with the Demo-readiness figure of one Demo file.

![Figure 4.?ce: T2 versus C5 at the task level: wins, draws and losses (tolerance 10⁻⁹)](fig:qa_chart05_t2_vs_c5_wdl)

![Figure 4.?cb: Mean DP gap of C5 and T2 by profile and over all 41 tasks (lower is better)](fig:qa_chart02_dp_gap)

![Figure 4.?cd: Number of tasks whose mean equals the DP optimum (tolerance 10⁻⁹), C5 versus T2](fig:qa_chart04_tasks_equal_to_dp)

**What the comparison measures.** C5 trains for 50,000 episodes and T2 for 200,000, so the difference combines the second, smaller step-size phase with four times more training. On the 21 development tasks, C5 trained for 200,000 episodes reached a mean DP − Q of 1.279, K1 for 200,000 episodes 0.447 and T2 0.416, so more episodes alone did not reach the T2 gap there; this is development evidence on other tasks, and the two effects were not separated on the registered identities. The sensitivity analyses (Section 4.11) were run with C5 only.

## 4.7. Training Diagnostics and Stability

### 4.7.1. Seed variability on the 615 identities

{T['Table 4.?s:']}

For each of the 123 task–manifest cells, the population standard deviation of the exact return over the 5 seeds is lower for T2 than for C5 in 63 cells, equal in 51 and higher in 9; the mean falls from 1.040109 to 0.186833 (Figure 4.?cc). The two configurations also differ in training budget.

![Figure 4.?cc: Mean standard deviation of the learned return across the five seeds, C5 versus T2](fig:qa_chart03_seed_variability)

### 4.7.2. Development rounds and the T2 release

The C5 policy was unstable on some Demo tasks (Demo2: 13.88 against a DP value of 27.39). A technical-closure round found no implementation bug and pointed to estimation variance under 0.5/√n (Section 3.7.2). Pre-registered rounds then searched for a more stable schedule (Table 47; details and the failed gates in Appendix B). These numbers are non-confirmatory, because the 21 development tasks were used to choose the policy.

{T['Table 47:']}

On the development tasks T2 had the lowest mean DP − Q (0.416, against 1.523 for C5) and the lowest median seed standard deviation (0.037, against 0.319), yet failed gate G5 by 0.012 on the median task. In the OOS check T2 was above Dijkstra on 49 of 49 tasks; V1 failed by construction and V7 because 42 of the 49 tasks are single-route Kerberoast tasks on 34 of which Myopic Greedy already equals DP. In the Demo-readiness check T2 failed D4 on one Demo file (fallback 6/56 decisions against 3/42 for the C5 job; Demo context only). After these results were known, the project released T2 for new Demo jobs by a recorded post-hoc engineering decision that does not replace the failed outcomes and publishes the fallback limitation.

### 4.7.3. Learning checkpoints

Learning is reported as the exact return of the greedy policy at checkpoints, not as the noisy training reward. The checkpoint evidence is the 15-run reproduction with 51 checkpoints per run, the episode-50,000 gate of the 615 T2 runs, and the checkpoints of the Demo jobs (for example, the T2 job on Demo2 returned 26.01, 21.48, 17.52, 22.87 and 13.88 after 1,000, 5,000, 10,000, 25,000 and 50,000 episodes and 27.22 after 200,000). No curve is drawn for the original 615 C5 runs, whose intermediate Q-tables were not recorded.

## 4.8. Statistical Results

The procedures follow Table 3.?st: exact sign-flip permutation tests at the task level, Holm-adjusted over the four profiles with 10 tasks, with 95% t-intervals; Wilcoxon p-values are secondary. FULL has one task and is not tested.

### 4.8.1. C5: primary test against the best baseline

{T['Table 59:']}

After Holm correction [21] no profile has p < 0.05. ACL and MIXED have unadjusted permutation p-values below 0.05 and t-intervals above zero, but they do not survive the correction. The earlier run-level analysis, which treated the 150 runs of a profile as independent, produced p-values as small as 10⁻¹⁰; they are not valid and are no longer reported. With 10 tasks per profile the study supports a descriptive statement only: Q gained on the multi-route profiles and lost on KERBEROS.

### 4.8.2. C5: test against the proposal benchmark

The registered capstone proposal names Dijkstra as the benchmark, while the later V4 plan chose the stricter best baseline. The same procedure was therefore also applied to C5 − Dijkstra; this test was added after the plan and the results, and it is reported next to the primary test.

{T['Table 5.?d:']}

Against Dijkstra, C5 is above the fixed plan on all 10 tasks of ACL and MIXED (the smallest attainable p, 0.00195; Holm-adjusted 0.0078). On GPO the difference is not significant, and on KERBEROS C5 is lower. Against the better of the two baselines (the primary test) the advantage is not significant, because Topology Greedy also re-plans after a failure.

### 4.8.3. T2 on the same identities

{T['Table 5.?v:']}

With T2, the advantage over Dijkstra and over the best baseline is significant on ACL, GPO and MIXED, and T2 is significantly above C5 on ACL and MIXED. On GPO, T2 − C5 has an unadjusted p of 0.031 and a Holm-adjusted p of 0.0625, so it is not significant at the 0.05 level. KERBEROS shows no significant difference, and FULL is descriptive only. The exact Wilcoxon p-values stored with these tests are supplementary (Appendix C).

### 4.8.4. Development and out-of-sample statistics (descriptive)

On the 21 development tasks K1 had a one-sided Wilcoxon p of 9.5 × 10⁻⁷ for Q − Dijkstra. On the 49 OOS tasks T2 had a bootstrap 95% CI of the mean Q − Dijkstra of [6.808, 11.400] (10,000 resamples, seed 20261110) and an exact one-sided Wilcoxon p below 10⁻¹⁵. These statistics are descriptive: the development tasks were used for selection, and the OOS tasks share the graph with them.

## 4.9. Choke-Point Results

### 4.9.1. Verification over the 41 registered tasks

The verification contract was applied to all 41 registered tasks without training, using the registered Q remediation sets of seeds 101–105.

{T['Table 62:']}

All 290 eligible edges were checked, with 0 excluded and 0 inconclusive; all 67 chokes and all 18 cut sets carry a full-model fixed-point proof, none relies on the bounded search or the slice alone, and the remediation sets carry 243 fixed-point proofs of unreachability and 126 replayed bypasses. The pattern follows the task structure: KERBEROS and GPO tasks are essentially chains with about three chokes each, while MIXED and FULL tasks have no single necessary edge and need a cut set. The 67 per-task chokes are **14 distinct edges** (10 KERBEROAST, 2 ADD_MEMBER, 1 GRANT_RIGHT, 1 SESSION_CREDENTIAL_ACCESS); one ADD_MEMBER edge into Domain Admins is a choke in 20 tasks, and the 18 cut sets are 18 distinct edge pairs involving 26 distinct edges (Appendix D).

### 4.9.2. Hotspots versus chokes

The proposal defined choke points as edges that *recur* across high-value paths. Measured with the exact occupancy of the DP-optimal attacker, exactly one edge per task is attempted in every episode, but it is a verified choke in only 10 of the 41 tasks; in the 14 tasks without a choke, the most-used edge is always a high-impact edge with a bypass. Conversely, every one of the 67 verified chokes is attempted with an occupancy of at least 0.30. Recurrence therefore finds the necessary edges among the used ones but also selects unnecessary edges; occupancy is useful for *ranking* candidates, and only the counterfactual proof establishes a choke. The Demos give concrete counter-examples (Section 4.12). Figure 4.?hc shows the distinction on a conceptual example without measured values: an edge with high occupancy that has a bypass, and an edge on every route whose removal alone makes the target unreachable.

![Figure 4.?hc: Policy hotspot versus verified choke (conceptual example; no measured values)](fig:qa_fig09_hotspot_vs_choke)

### 4.9.3. Node-level chokes and the technique risk matrix

This supplementary, descriptive analysis (method fixed before it was computed) used only the registered model and verifier; all 67 chokes were re-proven before use. Of 129 action-target nodes, 47 are verified node chokes (27 users, 10 computers, 10 GPOs), all in the 27 tasks that already have a single-edge choke; in the 14 multi-route tasks neither one edge nor one node separates the attacker from the goal. Table 5.?r groups the actions by type: likelihood is the expected number of attempts by the DP-optimal attacker, and impact the mean reduction of P(goal) when every action of the type is blocked. The mean p_s and p_d are similar across types because they come from one uniform range, so the differences come from task structure, not from the probabilities.

{T['Table 5.?r:']}

Blocking all ADD_MEMBER actions was inconclusive in 14 tasks (marked *); the mean is over the other tasks. Group membership changes and account control have the highest likelihood and impact; session credential access has a lower mean impact but contains chokes in 10 tasks. The matrix ranks *which kinds* of misconfiguration to audit first; the verified chokes and cut sets say *which instances* to remove. Figure 5.?r plots likelihood against impact.

![Figure 5.?r: Technique risk matrix on the 41 registered tasks: expected attempts by the DP-optimal attacker against the reduction of P(goal) when the technique is blocked](fig:fig5_8_technique_risk)

## 4.10. Remediation Before–After Results

The remediation results belong to the original C5 study (the five C5 seeds and the reference methods; not re-measured for T2). Over the 41 tasks, the top-3 remediation set of every method is effective on exactly the 27 tasks that have a single-edge choke, and on none of the other 14; no set is minimal, because each contains redundant edges besides the choke.

{T['Table 64:']}

Removing the C5 policy’s top-3 edges lowers the goal probability of the return-optimal policy from 0.6042 by 0.4809 on average (about 80%), close to removing DP’s edges and more than removing Dijkstra’s. The comparison measures which edges each policy uses; it does not validate them as chokes.

## 4.11. Sensitivity Analyses

Two supplementary checks re-ran the 15 identities of the learning reproduction with C5 only (T2 was not run under these regimes) and compared signs: the p_f/p_d range (narrow [0, 0.1], wide [0, 0.3]) and the reward weights (detection −25 or −100, or step −5). The base column is the registered result of these 15 identities, not the profile mean of Table 37.

{T['Table 61:']}

The advantage of C5 over the fixed plan on ACL, MIXED and FULL keeps its sign in every regime; KERBEROS stays at zero except in the wide regime. The GPO sign flips in the wide regime and under the stronger penalties, where every method except STOP has a negative value: DP and Q stop while the fixed plan continues and loses. The GPO comparison is therefore driven by whether attacking is worthwhile at all, which depends on the simulation weights [13].

## 4.12. Engineering Demo and System Validation

The Demo jobs use T2 for 200,000 episodes with Q seed 1 and manifest 20261104. They illustrate the application on the three lab collections and are not population evidence; each deep-analysis result applies to one entry → target pair.

### 4.12.1. Demo1 and Demo2

Table 4.?dm summarizes the two deep analyses of the release tests (Demo1: RLD1.ENTRY, chosen by selector v2 at release time and also selected by planner v2 as primary representative; Demo2: RLD2.ENTRY, chosen by selector v2 before the planner existed).

Table 4.?dm: Demo1 and Demo2, exact metrics of the four methods in the T2 jobs (return / P(goal) / P(detected))

| Method | Demo1 (d* = 3, 5 actions) | Demo2 (d* = 3, 7 actions) |
|---|---|---|
| Q-learning (T2) | 56.4938 / 0.7160 / 0.2430 | 27.2155 / 0.4802 / 0.3579 |
| Dijkstra | 50.3272 / 0.6169 / 0.1795 | 24.3299 / 0.4237 / 0.3114 |
| Myopic Greedy | 56.4031 / 0.7160 / 0.2446 | 10.4185 / 0.3960 / 0.4807 |
| DP | 56.4938 / 0.7160 / 0.2430 | 27.3943 / 0.4855 / 0.3638 |
| Verification | 5/5 edges, 0 inconclusive: 2 chokes, 3 high-impact, 2 minimal cut sets | 7/7 edges, 0 inconclusive: 2 chokes, 5 high-impact, 1 minimal cut set |

Figure 4.?dd compares the expected return of the four methods on the two Demos, and Table 51 lists the verification of every candidate edge of Demo1.

![Figure 4.?dd: Expected return of the four methods on Demo1 and Demo2 (T2 jobs)](fig:fig5_5_demo_methods)

{T['Table 51:']}

On Demo1 T2 equals DP and gains 6.17 over Dijkstra by continuing through the alternative branch after the first action fails (reach probability 0.197) instead of stopping; Myopic Greedy is only 0.091 below DP on this small task. Demo2 is the task on which the C5 instability was found: with the same task, H, manifest and seed, C5 obtained 13.8781 and T2 27.2155 (DP − Q 13.52 against 0.18), and Myopic Greedy performed poorly (10.42) by following the best immediate reward into longer, riskier sequences. On both Demos the verified chokes are the AdminTo edge into RLAD-WIN02 and the HasSession edge to the Domain Admin, proven by the fixed point, whereas the edge used by every method in every episode (occupancy 1.0) is a high-impact edge with a bypass, not a choke (Figure 4.?cf).

![Figure 4.?cf: Single-edge counterfactuals on Demo1: verified choke versus policy hotspot](fig:fig5_6_counterfactual|5.6)

### 4.12.2. Dataset overviews of Demo1 and Demo2

Under the default budgets both overviews completed with full coverage. Demo1: 34 in-scope pairs (3 disabled accounts excluded), 4 with the goal already satisfied, 25 without a path within H = 8 and 5 verified, all with a single-edge choke; the HasSession edge RLAD-WIN02 → RLD1.DA blocks all 5 pairs (common blocker in scope). Demo2: 35 in-scope pairs, 4 already satisfied, 25 without a path and 6 verified; RLAD-WIN02 → RLD2.DA blocks all 6. Planner v2 produced complete scope plans with one primary representative each: RLD1.ENTRY (5 distinct affected pairs, 8 proof incidences) and RLD2.OPS (6 distinct pairs, 11 incidences).

### 4.12.3. Demo3: automatic analysis

Demo3 (Section 3.3) is the collection on which the complete Automatic flow was exercised; all values are taken from the report evidence snapshot (Appendix E). Under the default scope 37 pairs were in scope (3 disabled accounts excluded) and all 37 were concluded in 7.9 s (Table 4.?ov). The two single-edge chokes are CONTROL_GPO (GenericWrite of RLN3.GPO on the GPO RLAD-DEMO3-KG-3X2) and MODIFY_GPO on the same GPO: one remediation group with two separate action proofs. Each blocks 30 of the 32 escalation pairs, so the overview labels them per-pair chokes, not common blockers; the 122 minimal two-edge cut sets of the 32 verified pairs are reported per pair.

{T['Table 4.?ov:']}

Planner v2 produced a complete scope plan with two representatives (Table 4.?pl): RLN3.SVCB as primary choke representative, whose two chokes affect 30 distinct pairs (60 choke–pair proof incidences, explanatory only), and DUNG.USER as bypass control. The single GPO remediation group is represented, 0 groups are left unrepresented, and both representatives passed the resource gate (Figure 4.?dt).

{T['Table 4.?pl:']}

![Figure 4.?dt: Demo3 structural findings: overview counts, representatives, two GPO action proofs and one remediation group](fig:qa_fig10_demo3_structural_findings)

**Provenance.** The two deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid; each job passed all 17 identity checks against the frozen runtime (Appendix E).

{T['Table 4.?dr:']}

On the primary pair T2 is 1.366 below DP and above Dijkstra and Myopic Greedy; on the bypass control it is 0.004 below DP. The T2 policy used the unseen-state fallback in 1 of 22 decisions on the primary pair and 0 of 10 on the bypass control (these two jobs only). On the primary pair all 11 eligible edges were verified (0 inconclusive): the two GPO edges are fixed-point-proven chokes (ΔP(goal) = 0.4171, ΔV = 21.4100), the other nine are high-impact edges, and the 4 minimal cut sets combine the GPO application and session edges (Appendix D). On the bypass control all 14 edges were verified: there is no single-edge choke and one minimal cut set (the two HasSession edges to the Domain Admins accounts), and the AdminTo edge GG_LAB_COLLECTORINVENTORYADMINS → RLAD-WIN01, attempted in every episode by T2, DP and Myopic Greedy, is a high-impact edge with a bypass (ΔP(goal) = 0.1700). These results are engineering evidence on one lab collection, not part of the registered 615 runs.

### 4.12.4. System validation and test status

Table 65 records the validation of the T2 engineering release and of the full re-run of 2026-11-14. The code freeze of 2026-11-15 was then checked separately, and two groups of results are kept apart: the acceptance checks of the frozen package (Table 4.?fa) and the regression run of the whole repository (Table 4.?fr).

{T['Table 65:']}

{T['Table 4.?fa:']}

{T['Table 4.?fr:']}

The remaining failures relate to historical or moved fixtures and pre-existing conditions (for example, the failing frontend test reads a data file moved to the historical archive on 2026-11-14). The acceptance checks of the frozen package pass, but the test suite of the whole repository is not fully green.

## 4.13. Summary by Research Question

### 4.13.1. RQ1: explicit, reproducible MDP

The snapshot is transformed into a finite-horizon MDP whose components are fixed in code and identified by digests. All 615 C5 runs were re-executed with identical Q digests and result rows (maximum difference 0.0), the T2 episode-50,000 gate passed on 615/615 identities, and Q ≤ DP held in every run. The probabilities remain literature-informed simulation parameters.

### 4.13.2. RQ2: Q-learning against shortest-path baselines and the optimum

In the original C5 study, C5 beat the fixed plan on every ACL and MIXED task (Holm-adjusted p = 0.0078, a test added after the V4 plan), was not significantly better than the best baseline in the primary test, lost slightly on KERBEROS and stayed 1.149 below the optimum. In the paired evaluation, T2 was at least as good as C5 on every task (30/11/0), 0.189 below the optimum, equal to it on 19 of 41 tasks, less variable across seeds (1.040109 → 0.186833) and significant against both baselines on ACL, GPO and MIXED; T2 is post-hoc, uses four times the budget and was evaluated on the same graph.

### 4.13.3. RQ3: verified chokes and automatic analysis

67 per-task chokes on 14 distinct edges and 18 minimal cut sets were proven on the 41 tasks; the most-used edge of the optimal attacker was a choke in only 10 of them, and policy-based remediation sets worked only where a single-edge choke existed. On Demo3 the overview concluded 37 of 37 pairs and found one GPO group blocking 30 of the 32 escalation pairs, and planner v2 chose a primary representative (30 distinct affected pairs) and a bypass control whose most-used edge has a bypass.
'''
md = md.replace('the return-optimal policy (Section 3.8.3)', 'the return-optimal policy (Section 3.8)')
assert 'Section 3.8.3' not in md
OUT.write_text(md, encoding='utf8', newline='\n')
print('words', len(md.split()))
