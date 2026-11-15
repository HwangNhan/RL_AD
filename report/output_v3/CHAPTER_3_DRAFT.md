# CHAPTER 3 - RESEARCH METHODOLOGY

## 3.1. Research Design and Evidence Layers

This chapter specifies the method that RL-ADPath implements and the design decisions behind it. It covers:
- how an Active Directory (AD) snapshot becomes a finite-horizon Markov Decision Process (MDP);
- how tabular Q-learning policies are trained on that MDP and compared with reference methods;
- how candidate security choke points are verified by exact counterfactual analysis;
- how the experiments are made reproducible.

Every design element is described from the current implementation and from the project’s evidence records; Appendix A lists the identifiers. Unless otherwise indicated, figures and tables were produced by the authors.

The evidence comes from four layers, which are kept separate throughout the report:

1. **Original C5 study.** 615 training runs (41 tasks × 3 probability manifests × 5 Q seeds) on the synthetic ADSynth V2 dataset [11] with the frozen C5 configuration, under the pre-registered V4 plan. It was run first and was not modified after its results were known.
2. **Paired evaluation of T2.** The T2 Staged configuration, developed after the C5 study, was run on exactly the same 615 identities under an analysis plan fixed before those runs (Section 3.11.3). It is a supplementary, paired evaluation on the same graph, not an external holdout.
3. **Policy development.** Pre-registered development rounds (K1, K4, T2), a within-dataset out-of-sample check and a Demo-readiness check, used to choose a policy for the Demo application. They are development evidence; the tasks were used for selection.
4. **Engineering Demo.** The interactive application, which analyzes an uploaded SharpHound ZIP and trains T2 for new jobs. Its results on two lab collections (Demo1, Demo2) illustrate the method and are not population evidence.

The report also separates two kinds of results.
- **Directly re-executed on 2026-11-14:**
  - all 615 C5 runs;
  - the choke verification of the 41 tasks;
  - both sensitivity analyses;
  - the 615 T2 runs.

  Each result was reproduced or produced on that date, and every number of the corresponding tables was recomputed from those results (Section 4.4).
- **Reported by project records:** the development rounds, the out-of-sample check, the Demo jobs, the readiness check and the test and clean-room records. Their numbers were audited against the stored result files, but the runs were not repeated.

Figure 1 shows the end-to-end workflow. An uploaded snapshot is validated and converted into AD facts. In Automatic mode, every same-domain (entry account, Domain Admins group) pair in scope is surveyed and structurally verified, and the results are aggregated into a dataset overview with explicit coverage (Section 3.9.2). One task, chosen by the user from that overview or in Manual mode, is then trained: its environment is built with horizon H = 8. Four methods are evaluated exactly in the same environment. The edges used most by each policy are then reported as remediation candidates, and every modeled action edge is checked separately by exact counterfactual removal.

![Figure 1: End-to-end methodology of RL-ADPath (scientific study, development and Demo share the same environment, reward and evaluator)](fig:fig3_1_pipeline)

**Scope relative to the reviewed literature.** Chapter 2 reviewed a broad family of techniques, including reinforcement learning with Proximal Policy Optimization, neural-network- and GNN-approximated dynamic programming, Evolutionary Diversity Optimization and Non-Splitting-Path kernelization [3]–[8]. The implemented system is narrower and must be described as it is:
- the learner is **tabular Q-learning** [10], [12];
- the reference optimum is an **exact finite-horizon dynamic program**, not a neural approximation;
- remediation candidates are **verified by exact single-edge counterfactuals**, not optimized by an evolutionary search;
- no NSP kernelization is implemented; state-space growth is controlled by a conservative goal slice, a fixed horizon and an operational resource gate (Section 3.9);
- the reward has three components (step cost, goal reward, detection penalty), taken from the NetSecGame design of Rigaki et al. [13]; it is not a MITRE-derived stealth score.

## 3.2. Physical and Logical Architecture

### 3.2.1. Deployment

Figure 3.?p shows a generalized deployment with the known roles. The only interaction with the lab is data collection: SharpHound, run with a domain account on a collection host, queries the directory and the sessions of the domain-joined machines, and its output is transferred as a ZIP archive to an analysis workstation. After collection, RL training, policy evaluation and choke verification run offline and do not execute attack techniques against the live lab or any production system.

![Figure 3.?p: Generalized deployment of RL-ADPath: collection in the controlled lab and offline analysis on one workstation](fig:fig3_physical)

### 3.2.2. Logical architecture

Figure 6 shows the architecture and the analysis flow. The application consists of a web backend, a web frontend and an isolated analysis worker. Heavy analysis never runs inside the web process: the backend starts one worker per job and supervises it with memory and time guards.

The figure separates two outputs that are easily confused. Phase 4 ranks the edges that each policy uses and proposes remediation sets; these are candidates only. Phase 5 verifies every modeled action edge by exact counterfactual removal, and only this phase can declare a choke point.

![Figure 6: Overall architecture and analysis flow of RL-ADPath, from SharpHound ingestion and task selection to policy evaluation, exact choke verification, remediation analysis and result export](fig:fig4_1_architecture)

Table 9 lists the components with their responsibilities, inputs and outputs.

Table 9: Components of RL-ADPath

| Component | Responsibility | Input | Output |
|---|---|---|---|
| Dataset Intake and Validation | check the archive against size and type limits; compute digests | SharpHound ZIP | stored dataset with raw and content digests |
| AD Fact Extraction | convert the collections into typed AD facts; compute the conservative goal slice | stored dataset | principals, ACEs, memberships, sessions, GPO links; slice certificate |
| Pair Survey | classify every (entry, target) pair by bounded breadth-first search | AD facts | pair statuses and shortest witnesses |
| Automatic Dataset Overview | structurally verify every in-scope pair (single-edge chokes, minimal 2-edge cut sets) and aggregate the verdicts with explicit coverage; selector v2 only suggests one task to inspect or train | AD facts, scope | per-pair verdicts, scoped choke list, coverage; the task the user chooses to train |
| Resource Gate | build the task universe under the operational budget | task | pass, or refusal before any job exists |
| Finite-Horizon MDP Environment | task build, action universe, probability manifest, transitions and reward | AD facts, task, profile, manifest seed | environment shared by every method |
| Tabular Q-learning | train the Q-table under the selected Q-policy contract | environment | Q-table, its digest, checkpoints, diagnostics |
| Dijkstra, Myopic Greedy and Exact DP | the three reference methods | environment | three policies; the DP optimum |
| Exact Policy Evaluator | evaluate every policy exactly and enforce Q ≤ DP | environment, policies | return, P(goal), P(detected), E[actions], P(stop) |
| Policy Occupancy and Remediation Analysis | occupancy per edge, top-3 remediation sets and their exact effect | policies, environment | hotspots, remediation sets, bypass witnesses |
| Choke-Point Verifier | single-edge counterfactuals, full-model proofs, minimal cut sets | environment, baseline values | edge classes, proofs, coverage |
| Isolated Analysis Worker and Result Store | job execution, progress, result record with digest, cache | job request | verified result record |
| Web Interface and Export Service | upload, selection, progress, result views, task graph, exports | analysis results | views; JSON, CSV and Markdown exports |

The core model, reward and learning code is small; most of the implementation concerns validation, contracts and verification. This reflects the emphasis on fail-closed handling and provenance rather than on algorithmic complexity. The backend uses Python 3.14, FastAPI and networkx; the frontend uses React, TypeScript and Cytoscape.js for graph rendering (versions in Table 34).

## 3.3. Data Collection and Dataset Construction

### 3.3.1. Lab collection

Demo1 and Demo2 were collected from the team’s controlled Active Directory lab (domain AD.RLADPATH.COM) using SharpHound (collector version 2.17.1.0, collection methods Default and LoggedOn, November 2026). The lab objects were provisioned so that each Demo contains alternative routes and choke points. A third SharpHound-format file, VerifiedChoke v2, was used during development as a demonstration input. It carries the collection identifier of Demo2 but contains additional objects that create several routes and one designed choke. Its construction record is not available, so it is **not** a dataset of this report and is not used as evidence. It appears only in the recorded outcome of the Demo-readiness gate, where T2 failed condition D4 on it (Section 4.7.2 and Appendix B.5). The SHA-256 digests of the ZIP archives are listed in Appendix A. Demo1 and Demo2 are lab collections; they are not enterprise data.

The two Demo datasets are small, were designed for illustration and were viewed many times during development. They are **not** a holdout, and results on them do not indicate performance on arbitrary AD environments.

### 3.3.2. Research dataset (ADSynth V2)

ADSynth generates Active Directory attack graphs that follow Microsoft’s tiered administration model and writes them in a JSON format that can be loaded into BloodHound [11]. The research dataset of this project (ADSynth V2) was built from a frozen ADSynth graph generated with seed 20261107. It has 387 nodes and 1,702 edges. 80 of the edges are labeled augmentation edges, added by the dataset builder of this project to create the entry routes of the five task profiles: 30 for ACL, 30 for MIXED, 15 for GPO, 2 for FULL and 3 continuation edges (AddMember, WriteDacl and HasSession) that join these routes to the target. One service account also received a synthetic service principal name, which makes the Kerberoast route of the KERBEROS tasks possible. The number of alternative routes in each profile is therefore partly a product of this construction (Section 5.8). Independent builds of the dataset are byte-identical; its digest is listed in Appendix A.

The dataset is **one synthetic graph**. The registered tasks, the development tasks and the OOS tasks are all drawn from it.

The 41 registered tasks, the 21 development tasks and the 49 out-of-sample tasks are all drawn from this one graph. Its three probability manifests (Section 3.5.5) are three draws of edge probabilities on the same tasks. They are not three independent environments.

### 3.3.3. Intake and validation

The intake component accepts a ZIP archive produced by SharpHound or by a BloodHound-compatible generator; SharpHound writes its collections as JSON files that BloodHound ingests [15]. Uploads are treated as untrusted input. Before any parsing, the archive must be a ZIP of at most 128 MiB with at most 512 regular, unencrypted JSON members (at most 64 MiB each and 128 MiB in total, without colliding names), and the collections must pass schema validation. A violation is refused with an HTTP error and no dataset is stored.

Two digests identify a dataset: the SHA-256 of the raw ZIP bytes and a digest of the parsed, canonical content. Both are recomputed on every later read, so a modified or truncated file can never be analyzed silently. Collections that contain a containment reference to an object outside the collection are accepted with a recorded topology warning instead of being silently repaired.

The fact-extraction component converts the collections into typed facts that follow the BloodHound edge semantics [14]: principals with their enabled, SPN and LAPS flags; direct group memberships; ACEs; local administrator assignments; sessions; and GPOs with their links and OU containment.

## 3.4. Preprocessing and AD Action Modeling

### 3.4.1. Objects and relations

BloodHound represents an Active Directory environment as a directed graph whose nodes include users, groups, computers, domains, organizational units and Group Policy Objects, while edges represent membership, privilege and session relationships [2], [14]. RL-ADPath consumes SharpHound-compatible collections [15] and converts the relevant relationships into a finite-horizon attack model.

The model distinguishes two relation classes. **Action relations**, such as GenericAll, WriteDacl, AddMember, AdminTo and HasSession, represent privileges that an attacker can exercise and therefore become MDP actions. **Supporting relations**, principally MemberOf, describe inherited group membership and determine whether an action is enabled, but are not themselves executed by the attacker [14].

Consequently, MemberOf relations are excluded from the action set, the Q-table, the shortest action distance d*, policy occupancy and choke-point candidates. They remain visible in the task graph because they explain how a principal obtains the rights required for an action.

Figure 2 illustrates this distinction on Demo1, a SharpHound collection from the project’s controlled lab (Section 3.3.1). Solid edges are modeled actions, whereas dashed MemberOf edges provide supporting privilege context. Two routes converge before the final AdminTo and HasSession actions leading to the target group.

![Figure 2: Attack-graph semantics on the Demo1 task: modeled actions and MemberOf supporting relations](fig:fig3_0_attack_graph)

### 3.4.2. Technique families and action types

The action model of the system generates 12 action types, grouped into three technique families: ACL abuse, Kerberos and host credential access, and GPO abuse. Table 2 lists each type with its family, its enabling condition and the effect it adds to the state.

