"""Corrections of the Abstract and Chapters 1-2 so that they describe the implemented system (applied to the Full Draft
only; the original report file is never modified). Citation style of Chapters 1-2 is kept: "[a, b]".

PARA_REPLACE: paragraphs whose ORIGINAL text starts with the key are replaced completely.
SUBS: in-sentence replacements.
INSERT_AFTER: new paragraphs (same formatting as the anchor paragraph) inserted after the anchor.
"""

PARA_REPLACE = {
    # 1.6: Chapter 2 bullet (Chapter 2 is rewritten from CHAPTER_2_DRAFT.md)
    '• CHAPTER 2. LITERATURE REVIEW: Synthesizes':
        '• CHAPTER 2. LITERATURE REVIEW: Reviews Active Directory attack graphs and their data, edge-blocking defences '
        'against shortest-path and probabilistic attackers, learning attackers, and the reinforcement-learning and '
        'exact-planning foundations; compares the reviewed studies with RL-ADPath and derives the research gaps and '
        'contributions.',
    # Abstract, second paragraph (the FPT template asks for no references in the abstract)
    'Microsoft Active Directory (AD) is the default identity':
        'Active Directory (AD) controls identities and privileges in many enterprise Windows networks, and '
        'misconfigured permissions, group memberships, sessions, Kerberos service accounts and Group Policy links can '
        'form chains that lead from an ordinary account to Domain Admins. Graph tools such as BloodHound find these '
        'chains as fewest-hop paths. A fewest-hop path does not describe an attacker whose steps can fail or be '
        'detected and who can re-plan or stop, and the edges that appear on many paths are not necessarily the edges '
        'whose removal cuts the attacker off. This project studies both questions in an explicit model.',
    'This research addresses this fundamental gap by formulating AD attack path discovery':
        'RL-ADPath turns SharpHound-format AD data into a finite-horizon Markov Decision Process with twelve '
        'privilege-escalation action types, a horizon of eight actions, a voluntary stop action and three exclusive '
        'outcomes per attempt: success, undetected failure and detection, which ends the episode. The failure and '
        'detection probabilities are simulated, not measured. Tabular Q-learning attackers are compared under exact '
        'evaluation with a fixed unit-cost shortest-path baseline (Dijkstra, execution stopping after the first '
        'failure), a re-planning shortest-path planner, a one-step greedy policy and the exact dynamic-programming '
        'optimum. Independently of the learned policy, an edge is reported as a verified choke point only when '
        'removing it alone provably makes Domain Admins unreachable in the model. The study uses 41 tasks of one '
        'synthetic ADSynth graph, each with three probability manifests and five seeds (615 runs, analyzed at the task '
        'level). In the original pre-registered study, the C5 configuration exceeded Dijkstra on the multi-route '
        'profiles (mean gain 10.6 to 15.4), with Holm-adjusted p = 0.0078 on ACL and MIXED in a test added after the '
        'plan, did not exceed it on single-chain Kerberos tasks, was not significantly better than the stronger of '
        'the two shortest-path baselines, and stayed 1.15 below the optimum on average. A staged configuration '
        '(T2), developed afterwards with four times the training budget and evaluated on the same 615 identities under '
        'a plan fixed before its runs, stayed 0.19 below the optimum, matched it on 19 of 41 tasks and was '
        'significantly better than both baselines on ACL, GPO and MIXED; schedule and budget are not separated, and '
        'the evaluation is not an external holdout. Sensitivity checks of C5 left the sign of its advantage over '
        'Dijkstra unchanged on the multi-route profiles. The verification proved 67 per-task choke points on 14 '
        'distinct edges and 18 minimal two-edge cut sets. All results hold within the model and one synthetic graph; '
        'a real-world holdout remains future work.',
    # 1.3 general objective
    'The primary objective of this research is to develop and evaluate':
        'The primary objective of this research is to develop and evaluate a Reinforcement Learning (RL) framework '
        'that models a detection-aware, sequential attacker in a stochastic model of Active Directory, in order to '
        'predict attack paths and to identify security choke points that are verified by exact analysis rather than '
        'inferred from how often an edge is used.',
    # 1.3 objective 2
    '2. Construct a stealth-aware reward function':
        '2. Construct a detection-aware transition and reward model in which every action can succeed, fail or be '
        'detected, with a step cost, a goal reward and a detection penalty following the NetSecGame design and '
        'simulated failure and detection probabilities following the attacker model of Goel et al. [13, 18].',
    # 1.3 objectives 3-4
    '3. Implement Fixed-Parameter Tractable (FPT) graph kernelization':
        '3. Train a tabular Q-learning attacker in this model and evaluate it exactly against the dynamic-programming '
        'optimum, shortest-path planners that do or do not re-plan after a failure, and a one-step greedy policy.',
    '4. Integrate the trained RL attacker policy with Evolutionary Diversity Optimization (EDO)':
        '4. Identify security choke points by exact single-edge counterfactual (reachability) analysis, separate them '
        'from frequently used edges, and report minimal cut sets where no single choke point exists.',
    # 1.4
    'This study bridges the gap between theoretical graph algorithms':
        'This study connects graph-based AD analysis with sequential decision-making. Instead of a fixed hop-count '
        'path, it models an attacker that can re-plan after a failed step and can abandon an attempt when the '
        'detection risk is too high, and it measures how close such a learned policy comes to the exact optimum of '
        'the same model [10, 12].',
    'Furthermore, by identifying security choke points':
        'Furthermore, the framework separates frequently used edges from edges that are provably necessary for '
        'reaching Domain Admin. Administrators can therefore focus remediation on verified choke points and minimal '
        'cut sets, each accompanied by an exact estimate of its effect on the attacker\'s success probability, '
        'instead of relying on edge-frequency rankings alone [3, 5].',
    # 1.5
    '• Active Directory graph modeling using standard relationship categories':
        '• Active Directory graph modeling from SharpHound-format JSON collections (users, groups, computers, ACLs, '
        'sessions, GPOs and their links), covering ACL abuse, AdminTo, HasSession, Kerberoasting and GPO abuse, with '
        'MemberOf treated as a supporting relation rather than an action [2, 14]. The research dataset is a synthetic '
        'ADSynth graph [11]; two small SharpHound-format datasets collected in the team\'s lab illustrate the application.',
    '• Algorithm evaluation covering value-based and policy-based RL algorithms':
        '• Algorithm evaluation focused on Tabular Q-learning under an action-masked finite-horizon MDP, benchmarked '
        'against exact Dynamic Programming and shortest-path baselines, with candidate remediation verified via exact '
        'counterfactual proofs [10, 12].',
    '• Safety-by-design training:':
        '• Safety-by-design analysis: all training and evaluation run offline on a mathematical model of the '
        'collected data (Python, NetworkX), with no interaction with live domain controllers or production machines.',
    'Limitations include relying on graph abstractions':
        'Limitations include the abstraction of each technique into a single stochastic action, simulated rather than '
        'measured failure and detection probabilities, a single synthetic research graph without a fresh real-world '
        'holdout, and a tabular method whose state space restricts the analysis to small task universes [10, 18].',
    # 1.6
    '• REFERENCES: Provides complete bibliographic citations':
        '• REFERENCES and APPENDICES: The academic references [1]–[26], followed by Appendix A (reproducibility '
        'record) and Appendix B (supplementary development results).',
    # 2.3 contributions
    '1. Stealth-Aware MDP Formulation:':
        '1. Detection-Aware MDP Formulation: We design a finite-horizon, action-masked MDP over SharpHound-format AD '
        'data with twelve action types, stochastic success, failure and detection outcomes, a voluntary stop action '
        'and a reward that penalises steps and detection [13, 18]. This lets a policy trade attack progress against '
        'detection risk.',
    '2. Integrated FPT/NSP Kernelization:':
        '2. Exact Evaluation Instead of Approximation: Rather than compressing the graph by kernelization, we keep each '
        'task small through a conservative goal slice, a fixed horizon and an operational resource gate, so that every '
        'policy and the optimum can be computed exactly by dynamic programming [10]. The learned policy is therefore '
        'measured against the true optimum of the same model.',
    '3. Choke-Point Identification via RL + EDO:':
        '3. Positioning relative to EDO-based hardening: Unlike Goel et al. [4, 8], which optimise edge blocking via '
        'evolutionary diversity algorithms, RL-ADPath focuses on learning the attacker\'s sequential decision policy '
        'under detection risk using tabular Q-learning and validating remediation edges through exact '
        'counterfactual proofs.',
    '4. Quantitative Security Posture Benchmarking:':
        '4. Quantitative Benchmarking with Verified Remediation: We compare the learned policy with a fixed Dijkstra '
        'plan, a re-planning shortest-path planner, a one-step greedy policy and the exact optimum in a registered 615-run '
        'study, report the differences '
        'at the task level with multiple-comparison correction [21], and verify every proposed remediation edge by '
        'exact counterfactual analysis instead of assuming that RL-targeted blocking is superior [3, 5].',
}

