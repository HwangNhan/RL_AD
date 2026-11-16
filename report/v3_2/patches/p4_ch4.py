"""Chapter 4 changes for v3.2: RQ mapping, five evidence strands, charts, Demo3, test status, summary by RQ."""
from mdpatch import rep, sec

F = 'CHAPTER_4_DRAFT.md'

# ---------------------------------------------------------------- 4.1
sec(F, '## 4.1. Experimental Objectives and Scope', '## 4.2. Hardware and Software Environment', '''
## 4.1. Experimental Objectives and Scope

This chapter reports what was measured. The experiments answer the three research questions of Section 1.4:
- **RQ1** (an explicit, reproducible finite-horizon MDP) in Sections 4.3 and 4.4, together with the system validation of Section 4.12.4;
- **RQ2** (tabular Q-learning against shortest-path baselines and the exact optimum) in Sections 4.5 to 4.8 and 4.11;
- **RQ3** (verified choke points and the coverage-aware automatic analysis) in Sections 4.9, 4.10 and 4.12.

Section 4.13 summarizes the results by research question, and Chapter 5 interprets them.

Five strands of evidence are reported separately and never pooled (Section 3.1):
- **Original C5 study.** Sections 4.5 and 4.8.1–4.8.2, together with the analyses built on its rows: choke points, remediation and sensitivity.
- **Paired T2 evaluation.** Sections 4.6 and 4.8.3 report T2 on the same identities.
- **Development evidence.** Section 4.7.2 summarizes the development rounds, with details in Appendix B.
- **OOS evidence.** Section 4.8.4 and Appendix B.4 report the within-dataset out-of-sample check.
- **Engineering Demo.** Section 4.12 illustrates the application on the three lab collections, including the automatic analysis of Demo3.

All returns are in the units of the C5 Frozen reward (Section 3.6) unless a sensitivity regime is named. "Q" is used only where a statement holds for both configurations; tables name C5 or T2.

Every number in this chapter comes from the evidence records listed in Appendices A and E. The numbers of the C5 study, the T2 evaluation, the choke verification and the sensitivity analyses were recomputed from results produced on 2026-11-14 (Section 4.4.1). The development, out-of-sample and Demo numbers were audited against their stored result files; those runs were not repeated for this report.
''', 'Section 4.1 maps the three RQs to sections and names the five evidence strands (C5, T2, development, OOS, engineering Demo).', '4.1')

rep(F, '| Code version of the Demo results | the T2 engineering-release version, re-verified on the final code version (Appendix A) |',
    '| Code version of the Demo results | the T2 engineering-release version, re-verified on the final code version (Appendix A) |\n'
    '| Code freeze | commit c0dd693, tag goal-a-v4-demo-freeze-20261115 (Appendix A) |',
    'Code-freeze row added to the environment table.', '4.2')
rep(F, '| Demo datasets | Demo1, Demo2 | 1 job each (Q seed 1) | T2 (production), C5/K1 references | engineering illustration |',
    '| Demo datasets | Demo1, Demo2, Demo3 | Demo1 and Demo2: 1 job each; Demo3: overview of 37 pairs and 2 representative jobs (Q seed 1) | T2 (production); C5/K1 references on Demo1 and Demo2 | engineering illustration |',
    'Task-set table: Demo3 added.', '4.3')

# ---------------------------------------------------------------- 4.4
rep(F, '- **C5 study.** All 615 runs were re-executed. Every Q digest and every result row was identical to the stored rows, the largest metric difference was 0.0, and no run had Q > DP.',
    '- **C5 study.** All 615 C5 runs were re-executed. The Q SHA matched in 615/615 runs, the result rows were identical in 615/615 runs, the maximum metric difference was 0.0, and no run had Q > DP.',
    'C5 re-execution stated with the required counts.', '4.4.1')
rep(F, 'These runs are supplementary and are not added to the 615.',
    'These runs are supplementary and are not added to the 615. The intermediate Q-tables of the original 615 C5 runs were not recorded, so no full learning trajectory of those runs is claimed; the checkpoint evidence consists of these 15 runs and the episode-50,000 gate of the T2 evaluation (Section 4.4.3).',
    'Checkpoint claim bounded: no full trajectory of the original 615 runs.', '4.4.2')

