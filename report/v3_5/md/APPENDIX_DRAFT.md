# APPENDIX A - REPRODUCIBILITY RECORD AND CODE FREEZE

## A.1. Code freeze and contracts

The software described in Chapters 3 and 4 is frozen as one commit with an annotated tag (Table 9.?fz). The frozen source archive was built from the working-tree bytes of that commit, because four source files are stored with Windows line endings and the Demo source digest is computed over those bytes. Table 9.?ct lists the contract identifiers that every result record and export carries; a result whose contracts differ is never reused.

Table 9.?fz: Code-freeze identifiers

| Item | Value |
|---|---|
| Commit | c0dd693153a57e58f4a80d512859d189240e13ee |
| Tag | goal-a-v4-demo-freeze-20261115 |
| Model version / digest | a3-capabilities-v4-goal-a-gpo / 158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719 |
| Demo analysis source digest | 0ea3f1d7cb234e2a08c7fb6a01879992fddbf9c269580eb3a37f950df4bcbe84 |
| C5 configuration digest | e499e2b525221b64d4374c99c19793fa8ed195f07aa28b7fefd2667b0496a0af |
| Frozen source archive (SHA-256) | 3d05e594e2cfdf94abdd01a1aa1cb7e256d8c1ffb1de2d434964becacf705554 |
| Acceptance of the frozen package | Table 4.?fa (Section 4.12.4) |

Table 9.?ct: Contract identifiers of the frozen system

| Contract | Identifier |
|---|---|
| Demo analysis | goal-a-v4-demo-h8-four-methods-v2 (H = 8, FULL_PROFILE, manifest seed 20261104) |
| Method set | goal-a-v4-demo-four-method-v1 (Q-learning, Dijkstra, Myopic Greedy, DP) |
| Q-policy (new Demo jobs) | goal-a-v4-demo-q-policy-t2-staged-v1; schedule staged-c5-50k-k1-150k-v1; 200,000 episodes |
| Reward | C5 Frozen (−1 / +100 / −50) |
| Choke verification | goal-a-v4-verified-choke-v1 |
| Structural pair verification | goal-a-v4-structural-pair-v1 |
| Dataset overview / aggregation | goal-a-v4-dataset-overview-v1 / goal-a-v4-overview-aggregation-v1 |
| Structural planner | goal-a-v4-structural-planner-v2 (goal-a-v4-structural-planner-v1 kept readable as history) |

## A.2. Reproduction and evidence package

The code, configuration, and research dataset are contained in release commit d333dd2; frozen commit c0dd693 preserves the same model and Demo source digests and the same 615 registered rows. The result files of the runs of 2026-11-14, the 615 locked C5 result rows, the 615 T2 rows, the locked plans of every round, the analysis scripts and the Demo3 evidence snapshot are stored outside version control and are delivered as a separate evidence package with a SHA-256 digest of every file. A standard-library checker in the package recomputes the key numbers of Chapter 4 from the stored files (64 of 64 checks agree). The reproduction commands, the list of files, the digests of every artifact and plan, the per-run rows and the per-task means of the 41 tasks are not reproduced here. These materials are available in the accompanying evidence package.

The Demo3 overview and its two deep-analysis jobs were copied with a SHA-256 check of every file before and after the copy, under a manifest of their own (Appendix E). This snapshot is not part of commit c0dd693; it is engineering evidence and not part of the registered 615 runs.

## A.3. Technical overview of the logical architecture

Figure 9.?ov presents the complete logical architecture in its original form. Because the full architecture contains six phases and many cross-phase connections, Figures 9.?oc(a)–(c) provide enlarged portrait views. The full-resolution PNG and editable Draw.io source are delivered with the report.

![Figure 9.?ov: Complete logical architecture of RL-ADPath](fig:arch_full)

Figure 9.?oc(a)–(c) are rectangular crops of the same PNG, printed at a uniform scale with no other change; adjacent crops overlap slightly so that arrows crossing a phase boundary stay visible. The arrow labeled “task” leaves panel (a) and continues in panel (b); the arrows labeled “occupancy” and “same environment” leave panel (b) and continue in panel (c). Figure 9.?ov is the logical architecture, not the physical architecture, which is Figure 3.?ph. The delivered files are `RL_ADPath_Overall_Architecture_v4.drawio.png` and `RL_ADPath_Overall_Architecture_v4.drawio`.

![Figure 9.?oc: Enlarged original views of the logical architecture](fig:arch_crops)

# APPENDIX B - POLICY DEVELOPMENT HISTORY

