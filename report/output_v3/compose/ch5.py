from common import body as _body, remap, apply, write

C5, C6 = 'CHAPTER_5_DRAFT.md', 'CHAPTER_6_DRAFT.md'


def B(name, heading):
    return remap(_body(name, heading))


align = B(C6, '### 6.3.1. Alignment with the registered proposal')
align = apply(align, [
    ('Table 6.?p compares the registered proposal of this capstone project with what the report delivers. The differences are deliberate, and each is explained in the cited section.',
     'Table 6.?p compares the registered proposal of this capstone project with what the report delivers. Each difference is explained in the cited section.'),
    ('| AD data from SharpHound, converted into a mathematical graph |',
     '| Small ADDS lab with intentional misconfigurations | Controlled lab (domain AD.RLADPATH.COM) collected with SharpHound; Demo1 and Demo2 (Section 3.3.1) | The lab is small and is used for illustration, not as the research dataset |\n| Graph database (Neo4j) | Not used | The SharpHound JSON is read directly into the fact model and NetworkX; no analysis step needed a graph database |\n| AD data from SharpHound, converted into a mathematical graph |'),
    ('No source gives detection probabilities per technique, so none were invented; simulation range of [4] with sensitivity checks (Section 4.11) |',
     'Detection risk enters as a per-action probability, so riskier actions are penalized in expectation, but there is no fixed score per technique. No source gives detection probabilities per technique, so none were invented; simulation range of [4] with sensitivity checks run with C5 (Section 4.11) |'),
    ('| Return, P(goal), P(detected) of Q, Dijkstra, Topology Greedy and DP (Section 4.5) | Against Dijkstra, significant on ACL and MIXED (Holm-adjusted p = 0.0078; test added after the V4 plan); against the best baseline, not significant |',
     '| Return, P(goal), P(detected) of C5, T2, Dijkstra, Topology Greedy and DP (Sections 4.5–4.6) | C5: significant against Dijkstra on ACL and MIXED (test added after the V4 plan). T2: significant against Dijkstra and against the best baseline on ACL, GPO and MIXED. Neither is better on KERBEROS. A "stealth score" is not computed; P(detected) is reported instead |')], 'align')

S51 = f'''# CHAPTER 5 - DISCUSSION

## 5.1. Fulfillment of the Objectives

Table 5.?o states how far each specific objective of Section 1.3.2 was met.

Table 5.?o: Specific objectives and their fulfillment

| Objective | Status | Evidence |
|---|---|---|
| 1. MDP formulation with an action mask | Met | Sections 3.4–3.5; exact evaluator and Q ≤ DP invariant (Section 4.4.4) |
| 2. Detection-aware transition and reward model | Met, with simulated probabilities | Sections 3.5.5 and 3.6; sensitivity checks with C5 (Section 4.11) |
| 3. Train tabular Q-learning and evaluate it exactly against DP and the baselines | Met for C5 and T2 on 615 identities each | Sections 4.5–4.8 |
| 4. Verified choke points and minimal cut sets | Met within the model | Sections 4.9–4.10; full-model proofs |

{align}'''

