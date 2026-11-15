# CHAPTER 5 - DISCUSSION

## 5.1. Fulfillment of the Objectives

Table 5.?o states how far each specific objective of Section 1.3.2 was met.

Table 5.?o: Specific objectives and their fulfillment

| Objective | Status | Evidence |
|---|---|---|
| 1. MDP formulation with an action mask | Met | Sections 3.4–3.5; exact evaluator and Q ≤ DP invariant (Section 4.4.4) |
| 2. Detection-aware transition and reward model | Met, with simulated probabilities | Sections 3.5.5 and 3.6; sensitivity checks with C5 (Section 4.11) |
| 3. Train tabular Q-learning and evaluate it exactly against DP and the baselines | Met for C5 and T2 on 615 identities each | Sections 4.5–4.8 |
| 4. Verified choke points and minimal cut sets | Met within the model | Sections 4.9–4.10; full-model proofs |

Table 6.?p compares the registered proposal of this capstone project with what the report delivers. Each difference is explained in the cited section.

Table 6.?p: Registered proposal and delivered results

| Proposal item | Delivered | Difference and reason |
|---|---|---|
| Small ADDS lab with intentional misconfigurations | Controlled lab (domain AD.RLADPATH.COM) collected with SharpHound; Demo1 and Demo2 (Section 3.3.1) | The lab is small and is used for illustration, not as the research dataset |
| Graph database (Neo4j) | Not used | The SharpHound JSON is read directly into the fact model and NetworkX; no analysis step needed a graph database |
| AD data from SharpHound, converted into a mathematical graph | SharpHound-compatible intake and an AD fact model (Sections 3.4, 3.3); research results on the ADSynth V2 graph (Section 3.3.2) | Real enterprise AD data are confidential [11]; one synthetic graph, stated as a limitation |
| MDP: states = privileges, actions = techniques | Finite-horizon MDP with 12 action types, STOP and H = 8 (Section 3.5) | — |
| Reward scoring techniques by exploitability and detection probability (MITRE ATT&CK) | Per-action p_s and p_d in the transition and reward (Section 3.6.1); sourced MITRE and audit-evidence table (Table 3.?m); per-technique risk values (Table 5.?r) | Detection risk enters as a per-action probability, so riskier actions are penalized in expectation, but there is no fixed score per technique. No source gives detection probabilities per technique, so none were invented; simulation range of [4] with sensitivity checks run with C5 (Section 4.11) |
| RL agent (e.g., Q-learning or DQN) | Tabular Q-learning with exact evaluation (C5, T2) | Exact DP reference requires a small task universe; no DQN |
| Benchmark against Dijkstra on stealth, detection probability and path value | Return, P(goal), P(detected) of C5, T2, Dijkstra, Topology Greedy and DP (Sections 4.5–4.6) | C5: significant against Dijkstra on ACL and MIXED (test added after the V4 plan). T2: significant against Dijkstra and against the best baseline on ACL, GPO and MIXED. Neither is better on KERBEROS. A "stealth score" is not computed; P(detected) is reported instead |
| Choke points = nodes or edges recurring across high-value paths | Recurrence measured (Section 4.9.2); verified edge chokes, node chokes and cut sets (Sections 4.9.1, 4.9.3) | Recurrence alone also selects unnecessary edges, so every choke is proven by a counterfactual |
| Risk matrix of the misconfigurations | Technique risk matrix (Table 5.?r, Figure 5.?r) | Measured likelihood and impact, without category thresholds |
| Security-posture improvement after remediation | Mean P(goal) reduction of the top-3 remediation sets, about 80% of the baseline (Section 4.10); per-technique reductions (Table 5.?r) | — |
| Training diagnostics (reward convergence) | Checkpoint learning curves and learning reproduction (Sections 4.4.2, 4.7.2, Appendix B) | — |

## 5.2. Answers to the Research Questions

Table 68: Answers to the research questions

