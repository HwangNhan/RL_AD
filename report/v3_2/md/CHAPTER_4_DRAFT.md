# CHAPTER 4 - EXPERIMENTS AND RESULTS

## 4.1. Experimental Objectives and Scope

This chapter reports what was measured. The experiments answer the three research questions of Section 1.4:
- **RQ1** (an explicit, reproducible finite-horizon MDP) in Sections 4.3 and 4.4, together with the system validation of Section 4.12.4;
- **RQ2** (tabular Q-learning against shortest-path baselines and the exact optimum) in Sections 4.5 to 4.8 and 4.11;
- **RQ3** (verified choke points and the coverage-aware automatic analysis) in Sections 4.9, 4.10 and 4.12.

Section 4.13 summarizes the results by research question, and Chapter 5 interprets them.

Five strands of evidence are reported separately and never pooled (Section 3.1):
- **Original C5 study.** Sections 4.5 and 4.8.1–4.8.2, together with the analyses built on its rows: choke points, remediation and sensitivity.
- **Paired T2 evaluation.** Sections 4.6 and 4.8.3 report T2 on the same identities.
- **Development evidence.** Section 4.7.2 summarizes the development rounds, with details in Appendix B.
- **OOS evidence.** Section 4.8.4 and Appendix B.4 report the within-dataset out-of-sample check.
- **Engineering Demo.** Section 4.12 illustrates the application on the three lab collections, including the automatic analysis of Demo3.

All returns are in the units of the C5 Frozen reward (Section 3.6) unless a sensitivity regime is named. "Q" is used only where a statement holds for both configurations; tables name C5 or T2.

Every number in this chapter comes from the evidence records listed in Appendices A and E. The numbers of the C5 study, the T2 evaluation, the choke verification and the sensitivity analyses were recomputed from results produced on 2026-11-14 (Section 4.4.1). The development, out-of-sample and Demo numbers were audited against their stored result files; those runs were not repeated for this report.

## 4.2. Hardware and Software Environment

Table 34: Experimental environment

| Item | Value |
|---|---|
| Operating system | Windows 11 Home (64-bit) |
| Python / key packages | Python 3.14.8; FastAPI 0.128.8; networkx 3.7 |
| Node / frontend | Node 24.21.0; React 18.3; Vite 8.3.4; Vitest 5.0.3 |
| Worker guards | 3 GiB process-tree memory, 1,800 s per job |
| Research runs | one process per run; 615 reproduction in a clean virtual environment (43,991 s in total, peak RSS 63 MB) |
| Development runs | up to 8 parallel workers (T2: slowest run 755 s in parallel, 118 s alone) |
| Runs of 2026-11-14 | C5 re-run: 615 runs, 15,341 s of run time, 8 parallel workers; T2 evaluation: 615 runs, 62,819 s of run time, 8 parallel workers |
| Code version of the Demo results | the T2 engineering-release version, re-verified on the final code version (Appendix A) |
| Code freeze | commit c0dd693, tag goal-a-v4-demo-freeze-20261115 (Appendix A) |

All results were obtained on Windows. Cross-platform reproduction was not measured (Section 5.7).

## 4.3. Dataset and Task Statistics

The research dataset is the ADSynth V2 graph of Section 3.3.2: 387 nodes and 1,702 edges, of which 80 are labeled augmentation edges. Table 35 lists the task sets drawn from it, and Table 4.?k summarizes the structure of the 41 registered tasks.

Table 35: Task sets and their roles

| Set | Tasks | Runs | Policy | Role |
|---|---|---|---|---|
| Registered study | 41 (ACL 10, KERBEROS 10, GPO 10, MIXED 10, FULL 1) | 41 × 3 manifests × 5 Q seeds = 615 per policy | C5 (50,000 episodes); T2 (200,000 episodes) | scientific |
| Development | 21 (D01–D21), disjoint from the 41 | 5 seeds per task per candidate (K round 420 runs; K4 525; T2 105 new runs) | K0–K3, K4-A/B/C, T2 | selection (non-confirmatory) |
| OOS (same graph) | 49 (O01–O49) | 49 × 3 seeds = 147 per policy | T2, C5-50k, K1-50k | descriptive validation |
| Demo datasets | Demo1, Demo2, Demo3 | Demo1 and Demo2: 1 job each; Demo3: overview of 37 pairs and 2 representative jobs (Q seed 1) | T2 (production); C5/K1 references on Demo1 and Demo2 | engineering illustration |

The development and OOS tasks are disjoint from the registered tasks but come from the same graph. The OOS check is therefore a within-dataset check, not an external holdout.

Table 4.?k: Structure of the 41 registered tasks per profile; minimum / median / maximum over the tasks of the profile (from the registered task plan)

| Profile | Tasks | d* | Modeled actions | Universe states |
|---|---|---|---|---|
| ACL | 10 | 2 / 2 / 2 | 3 / 3.5 / 26 | 3 / 4.5 / 341 |
| KERBEROS | 10 | 3 / 3 / 3 | 3 / 3 / 7 | 4 / 4 / 52 |
| GPO | 10 | 6 / 6 / 6 | 6 / 6 / 12 | 7 / 7 / 61 |
| MIXED | 10 | 2 / 2 / 2 | 13 / 13 / 14 | 64 / 64 / 125 |
| FULL | 1 | 2 | 14 | 125 |
| All 41 tasks | 41 | 2 / 2 / 6 | 3 / 6 / 26 | 3 / 12 / 341 |

The profiles differ in structure.
- **KERBEROS and GPO** are chains: every route passes through the same few actions.
- **ACL, MIXED and FULL** offer alternative routes or technique families.

The universes are small, from 3 to 341 states, which is what makes exact DP and exact verification feasible (Section 3.9.4). The 41 tasks are 41 entry accounts in one graph, and the 3 manifests are 3 probability draws on each task. The 615 runs per configuration are therefore not 615 independent environments; the statistical unit is the task (Section 3.11.2).

## 4.4. Data and Model Validation

### 4.4.1. Full re-run and number audit

Before the results were written, the evidence was re-executed or re-checked on 2026-11-14:
- **C5 study.** All 615 C5 runs were re-executed. The Q SHA matched in 615/615 runs, the result rows were identical in 615/615 runs, the maximum metric difference was 0.0, and no run had Q > DP.
- **Choke verification.** The verification of the 41 registered tasks was recomputed. It showed no difference from the stored results, apart from run times and memory.
- **Sensitivity analyses.** Both analyses (30 and 45 runs) were recomputed, with identical rows.
- **Number audit.** Every number of the registered-study, development, out-of-sample, statistical-test, sensitivity, choke-verification and remediation tables was recomputed from the result files by independent code. No number differed.

### 4.4.2. Learning reproduction

A supplementary check re-ran 15 of the 615 runs with checkpoint recording. The runs were the first task of each profile, under the 3 manifests and Q seed 101. Results:
- all 15 reproduced the original Q SHA and the whole result row, with a largest metric difference of 0.0;
- recording 51 checkpoints per run did not change training, as proven by an on/off gate.

These runs are supplementary and are not added to the 615. The intermediate Q-tables of the original 615 C5 runs were not recorded, so no full learning trajectory of those runs is claimed; the checkpoint evidence consists of these 15 runs and the episode-50,000 gate of the T2 evaluation (Section 4.4.3).

### 4.4.3. Reproduction gate of the T2 evaluation

Before any T2 result was used, the gate of the T2 analysis plan (Section 3.11.3) was checked on all 615 identities, and all three checks passed:
- the T2 Q-table at episode 50,000 had the Q digest of the stored C5 row of the same identity (615/615). Both configurations therefore ran in the same training pipeline;
- DP, Dijkstra and Topology Greedy reproduced the stored values within 10⁻⁹ (615/615);
- no run had T2 > DP.

### 4.4.4. Invariants

The invariant Q ≤ DP held in every evaluated run: the 615 C5 runs, the 615 T2 runs, the 420 development runs, the 294 out-of-sample runs and all Demo jobs. In the T2 evaluation the largest value of T2 − DP was below 10⁻⁹.

## 4.5. Original C5 Study

### 4.5.1. Design

The registered study ran the frozen C5 configuration (Table 6) on 41 tasks, under 3 manifest seeds and 5 Q seeds each: 615 runs in total. For every run it evaluated exactly:
- the learned Q policy;
- the fixed Dijkstra plan;
- Topology Greedy;
- DP.

All 615 runs completed. The corrected results differ from the first publication only in the statistical unit. The tests now use the task, not the run; the run rows are unchanged.

