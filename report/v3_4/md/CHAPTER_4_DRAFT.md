# CHAPTER 4 - EXPERIMENTS AND RESULTS

## 4.1. Experimental Objectives and Scope

The experiments answer the three research questions of Section 1.4: **RQ1** (an explicit, reproducible MDP) in Sections 4.3 and 4.4, with the system validation of Section 4.12.4; **RQ2** (tabular Q-learning against shortest-path baselines and the exact optimum) in Sections 4.5–4.8 and 4.11; and **RQ3** (verified choke points and the coverage-aware automatic analysis) in Sections 4.9, 4.10 and 4.12. Section 4.13 summarizes the answers. Five strands of evidence are reported separately and never pooled: the original C5 study (Sections 4.5, 4.8.1–4.8.2 and the analyses built on its rows), the paired T2 evaluation (Sections 4.6 and 4.8.3), the development evidence (Section 4.7.2, Appendix B), the OOS evidence (Section 4.8.4, Appendix B) and the engineering Demo (Section 4.12). All returns are in C5 Frozen reward units unless a sensitivity regime is named; tables name C5 or T2, and “Q” is used only for statements that hold for both. Every number comes from the evidence records listed in Appendices A and E.

## 4.2. Hardware and Software Environment

Table 34: Experimental environment

| Item | Value |
|---|---|
| Operating system | Windows 11 Home (64-bit) |
| Python / key packages | Python 3.14.8; FastAPI 0.128.8; networkx 3.7 |
| Node / frontend | Node 24.21.0; React 18.3; Vite 8.3.4; Vitest 5.0.3 |
| Worker guards | 3 GiB process-tree memory, 1,800 s per job |
| Runs of 2026-11-14 | C5 re-run: 615 runs, 15,341 s of run time, 8 parallel workers; T2 evaluation: 615 runs, 62,819 s of run time, 8 parallel workers |
| Code freeze | commit c0dd693, tag goal-a-v4-demo-freeze-20261115 (Appendix A) |

All results were obtained on Windows; cross-platform reproduction was not measured (Section 5.7).

## 4.3. Dataset and Task Statistics

The research dataset is the ADSynth V2 graph of Section 3.3 (387 nodes, 1,702 edges, 80 labeled augmentation edges). Table 35 lists the task sets and Table 4.?k the structure of the 41 registered tasks.

Table 35: Task sets and their roles

| Set | Tasks | Runs | Policy | Role |
|---|---|---|---|---|
| Registered study | 41 (ACL 10, KERBEROS 10, GPO 10, MIXED 10, FULL 1) | 41 × 3 manifests × 5 Q seeds = 615 per policy | C5 (50,000 episodes); T2 (200,000 episodes) | scientific |
| Development | 21 (D01–D21), disjoint from the 41 | 5 seeds per task per candidate (K round 420 runs; K4 525; T2 105 new runs) | K0–K3, K4-A/B/C, T2 | selection (non-confirmatory) |
| OOS (same graph) | 49 (O01–O49) | 49 × 3 seeds = 147 per policy | T2, C5-50k, K1-50k | descriptive validation |
| Demo datasets | Demo1, Demo2, Demo3 | Demo1 and Demo2: 1 job each; Demo3: overview of 37 pairs and 2 representative jobs (Q seed 1) | T2 (production); C5/K1 references on Demo1 and Demo2 | engineering illustration |

Table 4.?k: Structure of the 41 registered tasks per profile; minimum / median / maximum over the tasks of the profile (from the registered task plan)

| Profile | Tasks | d* | Modeled actions | Universe states |
|---|---|---|---|---|
| ACL | 10 | 2 / 2 / 2 | 3 / 3.5 / 26 | 3 / 4.5 / 341 |
| KERBEROS | 10 | 3 / 3 / 3 | 3 / 3 / 7 | 4 / 4 / 52 |
| GPO | 10 | 6 / 6 / 6 | 6 / 6 / 12 | 7 / 7 / 61 |
| MIXED | 10 | 2 / 2 / 2 | 13 / 13 / 14 | 64 / 64 / 125 |
| FULL | 1 | 2 | 14 | 125 |
| All 41 tasks | 41 | 2 / 2 / 6 | 3 / 6 / 26 | 3 / 12 / 341 |

KERBEROS and GPO tasks are chains in which every route passes through the same few actions; ACL, MIXED and FULL offer alternative routes or technique families. The universes are small (3 to 341 states), which makes exact DP and exact verification feasible. The 41 tasks are 41 entry accounts in one graph and the 3 manifests are 3 probability draws on each, so the 615 runs per configuration are not 615 independent environments.

## 4.4. Data and Model Validation

