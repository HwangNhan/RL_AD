from common import body as _body, remap, apply, write

C6 = 'CHAPTER_6_DRAFT.md'


def B(heading):
    return remap(_body(C6, heading))


summ = B('## 6.2. Research Summary')
summ = apply(summ, [
    ('2. **Learning and references.** A tabular Q-learning attacker [10], [12] was trained with count-based exploration and reverse replay. It was compared, under exact evaluation in the same environment, with a fixed fewest-hop Dijkstra plan [19], a re-planning fewest-hop planner (Topology Greedy), a one-step Myopic Greedy policy and the exact DP optimum.',
     '2. **Learning and references.** Tabular Q-learning attackers [10], [12] were trained with count-based exploration, reverse replay and a goal-aware candidate filter. They were compared, under exact evaluation in the same environment, with:\n   - the fixed unit-cost shortest-path baseline (Dijkstra [19], execution stopping after the first failure);\n   - a re-planning fewest-hop planner (Topology Greedy);\n   - a one-step Myopic Greedy policy;\n   - the exact DP optimum.'),
    ('3. **Scientific study.** Two Q-learning configurations were evaluated on the same 615 identities (41 tasks of a synthetic ADSynth graph [11], three probability manifests, five seeds) and analyzed at the task level. C5 was run under the registered V4 plan, and T2 under a plan hashed before its runs.',
     '3. **Scientific study.** The original C5 study ran 615 training runs on 41 tasks of a synthetic ADSynth graph [11], under three probability manifests and five seeds each, with the pre-registered V4 plan. T2, developed afterwards, was evaluated on the same 615 identities under a plan fixed before its runs. Both were analyzed at the task level.'),
    ('7. **Reproducibility.** Integrity locks, pre-registration and a clean-room replication of the release commit make the results reproducible.',
     '7. **Reproducibility.** Integrity locks, pre-registered plans, a clean-room replication of the release commit and a full re-run on 2026-11-14 make the results reproducible.')], 'summ')
S61 = f'''# CHAPTER 6 - CONCLUSION AND FUTURE WORK

## 6.1. Research Summary

{summ}'''

contrib = B('## 6.3. Contributions').split('### 6.3.1.')[0].strip()
contrib = apply(contrib, [
    ('- **C2.** A comparison protocol in which a learned policy [12], static and re-planning shortest-path planners [19], a one-step policy and the exact optimum [10] are evaluated without sampling noise in the same environment, with the invariant Q ≤ DP enforced (Ch. 3.8, 3.8.6; exact evaluator; 0 violations in all runs).',
     '- **C2.** A comparison protocol in which a learned policy [12], a fixed and a re-planning shortest-path baseline [19], a one-step policy and the exact optimum [10] are evaluated without sampling noise in the same environment, with the invariant Q ≤ DP enforced (Sections 3.8, 4.4.4; 0 violations in all runs).'),
    ('- **C3.** A task-level-corrected study of C5 and T2 on the same 615 identities showing where adaptive behaviour helps (multi-route tasks) and where it does not (single-chain tasks) (Ch. 4.5, 4.8; corrected task-level results of the registered study).',
     '- **C3.** A task-level analysis of C5 (original study) and T2 (paired evaluation) on the same 615 identities, showing where adaptive behaviour helps (multi-route tasks) and where it does not (single-chain tasks) (Sections 4.5–4.8).'),
    ('- **C4.** A diagnosis of tabular Q-learning instability caused by a step size that violates Robbins–Monro [10], and a staged schedule (T2) that reduces variance and brings the policy to within 0.19 of the optimum on the 615 registered identities, released with explicit status and limitation fields (Ch. 3.7–3.7.7, 4.7.2, Appendix B; root-cause analysis; pre-registered development, OOS and readiness rounds).',
     '- **C4.** A diagnosis that points to the step size as an important factor in the instability of tabular Q-learning, with a schedule that is outside the classical convergence conditions [10], [12]. It is paired with a staged configuration (T2) that, on the 615 registered identities, reduces seed variability and brings the policy to within 0.19 of the optimum. T2 is released with explicit status and limitation fields (Sections 3.7.5, 3.7.7, 4.6, 4.7; Appendix B).'),
    ('single-edge counterfactuals from the original model, full-model fixed-point or bounded-BFS proofs, minimal cut sets and an explicit separation of hotspots from chokes (Ch. 3.10, 3.10.6, 4.9; Choke-Point Verifier; 67 chokes and 18 cut sets proven).',
     'single-edge counterfactuals from the original model, full-model fixed-point or bounded-BFS proofs, minimal cut sets and an explicit separation of hotspots from chokes (Sections 3.10, 4.9; 67 per-task chokes on 14 distinct edges and 18 cut sets, all proven by the fixed point).'),
    ('(Ch. 4; analysis service and job system; clean-room replication)', '(Sections 3.2, 3.12; clean-room replication)'),
    ('(Ch. 3.4–3.6, 3.3–3.5.6; MDP environment, transition model and reward of the implementation)', '(Sections 3.4–3.6)'),
    ('(Ch. 3.12, 3.12.4, 4.12.3; integrity reports; 615/615 identical reproduction)', '(Sections 3.12, 4.4, 4.12.3; 615/615 identical reproduction)')], 'contrib')