SUBS = [
    ("In a clean, ideal state, AD adheres to a strict multi-tier administration model (e.g., Tier 0 for Domain Controllers and Domain Admins, Tier 1 for enterprise servers, and Tier 2 for workstations) [2, 3]. Under best practices, administrative credentials and privileges flow only 'downstream' to prevent lower-tier compromises from escalating into higher-tier control.",
     'Microsoft recommends a tier model that separates objects by privilege: Tier 0 contains the objects that control the whole AD system, Tier 1 contains enterprise servers, and regular users, groups and computers are placed from Tier 2 onwards. Credentials of a higher tier must not be exposed to lower-tier systems [11].'),
    ('an adversary harvest cached credentials,', 'an adversary harvests cached credentials,'),
    ('While BloodHound revolutionized attack graph visualization, its decision engine relies heavily on',
     'BloodHound makes attack paths easy to find, but its path search relies on'),
    ("However, real-world enterprise AD environments inevitably undergo 'insecure drift' [3].",
     'However, real-world enterprise AD environments accumulate security exceptions and cross-tier misconfigurations over time [7].'),
    ('introduce cross-tier misconfiguration edges [2, 4].',
     'introduce cross-tier misconfiguration edges [6, 7].'),
    ("'identity snowball attacks' [1, 5].",
     "'identity snowball attacks' [1]."),
    ('to measure path length strictly by the number of hops [5, 7].',
     'to measure path length strictly by the number of hops [4, 18].'),
    ('(the risk of triggering SOC alerts) [8].',
     '(the risk of triggering SOC alerts) [4].'),
    ('A 2-hop path that triggers immediate EDR/SIEM detection (e.g., loud DCSync or ticket forging) is far less desirable to a stealthy attacker than a 4-hop path utilizing silent token manipulation or legitimate administrative session hijacking [6, 9].',
     'For example, a short path through a closely monitored technique can be less attractive to a careful attacker than a longer path through less monitored steps.'),
    ('producing fixes that quickly become obsolete as session states fluctuate [5, 8].',
     'producing fixes that can become obsolete as session states change [6].'),
    ('Enterprise AD graphs routinely contain tens of thousands of nodes and hundreds of thousands of edges, yielding thousands of redundant shortest paths [2, 4].',
     'Enterprise AD graphs can involve tens of thousands of nodes [3], and a graph collected from a real organization with 125,444 nodes and 1,195,432 edges has been reported [7].'),
    ('in overall network vulnerability [4, 7].',
     'in overall network vulnerability [7].'),
    ('which measures distance purely by hop count [2, 5].',
     'which measures distance purely by hop count [4, 18].'),
    (' Subsequent industrial tools like GoodHound and PlumHound similarly prioritize vulnerabilities by counting how many shortest paths traverse a given edge, inheriting the same limitations regarding static, hop-centric assumptions [3, 7].',
     ''),
    ("Goel et al. developed Graph Neural Network (GNN)-approximated Dynamic Programming (GNNDP) and Deep Q-Networks (DQN) to approximate the attacker's value function [4, 6].",
     "Goel et al. approximated the attacker's dynamic program with a neural network and trained reinforcement-learning attackers with Proximal Policy Optimization (PPO) [4, 6], and later proposed a Graph Neural Network-approximated dynamic program (GNNDP) [8]."),
    ('during training [9, 10].',
     'during training [9].'),
    ('proposed adaptive human-in-the-loop models (such as Adaptive Path Removal - APR and Feature-based Adaptive Connectivity Testing - F-ACT) to incorporate IT administrator feedback into edge removal workflows, using RL to minimize manual review queries [7, 8].',
     'proposed the Adaptive Path Removal (APR) model, which incorporates IT administrator feedback into edge removal workflows and minimizes the number of manual review steps [7].'),
    ('is #P-hard [4, 6].',
     'is #P-hard [4, 18].'),
    ('and transient user session dynamics [2, 5, 9].',
     'and transient user session dynamics [4, 6, 18].'),
    ('foundational tools such as BloodHound, SharpHound, Neo4j, CyberBattleSim, and Gymnasium, which made the rigorous '
     'experimental evaluation of this study possible.',
     'foundational tools and data such as BloodHound, SharpHound, ADSynth and NetworkX, which made the experimental '
     'evaluation of this study possible.'),
    ('actions correspond to MITRE ATT&CK exploitation techniques [8, 10].',
     'actions correspond to MITRE ATT&CK exploitation techniques, with an action mask that admits only the actions whose '
     'preconditions hold for the principals already controlled [10, 16].'),
    ('Nguyễn Hoàng Nhân (SE183098), and Phùng Gia Đức—for', 'Nguyễn Hoàng Nhân (SE183098), and Phùng Gia Đức (SE183187)—for'),
]

