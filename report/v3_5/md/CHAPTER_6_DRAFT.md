# CHAPTER 6 - CONCLUSION AND FUTURE WORK

## 6.1. Answer to RQ1

*Can an Active Directory snapshot be transformed into an explicit, reproducible finite-horizon Markov Decision Process for attack-path analysis?*

Yes, within the stated abstraction. AD privilege escalation towards Domain Admins was formulated over SharpHound-style facts as a finite-horizon MDP with 12 action types, an exact action mask, a voluntary STOP, three exclusive outcomes per attempt following the attacker model of [18], a fixed horizon H = 8 and the reward of [13], all fixed in code and identified by digests. The full re-execution of the 615 C5 runs reproduced every Q digest and result row, and Q ≤ DP held in every evaluated run. The failure and detection probabilities are literature-informed simulation parameters, so the model is explicit and reproducible but not a measured description of a real network.

## 6.2. Answer to RQ2

*How does tabular Q-learning compare with shortest-path baselines and the exact dynamic-programming optimum under the same model, reward and horizon?*

It depends on the structure of the task. In the original C5 study, tabular Q-learning [10], [12] exceeded the fixed Dijkstra plan [19] on every ACL and MIXED task (in a test added after the V4 plan), was not significantly better than the stronger of the two shortest-path baselines, lost slightly on the single-chain KERBEROS tasks and stayed 1.149 below the optimum on average. The T2 configuration, developed afterwards and evaluated on the same identities, stayed 0.189 below the optimum, equaled it on 19 of 41 tasks, was at least as good as C5 on every task and was significantly better than both baselines on ACL, GPO and MIXED. T2 is post-hoc, uses four times the C5 budget and was not evaluated on an external holdout.

## 6.3. Answer to RQ3

*Which modeled action edges are verified security choke points, and how can a coverage-aware automatic analysis distinguish them from policy hotspots and bypassable high-impact edges?*

A modeled action edge is a verified choke point when removing it alone makes Goal A unreachable within H = 8, proven on the full model. On the 41 registered tasks, 67 per-task chokes on 14 distinct edges and 18 minimal two-edge cut sets were proven, and the multi-route tasks have no single-edge choke. Frequently used edges are often not chokes. The automatic analysis keeps the categories apart by verifying every in-scope pair structurally before any training, stating its coverage, ranking representatives by distinct affected pairs, and stating every deep-analysis result for its pair only; on Demo3 it concluded 37 of 37 pairs and separated a GPO remediation group that blocks 30 of the 32 escalation pairs from a bypass-control pair whose most-used edge has a bypass.

## 6.4. Main Contributions

**Scientific contributions.**

- **S1.** An explicit, exactly evaluable finite-horizon MDP of AD privilege escalation with 12 action types, stochastic failure and detection [18], voluntary STOP and a fixed horizon applied identically to all methods (Sections 3.4–3.6).
- **S2.** A comparison protocol in which a learned policy [12], a fixed and a re-planning shortest-path baseline [19], a one-step policy and the exact optimum [10] are evaluated without sampling noise in the same environment, with the invariant Q ≤ DP enforced (Sections 3.8 and 4.4).
- **S3.** A task-level analysis of C5 (original study) and T2 (paired evaluation) on the same 615 identities, with the statistical procedure of each evidence layer stated, showing where adaptive behavior helps (multi-route tasks) and where it does not (single-chain tasks) (Sections 3.11 and 4.5–4.8).
- **S4.** A diagnosis that points to the step size as an important factor in the instability of tabular Q-learning, with a schedule outside the classical convergence conditions [10], [12], and a staged configuration (T2) reported with its failed gates, its larger budget and its post-hoc status (Sections 3.7, 4.6 and 4.7; Appendix B).
- **S5.** A verified-choke methodology, complementary to edge-blocking optimization [3], [5]: single-edge counterfactuals from the original model, full-model proofs, minimal cut sets and an explicit separation of hotspots from chokes (Sections 3.10 and 4.9).

**Engineering contributions.**

- **E1.** A fail-closed analysis application with content-addressed datasets, contract-complete cache identities, provenance-checked graphs and reproducible exports (Sections 3.2 and 3.12).
- **E2.** A coverage-aware Automatic mode: a dataset overview that verifies every in-scope pair without training, and structural planner v2, which ranks representatives by distinct affected pairs and runs them as a resumable queue with strict job reuse (Sections 3.9 and 4.12.3).
- **E3.** A reproducibility discipline: locked sources, pre-registered plans, Q-table digests, clean-room replication, a tagged code freeze and a separate, digest-checked report evidence snapshot (Sections 3.12, 4.4 and 4.12.4; Appendices A and E).

## 6.5. Prioritized Future Work

Each item is stated with the result that would count as completion; Table 69 links each limitation to these items.

Table 70: Future work with acceptance criteria

| # | Work item | Acceptance criterion |
|---|---|---|
| F1 | Fresh confirmatory holdout | A new SharpHound collection not used in development, with at least 20 reachable tasks that pass the resource gate; ZIP SHA, collector version, method and object counts recorded before any result; T2 (or C5) run unchanged, once, through a locked promotion gate. |
| F2a | Separate schedule and budget | C5 trained for 200,000 episodes on the 615 identities under a pre-registered plan and compared with T2 at the task level. |
| F2 | Probability-aware baselines | Dijkstra on −ln p_s distances [3], static and re-planned, added as registered methods under a pre-registered plan, without changing the 615 rows. |
| F3 | Calibrated detection model | p_d informed by telemetry (for example event 4769 for Kerberoasting [23], with the sample sizes of detection studies [24]) and kept as a sensitivity profile, not presented as a measured rate. |
| F4 | Convergent step-size schedule | A schedule satisfying both Robbins–Monro conditions [10], [12], compared with T2 under a pre-registered gate including the fallback rate. |
| F5 | Coverage-aware inference | An unseen-state fallback that does not depend on identifier order, evaluated on large tasks with a fallback-rate gate. |
| F6 | Larger cut sets | An exact or ILP-based search for minimal cut sets of three or more edges with the same full-model proof. |
| F7 | Scalability | Function approximation or state abstraction [6], [9] for tasks above the resource gate, validated against exact DP where DP is feasible. |
| F8 | Portability | A clean-room run on Linux and test fixtures that do not depend on moved files, so that the full repository suite is green. |

F1 is the only step that can turn the descriptive learning results into confirmatory evidence; F2a separates the two causes of the T2 improvement; F2 and F3 test whether the advantage survives probability-aware baselines and a more realistic detection model; F4–F8 address stability, coverage and engineering limits. Under pre-registration, a negative outcome is reported with the same weight as a positive one, as was done for G5, V1/V7 and D4.

## 6.6. Final Conclusion

RL-ADPath shows that AD privilege escalation can be studied as an explicit stochastic sequential decision problem in which every policy is evaluated exactly against the optimal reference and every proposed remediation edge is verified by proof rather than by frequency. Within this model and one synthetic graph, tabular Q-learning attackers exploit alternative routes that a fixed shortest-path plan does not use; the registered C5 configuration is above the proposal benchmark on every ACL and MIXED task but not significantly above the better of the two baselines, and the post-hoc T2 configuration comes within 0.19 of the optimum while its larger budget and failed development gates remain part of the result. The most robust output for a defender is the set of verified choke points and cut sets, with their bypass witnesses and stated coverage. Confirming the learning results outside one synthetic graph requires a fresh real-world holdout, the first item of future work.
