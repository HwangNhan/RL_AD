# CHAPTER 1 - INTRODUCTION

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

These limitations lead to the three research questions of Section 1.4. The first concerns the model: whether a snapshot can be turned into an explicit and reproducible decision model in which failure, detection and stopping are represented. The second concerns the attacker: how a learned sequential policy compares with shortest-path views and with the exact optimum of the same model. The third concerns the defender: which edges are provably necessary, and how an analysis that covers many entry points can state its coverage and keep necessary edges apart from frequently used or bypassable ones.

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
   - failure and detection probabilities are literature-informed simulation parameters, drawn following the attacker model of Goel et al. [18]; they are not measured rates.
3. Train tabular Q-learning attackers in this model and evaluate them exactly against:
   - the dynamic-programming optimum;
   - a fixed unit-cost shortest-path baseline;
   - a shortest-path planner that re-plans after a failure;
   - a one-step greedy policy.
4. Identify security choke points by exact single-edge counterfactual (reachability) analysis with full-model proofs, separate them from frequently used (hotspot) and bypassable high-impact edges, and report minimal cut sets where no single choke point exists.
5. Provide a coverage-aware automatic analysis that structurally verifies every in-scope (entry, Domain Admins) pair of a snapshot, states its coverage, and derives representative pairs for per-pair deep analysis from structural evidence only.

## 1.4. Research Questions

The study asks three research questions. Table 1.?q links each question to its operational measure and to the evidence that answers it.

- **RQ1.** Can an Active Directory snapshot be transformed into an explicit, reproducible finite-horizon Markov Decision Process for attack-path analysis?
- **RQ2.** How does tabular Q-learning compare with shortest-path baselines and the exact dynamic-programming optimum under the same model, reward and horizon?
- **RQ3.** Which modeled action edges are verified security choke points, and how can a coverage-aware automatic analysis distinguish them from policy hotspots and bypassable high-impact edges?

Table 1.?q: Research questions and their operational measures

| RQ | Operational measure | Evidence |
|---|---|---|
| RQ1 | MDP components in the implementation (state, action mask, STOP, H = 8, transition model, C5 Frozen reward); dataset, manifest and model digests; exact evaluator; Q ≤ DP invariant; byte-identical re-execution | Chapter 3 (Sections 3.3–3.6 and 3.12); validation and reproduction (Sections 4.3–4.4) |
| RQ2 | Expected return, P(goal) and P(detected) of C5 and T2 against Dijkstra, Topology Greedy and DP; DP − Q; seed standard deviation; task-level tests with Holm correction | Original C5 study (Sections 4.5 and 4.8.1–4.8.2); paired T2 evaluation (Sections 4.6 and 4.8.3); diagnostics (Section 4.7); sensitivity (Section 4.11) |
| RQ3 | Single-edge counterfactual reachability within H = 8 with full-model proof; ΔV and ΔP(goal); minimal two-edge cut sets; occupancy of each policy; overview coverage and distinct affected pairs | Verification on the 41 registered tasks (Sections 4.9–4.10); automatic analysis and deep analyses of the lab collections (Section 4.12) |

**The questions are answered inside the model.** "Predicting an attack path" means computing the path or policy that a modeled attacker would follow under the stated MDP, probabilities and reward. The project has no observations of real attackers, so it makes no claim about how real attackers behave in a production network.

## 1.5. Significance and Contributions

The study connects graph-based AD analysis with sequential decision-making. Instead of a fixed hop-count path, it models an attacker that can try another branch after a failed step and can stop when the remaining detection risk is too high. It then measures exactly how close a learned policy comes to the optimum of the same model [10], [12]. This gives a quantitative answer to a question that a single shortest path cannot answer: how much an adaptive attacker gains from alternative routes in a given task.

The framework also separates frequently used edges from edges that are provably necessary for reaching Domain Admins. Administrators can therefore focus remediation on verified choke points and minimal cut sets, each with an exact estimate of its effect inside the model, instead of relying on edge-frequency rankings alone [3], [5].

