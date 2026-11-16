"""Chapter 3 changes for v3.2: final section structure, new figures, physical marker, Demo3, planner v2, statistics,
reproduction wording, code freeze."""
from mdpatch import rep, sec

F = 'CHAPTER_3_DRAFT.md'

# ---------------------------------------------------------------- 3.1
rep(F, '4. **Engineering Demo.** The interactive application, which analyzes an uploaded SharpHound ZIP and trains T2 for new jobs. Its results on two lab collections (Demo1, Demo2) illustrate the method and are not population evidence.',
    '4. **Engineering Demo.** The interactive application, which analyzes an uploaded SharpHound ZIP and trains T2 for new jobs. Its results on three '
    'lab collections (Demo1, Demo2 and Demo3) illustrate the method and the automatic analysis; they are not population evidence.',
    'Evidence layer 4 includes Demo3.', '3.1')
rep(F, '- **Reported by project records:** the development rounds, the out-of-sample check, the Demo jobs, the readiness check and the test and clean-room records. Their numbers were audited against the stored result files, but the runs were not repeated.',
    '- **Reported by project records:** the development rounds, the out-of-sample check, the Demo jobs, the readiness check and the test and '
    'clean-room records. Their numbers were audited against the stored result files; these runs were not repeated for this report. The Demo3 overview '
    'and its two deep-analysis jobs were copied with SHA-256 checks into a report evidence snapshot (Appendix E).\n\n'
    'Within layer 3, the development rounds, the out-of-sample (OOS) check and the Demo-readiness check are reported separately, because they answer '
    'different questions and use different task sets. Chapter 4 therefore keeps five strands apart: the original C5 study, the paired T2 evaluation, '
    'the development evidence, the OOS evidence and the engineering Demo.',
    'Re-execution scope made explicit; Demo3 evidence snapshot; five reporting strands named.', '3.1')
rep(F, '''Figure 1 shows the end-to-end workflow. An uploaded snapshot is validated and converted into AD facts. In Automatic mode, every same-domain (entry account, Domain Admins group) pair in scope is surveyed and structurally verified, and the results are aggregated into a dataset overview with explicit coverage (Section 3.9.2). One task, chosen by the user from that overview or in Manual mode, is then trained: its environment is built with horizon H = 8. Four methods are evaluated exactly in the same environment. The edges used most by each policy are then reported as remediation candidates, and every modeled action edge is checked separately by exact counterfactual removal.

![Figure 1: End-to-end methodology of RL-ADPath (scientific study, development and Demo share the same environment, reward and evaluator)](fig:fig3_1_pipeline)''',
    '''Figure 3.?ev summarizes the four layers, their status and the claims that each layer supports. The statistical procedure of each layer is fixed in Section 3.11.5, and the research questions are answered layer by layer in Section 4.13.

![Figure 3.?ev: The four evidence layers of the study and the claims each layer supports](fig:qa_fig06_experimental_evidence_design)''',
    'Old methodology figure replaced by the evidence-layer diagram (fig06); the workflow description moved to Section 3.2.3.', '3.1')