Table 2: Action types of the V4 model with their enabling conditions (simplified) and effects

| Action type | Family | Enabling condition (holder in the effective set) | Effect added to the state |
|---|---|---|---|
| ADD_MEMBER | ACL | AddMember, GenericAll, GenericWrite or AddSelf on a group | (member, group) membership |
| CONTROL_OBJECT (user) | ACL | GenericAll, ForceChangePassword or AllExtendedRights on an enabled, not yet controlled user | controlled account |
| CONTROL_OBJECT (computer, LAPS) | ACL / host | ReadLAPSPassword, AllExtendedRights or GenericAll on a computer with LAPS | administered host |
| KEY_CREDENTIAL_ACCESS | ACL | AddKeyCredentialLink on an enabled user or computer | controlled account |
| GRANT_RIGHT | ACL | WriteDacl or Owns, or owner rights after ownership | GenericAll-equivalent right on the target |
| TAKE_OWNERSHIP | ACL | WriteOwner on an object not yet owned or granted | owned object |
| ADMIN_ACCESS | host | AdminTo (local administrators) | administered host |
| HOST_IDENTITY | host | administrator of an enabled computer | computer account controlled |
| SESSION_CREDENTIAL_ACCESS | host / credential | administrator of a computer on which an enabled user has a session (HasSession) | controlled account |
| KERBEROAST | Kerberos | target user enabled with a verified SPN; source is the entry account [16] | controlled account |
| CONTROL_GPO | GPO | GenericAll or GenericWrite on a GPO, or a granted GPO | controlled GPO |
| MODIFY_GPO | GPO | a controlled GPO not yet modified (restricted-groups abstraction) | modified GPO |
| GPO_APPLY_HOST | GPO | a modified GPO whose effective link scope contains an enabled computer | administered host |

A right counts when its holder is in the effective set: the controlled accounts, their membership closure, and the synthetic holder that represents rights granted by the attacker. GPO links respect blocked inheritance unless the link is enforced, and disabled links are skipped.

**Discrepancy.** An earlier internal summary listed ten technique types. The implementation contains twelve: KEY_CREDENTIAL_ACCESS and HOST_IDENTITY are separate types, and LAPS control is a variant of CONTROL_OBJECT. This report follows the implementation.

The semantics follow the published meaning of the BloodHound edges [14]:
- GenericAll gives full control of the object;
- WriteDacl allows the DACL to be modified;
- WriteOwner allows the owner to be changed;
- AddMember allows a principal to be added to a group;
- AdminTo denotes local administrator rights;
- HasSession denotes a logged-on session whose credentials can be harvested by a local administrator.

Kerberoasting is modeled after MITRE ATT&CK T1558.003: a domain user requests service tickets for accounts with SPNs and attacks them offline [16]. The model abstracts each technique into a single action with a stochastic outcome. It does not simulate the underlying protocol messages.

Table 3.?m relates the action types to MITRE ATT&CK. A technique is listed only where its ATT&CK page explicitly covers the operation; otherwise the table says that no mapping was verified. The last column lists the audit events that the BloodHound documentation names for each edge [14], and event 4769 for Kerberoasting (Section 2.1.2). These sources show that most techniques leave a trace on the domain controller, but none of them gives a probability of detection. The model therefore does not assign technique-specific probabilities (Section 3.5.5).

Table 3.?m: Action types, the MITRE ATT&CK techniques that explicitly cover them [16], and the audit evidence documented for the corresponding BloodHound edges [14]

| Action type | Relation | MITRE ATT&CK technique | Documented audit evidence |
|---|---|---|---|
| ADD_MEMBER | AddMember, GenericAll | T1098.007 Additional Local or Domain Groups | event 4728 on the DC |
| CONTROL_OBJECT | ForceChangePassword | T1098 Account Manipulation (modifying credentials) | event 4724 on the DC |
| CONTROL_OBJECT | GenericAll | no verified mapping | depends on the attack performed |
| GRANT_RIGHT | WriteDacl, owner rights | no verified mapping | WriteDacl: events 4670 and 4662 on the DC |
| TAKE_OWNERSHIP | WriteOwner | no verified mapping | events 4670 and 4662 on the DC |
| KEY_CREDENTIAL_ACCESS | AddKeyCredentialLink | no verified mapping | event 5136 (with a SACL) and 4768 |
| ADMIN_ACCESS | AdminTo | T1021.002 SMB/Windows Admin Shares | event 4697 on the target when PsExec is used |
| SESSION_CREDENTIAL_ACCESS | HasSession | T1003.001 LSASS Memory | EDR may detect LSASS injection (no event ID named) |
| KERBEROAST | SPN on the target user | T1558.003 Kerberoasting | event 4769 (service ticket request; Section 2.1.2) |
| CONTROL_GPO, MODIFY_GPO, GPO_APPLY_HOST | GenericWrite on a GPO; restricted groups | T1484.001 Group Policy Modification | not stated in the cited sources |

### 3.4.3. Task profiles

The 615-run study evaluates five task profiles. A profile masks technique families before the probability manifest is drawn, so the same graph can be studied with different attacker capabilities. Table 3 lists them. Demo jobs always use FULL_PROFILE.

Table 3: Task profiles

| Profile | Technique families enabled | Use |
|---|---|---|
| ACL_PROFILE | ACL abuse (ADD_MEMBER, CONTROL_OBJECT, GRANT_RIGHT, TAKE_OWNERSHIP, KEY_CREDENTIAL_ACCESS) plus host/session access | 615 study (10 tasks) |
| KERBEROS_PROFILE | Kerberoasting plus the actions needed to use the obtained account | 615 study (10 tasks) |
| GPO_PROFILE | GPO control, modification and application plus host/session access | 615 study (10 tasks) |
| MIXED_PROFILE | ACL, Kerberos and GPO families together | 615 study (10 tasks) |
| FULL_PROFILE | all 12 action types | 615 study (1 task); every Demo job |

### 3.4.4. Goal A

The attacker objective, called *Goal A*, is Domain Admin privilege. It is reached when the attacker controls an **enabled user account** of the target domain whose membership closure reaches the domain’s Domain Admins group (RID 512). The closure includes both the snapshot memberships and the memberships added during the episode.

The goal is expressed through the MemberOf relation, which in BloodHound denotes membership of a security group [14]. Two simpler goal definitions are deliberately not used. Controlling the Domain Admins group object itself is not the goal. Controlling a computer object that is a member of Domain Admins is not enough either, because an interactive Domain Admin identity requires a user account. The target group must be a valid RID-512 group of the domain, which the task builder checks.

### 3.4.5. Task build

The task builder takes the facts, the entry account, the target group, the dataset digest, the profile and the manifest seed. Algorithm 2 shows its steps; any failure returns a status instead of a task.

Algorithm 2: Research task build with a fixed horizon

```
Input: AD facts G, entry account u, target group g, dataset digest, profile ψ, manifest seed σ
Output: a valid task (d*, H, action universe, manifest, slice certificate) or a refusal status
 1: H ← 8; record the task identity (dataset, model, profile, u, g, H, σ)
 2: (G′, certificate) ← conservative goal slice of G for (u, g, H)
 3: G″ ← G′ with the technique families outside ψ masked
 4: w ← fewest-hop witness of Goal A in G″ within H ▷ breadth-first search, deterministic edge order
 5: if no witness exists then return status “no path within horizon”
 6: replay w on the unsliced full model ▷ the build stops with an error if the replay fails
 7: if w is empty then return status “goal already satisfied”
 8: (Aₜₐₛₖ, number of states) ← every action legal in some state reachable within H
 9: draw the failure and detection probabilities of every a ∈ Aₜₐₛₖ from the manifest seed σ
10: return the valid task with d* = |w|, H, Aₜₐₛₖ, the manifest and the certificate
```

The build produces four artefacts that later components reuse: the slice certificate (used by the full-model proofs), the witness and d* (used by Dijkstra, the survey and the verification baseline), the action universe with its state count (used by the Q candidates, the choke candidate universe and the resource gate) and the probability manifest with its digest. The universe is bounded by 2,000,000 states and 200,000 actions; the much tighter budget of the resource gate (Section 3.9.4) applies to Demo jobs.

### 3.4.6. Action identity

Every action receives a stable identifier, a SHA-1 digest of its source, target, type and capability; a second key, the edge key, is used to draw its probabilities (Section 3.5.5). Stable identities guarantee that the same action receives the same probabilities in every run of a manifest, that the Q-table, the remediation sets and the graph refer to the same object, and that ties are broken deterministically. Two different actions can never share an identifier.

## 3.5. MDP Formulation

### 3.5.1. Definition

The analysis task is modeled as a finite-horizon MDP (S, A, P, R, H). Q-learning and dynamic programming are standard methods for finite MDPs [10], and MDP formulations are one of the established Markov-model families used for attack-graph analysis [17]. The components are:

$$ \mathcal{M}=(\mathcal{S},\mathcal{A},P,R,H),\ \ \  H=8 $$ (3.1)

Table 4 fixes the notation. The same symbols are used in Chapters 3 to 5.

Table 4: Notation used in Chapters 3–5

| Symbol | Meaning |
|---|---|
| S, s = (x, F, δ) | finite state space; a state consists of the AD state x, the failed-action set F and the detection flag δ |
| x, h | AD state (privileges held by the attacker); h is the number of remaining steps, h = H at the start |
| F | set of real actions that failed in the current episode |
| δ ∈ {0, 1} | detection flag; δ = 1 is terminal |
| κ(s) | decision key: canonical, hashable form of s used by Q-learning and DP |
| A_{task} | action universe of the task: every modeled action legal in some state reachable within H |
| A_{real}(s) | legal real actions in s (the action mask) |
| C(s) | candidate set: goal-filtered A_{real}(s) plus STOP |
| P(s′ ∣ s, a) | transition probability |
| p_s(a), p_f(a), p_d(a) | success, failure and detection probabilities of action a; p_s + p_f + p_d = 1 |
| R(s, a, s′) | reward of a transition |
| H, γ | horizon (H = 8) and discount factor (γ = 1) |
| π(s), V^{π}(s) | deterministic policy and its expected return |
| V^{*}(s) | optimal value, computed by exact DP |
| Q(κ, a) | learned action value |
| α_n, n(κ, a), c | step size, update count of a pair and step-size coefficient (α_n = c/√n) |
| ε_{k}, k | exploration probability in training episode k |
| d^{*} | length of the shortest action sequence (witness) that reaches Goal A |
| P(goal), P(detected) | probability that an episode ends at Goal A or with detection |
| ρ_{π}(e) | occupancy: probability that policy π attempts edge e in an episode |
| ΔV(e), ΔP_{goal}(e), d^{*}_{−e} | change of the optimal value and of the optimal goal probability, and the shortest distance, when edge e alone is removed |
| B, X^{⋆} | blocked edge set; least fixed point of the action effects (Eq. 3.17) |

### 3.5.2. State and decision key

A state s ∈ S is a triple s = (x, F, δ):
- x is the AD state;
- F is the set of actions that have failed in the current episode;
- δ ∈ {0, 1} indicates whether the attacker has been detected.

The AD state x records everything the attacker has achieved: controlled accounts, hosts with administrator access, added group memberships, objects with granted rights, owned objects, controlled and modified GPOs, and the number of remaining steps h (Table 14).

Because the remaining steps are part of x, the MDP is time-indexed: the same privileges with fewer steps left form a different state, as in the standard treatment of finite-horizon problems [10]. For learning and dynamic programming the state is reduced to a canonical, hashable *decision key*:

$$ \kappa(s)=\big(\mathrm{sort}(x),\ \mathrm{sort}(F),\ \delta\big) $$ (3.2)

Here sort(x) begins with the remaining steps. Keeping the failed actions inside the key is necessary: it makes the “no retry” rule (Section 3.5.5) Markovian, so that the next state depends only on the current state and action, as the MDP framework requires [10]; so a state reached after a failure is distinct from the same privileges without the failure.

The initial state contains only the entry account, with H remaining steps and no failures.

### 3.5.3. Actions, mask and STOP

In state s, the legal real actions are the modeled actions that are executable from x, are not yet in F, and are applied while the episode is still running:

