"""Appendices A-E for v3.2. Existing blocks of the v3.1 appendix are reused verbatim (sliced by heading); new blocks are
written from the frozen-commit records, the stored T2 SUMMARY.json (SHA 6491b04d...), CHOKE_UNIQUE.json (SHA 82ae8741...)
and the Demo3 evidence snapshot (manifest SHA b862f058...)."""
import json
from pathlib import Path

from mdpatch import MD, LOG

F = 'APPENDIX_DRAFT.md'
A1 = MD.parents[2]
old = (MD / F).read_text(encoding='utf8')


def block(start, end):
    i = old.index(start)
    j = old.index(end, i + len(start)) if end else len(old)
    return old[i:j].rstrip('\n') + '\n'


a1_body = block('This appendix lists the identifiers', '## A.2. Evidence package')
a2_body = block('The result files of the runs of 2026-11-14', '# APPENDIX B')
b_intro = block('This appendix gives the details of the development rounds', '## B.1.')
b1 = block('## B.1. Diagnosis of the C5 instability', '## B.2.')
b2 = block('## B.2. K-round and K4 results', '## B.3.')
b3 = block('## B.3. T2 development round', '## B.4.')
b4 = block('## B.4. Out-of-sample check', '## B.5.')
b5 = block('## B.5. Demo-readiness check', '## B.6.')
b6_table = block('Table 50: Demo1, decisions of the T2 policy', '# APPENDIX C')
c_body = block('Table 9.?c lists the task means', '# APPENDIX D')
d_table = block('Table 9.?d: Demo job records of the T2 release', None)

# B.3 without the removed checkpoint figure (its source image is not in the workspace)
b3 = b3.replace('Figure 16 shows the checkpoint curves of T2 on the development tasks (mean DP − Q, median seed standard deviation and median unseen fallback).\n\n', '')
b3 = b3.replace('![Figure 16: T2 checkpoints on the 21 development tasks (descriptive)](fig:fig5_3_t2_checkpoints)\n\n', '')
assert 'Figure 16' not in b3
b2 = b2.replace('The plan digests of all rounds are listed in Appendix A.', 'The plan digests of all rounds are listed in Appendix A.3.')
a1_body = a1_body.replace('| Final code version described in Chapter 4 | commit d333dd2 |',
                          '| Code version of the full re-run and evidence package (2026-11-14) | commit d333dd2 |\n'
                          '| Frozen code version (2026-11-15) | commit c0dd693 (Appendix A.1) |')
a2_body = a2_body.replace('The code, the configuration and the research dataset are not in the package because they are in the release commit (d333dd2, branch tago).',
                          'The code, the configuration and the research dataset are not in the package because they are in the release commit (d333dd2, branch tago); '
                          'the frozen commit c0dd693 keeps the same model and Demo source digests and the same 615 registered rows (Appendix A.1).')

# ---- T2 tests with the supplementary Wilcoxon (stored values, not recomputed)
summ_path = A1 / 'report/RL_ADPath_Evidence_Package_v3/outputs/review3/v4_t2_registered_tasks_20261114/SUMMARY.json'
import hashlib
assert hashlib.sha256(summ_path.read_bytes()).hexdigest().startswith('6491b04d'), 'T2 SUMMARY.json digest changed'
S = json.loads(summ_path.read_text(encoding='utf8'))['tests']
FAM = {'T2_minus_Dijkstra': 'T2 − Dijkstra', 'T2_minus_best': 'T2 − best baseline', 'T2_minus_C5': 'T2 − C5'}
PROF = {'ACL_PROFILE': 'ACL', 'KERBEROS_PROFILE': 'KERBEROS', 'GPO_PROFILE': 'GPO', 'MIXED_PROFILE': 'MIXED'}


def p(v):
    return f'{v:.5f}'.rstrip('0').rstrip('.') if v >= 0.001 else f'{v:.2e}'


rows = []
for fam, label in FAM.items():
    for prof, pl in PROF.items():
        v = S[fam][prof]
        rows.append(f"| {label} | {pl} | {v['nonzero']} | {v['mean']:.3f} | {v['median']:.3f} | [{v['t95'][0]:.3f}, {v['t95'][1]:.3f}] | "
                    f"{p(v['perm_p'])} | {p(v['holm_p'])} | {p(v['wilcoxon_p'])} |")
t2_table = '\n'.join(rows)