# ---------------------------------------------------------------- 3.2
sec(F, '## 3.2. Physical and Logical Architecture', '## 3.3. Data Collection and Dataset Construction', '''
## 3.2. System Architecture

### 3.2.1. Physical Architecture

The physical topology of the final lab deployment has not yet been confirmed for this report. No topology is therefore drawn, and no host, address, network segment or deployment location is stated. The method fixes only the roles. Data collection is the only interaction with the lab: SharpHound, run with a domain account on a collection host, queries the directory and the sessions of the domain-joined machines, and its output is transferred as a ZIP archive to an analysis workstation. After collection, RL training, policy evaluation and choke verification run offline and do not execute attack techniques against the live lab or any production system.

[PHYSICAL ARCHITECTURE FIGURE TO BE INSERTED AFTER FINAL LAB DEPLOYMENT CONFIRMATION]

### 3.2.2. Logical Architecture

Figure 3.?la shows the logical architecture in five layers: presentation, API and orchestration, analysis services, the scientific engine, and storage and evidence. The application consists of a web backend, a web frontend and an isolated analysis worker. Heavy analysis never runs inside the web process: the backend starts one worker per job and supervises it with memory and time guards.

![Figure 3.?la: Logical architecture of RL-ADPath in five layers](fig:qa_fig02_logical_system_architecture)

Two outputs of the architecture are easily confused. The policy-occupancy and remediation analysis ranks the edges that each policy uses and proposes remediation sets; these are candidates only. The choke-point verifier tests every modeled action edge by exact counterfactual removal, and only the verifier can declare a choke point. Table 9 lists the components with their responsibilities, inputs and outputs.

Table 9: Components of RL-ADPath

| Component | Responsibility | Input | Output |
|---|---|---|---|
| Dataset Intake and Validation | check the archive against size and type limits; compute digests | SharpHound ZIP | stored dataset with raw and content digests |
| AD Fact Extraction | convert the collections into typed AD facts; compute the conservative goal slice | stored dataset | principals, ACEs, memberships, sessions, GPO links; slice certificate |
| Pair Survey | classify every (entry, target) pair by bounded breadth-first search | AD facts | pair statuses and shortest witnesses |
| Automatic Dataset Overview | structurally verify every in-scope pair (single-edge chokes, minimal 2-edge cut sets) and aggregate the verdicts with explicit coverage; no training | AD facts, scope | per-pair verdicts, scoped choke list, coverage |
| Structural Planner v2 and Queue | derive representative pairs from the verified overview and run their deep analyses one pair at a time | overview, resource gate | representative plan; queued per-pair jobs |
| Resource Gate | build the task universe under the operational budget | task | pass, or refusal before any job exists |
| Finite-Horizon MDP Environment | task build, action universe, probability manifest, transitions and reward | AD facts, task, profile, manifest seed | environment shared by every method |
| Tabular Q-learning | train the Q-table under the selected Q-policy contract | environment | Q-table, its digest, checkpoints, diagnostics |
| Dijkstra, Myopic Greedy and Exact DP | the three reference methods | environment | three policies; the DP optimum |
| Exact Policy Evaluator | evaluate every policy exactly and enforce Q ≤ DP | environment, policies | return, P(goal), P(detected), E[actions], P(stop) |
| Policy Occupancy and Remediation Analysis | occupancy per edge, top-3 remediation sets and their exact effect | policies, environment | hotspots, remediation sets, bypass witnesses |
| Choke-Point Verifier | single-edge counterfactuals, full-model proofs, minimal cut sets | environment, baseline values | edge classes, proofs, coverage |
| Isolated Analysis Worker and Result Store | job execution, progress, result record with digest, cache | job request | verified result record |
| Web Interface and Export Service | upload, overview, plan, progress, result views, task graph, exports | analysis results | views; JSON, CSV and Markdown exports |

The core model, reward and learning code is small; most of the implementation concerns validation, contracts and verification. This reflects the emphasis on fail-closed handling and provenance rather than on algorithmic complexity. The backend uses Python 3.14, FastAPI and networkx; the frontend uses React, TypeScript and Cytoscape.js for graph rendering (versions in Table 34).

### 3.2.3. End-to-End Workflow

Figure 3.?wf shows the workflow from an AD snapshot to verified choke points and exported results. An uploaded snapshot is validated and converted into AD facts. In Automatic mode, every same-domain (entry account, Domain Admins group) pair in scope is surveyed and structurally verified, the results are aggregated into a dataset overview with explicit coverage, and a structural planner proposes representative pairs (Section 3.9). Each deep analysis trains one pair: its environment is built with horizon H = 8, the four methods are evaluated exactly in the same environment, the edges used most by each policy are reported as remediation candidates, and every modeled action edge is checked separately by exact counterfactual removal. The research study uses the same environment, reward, evaluator and verifier on the tasks of the ADSynth V2 graph.

![Figure 3.?wf: End-to-end workflow of RL-ADPath, from an AD snapshot to verified choke points and exported results](fig:qa_fig01_end_to_end_research_workflow)
''', 'Section 3.2 renamed System Architecture; 3.2.1 Physical Architecture keeps only the roles and carries the controlled marker (no topology, host, address or VLAN); old deployment figure removed; 3.2.2 uses the five-layer diagram (fig02); component table gains the planner/queue row; 3.2.3 End-to-End Workflow with fig01.', '3.2')

# ---------------------------------------------------------------- 3.3.1 Demo3
rep(F, 'The two Demo datasets are small, were designed for illustration and were viewed many times during development. They are **not** a holdout, and results on them do not indicate performance on arbitrary AD environments.',
    'Demo3 is a third SharpHound collection of the same lab domain, made with the same collector version (2.17.1.0, data format version 6; file '
    'timestamps of 2026-11-14). It contains 29 users, 11 computers, 90 groups, 16 GPOs, 15 OUs and 206 containers. Demo3 is used only as engineering '
    'evidence for the Automatic analysis: it is the collection on which the dataset overview, structural planner v2 and the per-pair deep analyses were '
    'exercised end to end (Section 4.12.3). Its ZIP digest and the identifiers of its two deep-analysis jobs are listed in Appendix E.\n\n'
    'The three Demo datasets are small, were designed or used for illustration and were viewed many times during development. They are **not** a '
    'holdout, and results on them do not indicate performance on arbitrary AD environments.',
    'Demo3 described from its SharpHound metadata (collector 2.17.1.0, object counts read from the ZIP).', '3.3.1')

# ---------------------------------------------------------------- 3.4.1 fig03
rep(F, '''Figure 2 illustrates this distinction on Demo1, a SharpHound collection from the project’s controlled lab (Section 3.3.1). Solid edges are modeled actions, whereas dashed MemberOf edges provide supporting privilege context. Two routes converge before the final AdminTo and HasSession actions leading to the target group.

![Figure 2: Attack-graph semantics on the Demo1 task: modeled actions and MemberOf supporting relations](fig:fig3_0_attack_graph)''',
    '''Figure 3.?mp illustrates this distinction on a small placeholder graph and shows how the snapshot is mapped to the components of the MDP defined in Section 3.5. Solid edges are action relations and become RL actions; dashed MemberOf edges are supporting relations and only decide whether an action is enabled. The state, transition, reward, horizon and action mask of the right-hand panel are specified in Sections 3.5 and 3.6.

![Figure 3.?mp: Mapping of an AD snapshot to the finite-horizon MDP (illustrative graph; names are placeholders)](fig:qa_fig03_ad_graph_to_mdp_mapping)''',
    'Demo1 attack-graph figure replaced by the AD-to-MDP mapping diagram (fig03); Demo1 is still shown in Figure 4.?cf.', '3.4.1')

