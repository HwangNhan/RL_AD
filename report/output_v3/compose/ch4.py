from common import body as _body, remap, apply, write

C5 = 'CHAPTER_5_DRAFT.md'


def B(heading):
    return remap(_body(C5, heading))


S41 = '''## 4.1. Experimental Objectives and Scope

This chapter reports what was measured. The experiments answer the research questions of Section 1.4:
- RQ1 in Sections 4.4 and 4.12.3;
- RQ2 in Sections 4.5, 4.6 and 4.8;
- RQ3 in Sections 4.6 and 4.7;
- RQ4 in Sections 4.9, 4.10 and 4.12.

Chapter 5 interprets the results.

The four evidence layers of Section 3.1 are reported separately and never pooled.
- **Original C5 study.** Sections 4.5 and 4.8.1–4.8.2 report it, together with the analyses built on its rows: choke points, remediation and sensitivity.
- **Paired evaluation of T2.** Sections 4.6 and 4.8.3 report T2 on the same identities.
- **Development rounds.** Section 4.7.2 summarizes them, with details in Appendix B.
- **Demo jobs.** Section 4.12 illustrates the application on the two lab collections.

All returns are in the units of the C5 Frozen reward (Section 3.6) unless a sensitivity regime is named. "Q" is used only where a statement holds for both configurations; tables name C5 or T2.

Every number in this chapter comes from the evidence records listed in Appendix A. The numbers of the C5 study, the T2 evaluation, the choke verification and the sensitivity analyses were recomputed from results produced on 2026-11-14 (Section 4.4.1). The development, out-of-sample and Demo numbers were audited against their stored result files without re-running them.'''

env = B('## 5.3. Experimental Environment')
env = apply(env, [('| Development runs | up to 8 parallel workers (T2: slowest run 755 s in parallel, 118 s alone) |',
                   '| Development runs | up to 8 parallel workers (T2: slowest run 755 s in parallel, 118 s alone) |\n| Runs of 2026-11-14 | C5 re-run: 615 runs, 15,341 s of run time, 8 parallel workers; T2 evaluation: 615 runs, 62,819 s of run time, 8 parallel workers |')], 'env')
S42 = f'''## 4.2. Hardware and Software Environment

{env}'''

tasks = B('### 5.4.2. Task sets')
S43 = f'''## 4.3. Dataset and Task Statistics

The research dataset is the ADSynth V2 graph of Section 3.3.2: 387 nodes and 1,702 edges, of which 80 are labeled augmentation edges. Table 35 lists the task sets drawn from it, and Table 4.?k summarizes the structure of the 41 registered tasks.

{tasks}

Table 4.?k: Structure of the 41 registered tasks per profile; minimum / median / maximum over the tasks of the profile (from the registered task plan)

| Profile | Tasks | d* | Modeled actions | Universe states |
|---|---|---|---|---|
| ACL | 10 | 2 / 2 / 2 | 3 / 3.5 / 26 | 3 / 4.5 / 341 |
| KERBEROS | 10 | 3 / 3 / 3 | 3 / 3 / 7 | 4 / 4 / 52 |
| GPO | 10 | 6 / 6 / 6 | 6 / 6 / 12 | 7 / 7 / 61 |
| MIXED | 10 | 2 / 2 / 2 | 13 / 13 / 14 | 64 / 64 / 125 |
| FULL | 1 | 2 | 14 | 125 |
| All 41 tasks | 41 | 2 / 2 / 6 | 3 / 6 / 26 | 3 / 12 / 341 |

The profiles differ in structure.
- **KERBEROS and GPO** are chains: every route passes through the same few actions.
- **ACL, MIXED and FULL** offer alternative routes or technique families.

The universes are small, from 3 to 341 states, which is what makes exact DP and exact verification feasible (Section 3.9.3). The 41 tasks are 41 entry accounts in one graph, and the 3 manifests are 3 probability draws on each task. The 615 runs per configuration are therefore not 615 independent environments; the statistical unit is the task (Section 3.11.2).'''