- **Re-execution of the C5 study (2026-11-14).** All 615 C5 runs were re-executed: the Q SHA matched in 615/615 runs, the result rows were identical in 615/615 runs, the maximum metric difference was 0.0, and no run had Q > DP. The verification of the 41 tasks and both sensitivity analyses (30 and 45 runs) were recomputed with identical results, and every number of the registered-study, development, OOS, statistical, sensitivity, choke and remediation tables was recomputed from the result files by independent code without a difference.
- **Learning reproduction.** 15 of the 615 runs (first task of each profile, 3 manifests, Q seed 101) were re-run with 51 checkpoints per run; all reproduced the original Q SHA and result row, and an on/off gate showed that recording does not change training. The intermediate Q-tables of the original 615 runs were not recorded, so no full learning trajectory of those runs is claimed.
- **T2 reproduction gate.** The T2 Q-table at episode 50,000 had the Q digest of the stored C5 row of the same identity in 615/615 runs; DP, Dijkstra and Topology Greedy reproduced the stored values within 10⁻⁹ (615/615); no run had T2 > DP.
- **Invariant.** Q ≤ DP held in every evaluated run: 615 C5 runs, 615 T2 runs, 420 development runs, 294 OOS runs and all Demo jobs.

## 4.5. Original C5 Study

The registered study ran the frozen C5 configuration on 41 tasks under 3 manifests and 5 Q seeds (615 runs) and evaluated the learned policy, the fixed Dijkstra plan, Topology Greedy and DP exactly in every run. The corrected analysis differs from the first publication only in the statistical unit (the task); the run rows are unchanged. The design is balanced, so run- and task-weighted means coincide.

Table 37: Mean expected return per profile, original C5 study (615 runs)

| Profile | Tasks / runs | C5 | DP | Dijkstra | Topology Greedy | C5 − Dijkstra | C5 − best baseline | DP − C5 |
|---|---|---|---|---|---|---|---|---|
| ACL | 10 / 150 | 73.6742 | 74.4321 | 63.0490 | 69.7480 | 10.6252 | 3.9261 | 0.7579 |
| KERBEROS | 10 / 150 | 35.8343 | 36.9104 | 36.9104 | 36.9104 | −1.0762 | −1.0762 | 1.0762 |
| GPO | 10 / 150 | 5.7559 | 6.7981 | 5.0610 | 5.0610 | 0.6949 | 0.6949 | 1.0422 |
| MIXED | 10 / 150 | 72.6474 | 74.2721 | 58.9154 | 68.5192 | 13.7320 | 4.1281 | 1.6247 |
| FULL | 1 / 15 | 70.7493 | 72.8454 | 55.3341 | 66.7093 | 15.4153 | 4.0400 | 2.0960 |
| All (secondary) | 41 / 615 | 47.5577 | 48.7066 | 41.3340 | 45.5877 | 6.2238 | 1.9700 | 1.1489 |

Figure 4.?ca plots these means together with T2 on the same identities (Section 4.6). Only methods of the registered comparison are shown; Topology Greedy is labeled historical, Myopic Greedy is not part of the 615-run comparison, FULL has one task and is descriptive only, and no interval is drawn because the source defines none for these means.

![Figure 4.?ca: Mean expected return by profile in the registered study (C5 and T2 on the same 615 identities; Dijkstra and the historical Topology Greedy baseline; DP optimum). FULL: n = 1, descriptive only](fig:qa_chart01_expected_return_by_profile)

Table 38: Probabilities of reaching the goal and of detection (det.) per profile, original C5 study; the DP columns refer to the return-optimal policy (Section 3.8)

| Profile | C5 P(goal) | C5 P(det.) | DP P(goal) | DP P(det.) | Dijkstra P(goal) | Dijkstra P(det.) | Topo. Greedy P(goal) | Topo. Greedy P(det.) |
|---|---|---|---|---|---|---|---|---|
| ACL | 0.8234 | 0.1298 | 0.8286 | 0.1271 | 0.7198 | 0.1423 | 0.7975 | 0.1592 |
| KERBEROS | 0.5201 | 0.2719 | 0.5256 | 0.2645 | 0.5256 | 0.2645 | 0.5256 | 0.2645 |
| GPO | 0.1810 | 0.1989 | 0.2000 | 0.2147 | 0.2502 | 0.3272 | 0.2502 | 0.3272 |
| MIXED | 0.8292 | 0.1587 | 0.8397 | 0.1512 | 0.6862 | 0.1574 | 0.8018 | 0.1901 |
| FULL | 0.8170 | 0.1712 | 0.8306 | 0.1632 | 0.6609 | 0.1780 | 0.7901 | 0.2036 |
| All | 0.5940 | 0.1894 | 0.6042 | 0.1887 | 0.5483 | 0.2218 | 0.5986 | 0.2345 |

Table 39: Task-level win/draw/loss of C5; mean of 15 runs per task, tolerance 10⁻⁹

