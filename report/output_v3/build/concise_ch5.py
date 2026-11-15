"""Concision pass, Chapter 5 and 6 (no result number changed). Tables 42 and 50 are moved to Appendix B."""
import re

D = r'C:\Users\NguyenNhan\Desktop\A1\report\output'
P5, P6, PA = D + r'\CHAPTER_5_DRAFT.md', D + r'\CHAPTER_6_DRAFT.md', D + r'\APPENDIX_DRAFT.md'
s = open(P5, encoding='utf8').read()


def table_block(label, text):
    m = re.search(r'Table ' + label + r': [^\n]*\n\n(?:\|[^\n]*\n)+', text)
    assert m, label
    return m


def drop_table(label, text, replacement=''):
    m = table_block(label, text)
    return text[:m.start()] + replacement + text[m.end():]


moved = {}
for lab in ('42', '50'):
    m = table_block(lab, s)
    moved[lab] = m.group(0)
    s = s[:m.start()] + s[m.end():]

NEW_54 = '''## 5.4. Dataset and Task Composition

### 5.4.1. Research dataset

ADSynth generates Active Directory attack graphs that follow Microsoft’s tiered administration model and writes them in a JSON format that can be loaded into BloodHound [11]. The research dataset of this project (ADSynth V2) was built from a frozen ADSynth graph generated with seed 20261107. It has 387 nodes and 1,702 edges, including 80 labeled augmentation edges that were added so that Kerberos and GPO techniques occur in the tasks. Independent builds of the dataset are byte-identical; its digest is listed in Appendix A.

The dataset is **one synthetic graph**. The registered tasks, the development tasks and the OOS tasks are all drawn from it.

### 5.4.2. Task sets

Table 35: Task sets and their roles

| Set | Tasks | Runs | Policy | Role |
|---|---|---|---|---|
| Registered study | 41 (ACL 10, KERBEROS 10, GPO 10, MIXED 10, FULL 1) | 41 × 3 manifests × 5 Q seeds = 615 | C5, 50,000 episodes | scientific |
| Development | 21 (D01–D21), disjoint from the 41 | 5 seeds per task per candidate (K round 420 runs; K4 525; T2 105 new runs) | K0–K3, K4-A/B/C, T2 | selection (non-confirmatory) |
| OOS (same graph) | 49 (O01–O49) | 49 × 3 seeds = 147 per policy | T2, C5-50k, K1-50k | descriptive validation |
| Demo datasets | Demo1, Demo2, VerifiedChoke v2 | 1 job each (Q seed 1) | T2 (production), C5/K1 references | engineering illustration |

The development and OOS tasks are disjoint from the registered tasks but come from the same graph. The OOS check is therefore a within-dataset check, not an external holdout.

### 5.4.3. Demo datasets

Demo1 and Demo2 were collected from the team’s controlled Active Directory lab (domain AD.RLADPATH.COM) using SharpHound (collector version 2.17.1.0, collection methods Default and LoggedOn, November 2026). The lab objects were provisioned so that each Demo contains alternative routes and choke points. VerifiedChoke v2 is a SharpHound-format demonstration dataset: it carries the same collection identifier as Demo2 but contains additional objects that create several routes and one designed choke, and its construction record is not part of the project evidence, so its exact provenance is not stated further. The SHA-256 digests of the three ZIP archives are listed in Appendix A.

The three Demo datasets are small, were designed for illustration and were viewed many times during development. They are **not** a holdout, and results on them do not indicate performance on arbitrary AD environments.

'''
s, n = re.subn(r'## 5\.4\. Dataset and Task Composition\n.*?(?=## 5\.5\.)', lambda m: NEW_54, s, flags=re.S)
assert n == 1

