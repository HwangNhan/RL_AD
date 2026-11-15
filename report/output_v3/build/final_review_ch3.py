"""Final review: edits of CHAPTER_3_DRAFT.md (no numbers changed; source paths and code names removed)."""
import re
import sys

P = r'C:\Users\NguyenNhan\Desktop\A1\report\output\CHAPTER_3_DRAFT.md'
s = open(P, encoding='utf8').read()

ALG1 = '''```
Input:  goal-filtered environment E, number of episodes N, coefficient schedule c(k), seed
Output: Q-table Q
 1: Q(κ, a) ← 0 for every pair (default value); n(κ, a) ← 0; ε ← 1.0
 2: for k ← 1 to N do
 3:     s ← initial state of E; τ ← empty trace
 4:     while s is not terminal do
 5:         C ← goal-filtered legal real actions of s, plus STOP if STOP is allowed
 6:         with probability ε:  a ← arg min { n(κ(s), b) : b ∈ C }     ▷ ties: seeded random choice
 7:         otherwise:           a ← arg max { Q(κ(s), b) : b ∈ C }     ▷ ties: smallest n(κ(s), b)
 8:         if a = STOP then r ← 0 and s′ is terminal
 9:         else sample the outcome of a (success, failure or detection) and obtain (r, s′)
10:         UPDATE(s, a, r, s′, c(k)); append (s, a, r, s′) to τ
11:         s ← s′
12:     for each (s, a, r, s′) in τ, in reverse order, do UPDATE(s, a, r, s′, c(k))   ▷ one replay pass
13:     ε ← max(0.4, 0.9999389158169231 · ε)
14: return Q

procedure UPDATE(s, a, r, s′, c)
15:     n(κ(s), a) ← n(κ(s), a) + 1;  α ← c / √n(κ(s), a)
16:     y ← r if s′ is terminal, else r + max { Q(κ(s′), b) : b ∈ C(s′) }      ▷ γ = 1
17:     Q(κ(s), a) ← Q(κ(s), a) + α · (y − Q(κ(s), a))
```'''

NOTATION = '''Table 3.?a: Notation used in Chapters 3–5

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
| B, X^{⋆} | blocked edge set; least fixed point of the action effects (Eq. 3.17) |'''