| Profile | vs Dijkstra W/D/L | vs Topology Greedy W/D/L | Tasks with C5 = DP |
|---|---|---|---|
| ACL | 10/0/0 | 8/0/2 | 1 |
| KERBEROS | 0/6/4 | 0/6/4 | 6 |
| GPO | 7/0/3 | 7/0/3 | 4 |
| MIXED | 10/0/0 | 7/0/3 | 0 |
| FULL | 1/0/0 | 1/0/0 | 0 |
| All 41 tasks | 28/6/7 | 23/6/12 | 11 |

Figure 4.?td shows the task-level differences C5 − Dijkstra by profile.

![Figure 4.?td: Task-level C5 − Dijkstra in the original C5 study, by profile](fig:fig5_2_task_q_minus_dijkstra)

The results depend on task structure. On the multi-route profiles (ACL, MIXED, FULL), C5 wins every task against the fixed plan and reaches the goal more often (MIXED 0.829 against 0.686); part of this gain reflects the baseline’s rule of stopping after a failure, and against Topology Greedy, which also re-plans, the gain is smaller. On KERBEROS, where both baselines coincide with DP, C5 can only match the optimum; it does so on 6 tasks and stays below it on 4 (mean −1.08), an unfavorable result caused by estimation error. On GPO, C5’s mean is above Dijkstra’s while its P(goal) and P(detected) are both lower, because, like DP, it often stops instead of attempting a risky chain. C5 never exceeds the optimum: DP − C5 is 1.149 on average, and the task mean equals DP on 11 of 41 tasks.

## 4.6. Supplementary Paired Evaluation of T2 on the Same 615 Identities

T2 was evaluated on exactly the same 615 identities (tasks, manifests, Q seeds, environment, evaluator and inference) under the analysis plan written before its first run on these tasks. The 41 tasks were not used to develop T2, but they belong to the same graph, so this is a paired evaluation, not an external holdout. The reproduction gate passed on all 615 identities (Section 4.4).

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

At the task level T2 is at least as good as C5 on every one of the 41 tasks (30 wins, 11 draws, 0 losses, tolerance 10⁻⁹; Figure 4.?ce); these counts compare task means of 15 paired runs and do not mean that T2 is better in every run. The mean DP gap falls from 1.149 to 0.189 (Figure 4.?cb), and the task mean equals DP on 19 of 41 tasks against 11 for C5 (Figure 4.?cd). T2 is above Dijkstra on all 10 GPO tasks (C5: 7 of 10) and remains slightly below the single optimal route on 2 KERBEROS tasks (−0.093 on average). In 51 GPO runs T2 stops at the initial state; in 50 of them DP’s value is 0, and in one it is 4.188. Its fallback rate reaches 0.381 (MIXED) and 0.433 (FULL) in single runs of the largest tasks; these per-run maxima are not comparable with the Demo-readiness figure of one Demo file.

![Figure 4.?ce: T2 versus C5 at the task level: wins, draws and losses (tolerance 10⁻⁹)](fig:qa_chart05_t2_vs_c5_wdl)

![Figure 4.?cb: Mean DP gap of C5 and T2 by profile and over all 41 tasks (lower is better)](fig:qa_chart02_dp_gap)

![Figure 4.?cd: Number of tasks whose mean equals the DP optimum (tolerance 10⁻⁹), C5 versus T2](fig:qa_chart04_tasks_equal_to_dp)

**What the comparison measures.** C5 trains for 50,000 episodes and T2 for 200,000, so the difference combines the second, smaller step-size phase with four times more training. On the 21 development tasks, C5 trained for 200,000 episodes reached a mean DP − Q of 1.279, K1 for 200,000 episodes 0.447 and T2 0.416, so more episodes alone did not reach the T2 gap there; this is development evidence on other tasks, and the two effects were not separated on the registered identities. The sensitivity analyses (Section 4.11) were run with C5 only.

## 4.7. Training Diagnostics and Stability

### 4.7.1. Seed variability on the 615 identities

Table 4.?s: Seed variability of C5 and T2: standard deviation of the exact return over 5 Q seeds per task–manifest cell (123 cells)

| Profile | Cells | C5 mean SD | T2 mean SD | C5 median SD | T2 median SD | C5 max SD | T2 max SD | Cells with SD 0 (C5 / T2) |
|---|---|---|---|---|---|---|---|---|
| ACL | 30 | 0.600 | 0.162 | 0.198 | 0.000 | 3.585 | 1.360 | 10 / 18 |
| KERBEROS | 30 | 1.187 | 0.160 | 0.000 | 0.000 | 5.658 | 1.921 | 21 / 27 |
| GPO | 30 | 0.751 | 0.249 | 0.000 | 0.000 | 4.165 | 2.851 | 19 / 26 |
| MIXED | 30 | 1.516 | 0.181 | 0.825 | 0.127 | 6.969 | 0.886 | 0 / 0 |
| FULL | 3 | 2.115 | 0.135 | 1.974 | 0.059 | 4.196 | 0.303 | 0 / 0 |
| All | 123 | 1.040 | 0.187 | 0.338 | 0.000 | 6.969 | 2.851 | 50 / 71 |

