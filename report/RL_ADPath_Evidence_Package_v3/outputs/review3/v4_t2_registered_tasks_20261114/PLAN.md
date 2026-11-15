# T2 Staged on the 615 registered identities: analysis plan

Date: 2026-11-14. Written and hashed **before any T2 run on these tasks**.

**Status:** this analysis comes after the V4 study. It is not part of the V4 pre-registration. Its rules are fixed here, before the runs. The 41 registered tasks were not used to develop or select T2, which was selected on the 21 development tasks D01–D21, a set disjoint from these tasks.

## Question

How does the T2 Staged policy perform on exactly the 615 identities of the registered study (41 tasks × 3 manifests × 5 Q seeds)? It is compared with:
- C5, the locked registered rows;
- the fixed Dijkstra plan, which is the benchmark of the registered proposal;
- Topology Greedy;
- DP.

## Inputs (read-only)

| Input | Identity |
|---|---|
| Dataset | `datasets/ad_final_adsynth_v2.jsonl`, SHA-256 5859eabe… |
| Task plan | TASK_PLAN_V4.json, SHA c6024a4b…; manifests 20261104/05/06; Q seeds 101–105 |
| Locked C5 rows | `rl_goal_a_v4_completion_v1/full_runs_v4/rows` (615) |
| T2 | the production contract `goal-a-v4-demo-q-policy-t2-staged-v1`: 200,000 episodes; coefficient 0.5 for episodes 1–50,000 and 0.1 for 50,001–200,000; all other settings frozen C5 |

## Procedure

For each identity:
- the task and environment are built exactly as in the registered study (`build_research_task`, `make_env`);
- DP, Dijkstra and Topology Greedy are evaluated exactly;
- T2 is trained with `grounded_v4_q_policy.train` and a checkpoint at episode 50,000;
- the final T2 table is evaluated exactly with the **same greedy inference as the registered C5 rows**: argmax Q over the legal real actions plus STOP, ties broken by the smallest identifier, and an unseen state gets the smallest identifier.

**Recorded per run:**
- the return, P(goal), P(detected) and P(stop) of T2;
- DP − T2;
- the unseen-state fallback rate of the evaluated decisions;
- whether the initial action is STOP;
- the Q SHA values.

## Reproduction gate (must pass before any result is reported)

1. The T2 checkpoint at episode 50,000 must have the Q SHA-256 of the locked C5 row of the same identity, for all 615 identities. This proves that the pipeline is the registered one.
2. DP, Dijkstra and Topology Greedy must equal the locked rows within 1e-9.
3. No run may have T2 > DP + 1e-9.

If any gate fails, no T2 result is reported.

## Analysis (fixed now)

**Unit:** the task, meaning the mean over its 15 runs.

**Tests:** for each of the four profiles with 10 tasks (ACL, KERBEROS, GPO, MIXED), the procedure is the V4 one:
- an exact two-sided sign-flip permutation test of the mean task-level difference;
- Holm over the four profiles, applied within each comparison family;
- a 95% t-interval;
- an exact Wilcoxon test.

FULL (1 task) is descriptive only.

**Comparison families:**
- (a) T2 − Dijkstra, the proposal benchmark;
- (b) T2 − best baseline, where the best baseline is the larger of Dijkstra and Topology Greedy per run;
- (c) T2 − C5, which asks whether T2 changes the registered C5 result.

**Descriptive outputs:**
- per-profile means of return, P(goal), P(detected) and DP − Q;
- task-level W/D/L with tolerance 1e-9;
- the number of tasks with T2 = DP;
- the median and maximum fallback rate;
- the count of initial STOP choices.

**Reporting:** every result is reported as computed, including results unfavourable to T2. The C5 results of the registered study are not changed, and this analysis does not replace them.