S44 = f'''## 4.4. Data and Model Validation

### 4.4.1. Full re-run and number audit

Before the results were written, the evidence was re-executed or re-checked on 2026-11-14:
- **C5 study.** All 615 runs were re-executed. Every Q digest and every result row was identical to the stored rows, the largest metric difference was 0.0, and no run had Q > DP.
- **Choke verification.** The verification of the 41 registered tasks was recomputed. It showed no difference from the stored results, apart from run times and memory.
- **Sensitivity analyses.** Both analyses (30 and 45 runs) were recomputed, with identical rows.
- **Number audit.** Every number of the registered-study, development, out-of-sample, statistical-test, sensitivity, choke-verification and remediation tables was recomputed from the result files by independent code. No number differed.

### 4.4.2. Learning reproduction

{B('### 5.6.5. Learning reproduction')}

### 4.4.3. Reproduction gate of the T2 evaluation

Before any T2 result was used, the gate of the T2 analysis plan (Section 3.11.3) was checked on all 615 identities, and all three checks passed:
- the T2 Q-table at episode 50,000 had the Q digest of the stored C5 row of the same identity (615/615). Both configurations therefore ran in the same training pipeline;
- DP, Dijkstra and Topology Greedy reproduced the stored values within 10⁻⁹ (615/615);
- no run had T2 > DP.

### 4.4.4. Invariants

The invariant Q ≤ DP held in every evaluated run: the 615 C5 runs, the 615 T2 runs, the 420 development runs, the 294 out-of-sample runs and all Demo jobs. In the T2 evaluation the largest value of T2 − DP was below 10⁻⁹.'''

design = B('### 5.6.1. Design')
design = design.split('\n\nC5 was developed and run first')[0]
ret = B('### 5.6.2. Expected return per profile')
ret = apply(ret, [
    ('Table 37: Mean expected return per profile, 615 C5 runs', 'Table 37: Mean expected return per profile, original C5 study (615 runs)'),
    ('| Profile | Tasks / runs | Q | DP | Dijkstra | Topology Greedy | Q − Dijkstra | Q − best baseline | DP − Q |',
     '| Profile | Tasks / runs | C5 | DP | Dijkstra | Topology Greedy | C5 − Dijkstra | C5 − best baseline | DP − C5 |'),
    ('| Profile | Q P(goal) | Q P(det.) | DP P(goal) | DP P(det.) | Dijkstra P(goal) | Dijkstra P(det.) | Topo. Greedy P(goal) | Topo. Greedy P(det.) |',
     '| Profile | C5 P(goal) | C5 P(det.) | DP P(goal) | DP P(det.) | Dijkstra P(goal) | Dijkstra P(det.) | Topo. Greedy P(goal) | Topo. Greedy P(det.) |'),
    ('Table 38: Probabilities of reaching the goal and of detection (det.) per profile',
     'Table 38: Probabilities of reaching the goal and of detection (det.) per profile, original C5 study; the DP columns refer to the return-optimal policy (Section 3.8.3)'),
    ('together with T2 on the same identities (Section 4.6).', 'together with T2 on the same identities (Section 4.6).')], 'ret')
out = B('### 5.6.3. Task-level outcomes')
out = apply(out, [
    ('Table 39: Task-level win/draw/loss of Q; mean of 15 runs per task, tolerance 10⁻⁹',
     'Table 39: Task-level win/draw/loss of C5; mean of 15 runs per task, tolerance 10⁻⁹'),
    ('| Profile | vs Dijkstra W/D/L | vs Topology Greedy W/D/L | Tasks with Q = DP |',
     '| Profile | vs Dijkstra W/D/L | vs Topology Greedy W/D/L | Tasks with C5 = DP |'),
    ('![Figure 11: Task-level Q − Dijkstra in the 615-run C5 study, by profile]',
     '![Figure 11: Task-level C5 − Dijkstra in the original C5 study, by profile]')], 'out')