$$ A_{\mathrm{real}}(s)=\{a\in A_{\mathrm{task}}:\ \mathrm{pre}_a(x)\}\setminus F\ \ \ \  \text{if}\ \delta=0,\ h>0,\ \neg\mathrm{goal}(x) $$ (3.3)

Otherwise the set is empty. This is an *action mask*: actions whose preconditions are not met are never offered to any method. Action masking has been discussed in deep RL work on attack-path prediction, where it can hinder learning when the validity of an action depends on the order in which nodes are discovered [9]. In RL-ADPath the complete action set of a task is known before training, so the mask is exact.

In addition to real actions, the attacker may choose a voluntary **STOP** action. STOP is allowed when the attacker has not been detected, steps remain and the goal is not yet reached. It ends the episode with reward 0. STOP lets a rational attacker abandon an attempt whose expected continuation is negative, for example when every remaining action carries a high detection risk.

STOP is a decision, not a privilege edge. It has no probabilities, is never part of a path, and cannot be removed or proposed as a choke point. The implementation rejects it both in edge removal and in the enumeration of choke candidates.

### 3.5.4. Horizon

All four methods are evaluated with the same fixed horizon **H = 8**. The task builder fixes this value, and the Demo analysis refuses any other value. H bounds the number of real actions in an episode. A failed action consumes a step; STOP consumes none and terminates the episode.

The value 8 is an internal design constant, not a number taken from the literature. It leaves room for several failures and detours on tasks whose shortest witness d* is between 2 and 5 actions, while keeping the exact DP and the counterfactual verification tractable on a laptop.

An earlier protocol used H = d* + 1. It is kept only to reopen historical jobs. The current protocol uses a fixed H so that every method faces the same budget whatever the task.

### 3.5.5. Transition model

Each modeled action a has three outcome probabilities, following the attacker model of Goel et al. [18]:
- a **detection** probability p_d(a), which terminates the attack;
- a **failure** probability p_f(a), which consumes the step but lets the attacker continue;
- a **success** probability p_s(a) = 1 − p_f(a) − p_d(a).

In the registered model, p_f and p_d are drawn independently and uniformly from [0, 0.2] for every stable edge, the “independent” setting of Goel et al. [4].

$$ p_f(a),\ p_d(a)\sim\mathcal{U}(0,\,0.2),\ \ \ \  p_s(a)=1-p_f(a)-p_d(a)\ \ge 0.6 $$ (3.4)

The draw is deterministic given the manifest seed: a hash-based generator maps the seed, the component name and the stable edge key of the action (Section 3.4.6) to a 53-bit uniform number. The same task with the same manifest seed therefore always has the same probabilities. The research study uses three manifest seeds (20261104, 20261105, 20261106); Demo jobs use 20261104.

These probabilities are **simulation assumptions**. They are not measured success or detection rates of any real technique, and they are not presented as representative of any particular level of monitoring (Section 5.8).

When the attacker executes a in state s, one uniform number u decides the outcome [18]:

$$ s'=\left\{\begin{array}{ll}(\mathrm{succ}_a(x),\ F,\ 0) & u<p_s(a)\\ (x^{-},\ F\cup\{a\},\ 0) & p_s(a)\le u<p_s(a)+p_f(a)\\ (x^{-},\ F,\ 1)\ \text{(terminal)} & \text{otherwise}\end{array}\right. $$ (3.5)

Here x⁻ denotes x with one step fewer, and succ_a(x) adds the effect of a (Table 2) and also consumes a step. Successor effects only *add* privileges; nothing is ever removed. This monotonicity is used later to prove unreachability (Section 3.10.4).

A failed action is added to F and cannot be retried in the same episode. In the model of [18] a failed edge likewise cannot be traversed, and the attacker continues with other edges. This conservative assumption keeps the state space finite and prevents a policy from repeatedly retrying one low-probability edge.

An episode terminates in one of five ways:
- the goal is reached;
- the attacker is detected;
- the horizon is exhausted;
- no legal real action remains (dead end);
- the attacker chooses STOP.

Three terms are easily confused. A *failure* is an attempted action that neither succeeds nor is detected: the episode continues, but that action cannot be attempted again. A *dead end* is a state in which no legal real action remains, so the episode ends and adds no reward. A *blocked* edge occurs only in the verification of Section 3.10: the edge is removed from a copy of the environment to measure the effect of a remediation, and blocking never happens during training or policy evaluation.

![Figure 3: One decision step of the MDP: the three stochastic outcomes of a real action, and the voluntary STOP decision](fig:fig3_2_transition)

**Interpretation of the three outcomes.** The model treats success, failure and detection as three mutually exclusive outcomes of one attempt, with p_s + p_f + p_d = 1.
- **p_f is the probability of a failure that is not detected.** It is not the probability of every unsuccessful attempt. An attempt that fails *and* is detected counts as a detection.
- **No combined outcome.** In a real network an action can succeed and also raise an alert; the model has no such outcome.
- **Detection ends the episode.** This is a modeling assumption about the defender’s response. In practice, not every alert stops an attacker.
- **No change to the model.** These are properties of the abstraction, stated so that the results are read correctly; the model itself was not changed.

### 3.5.6. Environment interface

All methods (trainer, baselines, DP, evaluator and verifier) access the task through the same small set of environment operations: the initial state; the legal real actions of a state (failed actions excluded, empty when terminal); whether STOP is allowed; the exact outcome distribution of an action and the resulting state and reward; one sampled transition (training only); the decision key (Eq. 3.2); and the removal of a set of edges, which returns a fresh environment and rejects STOP. None of the methods reads the facts directly. The transition model draws one uniform number per real action and maps it to success, failure or detection (Eq. 3.5).

Table 14 lists the components of a state. Every component is an immutable value, which makes states hashable and makes the decision key a canonical tuple.

Table 14: Components of the state

| Component | Content | Changed by |
|---|---|---|
| Controlled accounts | SIDs of controlled accounts (initially the entry) | CONTROL_OBJECT (user), KEY_CREDENTIAL_ACCESS, HOST_IDENTITY, SESSION_CREDENTIAL_ACCESS, KERBEROAST |
| Administered hosts | computers with local administrator access | ADMIN_ACCESS, CONTROL_OBJECT (LAPS), GPO_APPLY_HOST |
| Added memberships | (member, group) pairs added during the episode | ADD_MEMBER |
| Granted / owned objects | objects with a self-granted right / with a changed owner | GRANT_RIGHT / TAKE_OWNERSHIP |
| Controlled / modified GPOs | GPOs under control / already modified | CONTROL_GPO / MODIFY_GPO |
| Remaining steps h | steps left (8 at the start) | every real action (success or failure) |
| Failed actions F | actions that failed in this episode | failure outcome |
| Detection flag δ | detection (terminal) | detection outcome |

Holder sets are never stored. Whether a principal holds a right is recomputed from the membership closure of the snapshot memberships and the added memberships, so MemberOf remains a derived relation rather than a state variable.

The reward component implements Eq. (3.6) and returns the step, goal and detection parts of every transition. It rejects a goal or detection reported without an action, gives detection priority if both are reported (−51), and adds nothing for STOP, a dead end or horizon exhaustion. The reward, the C5 configuration, the trainers and the evaluator are hashed together, and this digest was unchanged in every audited round.

## 3.6. Reward Formulation

### 3.6.1. Reward function

The reward profile, called *C5 Frozen* in this report, assigns:
- −1 to every executed real action;
- +100 when the action reaches the goal;
- −50 when the action is detected.

These weights reproduce the three-part reward of the NetSecGame environment, which gives −1 for any step, 100 for reaching the goal and −50 when the defender detects the agent [13]. In RL-ADPath they are simulation weights that express a preference ordering. They are not costs measured in an AD network.

