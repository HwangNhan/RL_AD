# APPENDIX A - REPRODUCIBILITY RECORD AND CODE FREEZE

## A.1. Code freeze

The software described in Chapters 3 and 4 is frozen as one commit with an annotated tag. Table 9.?fz lists its identifiers. The frozen source archive was built from the working-tree bytes of that commit, because four source files are stored with Windows line endings and the Demo source digest is computed over those bytes.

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

## A.2. Contracts

Table 9.?ct lists the contract identifiers that every result record and export carries. A result whose contracts differ from these is never reused for a new request.

Table 9.?ct: Contract identifiers of the frozen system

| Contract | Identifier |
|---|---|
| Demo analysis | goal-a-v4-demo-h8-four-methods-v2 (H = 8, FULL_PROFILE, manifest seed 20261104) |
| Method set | goal-a-v4-demo-four-method-v1 (Q-learning, Dijkstra, Myopic Greedy, DP) |
| Myopic Greedy | myopic-greedy-v1 |
| Q-policy (new Demo jobs) | goal-a-v4-demo-q-policy-t2-staged-v1; schedule staged-c5-50k-k1-150k-v1; 200,000 episodes |
| Reward | C5 Frozen (−1 / +100 / −50) |
| Choke verification | goal-a-v4-verified-choke-v1 |
| Goal slice | goal-a-v4-conservative-gpo-slice-v1 |
| Structural pair verification | goal-a-v4-structural-pair-v1 |
| Dataset overview / aggregation | goal-a-v4-dataset-overview-v1 / goal-a-v4-overview-aggregation-v1 |
| Structural planner | goal-a-v4-structural-planner-v2 (goal-a-v4-structural-planner-v1 kept readable as history) |

## A.3. Code versions, digests and plans

This appendix lists the identifiers that make the results of Chapters 3–5 checkable. The results were copied from locked internal records of the project (the registered study and its corrected task-level review, the supplementary learning reproduction, the K, K4 and T2 development rounds, the OOS validation, the Demo-readiness check, the T2 engineering release with its decision record, Demo exports and clean-room report, the verified-choke study, the two sensitivity checks and the final integrity report). These records are not academic references.

Table 71: Code versions, digests and locked plans

| Item | Value |
|---|---|
| Code version of the T2 engineering release (Demo results) | commit 53f4390 |
| Code version of the full re-run and evidence package (2026-11-14) | commit d333dd2 |
| Frozen code version (2026-11-15) | commit c0dd693 (Appendix A.1) |
| Model digest | 158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719 |
| Reward digest (reward, C5 configuration, trainers, evaluator) | c448313652aebc2a |
| C5 configuration digest | e499e2b5… |
| ADSynth V2 research dataset (SHA-256) | 5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7 |
| Demo1 / Demo2 / VerifiedChoke v2 ZIP (SHA-256 prefix…suffix) | ffd4c550…b480 / 0cd16471…7232 / 89a29495…5198 |
| Plan digests: K round / K4 / T2 / OOS / Demo readiness | 1a57b4ca… / 8a24155a… / 73a476d7… / fe45b335… / 8e80d6b7… |
| T2 on the 615 registered identities: plan (hashed before the runs) / reproduction gate | d96f8ff9… / 615/615 (T2 at episode 50,000 = C5 Q digest; DP, Dijkstra and Topology Greedy reproduced; 0 runs with T2 > DP) |
| Supplementary proposal-alignment analysis (recurrence, node chokes, technique risk matrix): plan / reproduction gate | 2a2685c2… / 67 of 67 verified chokes re-proven |
| Q digests, Demo1: T2 final / checkpoint 50,000 (= C5) | 378576bc… / 5f8ab2de… |
| Q digests, Demo2: C5 (= T2 checkpoint 50,000) / K1 / T2 final | 2d996bb6… / 1bdd77b3… / 4f9f4e75… |
| Locked files checked before and after every round | 3,113 (0 changed on 2026-11-12) |

## A.4. Evidence package and reproduction commands