| RQ | Answer | Strength of evidence |
|---|---|---|
| RQ1 | Yes. The MDP is fully specified and exactly evaluable. The C5 study, the verification and the sensitivity analyses were re-executed with byte-identical results; Q ≤ DP held in every run. | Strong (code, integrity, reproduction) |
| RQ2 | Yes on the multi-route and GPO profiles; no on KERBEROS. **C5** against the fixed unit-cost shortest-path baseline: ACL +10.6, MIXED +13.7, FULL +15.4; 28 of 41 task wins; KERBEROS −1.08. Significant against Dijkstra on ACL and MIXED (Holm p = 0.0078), not against the best baseline. **T2** on the same identities: +11.1 (ACL), +1.6 (GPO), +15.2 (MIXED) over Dijkstra and +4.4, +1.6, +5.6 over the best baseline, all significant (Holm p ≤ 0.016). | Within one synthetic graph; C5 test against Dijkstra and all T2 tests were specified after the V4 plan |
| RQ3 | **C5** is 1.149 below the optimum on average, with a mean seed SD of 1.040. **T2** is 0.189 below, with a mean seed SD of 0.187. At the level of task means, T2 is at least as good as C5 on all 41 tasks (30 wins, 11 draws) and equals DP on 19 (C5: 11); it is significantly better on ACL and MIXED, not on GPO (Holm p = 0.0625). The comparison combines schedule and a four-times larger training budget. T2 failed four development gates; its fallback rate reaches 0.433 in single runs of the largest task (10.7% in the readiness check). | Paired evaluation on the same graph; not an external holdout |
| RQ4 | Verified chokes exist on 27 of 41 tasks: 67 per-task chokes on 14 distinct edges. The other 14 tasks need cut sets (18 found). Frequently used edges are often not chokes, and policy-based remediation sets were effective only where a single-edge choke existed. | Strong within the model (full-model proofs) |

## 5.3. Interpretation of Policy Performance

**Where the advantage comes from.** The learned policies gain over the fixed unit-cost shortest-path baseline only where tasks offer alternative routes (ACL, MIXED, FULL) or where stopping is worthwhile (GPO). Part of the gain over the fixed plan comes from the execution rule of that baseline, which stops after the first failure. The comparison with Topology Greedy, which re-plans after a failure, isolates what is left:
- **C5** is +3.9 to +4.1 above Topology Greedy on the multi-route profiles, which is not significant after Holm correction;
- **T2** is +4.4 (ACL) and +5.6 (MIXED) above the best baseline, which is significant.

The remaining advantage therefore needs more than branch switching. Two mechanisms are visible in the data:
- **Choosing branches by estimated value.** The Demo1 decision table shows a value-based choice between branches (Section 3.10.7).
- **Stopping.** On GPO, T2 and DP stop in many episodes where the fixed plan continues and is detected (P(detected) 0.213 for T2 against 0.327 for Dijkstra).

These two mechanisms were not separated experimentally.

**Schedule and budget.** T2’s improvement over C5 combines two changes: the smaller step size of the second phase and four times more training episodes. On the development tasks, C5 with the larger budget did not reach the T2 gap (DP − Q 1.279 against 0.416; Section 4.6), which suggests that the schedule matters. On the 615 identities the two effects were not separated, so the improvement is attributed to the T2 configuration as a whole.

**Single-route tasks.** On KERBEROS the exact model has one optimal route, and both baselines equal DP. A learned policy can only match it. The remaining loss (C5 −1.08, T2 −0.09) is estimation error, which the larger T2 budget and schedule reduce but do not remove.

**Myopic Greedy.** The one-step policy is a useful control.
- It is nearly optimal on short single-route tasks: Demo1, and 34 of the 49 OOS tasks, where it equals DP.
- It is very poor on tasks that require accepting short-term cost (Demo2: 10.42 against 27.39 for DP).