### 4.5.2. Expected return per profile

Table 37: Mean expected return per profile, original C5 study (615 runs)

| Profile | Tasks / runs | C5 | DP | Dijkstra | Topology Greedy | C5 − Dijkstra | C5 − best baseline | DP − C5 |
|---|---|---|---|---|---|---|---|---|
| ACL | 10 / 150 | 73.6742 | 74.4321 | 63.0490 | 69.7480 | 10.6252 | 3.9261 | 0.7579 |
| KERBEROS | 10 / 150 | 35.8343 | 36.9104 | 36.9104 | 36.9104 | −1.0762 | −1.0762 | 1.0762 |
| GPO | 10 / 150 | 5.7559 | 6.7981 | 5.0610 | 5.0610 | 0.6949 | 0.6949 | 1.0422 |
| MIXED | 10 / 150 | 72.6474 | 74.2721 | 58.9154 | 68.5192 | 13.7320 | 4.1281 | 1.6247 |
| FULL | 1 / 15 | 70.7493 | 72.8454 | 55.3341 | 66.7093 | 15.4153 | 4.0400 | 2.0960 |
| All (secondary) | 41 / 615 | 47.5577 | 48.7066 | 41.3340 | 45.5877 | 6.2238 | 1.9700 | 1.1489 |

The design is balanced (3 × 5 runs per task), so run-weighted and task-weighted means coincide.

Figure 4.?ca plots the means of Table 37 for C5, DP, Dijkstra and Topology Greedy, together with T2 on the same identities (Section 4.6). Only methods of the registered comparison are shown: Topology Greedy is labeled historical because it is not part of the current four-method Demo contract, Myopic Greedy is not part of the 615-run comparison, and FULL has one task and is descriptive only. No interval is drawn because the source defines none for these means.

![Figure 4.?ca: Mean expected return by profile in the registered study (C5 and T2 on the same 615 identities; Dijkstra and the historical Topology Greedy baseline; DP optimum). FULL: n = 1, descriptive only](fig:qa_chart01_expected_return_by_profile)

Table 38: Probabilities of reaching the goal and of detection (det.) per profile, original C5 study; the DP columns refer to the return-optimal policy (Section 3.8.3)

| Profile | C5 P(goal) | C5 P(det.) | DP P(goal) | DP P(det.) | Dijkstra P(goal) | Dijkstra P(det.) | Topo. Greedy P(goal) | Topo. Greedy P(det.) |
|---|---|---|---|---|---|---|---|---|
| ACL | 0.8234 | 0.1298 | 0.8286 | 0.1271 | 0.7198 | 0.1423 | 0.7975 | 0.1592 |
| KERBEROS | 0.5201 | 0.2719 | 0.5256 | 0.2645 | 0.5256 | 0.2645 | 0.5256 | 0.2645 |
| GPO | 0.1810 | 0.1989 | 0.2000 | 0.2147 | 0.2502 | 0.3272 | 0.2502 | 0.3272 |
| MIXED | 0.8292 | 0.1587 | 0.8397 | 0.1512 | 0.6862 | 0.1574 | 0.8018 | 0.1901 |
| FULL | 0.8170 | 0.1712 | 0.8306 | 0.1632 | 0.6609 | 0.1780 | 0.7901 | 0.2036 |
| All | 0.5940 | 0.1894 | 0.6042 | 0.1887 | 0.5483 | 0.2218 | 0.5986 | 0.2345 |

### 4.5.3. Task-level outcomes

Table 39: Task-level win/draw/loss of C5; mean of 15 runs per task, tolerance 10⁻⁹

| Profile | vs Dijkstra W/D/L | vs Topology Greedy W/D/L | Tasks with C5 = DP |
|---|---|---|---|
| ACL | 10/0/0 | 8/0/2 | 1 |
| KERBEROS | 0/6/4 | 0/6/4 | 6 |
| GPO | 7/0/3 | 7/0/3 | 4 |
| MIXED | 10/0/0 | 7/0/3 | 0 |
| FULL | 1/0/0 | 1/0/0 | 0 |
| All 41 tasks | 28/6/7 | 23/6/12 | 11 |

Figure 11 shows the task-level differences C5 − Dijkstra by profile.

![Figure 11: Task-level C5 − Dijkstra in the original C5 study, by profile](fig:fig5_2_task_q_minus_dijkstra)

### 4.5.4. Interpretation

Four observations follow from Tables 37–39.

1. **Profiles with alternative routes favor Q.** In ACL, MIXED and FULL, the tasks contain alternative routes. The fixed plan corresponds to the shortest-path attacker assumed in AD edge-blocking studies [3], [5]. The learned policy reaches the goal more often than the fixed plan (ACL 0.823 vs 0.720; MIXED 0.829 vs 0.686) and wins every task against Dijkstra. Part of this gain reflects the execution rule of the baseline: after a failure the fixed plan stops, whereas the learned policy continues through another branch. Against Topology Greedy, which also continues after a failure, the gain is smaller (Table 39; Section 4.8.1). That difference shows what the learned policy adds beyond switching branches, such as choosing among branches by their estimated value and stopping when continuing is not worthwhile. The two causes were not separated experimentally.
2. **KERBEROS gives no advantage.** On KERBEROS tasks, Dijkstra and Topology Greedy coincide with DP: there is effectively one optimal route. Q can only match it, which it does on 6 tasks. On the other 4 tasks it stays below the optimum, giving a mean of −1.08. Because the exact model has one optimal route on these tasks, the loss reflects estimation error in the learned values; T2 reduces it to −0.093 (Section 4.6). This is an unfavourable result for C5 and is reported as such.
3. **GPO tasks have low value.** GPO tasks are long and risky; DP itself has a mean value of only 6.80. Q’s mean is higher than Dijkstra’s (5.76 vs 5.06), yet Q has a *lower* P(goal) (0.181 vs 0.250) and a much lower P(detected) (0.199 vs 0.327). The learned policy often stops early instead of attempting a risky chain, which is the behavior DP also shows (P(goal) 0.200, P(detected) 0.215).
4. **The learned policy never exceeds the optimum.** DP − Q is positive in every profile (mean 1.149). The learned policy stays below the exact optimum, as it must. It reaches the optimum on 11 of 41 tasks, where "reaches" means that the task mean of the 15 runs equals DP within 10⁻⁹.

## 4.6. Supplementary Paired Evaluation of T2 on the Same 615 Identities

T2 (Section 3.7.7) was evaluated on exactly the same 615 identities: the same tasks, manifests, Q seeds, environment, exact evaluator and greedy inference as C5. The analysis plan was written on 2026-11-14 before the first T2 run on these tasks (plan digest in Appendix A). The 41 tasks were not used to develop T2, which was selected on the 21 disjoint development tasks. However, they belong to the same graph, so this is a paired evaluation, not an external holdout.

The reproduction gate passed on all 615 identities (Section 4.4.3).

Table 5.?t: Mean expected return per profile of C5 and T2 on the 615 identities, with the reference methods

| Profile | C5 | T2 | DP | Dijkstra | Topology Greedy | T2 − Dijkstra | T2 − best baseline | T2 − C5 | DP − T2 |
|---|---|---|---|---|---|---|---|---|---|
| ACL | 73.674 | 74.152 | 74.432 | 63.049 | 69.748 | 11.103 | 4.404 | 0.478 | 0.280 |
| KERBEROS | 35.834 | 36.817 | 36.910 | 36.910 | 36.910 | −0.093 | −0.093 | 0.983 | 0.093 |
| GPO | 5.756 | 6.619 | 6.798 | 5.061 | 5.061 | 1.558 | 1.558 | 0.863 | 0.180 |
| MIXED | 72.647 | 74.080 | 74.272 | 58.915 | 68.519 | 15.164 | 5.560 | 1.432 | 0.192 |
| FULL | 70.749 | 72.543 | 72.845 | 55.334 | 66.709 | 17.209 | 5.834 | 1.794 | 0.302 |
| All 41 tasks | 47.558 | 48.518 | 48.707 | 41.334 | 45.588 | 7.184 | 2.930 | 0.960 | 0.189 |

Table 5.?u: T2 on the 615 identities: task-level W/D/L (tolerance 10⁻⁹), P(goal), P(detected) and unseen-state fallback

