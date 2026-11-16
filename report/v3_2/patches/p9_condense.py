"""Length control of Chapter 3 (target 35-42 pages): remove repetition and implementation detail that other sections
already state, drop the old job-lifecycle figure (not one of the 10 QA diagrams) and Algorithm 3 (its content is Eq. 3.11
and Figure 3.?ct), and place neighbouring landscape diagrams next to each other so that fewer portrait pages end early.
No result, number or claim is removed."""
from mdpatch import rep, rep_between

F = 'CHAPTER_3_DRAFT.md'
C = 'Condensed for length; the same facts are kept or stated elsewhere in the chapter.'

# 3.2: logical-architecture diagram moved next to the workflow diagram (two consecutive landscape pages)
rep(F, '''![Figure 3.?la: Logical architecture of RL-ADPath in five layers](fig:qa_fig02_logical_system_architecture)

''', '', 'fig02 moved to the end of Section 3.2.3, next to fig01 (consecutive landscape pages).', '3.2.2')
rep(F, 'Figure 3.?la shows the logical architecture in five layers:', 'Figure 3.?la (at the end of Section 3.2) shows the logical architecture in five layers:',
    'Forward reference to fig02.', '3.2.2')
rep(F, '![Figure 3.?wf: End-to-end workflow of RL-ADPath, from an AD snapshot to verified choke points and exported results](fig:qa_fig01_end_to_end_research_workflow)',
    '![Figure 3.?la: Logical architecture of RL-ADPath in five layers](fig:qa_fig02_logical_system_architecture)\n\n'
    '![Figure 3.?wf: End-to-end workflow of RL-ADPath, from an AD snapshot to verified choke points and exported results](fig:qa_fig01_end_to_end_research_workflow)',
    'fig02 placed before fig01 at the end of Section 3.2.', '3.2.3')

# 3.3.3
rep_between(F, 'The intake component accepts a ZIP archive produced by SharpHound', 'GPOs with their links and OU containment.',
            'The intake component accepts a ZIP archive produced by SharpHound or by a BloodHound-compatible generator; SharpHound writes its '
            'collections as JSON files that BloodHound ingests [15]. Uploads are treated as untrusted input: before any parsing, the archive must be '
            'a ZIP of at most 128 MiB with at most 512 regular, unencrypted JSON members (at most 64 MiB each), and the collections must pass schema '
            'validation; otherwise the upload is refused and no dataset is stored. Two digests identify a dataset, the SHA-256 of the raw ZIP bytes '
            'and a digest of the parsed, canonical content, and both are recomputed on every later read. A containment reference to an object '
            'outside the collection is accepted with a recorded topology warning. The fact-extraction component converts the collections into '
            'typed facts that follow the BloodHound edge semantics [14]: principals with their enabled, SPN and LAPS flags; direct group '
            'memberships; ACEs; local administrator assignments; sessions; and GPOs with their links and OU containment.', C, '3.3.3')

# 3.5.6 (state-component table folded into the text; the components are those of Section 3.5.2)
rep(F, 'and the number of remaining steps h (Table 14).', 'and the number of remaining steps h.', 'Reference to the removed state table.', '3.5.2')
rep_between(F, 'All methods (trainer, baselines, DP, evaluator and verifier) access the task', 'this digest was unchanged in every audited round.',
            'All methods (trainer, baselines, DP, evaluator and verifier) access the task through the same small set of environment operations: '
            'the initial state; the legal real actions of a state; whether STOP is allowed; the exact outcome distribution of an action with the '
            'resulting state and reward; one sampled transition (training only); the decision key (Eq. 3.2); and the removal of a set of edges, '
            'which returns a fresh environment and rejects STOP. None of the methods reads the facts directly. Every component of a state '
            '(controlled accounts, administered hosts, added memberships, granted and owned objects, controlled and modified GPOs, remaining steps, '
            'failed actions and the detection flag) is an immutable value, so states are hashable. Holder sets are never stored: whether a '
            'principal holds a right is recomputed from the membership closure, so MemberOf remains a derived relation rather than a state '
            'variable. The reward component implements Eq. (3.6); it rejects a goal or detection reported without an action, gives detection '
            'priority if both are reported (−51), and adds nothing for STOP, a dead end or horizon exhaustion. The reward, the C5 configuration, '
            'the trainers and the evaluator are hashed together, and this digest was unchanged in every audited round.',
            'State-component table removed (components listed in the text and in Section 3.5.2); environment interface condensed.', '3.5.6')

# 3.7: training-loop and contract diagrams placed together after Section 3.7.7
rep(F, '''Figure 3.?tl shows the training loop that C5 and T2 share.

![Figure 3.?tl: Training loop of tabular Q-learning with count-based exploration and reverse replay (C5 and T2 share this loop)](fig:qa_fig04_q_learning_training_loop)''',
    'Figure 3.?tl (after Section 3.7.7) shows the training loop that C5 and T2 share.',
    'fig04 moved next to fig05 (consecutive landscape pages).', '3.7.5')
