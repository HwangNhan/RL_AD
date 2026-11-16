"""Chapter 1 and Chapter 2 changes for v3.2: three research questions, probability wording, Demo3, structure table."""
from mdpatch import rep, sec

F1 = 'CHAPTER_1_DRAFT.md'
F2 = 'CHAPTER_2_DRAFT.md'

# ---------------------------------------------------------------- 1.2
rep(F1, 'Long finding lists do not say which edges are *necessary* for reaching the target. Removing those edges would be the most direct remediation [7].',
    'Long finding lists do not say which edges are *necessary* for reaching the target. Removing those edges would be the most direct remediation [7].\n\n'
    'These limitations lead to the three research questions of Section 1.4. The first concerns the model: whether a snapshot can be turned into an '
    'explicit and reproducible decision model in which failure, detection and stopping are represented. The second concerns the attacker: how a learned '
    'sequential policy compares with shortest-path views and with the exact optimum of the same model. The third concerns the defender: which edges are '
    'provably necessary, and how an analysis that covers many entry points can state its coverage and keep necessary edges apart from frequently used '
    'or bypassable ones.',
    'Problem statement now ends with the bridge to the three research questions.', '1.2')

# ---------------------------------------------------------------- 1.3.2
rep(F1, '   - failure and detection probabilities are simulated following the attacker model of Goel et al. [18].',
    '   - failure and detection probabilities are literature-informed simulation parameters, drawn following the attacker model of Goel et al. [18]; '
    'they are not measured rates.',
    'Objective 2: probability wording aligned with the required formulation.', '1.3.2')
rep(F1, '4. Identify security choke points by exact single-edge counterfactual (reachability) analysis, separate them from frequently used edges, and report minimal cut sets where no single choke point exists.',
    '4. Identify security choke points by exact single-edge counterfactual (reachability) analysis with full-model proofs, separate them from frequently '
    'used (hotspot) and bypassable high-impact edges, and report minimal cut sets where no single choke point exists.\n'
    '5. Provide a coverage-aware automatic analysis that structurally verifies every in-scope (entry, Domain Admins) pair of a snapshot, states its '
    'coverage, and derives representative pairs for per-pair deep analysis from structural evidence only.',
    'Objective 4 sharpened; objective 5 (coverage-aware automatic analysis) added for RQ3.', '1.3.2')

# ---------------------------------------------------------------- 1.4
sec(F1, '## 1.4. Research Questions', '## 1.5. Significance of the Study', '''
## 1.4. Research Questions

The study asks three research questions. Table 1.?q links each question to its operational measure and to the evidence that answers it.

- **RQ1.** Can an Active Directory snapshot be transformed into an explicit, reproducible finite-horizon Markov Decision Process for attack-path analysis?
- **RQ2.** How does tabular Q-learning compare with shortest-path baselines and the exact dynamic-programming optimum under the same model, reward and horizon?
- **RQ3.** Which modeled action edges are verified security choke points, and how can a coverage-aware automatic analysis distinguish them from policy hotspots and bypassable high-impact edges?

Table 1.?q: Research questions and their operational measures

| RQ | Operational measure | Evidence |
|---|---|---|
| RQ1 | MDP components in the implementation (state, action mask, STOP, H = 8, transition model, C5 Frozen reward); dataset, manifest and model digests; exact evaluator; Q ≤ DP invariant; byte-identical re-execution | Chapter 3 (Sections 3.3–3.6 and 3.12); validation and reproduction (Sections 4.3–4.4) |
| RQ2 | Expected return, P(goal) and P(detected) of C5 and T2 against Dijkstra, Topology Greedy and DP; DP − Q; seed standard deviation; task-level tests with Holm correction | Original C5 study (Sections 4.5 and 4.8.1–4.8.2); paired T2 evaluation (Sections 4.6 and 4.8.3); diagnostics (Section 4.7); sensitivity (Section 4.11) |
| RQ3 | Single-edge counterfactual reachability within H = 8 with full-model proof; ΔV and ΔP(goal); minimal two-edge cut sets; occupancy of each policy; overview coverage and distinct affected pairs | Verification on the 41 registered tasks (Sections 4.9–4.10); automatic analysis and deep analyses of the lab collections (Section 4.12) |

**The questions are answered inside the model.** "Predicting an attack path" means computing the path or policy that a modeled attacker would follow under the stated MDP, probabilities and reward. The project has no observations of real attackers, so it makes no claim about how real attackers behave in a production network.
''', 'Four research questions replaced by the three fixed RQs; operational-measure table rewritten (RQ3 now includes the coverage-aware automatic analysis).', '1.4')