For each of the 123 task–manifest cells, the population standard deviation of the exact return over the 5 seeds is lower for T2 than for C5 in 63 cells, equal in 51 and higher in 9; the mean falls from 1.040109 to 0.186833 (Figure 4.?cc). The two configurations also differ in training budget.

![Figure 4.?cc: Mean standard deviation of the learned return across the five seeds, C5 versus T2](fig:qa_chart03_seed_variability)

### 4.7.2. Development rounds and the T2 release

The C5 policy was unstable on some Demo tasks (Demo2: 13.88 against a DP value of 27.39). A technical-closure round found no implementation bug and pointed to estimation variance under 0.5/√n (Section 3.7.2). Pre-registered rounds then searched for a more stable schedule (Table 47; details and the failed gates in Appendix B). These numbers are non-confirmatory, because the 21 development tasks were used to choose the policy.

Table 47: Pre-registered rounds and their recorded outcomes

| Round | Runs | Recorded outcome |
|---|---|---|
| K round (K0–K3) | 21 tasks × 5 seeds × 4 candidates = 420 | K1 frozen, development only; K2 and K3 failed the runtime gate G9 |
| K4 hybrid (A, B, C) | 525 (incl. controls) | NO_HYBRID_PROMOTION: G1, G2, G4, G5, G6, G8 failed |
| T2 Staged | 105 new runs (controls reused) | NO_STAGED_PROMOTION: G5 failed (13.2802 < 13.2923) |
| T2 OOS validation | 49 tasks × 3 seeds = 147 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT: V1, V7 failed |
| Demo readiness | 3 Demo jobs | T2_DEMO_DEPLOYMENT_FAILED: D4 failed on VerifiedChoke v2 |
| Release decision (post-hoc, not pre-registered) | regression only (3 Demo jobs, Q digest locked) | T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION |

On the development tasks T2 had the lowest mean DP − Q (0.416, against 1.523 for C5) and the lowest median seed standard deviation (0.037, against 0.319), yet failed gate G5 by 0.012 on the median task. In the OOS check T2 was above Dijkstra on 49 of 49 tasks; V1 failed by construction and V7 because 42 of the 49 tasks are single-route Kerberoast tasks on 34 of which Myopic Greedy already equals DP. In the Demo-readiness check T2 failed D4 on one Demo file (fallback 6/56 decisions against 3/42 for the C5 job; Demo context only). After these results were known, the project released T2 for new Demo jobs by a recorded post-hoc engineering decision that does not replace the failed outcomes and publishes the fallback limitation.

### 4.7.3. Learning checkpoints

Learning is reported as the exact return of the greedy policy at checkpoints, not as the noisy training reward. The checkpoint evidence is the 15-run reproduction with 51 checkpoints per run, the episode-50,000 gate of the 615 T2 runs, and the checkpoints of the Demo jobs (for example, the T2 job on Demo2 returned 26.01, 21.48, 17.52, 22.87 and 13.88 after 1,000, 5,000, 10,000, 25,000 and 50,000 episodes and 27.22 after 200,000). No curve is drawn for the original 615 C5 runs, whose intermediate Q-tables were not recorded.

## 4.8. Statistical Results

The procedures follow Table 3.?st: exact sign-flip permutation tests at the task level, Holm-adjusted over the four profiles with 10 tasks, with 95% t-intervals; Wilcoxon p-values are secondary. FULL has one task and is not tested.

### 4.8.1. C5: primary test against the best baseline

Table 59: C5 − best baseline per profile, task level (primary test of the V4 plan)

| Profile | Tasks (non-zero) | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p (secondary) |
|---|---|---|---|---|---|---|---|
| ACL | 10 (10) | 3.926 | 1.508 | [0.471, 7.381] | 0.0215 | 0.0859 | 0.0273 |
| KERBEROS | 10 (4) | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 10 (10) | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10 (10) | 4.128 | 4.580 | [0.691, 7.566] | 0.0352 | 0.105 | 0.0645 |
| FULL | 1 | 4.040 | – | – | not tested (one task) | – | – |

After Holm correction [21] no profile has p < 0.05. ACL and MIXED have unadjusted permutation p-values below 0.05 and t-intervals above zero, but they do not survive the correction. The earlier run-level analysis, which treated the 150 runs of a profile as independent, produced p-values as small as 10⁻¹⁰; they are not valid and are no longer reported. With 10 tasks per profile the study supports a descriptive statement only: Q gained on the multi-route profiles and lost on KERBEROS.