| Profile | vs Dijkstra W/D/L | vs best baseline W/D/L | vs C5 W/D/L | Tasks with T2 = DP | P(goal) | P(det.) | Fallback median / max |
|---|---|---|---|---|---|---|---|
| ACL | 10/0/0 | 8/1/1 | 9/1/0 | 4 | 0.8265 | 0.1271 | 0.000 / 0.257 |
| KERBEROS | 0/8/2 | 0/8/2 | 4/6/0 | 8 | 0.5252 | 0.2651 | 0.000 / 0.136 |
| GPO | 10/0/0 | 10/0/0 | 6/4/0 | 7 | 0.1974 | 0.2129 | 0.000 / 0.050 |
| MIXED | 10/0/0 | 9/0/1 | 10/0/0 | 0 | 0.8377 | 0.1508 | 0.081 / 0.381 |
| FULL | 1/0/0 | 1/0/0 | 1/0/0 | 0 | 0.8273 | 0.1623 | 0.226 / 0.433 |
| All 41 tasks | 31/8/2 | 28/9/4 | 30/11/0 | 19 | 0.6023 | 0.1883 | 0.000 / 0.433 |

At the task level, T2 is at least as good as C5 on every one of the 41 tasks: 30 wins, 11 draws and 0 losses. These counts compare task means of the 15 paired runs with tolerance 10⁻⁹; they do not mean that T2 is better in every run. T2 reduces the mean distance to the optimum from 1.149 to 0.189. Its task mean equals DP within 10⁻⁹ on 19 of 41 tasks, against 11 for C5. The largest gains are on MIXED and FULL, the profiles where the seed variability of C5 is largest (Table 4.?s).
- **GPO.** T2 is above Dijkstra on all 10 tasks, against 7 of 10 for C5.
- **KERBEROS.** T2 is still slightly below the single optimal route on 2 tasks (−0.093 on average, against −1.076 for C5).
- **Initial STOP.** In 51 GPO runs T2 chooses STOP at the initial state. In 50 of them DP's value is 0, so stopping is optimal. In one run DP's value is 4.188, so stopping loses that value.
- **Fallback.** The unseen-state fallback rate of T2 stays low on the single-chain profiles but reaches 0.381 (MIXED) and 0.433 (FULL) in single runs of the largest tasks. These are the maximum per-run rates over the 615 runs. They are counted over decision states (Section 3.7.6) and are not comparable with the 10.7% of the readiness check, which was measured on a different file.

Figure 4.?ce, Figure 4.?cb and Figure 4.?cd show the three task-level comparisons of T2 with C5: the win/draw/loss counts, the mean DP gap per profile and the number of tasks whose mean equals the DP optimum.

![Figure 4.?ce: T2 versus C5 at the task level: wins, draws and losses (tolerance 10⁻⁹)](fig:qa_chart05_t2_vs_c5_wdl)

![Figure 4.?cb: Mean DP gap of C5 and T2 by profile and over all 41 tasks (lower is better)](fig:qa_chart02_dp_gap)

![Figure 4.?cd: Number of tasks whose mean equals the DP optimum (tolerance 10⁻⁹), C5 versus T2](fig:qa_chart04_tasks_equal_to_dp)

**What the comparison measures.** C5 trains for 50,000 episodes and T2 for 200,000. The difference between them therefore combines the effect of the second, smaller step-size phase with the effect of four times more training.

The development rounds give partial, descriptive evidence on the two effects (Table 41). On the 21 development tasks:
- C5 trained for 200,000 episodes (K2) reached a mean DP − Q of 1.279;
- K1 trained for 200,000 episodes (K3) reached 0.447;
- T2 reached 0.416.

More episodes alone therefore did not reach the T2 gap there. However, this is development evidence on other tasks, and the two effects were not separated on the registered identities. The sensitivity analyses (Section 4.11) were run with C5 only and are not transferred to T2.

## 4.7. Training Diagnostics and Stability

### 4.7.1. Seed variability on the 615 identities

Table 4.?s compares the variability of C5 and T2 across the 5 Q seeds. For each of the 123 task–manifest cells, it uses the population standard deviation of the exact return over the 5 seeds.

Table 4.?s: Seed variability of C5 and T2: standard deviation of the exact return over 5 Q seeds per task–manifest cell (123 cells)

| Profile | Cells | C5 mean SD | T2 mean SD | C5 median SD | T2 median SD | C5 max SD | T2 max SD | Cells with SD 0 (C5 / T2) |
|---|---|---|---|---|---|---|---|---|
| ACL | 30 | 0.600 | 0.162 | 0.198 | 0.000 | 3.585 | 1.360 | 10 / 18 |
| KERBEROS | 30 | 1.187 | 0.160 | 0.000 | 0.000 | 5.658 | 1.921 | 21 / 27 |
| GPO | 30 | 0.751 | 0.249 | 0.000 | 0.000 | 4.165 | 2.851 | 19 / 26 |
| MIXED | 30 | 1.516 | 0.181 | 0.825 | 0.127 | 6.969 | 0.886 | 0 / 0 |
| FULL | 3 | 2.115 | 0.135 | 1.974 | 0.059 | 4.196 | 0.303 | 0 / 0 |
| All | 123 | 1.040 | 0.187 | 0.338 | 0.000 | 6.969 | 2.851 | 50 / 71 |

The comparison cell by cell:
- the T2 deviation is lower than the C5 deviation in 63 of the 123 cells, equal in 51 and higher in 9;
- the mean deviation falls from 1.040 to 0.187.

On these identities, T2 is therefore less variable across seeds than C5 (Figure 4.?cc): the mean seed standard deviation is 1.040109 for C5 and 0.186833 for T2. The same caveat as in Section 4.6 applies: the two configurations also differ in training budget.

![Figure 4.?cc: Mean standard deviation of the learned return across the five seeds, C5 versus T2](fig:qa_chart03_seed_variability)

### 4.7.2. Development rounds and the T2 release

The C5 policy of the registered study was unstable on some Demo tasks: on Demo2 its job returned 13.88 while DP was 27.39. A technical-closure round found no implementation bug. Its diagnosis pointed to estimation variance under the step size 0.5/√n, a schedule that does not satisfy the square-summability condition of the classical convergence theorem [10], [12] (Section 3.7.5). The diagnosis identified the step size as an important factor; it did not isolate it from other factors. Three pre-registered development rounds on 21 development tasks, an out-of-sample (OOS) check on 49 further tasks of the same graph and a Demo-readiness check then searched for a more stable schedule. Their details are in Appendix B.

Table 47 summarizes the pre-registered rounds that led to the current policy. Each plan’s digest was recorded before its first run according to the project records, and every outcome is reported as it was recorded.

Table 47: Pre-registered rounds and their recorded outcomes

| Round | Runs | Recorded outcome |
|---|---|---|
| K round (K0–K3) | 21 tasks × 5 seeds × 4 candidates = 420 | K1 frozen, development only; K2 and K3 failed the runtime gate G9 |
| K4 hybrid (A, B, C) | 525 (incl. controls) | NO_HYBRID_PROMOTION: G1, G2, G4, G5, G6, G8 failed |
| T2 Staged | 105 new runs (controls reused) | NO_STAGED_PROMOTION: G5 failed (13.2802 < 13.2923) |
| T2 OOS validation | 49 tasks × 3 seeds = 147 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT: V1, V7 failed |
| Demo readiness | 3 Demo jobs | T2_DEMO_DEPLOYMENT_FAILED: D4 failed on VerifiedChoke v2 |
| Release decision (post-hoc, not pre-registered) | regression only (3 Demo jobs, Q digest locked) | T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION |

The main development numbers are non-confirmatory, because the 21 tasks were used to choose the policy.
- **Development.** T2 Staged had the lowest mean DP − Q (0.416, against 1.523 for C5) and the lowest median seed standard deviation (0.037, against 0.319) of all candidates (Table 41 in Appendix B). It nevertheless failed gate G5, by 0.012 on the median task.
- **OOS check.** T2 was above Dijkstra on 49 of 49 tasks. V1 failed by construction (no external holdout), and V7 failed because 42 of the 49 tasks are single-route Kerberoast tasks with d* = 3, on 34 of which Myopic Greedy already equals DP.
- **Demo readiness (one Demo file only).** T2 failed condition D4 on the VerifiedChoke v2 file: it met states without a Q row in 6 of its 56 evaluated decisions (10.7%), against 3 of 42 (7.1%) for the C5 job on the same file. These two counts belong to that Demo-readiness context; a corresponding fallback figure for the registered C5 study is unavailable.

