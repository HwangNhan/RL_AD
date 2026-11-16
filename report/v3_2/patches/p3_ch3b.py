"""Chapter 3 (second part): 3.9 Task Survey and Automatic Analysis (planner v2), 3.10, 3.11 statistics, 3.12 freeze, 3.13."""
from mdpatch import rep, sec

F = 'CHAPTER_3_DRAFT.md'

# ---------------------------------------------------------------- 3.9
sec(F, '## 3.9. Task Selection and Resource Limits', '## 3.10. Choke-Point Verification and Remediation Methodology', '''
## 3.9. Task Survey and Automatic Analysis

### 3.9.1. Pair survey

An uploaded snapshot can contain many (entry, target) pairs. Before any training, the survey checks each candidate pair, up to 10,000 pairs, with a breadth-first search for the shortest witness within H = 8 (at most 50,000 states per pair). It assigns each pair a status (Section 3.9.5).

The survey reads only topology. It never reads Q-values, returns, DP values or outcomes. A pair is trainable only when its status is *reachable*; pairs beyond the survey limit are counted separately as not surveyed.

### 3.9.2. Automatic mode: dataset overview

A single (entry, target) pair describes one attacker starting point, not the whole snapshot. An earlier version of Automatic mode analyzed only the one pair recommended by selector v2, and its result could be read as a verdict on the dataset. The recommended pair can, for example, have no single-edge choke while other entries of the same domain do, or the reverse. Automatic mode therefore runs four steps:
1. **Scope.** The entries are every enabled User or Computer accepted by the model, and the targets are the Domain Admins groups (RID 512) with a matching domain SID. No account is excluded by its name or role: collector, administrative and service accounts stay in scope. Only same-domain pairs are analyzed; cross-domain pairs are counted and reported as not analyzed. The user may narrow the scope by entry, target or entry type, and a narrowed scope is recorded as user-chosen.
2. **Structural verification of every pair.** Each pair receives a status: *goal already satisfied*, *no path within H*, *inconclusive*, *verified* or *partial* (Section 3.9.5). For a reachable pair, its single-edge chokes and minimal 2-edge cut sets are found by the exact counterfactual procedure of Section 3.10, without training, DP, Q-values or probabilities.
3. **Scoped aggregation.** The per-pair verdicts are combined into a dataset overview whose statements are limited by its coverage.
4. **Representative plan and per-pair deep analysis.** Structural planner v2 derives representative pairs from the verified results (Section 3.9.3), and the user runs their deep analyses with one action. No training starts without that action.

The overview verifies every in-scope pair structurally. It does not train any policy, and it does not read a Q-value, an expected return, P(goal), P(detected), a DP value or any post-training outcome.

Pairs are processed in a fixed order published with the overview: round robin over the targets and, for each target, entries ordered by SHA-256 of (dataset digest, entry SID). The order does not depend on any result, so a budget cut does not favor any group of accounts. A run is limited to 500 computed pairs and 1,500 seconds, and each pair to 50,000 search states, 200 counterfactuals and 60 seconds. Each pair result is stored before the next pair starts. A cancelled or budget-limited run can therefore be resumed: stored conclusive results are reused, and only the remaining pairs are computed.

An overview is *completed* only when every in-scope pair is concluded; otherwise it is *partial* or *cancelled*, and it states how many pairs are not concluded. A pair without a single-edge choke after a complete search is reported separately from a pair that was not concluded. Chokes are grouped across pairs by the semantic identity of the modeled action: every field except the task-local identifier. A Kerberoast action from two different entries thus remains two identities. CONTROL_GPO and MODIFY_GPO on the same GPO are successive steps on one object in the simulator, so they are reported in one remediation group with two separate action proofs, not as two independent ACLs. Each grouped choke receives one scope label:
- *common blocker in scope*, only when coverage is complete and the action is a verified choke of every in-scope pair that needs escalation;
- *blocks every checked pair*, when it is a choke of every verified pair but coverage is incomplete;
- *per-pair choke* otherwise, with the number of pairs it blocks.

The 2-edge cut sets are minimal, not minimum, and are reported per pair; they are not combined into a dataset-wide cut. Dataset-wide structural statements come only from this overview and its coverage.

### 3.9.3. Structural planner v2 and the deep-analysis queue

The structural planner (contract goal-a-v4-structural-planner-v2) builds an *automatic deep-analysis plan* from the verified results of the overview. The plan is derived from structural evidence only: verified single-edge chokes, minimal 2-edge cut sets and pre-training topology counts of each pair. A pair is eligible only if it has a path within H, is concluded, does not already satisfy the goal and passes the resource gate. The plan has three kinds of representative:
- **Primary choke representative.** When any concluded pair has a verified single-edge choke, the primary is such a pair.
- **Additional choke representatives.** A deterministic greedy set cover adds pairs until every verified remediation group is represented or a limit of three choke representatives is reached. Groups left unrepresented are counted and reported.
- **Bypass control representative.** At most one verified pair without a single-edge choke is added as a control case in which bypass routes exist. It becomes the primary only when no concluded pair has a verified single-edge choke, and the interface then says so.

Table 3.?pk gives the ranking keys. Earlier criteria dominate, and every tie is broken by a SHA-256 key, never by display or dictionary order.

Table 3.?pk: Ranking keys of structural planner v2 (earlier criteria dominate)

| Rank | Choke representatives | Bypass control representative |
|---|---|---|
| 1 | remediation groups not yet represented (more first) | has a verified minimal 2-edge cut set |
| 2 | distinct affected pairs: pairs blocked by at least one of the pair’s verified chokes (more first) | distinct first actions (more first) |
| 3 | technique types (more first) | bypass routes (more first) |
| 4 | branch points (more first) | technique types (more first) |
| 5 | representative routes (more first) | branch points (more first) |
| 6 | bypass routes (more first) | SHA-256 of (dataset digest, entry SID, target SID, profile, H) |
| 7 | d* > 1 (true first) | – |
| 8 | estimated universe states, then actions (fewer first) | – |
| 9 | SHA-256 of (dataset digest, entry SID, target SID, profile, H) | – |

**Distinct affected pairs and proof incidences.** One remediation group can hold more than one action proof: on one GPO, CONTROL_GPO and MODIFY_GPO are two separate proofs that block the same pairs. The first version of the planner ranked candidates by the sum of the pairs over the candidate’s choke proofs, so a pair blocked by two proofs was counted twice. Planner v2 ranks by distinct affected pairs. The sum is still reported, as *choke–pair proof incidences*, but it only explains the proofs and never enters the ranking. On Demo3 the primary representative affects 30 distinct pairs through 60 incidences (Section 4.12.3).

The plan is a *complete scope plan* only when every in-scope pair is concluded; otherwise it is a *partial coverage plan* built from the concluded pairs, and it states that it is provisional. Plans are stored per overview fingerprint: a changed overview gives a new fingerprint and a new plan, and a request with an outdated plan identifier is refused. The planner is a pure function of the stored overview, so the same overview always gives the same plan.

One action of the user runs the plan as a queue. Each representative is trained separately, in plan order, through the same job interface, preflight, resource gate and cache as Manual mode. The queue uses an immutable snapshot of the plan; it can be cancelled and resumed, and a failing representative does not stop the others. A pair that already has a job is not trained again only when the stored request and the verified result match the full expected job identity: dataset, pair, profile, H, model, source and configuration digests, reward, Q-policy and method-set contracts and cache key. Figure 3.?ap shows the whole Automatic flow.

![Figure 3.?ap: Automatic analysis: dataset overview, structural planner v2 and the deep-analysis queue](fig:qa_fig07_automatic_overview_planner_v2)

Each deep-analysis result applies to one entry → target pair. The result of every representative states its pair, its role, the overview it came from and the coverage at planning time, together with the sentence: “This deep-analysis result applies to this entry → target pair. Dataset-wide structural claims come from the dataset overview.”

**Selector v2 (Manual mode only).** Selector v2 is not part of Automatic mode; it only orders the pairs offered in Manual mode. It ranks the reachable pairs by a lexicographic key that favors *instructive* tasks: tasks with alternative routes and branch points, on which a sequential policy can differ from a fixed plan (Table 21). Because it reads topology only, it can favor a pair without any verified choke, which is why Automatic mode does not use it. In Manual mode the user chooses the pair; the same preflight and gate apply, and the job is recorded as a Manual selection.

Table 21: Lexicographic ranking key of selector v2, used only to order the pairs of Manual mode; earlier criteria dominate

| Rank | Criterion |
|---|---|
| A | at least 2 representative routes |
| B | at least 2 distinct first actions, or a branch point |
| C | bypass or shared actions used by ≥ 2 routes |
| D | more technique types |
| E | d* ≥ 3 |
| F | more modeled actions |
| G | not a mid-route start; then fewer initial privileges |
| H | smaller resource estimate |
| I | stable identity (entry, target) as the final tie-break |

Neither the overview, the planner nor the selector reads any Q-value, return, DP value, P(goal), detection probability, post-training result or account name. This prevents a circular selection in which tasks would be chosen because Q performs well on them.

### 3.9.4. Resource gate

Exact DP and exact counterfactual verification grow with the size of the task universe. A Demo job must finish in minutes on a laptop, so the resource gate builds the task universe under an operational budget:
- at most 2,000 universe states;
- at most 200 actions;
- 20 seconds;
- 512 MiB.

A task that exceeds the budget is refused before any job is created (HTTP 409). The budget is an operational limit of the interactive Demo; it is not a scientific limit, and the model, H and research code are unchanged. Its calibration notes that the 41 registered ADSynth tasks have FULL_PROFILE universes of 5 to 1,340 states, whereas computer-entry pairs of a large upload exceed 100,000 states within seconds. The gate decision is cached per dataset, pair, task identity, horizon, profile, model digest and gate and budget version; an unknown outcome, such as a probe timeout, is never cached.

This is the practical form of the state-space explosion that limits tabular RL and exact DP on attack graphs (Section 5.7); in the general AD setting with failure and detection probabilities, even computing the optimal attacker value is #P-hard [18].

### 3.9.5. Implementation of the survey and the overview

The survey service implements Section 3.9.1. Each pair receives one status: *reachable* (a witness of length 1 ≤ d* ≤ 8 exists), *no path within horizon*, *goal already satisfied* (witness of length 0), or *inconclusive* (the slice could not be built or the search exceeded 50,000 states); pairs beyond the 10,000-pair limit are counted as not surveyed. For every surveyed task the service also reports the representative routes, branch points, bypass and shared actions, the technique types and a resource estimate.

The dataset overview uses its own per-pair statuses: *goal already satisfied*, *no path within H*, *inconclusive*, *verified* (the search for single-edge chokes and minimal 2-edge cut sets was completed) and *partial* (a pair budget or the deadline stopped that search). Its structural verification reuses the primitives of the choke-point verifier (Section 3.10) without modifying them: the same task build, the same full-model replay and the same proof of unreachability. It does not use the occupancy-based candidate ordering, and it computes no return, P(goal) or DP value. The candidates are restricted by two exact observations:
- every single-edge choke lies on the shortest witness W, because removing an edge outside W leaves W intact;
- in every minimal 2-edge cut {a, b}, one edge a lies on W, and the other edge b lies on the bypass witness found after a is removed. This bypass avoids a, so it must contain b.

The search therefore removes each witness edge alone and then, for each witness edge that is not a choke, each edge of its bypass witness together with it. When every check concludes, the result is exhaustive for single edges and for 2-edge cuts; cut sets of three or more edges are not searched, and this is stated in the coverage of every pair. On every reachable pair of Demo1 and Demo2 (5 and 6 pairs), these results were compared with the choke-point verifier of Section 3.10 run on the same task. Both found the same chokes and the same minimal 2-edge cut sets, identified by their edge keys, on 11 of 11 pairs.

The overview runs in an isolated worker process under the same kind of supervision as an analysis job (2 GiB memory, 3,600 seconds), and at most one overview runs at a time. A request with the same identity attaches to the running worker instead of starting another. The identity contains the dataset digest, the user-chosen scope, H, the profile, the model digest, the digest of the overview and verifier sources, and the pair and run budgets. Per-pair results are stored atomically under a key of the dataset, pair, profile, H, model digest and implementation digest. A stored partial or inconclusive result is reused only when its budget is at least the budget of the new run.

Applied to the first two lab collections under the default budgets, the overview completed with full coverage:
- **Demo1:** 34 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 5 were verified; all 5 have a single-edge choke. The HasSession edge RLAD-WIN02 → RLD1.DA is a choke of all 5 pairs and is therefore labeled a common blocker in scope. The AdminTo edge GG_RLD1_W02_ADM → RLAD-WIN02 is a choke of 3 of the 5 pairs. The run took 0.7 s.
- **Demo2:** 35 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 6 were verified. The HasSession edge RLAD-WIN02 → RLD2.DA blocks all 6 pairs. The AdminTo edge GG_RLD2_W02_ADM → RLAD-WIN02 blocks 4 pairs, and the GenericAll edge RLD2.OPS → RLD2.SVC blocks 1 pair. The run took 4.2 s.

For the pairs RLD1.ENTRY and RLD2.ENTRY, the overview reports the same 2 chokes and the same 2 and 1 minimal cut sets as the analysis jobs of Section 4.12. Structural results come only from the overview; expected return, P(goal) and the comparison of the four methods exist only for a pair that is trained.

On both collections planner v2 produced a complete scope plan with one primary choke representative and no bypass control, because every verified pair has a single-edge choke. On Demo1, the primary is RLD1.ENTRY → Domain Admins, whose 2 chokes represent both remediation groups and affect 5 distinct pairs (8 choke–pair proof incidences). On Demo2, the primary is RLD2.OPS → Domain Admins, whose 3 chokes represent all 3 groups and affect 6 distinct pairs (11 incidences). The Demo2 job of Section 4.12 analyzed RLD2.ENTRY, which was chosen by selector v2 before the planner existed. Demo3 is reported in Section 4.12.3.

The planner, the queue and the provenance records are separate modules: the locked analysis interface, the verifiers, the resource gate and the Demo cache identity are unchanged.
''', 'Section 3.9 rewritten as Task Survey and Automatic Analysis: overview contract (no training, no Q/return/P(goal)/P(detected)/DP), planner v2 with distinct affected pairs as the ranking criterion and proof incidences as explanation only, strict job reuse, pair-scope sentence, selector v2 limited to Manual ordering; selector screenshot removed; planner v2 values for Demo1/Demo2 (5/8 and 6/11) from PLAN_V2_DEMOS.txt.', '3.9')