### 4.8.2. C5: test against the proposal benchmark

The registered capstone proposal names Dijkstra as the benchmark, while the later V4 plan chose the stricter best baseline. The same procedure was therefore also applied to C5 − Dijkstra; this test was added after the plan and the results, and it is reported next to the primary test.

Table 5.?d: C5 − Dijkstra per profile, task level (benchmark of the registered proposal; added after the V4 plan)

| Profile | Tasks W/D/L | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p (secondary) |
|---|---|---|---|---|---|---|---|
| ACL | 10/0/0 | 10.625 | 10.386 | [5.138, 16.113] | 0.00195 | **0.0078** | 0.00195 |
| KERBEROS | 0/6/4 | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 7/0/3 | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10/0/0 | 13.732 | 14.067 | [8.782, 18.682] | 0.00195 | **0.0078** | 0.00195 |

Against Dijkstra, C5 is above the fixed plan on all 10 tasks of ACL and MIXED (the smallest attainable p, 0.00195; Holm-adjusted 0.0078). On GPO the difference is not significant, and on KERBEROS C5 is lower. Against the better of the two baselines (the primary test) the advantage is not significant, because Topology Greedy also re-plans after a failure.

### 4.8.3. T2 on the same identities

Table 5.?v: T2 per profile, task level; mean difference, 95% t-interval and Holm-adjusted permutation p for each comparison family

| Profile | T2 − Dijkstra | Holm p | T2 − best baseline | Holm p | T2 − C5 | Holm p |
|---|---|---|---|---|---|---|
| ACL | 11.103 [5.613, 16.594] | **0.0078** | 4.404 [1.026, 7.783] | **0.0156** | 0.478 [0.204, 0.752] | **0.0117** |
| KERBEROS | −0.093 [−0.240, 0.054] | 0.500 | −0.093 [−0.240, 0.054] | 0.500 | 0.983 [−0.163, 2.129] | 0.125 |
| GPO | 1.558 [0.700, 2.415] | **0.0078** | 1.558 [0.700, 2.415] | **0.0078** | 0.863 [0.202, 1.523] | 0.0625 |
| MIXED | 15.164 [10.463, 19.866] | **0.0078** | 5.560 [2.497, 8.624] | **0.0117** | 1.432 [0.763, 2.102] | **0.0078** |

With T2, the advantage over Dijkstra and over the best baseline is significant on ACL, GPO and MIXED, and T2 is significantly above C5 on ACL and MIXED. On GPO, T2 − C5 has an unadjusted p of 0.031 and a Holm-adjusted p of 0.0625, so it is not significant at the 0.05 level. KERBEROS shows no significant difference, and FULL is descriptive only. The exact Wilcoxon p-values stored with these tests are supplementary (Appendix C).

### 4.8.4. Development and out-of-sample statistics (descriptive)

On the 21 development tasks K1 had a one-sided Wilcoxon p of 9.5 × 10⁻⁷ for Q − Dijkstra. On the 49 OOS tasks T2 had a bootstrap 95% CI of the mean Q − Dijkstra of [6.808, 11.400] (10,000 resamples, seed 20261110) and an exact one-sided Wilcoxon p below 10⁻¹⁵. These statistics are descriptive: the development tasks were used for selection, and the OOS tasks share the graph with them.

## 4.9. Choke-Point Results

### 4.9.1. Verification over the 41 registered tasks

The verification contract was applied to all 41 registered tasks without training, using the registered Q remediation sets of seeds 101–105.

Table 62: Verified-choke results on the 41 registered tasks

| Profile | Tasks | Candidates | Tasks with a single-edge choke | Verified chokes | Minimal cut sets (size 2) |
|---|---|---|---|---|---|
| ACL | 10 | 100 | 7 | 7 | 7 |
| KERBEROS | 10 | 40 | 10 | 30 | 0 |
| GPO | 10 | 38 | 10 | 30 | 0 |
| MIXED | 10 | 101 | 0 | 0 | 10 |
| FULL | 1 | 11 | 0 | 0 | 1 |
| Total | 41 | 290 | 27 | 67 | 18 |

All 290 eligible edges were checked, with 0 excluded and 0 inconclusive; all 67 chokes and all 18 cut sets carry a full-model fixed-point proof, none relies on the bounded search or the slice alone, and the remediation sets carry 243 fixed-point proofs of unreachability and 126 replayed bypasses. The pattern follows the task structure: KERBEROS and GPO tasks are essentially chains with about three chokes each, while MIXED and FULL tasks have no single necessary edge and need a cut set. The 67 per-task chokes are **14 distinct edges** (10 KERBEROAST, 2 ADD_MEMBER, 1 GRANT_RIGHT, 1 SESSION_CREDENTIAL_ACCESS); one ADD_MEMBER edge into Domain Admins is a choke in 20 tasks, and the 18 cut sets are 18 distinct edge pairs involving 26 distinct edges (Appendix D).

