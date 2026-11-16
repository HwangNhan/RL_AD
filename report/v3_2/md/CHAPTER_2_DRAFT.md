# CHAPTER 2 - LITERATURE REVIEW

This chapter reviews the work on which RL-ADPath builds and against which its choices must be justified. It covers four themes:
- how AD privileges form attack paths;
- how SharpHound and BloodHound turn AD data into attack graphs;
- how reinforcement learning has been applied to attack paths;
- how choke points and remediation have been defined and computed.

A synthesis table, the research gap and the contributions follow. Only properties stated in the cited works are reported. Where the data of a study could not be verified for this review, the synthesis says so.

## 2.1. AD Security and Attack Paths

### 2.1.1. Identity snowball attacks and attack graphs

An Active Directory environment naturally describes an attack graph. Its nodes are computers, user accounts and security groups, and an edge from one node to another means that an attacker can gain access to the second node from the first through an existing access or a known exploit [3]. In an *identity snowball attack*, the attacker starts from a low-privilege account, for example one obtained through a phishing e-mail, and moves from node to node until reaching the highest-privilege account, Domain Admin [3], [18].

Zeng et al. survey attack-graph analysis more generally. They group the analysis methods into graph-based, Bayesian-network-based, Markov-model-based, cost-optimization and uncertainty-analysis methods [17]. RL-ADPath belongs to the Markov-model family: it describes the attacker as a Markov Decision Process and compares a learned policy with the exact dynamic-programming solution of the same process.

### 2.1.2. Kerberoasting and its detection

Kerberoasting is listed in MITRE ATT&CK as sub-technique T1558.003: a domain user requests service tickets for accounts that have a Service Principal Name and attacks them offline [16]. Kotlaba et al. show that the attack can be monitored through Windows event 4769, which is generated when a Kerberos service ticket is requested [23]. In a later study they report that signature-based detection of Kerberoasting often produces many false alerts. They evaluate anomaly-detection algorithms, One-Class SVM and Local Outlier Factor, on data from a real AD environment [24]. These studies show that some techniques are observable, but they do not provide general detection probabilities per technique. This is why failure and detection probabilities are literature-informed simulation parameters in RL-ADPath, not measured rates (Section 3.5.5).

## 2.2. SharpHound, BloodHound and Attack-Graph Analysis

### 2.2.1. BloodHound and SharpHound

BloodHound, published by SpecterOps [2], is described by Goel et al. as the most popular tool for investigating AD attack graphs [18]. Given an entry node, it generates a shortest attack path to Domain Admin, where the length of a path is its number of hops [3]. BloodHound uses Dijkstra’s algorithm for this purpose [18]. Its documentation defines the meaning of each edge type, such as GenericAll, WriteDacl, AdminTo, HasSession and MemberOf [14]. The data are collected by SharpHound, whose collection methods and required permissions are documented separately [15].

A shortest path in hops is a static summary: it does not say how likely each step is to succeed or to be detected. The studies reviewed in Sections 2.2.3 and 2.4 therefore add failure and detection probabilities to the edges and model an attacker that reacts to them.

### 2.2.2. Synthetic AD data

Real AD data are confidential, so most research uses synthetic graphs. Guo et al. evaluate on graphs produced by two open-source generators, DBCreator and ADSimulator [3]. Nguyen et al. note that these tools assign access control randomly and do not model the tier model that Microsoft recommends for separating objects by privilege. Their generator, ADSynth, models organizational and security design principles with metagraphs and adds misconfigurations through a random metagraph model. Its output is a JSON graph that can be loaded into BloodHound [11]. In the tier model described by ADSynth, Tier 0 holds the objects that control the whole AD system, Tier 1 holds enterprise servers, and regular users, groups and computers are placed from Tier 2 onwards. Credentials of a higher tier must not be exposed to lower-tier systems [11]. The research dataset of this project is an ADSynth graph (Section 3.3.2).

### 2.2.3. Probabilistic attacker models

Goel et al. model a more strategic attacker. Every edge has a detection probability, which ends the attack, and a failure probability, which does not. After a failure, the attacker may try another edge from any node it already controls [18]. Under this model the attacker’s problem is #P-hard, and so is the defender’s problem, even with a blocking budget of one. The attacker’s problem is a Markov Decision Process whose exact dynamic program has 3^|E| states, because each edge can be unattempted, failed or successful. The authors reduce it with non-splitting-path kernelization and approximate it with a neural network. The network then serves as the fitness function of an Evolutionary Diversity Optimisation (EDO) defender. On their synthetic R500 graph, the resulting defence is less than 1% away from the optimal defence [18].

