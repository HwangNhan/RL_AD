# REPORT v3.2 Candidate: change log

Base: `report/RL_ADPath_Capstone_Report_v3_1_Automatic_Overview.docx` (read only; unchanged, last written 2026-11-15 10:13).
Output: `report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx` and `.pdf`.

## How the file was produced

- The v3.1 file was copied. Its cover, front matter, styles, page setup, header/footer, TOC/LOF/LOT fields and abbreviation table were kept and edited in place (python-docx, listed under "Front matter").
- Its body from "CHAPTER 1 - INTRODUCTION" to the end was replaced by Chapters 1–6, the references and Appendices A–E, emitted from the Markdown sources with the same emitter that produced v3.1 (`report/output_v3/build/build_docx.py`). Headings, captions (11 pt), tables, equations (17 Word equations) and lists therefore keep the v3.1 formatting.
- Markdown sources: copies of `report/output_v3/*.md` in `report/v3_2/md`, changed only by the logged patches in `report/v3_2/patches/` (each replacement must match exactly once).
- Word (COM, own instance) updated every field, the TOC and both lists, saved the .docx and exported the PDF.
- Academic references [1]–[26] are taken verbatim from v3.1. The build checks that the first-citation order, and so every printed number, is identical to v3.1. No reference was added or renumbered.

## Front matter (Word level)

- **cover logo**: QS Stars badge removed; FPT logo (cropped from the v3.1 cover image) at 7.5 cm
- **cover date**: November 2026 -> Ho Chi Minh City, 11/2026
- **abstract**: probability wording; one sentence on the coverage-aware automatic analysis (RQ3)
- **acknowledgements**: heading ACKNOWLEDGEMENT -> ACKNOWLEDGEMENTS
- **abbreviations**: removed unused ['POMDP', 'RNG', 'SOC']; added ['EDR', 'GCN', 'HTTP', 'IDS', 'ILP', 'LSASS', 'MIP', 'NN']
- **TOC**: Abstract, Acknowledgements, Table of Contents, List of Figures, List of Tables and Abbreviations given outline level 1 so the TOC field lists them

## Content changes by section

Labels such as "Figure 3.?la" in the notes are the source labels of the Markdown; the build numbers them (Figure 2 etc.).


### Chapter 1

- §1.2: Problem statement now ends with the bridge to the three research questions.
- §1.3.2: Objective 2: probability wording aligned with the required formulation.
- §1.3.2: Objective 4 sharpened; objective 5 (coverage-aware automatic analysis) added for RQ3.
- §1.4: Four research questions replaced by the three fixed RQs; operational-measure table rewritten (RQ3 now includes the coverage-aware automatic analysis).
- §1.6.1: Scope: Demo3 added as the third lab collection.
- §1.6.1: Scope: automatic structural verification added.
- §1.6.2: Limitation wording for probabilities aligned.
- §1.7: Thesis-structure table updated to the final six-chapter structure and Appendices A–E.

### Chapter 2

- §2.1.2: Probability wording aligned.
- §2.5: Synthesis table: three lab collections (Demo3 added).
- §2.6: Research gap linked to the three RQs.
- §2.7: Contribution 4 extended with the coverage-aware overview (RQ3).

### Chapter 3