### 4.9.2. Hotspots versus chokes

The proposal defined choke points as edges that *recur* across high-value paths. Measured with the exact occupancy of the DP-optimal attacker, exactly one edge per task is attempted in every episode, but it is a verified choke in only 10 of the 41 tasks; in the 14 tasks without a choke, the most-used edge is always a high-impact edge with a bypass. Conversely, every one of the 67 verified chokes is attempted with an occupancy of at least 0.30. Recurrence therefore finds the necessary edges among the used ones but also selects unnecessary edges; occupancy is useful for *ranking* candidates, and only the counterfactual proof establishes a choke. The Demos give concrete counter-examples (Section 4.12). Figure 4.?hc shows the distinction on a conceptual example without measured values: an edge with high occupancy that has a bypass, and an edge on every route whose removal alone makes the target unreachable.

![Figure 4.?hc: Policy hotspot versus verified choke (conceptual example; no measured values)](fig:qa_fig09_hotspot_vs_choke)

### 4.9.3. Node-level chokes and the technique risk matrix

This supplementary, descriptive analysis (method fixed before it was computed) used only the registered model and verifier; all 67 chokes were re-proven before use. Of 129 action-target nodes, 47 are verified node chokes (27 users, 10 computers, 10 GPOs), all in the 27 tasks that already have a single-edge choke; in the 14 multi-route tasks neither one edge nor one node separates the attacker from the goal. Table 5.?r groups the actions by type: likelihood is the expected number of attempts by the DP-optimal attacker, and impact the mean reduction of P(goal) when every action of the type is blocked. The mean p_s and p_d are similar across types because they come from one uniform range, so the differences come from task structure, not from the probabilities.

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

Blocking all ADD_MEMBER actions was inconclusive in 14 tasks (marked *); the mean is over the other tasks. Group membership changes and account control have the highest likelihood and impact; session credential access has a lower mean impact but contains chokes in 10 tasks. The matrix ranks *which kinds* of misconfiguration to audit first; the verified chokes and cut sets say *which instances* to remove. Figure 5.?r plots likelihood against impact.

![Figure 5.?r: Technique risk matrix on the 41 registered tasks: expected attempts by the DP-optimal attacker against the reduction of P(goal) when the technique is blocked](fig:fig5_8_technique_risk)

## 4.10. Remediation Before–After Results

The remediation results belong to the original C5 study (the five C5 seeds and the reference methods; not re-measured for T2). Over the 41 tasks, the top-3 remediation set of every method is effective on exactly the 27 tasks that have a single-edge choke, and on none of the other 14; no set is minimal, because each contains redundant edges besides the choke.

Table 64: Mean effect of removing each method’s top-3 edges, original C5 study (615 runs); ΔP(goal) is the change in the goal-reaching probability of the return-optimal policy

| Method | Mean ΔV | Mean ΔP(goal) | Mean ΔP(detected) | Goal still reachable | Mean alternative-edge coverage |
|---|---|---|---|---|---|
| Q (C5) | 42.107 | 0.4809 | −0.0940 | 34.0% | 0.795 |
| DP | 42.752 | 0.4854 | −0.0914 | 34.1% | 0.834 |
| Dijkstra | 34.767 | 0.4084 | −0.0950 | 34.1% | 0.736 |
| Topology Greedy | 40.796 | 0.4658 | −0.0915 | 34.1% | 0.807 |

Removing the C5 policy’s top-3 edges lowers the goal probability of the return-optimal policy from 0.6042 by 0.4809 on average (about 80%), close to removing DP’s edges and more than removing Dijkstra’s. The comparison measures which edges each policy uses; it does not validate them as chokes.

## 4.11. Sensitivity Analyses

Two supplementary checks re-ran the 15 identities of the learning reproduction with C5 only (T2 was not run under these regimes) and compared signs: the p_f/p_d range (narrow [0, 0.1], wide [0, 0.3]) and the reward weights (detection −25 or −100, or step −5). The base column is the registered result of these 15 identities, not the profile mean of Table 37.

Table 61: C5 − Dijkstra / DP − C5 per regime for the 15 sensitivity identities; mean over 3 manifests

| Profile | Base | p_f/p_d narrow | p_f/p_d wide | Detection −25 | Detection −100 | Step −5 |
|---|---|---|---|---|---|---|
| ACL | 6.689 / 0.292 | 2.552 / 1.743 | 7.646 / 0.617 | 5.887 / 1.128 | 6.910 / 0.000 | 6.267 / 0.000 |
| KERBEROS | 0.000 / 0.000 | 0.000 / 0.000 | 1.548 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| GPO | −1.784 / 2.478 | −1.272 / 1.272 | 12.299 / 0.000 | −1.936 / 1.936 | 13.353 / 0.000 | 10.583 / 0.000 |
| MIXED | 4.878 / 1.142 | 3.351 / 1.524 | 3.503 / 0.874 | 5.732 / 1.200 | 2.392 / 1.881 | 3.342 / 1.578 |
| FULL | 16.835 / 0.676 | 8.998 / 1.400 | 19.546 / 2.044 | 15.829 / 1.313 | 15.790 / 2.520 | 15.889 / 0.886 |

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