# ---------------------------------------------------------------- 3.10
rep(F, '## 3.10. Choke-Point Verification and Remediation Methodology', '## 3.10. Choke-Point Verification', 'Heading renamed to the final structure.', '3.10')
rep(F, '''Algorithm 5 (Section 3.10.6) gives the procedure for one candidate edge, and Figure 5 summarizes the decision.

![Figure 5: Classification of a candidate edge (policy hotspot, high-impact edge, verified choke, inconclusive)](fig:fig3_4_classification)''',
    '''Algorithm 5 (Section 3.10.6) gives the procedure for one candidate edge, and Figure 3.?cv summarizes the single-edge decision and the search for minimal two-edge cut sets.

![Figure 3.?cv: Exact choke verification by single-edge and two-edge counterfactuals with full-model proofs](fig:qa_fig08_exact_choke_verification)''',
    'Classification figure replaced by the exact verification diagram (fig08).', '3.10.4')
rep(F, 'The greedy policy therefore starts with the GenericAll action (Table 50).',
    'The greedy policy therefore starts with the GenericAll action (Table 50 in Appendix D).', 'Table location updated (moved to Appendix D).', '3.10.7')

# ---------------------------------------------------------------- 3.11
rep(F, '## 3.11. Experimental Protocol, Metrics and Statistics', '## 3.11. Experimental Protocol and Statistics', 'Heading renamed to the final structure.', '3.11')
sec(F, '### 3.11.2. Unit of analysis and tests', '### 3.11.3. Study protocols', '''
### 3.11.2. Unit of analysis

In the 615-run study each task is run under 3 manifests × 5 Q seeds. These 15 runs are not independent observations of the task population, so the **unit of analysis is the task**: the runs are averaged per task, and every test uses the task-level differences. C5 and T2 are run on the same 615 identities, and their comparison is paired at the task level; the 1,230 runs are not 1,230 independent samples. The profile FULL has a single task and is reported descriptively, without a test.

A test with 10 tasks has a minimum attainable two-sided p-value of 2/2¹⁰ ≈ 0.00195. When many task differences are zero, the minimum attainable p-value is larger; KERBEROS has only 4 non-zero C5 − best baseline differences and therefore a minimum p of 0.125. The procedures of each evidence layer are fixed in Section 3.11.5.
''', 'Section 3.11.2 reduced to the unit of analysis; the test procedures moved to the new Section 3.11.5.', '3.11.2')
sec(F, '## 3.12. Implementation and Reproducibility', '### 3.12.1. Reproducibility controls', '''
### 3.11.4. Reproduction and checkpoint evidence

The original C5 study was re-executed in full on 2026-11-14. All 615 of the 615 C5 runs were re-executed; the Q SHA matched in 615/615 runs, the result rows were identical in 615/615 runs, and the maximum metric difference was 0.0 (Section 4.4.1).

Learning checkpoints exist in two forms, and only these are claimed:
- **Supplementary learning reproduction.** 15 of the 615 runs (the first task of each profile, 3 manifests, Q seed 101) were re-run with checkpoint recording, 51 checkpoints per run. Each reproduced the original Q SHA and result row, and an on/off gate showed that recording does not change training.
- **T2 episode-50,000 digest gate.** In the paired T2 evaluation, the Q-table of every T2 run at episode 50,000 was compared with the stored C5 Q digest of the same identity; the gate passed on 615/615 identities.

A full Q trajectory of the original 615 C5 runs was not recorded; only their final Q-tables and result rows are stored.

### 3.11.5. Statistical procedures

Table 3.?st fixes, for every evidence layer, the statistical unit, the primary test, the multiplicity correction, the interval and the status of the resulting claim. The procedures are those of the stored analysis scripts; no result was recomputed with a different procedure for this report.

Table 3.?st: Statistical procedures by evidence layer

| Evidence layer | Unit | Primary test | Multiplicity | Interval | Claim status |
|---|---|---|---|---|---|
| Original C5 study, C5 − best baseline (V4 plan) | task: mean of 15 runs | exact two-sided sign-flip permutation test of the mean task-level difference, by full enumeration; Wilcoxon signed-rank (Pratt) as a secondary statistic [20] | Holm [21] over the four profiles with 10 tasks | 95% t-interval on the task differences | registered; confirmatory within the model |
| Original C5 study, C5 − Dijkstra (proposal benchmark) | task | the same permutation test; exact Wilcoxon as a secondary statistic | Holm over the four profiles | 95% t-interval | added after the V4 plan; reported next to the primary test |
| Paired T2 evaluation: T2 − Dijkstra, T2 − best baseline, T2 − C5 | task: mean of 15 paired runs | exact two-sided sign-flip permutation test; exact Wilcoxon stored as a supplementary statistic only | Holm over the four profiles, within each comparison family | 95% t-interval | supplementary; post-hoc configuration; plan fixed before the runs; not an external holdout |
| Development rounds (K, K4, T2) | task: mean of 5 seeds | none confirmatory; one-sided exact Wilcoxon reported descriptively | none | percentile bootstrap of the mean [22], 10,000 resamples, seed 20261110 | descriptive; the tasks were used for selection |
| OOS check | task: mean of 3 seeds | none confirmatory; one-sided exact Wilcoxon reported descriptively | none | percentile bootstrap of the mean, 10,000 resamples, seed 20261110 | descriptive; within-dataset, not external |
| Engineering Demo (Demo1–Demo3) | one job: one pair, Q seed 1 | none | none | none; values are exact expectations | illustration only; not population evidence |

The permutation test flips the sign of every task difference in all 2¹⁰ = 1,024 combinations and counts how often the absolute mean is at least the observed one. The t-interval is approximate and assumes near-normal task differences. Bootstrap intervals appear only in the development and OOS analyses, whose stored scripts use them; they are not used in the original C5 study or in the paired T2 evaluation.

## 3.12. Implementation and Reproducibility
''', 'New Sections 3.11.4 (C5 re-execution 615/615, Q SHA 615/615, rows 615/615, max diff 0.0; 15-run checkpoint reproduction with 51 checkpoints/run; T2 episode-50,000 gate 615/615; no full trajectory claimed) and 3.11.5 (procedure table by evidence layer, from the stored scripts: C5 permutation + Holm + t-interval, Wilcoxon secondary; T2 sign-flip + Holm, Wilcoxon supplementary; bootstrap 10,000 only in development and OOS).', '3.11.4–3.11.5')