# ---------------------------------------------------------------- 3.5
rep(F, 'The analysis task is modeled as a finite-horizon MDP (S, A, P, R, H).',
    'The analysis task is modeled as a finite-horizon MDP (S, A, P, R, H), whose mapping from the snapshot is illustrated in Figure 3.?mp.',
    'Cross-reference to fig03.', '3.5.1')
rep(F, '''These probabilities are **simulation assumptions**. They are not measured success or detection rates of any real technique, and they are not presented as representative of any particular level of monitoring (Section 5.8).''',
    '''Failure and detection probabilities are literature-informed simulation parameters. The cited sources support the modeled technique structure and relative observability, but they do not provide empirically calibrated per-technique probabilities for this AD environment. They are therefore not measured success or detection rates of any real technique, they do not model detection by a deployed IDS or EDR product, and they are not presented as representative of any particular level of monitoring (Section 5.8).''',
    'Required probability formulation inserted.', '3.5.5')
rep(F, '''![Figure 3: One decision step of the MDP: the three stochastic outcomes of a real action, and the voluntary STOP decision](fig:fig3_2_transition)

''', '', 'Transition-step figure removed; its content is part of fig03 and of Eq. (3.5).', '3.5.5')
rep(F, 'No published source gives these probabilities per MITRE technique (Table 3.?m), so they are drawn per edge from the simulation setting of [4].',
    'No published source gives these probabilities per MITRE technique (Table 3.?m); MITRE ATT&CK describes techniques and their detection data sources, not numeric probabilities. They are therefore drawn per edge from the simulation setting of [4].',
    'Clarified that MITRE gives no numeric probabilities.', '3.6.1')

# ---------------------------------------------------------------- 3.7
rep(F, '## 3.7. Q-learning, C5 and T2', '## 3.7. Tabular Q-Learning, C5 and T2', 'Heading renamed to the final structure.', '3.7')
rep(F, '''It motivated the K1, K4 and T2 development rounds (Section 3.7.7). Figure 3.?l shows the training loop.

![Figure 3.?l: One training episode of the tabular Q-learning trainer (C5 and T2 share this loop)](fig:fig3_trainloop)''',
    '''It motivated the K1, K4 and T2 development rounds (Section 3.7.7). Figure 3.?tl shows the training loop that C5 and T2 share.

![Figure 3.?tl: Training loop of tabular Q-learning with count-based exploration and reverse replay (C5 and T2 share this loop)](fig:qa_fig04_q_learning_training_loop)''',
    'Training-loop figure replaced by the QA diagram (fig04).', '3.7.5')
rep(F, '''Figure 4 shows (a) the coefficient c(k) with the phase boundary at episode 50,000 and (b) the resulting step size c/√n. The development history (K1 and the K4 family) is shown in Appendix B.

![Figure 4: Step-size schedule of C5 and T2 Staged](fig:fig3_3_schedules)

''', '''Figure 3.?ct compares the two training contracts: C5 uses 0.5/√n for 50,000 episodes; T2 uses the same first phase and then 0.1/√n up to episode 200,000, without resetting the Q-table, the counters, ε or the random-number streams. The figure also shows the reproduction gate at episode 50,000. The development history of the schedules (K1 and the K4 family) is shown in Appendix B.

''', 'Schedule figure replaced by the contracts diagram (fig05), placed after the contract table (3.7.8).', '3.7.7')
rep(F, '| Known limitation | in the Demo-readiness check (VerifiedChoke v2 file) the policy fell back on unseen states in 10.7% of its decisions (6/56; C5: 3/42 = 7.1%) |',
    '| Known limitation | Demo-readiness context only (one Demo file, VerifiedChoke v2): the policy fell back on unseen states in 10.7% of its decisions (6/56; C5 job on the same file: 3/42 = 7.1%); a registered-study fallback figure for C5 is unavailable |',
    'Fallback numbers labeled as Demo-readiness context; registered C5 fallback stated as unavailable.', '3.7.8')
rep(F, 'The greedy policy is built as described in Section 3.7.6.',
    '''![Figure 3.?ct: Training contracts of C5 and T2 and the episode-50,000 reproduction gate](fig:qa_fig05_c5_t2_training_contracts)

The greedy policy is built as described in Section 3.7.6.''', 'fig05 inserted after Table 16.', '3.7.8')

# ---------------------------------------------------------------- 3.8
rep(F, '## 3.8. Baselines and Exact DP Reference', '## 3.8. Baselines and Exact Reference', 'Heading renamed to the final structure.', '3.8')