All rounds in this appendix are development evidence: they were used to choose a policy and cannot confirm it. The technical-closure round found no implementation bug behind the C5 instability (for example, the C5 job on Demo2 returned 13.8781 while DP was 27.3943); its diagnosis pointed to estimation variance under 0.5/√n with terminal rewards far apart (+99 / −1 / −51), without isolating the step size from other factors. Four candidates were then pre-registered on 21 development tasks × 5 seeds (K0 = C5, K1 with 0.1/√n, and both with 200,000 episodes as K2 and K3), followed by the K4 hybrid family and T2 (Table 41).

Table 41: Development results, 21 tasks × 5 seeds, task level, non-confirmatory

| Policy | Mean / median Q − Dijkstra | Mean / median DP − Q | Median seed std | Median unseen fallback |
|---|---|---|---|---|
| C5-50k (K0) | 11.283 / 11.639 | 1.523 / 0.428 | 0.319 | 0.146 |
| K1-50k | 12.116 / 13.2923 | 0.691 / 0.187 | 0.076 | 0.027 |
| K4-A (N0 = 100) | 12.062 / 12.222 | 0.745 / 0.240 | 0.211 | 0.142 |
| K4-B (N0 = 500) | 11.888 / 12.042 | 0.918 / 0.239 | 0.236 | 0.164 |
| K4-C (N0 = 2,000) | 11.727 / 12.994 | 1.080 / 0.388 | 0.331 | 0.142 |
| C5-200k (K2) | 11.527 / 11.919 | 1.279 / 0.196 | 0.164 | 0.080 |
| K1-200k (K3) | 12.359 / 13.298 | 0.447 / 0.094 | 0.040 | 0.011 |
| **T2 Staged** | **12.390 / 13.2802** | **0.416 / 0.066** | **0.037** | **0.040** |

Figure 9.?sc compares the step-size schedules of the development candidates.

![Figure 9.?sc: Step-size schedules compared during development (C5, K1, K4-B, T2)](fig:figB_schedules_full)

T2 was pre-registered with its own plan; in 105 new runs its checkpoint at episode 50,000 had the C5-50k Q SHA in 105/105 runs, and no run had Q > DP, an initial STOP, a crash or a timeout. It nevertheless failed gate G5 by about 0.012 on the median task, so the recorded outcome was “no staged promotion”. Over K1 its improvement is small and mixed, and it costs four times more episodes. The per-task T2 development results are available in the accompanying evidence package.

Before any Demo use, T2 was run unchanged on 49 further tasks of the same graph × 3 seeds (Table 43). The check is within-dataset, not external.

Table 43: T2 OOS check, 49 tasks, task level

| Quantity | T2 | C5-50k | K1-50k |
|---|---|---|---|
| W/D/L vs Dijkstra | 49/0/0 | 47/0/2 | 49/0/0 |
| Mean / median Q − Dijkstra | 9.012 / 6.980 | 8.384 / 6.634 | 8.871 / 6.980 |
| Bootstrap 95% CI of the mean (10,000 resamples, seed 20261110) | [6.808, 11.400] | [6.183, 10.724] | [6.669, 11.255] |
| Mean / median DP − Q | 0.047 / 0 | 0.675 / 0 | 0.188 / 0 |
| Tasks with Q = DP | 41/49 | – | – |
| Seed std median / max | 0 / 0.530 | 0 / 3.166 | 0 / 1.665 |
| Mean / median Q − Myopic | 1.863 / 0 | 1.236 / 0 | 1.723 / 0 |
| Runs with Q > DP; initial STOP | 0; 0 | 0; – | 0; – |

The validation gate failed V1 (no fresh external holdout, by construction) and V7 (median Q − Myopic = 0, because 34 of the 49 tasks are single-route tasks on which Myopic Greedy equals DP). A locked Demo-readiness plan then ran T2 once on each Demo with seven conditions (Table 46); VerifiedChoke v2 is used only for its recorded gate outcome, because its construction record is not available.

Table 46: Demo-readiness results

| Demo | Q (T2) | Dijkstra | DP | C5 job Q | Initial STOP | Fallback T2 / C5 | D1–D3 | D4 | D5–D7 |
|---|---|---|---|---|---|---|---|---|---|
| Demo1 | 56.4938 | 50.3272 | 56.4938 | 56.4938 | no | 0/13 / 0/13 | pass | pass | pass |
| Demo2 | 27.2155 | 24.3299 | 27.3943 | 13.8781 | no | 0/13 / 7/49 | pass | pass | pass |
| VerifiedChoke v2 | 14.8896 | 9.9586 | 19.1671 | 9.4239 | no | 6/56 = 0.107 / 3/42 = 0.071 | pass | **fail** | pass |