# ---------------------------------------------------------------- 3.12
rep(F, 'The frontend has a Data & Analysis view (upload, validation, survey, Automatic dataset overview or Manual selection, and submission) and a Result view. In Automatic mode, the overview panel shows the scope, the coverage and the state of the run, with controls to cancel or resume it. It also shows the grouped chokes with their scope labels and the pairs they block, the verified pairs without a single-edge choke, and a table of every in-scope pair. Opening a pair shows its witness, chokes, bypass witnesses and minimal cut sets, with a button that trains T2 for that pair only.',
    'The frontend has a Data & Analysis view (upload, validation, survey, Automatic dataset overview or Manual selection, and submission) and a Result view. In Automatic mode, the overview panel shows the scope, the coverage and the state of the run, with controls to cancel or resume it. It also shows the grouped chokes with their scope labels and the number of distinct pairs they block, the verified pairs without a single-edge choke, and a table of every in-scope pair. A plan card lists the representatives of planner v2 with their roles, ranking components and resource-gate verdicts, and one button runs them as a queue with a progress bar; there is no single “suggested task”. Opening a pair shows its witness, chokes, bypass witnesses and minimal cut sets, with a button that trains T2 for that pair only. In Manual mode, selector v2 orders the offered pairs.',
    'Frontend description updated to the plan card and queue; no single suggested task in Automatic mode.', '3.12.3')