The result files of the runs of 2026-11-14, the 615 locked C5 result rows, the plans and the analysis scripts are stored under `outputs/review3/` in the project workspace. The repository's `.gitignore` excludes this folder, so the release commit alone is not enough to check these numbers. They are therefore delivered as a separate evidence package, `RL_ADPath_Evidence_Package_v3.zip` (1,945 files). Its files keep their repository paths, its `SHA256SUMS.txt` lists the digest of every file, and its README lists what is excluded and why. The code, the configuration and the research dataset are not in the package because they are in the release commit (d333dd2, branch tago); the frozen commit c0dd693 keeps the same model and Demo source digests and the same 615 registered rows (Appendix A.1).

The package contains a checker, `tools/verify_report_numbers.py`, which uses only the Python standard library. It recomputes the key numbers of Chapter 4 and Appendices C and D from the stored files: the C5 and T2 means, the task-level counts, the C5 − Dijkstra test, the fallback maxima, the seed variability, the choke counts and the Demo values. On the delivered package all 64 checks agree with the report. Table 9.?a lists the commands to re-run the experiments, run from the root of a checkout of the release commit with the package extracted into it, in PowerShell, with Python 3.14.8 and the packages of `requirements.txt`. The runners skip results that already exist, so a run from scratch first moves the stored results away (README of the package). This from-scratch procedure was not tested on the extracted package.

Table 9.?a: Commands to re-run the experiments of 2026-11-14 (repository root; `py` = `.venv\Scripts\python.exe -B -X utf8`)

| Evidence | Commands |
|---|---|
| Check the stored results (no training) | `python tools/verify_report_numbers.py` |
| C5 re-run of the 615 runs (8 shards) | `py outputs/review3/v4_full_rerun_20261114/rerun615.py run K 8` for K = 0, 1, 2, 3, 4, 5, 6, 7; then `py outputs/review3/v4_full_rerun_20261114/rerun615.py finalize` |
| T2 on the 615 identities (8 shards) | `py outputs/review3/v4_t2_registered_tasks_20261114/run_t2_615.py run K 8` for K = 0, 1, 2, 3, 4, 5, 6, 7; then `py outputs/review3/v4_t2_registered_tasks_20261114/run_t2_615.py finalize` and `py outputs/review3/v4_t2_registered_tasks_20261114/seed_variance.py` |
| Choke verification of the 41 tasks | `py scripts/r3_probes/v4_verified_choke_run.py --out outputs/review3/choke_check --tasks 0-40`; then `py scripts/r3_probes/v4_verified_choke_report.py --out outputs/review3/choke_check` |
| p_f/p_d sensitivity (C5) | `py outputs/review3/v4_full_rerun_20261114/pfpd/v4_pfpd_sensitivity_rerun.py gate`, then the same command with `run` and with `finalize` |
| Reward sensitivity (C5) | `py outputs/review3/v4_full_rerun_20261114/reward/v4_reward_sensitivity_rerun.py gate`, then the same command with `run` and with `finalize` |
| Tests and counts | `py outputs/review3/v4_full_rerun_20261114/test_q_vs_dijkstra.py`; `py outputs/review3/v4_full_rerun_20261114/choke_unique.py` |

The measured run times were 15,340.9 s for the C5 re-run and 62,819.3 s for the T2 evaluation (sums of per-run times, 8 parallel workers), and 738.7 s and 1,051.1 s for the two sensitivity analyses (one worker). The C5 re-run, the choke recomputation and the sensitivity runs reuse the project's locked scripts unchanged except for their output folder. The T2 runner uses the production T2 contract of the analysis service and the registered task builder and evaluator.

## A.5. Report evidence snapshot

The report evidence is kept apart from the code freeze. The Demo3 overview and its two deep-analysis jobs were copied, with a SHA-256 check of every file before and after the copy, into the folder `outputs/review3/rl_goal_a_v4_automatic_overview_v1/demo3_evidence/`. Version control excludes this folder, so the snapshot is **not** part of commit c0dd693. It has its own manifest (`DEMO3_EVIDENCE_MANIFEST.json`, SHA-256 b862f0586f38741cf1bd76ad718b663e76ae341a5c27e1a987cdedf57088e1e8), which records for each file its original path, both digests and its size, and for each job its identity checks. The snapshot is engineering evidence and is not part of the registered 615 runs. Appendix E summarizes its content. The figure sources of this report (draw.io diagrams, chart scripts and their CSV data) are delivered as separate report files and are likewise not part of the frozen commit.

