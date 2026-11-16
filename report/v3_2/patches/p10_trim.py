"""Second length pass on Chapter 3: component table replaced by the five-layer diagram, Demo1 worked example shortened
(Chapter 4 reports the full Demo1 results), overview results of Demo1/Demo2 moved to Chapter 4 (they are results, not
method), implementation paragraphs of 3.12.2-3.12.3 condensed. No number is changed; moved numbers keep their wording."""
from mdpatch import rep, rep_between

F = 'CHAPTER_3_DRAFT.md'
F4 = 'CHAPTER_4_DRAFT.md'

rep_between(F, 'Table 9 lists the components with their responsibilities, inputs and outputs.',
            '| Web Interface and Export Service | upload, overview, plan, progress, result views, task graph, exports | analysis results | views; JSON, CSV and Markdown exports |\n',
            'The components of each layer are named in Figure 3.?la.\n',
            'Component table removed for length; the five-layer diagram (fig02) names the same components.', '3.2.2')

rep_between(F, 'Demo1 (Section 3.3.1) shows the whole chain from AD data to a verified choke on one small task.', 'Section 4.12.1 reports the full Demo1 results.',
            '''Demo1 (Section 3.3.1) shows the whole chain from AD data to a verified choke on one small task; every value below is taken from the Demo1 analysis records.

1. **AD data and legal actions.** The collection contains five modeled action relations and four MemberOf relations on the route to Domain Admins. The attacker starts by controlling RLD1.ENTRY. Through its membership of GG_RLD1_W01_ADM it holds that group’s AdminTo right, so in the initial state two real actions are legal, plus STOP: the GenericAll action RLD1.ENTRY → RLD1.SVC and the AdminTo action GG_RLD1_W01_ADM → RLAD-WIN01. MemberOf is never an action; it only decides who holds a right (Section 3.4.1).
2. **Shortest route.** The shortest route has three actions (d* = 3): GenericAll on RLD1.SVC, AdminTo on RLAD-WIN02 (through the membership of RLD1.SVC in GG_RLD1_W02_ADM) and the HasSession step to RLD1.DA, a member of Domain Admins. Each action can succeed, fail (the action is locked for the episode) or be detected (reward −51), with the probabilities of manifest 20261104.
3. **Learned values and policy.** At the end of T2 training the learned values in the initial state are 55.96 for RLD1.ENTRY → RLD1.SVC, 40.73 for GG_RLD1_W01_ADM → RLAD-WIN01 and 0 for STOP, so the greedy policy starts with the GenericAll action (Table 50 in Appendix D). After a failure of that action, the policy reaches a state with probability 0.197 in which the fixed plan would stop, and takes the bypass through RLAD-WIN01 and RLD1.OPS instead (Q 30.78 against 0 for STOP).
4. **Exact return.** The exact evaluator gives the T2 policy an expected return of 56.4938, equal to DP. The learned root value, 55.96, is an estimate learned from sampled episodes and is not expected to equal the exact return of the resulting policy.
5. **Edge removal.** Removing GG_RLD1_W02_ADM → RLAD-WIN02 makes Goal A unreachable (full-model fixed point), so it is a verified choke (ΔP(goal) = 0.7160, ΔV = 56.4938). Removing RLD1.ENTRY → RLD1.SVC, the edge used by every method in every episode, leaves the replayed bypass (d* rises from 3 to 4, ΔP(goal) = 0.2127): it is a high-impact edge, not a choke. The MemberOf relation RLD1.DA → Domain Admins lies on every witness and is reported as a supporting bottleneck relation, not as an action choke.

Section 4.12.1 reports the full Demo1 results.''', 'Demo1 worked example condensed to five steps; all its values are kept.', '3.10.7')

rep_between(F, 'Applied to the first two lab collections under the default budgets, the overview completed with full coverage:',
            'Demo3 is reported in Section 4.12.3.',
            'The overview and planner results of the three lab collections are reported with the engineering Demo in Section 4.12.',
            'Overview and planner results of Demo1 and Demo2 moved to Section 4.12 (results, not method).', '3.9.5')
