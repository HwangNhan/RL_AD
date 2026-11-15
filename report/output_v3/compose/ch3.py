from common import body as _body, remap, apply, write

C3, C4, C5 = 'CHAPTER_3_DRAFT.md', 'CHAPTER_4_DRAFT.md', 'CHAPTER_5_DRAFT.md'


def B(name, heading):
    return remap(_body(name, heading))


# ---------------------------------------------------------------- 3.1
intro3 = _body(C3, '## 3.1. Introduction').split('\n\n')
fig1_par = remap([p for p in intro3 if p.startswith('Figure 1 shows')][0])
fig1 = [p for p in intro3 if p.startswith('![Figure 1:')][0]
scope_lit = remap('\n\n'.join(intro3[intro3.index([p for p in intro3 if p.startswith('**Scope relative to the reviewed literature.**')][0]):]))

S31 = f'''## 3.1. Research Design and Evidence Layers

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

{fig1_par}

{fig1}

{scope_lit}
'''

# ---------------------------------------------------------------- 3.2
S32 = f'''## 3.2. Physical and Logical Architecture

### 3.2.1. Deployment

Figure 3.?p shows the deployment. Data are collected in the team’s controlled AD lab by SharpHound and transferred as a ZIP archive to an analysis workstation, where all modeling, training, evaluation and verification run offline. Nothing is executed against the lab or any production system. The figure shows roles only. The project records do not identify the host names of the domain controller and of the collection host, the network addresses or the number of machines, so these details are omitted rather than assumed.

![Figure 3.?p: Generalized deployment of RL-ADPath: collection in the controlled lab and offline analysis on one workstation](fig:fig3_physical)

### 3.2.2. Logical architecture

{B(C4, '## 4.2. Overall Architecture')}
'''

# ---------------------------------------------------------------- 3.3
lab = B(C5, '### 5.4.3. Demo datasets')
lab = apply(lab, [('The SHA-256 digests of the ZIP archives are listed in Appendix A.',
                   'The SHA-256 digests of the ZIP archives are listed in Appendix A. Demo1 and Demo2 are lab collections; they are not enterprise data.')], 'lab')
S33 = f'''## 3.3. Data Collection and Dataset Construction

### 3.3.1. Lab collection

{lab}

### 3.3.2. Research dataset (ADSynth V2)

{B(C5, '### 5.4.1. Research dataset')}

The 41 registered tasks, the 21 development tasks and the 49 out-of-sample tasks are all drawn from this one graph. Its three probability manifests (Section 3.5.5) are three draws of edge probabilities on the same tasks. They are not three independent environments.

### 3.3.3. Intake and validation

{B(C4, '### 4.3.1. Intake and validation')}
'''

# ---------------------------------------------------------------- 3.4
S34 = f'''## 3.4. Preprocessing and AD Action Modeling

### 3.4.1. Objects and relations

{B(C3, '### 3.3.1. Objects and relations')}

### 3.4.2. Technique families and action types

{B(C3, '### 3.3.2. Technique families and action types')}

### 3.4.3. Task profiles

{B(C3, '### 3.3.3. Task profiles')}

### 3.4.4. Goal A

{B(C3, '### 3.3.4. Goal A')}

### 3.4.5. Task build

{B(C4, '### 4.3.2. Task build')}

### 3.4.6. Action identity

{B(C4, '### 4.3.3. Action identity')}
'''

# ---------------------------------------------------------------- 3.5
trans = B(C3, '### 3.4.5. Transition model')
trans = apply(trans, [(
    'These probabilities are **simulation assumptions**. They are not measured success or detection rates of any real technique',
    'These probabilities are **simulation assumptions**. They are not measured success or detection rates of any real technique, and they are not presented as representative of any particular level of monitoring')], 'trans')
OUTCOMES = '''**Interpretation of the three outcomes.** The model treats success, failure and detection as three mutually exclusive outcomes of one attempt, with p_s + p_f + p_d = 1.
- **p_f is the probability of a failure that is not detected.** It is not the probability of every unsuccessful attempt. An attempt that fails *and* is detected counts as a detection.
- **No combined outcome.** In a real network an action can succeed and also raise an alert; the model has no such outcome.
- **Detection ends the episode.** This is a modeling assumption about the defender’s response. In practice, not every alert stops an attacker.
- **No change to the model.** These are properties of the abstraction, stated so that the results are read correctly; the model itself was not changed.'''
S35 = f'''## 3.5. MDP Formulation

### 3.5.1. Definition

{B(C3, '### 3.4.1. Definition')}

### 3.5.2. State and decision key

{B(C3, '### 3.4.2. State and decision key')}

### 3.5.3. Actions, mask and STOP

{B(C3, '### 3.4.3. Actions, mask and STOP')}

### 3.5.4. Horizon

{B(C3, '### 3.4.4. Horizon')}

### 3.5.5. Transition model

{trans}

{OUTCOMES}

### 3.5.6. Environment interface

{B(C4, '## 4.4. Environment and Reward')}
'''