rep(F, 'For Demo1 the interface draws the structure of Figure 2 and marks its two verified chokes in red: the AdminTo edge GG_RLD1_W02_ADM → RLAD-WIN02 and the HasSession edge RLAD-WIN02 → RLD1.DA (Section 4.12.1).',
    'For Demo1 the interface marks the two verified chokes in red: the AdminTo edge GG_RLD1_W02_ADM → RLAD-WIN02 and the HasSession edge RLAD-WIN02 → RLD1.DA (Section 4.12.1 and Figure 4.?cf).',
    'Reference to the removed Demo1 figure redirected to Figure 4.?cf.', '3.12.3')
rep(F, 'The Automatic dataset overview (Section 3.9.2) adds 31 backend test functions in one module and 3 interface tests. They cover graphs with renamed objects and changed SIDs, scope rules, budgets, cancellation and resumption, and the scope labels.',
    'The Automatic dataset overview (Section 3.9.2) adds 31 backend test functions in one module and 3 interface tests. They cover graphs with renamed objects and changed SIDs, scope rules, budgets, cancellation and resumption, and the scope labels. The planner and queue (Section 3.9.3) add 42 backend test functions, including a test that the ranking counts distinct affected pairs and not proof incidences, and a test that a stale job whose identity no longer matches is not reused.',
    'Planner v2 tests (42) described, including the duplicate-count and stale-job tests.', '3.12.4')