- §3.1: Evidence layer 4 includes Demo3.
- §3.1: Re-execution scope made explicit; Demo3 evidence snapshot; five reporting strands named.
- §3.1: Old methodology figure replaced by the evidence-layer diagram (fig06); the workflow description moved to Section 3.2.3.
- §3.2: Section 3.2 renamed System Architecture; 3.2.1 Physical Architecture keeps only the roles and carries the controlled marker (no topology, host, address or VLAN); old deployment figure removed; 3.2.2 uses the five-layer diagram (fig02); component table gains the planner/queue row; 3.2.3 End-to-End Workflow with fig01.
- §3.3.1: Demo3 described from its SharpHound metadata (collector 2.17.1.0, object counts read from the ZIP).
- §3.4.1: Demo1 attack-graph figure replaced by the AD-to-MDP mapping diagram (fig03); Demo1 is still shown in Figure 4.?cf.
- §3.5.1: Cross-reference to fig03.
- §3.5.5: Required probability formulation inserted.
- §3.5.5: Transition-step figure removed; its content is part of fig03 and of Eq. (3.5).
- §3.6.1: Clarified that MITRE gives no numeric probabilities.
- §3.7: Heading renamed to the final structure.
- §3.7.5: Training-loop figure replaced by the QA diagram (fig04).
- §3.7.7: Schedule figure replaced by the contracts diagram (fig05), placed after the contract table (3.7.8).
- §3.7.8: Fallback numbers labeled as Demo-readiness context; registered C5 fallback stated as unavailable.
- §3.7.8: fig05 inserted after Table 16.
- §3.8: Heading renamed to the final structure.
- §3.9: Section 3.9 rewritten as Task Survey and Automatic Analysis: overview contract (no training, no Q/return/P(goal)/P(detected)/DP), planner v2 with distinct affected pairs as the ranking criterion and proof incidences as explanation only, strict job reuse, pair-scope sentence, selector v2 limited to Manual ordering; selector screenshot removed; planner v2 values for Demo1/Demo2 (5/8 and 6/11) from PLAN_V2_DEMOS.txt.
- §3.10: Heading renamed to the final structure.
- §3.10.4: Classification figure replaced by the exact verification diagram (fig08).
- §3.10.7: Table location updated (moved to Appendix D).
- §3.11: Heading renamed to the final structure.
- §3.11.2: Section 3.11.2 reduced to the unit of analysis; the test procedures moved to the new Section 3.11.5.
- §3.11.4–3.11.5: New Sections 3.11.4 (C5 re-execution 615/615, Q SHA 615/615, rows 615/615, max diff 0.0; 15-run checkpoint reproduction with 51 checkpoints/run; T2 episode-50,000 gate 615/615; no full trajectory claimed) and 3.11.5 (procedure table by evidence layer, from the stored scripts: C5 permutation + Holm + t-interval, Wilcoxon secondary; T2 sign-flip + Holm, Wilcoxon supplementary; bootstrap 10,000 only in development and OOS).
- §3.12.3: Frontend description updated to the plan card and queue; no single suggested task in Automatic mode.
- §3.12.3: Reference to the removed Demo1 figure redirected to Figure 4.?cf.
- §3.12.4: Planner v2 tests (42) described, including the duplicate-count and stale-job tests.
- §3.12.5: New Section 3.12.5 separating the code freeze (commit, tag, digests) from the report evidence snapshot.
- §3.13: Limitation 11 added (representatives are per-pair evidence).

### Chapter 4