rep(F, '''The development history of the schedules (K1 and the K4 family) is shown in Appendix B.

''', '''The development history of the schedules (K1 and the K4 family) is shown in Appendix B.

![Figure 3.?tl: Training loop of tabular Q-learning with count-based exploration and reverse replay (C5 and T2 share this loop)](fig:qa_fig04_q_learning_training_loop)

![Figure 3.?ct: Training contracts of C5 and T2 and the episode-50,000 reproduction gate](fig:qa_fig05_c5_t2_training_contracts)

''', 'fig04 and fig05 placed together.', '3.7.7')
rep(F, '''![Figure 3.?ct: Training contracts of C5 and T2 and the episode-50,000 reproduction gate](fig:qa_fig05_c5_t2_training_contracts)

The greedy policy is built as described in Section 3.7.6.''', 'The greedy policy is built as described in Section 3.7.6.', 'fig05 moved (see 3.7.7).', '3.7.8')
rep_between(F, 'The T2 trainer re-uses the same loop with a schedule function; Algorithm 3 shows the only difference.', 'nothing is reset\n 6:',
            'The T2 trainer re-uses the same loop and changes only the coefficient c(k) of Eq. (3.11), a pure function of the episode index; '
            'the Q-table, the counters, ε and the random-number streams carry over, and a copy of the Q-table and its SHA-256 digest are stored at '
            'every checkpoint.\n\nREMOVE_ALG3_TAIL 6:', 'Algorithm 3 (phase switch) replaced by one sentence; Eq. (3.11) and Figure 3.?ct carry the same content.', '3.7.8')
rep_between(F, '\n\nREMOVE_ALG3_TAIL 6:', '```\n', '\n', 'Algorithm 3 removed.', '3.7.8')

# 3.8.6
rep_between(F, 'Dijkstra [19] computes the fewest-hop plan once from the initial state, with a deterministic tie-break',
            'Topology Greedy is used only in the 615-study analysis and in historical results.\n\n', '', C + ' (Sections 3.8.1–3.8.4 state the same rules.)', '3.8.6')

# 3.9.5
rep_between(F, 'The survey service implements Section 3.9.1. Each pair receives one status:', 'This bypass avoids a, so it must contain b.',
            'The survey assigns each pair one status: *reachable* (a witness of length 1 ≤ d* ≤ 8 exists), *no path within horizon*, *goal already '
            'satisfied* (witness of length 0) or *inconclusive* (the slice could not be built or the search exceeded 50,000 states). It also reports '
            'the representative routes, branch points, bypass and shared actions, technique types and a resource estimate of every task. The '
            'overview adds the statuses *verified* (the search for single-edge chokes and minimal 2-edge cut sets was completed) and *partial* (a '
            'budget stopped that search). Its structural verification reuses the primitives of the choke-point verifier (Section 3.10) without '
            'modifying them, does not use the occupancy-based candidate ordering and computes no return, P(goal) or DP value. The candidates are '
            'restricted by two exact observations:\n'
            '- every single-edge choke lies on the shortest witness W, because removing an edge outside W leaves W intact;\n'
            '- in every minimal 2-edge cut {a, b}, one edge a lies on W, and the other edge b lies on the bypass witness found after a is removed. '
            'This bypass avoids a, so it must contain b.', C, '3.9.5')

# 3.10.6
rep_between(F, 'The Choke-Point Verifier implements Section 3.10. Unlike edge-blocking optimizers', 'Algorithm 5 gives the procedure for one edge.',
            'The Choke-Point Verifier implements Section 3.10. It consists of a candidate enumerator that records a reason for every excluded edge, '
            'the counterfactual itself, the full-model check (least fixed point with at most 10,000 rounds and, if needed, a bounded breadth-first '
            'search within H = 8 limited to 20,000 states), the classifier, the occupancy and top-k computation of the remediation sets, and a '
            'separate analysis of the MemberOf supporting relations. Algorithm 5 gives the procedure for one edge.', C, '3.10.6')

# 3.11.1
rep_between(F, 'The metrics are those of Table 8. All values are exact expectations under the evaluated model. The two units of analysis are:',
            'Statistical tests use the task (Section 3.11.2). Each difference has a fixed meaning:',
            'Each difference has a fixed meaning:', 'Repeated sentences on the units of analysis removed (Section 3.11.2 states them).', '3.11.1')

# 3.12.2 (old lifecycle figure removed; Table 24 keeps the order of operations)
rep_between(F, 'Submitting a job follows Figure 8. A task whose survey status', '(fig:fig4_2_lifecycle)\n',
            'A task whose survey status is not *reachable*, or that exceeds the resource budget, is refused (HTTP 409) before any job, worker or '
            'history entry exists. Otherwise the backend computes the cache identity and looks for a valid cached result under a lock; a hit is '
            'returned immediately without starting a worker, and a request that arrives while another worker is running is refused (HTTP 429). On '
            'a miss, the backend writes the job request, which records every contract value the worker must reproduce, and starts the worker.\n',
            'Old job-lifecycle figure removed (not one of the 10 QA diagrams); the lifecycle is described in the text and Table 24.', '3.12.2')