**Post-hoc release decision.** After all of these results were known, the project owner released T2 for new Demo jobs in a recorded decision. The stated reasons were that T2 was above Dijkstra on the three Demo files of the readiness check, never chose STOP at the initial state, respected Q ≤ DP and left the graph and the verified chokes unchanged. The decision record states that the release is an engineering, post-hoc decision, not confirmatory evidence and not a claim that T2 always wins. It does not replace the failed outcomes G5, V1/V7 and D4, and it publishes the 10.7% unseen-state fallback as a known limitation. A rollback rule returns production to C5 if the 200k wiring, the cache separation, the Q SHA reproduction or integrity fails; none of these failed. The results of the original study (Section 4.5) use C5; T2 was evaluated on the same identities only afterwards (Section 4.6).

### 4.7.3. Learning checkpoints

Learning is reported as the exact return of the greedy policy at checkpoints, not as the noisy training reward of individual episodes. Three kinds of checkpoint evidence exist:
- the 15 supplementary reproduction runs, with 51 checkpoints each (Section 4.4.2);
- the episode-50,000 digest gate of the 615 T2 runs, which passed on 615/615 identities (Section 4.4.3);
- the checkpoints of the Demo jobs; on Demo2, for example, the checkpoint returns of the T2 job are not monotone during the first phase (Section 4.12.2).

The development checkpoint records are summarized in Appendix B. No curve is drawn for the original 615 C5 runs, whose intermediate Q-tables were not recorded.

## 4.8. Statistical Results

The procedures follow Table 3.?st: exact sign-flip permutation tests at the task level, Holm-adjusted over the four profiles with 10 tasks, with 95% t-intervals. Wilcoxon p-values are secondary statistics. FULL has one task and is not tested.

### 4.8.1. C5: primary test against the best baseline

Table 59: C5 − best baseline per profile, task level (primary test of the V4 plan)

| Profile | Tasks (non-zero) | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p (secondary) |
|---|---|---|---|---|---|---|---|
| ACL | 10 (10) | 3.926 | 1.508 | [0.471, 7.381] | 0.0215 | 0.0859 | 0.0273 |
| KERBEROS | 10 (4) | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 10 (10) | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10 (10) | 4.128 | 4.580 | [0.691, 7.566] | 0.0352 | 0.105 | 0.0645 |
| FULL | 1 | 4.040 | – | – | not tested (one task) | – | – |

The primary family has four profiles. **After Holm correction [21] no profile has p < 0.05.** ACL and MIXED have unadjusted permutation p-values below 0.05 and t-intervals above zero, but these do not survive the correction.

The earlier run-level analysis treated the 150 runs of a profile as independent pairs. It produced p-values as small as 10⁻¹⁰, which are not valid and are no longer reported. With 10 tasks per profile the study has little power. It supports a *descriptive* statement: Q gained on the multi-route profiles and lost on KERBEROS. It does not support a confirmed population-level superiority over the best baseline.

### 4.8.2. C5: test against the proposal benchmark

**Test against the proposal benchmark.** The registered capstone proposal names Dijkstra as the benchmark. The V4 statistical plan, written later, chose the stricter best baseline as its primary comparator. The same task-level procedure was therefore also applied to Q − Dijkstra, on the same 615 registered rows. This test was added after the V4 plan and after the results were known, so it is reported next to the primary test and does not replace it.

Table 5.?d: C5 − Dijkstra per profile, task level (benchmark of the registered proposal; added after the V4 plan)

| Profile | Tasks W/D/L | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p (secondary) |
|---|---|---|---|---|---|---|---|
| ACL | 10/0/0 | 10.625 | 10.386 | [5.138, 16.113] | 0.00195 | **0.0078** | 0.00195 |
| KERBEROS | 0/6/4 | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 7/0/3 | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10/0/0 | 13.732 | 14.067 | [8.782, 18.682] | 0.00195 | **0.0078** | 0.00195 |

Against Dijkstra, Q is above the fixed plan on all 10 tasks of ACL and of MIXED. With 10 tasks, 0.00195 = 2/1,024 is the smallest p-value the exact test can give, and the Holm-adjusted p-value is 0.0078 for both profiles. On GPO the difference is not significant, and on KERBEROS Q is lower. The two tests therefore answer different questions:
- **against the proposal benchmark (Dijkstra),** the advantage of Q on ACL and MIXED is statistically significant;
- **against the better of two baselines (primary V4 test),** it is not, because Topology Greedy also re-plans after a failure.

### 4.8.3. T2 on the same identities

**C5 and T2 on the same identities.** The same task-level procedure was applied to T2, following the T2 analysis plan (Section 3.11.3). It covers three comparison families, each Holm-adjusted over the four profiles with 10 tasks.

Table 5.?v: T2 per profile, task level; mean difference, 95% t-interval and Holm-adjusted permutation p for each comparison family

| Profile | T2 − Dijkstra | Holm p | T2 − best baseline | Holm p | T2 − C5 | Holm p |
|---|---|---|---|---|---|---|
| ACL | 11.103 [5.613, 16.594] | **0.0078** | 4.404 [1.026, 7.783] | **0.0156** | 0.478 [0.204, 0.752] | **0.0117** |
| KERBEROS | −0.093 [−0.240, 0.054] | 0.500 | −0.093 [−0.240, 0.054] | 0.500 | 0.983 [−0.163, 2.129] | 0.125 |
| GPO | 1.558 [0.700, 2.415] | **0.0078** | 1.558 [0.700, 2.415] | **0.0078** | 0.863 [0.202, 1.523] | 0.0625 |
| MIXED | 15.164 [10.463, 19.866] | **0.0078** | 5.560 [2.497, 8.624] | **0.0117** | 1.432 [0.763, 2.102] | **0.0078** |

With T2, the advantage over the proposal benchmark Dijkstra is significant on ACL, GPO and MIXED. The advantage over the best baseline, the stricter comparison in which C5 had no significant profile, is also significant on these three profiles. T2 is significantly above C5 on ACL and MIXED. On GPO, T2 − C5 has an unadjusted p of 0.031 and a Holm-adjusted p of 0.0625, so it is not significant at the 0.05 level. KERBEROS shows no significant difference from either baseline, as expected for single-route tasks. FULL has one task and is descriptive only. The exact Wilcoxon p-values stored with these tests are supplementary statistics; they are listed in Appendix C and are not used for any decision.

### 4.8.4. Development and out-of-sample statistics (descriptive)

**Development evidence.** On the 21 development tasks, K1 had:
- a bootstrap 95% CI of the mean Q − Dijkstra of [8.43, 15.96] (K0: [7.61, 15.08]);
- a one-sided Wilcoxon p of 9.5 × 10⁻⁷.

**OOS evidence.** On the 49 OOS tasks, T2 had a bootstrap 95% CI of the mean Q − Dijkstra of [6.808, 11.400] (10,000 resamples, seed 20261110) and an exact one-sided Wilcoxon p below 10⁻¹⁵.

These statistics are descriptive. The development tasks were used for selection, and the OOS tasks share the graph with them, so these p-values are not evidence of external validity.

## 4.9. Choke-Point Results

### 4.9.1. Verification over the 41 registered tasks

The verification contract was applied to all 41 registered tasks without training: the registered Q remediation sets were taken from the rows with seeds 101–105.

Table 62: Verified-choke results on the 41 registered tasks

| Profile | Tasks | Candidates | Tasks with a single-edge choke | Verified chokes | Minimal cut sets (size 2) |
|---|---|---|---|---|---|
| ACL | 10 | 100 | 7 | 7 | 7 |
| KERBEROS | 10 | 40 | 10 | 30 | 0 |
| GPO | 10 | 38 | 10 | 30 | 0 |
| MIXED | 10 | 101 | 0 | 0 | 10 |
| FULL | 1 | 11 | 0 | 0 | 1 |
| Total | 41 | 290 | 27 | 67 | 18 |

**Coverage and proofs:**
- 290/290 eligible edges were checked, with 0 excluded and 0 inconclusive;
- all 67 chokes and all 18 cut sets carry a full-model fixed-point proof;
- 0 chokes rely on the slice alone and 0 hit the state limit;
- 41/41 tasks have complete coverage;
- the remediation sets carry 243 fixed-point proofs of unreachability and 126 replayed bypasses.

The pattern follows the task structure:
- KERBEROS and GPO tasks are essentially single chains, so every task has single-edge chokes (three per task on average).
- MIXED and FULL tasks offer alternative technique families, so no single edge is necessary. Their defence requires a cut set.