## 2.3. Reinforcement Learning for Attack-Path Analysis

### 2.3.1. Reinforcement learning on AD graphs

The journal version adds a second approach. A reinforcement-learning policy solves the attacker’s problem directly, and its critic network assists the EDO defender [4]. The independent uniform draw of failure and detection probabilities from U(0, 0.2) used in this line of work is adopted by RL-ADPath (Section 3.5.5).

Goel et al. extend the Stackelberg setting to *dynamic* AD graphs, in which HasSession edges appear when users log in and disappear when their sessions end. In their model, each HasSession edge is active with a probability of 50% [6]. The attacker is trained with Proximal Policy Optimization (PPO). The defender uses reinforcement-learning-assisted EDO, with the attacker’s critic as its fitness function [6]. Their co-evolutionary follow-up models the attacker with a graph-neural-network approximation of the dynamic program, uses EDO for the defender and adds a fixed-parameter-tractable graph reduction. On the synthetic r500 graph, the reported result is within 0.1% of the optimum [8].

### 2.3.2. Reinforcement learning in other security environments

Terranova et al. study deep reinforcement learning for predicting cyber-attack paths and examine the formulation, generalization and evaluation of such agents [9]. They also discuss action masking. Masking can hinder learning when the validity of an action depends on the order in which nodes are discovered [9]. In RL-ADPath the complete action set of a task is known before training, so the mask is exact (Section 3.5.3).

Rigaki et al. introduce the NetSecGame environment and evaluate agents based on large language models in NetSecGame and in CyberBattleSim. In NetSecGame, the baselines include a tabular Q-learning agent [13]. NetSecGame gives a reward of −1 for every step, 100 for reaching the goal and −50 when the defender detects the agent [13]. RL-ADPath adopts these weights (Section 3.6) and tests its conclusions against other weights (Section 4.11).

### 2.3.3. Foundations: MDPs, dynamic programming, Q-learning and Dijkstra

A Markov Decision Process describes sequential decisions in which an action changes the state stochastically and yields a reward. When the model is known, dynamic programming computes optimal values and policies exactly [10]. Q-learning learns action values from sampled transitions without a model of the environment. It converges to the optimal action values when every state–action pair is tried repeatedly and the step sizes decrease appropriately [12]. Dijkstra’s algorithm finds a path of minimum total length between two given nodes of a graph whose branch lengths are given [19].

These three tools have different roles in RL-ADPath. Dijkstra’s algorithm with unit edge lengths gives the fewest-hop plan used by BloodHound-style analysis; with other edge lengths, such as −ln p_s in [3], it gives other static plans. Dynamic programming gives the exact optimum of the stochastic model, which is the reference that a learned policy cannot exceed. Q-learning gives a policy that is learned from simulated episodes, without being given the transition probabilities.

A static weighted path and an MDP policy differ in kind. A path, even one weighted by −ln p_s as in [3], fixes the sequence of actions in advance. A policy chooses the next action according to the current state, which includes the actions that have already succeeded or failed. It can therefore switch to another route after a failure or stop when the remaining risk is too high. Goel et al.’s attacker model has this property [18], and it is the property RL-ADPath measures. Section 4.5 compares the learned policy with the fixed fewest-hop plan on the registered tasks.

**Relevance to the choices of this project.**
- **Tabular Q-learning, not a function approximator.** The reviewed AD studies approximate the attacker with neural networks, PPO or GNNs because their graphs are large [4], [6], [8], [18]. This project keeps tasks small enough for exact DP, so a tabular learner can be compared with the exact optimum of the same model. A function approximator would add approximation error that could not be separated from learning error.
- **Exact DP as reference, not as a competitor.** DP needs the full transition model and is feasible only for small task universes (Section 3.9.4). It is used to measure how much value the learned policy leaves unexploited, not as an alternative product.

## 2.4. Choke Points and Remediation

### 2.4.1. Cutting the attack graph

Dunagan et al. introduced this view of enterprise identity. Their Heat-ray system combines machine learning, combinatorial optimization and attack graphs to manage security configuration. In an evaluation on an organization with several hundred thousand users and machines, it reduced by 96% the number of machines that could be used to launch a large-scale identity snowball attack [1]. Defensive work on AD graphs still builds on this idea of cutting the graph so that the attacker cannot reach Domain Admin [3], [18].

Guo et al. model AD defence as a Stackelberg game: the defender blocks a limited number of edges, and the attacker, whose entry node is chosen at random, then takes the shortest unblocked path to Domain Admin. The defender maximizes the expected length of that path [5]. The problem is W[1]-hard with respect to the defender’s budget, even when the maximum path length is constant. The authors give fixed-parameter algorithms for a small number of entry nodes, for small tree width and for a small number of splitting nodes, and turn the last one into a graph-convolutional-network heuristic for larger graphs [5].

