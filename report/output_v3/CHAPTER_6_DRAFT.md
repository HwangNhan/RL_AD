# CHAPTER 6 - CONCLUSION AND FUTURE WORK

## 6.1. Research Summary

The project set out to apply reinforcement learning to predict attack paths and identify security choke points in Active Directory environments. The work that was actually carried out has seven parts.

1. **Formulation.** AD privilege escalation towards Domain Admins was formulated as a finite-horizon MDP (H = 8, 12 action types, three exclusive outcomes per attempt, STOP) over SharpHound-style facts, following the attacker model of [18] and the reward of [13] (Sections 3.4–3.6).
2. **Learning and references.** Tabular Q-learning attackers [10], [12] were compared under exact evaluation with the fixed unit-cost shortest-path baseline (Dijkstra [19]), Topology Greedy, Myopic Greedy and the exact DP optimum (Sections 3.7–3.8).
3. **Scientific study.** The original C5 study ran 615 training runs on 41 tasks of a synthetic ADSynth graph [11], under three probability manifests and five seeds each, with the pre-registered V4 plan. T2, developed afterwards, was evaluated on the same 615 identities under a plan fixed before its runs. Both were analyzed at the task level.
4. **Policy development.** Three pre-registered development rounds (K1, K4, T2), an out-of-sample check and a Demo-readiness check searched for a more stable learning-rate schedule. This produced the T2 Staged policy, which was released post-hoc for Demo jobs with a published limitation.
5. **Verification.** An exact counterfactual verification separated policy hotspots, high-impact edges, verified single-edge chokes and minimal cut sets. Every reported choke and cut set was proven on the full model; incomplete checks are reported as inconclusive.
6. **System.** An analysis application wraps these components (Section 3.2).
7. **Reproducibility.** Integrity locks, pre-registered plans, a clean-room replication of the release commit and a full re-run on 2026-11-14 support reproduction; the evidence outside the release commit is listed in Appendix A.2.

## 6.2. Main Findings and Contributions

- **C1.** An explicit, exactly evaluable finite-horizon MDP of AD privilege escalation with 12 action types, stochastic failure and detection [18], voluntary STOP and a fixed horizon applied identically to all methods (Sections 3.4–3.6).
- **C2.** A comparison protocol in which a learned policy [12], a fixed and a re-planning shortest-path baseline [19], a one-step policy and the exact optimum [10] are evaluated without sampling noise in the same environment, with the invariant Q ≤ DP enforced (Sections 3.8, 4.4.4; 0 violations in all runs).
- **C3.** A task-level analysis of C5 (original study) and T2 (paired evaluation) on the same 615 identities, showing where adaptive behaviour helps (multi-route tasks) and where it does not (single-chain tasks) (Sections 4.5–4.8).
- **C4.** A diagnosis that points to the step size as an important factor in the instability of tabular Q-learning, with a schedule that is outside the classical convergence conditions [10], [12]. It is paired with a staged configuration (T2) that, on the 615 registered identities, reduces seed variability and brings the policy to within 0.19 of the optimum. T2 is released with explicit status and limitation fields (Sections 3.7.5, 3.7.7, 4.6, 4.7; Appendix B).
- **C5.** A verified-choke methodology, complementary to edge-blocking optimization [3], [5]: single-edge counterfactuals from the original model, full-model fixed-point or bounded-BFS proofs, minimal cut sets and an explicit separation of hotspots from chokes (Sections 3.10, 4.9; 67 per-task chokes on 14 distinct edges and 18 cut sets, all proven by the fixed point).
- **C6.** A fail-closed analysis application with content-addressed datasets, contract-complete cache identities, provenance-checked graphs and reproducible exports (Sections 3.2, 3.12; clean-room replication).
- **C7.** A reproducibility discipline: locked sources, pre-registered plans, Q-table hashes and clean-room replication (Sections 3.12, 4.4, 4.12.3; 615/615 identical reproduction).

**Main findings.**
1. **Advantage depends on structure.** Learned policies outperform the fixed unit-cost shortest-path baseline only where alternative routes exist or stopping is worthwhile. On single-route tasks they match it at best.
2. **Statistical support.**
   - C5 is significant against the proposal benchmark on ACL and MIXED, but not against the best baseline.
   - T2, evaluated afterwards on the same identities, is significant against both on ACL, GPO and MIXED.
3. **T2 improves on C5.** T2 is 0.19 below the optimum on average (C5: 1.15) and less variable across seeds. This improvement combines schedule and training budget.
4. **Choke points are verified, not inferred.** They are found by proof, not by frequency. Remediation by the top-3 edges of a policy (measured for C5) fails where no single-edge choke exists.