R = [
    ('The chapter answers RQ1–RQ4 of Table 1. Table 33 shows where each answer is found and which evidence layer may support it.',
     'The chapter answers RQ1–RQ4 of Table 1: RQ1 in Sections 5.6 and 5.14, RQ2 in Sections 5.6 and 5.12, RQ3 in Sections 5.6–5.8, and RQ4 in Sections 5.9–5.11 and 5.13. Demo results are never used as population claims, and occupancy is never used as proof of a choke.'),
    ('Statistical tests use the task (Section 3.11.2). Table 36 recalls how to read the main differences.',
     'Statistical tests use the task (Section 3.11.2). A positive Q − Dijkstra or Q − Myopic difference means that the learned policy obtains a higher expected return than the fixed fewest-hop plan or the one-step policy; Q − best baseline compares Q with the better of Dijkstra and Topology Greedy in the 615 study; DP − Q is the return left unexploited by Q and is non-negative by construction.'),
    ('Four candidates were pre-registered on 21 development tasks × 5 seeds (Table 40); the plan digests of all rounds are listed in Appendix A.',
     'Four candidates were pre-registered on 21 development tasks × 5 seeds: K0 (the C5 control, 50,000 episodes), K1 (α = 0.1/√n, 50,000 episodes), K2 (C5 with 200,000 episodes) and K3 (α = 0.1/√n with 200,000 episodes). The plan digests of all rounds are listed in Appendix A.'),
    ('Table 42 gives the T2 result on each development task, as the mean over 5 seeds.',
     'The T2 result on each development task (mean over 5 seeds) is given in Table 42 in Appendix B.'),
    ('Table 44 breaks the OOS tasks down by technique family and by the number of representative routes. It is computed from the locked OOS results, with seed means per task.',
     'By stratum (task means over 3 seeds), the 42 single-route KERBEROAST + ACL tasks (d* = 3) give a mean Q − Dijkstra of 7.358 for T2 and 7.048 for C5-50k, a mean DP − Q of 0.006, Q = DP on 40 tasks, Myopic = DP on 34 tasks and a mean Q − Myopic of 1.101. The 3 KERBEROAST + ACL tasks with two or more routes give 20.636 / 17.674, DP − Q 0.385, no task with Q = DP or Myopic = DP and Q − Myopic 9.976. The 4 KERBEROAST + GPO + ACL tasks with two or more routes give 17.655 / 15.445, DP − Q 0.224, Q = DP on 1 task, no task with Myopic = DP and Q − Myopic 3.785.'),
    ('A locked Demo-readiness plan was written after the development and OOS results were known. It ran T2 once on each Demo with seven conditions, D1–D7 (Table 45).',
     'A locked Demo-readiness plan was written after the development and OOS results were known. It ran T2 once on each Demo with seven conditions fixed before the runs: D1 Q > Dijkstra; D2 Q ≤ DP; D3 no initial STOP when DP > 0; D4 no crash and a fallback rate no higher than that of the C5 job; D5 the selector chose the locked task; D6 graph and MemberOf unchanged; D7 chokes, coverage and baselines unchanged.'),
    ('The Q diagnostics record every decision state that the greedy T2 policy reaches in exact evaluation, together with the learned Q-values. Table 50 lists them for Demo1 and makes the adaptive behavior concrete.',
     'The Q diagnostics record every decision state that the greedy T2 policy reaches in exact evaluation, together with the learned Q-values; Table 50 in Appendix B lists them for Demo1. They make the adaptive behavior concrete.'),
    ('Demo2 is the task on which the C5 instability was found. Table 53 compares the three policy contracts on exactly the same job settings.',
     'Demo2 is the task on which the C5 instability was found. With exactly the same task, H, manifest and Q seed, the C5 policy (50,000 episodes) obtained 13.8781 (DP − Q = 13.5162; unseen fallback 7/49 = 0.143), the K1 policy (50,000 episodes) obtained 24.3299, equal to Dijkstra (DP − Q = 3.0644; fallback 0/6), and the final T2 policy (200,000 episodes) obtained 27.2155 (DP − Q = 0.1787; fallback 0/13). The T2 checkpoint at 50,000 episodes is identical to the C5 job (13.8781, same Q digest; Appendix A).'),
    ('The second phase of T2, with the smaller coefficient, removes most of the C5 error on this task: DP − Q falls from 13.52 to 0.18. The T2 learning curve is not monotone. Its checkpoint returns are listed in Table 54.',
     'The second phase of T2, with the smaller coefficient, removes most of the C5 error on this task: DP − Q falls from 13.52 to 0.18. The T2 learning curve is not monotone: its checkpoint returns are 26.01, 21.48, 17.52, 22.87 and 13.88 after 1,000, 5,000, 10,000, 25,000 and 50,000 episodes, and 27.22 after 200,000 (Figure 13).'),
    ('This illustrates the variance under the 0.5/√n step size during phase 1.\n', 'This illustrates the variance under the 0.5/√n step size during phase 1.\n'),
    ('The base range of the failure and detection probabilities, U(0, 0.2), is the independent setting of [18], and the base reward weights follow [13]. Two supplementary checks re-ran the same 15 identities as the learning reproduction under changed assumptions (C5, 50,000 episodes), and compared signs only (Table 60):',
     'The base range of the failure and detection probabilities, U(0, 0.2), is the independent setting of [4], and the base reward weights follow [13]. Two supplementary checks re-ran the same 15 identities as the learning reproduction under changed assumptions (C5, 50,000 episodes) and compared signs only (Table 61):'),
    ('The advantage of Q over the fixed plan on ACL, MIXED and FULL keeps its sign in every regime.',
     'The advantage of Q over the fixed plan on ACL, MIXED and FULL keeps its sign in every regime. KERBEROS stays at zero except in the wide p_f/p_d regime (positive). GPO is negative in the base, narrow and detection −25 regimes and positive in the wide, detection −100 and step −5 regimes.'),
    ('The same contract was applied to the three Demo jobs. Table 63 summarizes the coverage of the verification in each job, as recorded in the exports.',
     'The same contract was applied to the three Demo jobs. All eligible candidates were checked (Demo1 5/5, Demo2 7/7, VerifiedChoke v2 16/16, with one invalid endpoint excluded), with 18, 25 and 126 counterfactuals and runtimes of 1.0, 1.5 and 6.6 s. The verification found 2, 2 and 1 verified chokes, 3, 5 and 12 high-impact edges, 0, 0 and 3 hotspot-only edges, and 2, 1 and 0 minimal cut sets of size 2, with no inconclusive verdict.'),
    ('or trains defenders with deep RL [6];', 'or co-trains a reinforcement-learning attacker and an RL-assisted evolutionary defender on dynamic AD graphs [6];'),
    ('| External | One synthetic dataset (ADSynth V2, 387 nodes) plus three small Demo labs; no real enterprise AD [11] |',
     '| External | One synthetic dataset (ADSynth V2, 387 nodes) plus three small Demo datasets; no real enterprise AD [11] |'),
]
miss = []
for a, b in R:
    if a not in s:
        miss.append(a[:90])
    s = s.replace(a, b)