R = [
    # 3.1
    ('Every design element is described from the current source code (HEAD `d333dd2`, branch `tago`) and from the locked evidence under `outputs/review3/`. Chapter 4 gives the implementation detail and Chapter 5 the measured results.',
     'Every design element is described from the current implementation and from the locked experimental evidence of the project; Appendix A lists the reproducibility record. Chapter 4 gives the implementation detail and Chapter 5 the measured results.'),
    ('Four methods are evaluated exactly in the same environment, and finally the candidate remediation edges are verified by counterfactual removal.',
     'Four methods are evaluated exactly in the same environment. The edges used most by each policy are then reported as remediation candidates, and every modeled action edge is checked separately by exact counterfactual removal.'),
    ('\n\nThese differences are recorded as open issue O-02 in `report/audit/OPEN_ISSUES.md`.', ''),
    ('| MDP components defined in code; manifest SHA; exact evaluator; Q ≤ DP invariant | Code, integrity reports |',
     '| MDP components defined in the implementation; manifest digest; exact evaluator; Q ≤ DP invariant | Implementation, integrity checks |'),
    # 3.3
    ('In the code, MemberOf is used only through a closure computation (`env/goal_a_v3/model.py` [A1], functions `closure`, `effective` and `goal_accounts`). It is excluded',
     'In the implementation, MemberOf is used only through a membership-closure computation. It is excluded'),
    ('The model `a3-capabilities-v4-goal-a-gpo` generates 12 action types.', 'The action model of the system generates 12 action types.'),
    ('| ADD_MEMBER | ACL | Group | (member, group) added to members_added |', '| ADD_MEMBER | ACL | Group | (member, group) added to the added memberships |'),
    ('| CONTROL_OBJECT (user) | ACL | User | user added to accounts |', '| CONTROL_OBJECT (user) | ACL | User | user added to the controlled accounts |'),
    ('| CONTROL_OBJECT (computer, LAPS) | ACL / host | Computer | computer added to admin_hosts |', '| CONTROL_OBJECT (computer, LAPS) | ACL / host | Computer | computer added to the administered hosts |'),
    ('| KEY_CREDENTIAL_ACCESS | ACL | User/Computer | object added to accounts |', '| KEY_CREDENTIAL_ACCESS | ACL | User/Computer | object added to the controlled accounts |'),
    ('| GRANT_RIGHT | ACL | User/Group/Computer/GPO | (target) added to granted; the attacker then holds a GenericAll-equivalent right |',
     '| GRANT_RIGHT | ACL | User/Group/Computer/GPO | target added to the granted objects; the attacker then holds a GenericAll-equivalent right |'),
    ('| TAKE_OWNERSHIP | ACL | Any securable object | object added to owned |', '| TAKE_OWNERSHIP | ACL | Any securable object | object added to the owned objects |'),
    ('| ADMIN_ACCESS | host | Computer | computer added to admin_hosts |', '| ADMIN_ACCESS | host | Computer | computer added to the administered hosts |'),
    ('| HOST_IDENTITY | host | Computer account | computer account added to accounts |', '| HOST_IDENTITY | host | Computer account | computer account added to the controlled accounts |'),
    ('| SESSION_CREDENTIAL_ACCESS | host / credential | User | user added to accounts |', '| SESSION_CREDENTIAL_ACCESS | host / credential | User | user added to the controlled accounts |'),
    ('| KERBEROAST | Kerberos | User | user added to accounts |', '| KERBEROAST | Kerberos | User | user added to the controlled accounts |'),
    ('| CONTROL_GPO | GPO | GPO | GPO added to controlled_gpos |', '| CONTROL_GPO | GPO | GPO | GPO added to the controlled GPOs |'),
    ('| MODIFY_GPO | GPO | GPO | GPO added to modified_gpos |', '| MODIFY_GPO | GPO | GPO | GPO added to the modified GPOs |'),
    ('| GPO_APPLY_HOST | GPO | Computer | computer added to admin_hosts |', '| GPO_APPLY_HOST | GPO | Computer | computer added to the administered hosts |'),
    ('**Discrepancy.** An earlier internal summary listed ten technique types. The source contains twelve: KEY_CREDENTIAL_ACCESS and HOST_IDENTITY are separate types, and LAPS control is a variant of CONTROL_OBJECT. This report uses the source.',
     '**Discrepancy.** An earlier internal summary listed ten technique types. The implementation contains twelve: KEY_CREDENTIAL_ACCESS and HOST_IDENTITY are separate types, and LAPS control is a variant of CONTROL_OBJECT. This report follows the implementation.'),
    ('The 615-run study evaluates five task profiles, defined in `env/goal_a_v4/task_profiles.py`. A profile', 'The 615-run study evaluates five task profiles. A profile'),
    ('The target group must be a valid RID-512 group of the domain, which `target_problem` checks.', 'The target group must be a valid RID-512 group of the domain, which the task builder checks.'),
    # 3.4
    ('The components are:\n\n$$ \\mathcal{M}=(\\mathcal{S},\\mathcal{A},P,R,H),\\quad H=8 $$ (3.1)',
     'The components are:\n\n$$ \\mathcal{M}=(\\mathcal{S},\\mathcal{A},P,R,H),\\quad H=8 $$ (3.1)\n\n'
     'Table 3.?a fixes the notation. The same symbols are used in Chapters 3 to 5.\n\n' + NOTATION),
    ('A state s ∈ S is a triple s = (x, F, d):\n- x is the AD state;\n- F is the set of actions that have failed in the current episode;\n- d ∈ {0, 1} indicates whether the attacker has been detected.',
     'A state s ∈ S is a triple s = (x, F, δ):\n- x is the AD state;\n- F is the set of actions that have failed in the current episode;\n- δ ∈ {0, 1} indicates whether the attacker has been detected.'),
    ('The AD state x (class V4State) records everything', 'The AD state x records everything'),
    ('and the number of remaining steps (Table 14).', 'and the number of remaining steps h (Table 14).'),
    ('$$ \\kappa(s)=\\big(\\mathrm{sort}(x)\\,,\\;\\mathrm{sort}(F)\\,,\\;d\\big) $$ (3.2)', '$$ \\kappa(s)=\\big(\\mathrm{sort}(x),\\ \\mathrm{sort}(F),\\ \\delta\\big) $$ (3.2)'),
    ('$$ A_{\\mathrm{real}}(s)=\\{a\\in A_{\\mathrm{task}}:\\ \\mathrm{pre}_a(x)\\}\\setminus F\\qquad (d=0,\\ t<H,\\ \\neg\\mathrm{goal}(x)) $$ (3.3)',
     '$$ A_{\\mathrm{real}}(s)=\\{a\\in A_{\\mathrm{task}}:\\ \\mathrm{pre}_a(x)\\}\\setminus F\\qquad \\text{if } \\delta=0,\\ h>0,\\ \\neg\\mathrm{goal}(x) $$ (3.3)'),
    ('the attacker may choose a voluntary **STOP** action, `__GOAL_A_V3_VOLUNTARY_STOP__`. STOP is allowed', 'the attacker may choose a voluntary **STOP** action. STOP is allowed'),
    ('The code rejects it in `remove_edges` and in the choke enumerator.', 'The implementation rejects it both in edge removal and in the enumeration of choke candidates.'),
    ('All four methods are evaluated with the same fixed horizon **H = 8** (`build_research_task`, `env/goal_a_v4/mdp.py` [A1], lines 70–86), and `analyze_demo` refuses any other value.',
     'All four methods are evaluated with the same fixed horizon **H = 8**. The task builder fixes this value, and the Demo analysis refuses any other value.'),
    ('An earlier protocol used H = d* + 1. That function, `build_task`, is still present for historical jobs.', 'An earlier protocol used H = d* + 1. It is kept only to reopen historical jobs.'),
    ('The draw is deterministic given the manifest seed: `sha256-uniform53-v1` hashes the seed, the component name and the stable edge key of the action (Section 4.4.4) into a 53-bit uniform number.',
     'The draw is deterministic given the manifest seed: a hash-based generator maps the seed, the component name and the stable edge key of the action (Section 4.4.3) to a 53-bit uniform number.'),
    ('$$ s\'=\\begin{cases}(\\mathrm{succ}_a(x),\\,F,\\,0) & u<p_s(a)\\\\ (x^{-},\\,F\\cup\\{a\\},\\,0) & p_s(a)\\le u<p_s(a)+p_f(a)\\\\ (x^{-},\\,F,\\,1)\\ \\text{(terminal)} & \\text{otherwise}\\end{cases} $$ (3.5)',
     '$$ s\'=\\begin{cases}(\\mathrm{succ}_a(x),\\ F,\\ 0) & u<p_s(a)\\\\ (x^{-},\\ F\\cup\\{a\\},\\ 0) & p_s(a)\\le u<p_s(a)+p_f(a)\\\\ (x^{-},\\ F,\\ 1)\\ \\text{(terminal)} & \\text{otherwise}\\end{cases} $$ (3.5)'),
    ('Successor effects only *add* privileges; nothing is ever removed [A1].', 'Successor effects only *add* privileges; nothing is ever removed.'),
    # 3.5
    ('The reward profile `reward_profile_rigaki_goel_v1`, called *C5 Frozen* in the code, assigns:', 'The reward profile, called *C5 Frozen* in this report, assigns:'),
    ('Table 4 gives the resulting net reward of each transition type.', 'Equation (3.6) applies to real actions. STOP, horizon exhaustion and dead ends add no reward. Table 4 gives the resulting net reward of each transition type.'),
    ('Table 4: Net reward per transition (C5 Frozen; `env/reward_grounded_v2.py` [A1])', 'Table 4: Net reward per transition under the C5 Frozen reward (Source: Authors\u2019 implementation)'),
    ('$$ V^{\\pi}(s_0)=\\mathbb{E}_{\\pi}\\Big[\\sum_{t=0}^{T-1}R(s_t,a_t,s_{t+1})\\Big],\\qquad T\\le H $$ (3.7)\n\nγ = 1 is admissible because every episode terminates within H steps.',
     '$$ V^{\\pi}(s_0)=\\mathbb{E}_{\\pi}\\Big[\\sum_{t=0}^{T-1}R(s_t,a_t,s_{t+1})\\Big],\\qquad T\\le H $$ (3.7)\n\nHere T is the random number of real actions until the episode terminates. γ = 1 is admissible because every episode terminates within H steps.'),
    ('The reward profile is byte-locked: the reward, C5 configuration, trainer and evaluator files have one integrity digest, `c448313652aebc2a`.',
     'The reward profile is byte-locked: the reward, the C5 configuration, the trainers and the evaluator share one integrity digest (Appendix A).'),
    ('Exports record the two separately: `reward_contract: "C5 Frozen"` and `q_policy_contract: "goal-a-v4-demo-q-policy-t2-staged-v1"`.',
     'Every export records the two separately: the reward contract (C5 Frozen) and the Q-policy contract (T2 Staged for new Demo jobs).'),
    # 3.6
    ('RL-ADPath keeps one table entry Q(κ, a) for each decision key κ and each candidate action a; the table is a Python dictionary, so it holds only visited pairs. After each real transition (s, a, r, s′):',
     'RL-ADPath keeps one table entry Q(κ, a) for each decision key κ and each candidate action a; the table is sparse and holds only visited pairs. After each transition (s, a, r, s′), with κ = κ(s) and κ′ = κ(s′):'),
    ('C(s′) is the candidate set of s′: its goal-filtered legal real actions plus STOP. The bootstrap term is zero when s′ is terminal. γ = 1.',
     'C(s′) is the candidate set of s′: its goal-filtered legal real actions plus STOP. The bootstrap term is zero when s′ is terminal, so a terminal reward is counted once. γ = 1, and n = n(κ, a) is the update count of the pair after this update. Choosing STOP gives r = 0 and a terminal s′.'),
    ('Both training and inference use the `c5-fast-goal-filter` view of the environment.', 'Both training and inference use a goal-filtered view of the environment.'),
    ('The trainer uses *count-based* exploration (`training/q_trainer_counted.py` [A1]). In each state:\n- with probability ε_e it chooses',
     'The trainer uses *count-based* exploration. In each state:\n- with probability ε_{k} (episode k) it chooses'),
    ('$$ \\varepsilon_{e+1}=\\max\\big(0.4,\\ 0.9999389158169231\\cdot\\varepsilon_e\\big),\\qquad \\varepsilon_1=1.0 $$ (3.9)',
     '$$ \\varepsilon_{k+1}=\\max\\big(0.4,\\ 0.9999389158169231\\cdot\\varepsilon_k\\big),\\qquad \\varepsilon_1=1.0 $$ (3.9)'),
    ('The technical-closure root-cause analysis found that it is the main source of seed variance (`rl_goal_a_v4_final_technical_closure_v1/ROOT_CAUSE_REPORT.md` [A2]):',
     'The root-cause analysis of the technical-closure round (Section 5.7.1) found that it is the main source of seed variance:'),
    ('Algorithm 1: Count-based tabular Q-learning with reverse replay (C5 family)', 'Algorithm 1: Count-based tabular Q-learning with reverse replay (C5 family)'),
    ('the usual way of extracting a policy from learned action values [10], [12] (`make_policy`, `api/grounded_v4_q_policy.py`):',
     'the usual way of extracting a policy from learned action values [10], [12]:'),
    ('Table 5: Frozen C5 hyper-parameters (`configs/grounded_v2_c5_freeze.yaml`)', 'Table 5: Frozen C5 hyper-parameters (Source: Authors\u2019 implementation)'),
    ('| Learning rate | 0.5/√n (schedule `visit`, n = online + replay updates of the pair) |', '| Learning rate | 0.5/√n (n = online plus replay updates of the pair) |'),
    ('| RNG | split-v1 streams; research Q seeds 101–105, Demo q_seed 1 |', '| Random numbers | seeded, named streams; research Q seeds 101–105, Demo Q seed 1 |'),
    # 3.7
    ('T2 Staged (schedule `staged-c5-50k-k1-150k-v1`, module `training/q_trainer_staged.py` [A1]) is a single training run of 200,000 episodes:',
     'T2 Staged is a single training run of 200,000 episodes:'),
    ('$$ \\alpha_n(\\kappa,a;e)=\\frac{c(e)}{\\sqrt{n(\\kappa,a)}},\\qquad c(e)=\\begin{cases}0.5, & 1\\le e\\le 50{,}000\\\\ 0.1, & 50{,}001\\le e\\le 200{,}000\\end{cases} $$ (3.11)',
     '$$ \\alpha_n(\\kappa,a;k)=\\frac{c(k)}{\\sqrt{n(\\kappa,a)}},\\qquad c(k)=\\begin{cases}0.5, & 1\\le k\\le 50{,}000\\\\ 0.1, & 50{,}001\\le k\\le 200{,}000\\end{cases} $$ (3.11)'),
    ('Here e is the index of the completed episode. The phase is a pure function of e (`alpha_coefficient_for_episode`), and four quantities are **not reset** at the boundary:',
     'Here k is the index of the completed episode. The phase is a pure function of k, and four quantities are **not reset** at the boundary:'),
    ('![Figure 3: Step-size schedules: C5 (0.5/√n), K1 (0.1/√n), the K4 hybrid family, and the coefficient switch of T2 at episode 50,000](fig:fig3_3_schedules|4.9)',
     '![Figure 3: Step-size schedule of C5 and T2 Staged: (a) the coefficient c(k) with the phase boundary at episode 50,000; (b) the step size c/√n. The development history (K1, K4) is shown in Appendix B](fig:fig3_3_schedules)'),
    ('The production contract `goal-a-v4-demo-q-policy-t2-staged-v1` carries its own status fields,', 'The production Q-policy contract carries its own status fields,'),
    ('It was then released for Demo jobs by an explicit post-hoc decision of the project owner (`RELEASE_DECISION.json` [A3]).', 'It was then released for Demo jobs by an explicit, recorded post-hoc decision of the project owner.'),
    # 3.8
    ('Table 6: Methods compared in Demo jobs (`METHOD_KEYS = (\'q\',\'dijkstra\',\'greedy\',\'dp\')`) and the historical Topology Greedy', 'Table 6: Methods compared in Demo jobs and the historical Topology Greedy'),
    ('The baseline computes it once from the initial state with the deterministic tie-break of the edge keys (`goal_a_v3/baselines.py::shortest_path` → `traditional_baselines_v1.fewest_hop_path`). It then follows the plan.',
     'The baseline computes it once from the initial state, with a deterministic tie-break on the edge keys, and then follows the plan.'),
    ('Myopic Greedy v1 (`MyopicGreedyV1`) is a one-step probabilistic baseline.', 'Myopic Greedy v1 is a one-step probabilistic baseline.'),
    ('$$ \\pi_{\\mathrm{My}}(s)=\\mathrm{arg\\,max}_{a\\in A_{\\mathrm{real}}(s)}\\ \\sum_{o\\in\\{\\mathrm{succ},\\mathrm{fail},\\mathrm{det}\\}}P(o\\mid s,a)\\,R(s,a,o) $$ (3.13)',
     '$$ \\pi_{\\mathrm{My}}(s)=\\mathrm{arg\\,max}_{a\\in A_{\\mathrm{real}}(s)}\\ \\sum_{o\\in\\{\\mathrm{succ},\\mathrm{fail},\\mathrm{det}\\}}P(o\\mid s,a)\\,R(s,a,s\'_o) $$ (3.13)\n\nHere s′_o is the successor state of outcome o.'),
    ('Static code checks and runtime spies in the test suite enforce this (`tests/test_goal_a_v4_demo_fixed_h8.py`, `test_goal_a_v4_four_method_contract.py`).', 'Automated static and runtime tests verify this constraint.'),
    ('DP evaluates the finite-horizon Bellman optimality equation by memoised recursion over decision keys (`goal_a_v3/exact.py::solve`):', 'DP evaluates the finite-horizon Bellman optimality equation by memoized recursion over decision keys:'),
    ('$$ V^{*}(s)=\\max\\Big\\{\\,0_{\\mathrm{STOP}},\\ \\max_{a\\in A_{\\mathrm{real}}(s)}\\sum_{s\'}P(s\'\\mid s,a)\\big[R(s,a,s\')+V^{*}(s\')\\big]\\Big\\},\\qquad V^{*}(s_{\\mathrm{terminal}})=0 $$ (3.14)',
     '$$ V^{*}(s)=\\max\\Big\\{\\,0,\\ \\max_{a\\in A_{\\mathrm{real}}(s)}\\sum_{s\'}P(s\'\\mid s,a)\\big[R(s,a,s\')+V^{*}(s\')\\big]\\Big\\},\\qquad V^{*}(s_{\\mathrm{terminal}})=0 $$ (3.14)\n\nThe first term, 0, is the value of STOP and is present when STOP is allowed; a state without a legal real action and without STOP has value 0.'),
    ('The 615-run study used a fourth method, Topology Greedy (`baselines.Greedy`), which chooses actions by a hop-distance look-ahead and ignores probabilities (`env/goal_a_v4/analysis.py` [A1]).',
     'The 615-run study used a fourth method, Topology Greedy, which chooses actions by a hop-distance look-ahead and ignores probabilities.'),
    ('Every policy, including the learned Q policy, is evaluated *exactly* rather than by Monte Carlo sampling (`exact.evaluate`).', 'Every policy, including the learned Q policy, is evaluated *exactly* rather than by Monte Carlo sampling.'),
    # 3.9
    ('Before any training, the survey (`api/grounded_v4_selector.py` [A1], schema `goal-a-v4-pair-survey-v2`) checks each candidate pair,', 'Before any training, the survey checks each candidate pair,'),
    ('In Automatic mode, the recommender (`api/grounded_v4_recommender.py`, contract `goal-a-v4-topology-selector-v2`) ranks the reachable pairs', 'In Automatic mode, the recommender (selector v2) ranks the reachable pairs'),
    ('At most 8 candidates are checked (`MAX_GATE_CHECKS`).', 'At most 8 candidates are checked.'),
    ('so the resource gate (`api/grounded_v4_resource_gate.py`, budget `demo-operational-budget-v1`) builds the task universe under a budget:', 'so the resource gate builds the task universe under an operational budget:'),
    # 3.10
    ('The *occupancy* of an edge is the exact probability that the policy attempts it in an episode (`choke.exact_policy_occupancy`).', 'The *occupancy* ρ_{π}(e) of an edge e is the exact probability that policy π attempts it in an episode.'),
    ('The enumerator (`enumerate_candidates`) excludes the following, each with a recorded reason:\n- STOP (`STOP_NOT_AN_EDGE`);\n- supporting relations such as MemberOf (`SUPPORTING_RELATION_NOT_ACTION`);',
     'The enumerator excludes the following, each with a recorded reason:\n- STOP (not an edge);\n- supporting relations such as MemberOf (not an action);'),
    ('- invalid endpoints, such as the synthetic `ATTACKER_GRANT` holder;', '- invalid endpoints, such as the synthetic holder that represents rights granted by the attacker;'),
    ('a fresh copy of the *original* environment is built with e removed: `remove_edges(env, {e})`. The removal', 'a fresh copy of the *original* environment is built with e removed. The removal'),
    ('- the optimal probability of reaching the goal after removal, P*goal,₋ₑ.', '- the optimal probability of reaching the goal after removal, P^{*}_{goal,−e}.'),
    ('- the bounded shortest distance after removal, written d*₋ₑ;', '- the bounded shortest distance after removal, written d^{*}_{−e};'),
    ('- the exact DP value after removal, V*₋ₑ;', '- the exact DP value after removal, V^{*}_{−e};'),
    ('\\text{HOTSPOT ONLY} & \\text{no effect, occupancy}>0', '\\text{HOTSPOT ONLY} & \\text{no effect and } \\max_{\\pi}\\rho_{\\pi}(e)>0'),
    ('Metrics are computed in the registered task environment, which applies a conservative goal slice [A4].', 'Metrics are computed in the registered task environment, which applies a conservative goal slice.'),
    ('replaying the bypass witness on the full model with the same blocked set (`FULL_MODEL_WITNESS_REPLAYED`).', 'replaying the bypass witness on the full model with the same blocked set.'),
    ('If the fixed point does not satisfy Goal A, the goal is unreachable for every horizon (`monotone_fixed_point_closure_any_horizon`).', 'If the fixed point does not satisfy Goal A, the goal is unreachable for every horizon.'),
    ('$$ X_0=\\mathrm{init},\\qquad X_{k+1}=X_k\\ \\cup\\bigcup_{a\\notin B,\\ \\mathrm{pre}_a(X_k)}\\mathrm{eff}_a,\\qquad X^{\\star}=\\bigcup_k X_k $$ (3.17)',
     '$$ X_0=\\mathrm{init},\\qquad X_{j+1}=X_j\\ \\cup\\bigcup_{a\\notin B,\\ \\mathrm{pre}_a(X_j)}\\mathrm{eff}_a,\\qquad X^{\\star}=\\bigcup_j X_j $$ (3.17)\n\nHere B is the blocked edge set, pre_a the precondition and eff_a the effect of action a.'),
    ('For each method, the three edges with the highest occupancy form its *remediation set* [A4] (top-3, padded if fewer edges are used).', 'For each method, the three edges with the highest occupancy form its *remediation set* (top-3, padded if fewer edges are used).'),
    ('Sets of more than two edges are not searched exhaustively. The output states this in `coverage.largerCutSets`.', 'Sets of more than two edges are not searched exhaustively, and the verification output records this limitation explicitly.'),
    # 3.11, 3.12
    ('so the **unit of analysis is the task**. The corrected analysis (`rl_goal_a_v4_correction_v1/statistical_review/METHOD.md` [A5]) proceeds as follows:', 'so the **unit of analysis is the task**. The corrected analysis proceeds as follows:'),
    ('all re-checked by `verify_release()`.', 'all re-checked by an automated release verification.'),
    ('every random choice comes from seeded, named RNG streams (split-v1).', 'every random choice comes from seeded, named random-number streams.'),
    ('**Determinism.** Every random choice comes from seeded, named RNG streams (split-v1).', '**Determinism.** Every random choice comes from seeded, named random-number streams.'),
    ('together with the model digest `158786681eb8…f719` and the dataset and Demo ZIP SHAs.', 'together with the model digest and the dataset and Demo ZIP digests (Appendix A).'),
    ('are summarized in Table 35 (Section 4.16).', 'are summarized in Table 35 (Section 4.16).'),
]

miss = []
for a, b in R:
    if a not in s:
        miss.append(a[:90])
        continue
    s = s.replace(a, b)

# Algorithm 1: replace the code block that follows its caption
s, n = re.subn(r'(Algorithm 1: Count-based tabular Q-learning with reverse replay \(C5 family\)\n\n)```\n.*?\n```', lambda m: m.group(1) + ALG1, s, flags=re.S)
assert n == 1
# remaining artifact citations
s = re.sub(r'\s*\[A\d+\](?:,\s*\[A\d+\])*', '', s)
open(P, 'w', encoding='utf8').write(s)
print('missing:', len(miss))
for m in miss:
    print('  ', m)
print('backticks left:', len(re.findall(r'`[^`\n]+`', s)))