rq = B(C6, '## 6.4. Main Findings').split('Four findings deserve emphasis.')[0].strip()
rq = apply(rq, [
    ('| RQ1 | Yes. The MDP is fully specified and exactly evaluable. All results reproduce byte-for-byte; Q ≤ DP held in every run. |',
     '| RQ1 | Yes. The MDP is fully specified and exactly evaluable. The C5 study, the verification and the sensitivity analyses were re-executed with byte-identical results; Q ≤ DP held in every run. |'),
    ('| RQ2 | On multi-route profiles the learned policy obtained higher expected returns than the fixed fewest-hop plan: ACL +10.6, MIXED +13.7, FULL +15.4, overall +6.22, 28 of 41 task wins. Against Topology Greedy, which also re-plans after a failure, the gain is smaller (+3.9, +4.1, +4.0). On the single-chain KERBEROS profile it was slightly lower (−1.08). Against Dijkstra, the proposal benchmark, the gain is significant on ACL and MIXED (Holm-adjusted p = 0.0078); against the best baseline, no profile is significant for C5. T2 on the same identities: +11.1 (ACL), +1.6 (GPO), +15.2 (MIXED) over Dijkstra and +4.4, +1.6, +5.6 over the best baseline, all significant (Holm-adjusted p ≤ 0.016). | C5: significant against the proposal benchmark on ACL and MIXED. T2: significant against Dijkstra and the best baseline on ACL, GPO and MIXED |',
     '| RQ2 | Yes on the multi-route and GPO profiles; no on KERBEROS. **C5** against the fixed unit-cost shortest-path baseline: ACL +10.6, MIXED +13.7, FULL +15.4; 28 of 41 task wins; KERBEROS −1.08. Significant against Dijkstra on ACL and MIXED (Holm p = 0.0078), not against the best baseline. **T2** on the same identities: +11.1 (ACL), +1.6 (GPO), +15.2 (MIXED) over Dijkstra and +4.4, +1.6, +5.6 over the best baseline, all significant (Holm p ≤ 0.016). | Within one synthetic graph; C5 test against Dijkstra and all T2 tests were specified after the V4 plan |'),
    ('| RQ3 | C5 stayed 1.15 below the optimum on average, with high seed variance on some tasks, caused by the 0.5/√n step size. T2 reduced the development gap to 0.42 and the median seed std to 0.037. On the 615 registered identities it reduced DP − Q from 1.149 to 0.189 and was at least as good as C5 on all 41 tasks (significantly better on ACL and MIXED). It failed G5, V1/V7 and D4 during development, and in the readiness check it fell back on unseen states in 10.7% of its decisions. | T2 on the registered identities: plan hashed before the runs; the development gates remain failed |',
     '| RQ3 | **C5** is 1.149 below the optimum on average, with a mean seed SD of 1.040. **T2** is 0.189 below, with a mean seed SD of 0.187. T2 is at least as good as C5 on all 41 tasks and equals DP on 19 (C5: 11); it is significantly better on ACL and MIXED. The comparison combines schedule and a four-times larger training budget. T2 failed four development gates; its fallback rate reaches 0.433 in single runs of the largest task (10.7% in the readiness check). | Paired evaluation on the same graph; not an external holdout |'),
    ('| RQ4 | Verified chokes exist on 27 of 41 tasks (67 in total); 14 tasks need cut sets (18 found). Frequently used edges are often not chokes. Policy-based remediation sets were effective only where a single-edge choke existed. |',
     '| RQ4 | Verified chokes exist on 27 of 41 tasks: 67 per-task chokes on 14 distinct edges. The other 14 tasks need cut sets (18 found). Frequently used edges are often not chokes, and policy-based remediation sets were effective only where a single-edge choke existed. |')], 'rq')
S52 = f'''## 5.2. Answers to the Research Questions

{rq}'''

myopic = _body(C5, '## 5.13. Discussion')
myo = myopic[myopic.index('**Myopic Greedy.**'):myopic.index('**RQ4 (chokes vs hotspots).**')].strip()
S53 = f'''## 5.3. Interpretation of Policy Performance

**Where the advantage comes from.** The learned policies gain over the fixed unit-cost shortest-path baseline only where tasks offer alternative routes (ACL, MIXED, FULL) or where stopping is worthwhile (GPO). Part of the gain over the fixed plan comes from the execution rule of that baseline, which stops after the first failure. The comparison with Topology Greedy, which re-plans after a failure, isolates what is left:
- **C5** is +3.9 to +4.1 above Topology Greedy on the multi-route profiles, which is not significant after Holm correction;
- **T2** is +4.4 (ACL) and +5.6 (MIXED) above the best baseline, which is significant.

The remaining advantage therefore needs more than branch switching. Two mechanisms are visible in the data:
- **Choosing branches by estimated value.** The Demo1 decision table shows a value-based choice between branches (Section 3.10.7).
- **Stopping.** On GPO, T2 and DP stop in many episodes where the fixed plan continues and is detected (P(detected) 0.213 for T2 against 0.327 for Dijkstra).

These two mechanisms were not separated experimentally.

**Schedule and budget.** T2’s improvement over C5 combines two changes: the smaller step size of the second phase and four times more training episodes. On the development tasks, C5 with the larger budget did not reach the T2 gap (DP − Q 1.279 against 0.416; Section 4.6), which suggests that the schedule matters. On the 615 identities the two effects were not separated, so the improvement is attributed to the T2 configuration as a whole.

**Single-route tasks.** On KERBEROS the exact model has one optimal route, and both baselines equal DP. A learned policy can only match it. The remaining loss (C5 −1.08, T2 −0.09) is estimation error, which the larger T2 budget and schedule reduce but do not remove.

{myo}

**Learned values versus exact returns.** A learned Q-value is an estimate. The returns in Chapter 4 are exact evaluations of the greedy policy derived from those estimates, and the two need not agree (Section 3.10.7). That Q never exceeded DP is expected: DP is the exact optimum of the same model. The relevant measure is how much of DP’s value the learned policy recovers.'''