## A.6. Technical Draw.io artifact

The detailed 86-node workflow of the system is delivered as an editable technical Draw.io artifact (`RL_ADPath_Overall_Architecture_v4.drawio`). It is not reproduced in this report: at A4 or A3 size its labels would fall below a legible text size. Figure 3.?la, Figure 3.?wf, Figure 3.?ap and Figure 3.?cv are simplified views of parts of it.

# APPENDIX B - POLICY DEVELOPMENT HISTORY

This appendix gives the details of the development rounds summarized in Section 4.7.2. All of them are development evidence: they were used to choose a policy and cannot confirm it. Only C5 and T2 are used in the main body; K1 and the K4 hybrid family are development history.

## B.1. Diagnosis of the C5 instability

The technical-closure round looked for the reason why some C5 Demo results were unstable. For example, the C5 job on Demo2 returned 13.8781 while DP was 27.3943. The analysis found no implementation bug: checkpoints are deep copies, the failed actions are part of the key, terminal states are not bootstrapped and seeds propagate.

The diagnosis points to estimation variance under the step size 0.5/√n. This schedule does not satisfy the square-summability condition of the classical convergence theorem for tabular Q-learning [10], [12] (Section 3.7.5), and the terminal rewards (+99 / −1 / −51) are far apart. The diagnosis identifies the step size as an important factor; it does not isolate it from other factors such as exploration coverage. On Demo2:
- the root’s best action has Q* = 27.394, but its learned value was 15.374 after 10,063 trials;
- the error originates at a depth-2 state with only 316 trials (error −16.4).

## B.2. K-round and K4 results

Four candidates were pre-registered on 21 development tasks × 5 seeds: K0 (the C5 control, 50,000 episodes), K1 (α = 0.1/√n, 50,000 episodes), K2 (C5 with 200,000 episodes) and K3 (α = 0.1/√n with 200,000 episodes). The plan digests of all rounds are listed in Appendix A.3. Figure 15 compares the step-size schedules.

K1 was frozen by the locked rule. K2 and K3 failed the runtime gate G9 (up to 716 s under a 10-process load, above the 600 s limit), and that gate was not changed after the results were seen.

The pre-registered K4 round then tested the hybrid schedule α = (0.1 + 0.4/(1 + n/N0))/√n, which keeps a larger step for rarely updated pairs, with N0 ∈ {100, 500, 2,000}. No K4 candidate passed: all three failed gates G1, G2, G4, G5, G6 and G8 against K1.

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

![Figure 15: Step-size schedules compared during development (C5, K1, K4-B, T2)](fig:figB_schedules_full)

## B.3. T2 development round

T2 was pre-registered with its own locked plan. The controls were reused from locked evidence, and four spot reproductions all gave the same Q SHA. Results over 105 new runs:

- **Gate G5 failed.** It requires the median Q − Dijkstra of T2 to be at least that of K1-50k. T2’s median is 13.2802 and K1-50k’s is 13.2923, a difference of about 0.012 on the median task (D05). The comparison is exact and the gate was not changed.
- **All other gates passed** (G1–G4, G6–G19). Among them:
  - mean DP − Q 0.416, versus 0.447 for K1-200k;
  - the checkpoint at episode 50,000 has the C5-50k Q SHA in 105/105 runs (G18);
  - no run has Q > DP, an initial STOP, a crash or a timeout.
- **Status.** The recorded outcome of the round was “no staged promotion”, and production remained C5 at that point.

Table 42 gives the T2 result on each development task (mean over 5 seeds).

The per-task view shows where the residual error of T2 remains. On single-route and few-route tasks, T2 equals or nearly equals DP with zero seed variance. The tasks with 8 to 10 representative routes (D16–D21) carry most of the remaining gap: DP − Q is up to 2.39 and the seed standard deviation up to 0.77. These are the tasks with the largest state spaces, so sampling noise in rarely visited states matters most there, which is consistent with the diagnosis of Section B.1.