for lab in ('33', '36', '40', '44', '45', '48', '53', '54', '60', '63'):
    s = drop_table(lab, s)
open(P5, 'w', encoding='utf8').write(s)
print('ch5 missing', miss)

# Chapter 6
t = open(P6, encoding='utf8').read()
R6 = [
    ('The Demo datasets are three small synthetic labs.', 'The three Demo datasets are small illustration datasets (Section 5.4.3).'),
    ('A new SharpHound collection from a real AD lab, never uploaded before,', 'A new SharpHound collection from an AD environment that was not used during development,'),
]
for a, b in R6:
    if a not in t:
        print('ch6 missing', a[:80])
    t = t.replace(a, b)
m = re.search(r'Table 67: [^\n]*\n\n(?:\|[^\n]*\n)+', t)
rows = [r for r in m.group(0).split('\n')[4:] if r.startswith('|')]
items = []
for r in rows:
    c = [x.strip() for x in r.strip('|').split('|')]
    items.append(f'- **{c[0]}.** {c[1]} ({c[2]}; {c[3]}).')
t = t[:m.start()] + '\n'.join(items) + '\n' + t[m.end():]
t = re.sub(r'Table 67 (summarizes|lists)[^.]*\.\s*', '', t)
open(P6, 'w', encoding='utf8').write(t)
print('ch6 contributions as list:', len(items), 'remaining refs to Table 67:', t.count('Table 67'))

open(D + r'\_moved_tables.md', 'w', encoding='utf8').write(moved['42'] + '\n' + moved['50'])
print('moved tables saved')