S54 = '''## 5.4. Specific Contribution and Necessity of RL

**What RL contributes in this project.** Q-learning produces a policy from simulated interaction, without being given the success, failure or detection probabilities. Two features make it useful here:
- **Measurable against the optimum.** Because the tasks are small, the learned policy can be compared with the exact optimum of the same model. This shows how much value a learner of this kind leaves unexploited (DP − Q) and how stable it is across seeds.
- **A behavioral model of an adaptive attacker.** Its exact edge occupancy says which edges such an attacker uses and how often.

The learner is not entirely model-free, however: its candidate set is pruned by a structural reachability filter (Section 3.7.2).

**What RL does not contribute here.**
- **Not needed to find the optimum.** On the tasks of this study, DP computes the optimal policy exactly and quickly, so RL is not needed to obtain the best policy. No benchmark in this project shows that RL is faster or scales better than DP, and no such claim is made. RL would be needed where the model is too large for DP or is unknown. That regime was not tested; it is future work (F7).
- **Not needed for the choke points.** The verifier tests every candidate edge by exact counterfactual removal on the original model, whichever policy proposed it, so the verified chokes do not depend on RL. The learned policy contributes the usage information, the policy hotspots, which ranks candidates and shows how an adaptive attacker behaves. The proof itself comes from the verifier.

**Why RL was still the right object of study.** The proposal asked whether an RL attacker finds better paths than the shortest-path view. Answering that question requires the RL policy itself, evaluated without sampling noise against both the shortest-path view and the optimum. This is what the study provides, within one synthetic graph.'''

S55 = '''## 5.5. Choke-Point and Remediation Interpretation

**Necessity is different from frequency.** In each registered task, exactly one edge is attempted in every episode by the return-optimal attacker, but it is a verified choke in only 10 of the 41 tasks. Conversely, every verified choke is attempted with an occupancy of at least 0.30. Frequency is therefore a useful way to rank candidates, but it does not decide necessity; only the counterfactual proof does.

**Single chokes and cut sets follow the task structure.**
- The chain-like profiles (KERBEROS, GPO, and 7 ACL tasks) have single-edge chokes.
- The multi-route profiles (MIXED, FULL) have none and need cut sets.

On the 14 tasks without a single-edge choke, no method’s top-3 remediation set closed the goal. Removing the most used edges gives a false sense of closure there.

**Per-task chokes and distinct edges.** The 67 per-task chokes are 14 distinct edges, and one ADD_MEMBER edge into Domain Admins is a choke for 20 entry accounts. For a defender, removing such a shared edge closes the modeled route for many entry points at once.

**What the remediation numbers mean.** The 80% reduction in Section 4.10 is the mean reduction in the goal-reaching probability of the return-optimal policy after removing a method’s top-3 edges. It is measured in the model, for C5 and the reference methods, and it was not re-measured for T2. It is an estimate of the effect inside the model, not a measured reduction of risk in a real network.'''

prior = myopic[myopic.index('**Relation to prior work.**'):].strip()
prior = prior.replace('**Relation to prior work.** ', '')
S56 = f'''## 5.6. Comparison with Related Work

{prior}

Table 2.1 summarizes the comparison. Within it, the distinctive points of this project are two:
- **The attacker policy is measured against an exact optimum.** Most reviewed studies approximate the attacker [4], [6], [8], [18]; here the gap to the optimum is measured exactly.
- **Remediation edges are verified rather than optimized.** Each candidate edge receives a proof of necessity, instead of being chosen by a blocking budget [3], [5].

These points come at the cost of graph size, which is much smaller than in the cited studies.'''

impl = B(C6, '### 6.4.1. Implications for defenders and analysts')
impl = apply(impl, [('Read within its limits, the work suggests three practical points.', 'Read within its limits (one synthetic graph, simulated probabilities), the work suggests three practical points.')], 'impl')
S57 = f'''## 5.7. Practical Implications

{impl}'''