Table 42: T2 development results per task; mean over 5 seeds; stratum = technique families, representative routes, d*

| Task | Stratum | Q − Dijkstra | DP − Q | Seed std | Unseen fallback |
|---|---|---|---|---|---|
| D01 | ACL, 1 route, d* = 2 | 0.000 | 0.000 | 0.000 | 0.000 |
| D02 | ACL+GPO+Kerberoast, 2 routes, d* = 3 | 1.853 | 0.009 | 0.000 | 0.000 |
| D03 | ACL+GPO+Kerberoast, 2 routes, d* = 3 | 24.286 | 0.025 | 0.020 | 0.000 |
| D04 | ACL+GPO+Kerberoast, 2 routes, d* = 3 | 1.695 | 0.145 | 0.100 | 0.021 |
| D05 | ACL+GPO+Kerberoast, 5 routes, d* = 2 | 13.280 | 0.031 | 0.021 | 0.193 |
| D06 | ACL+GPO+Kerberoast, 5 routes, d* = 2 | 6.176 | 0.340 | 0.072 | 0.091 |
| D07 | ACL+GPO+Kerberoast, 5 routes, d* = 2 | 3.451 | 0.504 | 0.807 | 0.089 |
| D08 | ACL+Kerberoast, 1 route, d* = 3 | 15.124 | 0.000 | 0.000 | 0.000 |
| D09 | ACL+Kerberoast, 1 route, d* = 3 | 1.747 | 0.000 | 0.000 | 0.000 |
| D10 | ACL+Kerberoast, 1 route, d* = 3 | 18.402 | 0.000 | 0.000 | 0.000 |
| D11 | ACL+Kerberoast, 1 route, d* = 3 | 16.116 | 0.000 | 0.000 | 0.000 |
| D12 | ACL+Kerberoast, 2 routes, d* = 1 | 2.311 | 0.024 | 0.032 | 0.040 |
| D13 | ACL+Kerberoast, 3 routes, d* = 2 | 11.819 | 0.066 | 0.047 | 0.128 |
| D14 | ACL+Kerberoast, 3 routes, d* = 2 | 20.634 | 0.009 | 0.004 | 0.142 |
| D15 | ACL+Kerberoast, 3 routes, d* = 2 | 26.701 | 0.075 | 0.037 | 0.058 |
| D16 | ACL+Kerberoast, 8 routes, d* = 3 | 6.453 | 0.626 | 0.267 | 0.048 |
| D17 | ACL+Kerberoast, 8 routes, d* = 3 | 12.489 | 1.309 | 0.393 | 0.027 |
| D18 | ACL+Kerberoast, 8 routes, d* = 3 | 16.036 | 0.772 | 0.327 | 0.032 |
| D19 | ACL+Kerberoast, 10 routes, d* = 3 | 14.634 | 2.388 | 0.771 | 0.193 |
| D20 | ACL+Kerberoast, 10 routes, d* = 3 | 14.677 | 1.647 | 0.627 | 0.082 |
| D21 | ACL+Kerberoast, 10 routes, d* = 3 | 32.299 | 0.776 | 0.180 | 0.073 |

Taken over the whole round, T2 has the lowest DP − Q and the lowest seed variance of all candidates. Its median gain over Dijkstra is 0.012 below K1-50k, its unseen-state fallback is higher than K1’s (0.040 vs 0.027), and it costs four times more episodes.

The improvement over C5 is consistent on these 21 tasks. Over K1, however, the improvement is small and mixed. None of these numbers is confirmatory: the 21 tasks were used to choose the policy.

## B.4. Out-of-sample check

Before any Demo use, T2 was run unchanged on the only locked set it had never seen: 49 ADSynth tasks × 3 seeds, under a locked plan. Because these tasks come from the same graph as the development tasks and the 615 study, the check is **within-dataset, not external**.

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

The validation gate failed on two of 15 conditions:
- **V1** (a fresh external holdout of at least 20 tasks) fails by construction. The plan stated this before the run.
- **V7** (median Q − Myopic > 0) fails with a median of 0. On 34 of the 49 tasks, Myopic Greedy already equals DP: they are single-route tasks with d* = 3, on which no policy can beat it. T2 versus Myopic is 15 wins, 33 draws and 1 loss.