A later model by Guo et al. gives every edge a failure rate. The attacker chooses the path with the maximum success rate from several entry nodes, and the defender minimizes that success rate with a budget of blocked edges [3]. The pure-strategy version reduces to shortest-path edge interdiction, which is NP-hard, and it remains NP-hard even when attack paths have constant length. The authors exploit the tree-likeness of AD graphs instead:
- a dynamic program on a tree decomposition for graphs with small tree width;
- a conversion of that dynamic program into a reinforcement-learning environment, which gives an anytime algorithm but loses the optimality guarantee;
- a kernelization based on *non-splitting paths*, paths on which every node has one outgoing edge, solved by mixed-integer programming.

Their algorithms scale to synthetic AD graphs with tens of thousands of nodes [3]. Because the success probability of a path is a product over its edges, they turn it into a sum by taking −ln(1 − f(e)) as the distance of an edge with failure rate f(e). The most likely path then becomes a shortest path [3].

### 2.4.2. Administrator-in-the-loop remediation

Ngo et al. address the practical side of removing cross-tier misconfigurations. In their Adaptive Path Removal problem, a wizard proposes an attack path in each round, and the IT administrator chooses one edge on it to remove. This continues until the target is disconnected from the source or a budget is exhausted, and the goal is to minimize the expected number of interactions with the administrator [7]. The problem is #P-hard. The authors propose an exact algorithm, an approximation algorithm and scalable heuristics, and test them on synthetic AD graphs and on the AD attack graph of a real organization [7].

### 2.4.3. Choke points in this report

The reviewed studies use different notions of a critical edge. In [5] it is an edge blocked to lengthen shortest paths; in [3] and [18] it is an edge blocked to reduce the success probability of a modeled attacker; in [7] it is an edge removed by an administrator until the target is disconnected. In this report, a *verified choke point* is an action edge whose removal alone makes the target unreachable for the modeled attacker, proven on the full model (Section 3.10). Edges that a policy uses often, edges whose removal only lowers the attacker’s value, and sets of edges that are needed together are kept as separate categories.

## 2.5. Literature Synthesis

Table 2.1 compares the reviewed AD studies with RL-ADPath. The data and attacker-model columns of [4], [5], [6] and [18] were checked against the model and experiment sections of their full texts.

Table 2.1: Comparison of the reviewed Active Directory studies with RL-ADPath

| Work | Data | Attacker model | Method | Output for the defender | Limitation relevant to this project |
|---|---|---|---|---|---|
| Dunagan et al. [1] | An organization with several hundred thousand users and machines | Identity snowball over an attack graph | Machine learning, combinatorial optimization | Security-configuration changes | No stochastic failure or detection model |
| Guo et al. [5] | One synthetic DBCreator graph, R2000 (5,997 nodes, 18,795 edges; AdminTo, MemberOf, HasSession), and its acyclic variant | Shortest attack path (hops) from an entry node drawn at random | Fixed-parameter algorithms; GCN heuristic | Blocked edges under a budget | Attacker does not react to failure or detection |
| Guo et al. [3] | Synthetic graphs (DBCreator, ADSimulator) | Path with the maximum success rate (edge failure rates) | Tree-decomposition DP; RL-based anytime algorithm; kernelization and MIP | Blocked edges (pure and mixed strategies) | Static path; no detection outcome |
| Goel et al. [18] | Synthetic DBCreator graphs (R500, R1000, R2000) | Adaptive policy with failure and detection; after an undetected failure it continues with other unattempted edges (the failed edge is not retried) | NN-approximated DP; EDO | Diverse blocking plans | Approximated attacker value; simulated probabilities |
| Goel et al. [4] | Synthetic DBCreator graphs R500 to R4000 (up to 12,001 nodes and 45,780 edges; HasSession, MemberOf, AdminTo) | As in [18] | NN-approximated DP; RL policy with critic; EDO | Diverse blocking plans | Simulated probabilities: independent U(0, 0.2) and correlated variants |
| Goel et al. [6] | Synthetic DBCreator graphs r1000, r2000, r4000 (AdminTo, HasSession, MemberOf) | PPO attacker on dynamic graphs (each HasSession edge active with probability 0.5); explores unattempted edges until detection or exhaustion | RL-assisted EDO | Blocking plans for dynamic AD | Assumed session activity probability |
| Goel et al. [8] | Synthetic graph r500 | GNN-approximated DP | Co-evolution with EDO; FPT graph reduction | Blocking plans | Approximated attacker |
| Ngo et al. [7] | Synthetic graphs and the graph of a real organization | Attack paths proposed to an administrator | Exact, approximation and heuristic APR algorithms | Removed edges with few administrator interactions | Requires administrator interaction per round |
| RL-ADPath (this work) | One synthetic ADSynth graph; three small lab collections for illustration | Finite-horizon policy with failure, detection and STOP | Tabular Q-learning (C5, T2); exact DP reference; single-edge counterfactuals | Verified chokes, cut sets and bypass witnesses (no budget optimization) | Small task universes only; one graph; simulated probabilities |