Table 51: Demo1, verification of all 5 candidate edges

| Edge (source → target) | Relation | Class | ΔP(goal) | ΔV | Reachable after | Occupancy Q / Dijkstra |
|---|---|---|---|---|---|---|
| RLAD-WIN02 → RLD1.DA | HasSession | verified choke | 0.7160 | 56.4938 | no (fixed point) | 0.764 / 0.658 |
| GG_RLD1_W02_ADM → RLAD-WIN02 | AdminTo | verified choke | 0.7160 | 56.4938 | no (fixed point) | 0.851 / 0.733 |
| RLD1.ENTRY → RLD1.SVC | GenericAll | high impact | 0.2127 | 25.1523 | yes, d* 3 → 4 | 1.000 / 1.000 |
| GG_RLD1_W01_ADM → RLAD-WIN01 | AdminTo | high impact | 0.0990 | 6.1666 | yes | 0.197 / 0.000 |
| RLAD-WIN01 → RLD1.OPS | HasSession | high impact | 0.0990 | 6.1666 | yes | 0.142 / 0.000 |

On Demo1 T2 equals DP and gains 6.17 over Dijkstra by continuing through the alternative branch after the first action fails (reach probability 0.197) instead of stopping; Myopic Greedy is only 0.091 below DP on this small task. Demo2 is the task on which the C5 instability was found: with the same task, H, manifest and seed, C5 obtained 13.8781 and T2 27.2155 (DP − Q 13.52 against 0.18), and Myopic Greedy performed poorly (10.42) by following the best immediate reward into longer, riskier sequences. On both Demos the verified chokes are the AdminTo edge into RLAD-WIN02 and the HasSession edge to the Domain Admin, proven by the fixed point, whereas the edge used by every method in every episode (occupancy 1.0) is a high-impact edge with a bypass, not a choke (Figure 4.?cf).

![Figure 4.?cf: Single-edge counterfactuals on Demo1: verified choke versus policy hotspot](fig:fig5_6_counterfactual|5.6)

### 4.12.2. Dataset overviews of Demo1 and Demo2

Under the default budgets both overviews completed with full coverage. Demo1: 34 in-scope pairs (3 disabled accounts excluded), 4 with the goal already satisfied, 25 without a path within H = 8 and 5 verified, all with a single-edge choke; the HasSession edge RLAD-WIN02 → RLD1.DA blocks all 5 pairs (common blocker in scope). Demo2: 35 in-scope pairs, 4 already satisfied, 25 without a path and 6 verified; RLAD-WIN02 → RLD2.DA blocks all 6. Planner v2 produced complete scope plans with one primary representative each: RLD1.ENTRY (5 distinct affected pairs, 8 proof incidences) and RLD2.OPS (6 distinct pairs, 11 incidences).

### 4.12.3. Demo3: automatic analysis

Demo3 (Section 3.3) is the collection on which the complete Automatic flow was exercised; all values are taken from the report evidence snapshot (Appendix E). Under the default scope 37 pairs were in scope (3 disabled accounts excluded) and all 37 were concluded in 7.9 s (Table 4.?ov). The two single-edge chokes are CONTROL_GPO (GenericWrite of RLN3.GPO on the GPO RLAD-DEMO3-KG-3X2) and MODIFY_GPO on the same GPO: one remediation group with two separate action proofs. Each blocks 30 of the 32 escalation pairs, so the overview labels them per-pair chokes, not common blockers; the 122 minimal two-edge cut sets of the 32 verified pairs are reported per pair.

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

Planner v2 produced a complete scope plan with two representatives (Table 4.?pl): RLN3.SVCB as primary choke representative, whose two chokes affect 30 distinct pairs (60 choke–pair proof incidences, explanatory only), and DUNG.USER as bypass control. The single GPO remediation group is represented, 0 groups are left unrepresented, and both representatives passed the resource gate (Figure 4.?dt).

Table 4.?pl: Planner v2 representatives on Demo3

| Role | Pair | d* | Single-edge chokes | Distinct affected pairs | Choke–pair proof incidences | Minimal 2-edge cut sets |
|---|---|---|---|---|---|---|
| Primary choke representative | RLN3.SVCB → Domain Admins | 5 | 2 (1 GPO group) | 30 | 60 | 4 |
| Bypass control representative | DUNG.USER → Domain Admins | 2 | 0 | 0 | 0 | 1 |