# 1.6: the chapters that follow Chapter 2 (inserted after the Chapter 2 bullet)
INSERT_AFTER = {
    '• CHAPTER 2. LITERATURE REVIEW:': [
        '• CHAPTER 3. METHODOLOGY AND PROPOSED APPROACH: Defines the AD attack-graph representation, the finite-horizon '
        'MDP, the reward, tabular Q-learning and the T2 Staged schedule, the Dijkstra, myopic greedy and dynamic-'
        'programming references, automatic task selection and the verified choke-point methodology.',
        '• CHAPTER 4. SYSTEM DESIGN AND IMPLEMENTATION: Describes the RL-ADPath application: SharpHound intake, task '
        'construction, environment, learning, baselines, worker and cache, choke verification, the web interface, graph '
        'visualisation and the integrity and reproducibility controls.',
        '• CHAPTER 5. EXPERIMENTAL RESULTS AND EVALUATION: Reports the registered 615-run study, the policy-'
        'development rounds, the T2 engineering release, the two demonstration datasets, the statistical and '
        'choke-point analyses, the system validation and the threats to validity.',
        '• CHAPTER 6. CONCLUSION AND FUTURE WORK: Summarises the contributions, findings and limitations and proposes '
        'future work with acceptance criteria.',
    ],
}
