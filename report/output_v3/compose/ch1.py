from common import write

CH1 = '''# CHAPTER 1 - INTRODUCTION

## 1.1. Background

Microsoft Active Directory (AD) forms the identity and access management backbone of corporate IT infrastructure, controlling user authentication, authorization and administrative permissions across enterprise networks [1]. Microsoft recommends a tier model that separates objects by privilege: Tier 0 contains the objects that control the whole AD system, Tier 1 contains enterprise servers, and regular users, groups and computers are placed from Tier 2 onwards. Credentials of a higher tier must not be exposed to lower-tier systems [11].

Real AD environments accumulate security exceptions and cross-tier misconfigurations over time [7]. Routine operational activities introduce cross-tier misconfiguration edges [6], [7]:
- Domain Admins logging into workstations for troubleshooting;
- misconfigured Group Policy Objects (GPOs);
- over-privileged Access Control Lists (ACLs);
- unmonitored service-account permissions.

**How an attack path forms.** An AD attack path is a chain of such relations in which each step gives the attacker a new privilege that enables the next step. BloodHound describes the relations as typed, directed edges between users, groups, computers, GPOs and organizational units [2], [14]. Examples are:
- GenericAll or WriteDacl on an object;
- membership of a group (MemberOf);
- local administrator rights on a computer (AdminTo);
- a logged-on session of a privileged user (HasSession).

A typical *identity snowball attack* starts from a low-privileged account, for example one obtained through phishing [1], [3]. The attacker reuses the privileges and credentials that each step exposes, and continues until it controls a member of Domain Admins [4], [6].

## 1.2. Problem Statement

To defend against identity snowball attacks, security teams use enumeration tools such as SharpHound and BloodHound to map AD environments into directed attack graphs [2]. BloodHound makes attack paths easy to find, but its path search uses shortest paths measured by the number of hops [4], [18]. This view has three limitations.

1. **Adversarial trade-offs are not represented.** An attacker does not choose a path by hop count alone. The ease of a technique and the risk of triggering an alert also matter [4]. A short path through a closely monitored technique can be less attractive than a longer path through less monitored steps.
2. **The view is a snapshot.** Real AD graphs change as users sign in and out, which creates and removes HasSession edges. Fixes derived from one snapshot can become obsolete as session states change [6].
3. **Prioritization is difficult.** Enterprise AD graphs can involve tens of thousands of nodes [3], and a graph collected from a real organization with 125,444 nodes and 1,195,432 edges has been reported [7]. Long finding lists do not say which edges are *necessary* for reaching the target. Removing those edges would be the most direct remediation [7].

## 1.3. Research Objectives

### 1.3.1. General objective

The general objective is to develop and evaluate a Reinforcement Learning (RL) framework that models a detection-aware, sequential attacker in a stochastic model of Active Directory. The framework is used for two purposes:
- to predict which attack path such an attacker takes *within that model*;
- to identify security choke points that are verified by exact analysis rather than inferred from how often an edge is used.

### 1.3.2. Specific objectives

1. Formulate AD attack-path discovery as a sequential decision problem under a Markov Decision Process (MDP) framework [10]:
   - states correspond to the privileges accumulated so far;
   - actions correspond to modeled exploitation techniques mapped to MITRE ATT&CK [16];
   - an action mask admits only the actions whose preconditions hold for the principals already controlled.
2. Construct a detection-aware transition and reward model:
   - every action can succeed, fail or be detected;
   - there is a step cost, a goal reward and a detection penalty, following the NetSecGame design [13];
   - failure and detection probabilities are simulated following the attacker model of Goel et al. [18].
3. Train tabular Q-learning attackers in this model and evaluate them exactly against:
   - the dynamic-programming optimum;
   - a fixed unit-cost shortest-path baseline;
   - a shortest-path planner that re-plans after a failure;
   - a one-step greedy policy.
4. Identify security choke points by exact single-edge counterfactual (reachability) analysis, separate them from frequently used edges, and report minimal cut sets where no single choke point exists.

## 1.4. Research Questions

The study asks four research questions. Table 1.?q links each question to its operational measure and to the evidence that answers it.

Table 1.?q: Research questions and their operational measures

| RQ | Question | Operational measure | Evidence |
|---|---|---|---|
| RQ1 | Can an AD snapshot be formulated as a finite-horizon MDP whose transitions and rewards are explicit, reproducible and checkable? | MDP components in the implementation; manifest digest; exact evaluator; Q ≤ DP invariant | Implementation, integrity checks, full re-run (Section 4.4) |
| RQ2 | Does a tabular Q-learning attacker obtain a higher expected return than the fixed unit-cost shortest-path baseline under the same model and horizon? | Expected return, P(goal), P(detected) of C5 and T2 against Dijkstra, Topology Greedy and DP; task-level tests | Original C5 study (Section 4.5); paired evaluation of T2 on the same identities (Section 4.6) |
| RQ3 | How close is the learned policy to the exact optimum, and how much does it vary across training seeds? | DP − Q, seed standard deviation, unseen-state fallback rate | C5 and T2 on the 615 identities; development rounds (Section 4.7) |
| RQ4 | Which edges are verified security choke points, and how do they differ from frequently used (hotspot) edges? | Single-edge counterfactual: reachability within H = 8, ΔV, ΔP(goal), full-model proof; minimal cut sets | Verification on the 41 registered tasks (Section 4.9); Demos (Section 4.12) |

**The questions are answered inside the model.** "Predicting an attack path" means computing the path or policy that a modeled attacker would follow under the stated MDP, probabilities and reward. The project has no observations of real attackers, so it makes no claim about how real attackers behave in a production network.

## 1.5. Significance of the Study

The study connects graph-based AD analysis with sequential decision-making. Instead of a fixed hop-count path, it models an attacker that can try another branch after a failed step and can stop when the remaining detection risk is too high. It then measures exactly how close a learned policy comes to the optimum of the same model [10], [12]. This gives a quantitative answer to a question that a single shortest path cannot answer: how much an adaptive attacker gains from alternative routes in a given task.

The framework also separates frequently used edges from edges that are provably necessary for reaching Domain Admins. Administrators can therefore focus remediation on verified choke points and minimal cut sets, each with an exact estimate of its effect inside the model, instead of relying on edge-frequency rankings alone [3], [5].

## 1.6. Scope and Limitations

### 1.6.1. Research scope

- **AD graph modeling.** The model is built from SharpHound-format JSON collections: users, groups, computers, ACLs, sessions, GPOs and their links [2], [14], [15]. It covers ACL abuse, AdminTo, HasSession, Kerberoasting and GPO abuse. MemberOf is treated as a supporting relation, not as an action.
- **Data.** The research dataset is one synthetic graph generated with ADSynth [11] (ADSynth V2). Two small SharpHound collections from the team's controlled lab (Demo1 and Demo2) illustrate the application. They are lab data, not enterprise data.
- **Methods.** Tabular Q-learning in two configurations (C5 and T2 Staged) under an action-masked finite-horizon MDP, compared with the following methods:
  - exact dynamic programming;
  - the fixed unit-cost shortest-path baseline;
  - Topology Greedy;
  - Myopic Greedy.
- **Verification.** Candidate remediation edges are verified by exact counterfactual proofs, independently of the learned policy [10], [12].
- **Safety.** All training and evaluation run offline on a mathematical model of the collected data. Nothing interacts with live domain controllers or production machines.

### 1.6.2. Research limitations

- **Simplified techniques.** Each technique is abstracted to one stochastic action with three outcomes.
- **Simulated probabilities.** The failure and detection probabilities are drawn from the simulation setting of [18]. They are not measured rates.
- **One graph.** The research results come from one synthetic graph, without a fresh external holdout.
- **Small tasks.** Tabular learning and exact DP restrict the analysis to small task universes.
- **Static snapshot.** The model analyzes one snapshot and does not represent session changes over time [6].

Section 5.8 discusses the resulting threats to validity.

## 1.7. Thesis Structure

Table 1.?s summarizes the remaining chapters.

Table 1.?s: Thesis structure and chapter content

| Chapter | Content |
|---|---|
| 2. Literature Review | AD security and attack paths; SharpHound, BloodHound and attack-graph analysis; RL for attack-path analysis; choke points and remediation; synthesis, research gap and contributions |
| 3. Research Methodology | Research design; architecture; data collection and dataset construction; AD action modeling; MDP and reward; Q-learning with C5 and T2; baselines and exact DP; task selection; choke-point verification; experimental protocol; implementation and reproducibility; method limitations |
| 4. Experiments and Results | Environment; dataset and task statistics; validation; the original C5 study; the paired T2 evaluation; training diagnostics; statistical, choke-point, remediation and sensitivity results; Demo and system validation |
| 5. Discussion | Fulfillment of objectives; answers to the research questions; interpretation; the role of RL; choke-point interpretation; related work; implications; threats to validity; lessons learned |
| 6. Conclusion and Future Work | Summary, findings and contributions, remaining limitations, prioritized future work |
| References and Appendices | Academic references; reproducibility record (Appendix A); development rounds and gates (Appendix B); per-task results of C5 and T2 (Appendix C); testing and Demo evidence (Appendix D) |
'''

write('CHAPTER_1_DRAFT.md', CH1)