By stratum (task means over 3 seeds), the 42 single-route KERBEROAST + ACL tasks (d* = 3) give a mean Q − Dijkstra of 7.358 for T2 and 7.048 for C5-50k, a mean DP − Q of 0.006, Q = DP on 40 tasks, Myopic = DP on 34 tasks and a mean Q − Myopic of 1.101. The 3 KERBEROAST + ACL tasks with two or more routes give 20.636 / 17.674, DP − Q 0.385, no task with Q = DP or Myopic = DP and Q − Myopic 9.976. The 4 KERBEROAST + GPO + ACL tasks with two or more routes give 17.655 / 15.445, DP − Q 0.224, Q = DP on 1 task, no task with Myopic = DP and Q − Myopic 3.785.

The OOS set is dominated by single-route Kerberoast tasks: 42 of 49. On these tasks T2 almost always equals DP, and Myopic Greedy equals DP on 34 of them, which is why V7 fails. On the 7 multi-route tasks the gains over Dijkstra and Myopic Greedy are much larger, but 7 tasks are too few for a separate conclusion.

Even on tasks labeled “1 route”, Q is above the fixed plan by 7.36 on average. The stratum label counts representative routes only, and the evidence does not decompose where this difference comes from, so no mechanism is claimed here.

The recorded status is “validation not passed, no deployment”.

## B.5. Demo-readiness check

A locked Demo-readiness plan was written after the development and OOS results were known. It used the two Demo datasets of Section 3.3.1 and a third SharpHound-format file, VerifiedChoke v2, whose construction record is not available; for that reason VerifiedChoke v2 is not used as evidence anywhere else in this report, and only its recorded gate outcome is listed here. It ran T2 once on each Demo with seven conditions fixed before the runs: D1 Q > Dijkstra; D2 Q ≤ DP; D3 no initial STOP when DP > 0; D4 no crash and a fallback rate no higher than that of the C5 job; D5 the selector chose the locked task; D6 graph and MemberOf unchanged; D7 chokes, coverage and baselines unchanged.

Table 46: Demo-readiness results

| Demo | Q (T2) | Dijkstra | DP | C5 job Q | Initial STOP | Fallback T2 / C5 | D1–D3 | D4 | D5–D7 |
|---|---|---|---|---|---|---|---|---|---|
| Demo1 | 56.4938 | 50.3272 | 56.4938 | 56.4938 | no | 0/13 / 0/13 | pass | pass | pass |
| Demo2 | 27.2155 | 24.3299 | 27.3943 | 13.8781 | no | 0/13 / 7/49 | pass | pass | pass |
| VerifiedChoke v2 | 14.8896 | 9.9586 | 19.1671 | 9.4239 | no | 6/56 = 0.107 / 3/42 = 0.071 | pass | **fail** | pass |

VerifiedChoke v2 failed D4: the T2 policy met six decision states without a Q row, against three for C5. The recorded status was “Demo deployment failed”, and the condition was not changed after the result.

## B.6. Failed gates and the release decision

Table 9.?fg collects every locked gate that a candidate failed. None of them was changed after its result was known.

Table 9.?fg: Failed gates of the development, validation and readiness rounds

| Round | Gate | Requirement | Recorded value | Outcome |
|---|---|---|---|---|
| K round | G9 | runtime at most 600 s under a 10-process load | K2 and K3 up to 716 s | failed (K1 frozen, development only) |
| K4 hybrid | G1, G2, G4, G5, G6, G8 | gates against K1 | all three K4 candidates failed these gates | NO_HYBRID_PROMOTION |
| T2 Staged | G5 | median Q − Dijkstra of T2 at least that of K1-50k | 13.2802 < 13.2923 | NO_STAGED_PROMOTION |
| T2 OOS validation | V1 | a fresh external holdout of at least 20 tasks | none (same graph, by construction) | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| T2 OOS validation | V7 | median Q − Myopic Greedy > 0 | 0 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| Demo readiness | D4 | no crash and a fallback rate no higher than that of the C5 job | VerifiedChoke v2: 6/56 (T2) against 3/42 (C5 job) | T2_DEMO_DEPLOYMENT_FAILED |

