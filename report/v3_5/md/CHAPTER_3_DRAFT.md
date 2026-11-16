# CHAPTER 3 - RESEARCH METHODOLOGY

## 3.1. Research Design and Evidence Layers

This chapter specifies the method that RL-ADPath implements: how an Active Directory (AD) snapshot becomes a finite-horizon Markov Decision Process (MDP), how tabular Q-learning policies are trained and compared with reference methods, how candidate security choke points are verified by exact counterfactual analysis, and how the experiments are made reproducible. Every element is described from the frozen implementation and the project’s evidence records (Appendix A). Unless otherwise indicated, figures and tables were produced by the authors.

The evidence comes from four layers, which are kept separate throughout the report:

1. **Original C5 study.** 615 training runs (41 tasks × 3 probability manifests × 5 Q seeds) on the synthetic ADSynth V2 dataset [11] with the frozen C5 configuration, under the pre-registered V4 plan. It was run first and was not modified after its results were known.
2. **Paired evaluation of T2.** The T2 Staged configuration, developed after the C5 study, was run on exactly the same 615 identities under an analysis plan fixed before those runs. It is a supplementary, paired evaluation on the same graph, not an external holdout.
3. **Policy development.** Pre-registered development rounds (K1, K4, T2), a within-dataset out-of-sample (OOS) check and a Demo-readiness check, used to choose a policy for the Demo application. They are development evidence; the tasks were used for selection. The development rounds and the OOS check are reported separately.
4. **Engineering Demo.** The interactive application, which analyzes an uploaded SharpHound ZIP and trains T2 for new jobs. Its results on three lab collections (Demo1, Demo2 and Demo3) illustrate the method and the automatic analysis; they are not population evidence.

The 615 C5 runs, the choke verification of the 41 tasks, both sensitivity analyses and the 615 T2 runs were executed or re-executed on 2026-11-14, and every number of the corresponding tables was recomputed from those results (Section 4.4). The development, OOS, Demo and test numbers were audited against their stored result files; those runs were not repeated for this report. Figure 3.?ev summarizes the layers and the claims each one supports; Section 3.11.3 fixes the statistical procedure of each layer.

![Figure 3.?ev: The four evidence layers of the study and the claims each layer supports](fig:qa_fig06_experimental_evidence_design)

**Scope relative to the reviewed literature.** Chapter 2 reviewed a broad family of techniques, including reinforcement learning with Proximal Policy Optimization, neural-network- and GNN-approximated dynamic programming, Evolutionary Diversity Optimization and Non-Splitting-Path kernelization [3]–[8]. The implemented system is narrower:
- the learner is **tabular Q-learning** [10], [12];
- the reference optimum is an **exact finite-horizon dynamic program**, not a neural approximation;
- remediation candidates are **verified by exact counterfactuals**, not optimized by an evolutionary search;
- state-space growth is controlled by a conservative goal slice, a fixed horizon and an operational resource gate (Section 3.9), not by kernelization;
- the reward has three components (step cost, goal reward, detection penalty), taken from the NetSecGame design of Rigaki et al. [13]; it is not a MITRE-derived stealth score.

## 3.2. System Architecture

### 3.2.1. Physical Architecture

The deployment is separated into a controlled AD collection environment and an offline analysis environment. SharpHound collects directory and session information from the authorized lab and exports a ZIP snapshot. RL-ADPath receives only this snapshot; graph construction, policy training, exact evaluation and choke verification are performed offline. The system does not execute attack techniques or apply remediation to the live directory. Any remediation and subsequent re-collection are performed manually by the administrator.

Figure 3.?ph shows the deployment by role. The controlled lab network contains a Windows Server domain controller (AD DS) and authorized domain-joined Windows clients, with their directory objects, group memberships, ACLs, GPOs and sessions. SharpHound runs on a domain-joined Windows collection host under an authorized domain account, queries the domain controller and the authorized clients, and produces the ZIP snapshot. The ZIP is uploaded to the analysis workstation as data only; no action is run against the live domain. The analysis workstation is one host: on it, the frontend, the FastAPI backend and an isolated, supervised worker build the NetworkX graph and the finite-horizon MDP, run Q-learning T2, Dijkstra, Myopic Greedy and DP, and perform the structural overview and the exact choke verification; datasets and results are stored with SHA-256 digests and exported as JSON, CSV or Markdown. Solid arrows are data flow; dashed arrows are the manual remediation and re-collection by the administrator, outside RL-ADPath. No host name, address or number of machines is part of the method.

![Figure 3.?ph: Physical deployment and data flow of RL-ADPath. SharpHound collection occurs in the controlled AD lab; graph construction, policy evaluation and choke verification run offline on the analysis workstation. Remediation and re-collection are manual administrative activities](fig:qa_fig11_physical_architecture)

### 3.2.2. Logical Architecture

Figure 3.?la shows the logical architecture in five layers: presentation, API and orchestration, analysis services, the scientific engine, and storage and evidence. The application consists of a web backend, a web frontend and an isolated analysis worker; heavy analysis never runs inside the web process, and the backend supervises each worker with memory and time guards. The backend uses Python 3.14, FastAPI and networkx; the frontend uses React, TypeScript and Cytoscape.js (versions in Table 34).

The end-to-end flow has six phases: ingestion and AD fact extraction; dataset-wide structural survey and task selection; MDP construction and the four policies; policy hotspots and remediation candidates; exact choke verification; and result storage, views and export. Two outputs are easily confused. The occupancy and remediation analysis ranks the edges that each policy uses; these are candidates only. Only the choke-point verifier, which removes every modeled action edge from a fresh copy of the model, can declare a choke point. The complete logical architecture is shown in Appendix A, Figure 9.?ov, with enlarged views of its six phases in Figures 9.?oc(a)–(c); the full-resolution PNG and the editable Draw.io file are delivered with the report.

![Figure 3.?la: Logical architecture of RL-ADPath in five layers](fig:qa_fig02_logical_system_architecture)

## 3.3. Data Collection and Dataset Construction

**Lab collections.** Demo1 and Demo2 were collected from the team’s controlled AD lab (domain AD.RLADPATH.COM) with SharpHound 2.17.1.0 (collection methods Default and LoggedOn, November 2026); the lab objects were provisioned so that each contains alternative routes and choke points. Demo3 is a third collection of the same domain with the same collector version (data format 6; file timestamps of 2026-11-14), containing 29 users, 11 computers, 90 groups, 16 GPOs, 15 OUs and 206 containers; it is the collection on which the Automatic analysis was exercised end to end. A further SharpHound-format file, VerifiedChoke v2, appears only in the recorded outcome of the Demo-readiness gate; its construction record is not available, so it is not a dataset of this report. The lab collections are small, were viewed many times during development and are **not** a holdout.