- §4.1: Section 4.1 maps the three RQs to sections and names the five evidence strands (C5, T2, development, OOS, engineering Demo).
- §4.2: Code-freeze row added to the environment table.
- §4.3: Task-set table: Demo3 added.
- §4.4.1: C5 re-execution stated with the required counts.
- §4.4.2: Checkpoint claim bounded: no full trajectory of the original 615 runs.
- §4.5.2: Old profile-return figure replaced by chart01 (registered-layer methods only, FULL n = 1, no invented intervals).
- §4.5.3: In-text reference added before the task-level figure.
- §4.6: Charts 05, 02 and 04 inserted with in-text references.
- §4.7.1: Chart03 inserted; exact seed-SD values stated.
- §4.7.2: Fallback counts labeled as Demo-readiness context; registered C5 fallback unavailable.
- §4.7.3: Learning-curve figure removed (no pinned source in the workspace); section rewritten as checkpoint evidence with bounded claims.
- §4.8: Statistics section linked to the procedure table.
- §4.8.1: Wilcoxon column labeled secondary.
- §4.8.2: Wilcoxon column labeled secondary.
- §4.8.3: T2: Wilcoxon stated as supplementary; FULL descriptive.
- §4.8.4: Development and OOS statistics labeled as separate strands.
- §4.8.4: OOS bootstrap described with its resample count and seed.
- §4.9.2: fig09 inserted with its explanation.
- §4.12: Section renamed Engineering Demo; three collections; pair-scope statement.
- §4.12.1: Demo1 provenance corrected: selector v2 at release time; planner v2 selects the same pair.
- §4.12.1: Figure label updated.
- §4.12.1: Figure label updated.
- §4.12.2: Demo2 provenance stated.
- §4.12.2: Reference to the removed checkpoint figure deleted.
- §4.12.2: Paragraph about the removed checkpoint figure deleted.
- §4.12.2: In-text reference added.
- §4.12.3–4.12.4: New Section 4.12.3 Demo3 (overview 37/37/5/32/30/2; planner v2 30 distinct pairs and 60 incidences; 2 action proofs; 1 group; 0 unrepresented; required provenance wording; deep results; verification); Section 4.12.4 separates freeze acceptance (88/88, verify_release 615, typecheck/lint/build, duplicate-count test, stale-job test, browser smoke) from the full repository regression (591/5/24/7; Vitest 577/578).
- §4.13: Summary rewritten by research question.

### Chapter 5

- Chapter 5: Chapter 5 reorganized to: 5.1 objectives (objective 5 added), 5.2 RQ1, 5.3 RQ2 (with the role of RL), 5.4 RQ3 (incl. coverage, distinct pairs vs incidences, Demo3), 5.5 previous studies, 5.6 practical implications, 5.7 threats (probability wording, fallback labels, representative threat, test status), 5.8 limitations. The RQ answer table that repeated Chapter 4 numbers was removed; Lessons Learned folded into 5.6.

### Chapter 6

- Chapter 6: Chapter 6 reorganized to: 6.1 summary, 6.2–6.4 answers to RQ1–RQ3, 6.5 scientific contributions, 6.6 engineering contributions (automatic overview, planner v2, code freeze), 6.7 limitations (T2 status, automatic analysis, test status), 6.8 future work, 6.9 final conclusion. No new result.

### Appendices

- Appendices: Appendices reorganized: A (code freeze, contracts, digests and plans, evidence package and commands, report evidence snapshot, Draw.io artifact reference); B (policy development history, new B.6 failed-gates table; checkpoint figure removed); C (per-task results; T2 tests with supplementary Wilcoxon from the stored SUMMARY.json); D (distinct chokes from CHOKE_UNIQUE.json, Demo1 decisions moved from B.6, Demo3 cut sets); E (Demo3 dataset, overview and job provenance; Demo1/Demo2 job records; validation summary).

### Chapter 1

- §1.6.2: Cross-reference updated after the section renumbering.

### Chapter 2

- §2.3.3: Cross-reference updated after the section renumbering.

### Chapter 3

- §3.3.2: Cross-reference updated after the section renumbering.
- §3.5.5: Cross-reference updated after the section renumbering.
- §3.13: Cross-reference updated after the section renumbering.
- §3.7.8: Cross-reference updated after the section renumbering.
- §3.12.1: Cross-reference updated after the section renumbering.
- §3.12.4: Cross-reference updated after the section renumbering.
- §3.8.3: Cross-reference updated after the section renumbering.
- §3.13: Cross-reference updated after the section renumbering.

### Chapter 4

- §4.2: Cross-reference updated after the section renumbering.
- §4.3: Cross-reference updated after the section renumbering.

### Chapter 3