# ---------------------------------------------------------------- 3.6
S36 = f'''## 3.6. Reward Formulation

### 3.6.1. Reward function

{B(C3, '### 3.5.1. Reward function')}

### 3.6.2. Interpretation and separation from the learning rule

{B(C3, '### 3.5.2. Interpretation and separation from the learning rule')}
'''

# ---------------------------------------------------------------- 3.7
conv = B(C3, '### 3.6.5. Learning-rate schedule and convergence conditions')
conv = apply(conv, [
    ('The schedule c/√n satisfies the first condition but **not the second**, because Σ c²/n diverges.',
     'The schedule c/√n satisfies the first condition but not the square-summability condition Σ αₙ² < ∞, because Σ c²/n diverges. The classical guarantee therefore does not apply. This does not show that the learner fails to converge; it only means that convergence is not covered by that theorem.'),
    ('The root-cause analysis of the technical-closure round (Appendix B.1) found that it is the main source of seed variance: the standard deviation of an estimate falls only roughly as the inverse fourth root of n, so rarely visited deep states keep errors of several reward points, and these errors propagate to the root through bootstrapping. This finding motivated the K1, K4 and T2 development rounds (Section 3.7.7).',
     'The diagnosis of the technical-closure round (Appendix B.1) identified the step size as an important factor in the seed variance: under α = c/√n, late updates keep a comparatively large step, rarely visited deep states keep errors of several reward points, and these errors propagate to the root through bootstrapping. The diagnosis did not isolate the step size from other factors, such as exploration coverage. It motivated the K1, K4 and T2 development rounds (Section 3.7.7). Figure 3.?l shows the training loop.\n\n![Figure 3.?l: One training episode of the tabular Q-learning trainer (C5 and T2 share this loop)](fig:fig3_trainloop)')], 'conv')
FILTER = '''Both training and inference use a goal-filtered view of the environment. In a state with remaining steps h, the filter keeps a legal action only if the goal can still be reached within h − 1 further steps after that action succeeds. The check is a reachability search over the deterministic success transitions of the task. If no action passes, all legal actions are kept.

The filter changes only which actions are offered to the learner; the evaluator always uses the full environment.

The learner is therefore not entirely model-free. It is not given the success, failure or detection probabilities, and it learns its values from sampled episodes. However, its candidate set is pruned with structural knowledge of the task graph. This pruning removes actions that cannot contribute to the goal within the horizon and reduces the number of state–action pairs to explore. The baselines receive no such filter; DP solves the full model.'''
infer = B(C3, '### 3.6.6. Greedy inference policy')
infer = apply(infer, [(
    'The *unseen-state fallback rate*, the share of policy decisions reached in exact evaluation that use this fallback, is reported as a diagnostic of coverage (Section 3.11).',
    'The *unseen-state fallback rate* is the number of decision states reached in exact evaluation that use this fallback, divided by the number of decision states reached. Each reachable decision state is counted once, without weighting by the probability of reaching it. It is a diagnostic of coverage, not the probability that an episode uses a fallback (Section 3.11.1).')], 'infer')
mot = B(C3, '### 3.7.1. Motivation')
defin = B(C3, '### 3.7.2. Definition')
defin = apply(defin, [(
    'The T2 schedule still has the form c/√n in each phase. It therefore still does not satisfy the second Robbins–Monro condition. T2 is an engineering compromise that lowers variance on the development tasks; it is not a convergent algorithm.',
    'The T2 schedule still has the form c/√n in each phase, so the square-summability condition is not satisfied either, and T2 carries no convergence guarantee. T2 also trains for 200,000 episodes, four times the C5 budget. Any comparison between C5 and T2 therefore evaluates schedule and budget together.')], 'defin')