# ---------------------------------------------------------------- 4.5
rep(F, '''Figure 10 plots the means of Table 37 for C5, DP, Dijkstra and Topology Greedy, together with T2 on the same identities (Section 4.6). Topology Greedy is not part of the current four-method Demo contract.

![Figure 10: Mean expected return per profile of C5, T2 and the reference methods on the 615 registered identities](fig:fig5_1_profile_returns)''',
    '''Figure 4.?ca plots the means of Table 37 for C5, DP, Dijkstra and Topology Greedy, together with T2 on the same identities (Section 4.6). Only methods of the registered comparison are shown: Topology Greedy is labeled historical because it is not part of the current four-method Demo contract, Myopic Greedy is not part of the 615-run comparison, and FULL has one task and is descriptive only. No interval is drawn because the source defines none for these means.

![Figure 4.?ca: Mean expected return by profile in the registered study (C5 and T2 on the same 615 identities; Dijkstra and the historical Topology Greedy baseline; DP optimum). FULL: n = 1, descriptive only](fig:qa_chart01_expected_return_by_profile)''',
    'Old profile-return figure replaced by chart01 (registered-layer methods only, FULL n = 1, no invented intervals).', '4.5.2')
rep(F, '''| All 41 tasks | 28/6/7 | 23/6/12 | 11 |

![Figure 11:''', '''| All 41 tasks | 28/6/7 | 23/6/12 | 11 |

Figure 11 shows the task-level differences C5 − Dijkstra by profile.

![Figure 11:''', 'In-text reference added before the task-level figure.', '4.5.3')

# ---------------------------------------------------------------- 4.6 charts
rep(F, '''**What the comparison measures.** C5 trains for 50,000 episodes and T2 for 200,000.''',
    '''Figure 4.?ce, Figure 4.?cb and Figure 4.?cd show the three task-level comparisons of T2 with C5: the win/draw/loss counts, the mean DP gap per profile and the number of tasks whose mean equals the DP optimum.

![Figure 4.?ce: T2 versus C5 at the task level: wins, draws and losses (tolerance 10⁻⁹)](fig:qa_chart05_t2_vs_c5_wdl)

![Figure 4.?cb: Mean DP gap of C5 and T2 by profile and over all 41 tasks (lower is better)](fig:qa_chart02_dp_gap)

![Figure 4.?cd: Number of tasks whose mean equals the DP optimum (tolerance 10⁻⁹), C5 versus T2](fig:qa_chart04_tasks_equal_to_dp)

**What the comparison measures.** C5 trains for 50,000 episodes and T2 for 200,000.''',
    'Charts 05, 02 and 04 inserted with in-text references.', '4.6')

# ---------------------------------------------------------------- 4.7
rep(F, '''On these identities, T2 is therefore less variable across seeds than C5. The same caveat as in Section 4.6 applies: the two configurations also differ in training budget.''',
    '''On these identities, T2 is therefore less variable across seeds than C5 (Figure 4.?cc): the mean seed standard deviation is 1.040109 for C5 and 0.186833 for T2. The same caveat as in Section 4.6 applies: the two configurations also differ in training budget.

![Figure 4.?cc: Mean standard deviation of the learned return across the five seeds, C5 versus T2](fig:qa_chart03_seed_variability)''',
    'Chart03 inserted; exact seed-SD values stated.', '4.7.1')
rep(F, '- **Demo readiness.** T2 failed condition D4 on the VerifiedChoke v2 file: it met states without a Q row in 6 of its 56 evaluated decisions (10.7%), against 3 of 42 (7.1%) for C5.',
    '- **Demo readiness (one Demo file only).** T2 failed condition D4 on the VerifiedChoke v2 file: it met states without a Q row in 6 of its 56 evaluated decisions (10.7%), against 3 of 42 (7.1%) for the C5 job on the same file. These two counts belong to that Demo-readiness context; a corresponding fallback figure for the registered C5 study is unavailable.',
    'Fallback counts labeled as Demo-readiness context; registered C5 fallback unavailable.', '4.7.2')