The same contract was applied to the two Demo jobs. All eligible candidates were checked (Demo1 5/5, Demo2 7/7), with 18 and 25 counterfactuals and runtimes of 1.0 and 1.5 s. The verification found 2 verified chokes on each Demo, 3 and 5 high-impact edges, no hotspot-only edge, and 2 and 1 minimal cut sets of size 2, with no inconclusive verdict.

On every Demo the search was exhaustive for single edges and for pairs of non-choke candidates, and no verdict was inconclusive. The supporting relations, mostly MemberOf facts of the snapshot, were excluded from the candidates by rule: 102 on Demo1 and 103 on Demo2. Their effect is reported separately as supporting bottleneck relations.

**Per-task counts and distinct edges.** The 67 chokes and 18 cut sets are counted per task (Section 3.10.5). Several tasks share the same edge, for example the entry accounts of one profile that use the same final privilege. After removing duplicates:
- the 67 per-task chokes are **14 distinct edges**: 10 KERBEROAST, 2 ADD_MEMBER, 1 GRANT_RIGHT and 1 SESSION_CREDENTIAL_ACCESS edges;
- by profile, ACL has 7 chokes on 1 distinct edge, KERBEROS 30 on 12, and GPO 30 on 3;
- one ADD_MEMBER edge into Domain Admins is a choke in 20 tasks;
- the 18 cut sets lie in 18 tasks and are 18 distinct edge pairs, involving 26 distinct edges.

All 67 chokes and 18 cut sets were proven by the fixed point, which holds for every horizon; none relied on the bounded search within H = 8.

### 4.9.2. Hotspots versus chokes

The proposal of this project defined choke points as edges that *recur* across high-value paths. On the 41 registered tasks this definition was measured directly, using the exact occupancy of each edge under the DP-optimal attacker (the highest-value policy) from the locked verification results. In each task exactly one edge is attempted in every episode, the first action of the optimal plan, but it is a verified choke in only 10 of the 41 tasks. In the 27 tasks that have a verified choke, the most-used edge is that choke in 10 tasks. In the 14 tasks without one, the most-used edge is always a high-impact edge with a bypass. Conversely, every one of the 67 verified chokes is attempted by the optimal attacker, with an occupancy of at least 0.30. Recurrence therefore finds the necessary edges among the used ones, but on its own it also selects edges that are not necessary. Fixed Dijkstra and Topology Greedy give the same counts.

The Demos give concrete counter-examples to “frequently used means critical”:
- In Demo1 and Demo2, the edge with occupancy 1.0 for every method is a high-impact edge with a bypass, not a choke.
- In the 41 registered tasks, the most-used edge of the optimal attacker is a verified choke in only 10 tasks (above).

Conversely, every verified choke in the Demos has a high occupancy (0.66–0.92), because every successful attack must pass through it.

Occupancy is therefore useful for *ranking* candidates for verification, but only the counterfactual proof establishes a choke. Figure 4.?hc shows the distinction on a conceptual example without measured values: an edge with high occupancy that has a bypass, and an edge on every route whose removal alone makes the target unreachable.

![Figure 4.?hc: Policy hotspot versus verified choke (conceptual example; no measured values)](fig:qa_fig09_hotspot_vs_choke)

### 4.9.3. Node-level chokes and the technique risk matrix

This supplementary analysis answers two items of the proposal on the 41 registered tasks: node-level chokes, and a quantitative risk matrix of the misconfigurations. Its method was written down before it was computed (plan digest in Appendix A). It uses only the registered model and verifier, with no new probability, weight or threshold, and it is descriptive. Before any result was used, all 67 verified chokes were re-proven with the same verifier and the baseline P(goal) of every task matched the locked value.

**Node-level chokes.** 129 nodes that are the target of at least one modeled action were tested, excluding the goal group and the entry. 47 are verified node chokes: 27 users, 10 computers and 10 GPOs. By profile: ACL 7 of 36, KERBEROS 10 of 16, GPO 30 of 33, MIXED 0 of 40 and FULL 0 of 4. 27 of them have no single incoming action that is itself a choke, so they add information to the edge view: the remediation removes every privilege over that object. However, all node chokes lie in the same 27 tasks that already have a single-edge choke. In the 14 multi-route tasks, neither one edge nor one node separates the attacker from the goal, and only cut sets do (Section 4.9.1).

**Technique risk matrix.** Table 5.?r groups the actions of the 41 tasks by type. Likelihood is measured as the expected number of attempts of the technique by the DP-optimal attacker. Impact is measured as the mean reduction of the attacker’s P(goal) when every action of that type is blocked in a task (verified counterfactual). The mean p_s and p_d are the registered simulation draws. They are similar across types because they come from one uniform range, so the differences in the matrix come from the structure of the tasks, not from the probabilities. Figure 5.?r plots likelihood against impact.

Table 5.?r: Technique risk matrix on the 41 registered tasks (manifest 20261104 for attempts and impact; p_s and p_d averaged over the 3 manifests)

| Action type | Tasks | Mean p_s | Mean p_d | DP attempts | ΔP(goal) if blocked | Tasks unreachable if blocked | Verified chokes |
|---|---|---|---|---|---|---|---|
| ADD_MEMBER | 41 | 0.821 | 0.100 | 0.737 | 0.559* | 27 | 27 |
| CONTROL_OBJECT | 21 | 0.826 | 0.089 | 1.030 | 0.449 | 7 | 0 |
| KERBEROAST | 21 | 0.789 | 0.109 | 0.514 | 0.312 | 10 | 10 |
| GRANT_RIGHT | 36 | 0.819 | 0.112 | 0.334 | 0.268 | 20 | 20 |
| CONTROL_GPO | 21 | 0.810 | 0.090 | 0.479 | 0.135 | 10 | 0 |
| GPO_APPLY_HOST | 21 | 0.735 | 0.101 | 0.312 | 0.135 | 10 | 0 |
| MODIFY_GPO | 21 | 0.777 | 0.064 | 0.399 | 0.135 | 10 | 0 |
| SESSION_CREDENTIAL_ACCESS | 24 | 0.782 | 0.108 | 0.200 | 0.121 | 10 | 10 |
| ADMIN_ACCESS | 3 | 0.798 | 0.090 | 0.041 | 0.026 | 0 | 0 |
| TAKE_OWNERSHIP | 3 | 0.764 | 0.111 | 0.000 | 0.000 | 0 | 0 |

Note on the asterisk: blocking all ADD_MEMBER actions was inconclusive in 14 tasks. In those tasks the sliced and the full model disagree, or the full-model state limit was reached. The mean is over the other tasks, and no verdict is claimed for them.

![Figure 5.?r: Technique risk matrix on the 41 registered tasks: expected attempts by the DP-optimal attacker against the reduction of P(goal) when the technique is blocked](fig:fig5_8_technique_risk)

Group membership changes (ADD_MEMBER) and account control (CONTROL_OBJECT) have both the highest likelihood and the highest impact. Kerberoasting and ACL rights (GRANT_RIGHT) follow. Session credential access has a lower mean impact (0.121), yet it contains verified chokes in 10 tasks: its impact is concentrated in the tasks where every route needs that session. For a defender, the matrix ranks *which kinds* of misconfiguration to audit first. The verified chokes and cut sets say *which instances* to remove.

## 4.10. Remediation Before–After Results

The remediation results belong to the original C5 study. The Q policies are the five C5 seeds, and the other methods are DP, Dijkstra, Topology Greedy and Myopic Greedy. They were not re-measured for T2. Over the 41 tasks, the top-3 remediation set of every method is effective on exactly 27 tasks: those with a single-edge choke. This holds for each of the five registered Q seeds and for Dijkstra, Topology Greedy, Myopic Greedy and DP. No remediation set is minimal, because each contains redundant edges besides the choke. On the 14 tasks without a single-edge choke, no method’s top-3 set is effective.

Table 64: Mean effect of removing each method’s top-3 edges, original C5 study (615 runs); ΔP(goal) is the change in the goal-reaching probability of the return-optimal policy

| Method | Mean ΔV | Mean ΔP(goal) | Mean ΔP(detected) | Goal still reachable | Mean alternative-edge coverage |
|---|---|---|---|---|---|
| Q (C5) | 42.107 | 0.4809 | −0.0940 | 34.0% | 0.795 |
| DP | 42.752 | 0.4854 | −0.0914 | 34.1% | 0.834 |
| Dijkstra | 34.767 | 0.4084 | −0.0950 | 34.1% | 0.736 |
| Topology Greedy | 40.796 | 0.4658 | −0.0915 | 34.1% | 0.807 |