rep(F4, 'Each deep-analysis result applies to one entry → target pair.',
    '''Each deep-analysis result applies to one entry → target pair.

**Overview of Demo1 and Demo2.** Under the default budgets the overview completed with full coverage on both collections:
- **Demo1:** 34 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 5 were verified; all 5 have a single-edge choke. The HasSession edge RLAD-WIN02 → RLD1.DA is a choke of all 5 pairs and is therefore labeled a common blocker in scope. The AdminTo edge GG_RLD1_W02_ADM → RLAD-WIN02 is a choke of 3 of the 5 pairs. The run took 0.7 s.
- **Demo2:** 35 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 6 were verified. The HasSession edge RLAD-WIN02 → RLD2.DA blocks all 6 pairs. The AdminTo edge GG_RLD2_W02_ADM → RLAD-WIN02 blocks 4 pairs, and the GenericAll edge RLD2.OPS → RLD2.SVC blocks 1 pair. The run took 4.2 s.

For the pairs RLD1.ENTRY and RLD2.ENTRY, the overview reports the same 2 chokes and the same 2 and 1 minimal cut sets as the analysis jobs below. On both collections planner v2 produced a complete scope plan with one primary choke representative and no bypass control, because every verified pair has a single-edge choke. On Demo1, the primary is RLD1.ENTRY → Domain Admins, whose 2 chokes represent both remediation groups and affect 5 distinct pairs (8 choke–pair proof incidences). On Demo2, the primary is RLD2.OPS → Domain Admins, whose 3 chokes represent all 3 groups and affect 6 distinct pairs (11 incidences).''',
    'Demo1/Demo2 overview and planner v2 results placed in the engineering Demo section (moved from 3.9.5, unchanged).', '4.12')
rep(F4, 'planner v2 now selects the same pair as the primary choke representative of Demo1 (Section 3.9.5).',
    'planner v2 now selects the same pair as the primary choke representative of Demo1 (above).', 'Reference updated after the move.', '4.12.1')
rep(F4, 'planner v2 selects RLD2.OPS as the primary representative of Demo2 (Section 3.9.5).',
    'planner v2 selects RLD2.OPS as the primary representative of Demo2 (above).', 'Reference updated after the move.', '4.12.2')

rep_between(F, 'The cache identity is the digest of the dataset and task, the C5 configuration digest',
            'The backend supervises the worker process tree with a 3 GiB memory guard and a 1,800-second timeout.',
            'The cache identity is the digest of the dataset and task, the configuration and analysis sources, the run parameters (horizon, Q seed, '
            'manifest seed, profile) and the contract identities (demo contract, method set, Q-policy contract with its schedule, choke-verification '
            'and reward contracts). The selection mode is **not** part of the identity, and a different Q-policy contract produces a different key, '
            'so a C5 result can never be returned for a T2 request; a cached result is re-validated against these contracts before it is returned. '
            'The worker re-reads the dataset, re-verifies both digests and the configuration and source digests, runs the steps of Table 24 and '
            'writes the result record followed by its digest; the backend supervises it with a 3 GiB memory guard and a 1,800-second timeout.',
            'Cache and worker paragraphs condensed.', '3.12.2')
rep_between(F, 'The result record groups the identity of the dataset, task, model, profile, horizon and manifest',
            'because their cache identities differ, new jobs never reuse them.',
            'The result record groups the identities and digests of the dataset, task, model, profile, horizon and manifest, the contracts, the '
            'training details with the release decision, the task, the results of the four methods, remediation and choke verification, and the '
            'claim flags. The JSON, CSV and Markdown exports serialize the same record, so no export can present a Demo result as part of the '
            'registered study. Historical jobs remain readable with explicit labels and are never reused for new requests.',
            'Result-record paragraph condensed.', '3.12.2')
rep_between(F, 'The backend exposes research services (the locked 615 results and supplementary evidence)',
            'Errors are returned as structured codes, never as tracebacks or file paths.\n\n', '',
            'Backend-service paragraph removed (the API layer is shown in Figure 3.?la).', '3.12.3')