The literature moved from fewest-hop path enumeration [2], [3] to probabilistic attacker models with failure and detection [18], and from exact algorithms on special graph structures [3], [5] to learned and evolutionary methods that scale to larger synthetic graphs [4], [6], [8]. The attacker and defender problems are NP-hard, W[1]-hard or #P-hard in these models [3], [5], [18], so exact solutions are possible only for small graphs or under structural parameters. The evaluations reviewed here rely mainly on synthetic graphs [3], [11], [18]; Ngo et al. also use the AD graph of a real organization [7]. Detection probabilities are modelling assumptions [4], [18].

## 2.6. Research Gap

The reviewed studies leave four questions open for RL-ADPath.

1. **How close does a learned attacker come to the optimum?** In the defender studies, the attacker model is a means to evaluate and optimize defences: the attacker’s behavior is assumed (shortest path [5], maximum success-rate path [3]) or its optimal policy is approximated [4], [6], [8], [18]. RL-ADPath makes the attacker policy itself the object of study and reports, task by task, the gap between a tabular policy learned from sampled episodes and the exact optimum of the same model.
2. **When does adaptivity matter?** A policy that re-plans after a failure should help only when a task offers alternative routes. RL-ADPath therefore measures the difference to a fixed fewest-hop plan separately for single-route and multi-route task profiles.
3. **Which edges are provably necessary?** Blocking studies return sets of edges that reduce the attacker’s chance [3], [5], [18]. A ranking derived from a learned policy, such as how often the policy uses an edge, is a different kind of output: it describes behavior, not necessity. Before acting on such a ranking, a defender needs to know which edges alone make the target unreachable when removed.
4. **How should uncertain detection be handled?** Detection is observable for some techniques [23], [24], but per-technique probabilities are not established. Public evaluations of commercial detection products measure whether a product sees an emulated step, not a probability per AD edge. In the 2022 MITRE ATT&CK Evaluation every participating product had visibility of the Kerberoasting step [25], and per-step detection shares from the 2018 APT3 evaluation ranged from 0.0 to 0.75, depending on the defender's capability [26]. These are measurements of products on emulated steps; they cannot be converted into a detection probability per AD edge. Results that depend on simulated probabilities therefore need sensitivity checks.

Gap 4 shapes the model of RQ1, gaps 1 and 2 motivate RQ2, and gap 3 motivates RQ3 (Section 1.4).

## 2.7. Contributions

Building on these gaps, this research makes four contributions. None of them claims to be the first application of RL to AD; the reviewed studies already apply RL to AD attack graphs [3], [4], [6].

1. **Detection-aware MDP formulation.** A finite-horizon, action-masked MDP over SharpHound-format AD data, with:
   - twelve action types;
   - stochastic success, failure and detection outcomes;
   - a voluntary STOP action;
   - a reward that penalizes steps and detection [13], [18].

   A policy can therefore trade attack progress against detection risk.
2. **Exact evaluation instead of approximation.** Each task is kept small through a conservative goal slice, a fixed horizon and an operational resource gate, so that every policy and the optimum are computed exactly by dynamic programming [10]. The learned policy is measured against the exact optimum of the same model (gap 1).
3. **Structure-dependent comparison.** Two Q-learning configurations are compared with the fixed unit-cost shortest-path baseline, a re-planning shortest-path planner, a one-step greedy policy and the optimum. The comparison runs on the same 615 task identities, separately for single-route and multi-route task profiles, with task-level tests and multiple-comparison correction [21] (gap 2).
4. **Verified remediation.** Every candidate edge is classified by exact single-edge counterfactual analysis into policy hotspots, high-impact edges and verified chokes (incomplete checks are reported as inconclusive), with minimal cut sets when no single edge suffices (gap 3). An automatic overview applies the same structural verification to every in-scope pair of a snapshot and states its coverage. Simulated probabilities are tested with p_f/p_d and reward sensitivity checks (gap 4).
