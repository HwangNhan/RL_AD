from common import body as _body, remap, apply, write

C = 'CHAPTER_2_DRAFT.md'


def body(name, heading):
    return remap(_body(name, heading))   # carried text: old section numbers -> new ones


snow = body(C, '### 2.1.1. Identity snowball attacks and attack graphs').split('\n\n')
assert len(snow) == 3
kerb = body(C, '### 2.1.4. Kerberoasting and its detection')
blood = body(C, '### 2.1.2. BloodHound and SharpHound')
synth = body(C, '### 2.1.3. Synthetic AD data')
blood = apply(blood, [('The defensive studies reviewed in Section 2.2 therefore', 'The studies reviewed in Sections 2.2.3 and 2.4 therefore')], 'blood')
shortest = body(C, '### 2.2.1. Shortest-path attackers')
react = body(C, '### 2.2.2. Attackers that react to failure and detection')
admin = body(C, '### 2.2.3. Administrator-in-the-loop remediation')
rl_ad = body(C, '### 2.3.1. Reinforcement learning on AD graphs')
rl_other = body(C, '### 2.3.2. Reinforcement learning in other security environments')
found = body(C, '## 2.4. Foundations: Reinforcement Learning and Exact Planning')
gap = body(C, '## 2.6. Research Gap')
summary = body(C, '## 2.7. Summary of the Literature Review')

react_paras = react.split('\n\n')
assert len(react_paras) == 2
found = apply(found, [
    ('Dijkstra gives the static fewest-hop plan used by BloodHound-style analysis.',
     'Dijkstra’s algorithm with unit edge lengths gives the fewest-hop plan used by BloodHound-style analysis; with other edge lengths, such as −ln p_s in [3], it gives other static plans.'),
    ('Q-learning gives a policy that is learned from simulated episodes, as an attacker without the model would have to learn it.',
     'Q-learning gives a policy that is learned from simulated episodes, without being given the transition probabilities.'),
], 'found')
gap = apply(gap, [
    ('RL-ADPath makes the attacker policy itself the object of study and reports, task by task, the gap between a model-free tabular policy and the exact optimum of the same model.',
     'RL-ADPath makes the attacker policy itself the object of study and reports, task by task, the gap between a tabular policy learned from sampled episodes and the exact optimum of the same model.'),
    ('In the 2022 MITRE ATT&CK Evaluation every participating product had visibility of the Kerberoasting step [25]. Per-step detection shares from the 2018 APT3 evaluation ranged from 0.0 to 0.75, depending on the defender\'s capability [26]. Detection therefore depends on the monitoring that is deployed. Results that depend on simulated probabilities therefore need sensitivity checks.',
     'In the 2022 MITRE ATT&CK Evaluation every participating product had visibility of the Kerberoasting step [25], and per-step detection shares from the 2018 APT3 evaluation ranged from 0.0 to 0.75, depending on the defender\'s capability [26]. These are measurements of products on emulated steps; they cannot be converted into a detection probability per AD edge. Results that depend on simulated probabilities therefore need sensitivity checks.')], 'gap')