FIND = '''**Main findings.**
1. **Advantage depends on structure.** Learned policies outperform the fixed unit-cost shortest-path baseline only where alternative routes exist or stopping is worthwhile. On single-route tasks they match it at best.
2. **Statistical support.**
   - C5 is significant against the proposal benchmark on ACL and MIXED, but not against the best baseline.
   - T2, evaluated afterwards on the same identities, is significant against both on ACL, GPO and MIXED.
3. **T2 improves on C5.** T2 is 0.19 below the optimum on average (C5: 1.15) and less variable across seeds. This improvement combines schedule and training budget.
4. **Choke points are verified, not inferred.** They are found by proof, not by frequency. Policy-based remediation fails where no single-edge choke exists.'''
S62 = f'''## 6.2. Main Findings and Contributions

{contrib}

{FIND}'''

lim = B('## 6.5. Limitations')
lim = apply(lim, [
    ('Evaluations of commercial detection products show that real detection depends strongly on the monitoring in place [25], [26], so the results describe a weakly monitored domain; the reward weights follow a non-AD environment [13].',
     'Evaluations of commercial detection products show that real detection depends strongly on the monitoring in place [25], [26], so absolute returns and P(detected) are model quantities; the reward weights follow a non-AD environment [13]. Detection always ends an episode, and an attempt cannot both succeed and be detected.'),
    ('| T2 status | Post-hoc engineering release after failed development gates (G5, V1, V7, D4); evaluated afterwards on the 615 registered identities of the same graph, not on a fresh holdout; 10.7% unseen-state fallback in the readiness check; a step size that still violates the second Robbins–Monro condition. |',
     '| T2 status | Post-hoc engineering release after failed development gates (G5, V1, V7, D4); evaluated afterwards on the 615 registered identities of the same graph, not on a fresh holdout; four times the C5 training budget, so schedule and budget are not separated; fallback up to 0.433 in single runs (10.7% in the readiness check); no convergence guarantee. |'),
    ('| Statistics | 10 tasks per profile and one FULL task. The test against Dijkstra (significant on ACL and MIXED) was added after the V4 plan; the primary V4 test against the best baseline has no Holm-adjusted p < 0.05. The development and OOS statistics are descriptive. |',
     '| Statistics | 10 tasks per profile and one FULL task. For C5, the test against Dijkstra (significant on ACL and MIXED) was added after the V4 plan, and the primary V4 test against the best baseline has no Holm-adjusted p < 0.05. The T2 tests follow a plan written after the C5 results were known. The sensitivity analyses and remediation results cover C5 only. The development and OOS statistics are descriptive. |')], 'lim')
S63 = f'''## 6.3. Remaining Limitations

{lim}'''

fut = B('## 6.6. Future Work')
fut = apply(fut, [
    ('| F2 | Probability-aware planning baselines |',
     '| F2a | Separate schedule and budget | C5 trained for 200,000 episodes on the 615 registered identities under a pre-registered plan, compared with T2 at the task level, so that the effect of the schedule can be separated from the effect of the training budget. |\n| F2 | Probability-aware planning baselines |'),
    ('- **F2** and **F3** test whether the advantage survives probability-aware planning baselines and a more realistic detection model.',
     '- **F2a** separates the two causes of the T2 improvement.\n- **F2** and **F3** test whether the advantage survives probability-aware planning baselines and a more realistic detection model.')], 'fut')
S64 = f'''## 6.4. Prioritized Future Work

{fut}'''

S65 = '''## 6.5. Final Conclusion

RL-ADPath shows that AD privilege escalation can be studied as an explicit stochastic sequential decision problem in which two things hold:
- every policy is evaluated exactly against the optimal reference;
- every proposed remediation edge is verified by proof rather than by frequency.

Within this model and one synthetic graph, tabular Q-learning attackers exploit alternative routes that a fixed shortest-path plan does not use.
- **C5.** The original configuration is above the proposal benchmark Dijkstra on every ACL and MIXED task (Holm-adjusted p = 0.0078). It is not significantly above the better of Dijkstra and Topology Greedy, and its advantage over Dijkstra kept its sign under the sensitivity checks.
- **T2.** The configuration developed afterwards, evaluated on the same 615 identities under a plan fixed before its runs, is 0.19 below the optimum on average (C5: 1.15). It is significantly above both baselines on ACL, GPO and MIXED. Its failed development gates, its larger training budget and its fallback on the largest tasks remain part of the result.

The most robust output for a defender is the set of verified choke points and cut sets, with their bypass witnesses. They hold for the modeled attacker in each task, whichever policy proposed them.

Confirming the learning results outside one synthetic graph requires a fresh real-world holdout, which is the first item of future work.'''

CH6 = '\n\n'.join([S61, S62, S63, S64, S65])
write('CHAPTER_6_DRAFT.md', CH6)