# ---------------------------------------------------------------- 1.6
rep(F1, "- **Data.** The research dataset is one synthetic graph generated with ADSynth [11] (ADSynth V2). Two small SharpHound collections from the team's controlled lab (Demo1 and Demo2) illustrate the application. They are lab data, not enterprise data.",
    "- **Data.** The research dataset is one synthetic graph generated with ADSynth [11] (ADSynth V2). Three small SharpHound collections from the team's "
    'controlled lab (Demo1, Demo2 and Demo3) illustrate the application and its automatic analysis. They are lab data, not enterprise data.',
    'Scope: Demo3 added as the third lab collection.', '1.6.1')
rep(F1, '- **Verification.** Candidate remediation edges are verified by exact counterfactual proofs, independently of the learned policy [10], [12].',
    '- **Verification.** Candidate remediation edges are verified by exact counterfactual proofs, independently of the learned policy [10], [12]. In '
    'Automatic mode, every in-scope pair of an uploaded snapshot is verified structurally before any training.',
    'Scope: automatic structural verification added.', '1.6.1')
rep(F1, '- **Simulated probabilities.** The failure and detection probabilities are drawn from the simulation setting of [18]. They are not measured rates.',
    '- **Simulated probabilities.** The failure and detection probabilities are literature-informed simulation parameters drawn from the setting of '
    '[18]. They are not measured rates.',
    'Limitation wording for probabilities aligned.', '1.6.2')

# ---------------------------------------------------------------- 1.7
sec(F1, 'Table 1.?s: Thesis structure and chapter content', None, '''
Table 1.?s: Thesis structure and chapter content

| Chapter | Content |
|---|---|
| 2. Literature Review | AD security and attack paths; SharpHound, BloodHound and attack-graph analysis; RL for attack-path analysis; choke points and remediation; synthesis, research gap and contributions |
| 3. Research Methodology | Research design and evidence layers; system architecture; data collection and dataset construction; AD action modeling; MDP and reward; tabular Q-learning with C5 and T2; baselines and the exact reference; task survey and automatic analysis; choke-point verification; experimental protocol and statistics; implementation and reproducibility; method limitations |
| 4. Experiments and Results | Environment; dataset and task statistics; validation and reproduction; the original C5 study; the paired T2 evaluation; training diagnostics; statistical, choke-point, remediation and sensitivity results; engineering Demo, including the automatic analysis of Demo3; summary by research question |
| 5. Discussion | Fulfillment of objectives; discussion of RQ1, RQ2 and RQ3; comparison with previous studies; practical implications; threats to validity; limitations |
| 6. Conclusion and Future Work | Summary; answers to RQ1–RQ3; scientific and engineering contributions; remaining limitations; prioritized future work; final conclusion |
| References and Appendices | Academic references; reproducibility record and code freeze (Appendix A); policy development history (Appendix B); detailed statistical results (Appendix C); choke and remediation details (Appendix D); Demo3 provenance and system validation (Appendix E) |
''', 'Thesis-structure table updated to the final six-chapter structure and Appendices A–E.', '1.7')

# ---------------------------------------------------------------- Chapter 2 (minimal)
rep(F2, 'This is why detection probabilities are simulation assumptions in RL-ADPath (Section 3.5.5).',
    'This is why failure and detection probabilities are literature-informed simulation parameters in RL-ADPath, not measured rates (Section 3.5.5).',
    'Probability wording aligned.', '2.1.2')
rep(F2, '| RL-ADPath (this work) | One synthetic ADSynth graph; two small lab collections for illustration |',
    '| RL-ADPath (this work) | One synthetic ADSynth graph; three small lab collections for illustration |',
    'Synthesis table: three lab collections (Demo3 added).', '2.5')
rep(F2, 'Results that depend on simulated probabilities therefore need sensitivity checks.',
    'Results that depend on simulated probabilities therefore need sensitivity checks.\n\n'
    'Gap 4 shapes the model of RQ1, gaps 1 and 2 motivate RQ2, and gap 3 motivates RQ3 (Section 1.4).',
    'Research gap linked to the three RQs.', '2.6')
rep(F2, 'with minimal cut sets when no single edge suffices (gap 3). Simulated probabilities are tested with p_f/p_d and reward sensitivity checks (gap 4).',
    'with minimal cut sets when no single edge suffices (gap 3). An automatic overview applies the same structural verification to every in-scope '
    'pair of a snapshot and states its coverage. Simulated probabilities are tested with p_f/p_d and reward sensitivity checks (gap 4).',
    'Contribution 4 extended with the coverage-aware overview (RQ3).', '2.7')