The study makes four contributions. None of them claims to be the first application of RL to AD; the reviewed studies already apply RL to AD attack graphs [3], [4], [6].
1. **Detection-aware MDP formulation.** A finite-horizon, action-masked MDP over SharpHound-format AD data with twelve action types, stochastic success, failure and detection outcomes, a voluntary STOP and a reward that penalizes steps and detection [13], [18] (RQ1).
2. **Exact evaluation instead of approximation.** Task universes are kept small by a conservative goal slice, a fixed horizon and a resource gate, so every policy and the optimum are computed exactly by dynamic programming [10] (RQ2).
3. **Structure-dependent comparison.** Two Q-learning configurations are compared with a fixed and a re-planning shortest-path baseline, a one-step policy and the optimum on the same 615 task identities, with task-level tests and multiple-comparison correction [21] (RQ2).
4. **Verified remediation with stated coverage.** Every candidate edge is classified by exact counterfactual analysis into hotspots, high-impact edges and verified chokes, with minimal cut sets where no single edge suffices, and an automatic overview applies the structural verification to every in-scope pair of a snapshot and states its coverage (RQ3).

## 1.6. Scope and Limitations

### 1.6.1. Research scope

- **AD graph modeling.** The model is built from SharpHound-format JSON collections: users, groups, computers, ACLs, sessions, GPOs and their links [2], [14], [15]. It covers ACL abuse, AdminTo, HasSession, Kerberoasting and GPO abuse. MemberOf is treated as a supporting relation, not as an action.
- **Data.** The research dataset is one synthetic graph generated with ADSynth [11] (ADSynth V2). Three small SharpHound collections from the team's controlled lab (Demo1, Demo2 and Demo3) illustrate the application and its automatic analysis. They are lab data, not enterprise data.
- **Methods.** Tabular Q-learning in two configurations (C5 and T2 Staged) under an action-masked finite-horizon MDP, compared with the following methods:
  - exact dynamic programming;
  - the fixed unit-cost shortest-path baseline;
  - Topology Greedy;
  - Myopic Greedy.
- **Verification.** Candidate remediation edges are verified by exact counterfactual proofs, independently of the learned policy [10], [12]. In Automatic mode, every in-scope pair of an uploaded snapshot is verified structurally before any training.
- **Safety.** All training and evaluation run offline on a mathematical model of the collected data. Nothing interacts with live domain controllers or production machines.

### 1.6.2. Research limitations

- **Simplified techniques.** Each technique is abstracted to one stochastic action with three outcomes.
- **Simulated probabilities.** The failure and detection probabilities are literature-informed simulation parameters drawn from the setting of [18]. They are not measured rates.
- **One graph.** The research results come from one synthetic graph, without a fresh external holdout.
- **Small tasks.** Tabular learning and exact DP restrict the analysis to small task universes.
- **Static snapshot.** The model analyzes one snapshot and does not represent session changes over time [6].

Section 5.7 discusses the resulting threats to validity.

## 1.7. Thesis Structure

Table 1.?s summarizes the remaining chapters.

Table 1.?s: Thesis structure and chapter content

| Chapter | Content |
|---|---|
| 2. Literature Review | AD attack graphs and BloodHound; attack-path finding and baselines; RL for attack-path analysis; choke points, edge blocking and remediation; synthesis and research gap |
| 3. Research Methodology | Research design and evidence layers; system architecture; data collection and dataset construction; AD action modeling; MDP and reward; tabular Q-learning with C5 and T2; baselines and the exact reference; task survey and automatic analysis; choke-point verification; experimental protocol and statistics; implementation and reproducibility; method limitations |
| 4. Experiments and Results | Environment; dataset and task statistics; validation and reproduction; the original C5 study; the paired T2 evaluation; training diagnostics; statistical, choke-point, remediation and sensitivity results; engineering Demo, including the automatic analysis of Demo3; summary by research question |
| 5. Discussion | Fulfillment of objectives; discussion of RQ1, RQ2 and RQ3; comparison with previous studies; practical implications; threats to validity; limitations with their future work |
| 6. Conclusion and Future Work | Answers to RQ1–RQ3; main contributions; prioritized future work; final conclusion |
| References and Appendices | Academic references; code freeze, contracts, reproduction and the technical architecture overview (Appendix A); policy development history (Appendix B); detailed statistical results (Appendix C); choke and remediation details (Appendix D); Demo3 provenance (Appendix E) |