sec(F, '### 4.7.3. Learning curves', '## 4.8. Statistical Results', '''
### 4.7.3. Learning checkpoints

Learning is reported as the exact return of the greedy policy at checkpoints, not as the noisy training reward of individual episodes. Three kinds of checkpoint evidence exist:
- the 15 supplementary reproduction runs, with 51 checkpoints each (Section 4.4.2);
- the episode-50,000 digest gate of the 615 T2 runs, which passed on 615/615 identities (Section 4.4.3);
- the checkpoints of the Demo jobs; on Demo2, for example, the checkpoint returns of the T2 job are not monotone during the first phase (Section 4.12.2).

The development checkpoint records are summarized in Appendix B. No curve is drawn for the original 615 C5 runs, whose intermediate Q-tables were not recorded.
''', 'Learning-curve figure removed (no pinned source in the workspace); section rewritten as checkpoint evidence with bounded claims.', '4.7.3')

# ---------------------------------------------------------------- 4.8
rep(F, '### 4.8.1. C5: primary test against the best baseline',
    'The procedures follow Table 3.?st: exact sign-flip permutation tests at the task level, Holm-adjusted over the four profiles with 10 tasks, with 95% t-intervals. Wilcoxon p-values are secondary statistics. FULL has one task and is not tested.\n\n'
    '### 4.8.1. C5: primary test against the best baseline', 'Statistics section linked to the procedure table.', '4.8')
rep(F, '| Profile | Tasks (non-zero) | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p |',
    '| Profile | Tasks (non-zero) | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p (secondary) |',
    'Wilcoxon column labeled secondary.', '4.8.1')
rep(F, '| Profile | Tasks W/D/L | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p |',
    '| Profile | Tasks W/D/L | Mean diff | Median diff | 95% t-interval | Permutation p (two-sided) | Holm-adjusted p | Wilcoxon p (secondary) |',
    'Wilcoxon column labeled secondary.', '4.8.2')
rep(F, 'KERBEROS shows no significant difference from either baseline, as expected for single-route tasks.',
    'KERBEROS shows no significant difference from either baseline, as expected for single-route tasks. FULL has one task and is descriptive only. The exact Wilcoxon p-values stored with these tests are supplementary statistics; they are listed in Appendix C and are not used for any decision.',
    'T2: Wilcoxon stated as supplementary; FULL descriptive.', '4.8.3')
rep(F, '### 4.8.4. Development and out-of-sample statistics (descriptive)\n\nOn the 21 development tasks, K1 had:',
    '### 4.8.4. Development and out-of-sample statistics (descriptive)\n\n**Development evidence.** On the 21 development tasks, K1 had:',
    'Development and OOS statistics labeled as separate strands.', '4.8.4')
rep(F, 'On the 49 OOS tasks, T2 had a CI of [6.808, 11.400] and an exact one-sided Wilcoxon p below 10⁻¹⁵.',
    '**OOS evidence.** On the 49 OOS tasks, T2 had a bootstrap 95% CI of the mean Q − Dijkstra of [6.808, 11.400] (10,000 resamples, seed 20261110) and an exact one-sided Wilcoxon p below 10⁻¹⁵.',
    'OOS bootstrap described with its resample count and seed.', '4.8.4')

# ---------------------------------------------------------------- 4.9 fig09
rep(F, 'Occupancy is therefore useful for *ranking* candidates for verification, but only the counterfactual proof establishes a choke.',
    '''Occupancy is therefore useful for *ranking* candidates for verification, but only the counterfactual proof establishes a choke. Figure 4.?hc shows the distinction on a conceptual example without measured values: an edge with high occupancy that has a bypass, and an edge on every route whose removal alone makes the target unreachable.

![Figure 4.?hc: Policy hotspot versus verified choke (conceptual example; no measured values)](fig:qa_fig09_hotspot_vs_choke)''',
    'fig09 inserted with its explanation.', '4.9.2')