![Figure 4.?dt: Demo3 structural findings: overview counts, representatives, two GPO action proofs and one remediation group](fig:qa_fig10_demo3_structural_findings)

**Provenance.** The two deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid; each job passed all 17 identity checks against the frozen runtime (Appendix E).

Table 4.?dra and Table 4.?drb give the deep-analysis results of the two representatives with the same columns and decimals (T2, 200,000 episodes, Q seed 1, manifest 20261104); each table applies to one entry → target pair.

Table 4.?dra: Demo3 deep-analysis results, primary choke representative RLN3.SVCB → Domain Admins

| Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 20.0437 | 0.3731 | 0.2744 | 3.553 | 0.3496 |
| Dijkstra | 2.5876 | 0.2180 | 0.3190 | 3.260 | 0.4630 |
| Myopic Greedy | 6.1413 | 0.3327 | 0.4359 | 5.339 | 0.1960 |
| DP | 21.4100 | 0.4171 | 0.3257 | 4.019 | 0.2563 |

Table 4.?drb: Demo3 deep-analysis results, bypass control representative DUNG.USER → Domain Admins

| Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 74.8394 | 0.8363 | 0.1323 | 2.176 | 0.0314 |
| Dijkstra | 49.8554 | 0.6255 | 0.2168 | 1.857 | 0.1577 |
| Myopic Greedy | 63.3881 | 0.7587 | 0.1935 | 2.808 | 0.0001 |
| DP | 74.8435 | 0.8365 | 0.1325 | 2.178 | 0.0310 |

On the primary pair T2 is 1.366 below DP and above Dijkstra and Myopic Greedy; on the bypass control it is 0.004 below DP. The T2 policy used the unseen-state fallback in 1 of 22 decisions on the primary pair and 0 of 10 on the bypass control (these two jobs only). On the primary pair all 11 eligible edges were verified (0 inconclusive): the two GPO edges are fixed-point-proven chokes (ΔP(goal) = 0.4171, ΔV = 21.4100), the other nine are high-impact edges, and the 4 minimal cut sets combine the GPO application and session edges (Appendix D). On the bypass control all 14 edges were verified: there is no single-edge choke and one minimal cut set (the two HasSession edges to the Domain Admins accounts), and the AdminTo edge GG_LAB_COLLECTORINVENTORYADMINS → RLAD-WIN01, attempted in every episode by T2, DP and Myopic Greedy, is a high-impact edge with a bypass (ΔP(goal) = 0.1700). These results are engineering evidence on one lab collection, not part of the registered 615 runs.

### 4.12.4. System validation and test status

Table 65 records the validation of the T2 engineering release and of the full re-run of 2026-11-14. The code freeze of 2026-11-15 was then checked separately, and two groups of results are kept apart: the acceptance checks of the frozen package (Table 4.?fa) and the regression run of the whole repository (Table 4.?fr).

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

The remaining failures relate to historical or moved fixtures and pre-existing conditions (for example, the failing frontend test reads a data file moved to the historical archive on 2026-11-14). The acceptance checks of the frozen package pass, but the test suite of the whole repository is not fully green.

## 4.13. Summary by Research Question

### 4.13.1. RQ1: explicit, reproducible MDP

The snapshot is transformed into a finite-horizon MDP whose components are fixed in code and identified by digests. All 615 C5 runs were re-executed with identical Q digests and result rows (maximum difference 0.0), the T2 episode-50,000 gate passed on 615/615 identities, and Q ≤ DP held in every run. The probabilities remain literature-informed simulation parameters.

### 4.13.2. RQ2: Q-learning against shortest-path baselines and the optimum

In the original C5 study, C5 beat the fixed plan on every ACL and MIXED task (Holm-adjusted p = 0.0078, a test added after the V4 plan), was not significantly better than the best baseline in the primary test, lost slightly on KERBEROS and stayed 1.149 below the optimum. In the paired evaluation, T2 was at least as good as C5 on every task (30/11/0), 0.189 below the optimum, equal to it on 19 of 41 tasks, less variable across seeds (1.040109 → 0.186833) and significant against both baselines on ACL, GPO and MIXED; T2 is post-hoc, uses four times the budget and was evaluated on the same graph.

### 4.13.3. RQ3: verified chokes and automatic analysis

67 per-task chokes on 14 distinct edges and 18 minimal cut sets were proven on the 41 tasks; the most-used edge of the optimal attacker was a choke in only 10 of them, and policy-based remediation sets worked only where a single-edge choke existed. On Demo3 the overview concluded 37 of 37 pairs and found one GPO group blocking 30 of the 32 escalation pairs, and planner v2 chose a primary representative (30 distinct affected pairs) and a bypass control whose most-used edge has a bypass.