interp = B('### 5.6.4. Interpretation')
interp = apply(interp, [
    ('The gain comes from adaptivity: after a failure, Dijkstra stops, whereas Q re-plans through another branch.',
     'Part of this gain reflects the execution rule of the baseline: after a failure the fixed plan stops, whereas the learned policy continues through another branch. Against Topology Greedy, which also continues after a failure, the gain is smaller (Table 39; Section 4.8.1). That difference shows what the learned policy adds beyond switching branches, such as choosing among branches by their estimated value and stopping when continuing is not worthwhile. The two causes were not separated experimentally.'),
    ('On the other 4 tasks it loses because of estimation noise, giving a mean of −1.08. This is an unfavourable result for Q and is reported as such.',
     'On the other 4 tasks it stays below the optimum, giving a mean of −1.08. Because the exact model has one optimal route on these tasks, the loss reflects estimation error in the learned values; T2 reduces it to −0.093 (Section 4.6). This is an unfavourable result for C5 and is reported as such.'),
    ('The learned policy stays below the exact optimum, as it must, and reaches it exactly on 11 of 41 tasks.',
     'The learned policy stays below the exact optimum, as it must. It reaches the optimum on 11 of 41 tasks, where "reaches" means that the task mean of the 15 runs equals DP within 10⁻⁹.')], 'interp')
S45 = f'''## 4.5. Original C5 Study

### 4.5.1. Design

{design}

### 4.5.2. Expected return per profile

{ret}

### 4.5.3. Task-level outcomes

{out}

### 4.5.4. Interpretation

{interp}'''

t2 = B('### 5.6.6. T2 Staged on the same 615 identities')
t2 = apply(t2, [
    ('T2 (Section 3.7.7) was evaluated on exactly the same 615 identities: the same tasks, manifests, Q seeds, environment, exact evaluator and greedy inference as C5. The evaluation plan was hashed on 2026-11-14 before the first T2 run (plan digest in Appendix A). The 41 tasks were not used to develop T2, which was selected on the 21 disjoint development tasks.',
     'T2 (Section 3.7.7) was evaluated on exactly the same 615 identities: the same tasks, manifests, Q seeds, environment, exact evaluator and greedy inference as C5. The analysis plan was written on 2026-11-14 before the first T2 run on these tasks (plan digest in Appendix A). The 41 tasks were not used to develop T2, which was selected on the 21 disjoint development tasks. However, they belong to the same graph, so this is a paired evaluation, not an external holdout.'),
    ('The reproduction gate passed on all 615 identities:\n- the T2 Q-table at episode 50,000 has the Q digest of the registered C5 row of the same identity, which shows that both policies were trained in the same pipeline;\n- DP, Dijkstra and Topology Greedy reproduce the registered values;\n- no run has T2 > DP.',
     'The reproduction gate passed on all 615 identities (Section 4.4.3).'),
    ('T2 is at least as good as C5 on every one of the 41 tasks (30 wins, 11 draws, 0 losses). It reduces the mean distance to the optimum from 1.149 to 0.189. The largest gains are on the multi-route profiles, where C5\'s estimation variance was largest.',
     'At the task level, T2 is at least as good as C5 on every one of the 41 tasks: 30 wins, 11 draws and 0 losses. These counts compare task means of the 15 paired runs with tolerance 10⁻⁹; they do not mean that T2 is better in every run. T2 reduces the mean distance to the optimum from 1.149 to 0.189. Its task mean equals DP within 10⁻⁹ on 19 of 41 tasks, against 11 for C5. The largest gains are on MIXED and FULL, the profiles where the seed variability of C5 is largest (Table 4.?s).'),
    ('- **Fallback.** The unseen-state fallback stays low on the single-chain profiles but reaches 0.38 to 0.43 in single runs of the largest tasks (MIXED, FULL).',
     '- **Fallback.** The unseen-state fallback stays low on the single-chain profiles but reaches 0.381 (MIXED) and 0.433 (FULL) in single runs of the largest tasks. These are the maximum per-run rates over the 615 runs. They are counted over decision states (Section 3.7.6) and are not comparable with the 10.7% of the readiness check, which was measured on a different file.')], 't2')
CONF = '''**What the comparison measures.** C5 trains for 50,000 episodes and T2 for 200,000. The difference between them therefore combines the effect of the second, smaller step-size phase with the effect of four times more training.

The development rounds give partial, descriptive evidence on the two effects (Table 41). On the 21 development tasks:
- C5 trained for 200,000 episodes (K2) reached a mean DP − Q of 1.279;
- K1 trained for 200,000 episodes (K3) reached 0.447;
- T2 reached 0.416.

More episodes alone therefore did not reach the T2 gap there. However, this is development evidence on other tasks, and the two effects were not separated on the registered identities. The sensitivity analyses (Section 4.11) were run with C5 only and are not transferred to T2.'''
S46 = f'''## 4.6. Supplementary Paired Evaluation of T2 on the Same 615 Identities

{t2}

{CONF}'''