thr = B(C5, '## 5.14. Threats to Validity')
thr = apply(thr, [
    ('(Kerberoasting visible to every evaluated product [25]; per-step detection 0.0–0.75 by defender capability [26]), so the range of [18] describes a weakly monitored domain;',
     '(Kerberoasting visible to every evaluated product [25]; per-step detection 0.0–0.75 by defender capability [26]); these product measurements cannot be converted into per-edge probabilities, and the range of [18] is not validated as representative of any monitoring level;'),
    ('| Internal | T2 was released post-hoc after its gates had failed; development and OOS tasks share one graph | No confirmatory evidence for T2 | Status fields in the contract, exports and UI; no “confirmed” wording |',
     '| Internal | T2 was released post-hoc after its development gates had failed; its later evaluation on the 615 identities uses the same graph as its development tasks | No external confirmation for T2 | Plan fixed before the T2 runs; status fields in the contract, exports and UI; no “confirmed” wording |\n| Internal | C5 and T2 differ in schedule and in training budget (50,000 vs 200,000 episodes) | The T2 improvement cannot be attributed to the schedule alone | Stated with every comparison; development comparison with C5 and K1 at 200,000 episodes reported |\n| Internal | Sensitivity analyses and remediation results were measured with C5 only | Their conclusions are not shown for T2 | Labeled as C5 results |\n| Construct | The goal-aware filter gives the learner structural knowledge of the task graph | The learner is not entirely model-free | Stated in the method (Section 3.7.2) |'),
    ('| Internal | Fallback / tie-break by smallest identifier can select STOP at unseen states (not measured) | Possible bias of the learned policy on large tasks | Fallback rate reported per job; known limitation 10.7% |',
     '| Internal | Fallback / tie-break by smallest identifier can select STOP at unseen states (not measured) | Possible bias of the learned policy on large tasks | Fallback rate reported (count-based): up to 0.433 per run on the 615 identities; 10.7% in the readiness check |'),
    ('| Statistical | 10 tasks per profile, 1 FULL task; task-level tests have low power; no Holm p < 0.05 [21] | No confirmed superiority claim | Corrected task-level analysis; descriptive wording |',
     '| Statistical | 10 tasks per profile, 1 FULL task; task-level tests have low power; the 615 runs per configuration are not independent environments | C5 primary test not significant; significance shown for C5 against Dijkstra and for T2 rests on tests specified after the V4 plan | Task as statistical unit; Holm correction [21]; both primary and later tests reported |')], 'thr')
S58 = f'''## 5.8. Threats to Validity

{thr}'''

lessons = B(C6, '## 6.4. Main Findings').split('Four findings deserve emphasis.')[1].split('### 6.4.1.')[0].strip()
lessons = apply(lessons, [
    ('1. **Adaptation pays off where alternative routes exist.** The advantage of the learned policy over the fixed plan comes from re-planning after a failure, and it disappears when the task has a single route. Against a planner that also re-plans by hop count (Topology Greedy), the advantage is smaller, about 4 points on the multi-route profiles.',
     '1. **Adaptation pays off where alternative routes exist.** The advantage over the fixed plan disappears when the task has a single route, and against a planner that also re-plans (Topology Greedy) it is smaller.'),
    ('shows how much of the achievable value a model-free learner recovers. On small tasks it recovers all of it (Demo1); over the 41 registered tasks it is 1.15 below the optimum on average and equal to it on 11.',
     'shows how much of the achievable value a learner recovers. On small tasks it recovers all of it (Demo1); over the 41 registered tasks C5 is 1.15 below the optimum on average and T2 0.19.'),
    ('3. **Step-size design matters as much as the algorithm.** The same tabular Q-learning with a different schedule changed the Demo2 result from 13.88 to 27.22. The convergence conditions of stochastic approximation [10], [12] are therefore a practical concern, not only a theoretical one.',
     '3. **Schedule and training budget matter.** The same tabular Q-learning with the T2 configuration changed the Demo2 result from 13.88 to 27.22 and reduced the mean gap to the optimum on the 615 identities from 1.15 to 0.19. Whether the schedule or the budget contributes more was not separated on those identities. The step-size conditions of stochastic approximation [10], [12] are therefore a practical concern, not only a theoretical one.')], 'lessons')
S59 = f'''## 5.9. Lessons Learned

{lessons}

5. **State the evidence layer of every number.** Keeping the original study, the later paired evaluation, the development rounds and the Demos apart, and stating when each plan was fixed, prevents later improvements from being read as if they had been planned from the start.

For research use, the main methodological lesson is to report a learned policy against an exact optimum, with the statistical unit and the development history stated. Without this, small or post-hoc improvements can easily be over-read.'''

CH5 = '\n\n'.join([S51, S52, S53, S54, S55, S56, S57, S58, S59])
write('CHAPTER_5_DRAFT.md', CH5)
