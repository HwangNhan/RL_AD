# Report figures: index (generated from FIGURES.json)

Placement: A4 landscape page, 2 cm margins (25.7 cm wide). A 1000 px canvas scales to 25.7 cm, so body text (12.5 px) is about 9.1 pt and titles (15 px) about 10.9 pt in Word at 100 % zoom.

| File | Section | Caption | Nodes | Edges | Overlaps | Text overflow | Sources |
|---|---|---|---:|---:|---|---|---|
| fig01_end_to_end_research_workflow | §3.2.3 | End-to-end workflow of RL-ADPath, from an AD snapshot to verified choke points and exported results. | 12 | 10 | none | none | report/output_v3/CHAPTER_3_DRAFT.md §3.2–3.10 (component list) |
| fig02_logical_system_architecture | §3.2.2 | Logical architecture of RL-ADPath in five layers. | 35 | 4 | none | none | src/rladpath/api/*.py module list (code freeze c0dd693); frontend/src/components/layout/Layout.tsx (navigation) |
| fig03_ad_graph_to_mdp_mapping | §3.5 | Mapping of an AD snapshot to the finite-horizon MDP (illustrative graph; names are placeholders). | 18 | 6 | none | none | report/output_v3/CHAPTER_3_DRAFT.md Table 2 (action types), §3.5 (state, transition), §3.6 (reward C5) |
| fig04_q_learning_training_loop | §3.7.1 | Training loop of tabular Q-learning with count-based exploration and reverse replay. | 12 | 12 | none | none | src/rladpath/training/q_trainer_counted.py (exploration, online + reverse replay); configs/grounded_v2_c5_freeze.yaml (ε 1.0 → 0.4, α = 0.5, visit schedule) |
| fig05_c5_t2_training_contracts | §3.7.8 | Training contracts of C5 and T2 and the episode-50,000 reproduction gate. | 11 | 3 | none | none | src/rladpath/api/grounded_v4_q_policy.py training_contract(); report/RL_ADPath_Evidence_Package_v3/.../v4_t2_registered_tasks_20261114/SUMMARY.json gate (SHA 6491b04d…); outputs/review3/rl_goal_a_v4_t2_engineering_release_v1/RELEASE_DECISION.json (no reset; SHA baa8c10b…) |
| fig06_experimental_evidence_design | §3.1 | The four evidence layers of the study and the claims each layer supports. | 11 | 4 | none | none | report/output_v3/CHAPTER_3_DRAFT.md §3.1 and Table (development 21 tasks × 5 seeds; OOS 49 tasks × 3 seeds); report/output_v3/CHAPTER_4_DRAFT.md line 50 |
| fig07_automatic_overview_planner_v2 | §3.9 | Automatic analysis: dataset overview, structural planner v2 and the deep-analysis queue. | 15 | 9 | none | none | src/rladpath/api/grounded_v4_overview.py, grounded_v4_representative_planner.py, grounded_v4_plan_api.py (freeze c0dd693) |
| fig08_exact_choke_verification | §3.10 | Exact choke verification by single-edge and two-edge counterfactuals with full-model proofs. | 15 | 13 | none | none | src/rladpath/api/goal_a_v4_verified_choke.py, grounded_v4_structural.py (freeze c0dd693) |
| fig09_hotspot_vs_choke | §4.9.5 | Policy hotspot versus verified choke (conceptual example; no measured values). | 16 | 9 | none | none | report/output_v3/CHAPTER_3_DRAFT.md §3.10.1 (terminology) |
| fig10_demo3_structural_findings | §4.12.4 | Demo3 structural findings: overview counts, representatives, two GPO action proofs and one remediation group. | 20 | 4 | none | none | outputs/review3/rl_goal_a_v4_automatic_overview_v1/PLAN_V2_DEMOS.txt (planner v2 on Demo3); outputs/review3/rl_goal_a_v4_automatic_overview_v1/freeze_demo_check/FREEZE_DEMO_CHECK.json (overview 37/37); outputs/review3/rl_goal_a_v4_automatic_overview_v1/DEMO3_REGRESSION.txt (GPO choke edges) |
| fig11_physical_architecture | §3.2.1 | Physical architecture (placeholder, not inserted into the report). | 1 | 0 | none | none | none (pending confirmation) |

Not inserted into the Word report: fig11 (placeholder until the physical deployment is confirmed).
Appendix only: RL_ADPath_Overall_Architecture_v4.drawio (86 boxes, detailed technical workflow; too dense for A4 main text).
Exports per figure: .drawio (editable), .svg (vector, real <text>, 0 foreignObject, 0 embedded images), .png (300 DPI preview).