**Research dataset (ADSynth V2).** ADSynth generates AD attack graphs that follow Microsoft’s tiered administration model in a BloodHound-compatible JSON format [11]. The research dataset was built from a frozen ADSynth graph (seed 20261107) with 387 nodes and 1,702 edges. 80 of the edges are labeled augmentation edges added by the project’s dataset builder to create the entry routes of the five task profiles (30 ACL, 30 MIXED, 15 GPO, 2 FULL and 3 continuation edges), and one service account received a synthetic service principal name for the KERBEROS route. The number of alternative routes per profile is therefore partly a product of this construction (Section 5.7). The dataset is **one synthetic graph**: the 41 registered tasks, the 21 development tasks and the 49 OOS tasks are all drawn from it, and its three probability manifests are three draws on the same tasks, not three environments.

**Intake.** The intake accepts a ZIP archive produced by SharpHound or a BloodHound-compatible generator; SharpHound writes its collections as JSON files that BloodHound ingests [15]. Uploads are untrusted: the archive must be a ZIP of at most 128 MiB with at most 512 regular, unencrypted JSON members, and the collections must pass schema validation; otherwise nothing is stored. Two digests identify a dataset (raw ZIP bytes and canonical content), and both are recomputed on every read. The facts follow the BloodHound edge semantics [14]: principals with their enabled, SPN and LAPS flags, group memberships, ACEs, local administrator assignments, sessions, and GPOs with their links.

## 3.4. Preprocessing and AD Action Modeling

### 3.4.1. Objects, relations and action types

BloodHound represents an AD environment as a directed graph of users, groups, computers, domains, OUs and GPOs, with edges for membership, privilege and session relationships [2], [14]. RL-ADPath distinguishes two relation classes. **Action relations**, such as GenericAll, WriteDacl, AddMember, AdminTo and HasSession, are privileges an attacker can exercise and become MDP actions. **Supporting relations**, principally MemberOf, determine whether an action is enabled but are never executed; they are excluded from the action set, the Q-table, d*, occupancy and the choke candidates, and appear in the task graph only as context. Figure 3.?mp (at the end of this section) illustrates this distinction and the mapping of a snapshot to the MDP components of Sections 3.5 and 3.6.

The action model generates 12 action types in three technique families (Table 2). A right counts when its holder is in the effective set: the controlled accounts, their membership closure, and the synthetic holder of rights granted by the attacker. GPO links respect blocked inheritance unless enforced. Each technique is abstracted to one action with a stochastic outcome; protocol messages are not simulated.

Table 2: Action types of the V4 model with their enabling conditions (simplified) and effects

| Action type | Family | Enabling condition (holder in the effective set) | Effect added to the state |
|---|---|---|---|
| ADD_MEMBER | ACL | AddMember, GenericAll, GenericWrite or AddSelf on a group | (member, group) membership |
| CONTROL_OBJECT (user) | ACL | GenericAll, ForceChangePassword or AllExtendedRights on an enabled user | controlled account |
| CONTROL_OBJECT (computer, LAPS) | ACL / host | ReadLAPSPassword, AllExtendedRights or GenericAll on a computer with LAPS | administered host |
| KEY_CREDENTIAL_ACCESS | ACL | AddKeyCredentialLink on an enabled user or computer | controlled account |
| GRANT_RIGHT | ACL | WriteDacl or Owns, or owner rights after ownership | GenericAll-equivalent right |
| TAKE_OWNERSHIP | ACL | WriteOwner on an object not yet owned or granted | owned object |
| ADMIN_ACCESS | host | AdminTo (local administrators) | administered host |
| HOST_IDENTITY | host | administrator of an enabled computer | computer account controlled |
| SESSION_CREDENTIAL_ACCESS | host / credential | administrator of a computer with a session of an enabled user (HasSession) | controlled account |
| KERBEROAST | Kerberos | target user enabled with a verified SPN; source is the entry account [16] | controlled account |
| CONTROL_GPO | GPO | GenericAll or GenericWrite on a GPO, or a granted GPO | controlled GPO |
| MODIFY_GPO | GPO | a controlled GPO not yet modified (restricted-groups abstraction) | modified GPO |
| GPO_APPLY_HOST | GPO | a modified GPO whose effective link scope contains an enabled computer | administered host |

Table 3.?m relates the action types to MITRE ATT&CK. A technique is listed only where its ATT&CK page explicitly covers the operation, and the last column lists the audit events that the BloodHound documentation names for each edge [14]. These sources show that most techniques leave a trace, but none gives a probability of detection; MITRE ATT&CK describes techniques and their detection data sources, not numeric probabilities. The model therefore assigns no technique-specific probabilities (Section 3.5.3).

Table 3.?m: Action types, the MITRE ATT&CK techniques that explicitly cover them [16], and the audit evidence documented for the corresponding BloodHound edges [14]

| Action type | Relation | MITRE ATT&CK technique | Documented audit evidence |
|---|---|---|---|
| ADD_MEMBER | AddMember, GenericAll | T1098.007 Additional Local or Domain Groups | event 4728 on the DC |
| CONTROL_OBJECT | ForceChangePassword / GenericAll | T1098 Account Manipulation / no verified mapping | event 4724 / depends on the attack |
| GRANT_RIGHT, TAKE_OWNERSHIP | WriteDacl, owner rights, WriteOwner | no verified mapping | events 4670 and 4662 on the DC |
| KEY_CREDENTIAL_ACCESS | AddKeyCredentialLink | no verified mapping | event 5136 (with a SACL) and 4768 |
| ADMIN_ACCESS | AdminTo | T1021.002 SMB/Windows Admin Shares | event 4697 on the target when PsExec is used |
| SESSION_CREDENTIAL_ACCESS | HasSession | T1003.001 LSASS Memory | EDR may detect LSASS access (no event ID named) |
| KERBEROAST | SPN on the target user | T1558.003 Kerberoasting | event 4769 (Section 2.1.4) |
| CONTROL_GPO, MODIFY_GPO, GPO_APPLY_HOST | GenericWrite on a GPO; restricted groups | T1484.001 Group Policy Modification | not stated in the cited sources |

![Figure 3.?mp: Mapping of an AD snapshot to the finite-horizon MDP (illustrative graph; names are placeholders)](fig:qa_fig03_ad_graph_to_mdp_mapping)

### 3.4.2. Task profiles, Goal A and task build