The later release of T2 for new Demo jobs (T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION) was a recorded, post-hoc engineering decision. It does not turn any failed gate into a pass (Section 4.7.2).

# APPENDIX C - DETAILED STATISTICAL RESULTS

## C.1. Per-task results

Table 9.?c lists the task means of C5, T2 and the reference methods for the 41 registered tasks. Each mean is over the 15 runs of a task (3 manifests × 5 Q seeds) for C5 and T2, and over the 3 manifests for the deterministic methods. The per-run rows (615 per configuration) are stored in `outputs/review3/v4_t2_registered_tasks_20261114/T2_ROWS.csv` and in the registered result rows (Appendix A).

Table 9.?c: Task-level mean expected return of C5, T2 and the reference methods on the 41 registered tasks

| Task | Profile | C5 | T2 | Dijkstra | Topology Greedy | DP | T2 − C5 | DP − T2 |
|---|---|---|---|---|---|---|---|---|
| 00 | ACL | 70.037 | 70.767 | 63.787 | 69.196 | 70.767 | 0.730 | 0.000 |
| 01 | ACL | 80.267 | 81.488 | 67.176 | 79.747 | 82.531 | 1.221 | 1.043 |
| 02 | ACL | 79.039 | 79.051 | 66.454 | 69.880 | 79.053 | 0.012 | 0.001 |
| 03 | ACL | 78.143 | 78.701 | 50.045 | 65.104 | 79.453 | 0.558 | 0.752 |
| 04 | ACL | 79.053 | 79.561 | 76.437 | 80.085 | 80.251 | 0.507 | 0.691 |
| 05 | ACL | 63.827 | 64.480 | 50.097 | 56.256 | 64.649 | 0.654 | 0.169 |
| 06 | ACL | 69.180 | 69.508 | 63.406 | 69.508 | 69.508 | 0.328 | 0.000 |
| 07 | ACL | 69.222 | 69.222 | 55.025 | 62.464 | 69.222 | 0.000 | 0.000 |
| 08 | ACL | 70.802 | 71.490 | 69.078 | 70.243 | 71.490 | 0.688 | 0.000 |
| 09 | ACL | 77.172 | 77.254 | 68.985 | 74.996 | 77.396 | 0.082 | 0.143 |
| 10 | KERBEROS | 40.864 | 40.864 | 40.864 | 40.864 | 40.864 | 0.000 | 0.000 |
| 11 | KERBEROS | 35.179 | 36.226 | 36.226 | 36.226 | 36.226 | 1.046 | 0.000 |
| 12 | KERBEROS | 34.496 | 38.904 | 39.500 | 39.500 | 39.500 | 4.408 | 0.596 |
| 13 | KERBEROS | 30.780 | 31.813 | 31.813 | 31.813 | 31.813 | 1.033 | 0.000 |
| 14 | KERBEROS | 31.536 | 34.879 | 35.214 | 35.214 | 35.214 | 3.343 | 0.335 |
| 15 | KERBEROS | 29.532 | 29.532 | 29.532 | 29.532 | 29.532 | 0.000 | 0.000 |
| 16 | KERBEROS | 43.637 | 43.637 | 43.637 | 43.637 | 43.637 | 0.000 | 0.000 |
| 17 | KERBEROS | 39.164 | 39.164 | 39.164 | 39.164 | 39.164 | 0.000 | 0.000 |
| 18 | KERBEROS | 36.153 | 36.153 | 36.153 | 36.153 | 36.153 | 0.000 | 0.000 |
| 19 | KERBEROS | 37.002 | 37.002 | 37.002 | 37.002 | 37.002 | 0.000 | 0.000 |
| 20 | GPO | 2.657 | 4.322 | 4.056 | 4.056 | 4.750 | 1.665 | 0.428 |
| 21 | GPO | 5.598 | 7.808 | 6.894 | 6.894 | 8.031 | 2.210 | 0.223 |
| 22 | GPO | 2.282 | 4.465 | 3.907 | 3.907 | 5.609 | 2.183 | 1.144 |
| 23 | GPO | 5.668 | 7.020 | 4.419 | 4.419 | 7.020 | 1.353 | 0.000 |
| 24 | GPO | 8.797 | 8.797 | 8.328 | 8.328 | 8.797 | 0.000 | 0.000 |
| 25 | GPO | 5.044 | 5.044 | 1.472 | 1.472 | 5.044 | 0.000 | 0.000 |
| 26 | GPO | 8.251 | 8.251 | 7.528 | 7.528 | 8.251 | 0.000 | 0.000 |
| 27 | GPO | 9.972 | 9.972 | 6.809 | 6.809 | 9.972 | 0.000 | 0.000 |
| 28 | GPO | 3.699 | 4.555 | 3.242 | 3.242 | 4.555 | 0.857 | 0.000 |
| 29 | GPO | 5.592 | 5.952 | 3.955 | 3.955 | 5.952 | 0.360 | 0.000 |
| 30 | MIXED | 74.742 | 75.966 | 70.334 | 76.300 | 76.354 | 1.223 | 0.388 |
| 31 | MIXED | 78.869 | 79.190 | 60.989 | 68.749 | 79.298 | 0.321 | 0.108 |
| 32 | MIXED | 67.872 | 71.510 | 57.926 | 68.553 | 71.657 | 3.638 | 0.146 |
| 33 | MIXED | 78.115 | 79.004 | 53.912 | 68.673 | 79.222 | 0.889 | 0.218 |
| 34 | MIXED | 71.617 | 72.741 | 53.378 | 65.054 | 72.986 | 1.125 | 0.245 |
| 35 | MIXED | 60.339 | 61.533 | 52.255 | 60.047 | 61.615 | 1.194 | 0.082 |
| 36 | MIXED | 83.408 | 84.341 | 73.153 | 80.516 | 84.534 | 0.933 | 0.193 |
| 37 | MIXED | 77.365 | 78.501 | 57.096 | 67.852 | 78.665 | 1.136 | 0.165 |
| 38 | MIXED | 60.769 | 63.180 | 55.459 | 62.341 | 63.378 | 2.411 | 0.198 |
| 39 | MIXED | 73.378 | 74.830 | 54.652 | 67.109 | 75.011 | 1.452 | 0.181 |
| 40 | FULL | 70.749 | 72.543 | 55.334 | 66.709 | 72.845 | 1.794 | 0.302 |