T2STATUS = '''**Status.** T2 was selected through pre-registered development and validation steps, and it failed four locked gates: G5 in development, V1 and V7 in validation, and D4 in Demo readiness (Section 4.7.2).
- **Release.** It was released for Demo jobs by an explicit, recorded post-hoc decision.
- **Later evaluation.** It was then evaluated on the 615 registered identities under a plan fixed before those runs (Section 4.6). This evaluation does not turn the failed development gates into passes. Because the 41 tasks belong to the same graph as the development tasks, it is not an external holdout.
- **Claim boundary.** No claim is made that T2 always outperforms the baselines.'''
S37 = f'''## 3.7. Q-learning, C5 and T2

### 3.7.1. Update rule

{B(C3, '### 3.6.1. Update rule')}

### 3.7.2. Goal-aware candidate filter

{FILTER}

### 3.7.3. Exploration

{B(C3, '### 3.6.3. Exploration')}

### 3.7.4. Reverse episode replay

{B(C3, '### 3.6.4. Reverse episode replay')}

### 3.7.5. Learning-rate schedule and convergence conditions

{conv}

### 3.7.6. Greedy inference policy

{infer}

### 3.7.7. T2 Staged

{mot}

{defin}

{T2STATUS}

### 3.7.8. Trainer and Q-policy contract implementation

{B(C4, '### 4.5.1. Trainers')}

{B(C4, '### 4.5.2. Q-policy contracts')}

{B(C4, '### 4.5.3. Inference and diagnostics')}
'''

# ---------------------------------------------------------------- 3.8
base_intro = B(C3, '## 3.8. Baseline and Reference Methods').split('### 3.8.1.')[0].strip()
base_intro = apply(base_intro, [(
    '| Dijkstra (fixed plan) | topology only; unit cost per action | fewest-hop witness computed once from the initial state | stops at the first failure | traditional shortest-path baseline |',
    '| Dijkstra (fixed plan) | topology only; unit cost per action | fewest-hop witness computed once from the initial state | stops at the first failure (execution rule of this baseline) | fixed unit-cost shortest-path baseline |')], 'base_intro')
dij = B(C3, '### 3.8.1. Dijkstra fixed shortest-path plan')
dij = apply(dij, [(
    'The baseline therefore represents a static attacker that ignores probabilities. A probability-aware variant exists in the literature: Dijkstra with edge distance −ln p_s maximizes the product of success probabilities [3]. It is not part of this study.',
    'This baseline therefore uses unit costs and does not use the edge probabilities. Stopping after the first failure is the execution rule chosen for this baseline. It is not a property of Dijkstra’s algorithm, which can use other edge weights, for example −ln p_s to maximize the product of success probabilities [3], and which could be re-run after a failure. Those variants are not part of the registered comparison. The re-planning role is taken by Topology Greedy (Section 3.8.4). Comparing the learned policy with both baselines separates two kinds of benefit:\n- the benefit of switching branches after a failure, which Topology Greedy also has;\n- the benefit of learning long-term values.')], 'dij')
dp = B(C3, '### 3.8.3. Exact dynamic programming (DP)')
DPNOTE = '''**What DP optimizes.** DP maximizes the expected return of Eq. (3.7). It does not maximize the probability of reaching the goal. The P(goal) reported for DP is therefore the *goal-reaching probability under the return-optimal policy*, not the maximum achievable goal probability. A policy that accepted more detection risk could reach the goal more often at a lower return. On the GPO profile, for example, the fixed Dijkstra plan has a higher P(goal) than DP (0.250 against 0.200; Table 38), because DP often stops.'''
topo = B(C3, '### 3.8.4. Topology Greedy (historical)')
topo = apply(topo, [('It is therefore a re-planning shortest-path planner that ignores probabilities.',
                     'It is therefore a re-planning shortest-path planner that does not use the edge probabilities.'),
                    ('In Chapter 5 the 615 results report Topology Greedy', 'In Chapter 4 the 615 results report Topology Greedy')], 'topo')
S38 = f'''## 3.8. Baselines and Exact DP Reference

{base_intro}

### 3.8.1. Fixed unit-cost shortest-path baseline (Dijkstra)

{dij}

### 3.8.2. Myopic Greedy v1

{B(C3, '### 3.8.2. Myopic Greedy v1')}

### 3.8.3. Exact dynamic programming (DP)

{dp}

{DPNOTE}

### 3.8.4. Topology Greedy (re-planning baseline of the C5 study)

{topo}

### 3.8.5. Exact policy evaluation

{B(C3, '### 3.8.5. Exact policy evaluation')}

### 3.8.6. Implementation of the baselines and of the evaluator

{B(C4, '## 4.6. Baselines and Exact Evaluation')}
'''

# ---------------------------------------------------------------- 3.9
S39 = f'''## 3.9. Task Selection and Resource Limits

### 3.9.1. Pair survey

{B(C3, '### 3.9.1. Pair survey')}

### 3.9.2. Automatic selection (selector v2)

{B(C3, '### 3.9.2. Automatic selection (selector v2)')}

### 3.9.3. Resource gate

{B(C3, '### 3.9.3. Resource gate')}

### 3.9.4. Implementation of the survey, selector and gate

{B(C4, '## 4.7. Survey, Task Selection and Resource Gate')}
'''

