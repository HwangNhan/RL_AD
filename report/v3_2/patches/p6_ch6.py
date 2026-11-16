"""Chapter 6 rewritten to the final structure. No new result is introduced; every number is taken from Chapter 4."""
from mdpatch import sec

F = 'CHAPTER_6_DRAFT.md'

sec(F, '# CHAPTER 6 - CONCLUSION AND FUTURE WORK', None, '''
# CHAPTER 6 - CONCLUSION AND FUTURE WORK

## 6.1. Summary

The project set out to apply reinforcement learning to predict attack paths and identify security choke points in Active Directory environments. AD privilege escalation towards Domain Admins was formulated as a finite-horizon MDP over SharpHound-style facts, following the attacker model of [18] and the reward of [13]. Tabular Q-learning attackers [10], [12] were compared under exact evaluation with the fixed unit-cost shortest-path baseline (Dijkstra [19]), Topology Greedy, Myopic Greedy and the exact DP optimum. The original C5 study ran 615 training runs on 41 tasks of a synthetic ADSynth graph [11] under the pre-registered V4 plan; T2, developed afterwards, was evaluated on the same 615 identities under a plan fixed before its runs. An exact counterfactual verification separated policy hotspots, high-impact edges, verified single-edge chokes and minimal cut sets, and a coverage-aware automatic analysis applied the structural part of this verification to every in-scope pair of an uploaded snapshot. The software was frozen as a tagged commit, and the report evidence is kept as a separate, digest-checked snapshot.

## 6.2. Answer to RQ1

*Can an Active Directory snapshot be transformed into an explicit, reproducible finite-horizon Markov Decision Process for attack-path analysis?*

Yes, within the stated abstraction. The MDP has 12 action types, an exact action mask, a voluntary STOP, three exclusive outcomes per attempt, a fixed horizon H = 8 and the C5 Frozen reward, all fixed in code and identified by digests. All 615 C5 runs were re-executed with identical Q digests and result rows and a maximum metric difference of 0.0, and Q ≤ DP held in every evaluated run. The failure and detection probabilities are literature-informed simulation parameters, not calibrated rates, so the model is explicit and reproducible but not a measured description of a real network.

## 6.3. Answer to RQ2

*How does tabular Q-learning compare with shortest-path baselines and the exact dynamic-programming optimum under the same model, reward and horizon?*

It depends on the structure of the task. In the original C5 study, Q-learning exceeded the fixed Dijkstra plan on every ACL and MIXED task (Holm-adjusted p = 0.0078 in a test added after the V4 plan), was not significantly better than the stronger of Dijkstra and Topology Greedy, lost slightly on the single-chain KERBEROS tasks and stayed 1.149 below the optimum on average. The T2 configuration, developed afterwards and evaluated on the same identities, stayed 0.189 below the optimum, equaled it on 19 of 41 tasks, was at least as good as C5 on every task at the task level (30 wins, 11 draws, 0 losses), varied less across seeds and was significantly better than both baselines on ACL, GPO and MIXED. T2 combines a different schedule with four times the training budget, is post-hoc and was not evaluated on an external holdout; KERBEROS shows no significant difference and FULL is descriptive only.

## 6.4. Answer to RQ3

*Which modeled action edges are verified security choke points, and how can a coverage-aware automatic analysis distinguish them from policy hotspots and bypassable high-impact edges?*

A modeled action edge is a verified choke point when removing it alone makes Goal A unreachable within H = 8, proven on the full model. On the 41 registered tasks, 67 per-task chokes on 14 distinct edges and 18 minimal two-edge cut sets were proven by the fixed point; the multi-route tasks have no single-edge choke. Frequently used edges are often not chokes: the most-used edge of the optimal attacker was a choke in only 10 of 41 tasks. The automatic analysis keeps the categories apart by verifying every in-scope pair structurally before any training, reporting its coverage, counting distinct affected pairs rather than proof incidences, and training only representative pairs whose results are stated for that pair. On Demo3 it concluded 37 of 37 pairs, found one GPO remediation group blocking 30 of the 32 escalation pairs and selected a bypass-control pair whose most-used edge has a bypass.

## 6.5. Scientific Contributions

- **S1.** An explicit, exactly evaluable finite-horizon MDP of AD privilege escalation with 12 action types, stochastic failure and detection [18], voluntary STOP and a fixed horizon applied identically to all methods (Sections 3.4–3.6).
- **S2.** A comparison protocol in which a learned policy [12], a fixed and a re-planning shortest-path baseline [19], a one-step policy and the exact optimum [10] are evaluated without sampling noise in the same environment, with the invariant Q ≤ DP enforced (Sections 3.8 and 4.4.4).
- **S3.** A task-level analysis of C5 (original study) and T2 (paired evaluation) on the same 615 identities, with the statistical procedure of each evidence layer stated, showing where adaptive behavior helps (multi-route tasks) and where it does not (single-chain tasks) (Sections 3.11 and 4.5–4.8).
- **S4.** A diagnosis that points to the step size as an important factor in the instability of tabular Q-learning, with a schedule outside the classical convergence conditions [10], [12], and a staged configuration (T2) reported with its failed gates, its larger budget and its post-hoc status (Sections 3.7, 4.6 and 4.7; Appendix B).
- **S5.** A verified-choke methodology, complementary to edge-blocking optimization [3], [5]: single-edge counterfactuals from the original model, full-model proofs, minimal cut sets and an explicit separation of hotspots from chokes (Sections 3.10 and 4.9).

## 6.6. Engineering Contributions

- **E1.** A fail-closed analysis application with content-addressed datasets, contract-complete cache identities, provenance-checked graphs and reproducible exports (Sections 3.2 and 3.12).
- **E2.** A coverage-aware Automatic mode: a dataset overview that verifies every in-scope pair without training, and structural planner v2, which ranks representatives by distinct affected pairs and runs them as a resumable queue with strict job reuse (Sections 3.9 and 4.12.3).
- **E3.** A reproducibility discipline: locked sources, pre-registered plans, Q-table digests, clean-room replication, a tagged code freeze and a separate, digest-checked report evidence snapshot (Sections 3.12, 4.4 and 4.12.4; Appendices A and E).

## 6.7. Remaining Limitations

Table 69: Main limitations

| Area | Limitation |
|---|---|
| Data | All research, development and OOS tasks come from one synthetic ADSynth graph (387 nodes), in which 80 labeled augmentation edges and one synthetic service principal name create the entry routes of the profiles (Section 3.3.2). The three Demo datasets are small lab collections used for illustration (Section 3.3.1). No real enterprise AD collection was analyzed. |
| Model assumptions | Failure and detection probabilities are literature-informed simulation parameters, uniform in [0, 0.2] [18], because no published source measures them per AD technique. Evaluations of commercial detection products show that real detection depends strongly on the monitoring in place [25], [26], so absolute returns and P(detected) are model quantities; the reward weights follow a non-AD environment [13]. Detection always ends an episode, and an attempt cannot both succeed and be detected. Each technique is one action; failed actions are not retried; MemberOf changes only through ADD_MEMBER. |
| Baselines | The registered baselines are the fixed Dijkstra plan, which stops at the first failure, and Topology Greedy, which re-plans but ignores probabilities. Planners that use the edge probabilities, such as Dijkstra on −ln p_s distances [3], are outside the scope of this study. Myopic Greedy appears only in the Demo and development analyses. |
| Statistics | 10 tasks per profile and one FULL task. For C5, the test against Dijkstra (significant on ACL and MIXED) was added after the V4 plan, and the primary V4 test against the best baseline has no Holm-adjusted p < 0.05. The T2 tests follow a plan written after the C5 results were known. The sensitivity analyses and remediation results cover C5 only. The development and OOS statistics are descriptive. |
| T2 status | Developed after the C5 results; post-hoc engineering release after failed development and readiness gates (G5, V1, V7, D4); evaluated afterwards on the 615 registered identities of the same graph, not on an external holdout; four times the C5 training budget, so schedule and budget are not separated; per-run fallback up to 0.433 on the 615 identities; no convergence guarantee. |
| Automatic analysis | At most three choke representatives and one bypass control are trained; their results hold for their pairs only. Cross-domain pairs and targets other than Domain Admins are not analyzed. |
| Implementation | The smallest-identifier fallback can rank STOP before some actions (frequency not measured). Some repository tests depend on historical or moved fixtures, so the full suite is not green. Measurements were taken on Windows only. |
| Scalability | Tabular learning, exact DP and exact verification require small task universes. The Demo resource gate refuses tasks above 2,000 universe states, so large real AD graphs cannot be analyzed by the current Demo. |
| Verification | Cut sets larger than two edges are not searched exhaustively. Results are proofs within the model, not within a real network. |
| Scope relative to the reviewed methods | Deep RL with PPO, neural-network- and GNN-approximated DP, EDO and NSP kernelization, reviewed in Chapter 2, were not implemented. |

## 6.8. Prioritized Future Work

Each item below is stated with the result that would count as completion.

Table 70: Future work with acceptance criteria

| # | Work item | Acceptance criterion |
|---|---|---|
| F1 | Fresh confirmatory holdout | A new SharpHound collection from an AD environment that was not used during development, with at least 20 reachable tasks that pass the resource gate. The ZIP SHA, SharpHound version, collection method and object counts are recorded before any result is seen. T2 (or C5) is run unchanged, exactly once, through a locked promotion gate. |
| F2a | Separate schedule and budget | C5 trained for 200,000 episodes on the 615 registered identities under a pre-registered plan, compared with T2 at the task level, so that the effect of the schedule can be separated from the effect of the training budget. |
| F2 | Probability-aware planning baselines | Dijkstra on −ln p_s distances [3], both static and re-planned after each failure, added as registered methods in a new contract version and evaluated on the 41 tasks under a pre-registered plan, without changing the 615 rows. |
| F3 | Calibrated detection model | p_d informed by telemetry rather than drawn uniformly. Kerberoasting service-ticket requests are audited as Event ID 4769 [23], and detection studies report results on very few malicious samples [24]. A calibration must therefore be stated with its sample size and kept as a sensitivity profile, not presented as a measured rate. |
| F4 | Convergent step-size schedule | A schedule that satisfies both Robbins–Monro conditions [10], [12] (for example α = c/n^ω with 0.5 < ω ≤ 1), compared with T2 under a pre-registered gate including the fallback rate on large tasks. |
| F5 | Coverage-aware inference | A fallback for unseen states that does not depend on identifier order (for example a one-step model-based choice), pre-registered and evaluated on large tasks with a fallback-rate gate. |
| F6 | Larger cut sets | An exact or ILP-based search for minimal cut sets of three or more edges where the candidate count allows it, with the same full-model proof. |
| F7 | Scalability | Function approximation or state abstraction, as used by deep-RL work on AD and attack paths [6], [9], for tasks above the resource gate, validated against exact DP on the tasks where DP is feasible. |
| F8 | Portability | A clean-room run on Linux, and test fixtures that do not depend on historical or moved files, so that the full repository suite is green. |

The items are ordered by the strength of the claims they would unlock:
- **F1** is the only step that can turn the descriptive learning results into confirmatory evidence.
- **F2a** separates the two causes of the T2 improvement.
- **F2** and **F3** test whether the advantage survives probability-aware planning baselines and a more realistic detection model.
- **F4** and **F5** address the stability and coverage limitations of the current policy.
- **F6** to **F8** are engineering improvements.

Each item has a pre-registered acceptance criterion. Under that discipline, a negative outcome is reported with the same weight as a positive one, as was done for G5, V1/V7 and D4 in this project.

## 6.9. Final Conclusion

RL-ADPath shows that AD privilege escalation can be studied as an explicit stochastic sequential decision problem in which two things hold:
- every policy is evaluated exactly against the optimal reference;
- every proposed remediation edge is verified by proof rather than by frequency.

Within this model and one synthetic graph, tabular Q-learning attackers exploit alternative routes that a fixed shortest-path plan does not use. The original C5 configuration is above the proposal benchmark Dijkstra on every ACL and MIXED task but not significantly above the better of the two shortest-path baselines. The T2 configuration, developed afterwards and evaluated on the same identities, comes within 0.19 of the optimum on average; its post-hoc status, its larger training budget and its failed development gates remain part of the result.

The most robust output for a defender is the set of verified choke points and cut sets, with their bypass witnesses and their stated coverage. They hold for the modeled attacker in each pair, whichever policy proposed them. Confirming the learning results outside one synthetic graph requires a fresh real-world holdout, which is the first item of future work.
''', 'Chapter 6 reorganized to: 6.1 summary, 6.2–6.4 answers to RQ1–RQ3, 6.5 scientific contributions, 6.6 engineering contributions (automatic overview, planner v2, code freeze), 6.7 limitations (T2 status, automatic analysis, test status), 6.8 future work, 6.9 final conclusion. No new result.', 'Chapter 6')