## C.2. Tests of the paired T2 evaluation

Table 9.?tt lists the stored results of the three comparison families of the paired T2 evaluation (procedure in Table 3.?st). The exact Wilcoxon p-values are supplementary statistics only; the decisions use the Holm-adjusted permutation p-values.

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

The C5 tests are given in full in Table 59 and Table 5.?d (Section 4.8).

# APPENDIX D - CHOKE AND REMEDIATION DETAILS

## D.1. Distinct chokes and cut sets of the 41 registered tasks

Table 9.?du summarizes how the per-task results of Section 4.9.1 map to distinct edges.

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

## D.2. Decisions of the T2 policy on Demo1

Table 50: Demo1, decisions of the T2 policy; reach probability = probability that the policy reaches the state

| Reach probability | Steps left | Failed edges | Chosen action | Q (chosen) | Runner-up (Q) |
|---|---|---|---|---|---|
| 1.0000 | 8 | 0 | RLD1.ENTRY → RLD1.SVC (GenericAll) | 55.96 | GG_RLD1_W01_ADM → RLAD-WIN01 (40.73) |
| 0.7331 | 7 | 0 | GG_RLD1_W02_ADM → RLAD-WIN02 (AdminTo) | 74.44 | GG_RLD1_W01_ADM → RLAD-WIN01 (54.52) |
| 0.6585 | 6 | 0 | RLAD-WIN02 → RLD1.DA (HasSession) | 89.06 | GG_RLD1_W01_ADM → RLAD-WIN01 (63.81) |
| 0.1968 | 7 | 1 | GG_RLD1_W01_ADM → RLAD-WIN01 (AdminTo) | 30.78 | STOP (0.00) |
| 0.1421 | 6 | 1 | RLAD-WIN01 → RLD1.OPS (HasSession) | 59.60 | STOP (0.00) |
| 0.1176 | 5 | 1 | GG_RLD1_W02_ADM → RLAD-WIN02 (AdminTo) | 76.17 | STOP (0.00) |
| 0.1057 | 4 | 1 | RLAD-WIN02 → RLD1.DA (HasSession) | 88.77 | STOP (0.00) |
| 0.0040 | 5 | 1 | STOP | 0.00 | GG_RLD1_W01_ADM → RLAD-WIN01 (−10.77) |
| 0.0028 | 6 | 1 | STOP | 0.00 | GG_RLD1_W01_ADM → RLAD-WIN01 (−7.03) |