# ---------------------------------------------------------------- 4.12
rep(F, '## 4.12. Demo and System Validation\n\nThe Demo jobs illustrate the application on the two lab collections. They use T2 for 200,000 episodes with Q seed 1 and manifest 20261104, and are not population evidence (Section 3.1).',
    '## 4.12. Engineering Demo and System Validation\n\nThe Demo jobs illustrate the application on the three lab collections. They use T2 for 200,000 episodes with Q seed 1 and manifest 20261104, and are not population evidence (Section 3.1). Each deep-analysis result applies to one entry → target pair.',
    'Section renamed Engineering Demo; three collections; pair-scope statement.', '4.12')
rep(F, 'Demo1 is the domain AD.RLADPATH.COM with entry RLD1.ENTRY and target Domain Admins. Selector v2 chose it automatically. Its characteristics:',
    'Demo1 is the domain AD.RLADPATH.COM with entry RLD1.ENTRY and target Domain Admins. The job was created during the release tests, when selector v2 still suggested the task; planner v2 now selects the same pair as the primary choke representative of Demo1 (Section 3.9.5). Its characteristics:',
    'Demo1 provenance corrected: selector v2 at release time; planner v2 selects the same pair.', '4.12.1')
rep(F, 'Figure 12 illustrates the two kinds of verdict on the Demo1 graph, with the values of Table 51:',
    'Figure 4.?cf illustrates the two kinds of verdict on the Demo1 graph, with the values of Table 51:', 'Figure label updated.', '4.12.1')
rep(F, '![Figure 12: Single-edge counterfactuals on Demo1: verified choke versus policy hotspot](fig:fig5_6_counterfactual|5.6)',
    '![Figure 4.?cf: Single-edge counterfactuals on Demo1: verified choke versus policy hotspot](fig:fig5_6_counterfactual|5.6)', 'Figure label updated.', '4.12.1')
rep(F, 'Demo2 has entry RLD2.ENTRY, d* = 3, 7 modeled actions and 4 MemberOf context edges. The T2 job took 60.9 s.',
    'Demo2 has entry RLD2.ENTRY, d* = 3, 7 modeled actions and 4 MemberOf context edges. The pair was chosen by selector v2 before the planner existed; planner v2 selects RLD2.OPS as the primary representative of Demo2 (Section 3.9.5). The T2 job took 60.9 s.',
    'Demo2 provenance stated.', '4.12.2')
rep(F, 'and 27.22 after 200,000 (Figure 13).', 'and 27.22 after 200,000.', 'Reference to the removed checkpoint figure deleted.', '4.12.2')
rep(F, '''Figure 13 (Section 4.7.3) shows the checkpoint returns of the T2 jobs on the two Demos, with DP and Dijkstra as horizontal references and the phase boundary at 50,000 episodes.

''', '', 'Paragraph about the removed checkpoint figure deleted.', '4.12.2')
rep(F, '![Figure 14: Expected return of the four methods on the two Demo datasets (T2 jobs)](fig:fig5_5_demo_methods)',
    'Figure 14 compares the expected return of the four methods on Demo1 and Demo2.\n\n'
    '![Figure 14: Expected return of the four methods on Demo1 and Demo2 (T2 jobs)](fig:fig5_5_demo_methods)', 'In-text reference added.', '4.12.2')