The 615-run study evaluates five task profiles, which mask technique families before the probability manifest is drawn (Table 3). Demo jobs always use FULL_PROFILE.

Table 3: Task profiles

| Profile | Technique families enabled | Use |
|---|---|---|
| ACL_PROFILE | ACL abuse plus host/session access | 615 study (10 tasks) |
| KERBEROS_PROFILE | Kerberoasting plus the actions needed to use the obtained account | 615 study (10 tasks) |
| GPO_PROFILE | GPO control, modification and application plus host/session access | 615 study (10 tasks) |
| MIXED_PROFILE | ACL, Kerberos and GPO families together | 615 study (10 tasks) |
| FULL_PROFILE | all 12 action types | 615 study (1 task); every Demo job |

The attacker objective, *Goal A*, is reached when the attacker controls an **enabled user account** of the target domain whose membership closure (snapshot plus added memberships) reaches the domain’s Domain Admins group (RID 512). Controlling the group object itself, or a computer that is a member of it, is not enough.

The task builder takes the facts, the entry account, the target group, the dataset digest, the profile and the manifest seed. It fixes H = 8, builds a conservative goal slice with a certificate, masks the families outside the profile, searches the fewest-hop witness of Goal A within H and replays it on the unsliced model. It then enumerates the action universe (every action legal in some state reachable within H) and draws its probabilities from the manifest seed. Any failure returns a status (“no path within horizon”, “goal already satisfied”) instead of a task. Every action has a stable identifier (a SHA-1 digest of source, target, type and capability), so the same action receives the same probabilities in every run of a manifest and ties are broken deterministically.

## 3.5. MDP Formulation

### 3.5.1. State, actions and horizon

The task is a finite-horizon MDP; Q-learning and dynamic programming are standard methods for finite MDPs [10], and MDP formulations are one of the Markov-model families used for attack-graph analysis [17]:

$$ \mathcal{M}=(\mathcal{S},\mathcal{A},P,R,H),\ \ \  H=8 $$ (3.1)

Table 4 fixes the notation used in Chapters 3–5.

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

A state is s = (x, F, δ): the AD state x (controlled accounts, administered hosts, added memberships, granted and owned objects, controlled and modified GPOs, and the remaining steps h), the set F of actions that failed in the current episode, and the detection flag δ. For learning and DP the state is reduced to a canonical decision key; keeping F inside the key makes the no-retry rule Markovian [10]:

$$ \kappa(s)=\big(\mathrm{sort}(x),\ \mathrm{sort}(F),\ \delta\big) $$ (3.2)

The legal real actions form an exact action mask:

$$ A_{\mathrm{real}}(s)=\{a\in A_{\mathrm{task}}:\ \mathrm{pre}_a(x)\}\setminus F\ \ \ \  \text{if}\ \delta=0,\ h>0,\ \neg\mathrm{goal}(x) $$ (3.3)

Action masking can hinder deep RL when validity depends on discovery order [9]; here the complete action set of a task is known before training, so the mask is exact. A voluntary **STOP** ends the episode with reward 0; it is a decision, not an edge, and can never be removed or reported as a choke. All methods use the same fixed horizon **H = 8**, an internal design constant that leaves room for failures and detours on tasks with d* between 2 and 5 while keeping exact DP and verification tractable. A failed action consumes a step; STOP consumes none.

### 3.5.2. Transition model

Each modeled action a has three exclusive outcomes, following the attacker model of Goel et al. [18]: detection p_d(a), which ends the episode; failure p_f(a), which consumes the step but lets the attacker continue; and success p_s(a). In the registered model p_f and p_d are drawn independently and uniformly per stable edge, the “independent” setting of [4]:

$$ p_f(a),\ p_d(a)\sim\mathcal{U}(0,\,0.2),\ \ \ \  p_s(a)=1-p_f(a)-p_d(a)\ \ge 0.6 $$ (3.4)

The draw is deterministic given the manifest seed (20261104, 20261105 and 20261106 in the study; 20261104 for Demo jobs). One uniform number u decides the outcome [18]:

$$ s'=\left\{\begin{array}{ll}(\mathrm{succ}_a(x),\ F,\ 0) & u<p_s(a)\\ (x^{-},\ F\cup\{a\},\ 0) & p_s(a)\le u<p_s(a)+p_f(a)\\ (x^{-},\ F,\ 1)\ \text{(terminal)} & \text{otherwise}\end{array}\right. $$ (3.5)

Here x⁻ is x with one step fewer, and succ_a(x) adds the effect of a. Effects only add privileges, a monotonicity used later to prove unreachability (Section 3.10). A failed action cannot be retried in the same episode, as in [18]. An episode ends at the goal, at detection, at horizon exhaustion, at a dead end (no legal real action) or by STOP. A *failure* is an attempt that neither succeeds nor is detected; a *blocked* edge exists only in the verification of Section 3.10, never during training or evaluation.

### 3.5.3. Status of the probabilities

Failure and detection probabilities are literature-informed simulation parameters. The cited sources support the modeled technique structure and relative observability, but they do not provide empirically calibrated per-technique probabilities for this AD environment. They are therefore not measured rates, they do not model detection by a deployed IDS or EDR product, and absolute returns and P(detected) are model quantities (Section 5.7). Two properties of the abstraction follow: p_f is the probability of an *undetected* failure, and an attempt cannot both succeed and raise an alert.

## 3.6. Reward Formulation

The reward profile *C5 Frozen* assigns −1 to every executed real action, +100 when the action reaches the goal and −50 when it is detected, reproducing the three-part reward of NetSecGame [13]. These are simulation weights that express a preference ordering, not costs measured in an AD network:

$$ R(s,a,s') = -1 + 100\cdot\mathbb{1}[\mathrm{goal}(s')] \,-\, 50\cdot\mathbb{1}[\mathrm{detected}(s')] $$ (3.6)

Table 5: Net reward per transition under the C5 Frozen reward

| Transition | Net reward | Episode ends? |
|---|---|---|
| Success, goal not reached / failure (not detected) | −1 | No (a failed action is locked) |
| Success, goal reached | +99 | Yes |
| Detection | −51 | Yes |
| Horizon exhausted / dead end / voluntary STOP | 0 | Yes |

The objective is the undiscounted expected return over the finite horizon (γ = 1 is admissible because every episode terminates within H steps):

$$ V^{\pi}(s_0)=\mathbb{E}_{\pi}\Big[\sum_{t=0}^{T-1}R(s_t,a_t,s_{t+1})\Big],\ \ \ \  T\le H $$ (3.7)

Every action’s expected one-step reward contains −50·p_d(a), so riskier actions are penalized in proportion to their detection probability, and an attempt is worth starting only when its expected goal reward outweighs the expected step and detection costs; otherwise STOP is optimal. The reward contract is separate from the Q-training contract: the reward, the C5 configuration, the trainers and the evaluator share one integrity digest, and C5, K1, K4 and T2 differ only in the learning-rate schedule and the number of episodes. Results of different policies are therefore in the same units; the reward-sensitivity runs (Section 4.11) are compared by sign only.

## 3.7. Tabular Q-Learning, C5 and T2

### 3.7.1. Learning rule and exploration

Q-learning is an off-policy temporal-difference method whose action values approximate the optimal q* independently of the behavior policy [10], [12]. RL-ADPath keeps a sparse table Q(κ, a) of visited pairs and, after each transition (s, a, r, s′), applies

$$ Q(\kappa,a)\leftarrow Q(\kappa,a)+\alpha_n\Big[r+\gamma\mathrm{max}_{a'\in C(s')}Q(\kappa',a')-Q(\kappa,a)\Big] $$ (3.8)

where C(s′) is the candidate set of s′ (its goal-filtered legal actions plus STOP), the bootstrap term is zero at terminal states, γ = 1 and n is the update count of the pair. The **goal-aware filter** keeps a legal action only if the goal can still be reached within the remaining steps after it succeeds; it is a reachability check over the deterministic success transitions. The learner is therefore not entirely model-free: it is not given the probabilities, but its candidate set is pruned with structural knowledge. The evaluator always uses the full environment, and the baselines receive no filter.

Exploration is *count-based*: with probability ε_k the least-updated candidate is chosen (ties by a seeded random choice), otherwise argmax Q (ties towards the least-updated action), with

$$ \varepsilon_{k+1}=\mathrm{max}\big(0.4,\ 0.9999389158169231\cdot\varepsilon_k\big),\ \ \ \  \varepsilon_1=1.0 $$ (3.9)

After each episode its transitions are replayed once in reverse order with the same rule (Algorithm 2).

### 3.7.2. Step size and convergence

The step size depends on the update count of the pair:

$$ \alpha_n(\kappa,a)=\frac{c}{\sqrt{n(\kappa,a)}} $$ (3.10)

with c = 0.5 for C5. The classic convergence result for tabular Q-learning needs Σ α_n = ∞ and Σ αₙ² < ∞ [10], [12]; c/√n satisfies the first but not the second condition, so the classical guarantee does not apply, and no asymptotic convergence is claimed. The technical-closure diagnosis (Appendix B) identified the step size as an important factor in the seed variance of C5, without isolating it from other factors such as exploration coverage, which motivated the development rounds.

Algorithm 2: Count-based tabular Q-learning with reverse replay (C5 family)

```
Input: goal-filtered environment E, number of episodes N, coefficient schedule c(k), seed
Output: Q-table Q
 1: Q(κ, a) ← 0 for every pair; n(κ, a) ← 0; ε ← 1.0
 2: for k ← 1 to N do
 3:     s ← initial state of E; τ ← empty trace
 4:     while s is not terminal do
 5:         C ← goal-filtered legal real actions of s, plus STOP if STOP is allowed
 6:         with probability ε: a ← arg min { n(κ(s), b) : b ∈ C } ▷ ties: seeded random choice
 7:         otherwise: a ← arg max { Q(κ(s), b) : b ∈ C } ▷ ties: smallest n(κ(s), b)
 8:         sample the outcome of a (STOP: r ← 0, terminal) and obtain (r, s′)
 9:         UPDATE(s, a, r, s′, c(k)); append (s, a, r, s′) to τ; s ← s′
10:     for each (s, a, r, s′) in τ, in reverse order, do UPDATE(s, a, r, s′, c(k))
11:     ε ← max(0.4, 0.9999389158169231 · ε)
12: return Q
procedure UPDATE(s, a, r, s′, c)
13:     n(κ(s), a) ← n(κ(s), a) + 1; α ← c / √n(κ(s), a)
14:     y ← r if s′ is terminal, else r + max { Q(κ(s′), b) : b ∈ C(s′) }
15:     Q(κ(s), a) ← Q(κ(s), a) + α · (y − Q(κ(s), a))
```

### 3.7.3. Greedy inference and the unseen-state fallback

After training, the policy is greedy in Q over the goal-filtered candidates plus STOP [10], [12]; untried actions have value 0, and ties go to the smallest action identifier. At a decision key never visited in training (an *unseen state*) the policy falls back to the smallest identifier of the candidate set. Because the STOP identifier sorts before identifiers that begin with a letter, this fallback may select STOP; how often this happens has not been measured. The *unseen-state fallback rate* is the number of decision states reached in exact evaluation that use the fallback, divided by the decision states reached (unweighted); it is a coverage diagnostic. For the original 615 C5 runs this rate is **Unavailable**: it was not recorded.

### 3.7.4. T2 Staged and the training contracts

On 21 development tasks the median seed standard deviation of the learned return was 0.319 for C5 and 0.076 for K1, which uses c = 0.1 (Appendix B). T2 combines the two in one run of 200,000 episodes:

$$ \alpha_n(\kappa,a;k)=\frac{c(k)}{\sqrt{n(\kappa,a)}},\ \ \ \  c(k)=\left\{\begin{array}{ll}0.5, & 1\le k\le 50{,}000\\ 0.1, & 50{,}001\le k\le 200{,}000\end{array}\right. $$ (3.11)

The phase is a pure function of the episode index; the Q-table, the update counts, ε and the random-number streams are **not reset**, and everything else is the frozen C5 configuration. Consequently the T2 Q-table at episode 50,000 is bit-identical to a C5 run with the same seed, which is used as a reproduction gate. T2 still has the form c/√n in each phase and carries no convergence guarantee. Table 16 and Figure 3.?ct summarize the two contracts.

Table 16: Training contracts of C5 and T2 (both use the C5 Frozen reward, γ = 1, count-based exploration ε 1.0 → 0.4, one reverse replay pass, Q initialized to 0 and the greedy inference rule)

| Field | C5 (registered study) | T2 Staged (new Demo jobs) |
|---|---|---|
| Step size | 0.5/√n | 0.5/√n for episodes 1–50,000, then 0.1/√n up to 200,000 |
| Episodes | 50,000 | 200,000 (four times the C5 budget) |
| Q seeds | 101–105 (study); 1 (Demo) | 101–105 (paired evaluation); 1 (Demo) |
| Validation status | registered V4 study | development-frozen, no fresh confirmatory holdout |
| Release decision | — | engineering release decided post-hoc, after the development, validation and Demo results were known |
| Known limitation | registered fallback rate: Unavailable | Demo-readiness context only (one file, VerifiedChoke v2): fallback in 6/56 decisions (10.7%), C5 job on the same file 3/42 (7.1%) |

![Figure 3.?ct: Training contracts of C5 and T2 and the episode-50,000 reproduction gate](fig:qa_fig05_c5_t2_training_contracts)

**Status of T2.** T2 was developed after the C5 results; it is a post-hoc engineering configuration. It failed four locked gates (G5 in development, V1 and V7 in validation, D4 in Demo readiness) and was released for Demo jobs by a recorded post-hoc decision. It was later evaluated on the same 615 identities under a plan fixed before those runs; this is not an external holdout and does not turn the failed gates into passes. Because T2 trains four times longer, every comparison with C5 evaluates schedule and budget together. No universal superiority of T2 is claimed.

## 3.8. Baselines and Exact Reference

All methods act in the same environment (task, H = 8, manifest, reward and evaluator); they differ only in the information they use (Table 7).

Table 7: Methods compared in Demo jobs and the historical Topology Greedy

| Method | Information used | Decision rule | After a failure | Role |
|---|---|---|---|---|
| Q-learning (T2 in Demo, C5 in the 615 study) | sampled outcomes; Q-table | greedy in Q over candidates plus STOP | re-decides | learned policy |
| Dijkstra (fixed plan) | topology; unit cost | fewest-hop witness from the initial state | stops | fixed unit-cost shortest-path baseline |
| Myopic Greedy v1 | probabilities and rewards of the next step | argmax of the expected immediate reward | re-decides | one-step baseline |
| DP (exact) | full model | finite-horizon Bellman optimality with STOP | optimal | exact optimum / upper bound |
| Topology Greedy (historical) | topology | first action of a fewest-hop route recomputed in every state | re-plans | baseline of the 615 study only |

**Dijkstra.** Dijkstra’s algorithm finds a minimum-length path between two nodes [19]; shortest-path attackers are the standard assumption of AD edge-blocking studies [5]. With unit costs the plan is the fewest-hop witness, computed once from the initial state with a deterministic tie-break:

$$ \pi_{\mathrm{Dij}}=\mathrm{arg\,min}_{p\in\mathcal{P}(s_0)}|p|\ \ \ \text{(unit cost, fixed from } s_0) $$ (3.12)

Stopping after the first failure is the execution rule of this baseline, not a property of the algorithm, which could use other weights, for example −ln p_s [3], or re-plan; those variants are not part of the registered comparison. The re-planning role is taken by Topology Greedy, so the comparison separates the benefit of switching branches after a failure from the benefit of learning long-term values.

**Myopic Greedy v1** chooses the legal action with the highest expected immediate reward and uses no future value, Q-table, DP value or reachability information (checked by static and runtime tests):

$$ \pi_{\mathrm{My}}(s)=\mathrm{arg\,max}_{a\in A_{\mathrm{real}}(s)}\ \sum_{o\in\{\mathrm{succ},\mathrm{fail},\mathrm{det}\}}P(o\mid s,a)\,R(s,a,s'_o) $$ (3.13)

**Exact DP** evaluates the finite-horizon Bellman optimality equation by memoized recursion over decision keys (STOP is evaluated first and replaced only by a strictly greater value; at most 3,000,000 states):

$$ V^{*}(s)=\mathrm{max}\left\{0,\ \mathrm{max}_{a\in A_{\mathrm{real}}(s)}\sum_{s'}P(s'\mid s,a)\left[R(s,a,s')+V^{*}(s')\right]\right\} $$ (3.14)

DP is the upper bound within the evaluated model, not a competitor; the analysis stops with an error if Q or Myopic Greedy ever exceeds it by more than 10⁻⁹. Computing the optimal attacker value in the general AD setting with failure and detection is #P-hard [18]; exact DP is feasible here only because the slice, the profile and H = 8 keep the universe small. DP maximizes expected return, not P(goal), so the P(goal) reported for DP belongs to the return-optimal policy; on GPO the fixed Dijkstra plan has a higher P(goal) than DP (0.250 against 0.200; Table 38) because DP often stops.

**Exact policy evaluation.** Every policy is evaluated exactly: the evaluator enumerates all outcome branches up to H, memoized on the decision key, and returns the expected return, P(goal), P(detected), the expected number of actions and P(stop). With a fixed policy this is policy evaluation; without one it is backward induction on Eq. (3.14), so a policy and the optimum are computed by the same procedure and Q ≤ DP can be checked to 10⁻⁹. The only randomness in a result comes from training (seed) and the manifest draw.

## 3.9. Task Survey and Automatic Analysis

### 3.9.1. Pair survey and dataset overview

Before any training, the survey checks each (entry, target) pair, up to 10,000 pairs, with a breadth-first search for the shortest witness within H = 8 (at most 50,000 states per pair), and assigns a status: *reachable*, *no path within horizon*, *goal already satisfied* or *inconclusive*. It reads only topology. A single pair describes one attacker starting point, not the snapshot; an earlier Automatic mode analyzed only the pair recommended by selector v2, whose result could be read as a verdict on the dataset. Automatic mode therefore runs four steps:
1. **Scope.** Entries are every enabled User or Computer accepted by the model, and targets are the Domain Admins groups (RID 512) with a matching domain SID. No account is excluded by name or role. Only same-domain pairs are analyzed; cross-domain pairs are counted as not analyzed. A user-narrowed scope is recorded as such.
2. **Structural verification of every pair.** Each pair receives a status (*goal already satisfied*, *no path within H*, *inconclusive*, *verified* or *partial*); for a reachable pair, its single-edge chokes and minimal 2-edge cut sets are found by the exact counterfactual procedure of Section 3.10, without training, DP, Q-values or probabilities.
3. **Scoped aggregation** of the verdicts into a dataset overview whose statements are limited by its coverage.
4. **Representative plan and per-pair deep analysis** (Section 3.9.2). No training starts without an action of the user.

The overview verifies every in-scope pair structurally; it does not train any policy, and it does not read a Q-value, an expected return, P(goal), P(detected), a DP value or any post-training outcome. Pairs are processed in a fixed published order (round robin over targets, entries by SHA-256 of dataset digest and entry SID), so a budget cut favors no group of accounts; a run is limited to 500 computed pairs and 1,500 seconds, each pair to 50,000 states, 200 counterfactuals and 60 seconds, and each result is stored before the next pair so that a run can be resumed. An overview is *completed* only when every in-scope pair is concluded. Chokes are grouped across pairs by the semantic identity of the action; CONTROL_GPO and MODIFY_GPO on one GPO form one remediation group with two separate action proofs. A grouped choke is labeled *common blocker in scope* only when coverage is complete and it blocks every pair that needs escalation, *blocks every checked pair* when coverage is incomplete, and *per-pair choke* otherwise. Minimal 2-edge cut sets are reported per pair and never combined. Dataset-wide structural statements come only from the overview and its coverage.

The structural verification reuses the primitives of the choke-point verifier without modifying them and restricts the candidates by two exact observations: every single-edge choke lies on the shortest witness W, and in every minimal 2-edge cut {a, b} one edge lies on W and the other on the bypass witness found after a is removed. When every check concludes, the result is exhaustive for single edges and 2-edge cuts. On every reachable pair of Demo1 and Demo2 (11 pairs), the overview found the same chokes and minimal 2-edge cut sets as the full verifier.

### 3.9.2. Structural planner v2 and the deep-analysis queue

Structural planner v2 (contract goal-a-v4-structural-planner-v2) derives an automatic deep-analysis plan from structural evidence only: verified single-edge chokes, minimal 2-edge cut sets and pre-training topology counts. An eligible pair has a path within H, is concluded, does not already satisfy the goal and passes the resource gate. The plan has a **primary choke representative** (a pair with a verified single-edge choke, if any exists), up to two **additional choke representatives** chosen by a deterministic greedy cover of the remediation groups (at most three choke representatives; unrepresented groups are reported), and at most one **bypass control representative**, a verified pair without a single-edge choke, which becomes the primary only when no pair has a single-edge choke. Table 3.?pk gives the ranking keys.

Table 3.?pk: Ranking keys of structural planner v2 (earlier criteria dominate)

| Rank | Choke representatives | Bypass control representative |
|---|---|---|
| 1 | remediation groups not yet represented (more first) | has a verified minimal 2-edge cut set |
| 2 | distinct affected pairs: pairs blocked by at least one of the pair’s verified chokes (more first) | distinct first actions (more first) |
| 3 | technique types, then branch points, then representative routes, then bypass routes (more first) | bypass routes, then technique types, then branch points (more first) |
| 4 | d* > 1 (true first); then estimated states and actions (fewer first) | – |
| 5 | SHA-256 of (dataset digest, entry SID, target SID, profile, H) | the same SHA-256 key |

**Distinct affected pairs and proof incidences.** One remediation group can hold several action proofs that block the same pairs. The first planner version ranked by the sum of pairs over the proofs, counting such a pair twice. Planner v2 ranks by distinct affected pairs; the sum is still reported as *choke–pair proof incidences*, but only to explain the proofs. The plan is a *complete scope plan* only when every in-scope pair is concluded; plans are stored per overview fingerprint, and the planner is a pure function of the overview.

One action runs the plan as a queue (Figure 3.?ap, after Section 3.9.3): each representative is trained separately, through the same job interface, preflight, resource gate and cache as Manual mode, from an immutable plan snapshot that can be cancelled and resumed. An existing job is reused only when its stored request and verified result match the full expected job identity (dataset, pair, profile, H, model, source and configuration digests, reward, Q-policy and method-set contracts and cache key). Each deep-analysis result applies to one entry → target pair and carries the sentence: “This deep-analysis result applies to this entry → target pair. Dataset-wide structural claims come from the dataset overview.” Selector v2, which ranks pairs by topological instructiveness and can favor a pair without any verified choke, only orders the pairs of Manual mode. Neither the overview, the planner nor the selector reads any Q-value, return, DP value, P(goal), detection probability, post-training result or account name.

### 3.9.3. Resource gate

Exact DP and exact verification grow with the task universe, and a Demo job must finish in minutes on a laptop. The resource gate therefore builds the universe under an operational budget (at most 2,000 states, 200 actions, 20 seconds and 512 MiB) and refuses a larger task before any job exists (HTTP 409). The budget is an operational limit of the interactive Demo, not a scientific one: the 41 registered tasks have FULL_PROFILE universes of 5 to 1,340 states, whereas computer-entry pairs of a large upload exceed 100,000 states within seconds. This is the practical form of the state-space explosion that limits tabular RL and exact DP (Section 5.7).

![Figure 3.?ap: Automatic analysis: dataset overview, structural planner v2 and the deep-analysis queue](fig:qa_fig07_automatic_overview_planner_v2)

## 3.10. Choke-Point Verification

### 3.10.1. Terminology

The system separates five notions. A **policy hotspot** is an edge that a policy attempts with positive probability; its *occupancy* ρ_π(e) is the exact probability that policy π attempts it in an episode, similar in spirit to an on-policy distribution [10], and says nothing about necessity. A **high-impact remediation edge** is an edge whose removal changes the value (ΔP(goal) or ΔV above 10⁻⁹, or a larger d*) while the goal stays reachable through a bypass. A **verified structural action choke** is an edge whose removal *alone* makes Goal A unreachable within H = 8, proven on the full model. A **verified minimal cut set** is a set of two or more edges that together make Goal A unreachable while no proper subset does (*minimal*, not necessarily *minimum*). A **supporting bottleneck relation**, such as a MemberOf fact on every witness, is reported separately and is never an action choke. Chokes are defined on action edges, because a remediation removes a privilege; the same test applied to all actions targeting one object gives *node chokes* (Section 4.9.3). Every result holds for one task (one entry account, Goal A, one profile, H = 8); the interface carries the warning: “Policy hotspots are frequently used policy edges. They are not security choke points unless exact counterfactual verification confirms them.”

### 3.10.2. Single-edge counterfactual and full-model proof

The candidates are every modeled action legal in some state reachable within H; STOP, supporting relations, display-only edges, invalid or cross-domain endpoints, profile-forbidden actions and duplicates are excluded with a recorded reason. For each candidate e, a fresh copy of the *original* environment is built with e removed, and the bounded distance d*_{−e}, the DP value and the goal probability of the return-optimal policy are recomputed:

$$ \Delta V(e)=V^{*}(s_0)-V^{*}_{-e}(s_0),\ \ \ \  \Delta P_{\mathrm{goal}}(e)=P^{*}_{\mathrm{goal}}-P^{*}_{\mathrm{goal},-e} $$ (3.15)

$$ \mathrm{class}(e)=\left\{\begin{array}{ll}\text{verified choke} & d^{*}_{-e}>H\\ \text{high impact} & \text{reachable},\ (\Delta P_{\mathrm{goal}}>\epsilon \lor \Delta V>\epsilon \lor d^{*}_{-e}>d^{*})\\ \text{hotspot only} & \text{no effect},\ \mathrm{max}_{\pi}\,\rho_{\pi}(e)>0\\ \text{no effect} & \text{otherwise}\end{array}\right. $$ (3.16)

with ε = 10⁻⁹. Because metrics are computed in the sliced task, every verdict is re-checked on the **unsliced full model**. A reachable verdict is proven by replaying the bypass witness with the same blocked set. An unreachable verdict is proven by a least fixed point: starting from the initial privileges, every action whose preconditions hold is applied until nothing changes,

$$ X_0=\mathrm{init},\ \ \ \  X_{j+1}=X_j\ \cup\bigcup_{a\notin B,\ \mathrm{pre}_a(X_j)}\mathrm{eff}_a,\ \ \ \  X^{\star}=\bigcup_j X_j $$ (3.17)

where B is the blocked set. Because effects only add privileges, X* over-approximates everything any episode of any length could achieve; if it does not satisfy Goal A, the goal is unreachable for every horizon. Otherwise an exact bounded BFS within H = 8 on the full model decides (at most 20,000 states). This is a monotone reachability closure, not a Bellman argument. Monotonicity is checked at run time, by a property test on five topologies and, on ADSynth, against up to 5,000 sampled full-model states. A check that cannot be completed (state limit, timeout, slice/full-model disagreement, non-finite metric, or “unreachable” with positive P(goal)) is INCONCLUSIVE and is **never** reported as a choke. Figure 3.?cv (after Table 14) summarizes the procedure, including the search for minimal two-edge cut sets.

### 3.10.3. Remediation sets and minimal cut sets

For each method, the three edges with the highest occupancy form its *remediation set*; the set is removed as a whole, and the system reports the exact ΔV, ΔP(goal) and ΔP(detected), whether the goal is still reachable, a replayed bypass if one exists, and the minimal effective subset. A set is **effective** when Goal A becomes unreachable and **minimal** when no proper subset is effective. Minimal cut sets come from the minimal subsets of effective remediation sets and from an exhaustive search over all pairs of non-choke candidates (when there are at most 60); larger sets are not searched exhaustively, and this is recorded. RL-ADPath verifies proposed edges and does not optimize a blocking budget, unlike the AD edge-blocking studies [3], [5]. Chokes and cut sets are counted per task; Section 4.9.1 also reports distinct edges. Table 14 lists the classes.

Table 14: Edge classes produced by the verification

| Class | Meaning | Reported as a choke? |
|---|---|---|
| Verified structural action choke | single removal → unreachable within H = 8, full-model proven | yes |
| High-impact remediation edge | reachable after removal, but V, P(goal) or d* changes | no |
| Policy hotspot only | used by a policy, no measured effect | no |
| No measured effect | neither used nor effective | no |
| Inconclusive | proof not completed | never |
| Supporting relation (MemberOf) | reported as a supporting bottleneck relation | never an action choke |

![Figure 3.?cv: Exact choke verification by single-edge and two-edge counterfactuals with full-model proofs](fig:qa_fig08_exact_choke_verification)

### 3.10.4. Worked example on Demo1

Demo1 shows the chain from AD data to a verified choke on one small task. The attacker starts by controlling RLD1.ENTRY; through its membership of GG_RLD1_W01_ADM it holds that group’s AdminTo right, so two real actions are legal in the initial state, plus STOP: GenericAll on RLD1.SVC and AdminTo on RLAD-WIN01. MemberOf only decides who holds a right. The shortest route has three actions (d* = 3): GenericAll on RLD1.SVC, AdminTo on RLAD-WIN02 (through the membership of RLD1.SVC in GG_RLD1_W02_ADM) and the HasSession step to RLD1.DA, a member of Domain Admins. At the end of T2 training the learned values in the initial state are 55.96 for the GenericAll action, 40.73 for AdminTo on RLAD-WIN01 and 0 for STOP; after a failure of the first action the policy takes the bypass through RLAD-WIN01 and RLD1.OPS (Q 30.78 against 0 for STOP) instead of stopping. The exact return of the policy is 56.4938, equal to DP, while the learned root value is an estimate. Removing GG_RLD1_W02_ADM → RLAD-WIN02 makes Goal A unreachable (fixed point), so it is a verified choke (ΔP(goal) = 0.7160); removing RLD1.ENTRY → RLD1.SVC, the edge used by every method in every episode, leaves the replayed bypass (d* 3 → 4, ΔP(goal) = 0.2127), so it is a high-impact edge, not a choke; the MemberOf relation RLD1.DA → Domain Admins is a supporting bottleneck relation. Section 4.12.1 reports the full Demo1 results.

## 3.11. Experimental Protocol and Statistics

### 3.11.1. Metrics and unit of analysis

All metrics are exact expectations under the evaluated model (Table 15). In the 615-run study each task is run under 3 manifests × 5 Q seeds; these 15 runs are not independent observations of the task population, so the **unit of analysis is the task**: runs are averaged per task, and every test uses task-level differences. C5 and T2 are paired at the task level on the same 615 identities; the 1,230 runs are not 1,230 independent samples. FULL has a single task and is reported descriptively. With 10 tasks the smallest attainable two-sided p-value is 2/2¹⁰ ≈ 0.00195; with many zero differences it is larger (KERBEROS, 4 non-zero C5 − best baseline differences: 0.125).

Table 15: Evaluation metrics

| Metric | Definition | Use |
|---|---|---|
| Expected return Vπ(s₀) | Eq. (3.7) | higher is better for the attacker |
| P(goal), P(detected) | probability that the episode ends with Goal A / with detection; for DP under the return-optimal policy | attacker success and risk |
| E[actions], P(stop) | expected number of real actions; probability of ending by STOP | cost, caution |
| Q − Dijkstra, Q − best baseline, T2 − C5, DP − Q | per-task differences of expected return; best baseline = the better of Dijkstra and Topology Greedy per run; DP − Q ≥ 0 | comparisons |
| Seed standard deviation | population SD of the exact return over the 5 Q seeds of one task and manifest | stability |
| ΔV, ΔP(goal), ΔP(detected); effective / minimal | exact change and reachability after removal of a set | defensive effect |

### 3.11.2. Study protocols and reproduction

| Study | Identities | Configuration | Plan | Role |
|---|---|---|---|---|
| Original C5 study | 41 tasks × 3 manifests × 5 Q seeds = 615 | C5, 50,000 episodes | V4 plan, locked before the runs | scientific |
| Paired T2 evaluation | the same 615 identities | T2, 200,000 episodes | T2 analysis plan, written on 2026-11-14 before the first T2 run on these tasks | scientific, supplementary |
| Development rounds | 21 development tasks × 5 seeds | K0–K3, K4, T2 | one locked plan per round | selection (non-confirmatory) |
| Out-of-sample check | 49 tasks × 3 seeds | T2, C5-50k, K1-50k | locked plan | descriptive |
| Sensitivity checks | 15 identities × 5 regimes | C5 only | locked plans | sign stability |

The T2 analysis plan fixed, before the runs, the comparisons (T2 − Dijkstra, T2 − best baseline, T2 − C5), the tests and Holm families, a reproduction gate (the T2 Q-table at episode 50,000 must equal the C5 Q digest of the same identity, and DP, Dijkstra and Topology Greedy must reproduce the registered values) and the rule that every result is reported as computed.

The original C5 study was re-executed in full on 2026-11-14: 615/615 C5 runs were re-executed, the Q SHA matched in 615/615 runs, the result rows were identical in 615/615 runs, and the maximum metric difference was 0.0. Learning checkpoints exist in two forms: a supplementary reproduction of 15 of the 615 runs with 51 checkpoints per run (each reproducing the original Q SHA and result row), and the T2 episode-50,000 digest gate, which passed on 615/615 identities. A full Q trajectory of the original 615 C5 runs was not recorded and is not claimed.

### 3.11.3. Statistical procedures

Table 3.?st fixes the procedure of every evidence layer. The procedures are those of the stored analysis scripts; no result was recomputed with a different procedure for this report.

Table 3.?st: Statistical procedures by evidence layer

| Evidence layer | Unit | Primary test | Multiplicity | Interval | Claim status |
|---|---|---|---|---|---|
| Original C5 study, C5 − best baseline (V4 plan) | task (mean of 15 runs) | exact two-sided sign-flip permutation test of the mean task-level difference; Wilcoxon signed-rank (Pratt) as a secondary statistic [20] | Holm [21] over the four profiles with 10 tasks | 95% t-interval | registered; confirmatory within the model |
| Original C5 study, C5 − Dijkstra (proposal benchmark) | task | the same permutation test; exact Wilcoxon as a secondary statistic | Holm over the four profiles | 95% t-interval | added after the V4 plan; reported next to the primary test |
| Paired T2 evaluation (three comparison families) | task (mean of 15 paired runs) | exact two-sided sign-flip permutation test; exact Wilcoxon stored as a supplementary statistic only | Holm over the four profiles, within each family | 95% t-interval | supplementary; post-hoc configuration; not an external holdout |
| Development rounds (K, K4, T2) | task (mean of 5 seeds) | none confirmatory; one-sided exact Wilcoxon reported descriptively | none | percentile bootstrap of the mean, 10,000 resamples, seed 20261110 (the same stored script as the OOS check) | descriptive; tasks used for selection |
| OOS check | task (mean of 3 seeds) | none confirmatory; one-sided exact Wilcoxon reported descriptively | none | percentile bootstrap of the mean [22], 10,000 resamples, seed 20261110 | descriptive; within-dataset |
| Engineering Demo (Demo1–Demo3) | one job (one pair, Q seed 1) | none | none | none; values are exact | illustration only |

The permutation test flips the sign of every task difference in all 2¹⁰ = 1,024 combinations and counts how often the absolute mean is at least the observed one; the t-interval is approximate and assumes near-normal task differences.

## 3.12. Implementation and Reproducibility

Reproducibility rests on four controls. (1) **Determinism:** every random choice comes from seeded, named streams, manifests are drawn with a hash-based generator and ties are broken by stable identifiers, so the same inputs produce byte-identical Q-tables, identified by the SHA-256 of their canonical serialization (the “Q SHA”). (2) **Locks and pre-registration:** the 615 study is pinned by a source lock, a plan, a results manifest and a registry whose digest is anchored in code; each development round locked its plan, tasks, gates and source digests before its first run. (3) **Integrity digests:** 3,113 locked files, including the reward, configuration, trainers, evaluator and model, are hashed before and after every work round. (4) **Clean-room replication:** a release commit is cloned without access to the workspace, installed from the lock files and tested end to end. A digest proves the content of a plan or result, not *when* it was written; statements that a plan preceded its runs rest on the project records.

A Demo job is refused (HTTP 409) before any job exists if its pair is not reachable or exceeds the resource budget. Otherwise the backend computes the cache identity (dataset and task, configuration and source digests, run parameters and every contract identity) and returns a re-validated cached result or starts an isolated worker (3 GiB memory guard, 1,800 s) that re-verifies all digests, runs the analysis (task build; DP; Dijkstra, Myopic Greedy and Q training; exact evaluation; remediation; diagnostics; choke verification) and writes the result record followed by its digest. A different Q-policy contract gives a different key, so a C5 result can never be returned for a T2 request, and no export can present a Demo result as part of the registered study. The interface shows the dataset overview with its coverage and grouped chokes, the planner’s representatives with a queue and progress bar, and per-pair result tabs; the task graph is redrawn from the verified snapshot only when its provenance matches the stored result, and nothing is drawn otherwise. The V4 test suite contains 414 backend test functions in 41 modules, plus 31 for the overview and 42 for the planner and queue, including tests that the ranking counts distinct affected pairs rather than proof incidences and that a stale job is not reused.

The software is frozen as commit c0dd693 with the tag goal-a-v4-demo-freeze-20261115. The report evidence is a separate snapshot: the Demo3 overview and job files, copied with SHA-256 checks and described by their own manifest, are stored in the project’s evidence folder, which version control excludes, so they are not part of the frozen commit; they are engineering evidence, not part of the registered 615 runs. All identifiers are in Appendix A.

## 3.13. Method Limitations

The method abstracts each technique to one stochastic action with three exclusive outcomes; uses literature-informed simulation parameters for p_f and p_d and reward weights from a non-AD environment [13]; draws every research task from one synthetic graph with labeled augmentation edges; requires small task universes; prunes the learner’s candidates with a structural filter; has no convergence guarantee for C5 or T2; does not separate T2’s schedule from its budget; searches cut sets only up to two edges; analyzes in Automatic mode only same-domain pairs with Domain Admins targets under FULL_PROFILE; and trains only the planner’s representatives, whose results hold for their pairs. Section 5.8 discusses the effect of each limitation and Chapter 6 the work that would remove it.