dev = B('## 5.7. Q-Policy Development and the T2 Release')
dev = apply(dev, [
    ('A technical-closure round found no implementation bug. The cause is estimation variance under the step size 0.5/√n, which violates the second Robbins–Monro condition [10], [12] (Section 3.7.5).',
     'A technical-closure round found no implementation bug. Its diagnosis pointed to estimation variance under the step size 0.5/√n, a schedule that does not satisfy the square-summability condition of the classical convergence theorem [10], [12] (Section 3.7.5). The diagnosis identified the step size as an important factor; it did not isolate it from other factors.'),
    ('Table 47 summarizes the pre-registered rounds that led to the current policy. Each plan was hashed before its first run, and every outcome is reported as it was recorded.',
     'Table 47 summarizes the pre-registered rounds that led to the current policy. Each plan’s digest was recorded before its first run according to the project records, and every outcome is reported as it was recorded.'),
    ('All results of the registered study (Section 4.5) use C5, not T2.',
     'The results of the original study (Section 4.5) use C5; T2 was evaluated on the same identities only afterwards (Section 4.6).')], 'dev')
SEEDS = '''### 4.7.1. Seed variability on the 615 identities

Table 4.?s compares the variability of C5 and T2 across the 5 Q seeds. For each of the 123 task–manifest cells, it uses the population standard deviation of the exact return over the 5 seeds.

Table 4.?s: Seed variability of C5 and T2: standard deviation of the exact return over 5 Q seeds per task–manifest cell (123 cells)

| Profile | Cells | C5 mean SD | T2 mean SD | C5 median SD | T2 median SD | C5 max SD | T2 max SD | Cells with SD 0 (C5 / T2) |
|---|---|---|---|---|---|---|---|---|
| ACL | 30 | 0.600 | 0.162 | 0.198 | 0.000 | 3.585 | 1.360 | 10 / 18 |
| KERBEROS | 30 | 1.187 | 0.160 | 0.000 | 0.000 | 5.658 | 1.921 | 21 / 27 |
| GPO | 30 | 0.751 | 0.249 | 0.000 | 0.000 | 4.165 | 2.851 | 19 / 26 |
| MIXED | 30 | 1.516 | 0.181 | 0.825 | 0.127 | 6.969 | 0.886 | 0 / 0 |
| FULL | 3 | 2.115 | 0.135 | 1.974 | 0.059 | 4.196 | 0.303 | 0 / 0 |
| All | 123 | 1.040 | 0.187 | 0.338 | 0.000 | 6.969 | 2.851 | 50 / 71 |

The comparison cell by cell:
- the T2 deviation is lower than the C5 deviation in 63 of the 123 cells, equal in 51 and higher in 9;
- the mean deviation falls from 1.040 to 0.187.

On these identities, T2 is therefore less variable across seeds than C5. The same caveat as in Section 4.6 applies: the two configurations also differ in training budget.'''
CURVE = '''### 4.7.3. Learning curves

The T2 jobs on the two Demos record checkpoint returns (Figure 13). On Demo2 the curve is not monotone in the first phase, and the second phase brings the policy close to DP (Section 4.12.2). The development checkpoint curves are given in Appendix B (Figure 16). Reward convergence is reported as the exact return of the greedy policy at checkpoints, not as the noisy training reward of individual episodes.

![Figure 13: Q-learning checkpoint returns of the T2 jobs on the two Demos](fig:fig5_4_demo_checkpoints)'''
S47 = f'''## 4.7. Training Diagnostics and Stability

{SEEDS}

### 4.7.2. Development rounds and the T2 release

{dev}

{CURVE}'''

s59 = B('### 5.10.1. Registered study (task-level tests)')
parts = s59.split('**Test against the proposal benchmark.**')
c5_primary = apply(parts[0], [('Table 59: Q − best baseline per profile, task level', 'Table 59: C5 − best baseline per profile, task level (primary test of the V4 plan)')], 'c5p')
rest = '**Test against the proposal benchmark.**' + parts[1]
c5_dij, t2tests = rest.split('**C5 and T2 on the same identities.**')
c5_dij = apply(c5_dij, [('Table 5.?d: Q − Dijkstra per profile, task level (benchmark of the registered proposal; added after the V4 plan)',
                         'Table 5.?d: C5 − Dijkstra per profile, task level (benchmark of the registered proposal; added after the V4 plan)')], 'c5d')