The difference between Q and Myopic Greedy is therefore a measure of how much *sequential* reasoning a task requires. The failure of V7 (median Q − Myopic = 0) reflects the composition of the OOS set rather than a defect of the learner.

**Learned values versus exact returns.** A learned Q-value is an estimate. The returns in Chapter 4 are exact evaluations of the greedy policy derived from those estimates, and the two need not agree (Section 3.10.7). That Q never exceeded DP is expected: DP is the exact optimum of the same model. The relevant measure is how much of DP’s value the learned policy recovers.

## 5.4. Specific Contribution and Necessity of RL

**What RL contributes in this project.** Q-learning produces a policy from simulated interaction, without being given the success, failure or detection probabilities. Two features make it useful here:
- **Measurable against the optimum.** Because the tasks are small, the learned policy can be compared with the exact optimum of the same model. This shows how much value a learner of this kind leaves unexploited (DP − Q) and how stable it is across seeds.
- **A behavioral model of an adaptive attacker.** Its exact edge occupancy says which edges such an attacker uses and how often.

The learner is not entirely model-free, however: its candidate set is pruned by a structural reachability filter (Section 3.7.2).

**What RL does not contribute here.**
- **Not needed to find the optimum.** On the tasks of this study, DP computes the optimal policy exactly and quickly, so RL is not needed to obtain the best policy. No benchmark in this project shows that RL is faster or scales better than DP, and no such claim is made. RL may be useful when exact planning is intractable or the transition model is unavailable; this regime was not evaluated in this project (future work F7). What this study measures is whether a policy can be learned and how far it stays from the optimum; the verifier works independently of RL.
- **Not needed for the choke points.** The verifier tests every candidate edge by exact counterfactual removal on the original model, whichever policy proposed it, so the verified chokes do not depend on RL. The learned policy contributes the usage information, the policy hotspots, which ranks candidates and shows how an adaptive attacker behaves. The proof itself comes from the verifier.

**Why RL was still the right object of study.** The proposal asked whether an RL attacker finds better paths than the shortest-path view. Answering that question requires the RL policy itself, evaluated without sampling noise against both the shortest-path view and the optimum. This is what the study provides, within one synthetic graph.

## 5.5. Choke-Point and Remediation Interpretation

**Necessity is different from frequency.** In each registered task, exactly one edge is attempted in every episode by the return-optimal attacker, but it is a verified choke in only 10 of the 41 tasks. Conversely, every verified choke is attempted with an occupancy of at least 0.30. Frequency is therefore a useful way to rank candidates, but it does not decide necessity; only the counterfactual proof does.

**Single chokes and cut sets follow the task structure.**
- The chain-like profiles (KERBEROS, GPO, and 7 ACL tasks) have single-edge chokes.
- The multi-route profiles (MIXED, FULL) have none and need cut sets.

On the 14 tasks without a single-edge choke, no method’s top-3 remediation set closed the goal. Removing the most used edges gives a false sense of closure there.

**Per-task chokes and distinct edges.** The 67 per-task chokes are 14 distinct edges, and one ADD_MEMBER edge into Domain Admins is a choke for 20 entry accounts. For a defender, removing such a shared edge closes the modeled route for many entry points at once.

**What the remediation numbers mean.** The 80% reduction in Section 4.10 is the mean reduction in the goal-reaching probability of the return-optimal policy after removing a method’s top-3 edges. It is measured in the model, for C5 and the reference methods, and it was not re-measured for T2. It is an estimate of the effect inside the model, not a measured reduction of risk in a real network.

## 5.6. Comparison with Related Work