- §3.2.2: fig02 moved to the end of Section 3.2.3, next to fig01 (consecutive landscape pages).
- §3.2.2: Forward reference to fig02.
- §3.2.3: fig02 placed before fig01 at the end of Section 3.2.
- §3.3.3: Condensed for length; the same facts are kept or stated elsewhere in the chapter.
- §3.5.2: Reference to the removed state table.
- §3.5.6: State-component table removed (components listed in the text and in Section 3.5.2); environment interface condensed.
- §3.7.5: fig04 moved next to fig05 (consecutive landscape pages).
- §3.7.7: fig04 and fig05 placed together.
- §3.7.8: fig05 moved (see 3.7.7).
- §3.7.8: Algorithm 3 (phase switch) replaced by one sentence; Eq. (3.11) and Figure 3.?ct carry the same content.
- §3.7.8: Algorithm 3 removed.
- §3.8.6: Condensed for length; the same facts are kept or stated elsewhere in the chapter. (Sections 3.8.1–3.8.4 state the same rules.)
- §3.9.5: Condensed for length; the same facts are kept or stated elsewhere in the chapter.
- §3.10.6: Condensed for length; the same facts are kept or stated elsewhere in the chapter.
- §3.11.1: Repeated sentences on the units of analysis removed (Section 3.11.2 states them).
- §3.12.2: Old job-lifecycle figure removed (not one of the 10 QA diagrams); the lifecycle is described in the text and Table 24.
- §3.2.2: Component table removed for length; the five-layer diagram (fig02) names the same components.
- §3.10.7: Demo1 worked example condensed to five steps; all its values are kept.
- §3.9.5: Overview and planner results of Demo1 and Demo2 moved to Section 4.12 (results, not method).

### Chapter 4

- §4.12: Demo1/Demo2 overview and planner v2 results placed in the engineering Demo section (moved from 3.9.5, unchanged).
- §4.12.1: Reference updated after the move.
- §4.12.2: Reference updated after the move.

### Chapter 3

- §3.12.2: Cache and worker paragraphs condensed.
- §3.12.2: Result-record paragraph condensed.
- §3.12.3: Backend-service paragraph removed (the API layer is shown in Figure 3.?la).

## Figures placed in the report

| Figure (source) | Orientation | Inserted width × height (cm) |
|---|---|---|
| fig06_experimental_evidence_design | landscape | 24.62 × 10.61 |
| fig02_logical_system_architecture | landscape | 23.5 × 13.52 |
| fig01_end_to_end_research_workflow | landscape | 24.62 × 10.36 |
| fig03_ad_graph_to_mdp_mapping | landscape | 24.62 × 12.37 |
| fig04_q_learning_training_loop | landscape | 24.62 × 13.25 |
| fig05_c5_t2_training_contracts | landscape | 24.62 × 10.99 |
| fig07_automatic_overview_planner_v2 | landscape | 24.62 × 13.28 |
| fig08_exact_choke_verification | landscape | 24.08 × 13.52 |
| chart01_expected_return_by_profile | portrait | 15.92 × 9.45 |
| chart05_t2_vs_c5_wdl | portrait | 15.92 × 7.91 |
| chart02_dp_gap | portrait | 15.92 × 9.45 |
| chart04_tasks_equal_to_dp | portrait | 15.92 × 9.45 |
| chart03_seed_variability | portrait | 15.92 × 9.45 |
| fig09_hotspot_vs_choke | landscape | 24.62 × 11.14 |
| fig10_demo3_structural_findings | landscape | 24.37 × 13.52 |

Old figures kept from v3.1 (evidence-based, portrait): fig5_2 task-level C5 − Dijkstra, fig5_8 technique risk matrix, fig5_6 Demo1 counterfactuals, fig5_5 Demo methods, figB schedules (Appendix B).

Removed from v3.1: methodology pipeline, generalized deployment (physical), old architecture, Demo1 attack graph, MDP step, old training loop, step-size schedule, edge classification, selector-v2 screenshot, profile-return bars (all replaced by the QA diagrams/charts), job lifecycle (not one of the QA diagrams), and both checkpoint curves (no pinned source in the workspace). fig11 and the 86-box diagram are not inserted.