# ---------------------------------------------------------------- 3.10
term = B(C3, '### 3.10.1. Terminology')
term = apply(term, [(
    'Three different notions are easily confused, and the system separates them explicitly:',
    'Five notions are easily confused, and the system separates them explicitly. The first three classify single action edges; the last two are reported separately:'),
    ('3. **Verified structural action choke.** An edge whose removal *alone* makes Goal A unreachable within H = 8, proven on the full model.',
     '3. **Verified structural action choke.** An edge whose removal *alone* makes Goal A unreachable within H = 8, proven on the full model.\n4. **Verified minimal cut set.** A set of two or more action edges that together make Goal A unreachable, while no single member does. "Minimal" means that no proper subset is effective; it does not mean that the set is the smallest cut of the task (a *minimum* cut), which is not searched for.\n5. **Supporting bottleneck relation.** A supporting relation, such as MemberOf, that lies on every witness to the goal. It is reported separately and is never an action choke, because MemberOf is not an action of the model.')], 'term')
SCOPE = '''**Scope of every result.** A choke-point result holds for one task: one entry account, Goal A, the action model of Table 2 (model version in Appendix A), one task profile and H = 8. A verified choke is necessary for *this* modeled attacker in *this* task; it is not a statement about other entry accounts or about techniques that the model does not contain.'''
cf = B(C3, '### 3.10.3. Single-edge counterfactual')
cf = apply(cf, [('- the optimal probability of reaching the goal after removal, P^{*}_{goal,−e}.',
                 '- the goal-reaching probability of the return-optimal policy after removal, P^{*}_{goal,−e} (Section 3.8.3).')], 'cf')
PROOFSCOPE = '''**Scope of the two proofs.** The two proofs are not equally strong.
- **Fixed point.** A fixed point without the goal proves that the goal is unreachable *for every horizon* in the model.
- **Bounded search.** A bounded BFS proves unreachability *within H = 8* only.

In the 41 registered tasks, all 67 verified chokes and all 18 verified minimal cut sets were proven by the fixed point; none relied on the bounded search (Section 4.9.1).'''
rem = B(C3, '### 3.10.5. Remediation sets and minimal cut sets')
COUNT = '''**Counting.** Chokes and cut sets are counted per task. The same edge can be a choke of several tasks, for example an edge shared by many entry accounts. Section 4.9.1 therefore reports both the per-task counts and the number of distinct edges.'''
EXAMPLE = '''### 3.10.7. Worked example on Demo1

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

Section 4.12.1 reports the full Demo1 results.'''
S310 = f'''## 3.10. Choke-Point Verification and Remediation Methodology

### 3.10.1. Terminology and scope

{term}

{SCOPE}

### 3.10.2. Candidate universe

{B(C3, '### 3.10.2. Candidate universe')}

### 3.10.3. Single-edge counterfactual

{cf}

### 3.10.4. Full-model proof

{B(C3, '### 3.10.4. Full-model proof')}

{PROOFSCOPE}

### 3.10.5. Remediation sets and minimal cut sets

{rem}

{COUNT}

### 3.10.6. Verifier implementation

{B(C4, '## 4.9. Choke-Point Verifier')}

{EXAMPLE}
'''

# ---------------------------------------------------------------- 3.11
metrics = B(C3, '### 3.11.1. Metrics')
metrics = apply(metrics, [
    ('| P(goal) | probability that the episode ends with Goal A | attacker success |',
     '| P(goal) | probability that the episode ends with Goal A under the evaluated policy; for DP, under the return-optimal policy | attacker success |'),
    ('| Q − Dijkstra, Q − Myopic, DP − Q | per-task differences of expected return | DP − Q ≥ 0 always |',
     '| C5 − Dijkstra, T2 − Dijkstra, T2 − C5, DP − Q | per-task differences of expected return | DP − Q ≥ 0 always |'),
    ('| Seed standard deviation | std of Q return over Q seeds of a task | stability |',
     '| Seed standard deviation | population SD of the exact return over the 5 Q seeds of one task and manifest | stability |'),
    ('| Unseen-state fallback rate | share of evaluated decisions without a Q row | coverage |',
     '| Unseen-state fallback rate | decision states reached in exact evaluation without a Q row, divided by the decision states reached; unweighted | coverage |')], 'metrics')