AD attack-graph defence started from identity-snowball analysis with combinatorial optimization [1] and was popularized by BloodHound [2]. Prior AD-defence work optimizes edge blocking against a shortest-path or probabilistic attacker [3], [5], [18], combines learned evaluators with evolutionary diversity optimization [4], [8], removes cross-tier misconfigurations with administrator feedback [7], or co-trains a reinforcement-learning attacker and an RL-assisted evolutionary defender on dynamic AD graphs [6]; deep RL has also been used for attack-path prediction in simulated networks [9]. RL-ADPath takes a complementary angle: it learns an attacker policy in a stochastic model, evaluates it exactly against an optimal reference, and verifies each proposed remediation edge with a counterfactual proof.

It does not optimize a blocking budget, it does not scale to the graph sizes of the cited studies, and its results come from one synthetic graph family [11].

Table 2.1 summarizes the comparison. Within it, the distinctive points of this project are two:
- **The attacker policy is measured against an exact optimum.** Most reviewed studies approximate the attacker [4], [6], [8], [18]; here the gap to the optimum is measured exactly.
- **Remediation edges are verified rather than optimized.** Each candidate is checked by counterfactual analysis instead of being chosen by a blocking budget [3], [5]. Verified chokes receive unreachability proofs, while reachable cases receive bypass witnesses where available. Incomplete checks remain inconclusive.

These points come at the cost of graph size, which is much smaller than in the cited studies.

## 5.7. Practical Implications

Read within its limits (one synthetic graph, simulated probabilities), the work suggests three practical points.

1. **Verify before remediating.** An edge that appears on many attack paths, or that a model attacker uses frequently, is a candidate, not a conclusion. In the Demos, the edge used by every method in every episode was not a choke, while the actual choke was found only by removing each edge from the original model and proving the outcome.
2. **Look for cut sets when no single choke exists.** On tasks with alternative technique families (MIXED, FULL), no single edge removal blocked the goal, and two edges together were required. A remediation plan that removes “the top edge” would give a false sense of closure on such tasks.
3. **Model the attacker as adaptive.** A fixed shortest path, the attacker model of many AD defence studies [5], underestimates attackers who re-plan after a failed step. In the multi-route profiles, the learned C5 attacker reached the goal noticeably more often than the fixed plan (for example P(goal) 0.829 vs 0.686 in MIXED, Table 38). Remediation evaluated only against the shortest path may therefore look more effective than it is.

For research use, the main methodological lesson is to report a learned policy against an exact optimum, with the statistical unit and the development history stated. Without this, small or post-hoc improvements, such as the difference between K1 and T2, can easily be over-read.

## 5.8. Threats to Validity

Table 66: Threats to validity