## 6.3. Remaining Limitations

Table 69: Main limitations

| Area | Limitation |
|---|---|
| Data | All research, development and OOS tasks come from one synthetic ADSynth graph (387 nodes), in which 80 labeled augmentation edges and one synthetic service principal name create the entry routes of the profiles (Section 3.3.2). The two Demo datasets are small illustration datasets (Section 3.3.1). No real enterprise AD collection was analyzed. |
| Model assumptions | Failure and detection probabilities are uniform simulation draws in [0, 0.2] [18], because no published source measures them per AD technique. Evaluations of commercial detection products show that real detection depends strongly on the monitoring in place [25], [26], so absolute returns and P(detected) are model quantities; the reward weights follow a non-AD environment [13]. Detection always ends an episode, and an attempt cannot both succeed and be detected. Each technique is one action; failed actions are not retried; MemberOf changes only through ADD_MEMBER. |
| Baselines | The registered baselines are the fixed Dijkstra plan, which stops at the first failure, and Topology Greedy, which re-plans but ignores probabilities. Planners that use the edge probabilities, such as Dijkstra on −ln p_s distances [3], are outside the scope of this study. Myopic Greedy appears only in the Demo and development analyses. |
| Statistics | 10 tasks per profile and one FULL task. For C5, the test against Dijkstra (significant on ACL and MIXED) was added after the V4 plan, and the primary V4 test against the best baseline has no Holm-adjusted p < 0.05. The T2 tests follow a plan written after the C5 results were known. The sensitivity analyses and remediation results cover C5 only. The development and OOS statistics are descriptive. |
| T2 status | Post-hoc engineering release after failed development gates (G5, V1, V7, D4); evaluated afterwards on the 615 registered identities of the same graph, not on a fresh holdout; four times the C5 training budget, so schedule and budget are not separated; fallback up to 0.433 in single runs (10.7% in the readiness check); no convergence guarantee. |
| Implementation | The smallest-identifier fallback can rank STOP before some actions (frequency not measured). Two tests depend on gitignored files. Measurements were taken on Windows only. |
| Scalability | Tabular learning, exact DP and exact verification require small task universes. The Demo resource gate refuses tasks above 2,000 universe states, so large real AD graphs cannot be analyzed by the current Demo. |
| Verification | Cut sets larger than two edges are not searched exhaustively. Results are proofs within the model, not within a real network. |
| Scope relative to the reviewed methods | Deep RL with PPO, neural-network- and GNN-approximated DP, EDO and NSP kernelization, reviewed in Chapter 2, were not implemented. |

## 6.4. Prioritized Future Work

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
| F8 | Portability | A clean-room run on Linux, and test fixtures that do not depend on gitignored files. |

The items are ordered by the strength of the claims they would unlock:
- **F1** is the only step that can turn the descriptive learning results into confirmatory evidence.
- **F2a** separates the two causes of the T2 improvement.
- **F2** and **F3** test whether the advantage survives probability-aware planning baselines and a more realistic detection model.
- **F4** and **F5** address the stability and coverage limitations of the current policy.
- **F6** to **F8** are engineering improvements.

Each item has a pre-registered acceptance criterion. Under that discipline, a negative outcome is reported with the same weight as a positive one, as was done for G5, V1/V7 and D4 in this project.

## 6.5. Final Conclusion

RL-ADPath shows that AD privilege escalation can be studied as an explicit stochastic sequential decision problem in which two things hold:
- every policy is evaluated exactly against the optimal reference;
- every proposed remediation edge is verified by proof rather than by frequency.

Within this model and one synthetic graph, tabular Q-learning attackers exploit alternative routes that a fixed shortest-path plan does not use.
- **C5.** The original configuration is above the proposal benchmark Dijkstra on every ACL and MIXED task (Holm-adjusted p = 0.0078). It is not significantly above the better of Dijkstra and Topology Greedy, and its advantage over Dijkstra kept its sign under the sensitivity checks.
- **T2.** The configuration developed afterwards, evaluated on the same 615 identities under a plan fixed before its runs, is 0.19 below the optimum on average (C5: 1.15). It is significantly above both baselines on ACL, GPO and MIXED. Its failed development gates, its larger training budget and its fallback on the largest tasks remain part of the result.

The most robust output for a defender is the set of verified choke points and cut sets, with their bypass witnesses. They hold for the modeled attacker in each task, whichever policy proposed them.

Confirming the learning results outside one synthetic graph requires a fresh real-world holdout, which is the first item of future work.