$$ R(s,a,s') = -1 + 100\cdot\mathbb{1}[\mathrm{goal}(s')] \,-\, 50\cdot\mathbb{1}[\mathrm{detected}(s')] $$ (3.6)

Equation (3.6) applies to real actions. STOP, horizon exhaustion and dead ends add no reward. Table 5 gives the resulting net reward of each transition type. Goal and detection are mutually exclusive outcomes of a step. If a caller ever reports both, detection takes priority.

Table 5: Net reward per transition under the C5 Frozen reward

| Transition | Step part | Terminal part | Net reward | Episode ends? |
|---|---|---|---|---|
| Success, goal not reached | −1 | 0 | −1 | No |
| Success, goal reached | −1 | +100 | +99 | Yes |
| Failure (not detected) | −1 | 0 | −1 | No (action locked) |
| Detection | −1 | −50 | −51 | Yes |
| Horizon exhausted / dead end | – | 0 | 0 (no extra term) | Yes |
| Voluntary STOP | 0 | 0 | 0 | Yes |

The objective is the undiscounted expected return over the finite horizon (γ = 1):

$$ V^{\pi}(s_0)=\mathbb{E}_{\pi}\Big[\sum_{t=0}^{T-1}R(s_t,a_t,s_{t+1})\Big],\ \ \ \  T\le H $$ (3.7)

Here T is the random number of real actions until the episode terminates. γ = 1 is admissible because every episode terminates within H steps.

This is how each technique is scored by its exploitability and its detection risk. Every action a carries its own success probability p_s(a) and detection probability p_d(a), and its expected one-step reward is p_s(a)·(goal term) − p_d(a)·50 − 1. A riskier action is therefore penalized in proportion to its detection probability, and a policy prefers less detectable routes when they exist. No published source gives these probabilities per MITRE technique (Table 3.?m), so they are drawn per edge from the simulation setting of [4]. Section 4.9.3 reports, per technique, the values that result in the registered tasks.

### 3.6.2. Interpretation and separation from the learning rule

The reward creates a clear trade-off.
- A short path is preferred because every action costs 1.
- A path through low-detection edges is preferred because detection costs 51 in net terms.
- An attempt is worth starting only if its success probability is high enough that the expected goal reward outweighs the expected step and detection costs. Otherwise STOP (value 0) is optimal.

The **reward contract is separate from the Q-training contract.** The reward profile is byte-locked: the reward, the C5 configuration, the trainers and the evaluator share one integrity digest (Appendix A). C5, K1, K4 and T2 all use exactly this reward; they differ only in the learning-rate schedule and the number of training episodes. Every export records the two separately: the reward contract (C5 Frozen) and the Q-policy contract (T2 Staged for new Demo jobs).

Results of different policies are therefore comparable in the same reward units. Results of the reward-sensitivity runs (Section 4.11) are in different units and are compared only by sign.

## 3.7. Q-learning, C5 and T2

### 3.7.1. Update rule

Q-learning is an off-policy temporal-difference control method. Its learned action-value function approximates the optimal q* independently of the behavior policy that generates the data [10], [12]. RL-ADPath keeps one table entry Q(κ, a) for each decision key κ and each candidate action a; the table is sparse and holds only visited pairs. After each transition (s, a, r, s′), with κ = κ(s) and κ′ = κ(s′):

$$ Q(\kappa,a)\leftarrow Q(\kappa,a)+\alpha_n\Big[r+\gamma\mathrm{max}_{a'\in C(s')}Q(\kappa',a')-Q(\kappa,a)\Big] $$ (3.8)

C(s′) is the candidate set of s′: its goal-filtered legal real actions plus STOP. The bootstrap term is zero when s′ is terminal, so a terminal reward is counted once. γ = 1, and n = n(κ, a) is the update count of the pair after this update. Choosing STOP gives r = 0 and a terminal s′.

### 3.7.2. Goal-aware candidate filter

Both training and inference use a goal-filtered view of the environment. In a state with remaining steps h, the filter keeps a legal action only if the goal can still be reached within h − 1 further steps after that action succeeds. The check is a reachability search over the deterministic success transitions of the task. If no action passes, all legal actions are kept.

The filter changes only which actions are offered to the learner; the evaluator always uses the full environment.

The learner is therefore not entirely model-free. It is not given the success, failure or detection probabilities, and it learns its values from sampled episodes. However, its candidate set is pruned with structural knowledge of the task graph. This pruning removes actions that cannot contribute to the goal within the horizon and reduces the number of state–action pairs to explore. The baselines receive no such filter; DP solves the full model.

### 3.7.3. Exploration

The trainer uses *count-based* exploration. In each state:
- with probability ε_{k} (episode k) it chooses the least-updated candidate action (ties broken by a seeded random choice);
- otherwise it chooses argmax Q, with ties broken towards the least-updated action.

ε starts at 1.0 and decays geometrically per episode to a floor of 0.4:

$$ \varepsilon_{k+1}=\mathrm{max}\big(0.4,\ 0.9999389158169231\cdot\varepsilon_k\big),\ \ \ \  \varepsilon_1=1.0 $$ (3.9)

The floor is reached after about 15,000 episodes. The behavior policy therefore explores substantially throughout training, while greedy action selection exploits current estimates [10]. Q-values start at 0. Because the step reward is −1, untried actions look optimistic relative to tried actions with negative estimates.

### 3.7.4. Reverse episode replay

After each episode, the transitions of that episode are replayed once in reverse order with the same update rule. Replay propagates a terminal reward to earlier states within one episode. Every update, online or replayed, increments the update count n(κ, a) of the pair.

### 3.7.5. Learning-rate schedule and convergence conditions

The step size depends on the update count of the pair:

$$ \alpha_n(\kappa,a)=\frac{c}{\sqrt{n(\kappa,a)}} $$ (3.10)

c = 0.5 for C5 and c = 0.1 for K1. The classic convergence result for tabular Q-learning requires every pair to be updated infinitely often, with step sizes that satisfy the stochastic-approximation (Robbins–Monro) conditions Σ α_n = ∞ and Σ αₙ² < ∞ [10], [12]. The schedule c/√n satisfies the first condition but not the square-summability condition Σ αₙ² < ∞, because Σ c²/n diverges. The classical guarantee therefore does not apply. This does not show that the learner fails to converge; it only means that convergence is not covered by that theorem.

The project does not claim asymptotic convergence. The schedule is a frozen design choice from the earlier tuning rounds. The diagnosis of the technical-closure round (Appendix B.1) identified the step size as an important factor in the seed variance: under α = c/√n, late updates keep a comparatively large step, rarely visited deep states keep errors of several reward points, and these errors propagate to the root through bootstrapping. The diagnosis did not isolate the step size from other factors, such as exploration coverage. It motivated the K1, K4 and T2 development rounds (Section 3.7.7). Figure 3.?l shows the training loop.

![Figure 3.?l: One training episode of the tabular Q-learning trainer (C5 and T2 share this loop)](fig:fig3_trainloop)

Algorithm 1 summarizes the trainer.

Algorithm 1: Count-based tabular Q-learning with reverse replay (C5 family)

```
Input: goal-filtered environment E, number of episodes N, coefficient schedule c(k), seed
Output: Q-table Q
 1: Q(κ, a) ← 0 for every pair (default value); n(κ, a) ← 0; ε ← 1.0
 2: for k ← 1 to N do
 3:     s ← initial state of E; τ ← empty trace
 4:     while s is not terminal do
 5:         C ← goal-filtered legal real actions of s, plus STOP if STOP is allowed
 6:         with probability ε: a ← arg min { n(κ(s), b) : b ∈ C } ▷ ties: seeded random choice
 7:         otherwise: a ← arg max { Q(κ(s), b) : b ∈ C } ▷ ties: smallest n(κ(s), b)
 8:         if a = STOP then r ← 0 and s′ is terminal
 9:         else sample the outcome of a (success, failure or detection) and obtain (r, s′)
10:         UPDATE(s, a, r, s′, c(k)); append (s, a, r, s′) to τ
11:         s ← s′
12:     for each (s, a, r, s′) in τ, in reverse order, do UPDATE(s, a, r, s′, c(k)) ▷ one replay pass
13:     ε ← max(0.4, 0.9999389158169231 · ε)
14: return Q

procedure UPDATE(s, a, r, s′, c)
15:     n(κ(s), a) ← n(κ(s), a) + 1; α ← c / √n(κ(s), a)
16:     y ← r if s′ is terminal, else r + max { Q(κ(s′), b) : b ∈ C(s′) } ▷ γ = 1
17:     Q(κ(s), a) ← Q(κ(s), a) + α · (y − Q(κ(s), a))
```

### 3.7.6. Greedy inference policy

After training, the policy is the greedy policy of the Q-table, the usual way of extracting a policy from learned action values [10], [12]:
- the candidates are the goal-filtered legal actions plus STOP;
- an untried action has the default value 0;
- ties are broken by the smallest action identifier;
- if the decision key was never visited during training (an *unseen state*), the policy falls back to the smallest action identifier of the same candidate set.

The *unseen-state fallback rate* is the number of decision states reached in exact evaluation that use this fallback, divided by the number of decision states reached. Each reachable decision state is counted once, without weighting by the probability of reaching it. It is a diagnostic of coverage, not the probability that an episode uses a fallback (Section 3.11.1).

Table 6: Frozen C5 hyper-parameters

| Parameter | Value |
|---|---|
| Discount γ | 1.0 |
| Learning rate | 0.5/√n (n = online plus replay updates of the pair) |
| Exploration | count-based; ε 1.0 → 0.4, decay 0.9999389158169231 per episode |
| Reverse replay | yes, 1 pass |
| Episodes | 50,000 |
| Q initialization | 0 |
| Inference tie-break / unseen state | smallest action identifier / smallest identifier of the candidate set |
| Random numbers | seeded, named streams; research Q seeds 101–105, Demo Q seed 1 |

### 3.7.7. T2 Staged

The C5 schedule produced large seed-to-seed differences on some tasks. On 21 development tasks, the median seed standard deviation of the learned return was 0.319 for C5 and 0.076 for K1, which uses c = 0.1 (Appendix B.2). A smaller coefficient reduces the noise of late updates, but it also slows early learning, because estimates move only 0.1/√n towards the target.

T2 combines the two in sequence: it learns quickly with C5’s coefficient first, then refines with K1’s coefficient.

T2 Staged is a single training run of 200,000 episodes:

$$ \alpha_n(\kappa,a;k)=\frac{c(k)}{\sqrt{n(\kappa,a)}},\ \ \ \  c(k)=\left\{\begin{array}{ll}0.5, & 1\le k\le 50{,}000\\ 0.1, & 50{,}001\le k\le 200{,}000\end{array}\right. $$ (3.11)

Here k is the index of the completed episode. The phase is a pure function of k, and four quantities are **not reset** at the boundary:
- the Q-table;
- the update counts n;
- ε;
- the random-number streams.

Everything else is the frozen C5 configuration: the reward, exploration, replay, γ, the filter and inference.

A direct consequence is that the T2 Q-table at episode 50,000 is *bit-identical* to a C5 run with the same seed. This is used as a regression check: the Q SHA-256 at the checkpoint must equal the C5 Q SHA (Appendix B.3).

Figure 4 shows (a) the coefficient c(k) with the phase boundary at episode 50,000 and (b) the resulting step size c/√n. The development history (K1 and the K4 family) is shown in Appendix B.

![Figure 4: Step-size schedule of C5 and T2 Staged](fig:fig3_3_schedules)

The T2 schedule still has the form c/√n in each phase, so the square-summability condition is not satisfied either, and T2 carries no convergence guarantee. T2 also trains for 200,000 episodes, four times the C5 budget. Any comparison between C5 and T2 therefore evaluates schedule and budget together.

**Status.** T2 was selected through pre-registered development and validation steps, and it failed four locked gates: G5 in development, V1 and V7 in validation, and D4 in Demo readiness (Section 4.7.2).
- **Release.** It was released for Demo jobs by an explicit, recorded post-hoc decision.
- **Later evaluation.** It was then evaluated on the 615 registered identities under a plan fixed before those runs (Section 4.6). This evaluation does not turn the failed development gates into passes. Because the 41 tasks belong to the same graph as the development tasks, it is not an external holdout.
- **Claim boundary.** No claim is made that T2 always outperforms the baselines.

### 3.7.8. Trainer and Q-policy contract implementation

The C5 trainer implements Algorithm 1. One update counter per (decision key, action) pair drives both the step-size denominator and the count-based exploration. The T2 trainer re-uses the same loop with a schedule function; Algorithm 3 shows the only difference.

Algorithm 3: Phase switch inside the single T2 training loop

```
Input: goal-filtered environment E, seed, checkpoint set K
Output: Q-table Q and the digest of every checkpoint
 1: N ← 200,000; b ← 50,000 (phase boundary); c₁ ← 0.5; c₂ ← 0.1
 2: for k ← 1 to N do
 3:     c ← c₁ if k ≤ b, otherwise c₂ ▷ a pure function of k
 4:     run one episode of Algorithm 1 and its reverse replay with α = c / √n(κ, a)
 5:     ▷ Q, n, ε and the random-number streams carry over; nothing is reset
 6:     if k ∈ K then store a copy of Q and its SHA-256 digest
 7: return Q
```

Because phase 1 of T2 executes exactly the C5 code path with the same seed, the checkpoint at k = 50,000 must have the same Q digest as a C5 job; the release regression tests and the clean-room smoke test check this (Section 4.12.3).

A Q-policy contract fixes the trainer, the schedule, the number of episodes, the inference rule, a label and a validation status. The implementation contains the historical C5 contract (the configuration of the 615 study), the development-only K1 contract, experimental K4 and inference variants, and the production T2 Staged contract used by new Demo jobs. The production contract carries the fields of Table 16, which are copied into every result and export.

Table 16: Fields of the T2 production contract

| Field | Value |
|---|---|
| Effective α | c(k)/√n; c = 0.5 for episodes 1–50,000 and 0.1 for 50,001–200,000 |
| Episodes / phase boundary | 200,000 / 50,000 |
| Reward contract | C5 Frozen (unchanged) |
| Validation | development-frozen, no fresh confirmatory holdout |
| Release decision | engineering release decided post-hoc, after the development, validation and Demo results were known |
| Known limitation | in the Demo-readiness check (VerifiedChoke v2 file) the policy fell back on unseen states in 10.7% of its decisions (6/56; C5: 3/42 = 7.1%) |

The greedy policy is built as described in Section 3.7.6. Because action identifiers are hexadecimal strings and the STOP identifier begins with an underscore, STOP sorts before identifiers that start with a letter in the plain string order used by the tie-break and the fallback; the fallback at an unseen state may therefore select STOP. How often this happens has not been measured.

A diagnostics component records measurement-only quantities (per-checkpoint returns and Q digests, the unseen-state fallback count, exact state and state–action coverage, Q margins at decision points and the reasons why training episodes ended). An on/off test showed that recording them leaves the Q digest unchanged. During training the worker reports its stage, the current episode and the episode budget to the interface.

## 3.8. Baselines and Exact DP Reference

All methods act in the same environment: the same task, H = 8, manifest, reward and evaluator. They differ only in the information they use. Table 7 summarizes them.

Table 7: Methods compared in Demo jobs and the historical Topology Greedy

| Method | Information used | Decision rule | Behavior after a failure | Role |
|---|---|---|---|---|
| Q-learning (T2 in Demo, C5 in the 615 study) | sampled outcomes during training; Q-table at inference | greedy in Q over candidates plus STOP | re-decides in the new state | learned policy |
| Dijkstra (fixed plan) | topology only; unit cost per action | fewest-hop witness computed once from the initial state | stops at the first failure (execution rule of this baseline) | fixed unit-cost shortest-path baseline |
| Myopic Greedy v1 | outcome probabilities and rewards of the next step only | argmax of the expected immediate reward | re-decides; failed action no longer legal | one-step probabilistic baseline |
| DP (exact) | full model | finite-horizon Bellman optimality with STOP | optimal | exact optimum / upper bound |
| Topology Greedy (historical) | topology only | first action of a fewest-hop route recomputed in every state | re-plans without the failed actions; STOP when no route is left | “greedy” of the 615 study and of historical jobs only |

### 3.8.1. Fixed unit-cost shortest-path baseline (Dijkstra)

Dijkstra’s algorithm finds a path of minimum total length between two given nodes of a graph whose branch lengths are given [19]. Shortest-path attackers are the standard assumption of AD edge-blocking studies built on BloodHound [5].

With every action costing one unit, the shortest path is the fewest-hop witness. The baseline computes it once from the initial state, with a deterministic tie-break on the edge keys, and then follows the plan. As soon as any action fails, the plan is abandoned (STOP), because a fixed plan has no alternative branch.

This baseline therefore uses unit costs and does not use the edge probabilities. Stopping after the first failure is the execution rule chosen for this baseline. It is not a property of Dijkstra’s algorithm, which can use other edge weights, for example −ln p_s to maximize the product of success probabilities [3], and which could be re-run after a failure. Those variants are not part of the registered comparison. The re-planning role is taken by Topology Greedy (Section 3.8.4). Comparing the learned policy with both baselines separates two kinds of benefit:
- the benefit of switching branches after a failure, which Topology Greedy also has;
- the benefit of learning long-term values.

$$ \pi_{\mathrm{Dij}}=\mathrm{arg\,min}_{p\in\mathcal{P}(s_0)}|p|\ \ \ \text{(unit cost, fixed from } s_0) $$ (3.12)

### 3.8.2. Myopic Greedy v1

Myopic Greedy v1 is a one-step probabilistic baseline. In each state it chooses the legal real action with the highest expected immediate reward, using the outcome distribution and rewards of the environment:

$$ \pi_{\mathrm{My}}(s)=\mathrm{arg\,max}_{a\in A_{\mathrm{real}}(s)}\ \sum_{o\in\{\mathrm{succ},\mathrm{fail},\mathrm{det}\}}P(o\mid s,a)\,R(s,a,s'_o) $$ (3.13)

Here s′_o is the successor state of outcome o.

Ties go to the smallest edge key. If no legal action remains, the evaluator applies STOP.

The policy uses no future value, no Q-table, no DP value, no shortest-path distance and no reachability information. Automated static and runtime tests verify this constraint. Greedy selection that exploits only immediate reward is the classic myopic behavior [10].

Myopic Greedy is strong when the next action already leads to the goal or avoids detection. It is weak when a temporarily costly action is needed to reach a better branch later.

### 3.8.3. Exact dynamic programming (DP)

DP evaluates the finite-horizon Bellman optimality equation by memoized recursion over decision keys:

$$ V^{*}(s)=\mathrm{max}\left\{0,\ \mathrm{max}_{a\in A_{\mathrm{real}}(s)}\sum_{s'}P(s'\mid s,a)\left[R(s,a,s')+V^{*}(s')\right]\right\} $$ (3.14)

with V*(s) = 0 for every terminal state s. The first term, 0, is the value of STOP and is present when STOP is allowed; a state without a legal real action and without STOP has value 0.

STOP is evaluated first and replaced only by a strictly greater value. The recursion is bounded by 3,000,000 states. Because the MDP is finite and the horizon is fixed, DP returns the exact optimum *within the evaluated model and slice*.

DP is therefore not a competitor that Q-learning should “beat”. It is the upper bound that measures how much return is left on the table. The analysis raises an error if Q or Myopic Greedy ever exceeds DP by more than 10⁻⁹. Computing the optimal attacker value in the general AD setting with detection and failure probabilities is #P-hard [18]. Exact DP is feasible here only because the goal slice, the profile and H = 8 keep the task universe small, and the resource gate (Section 3.9.3) refuses tasks that are too large.

**What DP optimizes.** DP maximizes the expected return of Eq. (3.7). It does not maximize the probability of reaching the goal. The P(goal) reported for DP is therefore the *goal-reaching probability under the return-optimal policy*, not the maximum achievable goal probability. A policy that accepted more detection risk could reach the goal more often at a lower return. On the GPO profile, for example, the fixed Dijkstra plan has a higher P(goal) than DP (0.250 against 0.200; Table 38), because DP often stops.

### 3.8.4. Topology Greedy (re-planning baseline of the C5 study)

The 615-run study used a fourth method, Topology Greedy. In every state it recomputes the fewest-hop route to the goal from the privileges already held, without the actions that have already failed and within the remaining steps, and takes the first action of that route (ties go to the smallest edge key). When no route is left, it stops. It is therefore a re-planning shortest-path planner that does not use the edge probabilities. New Demo jobs no longer compute it; it is shown only when a historical job is opened. In Chapter 4 the 615 results report Topology Greedy, and the Demo results report Myopic Greedy. The two are never mixed in the same table.

### 3.8.5. Exact policy evaluation

Every policy, including the learned Q policy, is evaluated *exactly* rather than by Monte Carlo sampling. The evaluator enumerates all outcome branches of the policy up to the horizon and computes:
- the expected return;
- P(goal) and P(detected);
- the expected number of real actions;
- P(stop).

Comparisons are therefore free of evaluation sampling noise. The only randomness in a result comes from Q-learning training (seed) and from the manifest draw.

The evaluation algorithm is shown in Algorithm 4 (Section 3.8.6).

### 3.8.6. Implementation of the baselines and of the evaluator

Dijkstra [19] computes the fewest-hop plan once from the initial state, with a deterministic tie-break on the edge keys, and returns no further action once any action has failed; its plan equals the task witness. Myopic Greedy v1 computes the expected immediate reward of each legal action from the exact outcome distribution and has no access to Q-values, DP values, distances or reachability, which static and runtime tests check. The DP solver is memoized, evaluates STOP first and is bounded by 3,000,000 states. A Q or Myopic Greedy value that exceeds DP by more than 10⁻⁹ stops the job with an error. The result record of a Demo job lists exactly the four methods; a cached result with any other method is rejected. Topology Greedy is used only in the 615-study analysis and in historical results.

Algorithm 4 shows how the exact evaluator scores a policy. It enumerates every outcome branch, so the reported metrics carry no sampling error.

Algorithm 4: Exact evaluation of a deterministic policy π (and of the DP optimum)

```
Input: environment E with horizon H; a deterministic policy π, or none for the DP optimum
Output: V(s₀), P(goal), P(detected), E[actions], P(stop)
 1: function EVAL(s) ▷ memoized on the decision key κ(s)
 2:     if κ(s) is memoized then return memo[κ(s)]
 3:     if δ = 1 or h = 0 or goal(s) then return (0, 0, 0, 0, 0) ▷ terminal state
 4:     if π is given then C ← {π(s)} ▷ STOP if π gives no action and STOP is allowed
 5:     else C ← {STOP if allowed} ∪ Aᵣₑₐₗ(s) ▷ STOP is evaluated first
 6:     best ← none
 7:     for each a ∈ C do
 8:         if a = STOP then m ← (0, 0, 0, 0, 1)
 9:         else
10:             m ← (0, 0, 0, 0, 0)
11:             for each outcome o ∈ {success, failure, detection} with pₒ(a) > 0 do
12:                 (s′, r, terminal, g, d) ← outcome o of a in s ▷ g, d ∈ {0, 1}: goal reached, detected
13:                 m′ ← (0, 0, 0, 0, 0) if terminal, else EVAL(s′)
14:                 m ← m + pₒ(a) · (r + V(m′), g + G(m′), d + D(m′), 1 + A(m′), S(m′))
15:         if best = none or V(m) > V(best) then best ← m ▷ only a strictly greater value replaces
16:     if best = none then best ← (0, 0, 0, 0, 0) ▷ dead end
17:     memo[κ(s)] ← best; return best
18: return EVAL(s₀)
```

In line 14, V, G, D, A and S denote the five components of a result tuple: expected return, P(goal), P(detected), expected number of real actions and P(stop). The reward r of a transition already contains its terminal part (+100 or −50), and a terminal successor contributes zeros, so no terminal reward is counted twice; P(goal) and P(detected) are accumulated on the transition that reaches the goal or the detection. With a policy, C contains one action and the recursion is policy evaluation; without a policy, the maximum in line 15 is backward induction on the finite-horizon Bellman equation (3.14) [10]. A policy and the optimum are therefore computed by the same procedure on the same environment, which is why Q ≤ DP can be checked to 10⁻⁹. An illegal action, a state limit or a deadline ends the evaluation with an error, never with a value.

## 3.9. Task Selection and Resource Limits

### 3.9.1. Pair survey

An uploaded snapshot can contain many (entry, target) pairs. Before any training, the survey checks each candidate pair, up to 10,000 pairs, with a breadth-first search for the shortest witness within H = 8 (at most 50,000 states per pair). It assigns each pair a status (Section 3.9.4).

The survey reads only topology. It never reads Q-values, returns, DP values or outcomes.

The statuses and their implementation are described in Section 3.9.4. A pair is trainable only when its status is *reachable*; pairs beyond the survey limit are counted separately as not surveyed.

### 3.9.2. Automatic mode: dataset overview and suggested task

A single (entry, target) pair describes one attacker starting point, not the whole snapshot. An earlier version of Automatic mode analyzed only the one pair recommended by selector v2, and its result could be read as a verdict on the dataset. The recommended pair can, for example, have no single-edge choke while other entries of the same domain do, or the reverse. Automatic mode therefore runs four steps:
1. **Scope.** The entries are every enabled User or Computer accepted by the model, and the targets are the Domain Admins groups (RID 512) with a matching domain SID. No account is excluded by its name or role: collector, administrative and service accounts stay in scope. Only same-domain pairs are analyzed; cross-domain pairs are counted and reported as not analyzed. The user may narrow the scope by entry, target or entry type, and a narrowed scope is recorded as user-chosen.
2. **Survey and structural verification of every pair.** Each pair receives a status: *goal already satisfied*, *no path within H*, *inconclusive*, *verified* or *partial* (Section 3.9.4). For a reachable pair, its single-edge chokes and minimal 2-edge cut sets are found by the exact counterfactual procedure of Section 3.10, without training, DP, Q-values or probabilities.
3. **Scoped aggregation.** The per-pair verdicts are combined into a dataset overview whose statements are limited by its coverage.
4. **Representative plan and per-pair deep analysis.** A planner chooses representative pairs from the verified structural results, and the user runs their deep analyses with one action. Each deep analysis is one pair, trained through the same job interface, preflight and resource gate as Manual mode. No training starts without that action.

Pairs are processed in a fixed order published with the overview: round robin over the targets and, for each target, entries ordered by SHA-256 of (dataset digest, entry SID). The order does not depend on any result, so a budget cut does not favor any group of accounts. A run is limited to 500 computed pairs and 1,500 seconds, and each pair to 50,000 search states, 200 counterfactuals and 60 seconds. Each pair result is stored before the next pair starts. A cancelled or budget-limited run can therefore be resumed: stored conclusive results are reused, and only the remaining pairs are computed.

An overview is *completed* only when every in-scope pair is concluded; otherwise it is *partial* or *cancelled*, and it states how many pairs are not concluded. A pair without a single-edge choke after a complete search is reported separately from a pair that was not concluded. Chokes are grouped across pairs by the semantic identity of the modeled action: every field except the task-local identifier. A Kerberoast action from two different entries thus remains two identities. CONTROL_GPO and MODIFY_GPO on the same GPO are successive steps on one object in the simulator, so they are reported in one remediation group and not as two independent ACLs. Each grouped choke receives one scope label:
- *common blocker in scope*, only when coverage is complete and the action is a verified choke of every in-scope pair that needs escalation;
- *blocks every checked pair*, when it is a choke of every verified pair but coverage is incomplete;
- *per-pair choke* otherwise, with the number of pairs it blocks.

The 2-edge cut sets are minimal, not minimum, and are reported per pair; they are not combined into a dataset-wide cut.

From the verified results of the overview, a structural planner builds an *automatic deep-analysis plan* of at most a few representative pairs. A pair is eligible only if it has a path within H, is concluded, does not already satisfy the goal and passes the resource gate. The plan has three kinds of representative:
- **Primary choke representative.** When any concluded pair has a verified single-edge choke, the primary is such a pair. Candidates are ranked lexicographically by: the number of choke remediation groups not yet represented; the total number of pairs blocked by its chokes; the number of technique types, branch points, representative routes and bypass routes; d* > 1; a smaller resource estimate; and finally SHA-256 of (dataset digest, entry SID, target SID, profile, H).
- **Additional choke representatives.** A deterministic greedy set cover adds pairs until every verified remediation group is represented or a limit of three choke representatives is reached. Groups left unrepresented are counted and reported.
- **Bypass control representative.** At most one verified pair without a single-edge choke is added as a control case. It is ranked by whether it has a verified minimal 2-edge cut set, then by the number of distinct first actions, bypass routes, technique types and branch points, and the same hash. It becomes the primary only when no concluded pair has a verified single-edge choke, and the interface then says so.

The plan is a *complete scope plan* only when every in-scope pair is concluded; otherwise it is a *partial coverage plan* built from the concluded pairs, and it states that it is provisional. One action of the user runs the plan as a queue: each representative is trained separately, in plan order, through the same job interface, preflight, resource gate and cache as Manual mode. The queue uses an immutable snapshot of the plan; it can be cancelled and resumed, a failing representative does not stop the others, and a pair that already has a valid job is not trained again. The result of every representative states its pair, its role, the overview it came from and the coverage at planning time, together with the sentence: “This deep-analysis result applies to this entry → target pair. Dataset-wide structural claims come from the dataset overview.”

Selector v2 remains available only to order the pairs offered in Manual mode. It ranks the reachable pairs by a lexicographic key that favors *instructive* tasks: tasks with alternative routes and branch points, on which a sequential policy can differ from a fixed plan. The full ranking key (criteria A–I) is given in Table 21. Because it reads topology only, it can favour a pair without any verified choke, which is why Automatic mode no longer uses it.

Neither the overview, the planner nor the selector reads any Q-value, return, DP value, P(goal), detection probability, post-training result or account name. This prevents a circular selection in which tasks would be chosen because Q performs well on them.

In Manual mode, the user chooses the pair; the same preflight and gate apply, and the job is recorded as a Manual selection.

### 3.9.3. Resource gate

Exact DP and exact counterfactual verification grow with the size of the task universe. A Demo job must finish in minutes on a laptop, so the resource gate builds the task universe under an operational budget:
- at most 2,000 universe states;
- at most 200 actions;
- 20 seconds;
- 512 MiB.

A task that exceeds the budget is refused before any job is created (HTTP 409). The budget is an operational limit of the interactive Demo; it is not a scientific limit, and the model, H and research code are unchanged. Its calibration notes that the 41 registered ADSynth tasks have FULL_PROFILE universes of 5 to 1,340 states, whereas computer-entry pairs of a large upload exceed 100,000 states within seconds.

This is the practical form of the state-space explosion that limits tabular RL and exact DP on attack graphs (Section 5.8); in the general AD setting with failure and detection probabilities, even computing the optimal attacker value is #P-hard [18].

### 3.9.4. Implementation of the survey, dataset overview, selector and gate

The survey service implements Section 3.9.1. Each pair receives one status: *reachable* (a witness of length 1 ≤ d* ≤ 8 exists), *no path within horizon*, *goal already satisfied* (witness of length 0), or *inconclusive* (the slice could not be built or the search exceeded 50,000 states); pairs beyond the 10,000-pair limit are counted as not surveyed. Only reachable pairs are trainable. For every surveyed task the service also reports the representative routes, branch points, bypass and shared actions, the technique types and a resource estimate.

The dataset overview of Section 3.9.2 uses its own per-pair statuses: *goal already satisfied*, *no path within H*, *inconclusive*, *verified* (the search for single-edge chokes and minimal 2-edge cut sets was completed) and *partial* (a pair budget or the deadline stopped that search). Its structural verification reuses the primitives of the choke-point verifier (Section 3.10) without modifying them: the same task build, the same full-model replay and the same proof of unreachability. It does not use the occupancy-based candidate ordering, and it computes no return, P(goal) or DP value. The candidates are restricted by two exact observations:
- every single-edge choke lies on the shortest witness W, because removing an edge outside W leaves W intact;
- in every minimal 2-edge cut {a, b}, one edge a lies on W, and the other edge b lies on the bypass witness found after a is removed. This bypass avoids a, so it must contain b.

The search therefore removes each witness edge alone and then, for each witness edge that is not a choke, each edge of its bypass witness together with it. When every check concludes, the result is exhaustive for single edges and for 2-edge cuts; cut sets of three or more edges are not searched, and this is stated in the coverage of every pair. On every reachable pair of Demo1 and Demo2 (5 and 6 pairs), these results were compared with the choke-point verifier of Section 3.10 run on the same task. Both found the same chokes and the same minimal 2-edge cut sets, identified by their edge keys, on 11 of 11 pairs.

The overview runs in an isolated worker process under the same kind of supervision as an analysis job (2 GiB memory, 3,600 seconds), and at most one overview runs at a time. A request with the same identity attaches to the running worker instead of starting another. The identity contains the dataset digest, the user-chosen scope, H, the profile, the model digest, the digest of the overview and verifier sources, and the pair and run budgets. Per-pair results are stored atomically under a key of the dataset, pair, profile, H, model digest and implementation digest. A stored partial or inconclusive result is reused only when its budget is at least the budget of the new run.

Applied to the two lab collections under the default budgets, the overview completed with full coverage:
- **Demo1:** 34 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 5 were verified; all 5 have a single-edge choke. The HasSession edge RLAD-WIN02 → RLD1.DA is a choke of all 5 pairs and is therefore labeled a common blocker in scope. The AdminTo edge GG_RLD1_W02_ADM → RLAD-WIN02 is a choke of 3 of the 5 pairs. The run took 0.7 s.
- **Demo2:** 35 in-scope pairs (3 disabled accounts excluded). Of these, 4 had the goal already satisfied, 25 had no path within H = 8 and 6 were verified. The HasSession edge RLAD-WIN02 → RLD2.DA blocks all 6 pairs. The AdminTo edge GG_RLD2_W02_ADM → RLAD-WIN02 blocks 4 pairs, and the GenericAll edge RLD2.OPS → RLD2.SVC blocks 1 pair. The run took 4.2 s.

For the pairs RLD1.ENTRY and RLD2.ENTRY, the overview reports the same 2 chokes and the same 2 and 1 minimal cut sets as the analysis jobs of Section 4.12. Structural results come only from this overview; expected return, P(goal) and the comparison of the four methods exist only for a pair that the user trains.

On both collections the planner produced a complete scope plan with one primary choke representative and no bypass control, because every verified pair has a single-edge choke. On Demo1, the primary is RLD1.ENTRY → Domain Admins, whose 2 chokes represent both remediation groups. On Demo2, the primary is RLD2.OPS → Domain Admins, whose 3 chokes represent all 3 groups. The Demo2 job of Section 4.12 analyzed RLD2.ENTRY, which was chosen by selector v2 before the planner existed.

The planner is a pure function of the stored overview: the same overview gives the same plan. A changed overview gives a new fingerprint and therefore a new plan. A queue that is already running keeps its snapshot and reports that the overview has changed. The planner, the queue and the provenance records are new modules: the locked analysis interface, the verifiers, the resource gate and the Demo cache identity are unchanged.

Selector v2 ranks the reachable pairs by the lexicographic key of Table 21; in the current version it only orders the pairs offered in Manual mode. Neither the survey, the overview, the planner, the selector nor the resource gate reads any Q-value, return, DP value, P(goal) or post-training result. Figure 7 shows the selector-v2 suggestion for Demo1 as displayed during the release tests, before the dataset overview and the planner were added.

Table 21: Lexicographic ranking key of selector v2; earlier criteria dominate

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

![Figure 7: Selector-v2 task suggestion for Demo1 in the web interface (release tests, before the dataset overview and the planner were added)](fig:scr_task_selection)

The resource gate builds the task universe under the budget of Section 3.9.3 (2,000 states, 200 actions, 20 seconds, 512 MiB). Its decision is cached per dataset, pair, task identity, horizon, profile, model digest and selector, gate and budget version; an unknown outcome, such as a probe timeout, is never cached.

## 3.10. Choke-Point Verification and Remediation Methodology

### 3.10.1. Terminology and scope

Five notions are easily confused, and the system separates them explicitly. The first three classify single action edges; the last two are reported separately:

1. **Policy hotspot.** An edge that a given policy attempts with positive probability. The *occupancy* ρ_{π}(e) of an edge e is the exact probability that policy π attempts it in an episode. Occupancy describes a policy’s behavior, similar in spirit to an on-policy distribution [10]. It says nothing about whether the edge is *necessary*.
2. **High-impact remediation edge.** An edge whose removal changes the attacker’s value: ΔP(goal) > 10⁻⁹, ΔV > 10⁻⁹, or an increase in d*. The goal nevertheless remains reachable through a bypass.
3. **Verified structural action choke.** An edge whose removal *alone* makes Goal A unreachable within H = 8, proven on the full model.
4. **Verified minimal cut set.** A set of two or more action edges that together make Goal A unreachable, while no single member does. "Minimal" means that no proper subset is effective; it does not mean that the set is the smallest cut of the task (a *minimum* cut), which is not searched for.
5. **Supporting bottleneck relation.** A supporting relation, such as MemberOf, that lies on every witness to the goal. It is reported separately and is never an action choke, because MemberOf is not an action of the model.

Chokes are defined on action edges, not on nodes, because a remediation removes a privilege, such as an ACL entry, a group-membership right, a local-administrator assignment or a session, rather than a principal or a computer. The same counterfactual test is also applied to nodes. A node is a *verified node choke* when blocking every modeled action that targets it makes Goal A unreachable within H = 8, proven on the full model. Section 4.9.3 reports these results together with the recurrence of edges on the paths of the optimal attacker.

The interface and exports carry the warning: “Policy hotspots are frequently used policy edges. They are not security choke points unless exact counterfactual verification confirms them.”

**Scope of every result.** A choke-point result holds for one task: one entry account, Goal A, the action model of Table 2 (model version in Appendix A), one task profile and H = 8. A verified choke is necessary for *this* modeled attacker in *this* task; it is not a statement about other entry accounts or about techniques that the model does not contain.

### 3.10.2. Candidate universe

The candidate universe of a task is its action registry: every modeled action that is legal in some state reachable within H = 8. Any other action can never be used within the horizon. The enumerator excludes the following, each with a recorded reason:
- STOP (not an edge);
- supporting relations such as MemberOf (not an action);
- display-only edges;
- invalid endpoints, such as the synthetic holder that represents rights granted by the attacker;
- disabled or cross-domain objects;
- profile-forbidden actions;
- duplicate identities.

### 3.10.3. Single-edge counterfactual

For each eligible edge e, a fresh copy of the *original* environment is built with e removed. The removal is never applied to an already-modified environment. Three quantities are then computed on the copy:
- the bounded shortest distance after removal, written d^{*}_{−e};
- the exact DP value after removal, V^{*}_{−e};
- the goal-reaching probability of the return-optimal policy after removal, P^{*}_{goal,−e} (Section 3.8.3).

The differences from the baseline are:

$$ \Delta V(e)=V^{*}(s_0)-V^{*}_{-e}(s_0),\ \ \ \  \Delta P_{\mathrm{goal}}(e)=P^{*}_{\mathrm{goal}}-P^{*}_{\mathrm{goal},-e} $$ (3.15)

The classification (class names in Table 25) is:

$$ \mathrm{class}(e)=\left\{\begin{array}{ll}\text{verified choke} & d^{*}_{-e}>H\\ \text{high impact} & \text{reachable},\ (\Delta P_{\mathrm{goal}}>\epsilon \lor \Delta V>\epsilon \lor d^{*}_{-e}>d^{*})\\ \text{hotspot only} & \text{no effect},\ \mathrm{max}_{\pi}\,\rho_{\pi}(e)>0\\ \text{no effect} & \text{otherwise}\end{array}\right. $$ (3.16)

with ε = 10⁻⁹. Here d^{*}_{−e} > H means that Goal A is unreachable within H after the removal, which must be proven on the full model (Section 3.10.4). Any check that cannot be completed is classified INCONCLUSIVE and is **never** reported as a choke. Reasons include a state limit, a timeout, a disagreement between slice and full model, a non-finite metric, and an “unreachable” result whose P(goal) is still positive.

### 3.10.4. Full-model proof

Metrics are computed in the registered task environment, which applies a conservative goal slice. A slice could in principle hide a bypass. Every verdict is therefore re-checked on the **unsliced full model**:

- **Reachable** verdicts are proven by replaying the bypass witness on the full model with the same blocked set.
- **Unreachable** verdicts are proven by a least-fixed-point computation:
  1. fix the blocked set;
  2. start from the initial privileges;
  3. repeatedly apply every action whose preconditions hold and add its effects, until nothing changes.

Because every effect only adds privileges and every negative guard has the form “effect not yet achieved”, the closure over-approximates everything any episode of *any* length could achieve. If the fixed point does not satisfy Goal A, the goal is unreachable for every horizon. If the fixed point does satisfy Goal A, an exact bounded BFS within H = 8 on the full model decides, limited to 20,000 states.

This proof is a monotone reachability closure over a finite set of facts. It is not a Bellman-contraction argument; no value function is involved.

$$ X_0=\mathrm{init},\ \ \ \  X_{j+1}=X_j\ \cup\bigcup_{a\notin B,\ \mathrm{pre}_a(X_j)}\mathrm{eff}_a,\ \ \ \  X^{\star}=\bigcup_j X_j $$ (3.17)

Here B is the blocked edge set, pre_{a} the precondition and eff_{a} the effect of action a.

Monotonicity is checked in three ways:
- every successor is checked for monotonicity at run time;
- a property test enumerates all states for every single block on five topologies;
- on ADSynth, each proof is cross-checked against up to 5,000 sampled full-model states.

Algorithm 5 (Section 3.10.6) gives the procedure for one candidate edge, and Figure 5 summarizes the decision.

![Figure 5: Classification of a candidate edge (policy hotspot, high-impact edge, verified choke, inconclusive)](fig:fig3_4_classification)

**Scope of the two proofs.** The two proofs are not equally strong.
- **Fixed point.** A fixed point without the goal proves that the goal is unreachable *for every horizon* in the model.
- **Bounded search.** A bounded BFS proves unreachability *within H = 8* only.

In the 41 registered tasks, all 67 verified chokes and all 18 verified minimal cut sets were proven by the fixed point; none relied on the bounded search (Section 4.9.1).

### 3.10.5. Remediation sets and minimal cut sets

For each method, the three edges with the highest occupancy form its *remediation set* (top-3, padded if fewer edges are used). The set is removed as a whole, and the system reports:
- the exact effect: ΔV, ΔP(goal), ΔP(detected);
- whether the goal is still reachable within H;
- a replayed bypass witness if one exists;
- the minimal effective subset.

A set is **effective** when Goal A becomes unreachable after removing it, and **minimal** when no proper subset is effective.

A **verified minimal cut set** is a set of two or more edges that together make the goal unreachable while no single member does. Minimal cut sets come from two sources:
- the minimal subsets of effective remediation sets;
- an exhaustive search over all *pairs* of non-choke candidates, run when there are at most 60 such candidates.

Sets of more than two edges are not searched exhaustively, and the verification output records this limitation explicitly.

A single-edge choke is a cut of size one; a task without one needs a cut set. RL-ADPath verifies proposed edges and does not optimize a blocking budget, unlike the AD edge-blocking studies [3], [5].

**Counting.** Chokes and cut sets are counted per task. The same edge can be a choke of several tasks, for example an edge shared by many entry accounts. Section 4.9.1 therefore reports both the per-task counts and the number of distinct edges.

### 3.10.6. Verifier implementation

The Choke-Point Verifier implements Section 3.10. Unlike edge-blocking optimizers for AD graphs [3], [5], it does not search for a blocking budget; it verifies each candidate edge by exact counterfactual removal. It consists of a candidate enumerator that records a reason for every excluded edge, the counterfactual itself (removal from the original environment, bounded distance and exact DP), the full-model check (least fixed point with at most 10,000 rounds and, if needed, a bounded breadth-first search within H = 8 limited to 20,000 states), the classifier, the occupancy and top-k computation that reproduces the remediation sets, and a separate analysis of the MemberOf supporting relations. Algorithm 5 gives the procedure for one edge.

Algorithm 5: Verification of one candidate edge

```
Input: original task environment E, baseline (V*, P*(goal), d*), candidate edge e, H = 8, ε = 10⁻⁹
Output: the class of e
 1: E′ ← fresh copy of E with e removed ▷ never an already modified copy
 2: d′ ← bounded shortest distance to Goal A in E′ within H
 3: if d′ exists then ▷ reachable in the sliced task
 4:     w′ ← shortest witness in E′; replay w′ on the unsliced full model with e blocked
 5:     if the replay fails then return INCONCLUSIVE ▷ slice and full model disagree
 6:     (V′, P′(goal)) ← exact DP on E′
 7:     if P*(goal) − P′(goal) > ε or V* − V′ > ε or d′ > d* then return HIGH-IMPACT EDGE
 8:     if the occupancy of e is positive for some method then return POLICY HOTSPOT ONLY
 9:     return NO MEASURED EFFECT
10: else ▷ unreachable in the sliced task
11:     X* ← least fixed point of all action effects on the full model with e blocked
12:     if Goal A ∉ X* then the proof is the fixed point ▷ unreachable for every horizon
13:     else run a bounded BFS within H on the full model (≤ 20,000 states)
14:         if it finds a path or exceeds the state limit then return INCONCLUSIVE
15:     (V′, P′(goal)) ← exact DP on E′
16:     if P′(goal) > ε then return INCONCLUSIVE
17:     return VERIFIED CHOKE
```

A timeout, a state limit of the exact solver or a non-finite metric also yields INCONCLUSIVE. Counterfactual results are cached under a key that includes the dataset digest, the task identity, the model digest, H, the contract, the configuration digest and the **sorted blocked set**, so different blocked sets, horizons or contracts never collide. Table 25 lists the classes the verifier can assign.

Table 25: Edge classes produced by the verification

| Class | Meaning | Reported as a choke? |
|---|---|---|
| Verified structural action choke | single removal → unreachable within H = 8, full-model proven | yes |
| High-impact remediation edge | reachable after removal, but V, P(goal) or d* changes | no |
| Policy hotspot only | used by a policy, no measured effect | no |
| No measured effect | neither used nor effective | no |
| Inconclusive | proof not completed | never |
| Supporting relation (MemberOf) | reported separately as a supporting bottleneck relation | never an action choke |

For every candidate, the verification output contains its class, ΔV, ΔP(goal), reachability and d* after removal, the proof method and the occupancy per method. It also lists the verified chokes, the high-impact edges, the remediation set of each method (effective, minimal, minimal subset, bypass witness), the verified minimal cut sets, the supporting bottleneck relations and the coverage counts. Inconclusive edges and sets are listed, but never as chokes.

### 3.10.7. Worked example on Demo1

Demo1 (Section 3.3.1) shows the whole chain from AD data to a verified choke on one small task. Every fact and value below is taken from the Demo1 analysis records.

**1. AD data.** The SharpHound collection contains five modeled action relations and four MemberOf relations on the route to Domain Admins:
- RLD1.ENTRY has GenericAll on RLD1.SVC;
- GG_RLD1_W01_ADM has AdminTo on RLAD-WIN01, and RLAD-WIN01 has a session of RLD1.OPS (HasSession);
- GG_RLD1_W02_ADM has AdminTo on RLAD-WIN02, and RLAD-WIN02 has a session of RLD1.DA;
- RLD1.ENTRY is a member of GG_RLD1_W01_ADM; RLD1.SVC and RLD1.OPS are members of GG_RLD1_W02_ADM; RLD1.DA is a member of Domain Admins.

**2. Effective rights and legal actions.** The attacker starts by controlling RLD1.ENTRY. Through its membership of GG_RLD1_W01_ADM it holds that group’s AdminTo right, so in the initial state two real actions are legal, plus STOP:
- the GenericAll action RLD1.ENTRY → RLD1.SVC;
- the AdminTo action GG_RLD1_W01_ADM → RLAD-WIN01.

MemberOf is never an action: it only decides who holds a right (Section 3.4.1).

**3. Transition.** Executing RLD1.ENTRY → RLD1.SVC has three outcomes, with the probabilities of manifest 20261104:
- **Success.** The attacker controls RLD1.SVC and, through its membership of GG_RLD1_W02_ADM, gains the AdminTo right on RLAD-WIN02.
- **Failure.** The step is used and the action is locked for the episode.
- **Detection.** The episode ends with reward −51.

The shortest route has three actions (d* = 3): GenericAll, then AdminTo on RLAD-WIN02, then the HasSession step to RLD1.DA. RLD1.DA is a member of Domain Admins, so this reaches Goal A.

**4. Q update.** In every visited state the trainer updates the value of the executed action with Eq. (3.8). At the end of T2 training, the learned values in the initial state are:
- 55.96 for RLD1.ENTRY → RLD1.SVC;
- 40.73 for GG_RLD1_W01_ADM → RLAD-WIN01;
- 0 for STOP.

The greedy policy therefore starts with the GenericAll action (Table 50).

**5. Policy behavior.** After a failure of the first action, the policy reaches a state with probability 0.197 in which the fixed plan would stop. The learned policy instead takes the bypass through RLAD-WIN01 and RLD1.OPS (Q 30.78 against 0 for STOP). This bypass rejoins the primary route at RLAD-WIN02.

**6. Learned value versus exact return.** The exact evaluator gives the T2 policy an expected return of 56.4938, equal to DP. The learned root value, 55.96, is different: a Q-value is an estimate learned from sampled episodes, whereas the exact return is computed by enumerating every outcome branch of the resulting policy. The two are not expected to be equal.

**7. Edge removal and bypass check.**
- **Removing GG_RLD1_W02_ADM → RLAD-WIN02.** Goal A becomes unreachable: the full-model fixed point does not contain the goal. The edge is a verified choke, with ΔP(goal) = 0.7160 and ΔV = 56.4938.
- **Removing RLD1.ENTRY → RLD1.SVC.** This is the edge used by every method in every episode, yet a bypass through RLAD-WIN01 and RLD1.OPS is found and replayed on the full model (d* rises from 3 to 4, ΔP(goal) = 0.2127). It is a high-impact edge, not a choke.
- **The MemberOf relation RLD1.DA → Domain Admins.** It lies on every witness and is reported as a supporting bottleneck relation, not as an action choke.

Section 4.12.1 reports the full Demo1 results.

## 3.11. Experimental Protocol, Metrics and Statistics

### 3.11.1. Metrics

All metrics are exact expectations under the evaluated model (Section 3.8.5). Table 8 lists them.

Table 8: Evaluation metrics

| Metric | Definition | Direction |
|---|---|---|
| Expected return Vπ(s₀) | Eq. (3.7) | higher is better for the attacker |
| P(goal) | probability that the episode ends with Goal A under the evaluated policy; for DP, under the return-optimal policy | attacker success |
| P(detected) | probability that the episode ends with detection | attacker risk |
| E[actions] | expected number of real actions | cost |
| P(stop) | probability that the policy ends by STOP | caution |
| C5 − Dijkstra, T2 − Dijkstra, T2 − C5, DP − Q | per-task differences of expected return | DP − Q ≥ 0 always |
| Seed standard deviation | population SD of the exact return over the 5 Q seeds of one task and manifest | stability |
| Unseen-state fallback rate | decision states reached in exact evaluation without a Q row, divided by the decision states reached; unweighted | coverage |
| ΔV, ΔP(goal), ΔP(detected) of a remediation set | exact change after removal | defensive effect |
| Set effective / minimal; bypass | reachability after removal | defensive completeness |

The metrics are those of Table 8. All values are exact expectations under the evaluated model. The two units of analysis are:
- the **run**, one Q seed under one manifest;
- the **task**, the mean over its runs.

Statistical tests use the task (Section 3.11.2). Each difference has a fixed meaning:
- **Q − Dijkstra** (or Q − Myopic) is positive when the learned policy obtains a higher expected return than the fixed plan (or the one-step policy).
- **Q − best baseline** compares the policy with the better of Dijkstra and Topology Greedy per run; Topology Greedy re-plans after a failure (Section 3.8.4).
- **DP − Q** is the return left unexploited by the policy and is non-negative by construction.

"Q" stands for C5 or T2; the tables name the configuration.

### 3.11.2. Unit of analysis and tests

In the 615-run study each task is run under 3 manifests × 5 Q seeds. These 15 runs are not independent observations of the task population, so the **unit of analysis is the task**. The corrected analysis proceeds as follows:

- **Aggregation:** the runs are averaged per task.
- **Primary test, per profile:** an exact two-sided sign-flip permutation test of the mean task-level difference Q − best baseline, by full enumeration. The best baseline is the larger of Dijkstra and Topology Greedy per run.
- **Secondary test:** the Wilcoxon signed-rank test [20].
- **Multiple comparisons:** Holm’s sequentially rejective procedure [21] over the four profiles with at least two tasks.
- **T2 on the same identities:** the same tests applied to T2 − Dijkstra, T2 − best baseline and T2 − C5, as fixed in the T2 analysis plan (Section 3.11.3).
- **Pairing:** C5 and T2 are run on the same 615 identities, and their comparison is paired at the task level. The 1,230 runs are not 1,230 independent samples.
- **Proposal benchmark (added after the V4 plan):** the same test applied to Q − Dijkstra, because the registered capstone proposal names Dijkstra as the benchmark. It is reported next to the primary test, not instead of it (Section 4.8.1).
- **Confidence intervals:** t-intervals on the task differences. For the development and OOS analyses, a percentile bootstrap [22] with 10,000 resamples and a fixed seed is used.

A test with 10 tasks has a minimum attainable two-sided p-value of 2/2¹⁰ ≈ 0.00195. When many task differences are zero, the minimum attainable p-value is larger; KERBEROS has only 4 non-zero tasks and therefore a minimum p of 0.125.

The development and validation analyses of K1, K4 and T2 report one-sided Wilcoxon p-values and bootstrap intervals as **descriptive** statistics, because the tasks were used for selection. These are not confirmatory tests.

### 3.11.3. Study protocols

| Study | Identities | Configuration | Plan | Role |
|---|---|---|---|---|
| Original C5 study | 41 tasks × 3 manifests × 5 Q seeds = 615 | C5, 50,000 episodes | V4 plan, locked before the runs | scientific |
| Paired T2 evaluation | the same 615 identities | T2, 200,000 episodes | T2 analysis plan, written on 2026-11-14 before the first T2 run on these tasks | scientific, supplementary |
| Development rounds | 21 development tasks × 5 seeds | K0–K3, K4, T2 | one locked plan per round | selection (non-confirmatory) |
| Out-of-sample check | 49 tasks × 3 seeds | T2, C5-50k, K1-50k | locked plan | descriptive |
| Sensitivity checks | 15 identities × 5 regimes | C5 only | locked plans | sign stability |

The T2 analysis plan fixed four things before the runs:
- the comparisons: T2 − Dijkstra, T2 − best baseline and T2 − C5;
- the tests and the Holm families;
- a reproduction gate: the T2 Q-table at episode 50,000 must equal the C5 Q digest of the same identity, and DP, Dijkstra and Topology Greedy must reproduce the registered values;
- the rule that every result is reported as computed.

Two limits of this design are stated wherever T2 is compared with C5.
- **Same graph.** The T2 evaluation uses the same graph as T2’s development tasks, so it is not an external holdout.
- **Different budgets.** T2 trains four times longer than C5, so its comparison with C5 measures configuration and training budget together. The sensitivity checks were run with C5 only, and their conclusions are not transferred to T2.

## 3.12. Implementation and Reproducibility

### 3.12.1. Reproducibility controls

Reproducibility rests on four controls.

1. **Determinism.** Every random choice comes from seeded, named random-number streams. Manifests are drawn with a hash-based uniform generator. Ties are broken by stable identifiers. The same inputs therefore produce byte-identical Q-tables, which are identified by the SHA-256 of their canonical serialization (the “Q SHA”).
2. **Locks and pre-registration.** The 615 study is pinned by a source lock, a full plan, a results manifest and a registry whose SHA is anchored in code, all re-checked by an automated release verification. Each development round (K1, K4, T2, OOS, Demo readiness) locked its plan, task list, gates and source SHAs before the first run, and the runners refuse to start if a locked digest changes.
3. **Integrity digests.** 3,113 locked files, including the reward, C5 configuration, trainers, evaluator and model, are hashed before and after every work round, together with the model digest and the dataset and Demo ZIP digests (Appendix A).
4. **Clean-room replication.** A release commit is cloned without access to the workspace, its dependencies are installed from the lock files, and the tests and an end-to-end smoke job are run in the clone.

The measured state of these controls is reported in Section 4.12.3.

**What a hash proves.** A SHA-256 digest identifies the exact content of a plan, dataset, configuration or Q-table, so any later change is detectable. It does not by itself prove *when* the content was written, nor that the analysis was independent of earlier results. Statements that a plan was fixed before its runs rest on the project records (run logs and file times). They are reported as such.

### 3.12.2. Job lifecycle and caching

Submitting a job follows Figure 8. A task whose survey status is not *reachable*, or that exceeds the resource budget, is refused (HTTP 409) before any job, worker or history entry exists. Otherwise the backend computes the cache identity and looks for a valid cached result under a lock; a hit is returned immediately without starting a worker, and a request that arrives while another worker is running is refused (HTTP 429). On a miss, the backend writes the job request, which records every contract value the worker must reproduce, and starts the worker.

![Figure 8: Lifecycle of a Demo analysis job (preflight, resource gate, cache, worker stages, completion)](fig:fig4_2_lifecycle)

The cache identity is the digest of the dataset and task, the C5 configuration digest and the digest of the analysis sources, the run parameters (horizon, Q seed, manifest seed, profile) and the contract identities (demo contract, method set, Q-policy contract with its training schedule, choke-verification contract and reward contract). The selection mode is **not** part of the identity: the same task submitted in Automatic or Manual mode returns the same result, and the mode is recorded for provenance only. A different Q-policy contract produces a different key, so a C5 result can never be returned for a T2 request. Before a cached result is returned, it is re-validated against the cache key, the demo contract and horizon, the method set, the Q-policy contract and the verification contract; any mismatch is refused as a corrupt cache.

The worker re-reads the dataset, re-verifies both digests and checks that the configuration and source digests still equal those of the request; otherwise it fails with “source digest changed”. It then runs the steps of Table 24 and writes the result record followed by its digest; a result counts as complete only when the digest exists and matches. The backend supervises the worker process tree with a 3 GiB memory guard and a 1,800-second timeout.

Table 24: Order of operations inside the Demo analysis

| Step | Operation | Output |
|---|---|---|
| 1 | Task build (H = 8, FULL_PROFILE, manifest seed 20261104) | task, d*, universe, manifest |
| 2 | Environment; exact DP | V*, P*(goal), P*(detected) |
| 3 | Dijkstra plan; Myopic Greedy; Q training (production contract, Q seed 1) with checkpoints | three policies, Q digest |
| 4 | Exact evaluation of the four methods; Q ≤ DP and Myopic ≤ DP checks | metrics per method |
| 5 | Remediation per method: occupancy → top-3 → removal → exact DP | remediation per method |
| 6 | Q diagnostics | measurement only |
| 7 | Choke verification (budget 900 s, 300 s per check); recomputed top-k sets must equal the remediation sets and the baseline must equal DP | verification result |
| 8 | Claim flags: Demo mode, not part of the registered 615 study, Demo slice with H = 8, no value-equivalence claim | result record |

The result record groups the identity of the dataset, task, model, profile, horizon and manifest with their digests; the contracts; the training details including the release decision and known limitation; the task (d*, witness, actions, slice certificate, full-model witness replay, topology warnings); the results of the four methods, remediation and choke verification; and the claim flags. The exports serialize the same record as JSON, CSV or Markdown, so no export can present a Demo result as part of the registered study. Historical jobs (C5 legacy, K1 and Topology Greedy results) remain readable with explicit labels; because their cache identities differ, new jobs never reuse them.

### 3.12.3. User interface and graph visualization

The backend exposes research services (the locked 615 results and supplementary evidence) and analysis services (dataset management, survey, job submission, status, history, task graph and export). Errors are returned as structured codes, never as tracebacks or file paths.

The frontend has a Data & Analysis view (upload, validation, survey, Automatic dataset overview or Manual selection, and submission) and a Result view. In Automatic mode, the overview panel shows the scope, the coverage and the state of the run, with controls to cancel or resume it. It also shows the grouped chokes with their scope labels and the pairs they block, the verified pairs without a single-edge choke, and a table of every in-scope pair. Opening a pair shows its witness, chokes, bypass witnesses and minimal cut sets, with a button that trains T2 for that pair only. The Result view names the analyzed file and the task, and shows the progress of the worker and then the result tabs: overview, task graph, learning process, choke points, four-method comparison, risk matrix, remediation and evidence. The interface avoids verdict words such as “wins”; browser tests check this, together with the absence of script errors and overflow at widths of 1,440 and 390 pixels.

The task graph follows the node–edge presentation popularized by BloodHound [2]. The graph service rebuilds the task from the verified snapshot and checks it against the stored result (dataset digest, model, H, profile, manifest digest, witness, d* and action set). If anything differs, it draws nothing and reports that the graph provenance is unavailable; a partial or approximate graph is never drawn. Action edges are colored by their role, in the order verified choke, high-impact edge, policy hotspot, bypass and other action; MemberOf edges are added, dashed, only when they lie on a route to the target and are labeled as supporting relations. For Demo1 the interface draws the structure of Figure 2 and marks its two verified chokes in red: the AdminTo edge GG_RLD1_W02_ADM → RLAD-WIN02 and the HasSession edge RLAD-WIN02 → RLD1.DA (Section 4.12.1).

### 3.12.4. Integrity checks and testing

The controls of Section 3.12 are implemented as an automated release verification (registry digest anchored in the code, configuration, dataset, plan, manifests, path safety, finiteness, duplicates, Q ≤ DP and mean consistency), SHA-256 digests of 3,113 locked files checked before and after every work round, locked plans for every pre-registered round, byte-exact configuration files and a clean-room replication. The test suite contains 414 backend test functions in 41 modules specific to the V4 system, grouped by model and environment, data intake, Demo contract, Q-policy contracts, selection and resource gate, worker and jobs, choke verification and graph, and research integrity. The Automatic dataset overview (Section 3.9.2) adds 31 backend test functions in one module and 3 interface tests. They cover graphs with renamed objects and changed SIDs, scope rules, budgets, cancellation and resumption, and the scope labels. Most fail-closed behaviors described in this chapter have a dedicated test that was written to fail before the corresponding change. The measured state of these controls is reported in Section 4.12.3, and the identifiers are listed in Appendix A.

## 3.13. Method Limitations

The method has the following limitations. Section 5.8 discusses their effect on the conclusions.

1. **Abstraction of techniques.** Each technique is one stochastic action with three exclusive outcomes. Failed actions are not retried, MemberOf changes only through ADD_MEMBER, and detection always ends the episode (Section 3.5.5).
2. **Simulated probabilities.** p_f and p_d are drawn from U(0, 0.2), following [18]. No source measures them per AD technique (Section 2.6), so absolute returns and P(detected) are model quantities.
3. **Reward weights.** The weights −1/+100/−50 come from a non-AD environment [13]. They define a trade-off, not a measured cost.
4. **One synthetic graph.** All research, development and out-of-sample tasks come from one ADSynth graph. 80 labeled augmentation edges create the entry routes of the task profiles (Section 3.3.2).
5. **Small task universes.** Tabular learning, exact DP and exact verification require small tasks; the resource gate refuses larger ones (Section 3.9.3).
6. **Not entirely model-free.** The learner does not see the probabilities, but its candidate set is pruned by a structural reachability filter (Section 3.7.2).
7. **No convergence guarantee.** Neither the C5 nor the T2 schedule satisfies the square-summability condition (Sections 3.7.5 and 3.7.7).
8. **C5 and T2 differ in two ways.** The two configurations differ in schedule and in training budget, and the evaluation does not separate the two (Section 3.11.3).
9. **Limited cut-set search.** Cut sets larger than two edges are not searched exhaustively (Section 3.10.5).
10. **Scope of the dataset overview.** The Automatic overview analyzes same-domain pairs with Domain Admins targets under FULL_PROFILE only. Cross-domain pairs are counted but not analyzed, and an overview stopped by its budget reports only the pairs it concluded (Section 3.9.2).