sec(F, '### 4.12.3. System validation and clean-room results', '## 4.13. Summary', '''
### 4.12.3. Demo3: automatic analysis

Demo3 (Section 3.3.1) is the collection on which the complete Automatic flow was exercised: dataset overview, structural planner v2, queue and two per-pair deep analyses. All values below are taken from the report evidence snapshot (Appendix E).

**Dataset overview.** Under the default scope (H = 8, FULL_PROFILE), 37 pairs were in scope: 37 enabled entries (3 disabled accounts excluded) and one Domain Admins target. All 37 were concluded, so coverage is complete (Table 4.?ov). The run took 7.9 s. The two single-edge chokes of the snapshot are CONTROL_GPO (GenericWrite of RLN3.GPO on the GPO RLAD-DEMO3-KG-3X2) and MODIFY_GPO on the same GPO. They form one remediation group with two separate action proofs. Each blocks 30 of the 32 escalation pairs, so the overview labels them per-pair chokes, not common blockers. Across the 32 verified pairs, the overview lists 122 minimal two-edge cut sets, reported per pair and not combined.

Table 4.?ov: Demo3 dataset overview (Automatic mode, H = 8, FULL_PROFILE)

| Quantity | Value |
|---|---|
| In-scope pairs | 37 |
| Concluded pairs | 37 (coverage complete) |
| Goal already satisfied | 5 |
| Reachable and structurally verified | 32 |
| Verified pairs with a single-edge choke | 30 |
| Verified pairs without a single-edge choke | 2 |
| No path within H / inconclusive / failed | 0 / 0 / 0 |
| Remediation groups of the single-edge chokes | 1 (one GPO, 2 action proofs) |

**Planner v2 plan.** Planner v2 produced a complete scope plan with two representatives (Table 4.?pl). RLN3.SVCB → Domain Admins is the primary choke representative and DUNG.USER → Domain Admins the bypass control. The primary’s two chokes affect 30 distinct pairs; summed over the two separate action proofs they give 60 choke–pair proof incidences, a number that explains the proofs and does not enter the ranking. The single GPO remediation group is represented, 0 groups are left unrepresented, and both representatives passed the resource gate. Figure 4.?dt summarizes these structural findings.

Table 4.?pl: Planner v2 representatives on Demo3

| Role | Pair | d* | Single-edge chokes | Distinct affected pairs | Choke–pair proof incidences | Minimal 2-edge cut sets |
|---|---|---|---|---|---|---|
| Primary choke representative | RLN3.SVCB → Domain Admins | 5 | 2 (1 GPO group) | 30 | 60 | 4 |
| Bypass control representative | DUNG.USER → Domain Admins | 2 | 0 | 0 | 0 | 1 |

![Figure 4.?dt: Demo3 structural findings: overview counts, representatives, two GPO action proofs and one remediation group](fig:qa_fig10_demo3_structural_findings)

**Provenance of the deep analyses.** The two deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid. Each job passed all 17 identity checks against the frozen runtime: dataset, pair, H = 8, FULL_PROFILE, model and source digests, configuration, reward, Q-policy and method-set contracts and cache key (Appendix E).

**Deep-analysis results.** Table 4.?dr gives the exact metrics of the four methods on the two representatives.

Table 4.?dr: Demo3 deep-analysis results (T2, 200,000 episodes, Q seed 1, manifest 20261104); each block applies to one entry → target pair

| Pair (role) | Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|---|
| RLN3.SVCB (primary choke representative) | Q-learning (T2) | 20.0437 | 0.3731 | 0.2744 | 3.553 | 0.3496 |
| | Dijkstra | 2.5876 | 0.2180 | 0.3190 | 3.260 | 0.4630 |
| | Myopic Greedy | 6.1413 | 0.3327 | 0.4359 | 5.339 | 0.1960 |
| | DP | 21.4100 | 0.4171 | 0.3257 | 4.019 | 0.2563 |
| DUNG.USER (bypass control representative) | Q-learning (T2) | 74.8394 | 0.8363 | 0.1323 | 2.176 | 0.0314 |
| | Dijkstra | 49.8554 | 0.6255 | 0.2168 | 1.857 | 0.1577 |
| | Myopic Greedy | 63.3881 | 0.7587 | 0.1935 | 2.808 | 0.0001 |
| | DP | 74.8435 | 0.8365 | 0.1325 | 2.178 | 0.0310 |

On the primary pair, T2 is 1.366 below DP and above Dijkstra and Myopic Greedy; on the bypass control it is 0.004 below DP. In the Demo3 jobs, the T2 policy used the unseen-state fallback in 1 of 22 evaluated decisions on the primary pair and in 0 of 10 on the bypass control; these counts describe these two jobs only.

**Verification of the two representatives.**
- **Primary (RLN3.SVCB).** 11 of 11 eligible edges were verified with 0 inconclusive, using 61 counterfactuals in 0.9 s. The two GPO edges are verified single-edge chokes with ΔP(goal) = 0.4171 and ΔV = 21.4100, both proven by the full-model fixed point. The other 9 edges are high-impact edges with bypasses. The 4 minimal two-edge cut sets combine the two GPO application edges and the two session edges (Appendix D). All four top-3 remediation sets are effective but not minimal.
- **Bypass control (DUNG.USER).** 14 of 14 eligible edges were verified with 0 inconclusive, using 111 counterfactuals in 7.2 s. There is no single-edge choke; the only minimal two-edge cut set is the pair of HasSession edges RLAD-WIN01 → RLN3.DAA and RLAD-WIN02 → RLN3.DAB. The AdminTo edge GG_LAB_COLLECTORINVENTORYADMINS → RLAD-WIN01 is attempted in every episode by T2, DP and Myopic Greedy (occupancy 1.0), yet it is a high-impact edge with a bypass (ΔP(goal) = 0.1700), not a choke. None of the four top-3 remediation sets is effective on this pair.

These results are engineering evidence on one lab collection. They are not part of the registered 615 runs and are not population evidence.

### 4.12.4. System validation and test status

Table 65 records the validation of the T2 engineering release and of the full re-run of 2026-11-14. The code freeze of 2026-11-15 was then checked separately. Two groups of results are kept apart: the acceptance checks of the frozen package (Table 4.?fa) and the regression run of the whole repository (Table 4.?fr).

Table 65: Validation results of the T2 release and of the full re-run

| Check | Result |
|---|---|
| T2 release tests (backend) | written failing first; 16/16 pass |
| Targeted backend modules (17) | 339 passed |
| V4 operations gate | 323 passed, 8 skipped (Windows symlink) |
| Frontend type check / lint / build | 0 / 0 / 0 errors |
| Vitest (sequential) | 559/559 at release; 568/568 after the later UI commits |
| Vitest (default parallel mode) | intermittent 5-second timeouts under load (555–556/559 at release); the same tests pass alone |
| Browser UAT (1,440 / 390 px, zoom 125 / 150%) | 0 JS exceptions, 0 overflow, tooltip inside frame, no verdict words |
| Cache miss / hit; Automatic vs Manual | first job miss with 1 worker; repeat hit and Manual hit with 0 workers |
| Real worker Q SHA regression | 3/3 Demos equal to the locked readiness Q SHA; 50,000 checkpoint = C5 Q SHA |
| History after restart | 3 T2 and 9 historical jobs (7 C5, 2 K1) open; historical files byte-identical |
| Clean-room (fresh clone of the release version) | release verification passed (615 rows); targeted backend 248/249; Vitest 558/559; smoke: Demo1 cache miss 175.5 s → Q 56.4938, Q digest equal to the locked digest, checkpoint 50,000 equal to the C5 digest; second request cache hit; JSON, CSV and Markdown exports returned |
| Clean-room failures | 2 tests read files excluded from version control that are absent from a clone; both pass in the workspace |
| 615 reproduction (technical closure) | 615/615 complete, Q SHA and rows identical, largest metric difference 0.0 |
| Full re-run (2026-11-14) | 615/615 registered runs re-executed: Q SHA and rows identical, largest metric difference 0.0, 0 runs with Q > DP (15,341 s of run time, 8 parallel workers, peak RSS 64 MB); verified-choke contract on the 41 tasks recomputed with identical results (67 chokes, 18 cut sets, 290 candidates); both sensitivity analyses (30 + 45 runs) recomputed with identical rows; every number of the registered-study, development, OOS, statistical-test, sensitivity, choke-verification and remediation tables recomputed from these results without a difference |
| Integrity (2026-11-12) | 3,113 locked files unchanged; reward and model digests unchanged; dataset and Demo ZIPs equal; release verification 615 rows |

Table 4.?fa: Code-freeze acceptance checks (2026-11-15)

| Check | Result |
|---|---|
| Tests of the extracted frozen source package | 88/88 passed |
| Release verification (verify_release) | passed; 615 registered rows |
| Frontend type check / lint / build | passed |
| Planner test: ranking by distinct affected pairs, not by proof incidences | passed |
| Planner test: a stale job whose identity no longer matches is not reused | passed |
| Demo3 browser smoke (real API, workers and Chromium: upload, overview with 37 of 37 pairs concluded, choke list, plan with 2 representatives, queue, results) | passed |

Table 4.?fr: Full repository regression (2026-11-15)

| Suite | Result |
|---|---|
| Backend tests of the whole repository | 591 passed, 5 failed, 24 errors, 7 skipped |
| Frontend tests (Vitest) | 577 of 578 passed |

The remaining failures relate to historical or moved fixtures and to pre-existing conditions. For example, the failing frontend test reads a data file that was moved to the historical archive on 2026-11-14. They are listed rather than hidden: the acceptance checks of the frozen package pass, but the test suite of the whole repository is not fully green.

The system meets its reproducibility claims on the platform where it was tested:
- the scientific rows reproduce byte-for-byte;
- the production policy reproduces its locked Q-tables through the real worker and API path;
- a clean clone of the release commit reproduces the Demo result.
''', 'New Section 4.12.3 Demo3 (overview 37/37/5/32/30/2; planner v2 30 distinct pairs and 60 incidences; 2 action proofs; 1 group; 0 unrepresented; required provenance wording; deep results; verification); Section 4.12.4 separates freeze acceptance (88/88, verify_release 615, typecheck/lint/build, duplicate-count test, stale-job test, browser smoke) from the full repository regression (591/5/24/7; Vitest 577/578).', '4.12.3–4.12.4')