CH2 = f'''# CHAPTER 2 - LITERATURE REVIEW

This chapter reviews the work on which RL-ADPath builds and against which its choices must be justified. It covers four themes:
- how AD privileges form attack paths;
- how SharpHound and BloodHound turn AD data into attack graphs;
- how reinforcement learning has been applied to attack paths;
- how choke points and remediation have been defined and computed.

A synthesis table, the research gap and the contributions follow. Only properties stated in the cited works are reported. Where the data of a study could not be verified for this review, the synthesis says so.

## 2.1. AD Security and Attack Paths

### 2.1.1. Identity snowball attacks and attack graphs

{snow[0]}

{snow[2]}

### 2.1.2. Kerberoasting and its detection

{kerb}

## 2.2. SharpHound, BloodHound and Attack-Graph Analysis

### 2.2.1. BloodHound and SharpHound

{blood}

### 2.2.2. Synthetic AD data

{synth}

### 2.2.3. Probabilistic attacker models

{react_paras[0]}

## 2.3. Reinforcement Learning for Attack-Path Analysis

### 2.3.1. Reinforcement learning on AD graphs

{react_paras[1]}

{rl_ad}

### 2.3.2. Reinforcement learning in other security environments

{rl_other}

### 2.3.3. Foundations: MDPs, dynamic programming, Q-learning and Dijkstra

{found}

**Relevance to the choices of this project.**
- **Tabular Q-learning, not a function approximator.** The reviewed AD studies approximate the attacker with neural networks, PPO or GNNs because their graphs are large [4], [6], [8], [18]. This project keeps tasks small enough for exact DP, so a tabular learner can be compared with the exact optimum of the same model. A function approximator would add approximation error that could not be separated from learning error.
- **Exact DP as reference, not as a competitor.** DP needs the full transition model and is feasible only for small task universes (Section 3.9.3). It is used to measure how much value the learned policy leaves unexploited, not as an alternative product.

## 2.4. Choke Points and Remediation

### 2.4.1. Cutting the attack graph

{snow[1]}

{shortest}

### 2.4.2. Administrator-in-the-loop remediation

{admin}

### 2.4.3. Choke points in this report

The reviewed studies use different notions of a critical edge. In [5] it is an edge blocked to lengthen shortest paths; in [3] and [18] it is an edge blocked to reduce the success probability of a modeled attacker; in [7] it is an edge removed by an administrator until the target is disconnected. In this report, a *verified choke point* is an action edge whose removal alone makes the target unreachable for the modeled attacker, proven on the full model (Section 3.10). Edges that a policy uses often, edges whose removal only lowers the attacker’s value, and sets of edges that are needed together are kept as separate categories.

## 2.5. Literature Synthesis

Table 2.1 compares the reviewed AD studies with RL-ADPath. "Not verified here" means that the data of the study could not be confirmed from the sources available for this review (the citation audit used the abstract only).

Table 2.1: Comparison of the reviewed Active Directory studies with RL-ADPath

| Work | Data | Attacker model | Method | Output for the defender | Limitation relevant to this project |
|---|---|---|---|---|---|
| Dunagan et al. [1] | An organization with several hundred thousand users and machines | Identity snowball over an attack graph | Machine learning, combinatorial optimization | Security-configuration changes | No stochastic failure or detection model |
| Guo et al. [5] | Not verified here | Shortest unblocked path (hops), random entry node | Fixed-parameter algorithms; GCN heuristic | Blocked edges under a budget | Attacker does not react to failure or detection |
| Guo et al. [3] | Synthetic graphs (DBCreator, ADSimulator) | Path with the maximum success rate (edge failure rates) | Tree-decomposition DP; RL-based anytime algorithm; kernelization and MIP | Blocked edges (pure and mixed strategies) | Static path; no detection outcome |
| Goel et al. [18] | Synthetic graphs (R500) | Adaptive policy with failure and detection; retries after a failure | NN-approximated DP; EDO | Diverse blocking plans | Approximated attacker value; simulated probabilities |
| Goel et al. [4] | Not verified here | As in [18] | NN-approximated DP; RL policy with critic; EDO | Diverse blocking plans | Simulated probabilities, U(0, 0.2) |
| Goel et al. [6] | Not verified here | PPO attacker on dynamic graphs (HasSession active with 50%) | RL-assisted EDO | Blocking plans for dynamic AD | Assumed session activity probability |
| Goel et al. [8] | Synthetic graph r500 | GNN-approximated DP | Co-evolution with EDO; FPT graph reduction | Blocking plans | Approximated attacker |
| Ngo et al. [7] | Synthetic graphs and the graph of a real organization | Attack paths proposed to an administrator | Exact, approximation and heuristic APR algorithms | Removed edges with few administrator interactions | Requires administrator interaction per round |
| RL-ADPath (this work) | One synthetic ADSynth graph; two small lab collections for illustration | Finite-horizon policy with failure, detection and STOP | Tabular Q-learning (C5, T2); exact DP reference; single-edge counterfactuals | Verified chokes, cut sets and bypass witnesses (no budget optimization) | Small task universes only; one graph; simulated probabilities |

{summary}

## 2.6. Research Gap

{gap}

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
4. **Verified remediation.** Every candidate edge is classified by exact single-edge counterfactual analysis into policy hotspots, high-impact edges and verified chokes, with minimal cut sets when no single edge suffices (gap 3). Simulated probabilities are tested with p_f/p_d and reward sensitivity checks (gap 4).
'''
write('CHAPTER_2_DRAFT.md', CH2)