Before removal, the return-optimal policy reaches the goal with probability 0.6042 on average. After removing the C5 policy’s top-3 edges, this probability falls by 0.4809 on average, about 80% of the starting value. This is close to removing DP’s edges (0.4854) and larger than removing Dijkstra’s (0.4084).

The comparison measures *which edges each policy uses*. It does not validate the edges as chokes; that is the job of the verification in Section 4.9.1.

## 4.11. Sensitivity Analyses

The base range of the failure and detection probabilities, U(0, 0.2), is the independent setting of [4], and the base reward weights follow [13]. Two supplementary checks re-ran the same 15 identities as the learning reproduction under changed assumptions and compared signs only (Table 61). They used C5 only (50,000 episodes); T2 was not run under these regimes. The two checks varied:
- the **p_f/p_d range**, narrow [0, 0.1] and wide [0, 0.3];
- the **reward weights**, detection −25 or −100, or step −5, one at a time.

Table 61 gives the underlying values. The base column is the registered result of the same 15 identities: the first task of each profile, 3 manifests, Q seed 101. It is therefore not the profile mean of Table 37.

Table 61: C5 − Dijkstra / DP − C5 per regime for the 15 sensitivity identities; mean over 3 manifests

| Profile | Base | p_f/p_d narrow | p_f/p_d wide | Detection −25 | Detection −100 | Step −5 |
|---|---|---|---|---|---|---|
| ACL | 6.689 / 0.292 | 2.552 / 1.743 | 7.646 / 0.617 | 5.887 / 1.128 | 6.910 / 0.000 | 6.267 / 0.000 |
| KERBEROS | 0.000 / 0.000 | 0.000 / 0.000 | 1.548 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| GPO | −1.784 / 2.478 | −1.272 / 1.272 | 12.299 / 0.000 | −1.936 / 1.936 | 13.353 / 0.000 | 10.583 / 0.000 |
| MIXED | 4.878 / 1.142 | 3.351 / 1.524 | 3.503 / 0.874 | 5.732 / 1.200 | 2.392 / 1.881 | 3.342 / 1.578 |
| FULL | 16.835 / 0.676 | 8.998 / 1.400 | 19.546 / 2.044 | 15.829 / 1.313 | 15.790 / 2.520 | 15.889 / 0.886 |

The advantage of C5 over the fixed plan on ACL, MIXED and FULL keeps its sign in every regime. KERBEROS stays at zero except in the wide p_f/p_d regime (positive). GPO is negative in the base, narrow and detection −25 regimes and positive in the wide, detection −100 and step −5 regimes.

The GPO sign flips in the wide regime and under the stronger penalties. There, every method except STOP has a negative value. DP and Q choose to stop (value 0), while the fixed plan continues and loses. In other words, the GPO comparison is driven by whether attacking is worthwhile at all.

The reward weights are a simulation choice following [13]. These checks show which conclusions depend on that choice.

## 4.12. Engineering Demo and System Validation

The Demo jobs illustrate the application on the three lab collections. They use T2 for 200,000 episodes with Q seed 1 and manifest 20261104, and are not population evidence (Section 3.1). Each deep-analysis result applies to one entry → target pair.

**Overview of Demo1 and Demo2.** Under the default budgets the overview completed with full coverage on both collections:
- **Demo1:** 34 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 5 were verified; all 5 have a single-edge choke. The HasSession edge RLAD-WIN02 → RLD1.DA is a choke of all 5 pairs and is therefore labeled a common blocker in scope. The AdminTo edge GG_RLD1_W02_ADM → RLAD-WIN02 is a choke of 3 of the 5 pairs. The run took 0.7 s.
- **Demo2:** 35 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 6 were verified. The HasSession edge RLAD-WIN02 → RLD2.DA blocks all 6 pairs. The AdminTo edge GG_RLD2_W02_ADM → RLAD-WIN02 blocks 4 pairs, and the GenericAll edge RLD2.OPS → RLD2.SVC blocks 1 pair. The run took 4.2 s.

For the pairs RLD1.ENTRY and RLD2.ENTRY, the overview reports the same 2 chokes and the same 2 and 1 minimal cut sets as the analysis jobs below. On both collections planner v2 produced a complete scope plan with one primary choke representative and no bypass control, because every verified pair has a single-edge choke. On Demo1, the primary is RLD1.ENTRY → Domain Admins, whose 2 chokes represent both remediation groups and affect 5 distinct pairs (8 choke–pair proof incidences). On Demo2, the primary is RLD2.OPS → Domain Admins, whose 3 chokes represent all 3 groups and affect 6 distinct pairs (11 incidences).

### 4.12.1. Demo1

Demo1 is the domain AD.RLADPATH.COM with entry RLD1.ENTRY and target Domain Admins. The job was created during the release tests, when selector v2 still suggested the task; planner v2 now selects the same pair as the primary choke representative of Demo1 (above). Its characteristics:
- d* = 3 and 5 modeled actions;
- 4 MemberOf context edges;
- profile FULL_PROFILE, H = 8, manifest seed 20261104, Q seed 1.

The job trained T2 for 200,000 episodes. It took 222.3 s in the readiness run and 175.5 s in the clean-room run.

Table 49: Demo1, exact metrics of the four methods in the T2 job

| Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 56.4938 | 0.7160 | 0.2430 | 2.954 | 0.0411 |
| Dijkstra | 50.3272 | 0.6169 | 0.1795 | 2.392 | 0.2035 |
| Myopic Greedy | 56.4031 | 0.7160 | 0.2446 | 2.965 | 0.0395 |
| DP | 56.4938 | 0.7160 | 0.2430 | 2.954 | 0.0411 |

Q equals DP exactly (DP − Q = 0). It also equals the C5 result: the T2 checkpoint at 50,000 episodes has the same Q digest as the C5 job (digests in Appendix A). The gain over Dijkstra is +6.1666. The policy:
- reaches the goal more often (0.716 vs 0.617);
- accepts a higher detection probability (0.243 vs 0.180) and more actions;
- stops much less often (0.041 vs 0.204), because it continues through the alternative branch after a failure instead of stopping.

Myopic Greedy, which exploits only the immediate expected reward [10], is only 0.091 below DP: on this small task the one-step choice is nearly optimal.

The coverage diagnostics show a fully explored task:
- 36 reachable decision states, all visited;
- 70/70 valid state–action pairs visited;
- 0 unseen-state fallbacks in 13 evaluated decisions;
- a minimum Q margin of 7.03 at decision points.

Training episodes ended as follows: goal 45,435, detection 35,638, STOP 118,927.

The Q diagnostics record every decision state that the greedy T2 policy reaches in exact evaluation, together with the learned Q-values; Table 50 in Appendix B lists them for Demo1. They make the adaptive behavior concrete.

**The primary route.** The policy starts with the most valuable route through RLD1.SVC.

**After the first action fails** (reach probability 0.197), the fixed Dijkstra plan would stop. The learned policy instead takes the bypass through RLAD-WIN01 and RLD1.OPS, which rejoins the primary route at RLAD-WIN02.

**In rare deep states** where the remaining options are worth less than zero, it stops (Q of the alternative −10.77 and −7.03).

This branching behavior is the source of the +6.17 gain over Dijkstra on this Demo. The minimum Q margin at the decision points is 7.03, and no decision is a tie.

Table 51: Demo1, verification of all 5 candidate edges

| Edge (source → target) | Relation | Class | ΔP(goal) | ΔV | Reachable after | Occupancy Q / Dijkstra |
|---|---|---|---|---|---|---|
| RLAD-WIN02 → RLD1.DA | HasSession | verified choke | 0.7160 | 56.4938 | no (fixed point) | 0.764 / 0.658 |
| GG_RLD1_W02_ADM → RLAD-WIN02 | AdminTo | verified choke | 0.7160 | 56.4938 | no (fixed point) | 0.851 / 0.733 |
| RLD1.ENTRY → RLD1.SVC | GenericAll | high impact | 0.2127 | 25.1523 | yes, d* 3 → 4 | 1.000 / 1.000 |
| GG_RLD1_W01_ADM → RLAD-WIN01 | AdminTo | high impact | 0.0990 | 6.1666 | yes | 0.197 / 0.000 |
| RLAD-WIN01 → RLD1.OPS | HasSession | high impact | 0.0990 | 6.1666 | yes | 0.142 / 0.000 |

The verification is complete: 5/5 eligible edges, 0 inconclusive, 18 counterfactuals, 1.0 s. It found two verified chokes, both proven unreachable by the full-model fixed point, and two minimal cut sets of size 2 that pair the bypass edges with RLD1.ENTRY → RLD1.SVC.