| Type | Threat | Effect on conclusions | Mitigation in this study |
|---|---|---|---|
| External | One synthetic dataset (ADSynth V2, 387 nodes) plus two small Demo datasets; no real enterprise AD [11] | Results may not transfer to production graphs | Stated everywhere; real holdout listed as future work |
| Construct | 80 labeled augmentation edges and one synthetic service principal name create the entry routes of the five profiles | The number of alternative routes per profile is partly a product of the dataset construction | Augmentation edges are labeled in the data; counts per role reported (Section 3.3.2) |
| External | p_f, p_d ~ U(0, 0.2) are simulation assumptions [18]; no measured per-technique detection rates for AD edges exist. Evaluations of commercial detection products report high visibility for some steps (Kerberoasting visible to every evaluated product [25]; per-step detection 0.0–0.75 by defender capability [26]); these product measurements cannot be converted into per-edge probabilities, and the range of [18] is not validated as representative of any monitoring level; Event 4769 shows that Kerberoasting is auditable [23], but detection studies have very few malicious samples (3 malicious test events in [24]) | Absolute returns and P(detected) are model quantities | p_f/p_d sensitivity (narrow / wide); sign-only comparison |
| Construct | Reward weights −1/+100/−50 come from a non-AD environment [13] | Trade-off between risk and goal is a design choice | Reward sensitivity (det −25 / −100, step −5) |
| Construct | Each technique is abstracted to one action; failed actions cannot be retried; H = 8 is fixed | Some real attack behaviors are not represented | Explicit model specification; fixed H applied equally to all methods |
| Internal | The registered baselines are the fixed Dijkstra plan, which stops at the first failure, and Topology Greedy, which re-plans but ignores probabilities; planners that use the edge probabilities are outside the scope of the study | Q − Dijkstra overstates the benefit of learning over a stronger planner | Q − best baseline (+3.9 to +4.1 on multi-route profiles) is the registered, conservative comparison; DP and Myopic Greedy reported |
| Internal | T2 was released post-hoc after its development gates had failed; its later evaluation on the 615 identities uses the same graph as its development tasks | No external confirmation for T2 | Plan fixed before the T2 runs; status fields in the contract, exports and UI; no “confirmed” wording |
| Internal | C5 and T2 differ in schedule and in training budget (50,000 vs 200,000 episodes) | The T2 improvement cannot be attributed to the schedule alone | Stated with every comparison; development comparison with C5 and K1 at 200,000 episodes reported |
| Internal | Sensitivity analyses and remediation results were measured with C5 only | Their conclusions are not shown for T2 | Labeled as C5 results |
| Construct | The goal-aware filter gives the learner structural knowledge of the task graph | The learner is not entirely model-free | Stated in the method (Section 3.7.2) |
| Internal | Fallback / tie-break by smallest identifier can select STOP at unseen states (not measured) | Possible bias of the learned policy on large tasks | Fallback rate reported (count-based): up to 0.433 per run on the 615 identities; 10.7% in the readiness check |
| Statistical | 10 tasks per profile, 1 FULL task; task-level tests have low power; the 615 runs per configuration are not independent environments | C5 primary test not significant; significance shown for C5 against Dijkstra and for T2 rests on tests specified after the V4 plan | Task as statistical unit; Holm correction [21]; both primary and later tests reported |
| Statistical | Development and OOS p-values come from selection sets | Overstate certainty | Labeled descriptive |
| Scalability | Tabular Q and exact DP require small task universes; the resource gate refuses larger tasks | Not applicable to large real AD graphs as is | Operational gate; stated limitation |
| Reproducibility | All measurements on Windows; two tests need files excluded from version control | Cross-OS behavior unknown | Clean-room on Windows; issues listed |
| Verification | Cut sets larger than two edges are not searched exhaustively | Some minimal defences may be missed | Stated in the verification output |

## 5.9. Lessons Learned

1. **Adaptation pays off where alternative routes exist.** The advantage over the fixed plan disappears when the task has a single route, and against a planner that also re-plans (Topology Greedy) it is smaller.
2. **The exact optimum is the right yardstick.** Reporting DP − Q, rather than claiming that Q “beats” anything, shows how much of the achievable value a learner recovers. On small tasks it recovers all of it (Demo1); over the 41 registered tasks C5 is 1.15 below the optimum on average and T2 0.19.
3. **Schedule and training budget matter.** The same tabular Q-learning with the T2 configuration changed the Demo2 result from 13.88 to 27.22 and reduced the mean gap to the optimum on the 615 identities from 1.15 to 0.19. Whether the schedule or the budget contributes more was not separated on those identities. The development rounds suggest that the step size matters in practice (Section 4.6), which is consistent with the conditions of stochastic approximation [10], [12], but this evaluation does not isolate its effect.
4. **A choke point must be proven, not inferred from usage.** The counterfactual verification turned the analysis from “which edges does a policy use” into “which edges are necessary”. It also showed that on the 14 multi-route tasks no method’s top-3 remediation set blocked the goal, so a cut set was required.

5. **State the evidence layer of every number.** Keeping the original study, the later paired evaluation, the development rounds and the Demos apart, and stating when each plan was fixed, prevents later improvements from being read as if they had been planned from the start.

For research use, the main methodological lesson is to report a learned policy against an exact optimum, with the statistical unit and the development history stated. Without this, small or post-hoc improvements can easily be over-read.