units = B(C5, '## 5.5. Evaluation Metrics')
units = apply(units, [(
    'A positive Q − Dijkstra or Q − Myopic difference means that the learned policy obtains a higher expected return than the fixed fewest-hop plan or the one-step policy; Q − best baseline compares Q with the better of Dijkstra and Topology Greedy in the 615 study, and Topology Greedy re-plans after a failure (Section 3.8.4); DP − Q is the return left unexploited by Q and is non-negative by construction.',
    'Each difference has a fixed meaning:\n- **Q − Dijkstra** (or Q − Myopic) is positive when the learned policy obtains a higher expected return than the fixed plan (or the one-step policy).\n- **Q − best baseline** compares the policy with the better of Dijkstra and Topology Greedy per run; Topology Greedy re-plans after a failure (Section 3.8.4).\n- **DP − Q** is the return left unexploited by the policy and is non-negative by construction.\n\n"Q" stands for C5 or T2; the tables name the configuration.')], 'units')
tests = B(C3, '### 3.11.2. Unit of analysis and tests')
tests = apply(tests, [
    ('- **T2 on the same identities:** the same tests applied to T2 − Dijkstra, T2 − best baseline and T2 − C5, under a plan hashed on 2026-11-14 before the T2 runs (Section 4.6).',
     '- **T2 on the same identities:** the same tests applied to T2 − Dijkstra, T2 − best baseline and T2 − C5, as fixed in the T2 analysis plan (Section 3.11.3).\n- **Pairing:** C5 and T2 are run on the same 615 identities, and their comparison is paired at the task level. The 1,230 runs are not 1,230 independent samples.')], 'tests')
PROTO = '''### 3.11.3. Study protocols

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
- **Different budgets.** T2 trains four times longer than C5, so its comparison with C5 measures configuration and training budget together. The sensitivity checks were run with C5 only, and their conclusions are not transferred to T2.'''
S311 = f'''## 3.11. Experimental Protocol, Metrics and Statistics

### 3.11.1. Metrics

{metrics}

{units}

### 3.11.2. Unit of analysis and tests

{tests}

{PROTO}
'''

# ---------------------------------------------------------------- 3.12
repro = B(C3, '## 3.12. Reproducibility Methodology')
HASH = '''**What a hash proves.** A SHA-256 digest identifies the exact content of a plan, dataset, configuration or Q-table, so any later change is detectable. It does not by itself prove *when* the content was written, nor that the analysis was independent of earlier results. Statements that a plan was fixed before its runs rest on the project records (run logs and file times). They are reported as such.'''
S312 = f'''## 3.12. Implementation and Reproducibility

### 3.12.1. Reproducibility controls

{repro}

{HASH}

### 3.12.2. Job lifecycle and caching

{B(C4, '## 4.8. Job Lifecycle and Caching')}

### 3.12.3. User interface and graph visualization

{B(C4, '## 4.10. User Interface and Graph Visualization')}

### 3.12.4. Integrity checks and testing

{B(C4, '## 4.11. Integrity, Reproducibility and Testing')}
'''

S313 = '''## 3.13. Method Limitations

The method has the following limitations. Section 5.8 discusses their effect on the conclusions.

1. **Abstraction of techniques.** Each technique is one stochastic action with three exclusive outcomes. Failed actions are not retried, MemberOf changes only through ADD_MEMBER, and detection always ends the episode (Section 3.5.5).
2. **Simulated probabilities.** p_f and p_d are drawn from U(0, 0.2), following [18]. No source measures them per AD technique (Section 2.6), so absolute returns and P(detected) are model quantities.
3. **Reward weights.** The weights −1/+100/−50 come from a non-AD environment [13]. They define a trade-off, not a measured cost.
4. **One synthetic graph.** All research, development and out-of-sample tasks come from one ADSynth graph. 80 labeled augmentation edges create the entry routes of the task profiles (Section 3.3.2).
5. **Small task universes.** Tabular learning, exact DP and exact verification require small tasks; the resource gate refuses larger ones (Section 3.9.3).
6. **Not entirely model-free.** The learner does not see the probabilities, but its candidate set is pruned by a structural reachability filter (Section 3.7.2).
7. **No convergence guarantee.** Neither the C5 nor the T2 schedule satisfies the square-summability condition (Sections 3.7.5 and 3.7.7).
8. **C5 and T2 differ in two ways.** The two configurations differ in schedule and in training budget, and the evaluation does not separate the two (Section 3.11.3).
9. **Limited cut-set search.** Cut sets larger than two edges are not searched exhaustively (Section 3.10.5).'''

CH3 = '\n\n'.join(['# CHAPTER 3 - RESEARCH METHODOLOGY', S31, S32, S33, S34, S35, S36, S37, S38, S39, S310, S311, S312, S313])
write('CHAPTER_3_DRAFT.md', CH3)