## D.3. Minimal cut sets of the Demo3 representatives

Table 9.?dc lists the verified minimal two-edge cut sets of the two Demo3 representatives (Section 4.12.3). Each set makes Domain Admins unreachable within H = 8 when both edges are removed, while neither edge alone does; every set is proven by the full-model fixed point.

Table 9.?dc: Verified minimal two-edge cut sets of the Demo3 representatives

| Pair | Edge 1 | Edge 2 | ΔP(goal) |
|---|---|---|---|
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN02 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | GPO_APPLY_HOST: GPO → RLAD-WIN02 | 0.4171 |
| RLN3.SVCB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | 0.4171 |
| DUNG.USER | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.8365 |

“GPO” is the GPO RLAD-DEMO3-KG-3X2. The MemberOf relations RLN3.DAA → Domain Admins and RLN3.DAB → Domain Admins, and the membership of DUNG.USER in GG_LAB_COLLECTORINVENTORYADMINS that gives it the AdminTo rights, are reported as supporting relations and never as action chokes.

# APPENDIX E - DEMO3 PROVENANCE AND SYSTEM-VALIDATION SUMMARY

## E.1. Demo3 dataset and overview

Table 9.?eo lists the identifiers of the Demo3 dataset and of the overview from which planner v2 derived its plan.

Table 9.?eo: Demo3 dataset and overview identifiers

| Item | Value |
|---|---|
| ZIP (SHA-256) | bf13d6ba6d844bedb61b0678009d73ee80dfd4d41349e2c91d16f0ee763e53d0 |
| SharpHound collector / data format | 2.17.1.0 / version 6 |
| Overview identifier / contract | f5157cad486c24bc92a60e3b91d99a9c / goal-a-v4-dataset-overview-v1 |
| Scope | 37 enabled entries (3 disabled excluded) × 1 Domain Admins target; same-domain pairs; H = 8; FULL_PROFILE |
| Coverage | 37 of 37 pairs concluded |
| Overview record (SHA-256) | 59aa20738e8f75264701cf6b95e5e3f03fa0c212273638d0d6cc5ddf612dbb1a |
| Evidence manifest (SHA-256) | b862f0586f38741cf1bd76ad718b663e76ae341a5c27e1a987cdedf57088e1e8 |

## E.2. Deep-analysis jobs

The two deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid. Table 9.?ej lists their records.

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
| Result record (SHA-256 prefix) | be1eae2c082273eb… | d5c02d8275056944… |
| Cache key (prefix) | 8351e5a1166d2d86… | 813d60e3437de13c… |
| Identity checks against the frozen runtime | 17 of 17 passed | 17 of 17 passed |
| Classification | engineering Demo evidence, not part of the registered 615 runs | engineering Demo evidence, not part of the registered 615 runs |

## E.3. Demo1 and Demo2 job records

Table 9.?d lists the identifiers of the two Demo jobs that are reported in Sections 4.12.1 and 4.12.2. The values are taken from the stored Demo-readiness record (file `DEMO_READINESS.json` of the evidence package, Appendix A.4). In the same record, the C5 policy on Demo2 fell back in 7 of 49 decisions.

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

## E.4. System-validation summary

The validation of the T2 release and of the full re-run is reported in Table 65, the acceptance checks of the frozen package in Table 4.?fa and the regression run of the whole repository in Table 4.?fr (Section 4.12.4). The acceptance checks passed; the repository regression has 5 failed tests and 24 errors in the backend and 1 failed test in the frontend, which relate to historical or moved fixtures and pre-existing conditions.