Table 9.?fg collects every locked gate that a candidate failed; none was changed after its result was known. The later release of T2 for new Demo jobs was a recorded, post-hoc engineering decision and does not turn any failed gate into a pass.

Table 9.?fg: Failed gates of the development, validation and readiness rounds

| Round | Gate | Requirement | Recorded value | Outcome |
|---|---|---|---|---|
| K round | G9 | runtime at most 600 s under a 10-process load | K2 and K3 up to 716 s | failed (K1 frozen, development only) |
| K4 hybrid | G1, G2, G4, G5, G6, G8 | gates against K1 | all three K4 candidates failed these gates | NO_HYBRID_PROMOTION |
| T2 Staged | G5 | median Q − Dijkstra of T2 at least that of K1-50k | 13.2802 < 13.2923 | NO_STAGED_PROMOTION |
| T2 OOS validation | V1 | a fresh external holdout of at least 20 tasks | none (same graph, by construction) | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| T2 OOS validation | V7 | median Q − Myopic Greedy > 0 | 0 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| Demo readiness | D4 | no crash and a fallback rate no higher than that of the C5 job | VerifiedChoke v2: 6/56 (T2) against 3/42 (C5 job) | T2_DEMO_DEPLOYMENT_FAILED |

# APPENDIX C - DETAILED STATISTICAL RESULTS

Table 9.?tt lists the stored results of the three comparison families of the paired T2 evaluation (procedure in Table 3.?st). The exact Wilcoxon p-values are supplementary statistics only; the decisions use the Holm-adjusted permutation p-values. The C5 tests are given in full in Table 59 and Table 5.?d (Section 4.8). The task-level means of the 41 tasks for every method are available in the accompanying evidence package.

Table 9.?tt: Paired T2 evaluation, task-level tests per profile (10 tasks each; non-zero = tasks with a difference above 10⁻⁹)

| Comparison | Profile | Non-zero | Mean | Median | 95% t-interval | Permutation p | Holm p | Wilcoxon p (supplementary) |
|---|---|---|---|---|---|---|---|---|
| T2 − Dijkstra | ACL | 10 | 11.103 | 10.433 | [5.613, 16.594] | 0.00195 | 0.00781 | 0.00195 |
| T2 − Dijkstra | KERBEROS | 2 | -0.093 | 0.000 | [-0.240, 0.054] | 0.5 | 0.5 | 0.5 |
| T2 − Dijkstra | GPO | 10 | 1.558 | 1.114 | [0.700, 2.415] | 0.00195 | 0.00781 | 0.00195 |
| T2 − Dijkstra | MIXED | 10 | 15.164 | 15.893 | [10.463, 19.866] | 0.00195 | 0.00781 | 0.00195 |
| T2 − best baseline | ACL | 9 | 4.404 | 1.999 | [1.026, 7.783] | 0.00781 | 0.01562 | 0.00781 |
| T2 − best baseline | KERBEROS | 2 | -0.093 | 0.000 | [-0.240, 0.054] | 0.5 | 0.5 | 0.5 |
| T2 − best baseline | GPO | 10 | 1.558 | 1.114 | [0.700, 2.415] | 0.00195 | 0.00781 | 0.00195 |
| T2 − best baseline | MIXED | 10 | 5.560 | 5.756 | [2.497, 8.624] | 0.00391 | 0.01172 | 0.00391 |
| T2 − C5 | ACL | 9 | 0.478 | 0.533 | [0.204, 0.752] | 0.00391 | 0.01172 | 0.00391 |
| T2 − C5 | KERBEROS | 4 | 0.983 | 0.000 | [-0.163, 2.129] | 0.125 | 0.125 | 0.125 |
| T2 − C5 | GPO | 6 | 0.863 | 0.608 | [0.202, 1.523] | 0.03125 | 0.0625 | 0.03125 |
| T2 − C5 | MIXED | 10 | 1.432 | 1.165 | [0.763, 2.102] | 0.00195 | 0.00781 | 0.00195 |

# APPENDIX D - CHOKE AND REMEDIATION DETAILS

Table 9.?du: Per-task and distinct chokes and cut sets on the 41 registered tasks