The example shows why occupancy is not a choke criterion. The edge used most by every method, RLD1.ENTRY → RLD1.SVC with occupancy 1.0, is *not* a choke: removing it leaves the bypass through RLAD-WIN01 and RLD1.OPS. All four remediation sets contain the AdminTo choke and are effective; their minimal subset is that single edge.

The supporting relation RLD1.DA → Domain Admins (MemberOf) lies on every witness, and removing it would cut the goal. It is reported as a supporting bottleneck relation, never as an action choke.

Figure 4.?cf illustrates the two kinds of verdict on the Demo1 graph, with the values of Table 51: (A) the original task, (B) the verified AdminTo choke removed alone, and (C) the most-used GenericAll edge, a policy hotspot, removed alone. Blocking the AdminTo choke alone in a fresh copy of the model makes Domain Admins unreachable within H = 8, whereas blocking the most-used edge leaves the replayed bypass.

![Figure 4.?cf: Single-edge counterfactuals on Demo1: verified choke versus policy hotspot](fig:fig5_6_counterfactual|5.6)

### 4.12.2. Demo2

Demo2 has entry RLD2.ENTRY, d* = 3, 7 modeled actions and 4 MemberOf context edges. The pair was chosen by selector v2 before the planner existed; planner v2 selects RLD2.OPS as the primary representative of Demo2 (above). The T2 job took 60.9 s.

Table 52: Demo2, exact metrics of the four methods in the T2 job

| Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 27.2155 | 0.4802 | 0.3579 | 2.910 | 0.1618 |
| Dijkstra | 24.3299 | 0.4237 | 0.3114 | 2.463 | 0.2649 |
| Myopic Greedy | 10.4185 | 0.3960 | 0.4807 | 5.143 | 0.1233 |
| DP | 27.3943 | 0.4855 | 0.3638 | 2.966 | 0.1507 |

Demo2 is the task on which the C5 instability was found. With exactly the same task, H, manifest and Q seed, the C5 policy (50,000 episodes) obtained 13.8781 (DP − Q = 13.5162; unseen fallback 7/49 = 0.143), the K1 policy (50,000 episodes) obtained 24.3299, equal to Dijkstra (DP − Q = 3.0644; fallback 0/6), and the final T2 policy (200,000 episodes) obtained 27.2155 (DP − Q = 0.1787; fallback 0/13). The T2 checkpoint at 50,000 episodes is identical to the C5 job (13.8781, same Q digest; Appendix A).

The T2 checkpoint at 50,000 episodes has the same Q digest as the C5 job; all four Q digests are recorded in Appendix A.

The 150,000 further episodes of T2, with the smaller coefficient, remove most of the C5 error on this task: DP − Q falls from 13.52 to 0.18. The T2 learning curve is not monotone: its checkpoint returns are 26.01, 21.48, 17.52, 22.87 and 13.88 after 1,000, 5,000, 10,000, 25,000 and 50,000 episodes, and 27.22 after 200,000.

This is consistent with large estimation variance during phase 1, under the 0.5/√n step size.

Myopic Greedy performs poorly here (10.42). Choosing the best immediate reward leads it into longer and riskier sequences: 5.14 expected actions and P(detected) 0.481.

The coverage diagnostics are:
- 153 of 168 reachable decision states visited (91.1%);
- 351 of 374 state–action pairs (93.9%);
- 0 fallbacks in the 13 evaluated decisions.

The verification is complete: 7/7 eligible edges, 0 inconclusive, 25 counterfactuals, 1.5 s. It found two verified chokes:
- GG_RLD2_W02_ADM → RLAD-WIN02 (AdminTo);
- RLAD-WIN02 → RLD2.DA (HasSession).

Both have ΔP(goal) = 0.4855 and are proven by the fixed point.

The other five edges are high-impact edges with bypasses: RLD2.ENTRY → RLD2.ALT, RLD2.ENTRY → RLD2.OPS, RLD2.OPS → RLD2.SVC, and the two edges through RLAD-WIN01. One minimal cut set of size 2 exists: {RLD2.ENTRY → RLD2.ALT, RLD2.OPS → RLD2.SVC}.

Table 55: Demo2, remediation sets (top-3 by occupancy) of the T2 job

| Method | Removed edges | Effective | Minimal effective subset |
|---|---|---|---|
| Q (T2), Dijkstra, DP | ENTRY → ALT; W02_ADM → WIN02; WIN02 → DA | yes | {W02_ADM → WIN02} |
| Myopic Greedy | ENTRY → ALT; ENTRY → OPS; OPS → SVC | yes | {ENTRY → ALT, OPS → SVC} (a verified cut set) |

Figure 14 compares the expected return of the four methods on Demo1 and Demo2.

![Figure 14: Expected return of the four methods on Demo1 and Demo2 (T2 jobs)](fig:fig5_5_demo_methods)

### 4.12.3. Demo3: automatic analysis

Demo3 (Section 3.3.1) is the collection on which the complete Automatic flow was exercised: dataset overview, structural planner v2, queue and two per-pair deep analyses. All values below are taken from the report evidence snapshot (Appendix E).

**Dataset overview.** Under the default scope (H = 8, FULL_PROFILE), 37 pairs were in scope: 37 enabled entries (3 disabled accounts excluded) and one Domain Admins target. All 37 were concluded, so coverage is complete (Table 4.?ov). The run took 7.9 s. The two single-edge chokes of the snapshot are CONTROL_GPO (GenericWrite of RLN3.GPO on the GPO RLAD-DEMO3-KG-3X2) and MODIFY_GPO on the same GPO. They form one remediation group with two separate action proofs. Each blocks 30 of the 32 escalation pairs, so the overview labels them per-pair chokes, not common blockers. Across the 32 verified pairs, the overview lists 122 minimal two-edge cut sets, reported per pair and not combined.

Table 4.?ov: Demo3 dataset overview (Automatic mode, H = 8, FULL_PROFILE)

| Quantity | Value |
|---|---|
| In-scope pairs | 37 |
| Concluded pairs | 37 (coverage complete) |
| Goal already satisfied | 5 |
| Reachable and structurally verified | 32 |
| Verified pairs with a single-edge choke | 30 |
| Verified pairs without a single-edge choke | 2 |
| No path within H / inconclusive / failed | 0 / 0 / 0 |
| Remediation groups of the single-edge chokes | 1 (one GPO, 2 action proofs) |

**Planner v2 plan.** Planner v2 produced a complete scope plan with two representatives (Table 4.?pl). RLN3.SVCB → Domain Admins is the primary choke representative and DUNG.USER → Domain Admins the bypass control. The primary’s two chokes affect 30 distinct pairs; summed over the two separate action proofs they give 60 choke–pair proof incidences, a number that explains the proofs and does not enter the ranking. The single GPO remediation group is represented, 0 groups are left unrepresented, and both representatives passed the resource gate. Figure 4.?dt summarizes these structural findings.

Table 4.?pl: Planner v2 representatives on Demo3

| Role | Pair | d* | Single-edge chokes | Distinct affected pairs | Choke–pair proof incidences | Minimal 2-edge cut sets |
|---|---|---|---|---|---|---|
| Primary choke representative | RLN3.SVCB → Domain Admins | 5 | 2 (1 GPO group) | 30 | 60 | 4 |
| Bypass control representative | DUNG.USER → Domain Admins | 2 | 0 | 0 | 0 | 1 |

![Figure 4.?dt: Demo3 structural findings: overview counts, representatives, two GPO action proofs and one remediation group](fig:qa_fig10_demo3_structural_findings)

**Provenance of the deep analyses.** The two deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid. Each job passed all 17 identity checks against the frozen runtime: dataset, pair, H = 8, FULL_PROFILE, model and source digests, configuration, reward, Q-policy and method-set contracts and cache key (Appendix E).

**Deep-analysis results.** Table 4.?dr gives the exact metrics of the four methods on the two representatives.

Table 4.?dr: Demo3 deep-analysis results (T2, 200,000 episodes, Q seed 1, manifest 20261104); each block applies to one entry → target pair