sec(F, '## 4.13. Summary', None, '''
## 4.13. Summary by Research Question

- **RQ1 (explicit, reproducible MDP).** The snapshot is transformed into a finite-horizon MDP whose state, action mask, STOP, horizon, transitions and reward are fixed in code and identified by digests (Chapter 3). All 615 C5 runs were re-executed with the Q SHA and the result rows identical in 615/615 runs and a maximum metric difference of 0.0; the T2 episode-50,000 gate passed on 615/615 identities; Q ≤ DP held in every evaluated run. The probabilities remain literature-informed simulation parameters.
- **RQ2 (Q-learning against shortest-path baselines and the optimum).**
  - *Original C5 study.* C5 obtained higher expected returns than the fixed unit-cost shortest-path baseline on the multi-route profiles (+10.6 to +15.4) and a small loss on the single-chain KERBEROS profile. Against Dijkstra, the gain is significant on ACL and MIXED (Holm-adjusted p = 0.0078; a test added after the V4 plan). Against the better of Dijkstra and Topology Greedy, the primary V4 test, no profile is significant. C5 stayed 1.149 below the optimum on average and equaled it on 11 of 41 tasks.
  - *Paired T2 evaluation.* At the task level T2 was at least as good as C5 on all 41 tasks (30 wins, 11 draws, 0 losses), was 0.189 below the optimum on average and equaled it on 19 of 41 tasks; the mean seed standard deviation fell from 1.040109 to 0.186833. T2 was significant against both Dijkstra and the best baseline on ACL, GPO and MIXED and significantly better than C5 on ACL and MIXED; KERBEROS was not significant, and FULL is descriptive only. T2 is a post-hoc configuration with four times the C5 budget, evaluated on the same graph; schedule and budget are not separated.
- **RQ3 (verified chokes and automatic analysis).** The verification found 67 per-task chokes on 14 distinct edges and 18 minimal cut sets on the 41 registered tasks, all proven by the fixed point. The most-used edge of the optimal attacker was a choke in only 10 of 41 tasks, and policy-based remediation sets were effective only on the 27 tasks with a single-edge choke. On Demo3 the automatic overview concluded 37 of 37 pairs, found one GPO remediation group that blocks 30 of the 32 escalation pairs, and planner v2 chose a primary choke representative (30 distinct affected pairs) and a bypass control whose most-used edge has a bypass.
''', 'Summary rewritten by research question.', '4.13')