| Quantity | Value |
|---|---|
| Per-task verified chokes / tasks with a choke | 67 / 27 |
| Distinct choke edges | 14 (KERBEROAST 10, ADD_MEMBER 2, GRANT_RIGHT 1, SESSION_CREDENTIAL_ACCESS 1) |
| Proof of the chokes | full-model fixed point in 67 of 67 |
| Largest number of tasks sharing one choke edge | 20 |
| Per-task minimal cut sets / tasks with a cut set | 18 / 18 |
| Distinct cut sets / distinct edges in cut sets | 18 / 26 |
| Proof of the cut sets | full-model fixed point in 18 of 18 |

Table 9.?dc lists the verified minimal two-edge cut sets of the two Demo3 representatives (Section 4.12.3); each set makes Domain Admins unreachable within H = 8 when both edges are removed, while neither edge alone does, and every set is proven by the full-model fixed point. “GPO” is the GPO RLAD-DEMO3-KG-3X2. The MemberOf relations to Domain Admins, and the membership that gives DUNG.USER its AdminTo rights, are supporting relations and never action chokes.

Table 9.?dc: Verified minimal two-edge cut sets of the Demo3 representatives

| Pair | Edge 1 | Edge 2 | ΔP(goal) |
|---|---|---|---|
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN02 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | GPO_APPLY_HOST: GPO → RLAD-WIN02 | 0.4171 |
| RLN3.SVCB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | 0.4171 |
| DUNG.USER | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.8365 |

# APPENDIX E - DEMO3 PROVENANCE

The two Demo3 deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid. Table 9.?eo and Table 9.?ej give the identifiers, and Table 9.?d gives the records of the Demo1 and Demo2 jobs reported in Section 4.12.1.

Table 9.?eo: Demo3 dataset and overview identifiers

| Item | Value |
|---|---|
| ZIP (SHA-256) | bf13d6ba6d844bedb61b0678009d73ee80dfd4d41349e2c91d16f0ee763e53d0 |
| SharpHound collector / data format | 2.17.1.0 / version 6 |
| Overview identifier / contract | f5157cad486c24bc92a60e3b91d99a9c / goal-a-v4-dataset-overview-v1 |
| Scope | 37 enabled entries (3 disabled excluded) × 1 Domain Admins target; same-domain pairs; H = 8; FULL_PROFILE |
| Coverage | 37 of 37 pairs concluded |
| Evidence manifest (SHA-256) | b862f0586f38741cf1bd76ad718b663e76ae341a5c27e1a987cdedf57088e1e8 |

Table 9.?ej: Demo3 deep-analysis job records

| Item | Primary choke representative | Bypass control representative |
|---|---|---|
| Pair | RLN3.SVCB → Domain Admins | DUNG.USER → Domain Admins |
| Job identifier | fa2a94988ae54617ae4441a8b7aa9629 | 177e0789f23e447582cc5cdfda1fa6ef |
| Planner version when the job was created | goal-a-v4-structural-planner-v1 | goal-a-v4-structural-planner-v1 |
| Role under planner v2 | primary choke representative (unchanged) | bypass control representative (unchanged) |
| d* / actions in the universe | 5 / 11 | 2 / 14 |
| Q-policy contract / episodes / Q seed | T2 Staged / 200,000 / 1 | T2 Staged / 200,000 / 1 |
| Q digest (T2 final, prefix) | 6632c4d159ccf077… | 90828aa4cdaea25b… |
| Identity checks against the frozen runtime | 17 of 17 passed | 17 of 17 passed |
| Classification | engineering Demo evidence, not part of the registered 615 runs | engineering Demo evidence, not part of the registered 615 runs |

Table 9.?d: Demo job records of the T2 release

| Item | Demo1 | Demo2 |
|---|---|---|
| ZIP SHA-256 (prefix…suffix) | ffd4c550…b480 | 0cd16471…7232 |
| Entry → target | RLD1.ENTRY → Domain Admins | RLD2.ENTRY → Domain Admins |
| Q-policy contract | T2 Staged (200,000 episodes) | T2 Staged (200,000 episodes) |
| Job identifier (readiness run) | d4108c4808fc0f456bb0d91371ff0aaa | 0ad1dc9560e18245efa1ecb6c43a159b |
| Q digest (T2 final, prefix) | 378576bca5fe47ea… | 4f9f4e7501d907e2… |
| Run time (readiness run) | 222.3 s | 60.9 s |
| T2 / Dijkstra / DP return | 56.4938 / 50.3272 / 56.4938 | 27.2155 / 24.3299 / 27.3943 |
| Unseen-state fallback | 0 of 13 decisions | 0 of 13 decisions |
