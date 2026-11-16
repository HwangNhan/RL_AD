"""Chapter 5 rewritten to the final structure (objectives, RQ1, RQ2, RQ3, previous studies, implications, threats,
limitations). Content is carried over from v3.1 Chapter 5 and reorganized; no new result is introduced."""
from mdpatch import sec

F = 'CHAPTER_5_DRAFT.md'

sec(F, '# CHAPTER 5 - DISCUSSION', None, '''
# CHAPTER 5 - DISCUSSION

## 5.1. Fulfillment of the Objectives

Table 5.?o states how far each specific objective of Section 1.3.2 was met.

Table 5.?o: Specific objectives and their fulfillment

| Objective | Status | Evidence |
|---|---|---|
| 1. MDP formulation with an action mask | Met | Sections 3.4–3.5; exact evaluator and Q ≤ DP invariant (Section 4.4.4) |
| 2. Detection-aware transition and reward model | Met, with literature-informed simulation parameters | Sections 3.5.5 and 3.6; sensitivity checks with C5 (Section 4.11) |
| 3. Train tabular Q-learning and evaluate it exactly against DP and the baselines | Met for C5 and T2 on 615 identities each | Sections 4.5–4.8 |
| 4. Verified choke points and minimal cut sets | Met within the model | Sections 4.9–4.10; full-model proofs |
| 5. Coverage-aware automatic analysis | Met on the lab collections; engineering evidence only | Sections 3.9 and 4.12.3 |

Table 6.?p compares the registered proposal of this capstone project with what the report delivers. Each difference is explained in the cited section.

Table 6.?p: Registered proposal and delivered results

| Proposal item | Delivered | Difference and reason |
|---|---|---|
| Small ADDS lab with intentional misconfigurations | Controlled lab (domain AD.RLADPATH.COM) collected with SharpHound; Demo1, Demo2 and Demo3 (Section 3.3.1) | The lab is small and is used for illustration, not as the research dataset |
| Graph database (Neo4j) | Not used | The SharpHound JSON is read directly into the fact model and NetworkX; no analysis step needed a graph database |
| AD data from SharpHound, converted into a mathematical graph | SharpHound-compatible intake and an AD fact model (Sections 3.3, 3.4); research results on the ADSynth V2 graph (Section 3.3.2) | Real enterprise AD data are confidential [11]; one synthetic graph, stated as a limitation |
| MDP: states = privileges, actions = techniques | Finite-horizon MDP with 12 action types, STOP and H = 8 (Section 3.5) | — |
| Reward scoring techniques by exploitability and detection probability (MITRE ATT&CK) | Per-action p_s and p_d in the transition and reward (Section 3.6.1); sourced MITRE and audit-evidence table (Table 3.?m); per-technique risk values (Table 5.?r) | Detection risk enters as a per-action probability, so riskier actions are penalized in expectation, but there is no fixed score per technique. MITRE ATT&CK gives no numeric probabilities, so none were invented; simulation range of [4] with sensitivity checks run with C5 (Section 4.11) |
| RL agent (e.g., Q-learning or DQN) | Tabular Q-learning with exact evaluation (C5, T2) | Exact DP reference requires a small task universe; no DQN |
| Benchmark against Dijkstra on stealth, detection probability and path value | Return, P(goal), P(detected) of C5, T2, Dijkstra, Topology Greedy and DP (Sections 4.5–4.6) | A "stealth score" is not computed; P(detected) is reported instead |
| Choke points = nodes or edges recurring across high-value paths | Recurrence measured (Section 4.9.2); verified edge chokes, node chokes and cut sets (Sections 4.9.1, 4.9.3) | Recurrence alone also selects unnecessary edges, so every choke is proven by a counterfactual |
| Risk matrix of the misconfigurations | Technique risk matrix (Table 5.?r, Figure 5.?r) | Measured likelihood and impact, without category thresholds |
| Security-posture improvement after remediation | Mean P(goal) reduction of the top-3 remediation sets, about 80% of the baseline (Section 4.10); per-technique reductions (Table 5.?r) | — |
| Training diagnostics (reward convergence) | Checkpoint evidence: 15-run reproduction with 51 checkpoints per run, the T2 episode-50,000 gate and the Demo job checkpoints (Sections 4.4.2, 4.7.3) | No full learning trajectory of the original 615 runs is stored |

## 5.2. Discussion of RQ1

RQ1 asked whether an AD snapshot can be transformed into an explicit, reproducible finite-horizon MDP. Within the scope of this project, it can. Every component that determines a result is stated and fixed: the action types and their enabling conditions, the action mask, STOP, the horizon H = 8, the three exclusive outcomes, the probability manifest and the reward. Because the task universes are small, every policy is evaluated exactly, so a result carries no sampling noise from evaluation. The re-execution of all 615 C5 runs with identical Q digests and result rows, and the episode-50,000 gate of the T2 evaluation, show that the construction is reproducible on the platform where it was tested.

Two qualifications follow. First, *explicit* does not mean *realistic*. The failure and detection probabilities are literature-informed simulation parameters: the cited sources support the modeled technique structure and relative observability, but not calibrated per-technique probabilities for an AD environment. Absolute returns and P(detected) are therefore model quantities, and the sensitivity checks only show which conclusions keep their sign when these parameters change. Second, the abstraction is deliberate: one action per technique, no retry after a failure, detection as a terminal event and no combined success-and-alert outcome. These choices make the MDP finite and exactly solvable; they also mean that some attacker behaviors are not represented (Section 5.7).

The value of the formulation lies less in any single number than in what it allows: a learned policy, shortest-path baselines and the optimum can be compared in one environment, and a remediation edge can be tested by removing it from that same environment.

## 5.3. Discussion of RQ2

**Where the advantage comes from.** The learned policies gain over the fixed unit-cost shortest-path baseline only where tasks offer alternative routes (ACL, MIXED, FULL) or where stopping is worthwhile (GPO). Part of the gain over the fixed plan comes from the execution rule of that baseline, which stops after the first failure. The comparison with Topology Greedy, which re-plans after a failure, isolates what is left: for C5 the remaining advantage on the multi-route profiles is not significant after Holm correction, whereas for T2 it is. Two mechanisms are visible in the data:
- **Choosing branches by estimated value.** The Demo1 decision table shows a value-based choice between branches (Section 3.10.7).
- **Stopping.** On GPO, T2 and DP stop in many episodes where the fixed plan continues and is detected.

These two mechanisms were not separated experimentally.

**Schedule and budget.** T2’s improvement over C5 combines two changes: the smaller step size of the second phase and four times more training episodes. On the development tasks, C5 with the larger budget did not reach the T2 gap, which suggests that the schedule matters (Section 4.6). On the 615 identities the two effects were not separated, so the improvement is attributed to the T2 configuration as a whole. T2 was also developed after the C5 results, failed four development and readiness gates and was released post-hoc; its evaluation on the same identities is supplementary and is not an external holdout. No claim is made that T2 is universally superior.

**Single-route tasks.** On KERBEROS the exact model has one optimal route, and both baselines equal DP. A learned policy can only match it. The remaining loss of both configurations is estimation error, which the T2 configuration reduces but does not remove.

**Myopic Greedy.** The one-step policy is a useful control. It is nearly optimal on short single-route tasks (Demo1, and 34 of the 49 OOS tasks, where it equals DP) and very poor on tasks that require accepting a short-term cost (Demo2; the primary representative of Demo3). The difference between Q and Myopic Greedy is therefore a measure of how much *sequential* reasoning a task requires. The failure of V7 (median Q − Myopic = 0) reflects the composition of the OOS set rather than a defect of the learner.

**Learned values versus exact returns.** A learned Q-value is an estimate. The returns in Chapter 4 are exact evaluations of the greedy policy derived from those estimates, and the two need not agree (Section 3.10.7). That Q never exceeded DP is expected: DP is the exact optimum of the same model. The relevant measure is how much of DP’s value the learned policy recovers.

**What RL contributes, and what it does not.** Q-learning produces a policy from simulated interaction, without being given the success, failure or detection probabilities, although its candidate set is pruned by a structural reachability filter (Section 3.7.2). Because the tasks are small, the learned policy can be compared with the exact optimum, which shows how much value a learner of this kind leaves unexploited and how stable it is across seeds; its occupancy also describes which edges an adaptive attacker uses. RL is not needed to find the optimum on these tasks: DP computes it exactly and quickly, and no benchmark in this project shows that RL is faster or scales better than DP. RL may be useful when exact planning is intractable or the transition model is unavailable; that regime was not evaluated (future work F7). RL is not needed for the choke points either, which the verifier proves independently of any policy.

## 5.4. Discussion of RQ3

**Necessity is different from frequency.** In each registered task, exactly one edge is attempted in every episode by the return-optimal attacker, but it is a verified choke in only 10 of the 41 tasks. Conversely, every verified choke is attempted with an occupancy of at least 0.30. Frequency is therefore a useful way to rank candidates, but it does not decide necessity; only the counterfactual proof does. The Demos give the same lesson at the level of a single pair: in Demo1, Demo2 and the Demo3 bypass control, the edge used in every episode is a high-impact edge with a bypass, not a choke.

**Single chokes and cut sets follow the task structure.** The chain-like profiles (KERBEROS, GPO and 7 ACL tasks) have single-edge chokes; the multi-route profiles (MIXED, FULL) have none and need cut sets. On the 14 tasks without a single-edge choke, no method’s top-3 remediation set closed the goal, so removing the most used edges gives a false sense of closure there.

**Per-task chokes and distinct edges.** The 67 per-task chokes are 14 distinct edges, and one ADD_MEMBER edge into Domain Admins is a choke for 20 entry accounts. For a defender, removing such a shared edge closes the modeled route for many entry points at once.

**Coverage-aware automatic analysis.** A deep analysis of one pair answers a question about that pair. The Automatic mode therefore separates two kinds of statement. Dataset-wide structural statements come only from the overview, which verifies every in-scope pair without training and reports its coverage; a choke is called a common blocker only when coverage is complete and it blocks every pair that needs escalation. Deep-analysis results, with returns and the comparison of the four methods, apply to their pair only. Demo3 shows why the distinction matters: one GPO remediation group blocks 30 of the 32 escalation pairs, which a single analyzed pair could neither confirm nor refute, and the bypass-control pair has no single-edge choke even though its most used edge is attempted in every episode.

**Distinct pairs, not incidences.** When one remediation group has two action proofs, counting pairs per proof doubles the apparent reach of the group (60 incidences for 30 pairs on Demo3). Planner v2 ranks by distinct affected pairs and keeps the incidences only as an explanation. This correction changed no result on Demo3, because planner v2 selected the same two pairs and roles, but it removes a ranking criterion that could favor a pair for the wrong reason.

**What the remediation numbers mean.** The 80% reduction in Section 4.10 is the mean reduction in the goal-reaching probability of the return-optimal policy after removing a method’s top-3 edges. It is measured in the model, for C5 and the reference methods, and it was not re-measured for T2. It is an estimate of the effect inside the model, not a measured reduction of risk in a real network.

## 5.5. Comparison with Previous Studies

AD attack-graph defence started from identity-snowball analysis with combinatorial optimization [1] and was popularized by BloodHound [2]. Prior AD-defence work optimizes edge blocking against a shortest-path or probabilistic attacker [3], [5], [18], combines learned evaluators with evolutionary diversity optimization [4], [8], removes cross-tier misconfigurations with administrator feedback [7], or co-trains a reinforcement-learning attacker and an RL-assisted evolutionary defender on dynamic AD graphs [6]; deep RL has also been used for attack-path prediction in simulated networks [9]. RL-ADPath takes a complementary angle: it learns an attacker policy in a stochastic model, evaluates it exactly against an optimal reference, and verifies each proposed remediation edge with a counterfactual proof.

It does not optimize a blocking budget, it does not scale to the graph sizes of the cited studies, and its results come from one synthetic graph family [11].

Table 2.1 summarizes the comparison. Within it, the distinctive points of this project are three:
- **The attacker policy is measured against an exact optimum.** Most reviewed studies approximate the attacker [4], [6], [8], [18]; here the gap to the optimum is measured exactly.
- **Remediation edges are verified rather than optimized.** Each candidate is checked by counterfactual analysis instead of being chosen by a blocking budget [3], [5]. Verified chokes receive unreachability proofs, while reachable cases receive bypass witnesses where available. Incomplete checks remain inconclusive.
- **Coverage is stated.** The automatic overview verifies every in-scope pair of a snapshot and states which pairs were concluded, so a statement about the dataset is never inferred from one entry point.

These points come at the cost of graph size, which is much smaller than in the cited studies.

## 5.6. Practical Implications

Read within its limits (one synthetic graph, literature-informed simulation parameters), the work suggests four practical points.

1. **Verify before remediating.** An edge that appears on many attack paths, or that a model attacker uses frequently, is a candidate, not a conclusion. In the Demos, the edge used by every method in every episode was not a choke, while the actual choke was found only by removing each edge from the original model and proving the outcome.
2. **Look for cut sets when no single choke exists.** On tasks with alternative technique families (MIXED, FULL), no single edge removal blocked the goal, and two edges together were required. A remediation plan that removes “the top edge” would give a false sense of closure on such tasks.
3. **Model the attacker as adaptive.** A fixed shortest path, the attacker model of many AD defence studies [5], underestimates attackers who re-plan after a failed step. In the multi-route profiles, the learned C5 attacker reached the goal noticeably more often than the fixed plan (for example P(goal) 0.829 vs 0.686 in MIXED, Table 38). Remediation evaluated only against the shortest path may therefore look more effective than it is.
4. **Read every result with its scope.** A result for one entry account is not a result for the domain. Dataset-wide statements need the coverage of every in-scope pair, as the automatic overview reports it.

For research use, the main methodological lesson is to report a learned policy against an exact optimum, with the statistical unit, the evidence layer and the development history stated. Without this, small or post-hoc improvements, such as the difference between K1 and T2, can easily be over-read.

## 5.7. Threats to Validity

Table 66: Threats to validity

| Type | Threat | Effect on conclusions | Mitigation in this study |
|---|---|---|---|
| External | One synthetic dataset (ADSynth V2, 387 nodes) plus three small lab collections; no real enterprise AD [11] | Results may not transfer to production graphs | Stated everywhere; real holdout listed as future work |
| Construct | 80 labeled augmentation edges and one synthetic service principal name create the entry routes of the five profiles | The number of alternative routes per profile is partly a product of the dataset construction | Augmentation edges are labeled in the data; counts per role reported (Section 3.3.2) |
| External | p_f, p_d ~ U(0, 0.2) are literature-informed simulation parameters [18]; no measured per-technique detection rates for AD edges exist. Evaluations of commercial detection products report high visibility for some steps (Kerberoasting visible to every evaluated product [25]; per-step detection 0.0–0.75 by defender capability [26]); these product measurements cannot be converted into per-edge probabilities, and the range of [18] is not validated as representative of any monitoring level; Event 4769 shows that Kerberoasting is auditable [23], but detection studies have very few malicious samples (3 malicious test events in [24]) | Absolute returns and P(detected) are model quantities | p_f/p_d sensitivity (narrow / wide); sign-only comparison |
| Construct | Reward weights −1/+100/−50 come from a non-AD environment [13] | Trade-off between risk and goal is a design choice | Reward sensitivity (det −25 / −100, step −5) |
| Construct | Each technique is abstracted to one action; failed actions cannot be retried; H = 8 is fixed | Some real attack behaviors are not represented | Explicit model specification; fixed H applied equally to all methods |
| Internal | The registered baselines are the fixed Dijkstra plan, which stops at the first failure, and Topology Greedy, which re-plans but ignores probabilities; planners that use the edge probabilities are outside the scope of the study | Q − Dijkstra overstates the benefit of learning over a stronger planner | Q − best baseline (+3.9 to +4.1 for C5 on multi-route profiles) is the registered, conservative comparison; DP and Myopic Greedy reported |
| Internal | T2 was developed after the C5 results and released post-hoc after its development gates had failed; its later evaluation on the 615 identities uses the same graph as its development tasks | No external confirmation for T2 | Plan fixed before the T2 runs; status fields in the contract, exports and UI; no “confirmed” wording |
| Internal | C5 and T2 differ in schedule and in training budget (50,000 vs 200,000 episodes) | The T2 improvement cannot be attributed to the schedule alone | Stated with every comparison; development comparison with C5 and K1 at 200,000 episodes reported |
| Internal | Sensitivity analyses and remediation results were measured with C5 only | Their conclusions are not shown for T2 | Labeled as C5 results |
| Construct | The goal-aware filter gives the learner structural knowledge of the task graph | The learner is not entirely model-free | Stated in the method (Section 3.7.2) |
| Internal | Fallback / tie-break by smallest identifier can select STOP at unseen states (frequency not measured) | Possible bias of the learned policy on large tasks | T2 fallback rate reported per run on the 615 identities (up to 0.433); the 10.7% (6/56) and 7.1% (3/42) belong to one Demo-readiness file; a registered C5 fallback figure is unavailable |
| Internal | Automatic mode trains only the planner’s representatives | Deep-analysis metrics describe those pairs, not the dataset | Pair-scope sentence on every result; dataset-wide claims only from the overview coverage |
| Statistical | 10 tasks per profile, 1 FULL task; task-level tests have low power; the 615 runs per configuration are not independent environments | C5 primary test not significant; significance shown for C5 against Dijkstra and for T2 rests on tests specified after the V4 plan | Task as statistical unit; Holm correction [21]; both primary and later tests reported |
| Statistical | Development and OOS statistics come from selection sets or the same graph | Overstate certainty | Labeled descriptive (Table 3.?st) |
| Scalability | Tabular Q and exact DP require small task universes; the resource gate refuses larger tasks | Not applicable to large real AD graphs as is | Operational gate; stated limitation |
| Reproducibility | All measurements on Windows; some repository tests depend on historical or moved fixtures | Cross-OS behavior unknown; the repository suite is not fully green | Frozen-package acceptance separated from the full regression (Section 4.12.4) |
| Verification | Cut sets larger than two edges are not searched exhaustively | Some minimal defences may be missed | Stated in the verification output |

## 5.8. Limitations

The threats above reduce to five limitations of what this study can claim.
1. **One synthetic graph.** All research, development and OOS results come from one ADSynth graph; the lab collections only illustrate the application.
2. **Model parameters.** The probabilities are literature-informed simulation parameters and the reward weights come from a non-AD environment, so absolute values are model quantities.
3. **Statistical strength.** With 10 tasks per profile, the primary C5 test has no Holm-adjusted p < 0.05; the significant results come from tests added after the V4 plan or from the post-hoc T2 configuration.
4. **Scale.** Exact DP and exact verification restrict the analysis to small task universes; the Demo resource gate refuses larger tasks.
5. **Verification depth.** Single-edge chokes and minimal two-edge cut sets are searched exhaustively; larger cut sets are not.

Chapter 6 lists these limitations with the future work that would address them.
''', 'Chapter 5 reorganized to: 5.1 objectives (objective 5 added), 5.2 RQ1, 5.3 RQ2 (with the role of RL), 5.4 RQ3 (incl. coverage, distinct pairs vs incidences, Demo3), 5.5 previous studies, 5.6 practical implications, 5.7 threats (probability wording, fallback labels, representative threat, test status), 5.8 limitations. The RQ answer table that repeated Chapter 4 numbers was removed; Lessons Learned folded into 5.6.', 'Chapter 5')