t2tests = '**C5 and T2 on the same identities.**' + t2tests
t2tests = apply(t2tests, [
    ('following the plan hashed before the T2 runs (Section 4.6).', 'following the T2 analysis plan (Section 3.11.3).'),
    ('T2 is significantly above C5 on ACL and MIXED. KERBEROS shows no difference from either baseline, as expected for single-route tasks.',
     'T2 is significantly above C5 on ACL and MIXED. On GPO, T2 − C5 has an unadjusted p of 0.031 and a Holm-adjusted p of 0.0625, so it is not significant at the 0.05 level. KERBEROS shows no significant difference from either baseline, as expected for single-route tasks.')], 't2t')
S48 = f'''## 4.8. Statistical Results

### 4.8.1. C5: primary test against the best baseline

{c5_primary}

### 4.8.2. C5: test against the proposal benchmark

{c5_dij}

### 4.8.3. T2 on the same identities

{t2tests}

### 4.8.4. Development and out-of-sample statistics (descriptive)

{B('### 5.10.2. Development and OOS statistics (descriptive)')}'''

ver = B('### 5.11.1. Verification over the 41 registered tasks')
UNIQUE = '''**Per-task counts and distinct edges.** The 67 chokes and 18 cut sets are counted per task (Section 3.10.5). Several tasks share the same edge, for example the entry accounts of one profile that use the same final privilege. After removing duplicates:
- the 67 per-task chokes are **14 distinct edges**: 10 KERBEROAST, 2 ADD_MEMBER, 1 GRANT_RIGHT and 1 SESSION_CREDENTIAL_ACCESS edges;
- by profile, ACL has 7 chokes on 1 distinct edge, KERBEROS 30 on 12, and GPO 30 on 3;
- one ADD_MEMBER edge into Domain Admins is a choke in 20 tasks;
- the 18 cut sets lie in 18 tasks and are 18 distinct edge pairs, involving 26 distinct edges.

All 67 chokes and 18 cut sets were proven by the fixed point, which holds for every horizon; none relied on the bounded search within H = 8.'''
S49 = f'''## 4.9. Choke-Point Results

### 4.9.1. Verification over the 41 registered tasks

{ver}

{UNIQUE}

### 4.9.2. Hotspots versus chokes

{B('### 5.11.3. Hotspots versus chokes')}

### 4.9.3. Node-level chokes and the technique risk matrix

{B('### 5.11.4. Node-level chokes and the technique risk matrix')}'''

remd = B('### 5.11.2. Remediation sets')
remd = apply(remd, [
    ('Over the 41 tasks, the top-3 remediation set of every method is effective on exactly 27 tasks: those with a single-edge choke.',
     'The remediation results belong to the original C5 study. The Q policies are the five C5 seeds, and the other methods are DP, Dijkstra, Topology Greedy and Myopic Greedy. They were not re-measured for T2. Over the 41 tasks, the top-3 remediation set of every method is effective on exactly 27 tasks: those with a single-edge choke.'),
    ('Table 64: Mean effect of removing each method’s top-3 edges, 615 runs',
     'Table 64: Mean effect of removing each method’s top-3 edges, original C5 study (615 runs); ΔP(goal) is the change in the goal-reaching probability of the return-optimal policy'),
    ('With an average baseline P(goal) of 0.6042 (DP), removing Q’s top-3 edges lowers the attacker’s success probability by 0.4809 on average, about 80% of the baseline.',
     'Before removal, the return-optimal policy reaches the goal with probability 0.6042 on average. After removing the C5 policy’s top-3 edges, this probability falls by 0.4809 on average, about 80% of the starting value.')], 'remd')
S410 = f'''## 4.10. Remediation Before–After Results

{remd}'''