rep(F, '## 3.13. Method Limitations', '''### 3.12.5. Code freeze and report evidence snapshot

The software described in this report is frozen as commit c0dd693153a57e58f4a80d512859d189240e13ee with the tag goal-a-v4-demo-freeze-20261115. The frozen model digest begins with 15878668, the digest of the Demo analysis sources begins with 0ea3f1d7, and the frozen source archive has a SHA-256 beginning with 3d05e594. The report evidence is a separate snapshot: the Demo3 overview and job files, copied with SHA-256 checks and described by their own manifest, are stored in the project’s evidence folder, which version control excludes, so they are not part of the frozen commit. They are engineering evidence and are not part of the registered 615 runs. Appendix A lists the full identifiers.

## 3.13. Method Limitations''', 'New Section 3.12.5 separating the code freeze (commit, tag, digests) from the report evidence snapshot.', '3.12.5')
rep(F, '10. **Scope of the dataset overview.** The Automatic overview analyzes same-domain pairs with Domain Admins targets under FULL_PROFILE only. Cross-domain pairs are counted but not analyzed, and an overview stopped by its budget reports only the pairs it concluded (Section 3.9.2).',
    '10. **Scope of the dataset overview.** The Automatic overview analyzes same-domain pairs with Domain Admins targets under FULL_PROFILE only. Cross-domain pairs are counted but not analyzed, and an overview stopped by its budget reports only the pairs it concluded (Section 3.9.2).\n'
    '11. **Representatives are not the dataset.** The planner trains at most three choke representatives and one bypass control. Their deep-analysis results hold for those pairs only; groups beyond the limit are reported as not represented (Section 3.9.3).',
    'Limitation 11 added (representatives are per-pair evidence).', '3.13')