| Pair (role) | Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|---|
| RLN3.SVCB (primary choke representative) | Q-learning (T2) | 20.0437 | 0.3731 | 0.2744 | 3.553 | 0.3496 |
| | Dijkstra | 2.5876 | 0.2180 | 0.3190 | 3.260 | 0.4630 |
| | Myopic Greedy | 6.1413 | 0.3327 | 0.4359 | 5.339 | 0.1960 |
| | DP | 21.4100 | 0.4171 | 0.3257 | 4.019 | 0.2563 |
| DUNG.USER (bypass control representative) | Q-learning (T2) | 74.8394 | 0.8363 | 0.1323 | 2.176 | 0.0314 |
| | Dijkstra | 49.8554 | 0.6255 | 0.2168 | 1.857 | 0.1577 |
| | Myopic Greedy | 63.3881 | 0.7587 | 0.1935 | 2.808 | 0.0001 |
| | DP | 74.8435 | 0.8365 | 0.1325 | 2.178 | 0.0310 |

On the primary pair, T2 is 1.366 below DP and above Dijkstra and Myopic Greedy; on the bypass control it is 0.004 below DP. In the Demo3 jobs, the T2 policy used the unseen-state fallback in 1 of 22 evaluated decisions on the primary pair and in 0 of 10 on the bypass control; these counts describe these two jobs only.

**Verification of the two representatives.**
- **Primary (RLN3.SVCB).** 11 of 11 eligible edges were verified with 0 inconclusive, using 61 counterfactuals in 0.9 s. The two GPO edges are verified single-edge chokes with ΔP(goal) = 0.4171 and ΔV = 21.4100, both proven by the full-model fixed point. The other 9 edges are high-impact edges with bypasses. The 4 minimal two-edge cut sets combine the two GPO application edges and the two session edges (Appendix D). All four top-3 remediation sets are effective but not minimal.
- **Bypass control (DUNG.USER).** 14 of 14 eligible edges were verified with 0 inconclusive, using 111 counterfactuals in 7.2 s. There is no single-edge choke; the only minimal two-edge cut set is the pair of HasSession edges RLAD-WIN01 → RLN3.DAA and RLAD-WIN02 → RLN3.DAB. The AdminTo edge GG_LAB_COLLECTORINVENTORYADMINS → RLAD-WIN01 is attempted in every episode by T2, DP and Myopic Greedy (occupancy 1.0), yet it is a high-impact edge with a bypass (ΔP(goal) = 0.1700), not a choke. None of the four top-3 remediation sets is effective on this pair.

These results are engineering evidence on one lab collection. They are not part of the registered 615 runs and are not population evidence.

### 4.12.4. System validation and test status

Table 65 records the validation of the T2 engineering release and of the full re-run of 2026-11-14. The code freeze of 2026-11-15 was then checked separately. Two groups of results are kept apart: the acceptance checks of the frozen package (Table 4.?fa) and the regression run of the whole repository (Table 4.?fr).

Table 65: Validation results of the T2 release and of the full re-run

| Check | Result |
|---|---|
| T2 release tests (backend) | written failing first; 16/16 pass |
| Targeted backend modules (17) | 339 passed |
| V4 operations gate | 323 passed, 8 skipped (Windows symlink) |
| Frontend type check / lint / build | 0 / 0 / 0 errors |
| Vitest (sequential) | 559/559 at release; 568/568 after the later UI commits |
| Vitest (default parallel mode) | intermittent 5-second timeouts under load (555–556/559 at release); the same tests pass alone |
| Browser UAT (1,440 / 390 px, zoom 125 / 150%) | 0 JS exceptions, 0 overflow, tooltip inside frame, no verdict words |
| Cache miss / hit; Automatic vs Manual | first job miss with 1 worker; repeat hit and Manual hit with 0 workers |
| Real worker Q SHA regression | 3/3 Demos equal to the locked readiness Q SHA; 50,000 checkpoint = C5 Q SHA |
| History after restart | 3 T2 and 9 historical jobs (7 C5, 2 K1) open; historical files byte-identical |
| Clean-room (fresh clone of the release version) | release verification passed (615 rows); targeted backend 248/249; Vitest 558/559; smoke: Demo1 cache miss 175.5 s → Q 56.4938, Q digest equal to the locked digest, checkpoint 50,000 equal to the C5 digest; second request cache hit; JSON, CSV and Markdown exports returned |
| Clean-room failures | 2 tests read files excluded from version control that are absent from a clone; both pass in the workspace |
| 615 reproduction (technical closure) | 615/615 complete, Q SHA and rows identical, largest metric difference 0.0 |
| Full re-run (2026-11-14) | 615/615 registered runs re-executed: Q SHA and rows identical, largest metric difference 0.0, 0 runs with Q > DP (15,341 s of run time, 8 parallel workers, peak RSS 64 MB); verified-choke contract on the 41 tasks recomputed with identical results (67 chokes, 18 cut sets, 290 candidates); both sensitivity analyses (30 + 45 runs) recomputed with identical rows; every number of the registered-study, development, OOS, statistical-test, sensitivity, choke-verification and remediation tables recomputed from these results without a difference |
| Integrity (2026-11-12) | 3,113 locked files unchanged; reward and model digests unchanged; dataset and Demo ZIPs equal; release verification 615 rows |

Table 4.?fa: Code-freeze acceptance checks (2026-11-15)

| Check | Result |
|---|---|
| Tests of the extracted frozen source package | 88/88 passed |
| Release verification (verify_release) | passed; 615 registered rows |
| Frontend type check / lint / build | passed |
| Planner test: ranking by distinct affected pairs, not by proof incidences | passed |
| Planner test: a stale job whose identity no longer matches is not reused | passed |
| Demo3 browser smoke (real API, workers and Chromium: upload, overview with 37 of 37 pairs concluded, choke list, plan with 2 representatives, queue, results) | passed |

Table 4.?fr: Full repository regression (2026-11-15)

| Suite | Result |
|---|---|
| Backend tests of the whole repository | 591 passed, 5 failed, 24 errors, 7 skipped |
| Frontend tests (Vitest) | 577 of 578 passed |

The remaining failures relate to historical or moved fixtures and to pre-existing conditions. For example, the failing frontend test reads a data file that was moved to the historical archive on 2026-11-14. They are listed rather than hidden: the acceptance checks of the frozen package pass, but the test suite of the whole repository is not fully green.

The system meets its reproducibility claims on the platform where it was tested:
- the scientific rows reproduce byte-for-byte;
- the production policy reproduces its locked Q-tables through the real worker and API path;
- a clean clone of the release commit reproduces the Demo result.

## 4.13. Summary by Research Question

- **RQ1 (explicit, reproducible MDP).** The snapshot is transformed into a finite-horizon MDP whose state, action mask, STOP, horizon, transitions and reward are fixed in code and identified by digests (Chapter 3). All 615 C5 runs were re-executed with the Q SHA and the result rows identical in 615/615 runs and a maximum metric difference of 0.0; the T2 episode-50,000 gate passed on 615/615 identities; Q ≤ DP held in every evaluated run. The probabilities remain literature-informed simulation parameters.
- **RQ2 (Q-learning against shortest-path baselines and the optimum).**
  - *Original C5 study.* C5 obtained higher expected returns than the fixed unit-cost shortest-path baseline on the multi-route profiles (+10.6 to +15.4) and a small loss on the single-chain KERBEROS profile. Against Dijkstra, the gain is significant on ACL and MIXED (Holm-adjusted p = 0.0078; a test added after the V4 plan). Against the better of Dijkstra and Topology Greedy, the primary V4 test, no profile is significant. C5 stayed 1.149 below the optimum on average and equaled it on 11 of 41 tasks.
  - *Paired T2 evaluation.* At the task level T2 was at least as good as C5 on all 41 tasks (30 wins, 11 draws, 0 losses), was 0.189 below the optimum on average and equaled it on 19 of 41 tasks; the mean seed standard deviation fell from 1.040109 to 0.186833. T2 was significant against both Dijkstra and the best baseline on ACL, GPO and MIXED and significantly better than C5 on ACL and MIXED; KERBEROS was not significant, and FULL is descriptive only. T2 is a post-hoc configuration with four times the C5 budget, evaluated on the same graph; schedule and budget are not separated.
- **RQ3 (verified chokes and automatic analysis).** The verification found 67 per-task chokes on 14 distinct edges and 18 minimal cut sets on the 41 registered tasks, all proven by the fixed point. The most-used edge of the optimal attacker was a choke in only 10 of 41 tasks, and policy-based remediation sets were effective only on the 27 tasks with a single-edge choke. On Demo3 the automatic overview concluded 37 of 37 pairs, found one GPO remediation group that blocks 30 of the 32 escalation pairs, and planner v2 chose a primary choke representative (30 distinct affected pairs) and a bypass control whose most-used edge has a bypass.