sens = B('### 5.10.3. Sensitivity to simulation assumptions')
sens = apply(sens, [
    ('Two supplementary checks re-ran the same 15 identities as the learning reproduction under changed assumptions (C5, 50,000 episodes) and compared signs only (Table 61):',
     'Two supplementary checks re-ran the same 15 identities as the learning reproduction under changed assumptions and compared signs only (Table 61). They used C5 only (50,000 episodes); T2 was not run under these regimes. The two checks varied:'),
    ('Table 61: Q − Dijkstra / DP − Q per regime for the 15 sensitivity identities; mean over 3 manifests',
     'Table 61: C5 − Dijkstra / DP − C5 per regime for the 15 sensitivity identities; mean over 3 manifests'),
    ('The advantage of Q over the fixed plan on ACL, MIXED and FULL keeps its sign in every regime.',
     'The advantage of C5 over the fixed plan on ACL, MIXED and FULL keeps its sign in every regime.')], 'sens')
S411 = f'''## 4.11. Sensitivity Analyses

{sens}'''

d1 = '\n\n'.join(B(h) for h in ('### 5.8.1. Task', '### 5.8.2. Results', '### 5.8.3. Policy behavior at decision points', '### 5.8.4. Choke points'))
d2 = '\n\n'.join(B(h) for h in ('### 5.9.1. Task and metrics', '### 5.9.2. Comparison of policies on the same task', '### 5.9.3. Choke points'))
d2 = apply(d2, [
    ('The second phase of T2, with the smaller coefficient, removes most of the C5 error on this task: DP − Q falls from 13.52 to 0.18.',
     'The 150,000 further episodes of T2, with the smaller coefficient, remove most of the C5 error on this task: DP − Q falls from 13.52 to 0.18.'),
    ('This illustrates the variance under the 0.5/√n step size during phase 1.',
     'This is consistent with large estimation variance during phase 1, under the 0.5/√n step size.'),
    ('Figure 13 shows the checkpoint returns of the T2 jobs on the two Demos, with DP and Dijkstra as horizontal references and the phase boundary at 50,000 episodes.\n\n![Figure 13: Q-learning checkpoint returns of the T2 jobs on the two Demos](fig:fig5_4_demo_checkpoints)',
     'Figure 13 (Section 4.7.3) shows the checkpoint returns of the T2 jobs on the two Demos, with DP and Dijkstra as horizontal references and the phase boundary at 50,000 episodes.')], 'd2')
val = B('## 5.12. System Validation and Clean-Room Results')
S412 = f'''## 4.12. Demo and System Validation

The Demo jobs illustrate the application on the two lab collections. They use T2 for 200,000 episodes with Q seed 1 and manifest 20261104, and are not population evidence (Section 3.1).

### 4.12.1. Demo1

{d1}

### 4.12.2. Demo2

{d2}

### 4.12.3. System validation and clean-room results

{val}'''

S413 = '''## 4.13. Summary

- **Original C5 study.** C5 obtained higher expected returns than the fixed unit-cost shortest-path baseline on the multi-route profiles (+10.6 to +15.4) and a small loss on the single-chain KERBEROS profile. It stayed 1.149 below the optimum on average.
  - Against Dijkstra, the gain is significant on ACL and MIXED (Holm-adjusted p = 0.0078; a test added after the V4 plan).
  - Against the better of Dijkstra and Topology Greedy, the primary V4 test, no profile is significant.
- **Paired T2 evaluation on the same identities.** T2 was at least as good as C5 on all 41 tasks and was 0.189 below the optimum on average. It was significant against both Dijkstra and the best baseline on ACL, GPO and MIXED, and significantly better than C5 on ACL and MIXED (not on GPO: Holm p = 0.0625). It was also less variable across seeds. The comparison combines schedule and training budget, and it is a paired evaluation on the same graph, not an external holdout.
- **Choke points.** The verification found 67 per-task chokes on 14 distinct edges, and 18 minimal cut sets, all proven by the fixed point. Policy hotspots and policy-based remediation sets are not a substitute for this verification: remediation sets were effective only on the 27 tasks that have a single-edge choke.
- **Reproducibility.** The C5 study, the verification and the sensitivity analyses were re-executed with identical results, and a clean clone of the release commit reproduces the Demo result.'''

CH4 = '\n\n'.join(['# CHAPTER 4 - EXPERIMENTS AND RESULTS', S41, S42, S43, S44, S45, S46, S47, S48, S49, S410, S411, S412, S413])
write('CHAPTER_4_DRAFT.md', CH4)