cu_path = A1 / 'report/RL_ADPath_Evidence_Package_v3/outputs/review3/v4_full_rerun_20261114/CHOKE_UNIQUE.json'
assert hashlib.sha256(cu_path.read_bytes()).hexdigest().startswith('82ae8741'), 'CHOKE_UNIQUE.json digest changed'
CU = json.loads(cu_path.read_text(encoding='utf8'))
bt = CU['choke_unique_edges_by_type']

text = f'''# APPENDIX A - REPRODUCIBILITY RECORD AND CODE FREEZE

## A.1. Code freeze

The software described in Chapters 3 and 4 is frozen as one commit with an annotated tag. Table 9.?fz lists its identifiers. The frozen source archive was built from the working-tree bytes of that commit, because four source files are stored with Windows line endings and the Demo source digest is computed over those bytes.

Table 9.?fz: Code-freeze identifiers

| Item | Value |
|---|---|
| Commit | c0dd693153a57e58f4a80d512859d189240e13ee |
| Tag | goal-a-v4-demo-freeze-20261115 |
| Model version / digest | a3-capabilities-v4-goal-a-gpo / 158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719 |
| Demo analysis source digest | 0ea3f1d7cb234e2a08c7fb6a01879992fddbf9c269580eb3a37f950df4bcbe84 |
| C5 configuration digest | e499e2b525221b64d4374c99c19793fa8ed195f07aa28b7fefd2667b0496a0af |
| Frozen source archive (SHA-256) | 3d05e594e2cfdf94abdd01a1aa1cb7e256d8c1ffb1de2d434964becacf705554 |
| Acceptance of the frozen package | Table 4.?fa (Section 4.12.4) |

## A.2. Contracts

Table 9.?ct lists the contract identifiers that every result record and export carries. A result whose contracts differ from these is never reused for a new request.

Table 9.?ct: Contract identifiers of the frozen system

| Contract | Identifier |
|---|---|
| Demo analysis | goal-a-v4-demo-h8-four-methods-v2 (H = 8, FULL_PROFILE, manifest seed 20261104) |
| Method set | goal-a-v4-demo-four-method-v1 (Q-learning, Dijkstra, Myopic Greedy, DP) |
| Myopic Greedy | myopic-greedy-v1 |
| Q-policy (new Demo jobs) | goal-a-v4-demo-q-policy-t2-staged-v1; schedule staged-c5-50k-k1-150k-v1; 200,000 episodes |
| Reward | C5 Frozen (−1 / +100 / −50) |
| Choke verification | goal-a-v4-verified-choke-v1 |
| Goal slice | goal-a-v4-conservative-gpo-slice-v1 |
| Structural pair verification | goal-a-v4-structural-pair-v1 |
| Dataset overview / aggregation | goal-a-v4-dataset-overview-v1 / goal-a-v4-overview-aggregation-v1 |
| Structural planner | goal-a-v4-structural-planner-v2 (goal-a-v4-structural-planner-v1 kept readable as history) |

## A.3. Code versions, digests and plans

{a1_body}
## A.4. Evidence package and reproduction commands

{a2_body}
## A.5. Report evidence snapshot

The report evidence is kept apart from the code freeze. The Demo3 overview and its two deep-analysis jobs were copied, with a SHA-256 check of every file before and after the copy, into the folder `outputs/review3/rl_goal_a_v4_automatic_overview_v1/demo3_evidence/`. Version control excludes this folder, so the snapshot is **not** part of commit c0dd693. It has its own manifest (`DEMO3_EVIDENCE_MANIFEST.json`, SHA-256 b862f0586f38741cf1bd76ad718b663e76ae341a5c27e1a987cdedf57088e1e8), which records for each file its original path, both digests and its size, and for each job its identity checks. The snapshot is engineering evidence and is not part of the registered 615 runs. Appendix E summarizes its content. The figure sources of this report (draw.io diagrams, chart scripts and their CSV data) are delivered as separate report files and are likewise not part of the frozen commit.

## A.6. Technical Draw.io artifact

The detailed 86-node workflow of the system is delivered as an editable technical Draw.io artifact (`RL_ADPath_Overall_Architecture_v4.drawio`). It is not reproduced in this report: at A4 or A3 size its labels would fall below a legible text size. Figure 3.?la, Figure 3.?wf, Figure 3.?ap and Figure 3.?cv are simplified views of parts of it.

# APPENDIX B - POLICY DEVELOPMENT HISTORY

{b_intro}
{b1}
{b2}
{b3}
{b4}
{b5}
## B.6. Failed gates and the release decision

Table 9.?fg collects every locked gate that a candidate failed. None of them was changed after its result was known.

Table 9.?fg: Failed gates of the development, validation and readiness rounds

| Round | Gate | Requirement | Recorded value | Outcome |
|---|---|---|---|---|
| K round | G9 | runtime at most 600 s under a 10-process load | K2 and K3 up to 716 s | failed (K1 frozen, development only) |
| K4 hybrid | G1, G2, G4, G5, G6, G8 | gates against K1 | all three K4 candidates failed these gates | NO_HYBRID_PROMOTION |
| T2 Staged | G5 | median Q − Dijkstra of T2 at least that of K1-50k | 13.2802 < 13.2923 | NO_STAGED_PROMOTION |
| T2 OOS validation | V1 | a fresh external holdout of at least 20 tasks | none (same graph, by construction) | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| T2 OOS validation | V7 | median Q − Myopic Greedy > 0 | 0 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| Demo readiness | D4 | no crash and a fallback rate no higher than that of the C5 job | VerifiedChoke v2: 6/56 (T2) against 3/42 (C5 job) | T2_DEMO_DEPLOYMENT_FAILED |

The later release of T2 for new Demo jobs (T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION) was a recorded, post-hoc engineering decision. It does not turn any failed gate into a pass (Section 4.7.2).

# APPENDIX C - DETAILED STATISTICAL RESULTS

## C.1. Per-task results

{c_body}
## C.2. Tests of the paired T2 evaluation

Table 9.?tt lists the stored results of the three comparison families of the paired T2 evaluation (procedure in Table 3.?st). The exact Wilcoxon p-values are supplementary statistics only; the decisions use the Holm-adjusted permutation p-values.

Table 9.?tt: Paired T2 evaluation, task-level tests per profile (10 tasks each; non-zero = tasks with a difference above 10⁻⁹)

| Comparison | Profile | Non-zero | Mean | Median | 95% t-interval | Permutation p | Holm p | Wilcoxon p (supplementary) |
|---|---|---|---|---|---|---|---|---|
{t2_table}

The C5 tests are given in full in Table 59 and Table 5.?d (Section 4.8).

# APPENDIX D - CHOKE AND REMEDIATION DETAILS

## D.1. Distinct chokes and cut sets of the 41 registered tasks

Table 9.?du summarizes how the per-task results of Section 4.9.1 map to distinct edges.

Table 9.?du: Per-task and distinct chokes and cut sets on the 41 registered tasks

| Quantity | Value |
|---|---|
| Per-task verified chokes / tasks with a choke | {CU['chokes_task_level']} / {CU['tasks_with_choke']} |
| Distinct choke edges | {CU['chokes_unique_edges']} (KERBEROAST {bt['KERBEROAST']}, ADD_MEMBER {bt['ADD_MEMBER']}, GRANT_RIGHT {bt['GRANT_RIGHT']}, SESSION_CREDENTIAL_ACCESS {bt['SESSION_CREDENTIAL_ACCESS']}) |
| Proof of the chokes | full-model fixed point in {CU['choke_proof_methods']['monotone_fixed_point_closure_any_horizon']} of {CU['chokes_task_level']} |
| Largest number of tasks sharing one choke edge | {CU['most_shared_choke_edge_task_count']} |
| Per-task minimal cut sets / tasks with a cut set | {CU['cut_sets_task_level']} / {CU['tasks_with_cut_set']} |
| Distinct cut sets / distinct edges in cut sets | {CU['cut_sets_unique']} / {CU['edges_in_cut_sets_unique']} |
| Proof of the cut sets | full-model fixed point in {CU['cut_set_proofs']['FULL_MODEL_UNREACHABLE|monotone_fixed_point_closure_any_horizon']} of {CU['cut_sets_task_level']} |

## D.2. Decisions of the T2 policy on Demo1

{b6_table}
## D.3. Minimal cut sets of the Demo3 representatives

Table 9.?dc lists the verified minimal two-edge cut sets of the two Demo3 representatives (Section 4.12.3). Each set makes Domain Admins unreachable within H = 8 when both edges are removed, while neither edge alone does; every set is proven by the full-model fixed point.

Table 9.?dc: Verified minimal two-edge cut sets of the Demo3 representatives

| Pair | Edge 1 | Edge 2 | ΔP(goal) |
|---|---|---|---|
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN02 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | GPO_APPLY_HOST: GPO → RLAD-WIN02 | 0.4171 |
| RLN3.SVCB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | 0.4171 |
| DUNG.USER | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.8365 |

“GPO” is the GPO RLAD-DEMO3-KG-3X2. The MemberOf relations RLN3.DAA → Domain Admins and RLN3.DAB → Domain Admins, and the membership of DUNG.USER in GG_LAB_COLLECTORINVENTORYADMINS that gives it the AdminTo rights, are reported as supporting relations and never as action chokes.

# APPENDIX E - DEMO3 PROVENANCE AND SYSTEM-VALIDATION SUMMARY

## E.1. Demo3 dataset and overview

Table 9.?eo lists the identifiers of the Demo3 dataset and of the overview from which planner v2 derived its plan.

Table 9.?eo: Demo3 dataset and overview identifiers

| Item | Value |
|---|---|
| ZIP (SHA-256) | bf13d6ba6d844bedb61b0678009d73ee80dfd4d41349e2c91d16f0ee763e53d0 |
| SharpHound collector / data format | 2.17.1.0 / version 6 |
| Overview identifier / contract | f5157cad486c24bc92a60e3b91d99a9c / goal-a-v4-dataset-overview-v1 |
| Scope | 37 enabled entries (3 disabled excluded) × 1 Domain Admins target; same-domain pairs; H = 8; FULL_PROFILE |
| Coverage | 37 of 37 pairs concluded |
| Overview record (SHA-256) | 59aa20738e8f75264701cf6b95e5e3f03fa0c212273638d0d6cc5ddf612dbb1a |
| Evidence manifest (SHA-256) | b862f0586f38741cf1bd76ad718b663e76ae341a5c27e1a987cdedf57088e1e8 |

## E.2. Deep-analysis jobs

The two deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid. Table 9.?ej lists their records.

Table 9.?ej: Demo3 deep-analysis job records

| Item | Primary choke representative | Bypass control representative |
|---|---|---|
| Pair | RLN3.SVCB → Domain Admins | DUNG.USER → Domain Admins |
| Job identifier | fa2a94988ae54617ae4441a8b7aa9629 | 177e0789f23e447582cc5cdfda1fa6ef |
| Planner version when the job was created | goal-a-v4-structural-planner-v1 | goal-a-v4-structural-planner-v1 |
| Role under planner v2 | primary choke representative (unchanged) | bypass control representative (unchanged) |
| d* / actions in the universe | 5 / 11 | 2 / 14 |
| Q-policy contract / episodes / Q seed | T2 Staged / 200,000 / 1 | T2 Staged / 200,000 / 1 |
| Q digest (T2 final, prefix) | 6632c4d159ccf077… | 90828aa4cdaea25b… |
| Result record (SHA-256 prefix) | be1eae2c082273eb… | d5c02d8275056944… |
| Cache key (prefix) | 8351e5a1166d2d86… | 813d60e3437de13c… |
| Identity checks against the frozen runtime | 17 of 17 passed | 17 of 17 passed |
| Classification | engineering Demo evidence, not part of the registered 615 runs | engineering Demo evidence, not part of the registered 615 runs |

## E.3. Demo1 and Demo2 job records

Table 9.?d lists the identifiers of the two Demo jobs that are reported in Sections 4.12.1 and 4.12.2. The values are taken from the stored Demo-readiness record (file `DEMO_READINESS.json` of the evidence package, Appendix A.4). In the same record, the C5 policy on Demo2 fell back in 7 of 49 decisions.

{d_table}
## E.4. System-validation summary

The validation of the T2 release and of the full re-run is reported in Table 65, the acceptance checks of the frozen package in Table 4.?fa and the regression run of the whole repository in Table 4.?fr (Section 4.12.4). The acceptance checks passed; the repository regression has 5 failed tests and 24 errors in the backend and 1 failed test in the frontend, which relate to historical or moved fixtures and pre-existing conditions.
'''
(MD / F).write_text(text, encoding='utf8', newline='\n')
LOG.append({'file': F, 'section': 'Appendices', 'kind': 'section',
            'note': 'Appendices reorganized: A (code freeze, contracts, digests and plans, evidence package and commands, report evidence snapshot, Draw.io artifact reference); B (policy development history, new B.6 failed-gates table; checkpoint figure removed); C (per-task results; T2 tests with supplementary Wilcoxon from the stored SUMMARY.json); D (distinct chokes from CHOKE_UNIQUE.json, Demo1 decisions moved from B.6, Demo3 cut sets); E (Demo3 dataset, overview and job provenance; Demo1/Demo2 job records; validation summary).'})
