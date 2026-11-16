"""Assemble the shortened appendices of v3.3 (target 7-9 pages). Tables are copied verbatim from the v3.2 appendix; long
provenance material (commands, digest lists, per-run and per-task rows, Demo1 decisions, Demo1/Demo2 job records) is
referred to the accompanying evidence package."""
from pathlib import Path

SRC = Path('report/v3_2/md/APPENDIX_DRAFT.md').read_text(encoding='utf8').split('\n')
OUT = Path('report/v3_3/md/APPENDIX_DRAFT.md')
EV = 'Available in the accompanying evidence package.'


def tbl(caption_start, drop_rows=()):
    i = [k for k, ln in enumerate(SRC) if ln.startswith(caption_start)]
    assert len(i) == 1, caption_start
    i = i[0]
    j = i + 2
    block = [SRC[i], '']
    while j < len(SRC) and SRC[j].startswith('|'):
        if not any(SRC[j].startswith('| ' + d) for d in drop_rows):
            block.append(SRC[j])
        j += 1
    return '\n'.join(block)


md = f'''# APPENDIX A - REPRODUCIBILITY RECORD AND CODE FREEZE

## A.1. Code freeze and contracts

The software described in Chapters 3 and 4 is frozen as one commit with an annotated tag (Table 9.?fz). The frozen source archive was built from the working-tree bytes of that commit, because four source files are stored with Windows line endings and the Demo source digest is computed over those bytes. Table 9.?ct lists the contract identifiers that every result record and export carries; a result whose contracts differ is never reused.

{tbl('Table 9.?fz:')}

{tbl('Table 9.?ct:', drop_rows=('Myopic Greedy |', 'Goal slice |'))}

## A.2. Reproduction and evidence package

The code, configuration, and research dataset are contained in release commit d333dd2; frozen commit c0dd693 preserves the same model and Demo source digests and the same 615 registered rows. The result files of the runs of 2026-11-14, the 615 locked C5 result rows, the 615 T2 rows, the locked plans of every round, the analysis scripts and the Demo3 evidence snapshot are stored outside version control and are delivered as a separate evidence package with a SHA-256 digest of every file. A standard-library checker in the package recomputes the key numbers of Chapter 4 from the stored files (64 of 64 checks agree). The reproduction commands, the list of files, the digests of every artifact and plan, the per-run rows and the per-task means of the 41 tasks are not reproduced here. {EV}

The Demo3 overview and its two deep-analysis jobs were copied with a SHA-256 check of every file before and after the copy, under a manifest of their own (Appendix E). This snapshot is not part of commit c0dd693; it is engineering evidence and not part of the registered 615 runs.

## A.3. Technical overview of the logical architecture

Figure 9.?ov is the detailed 86-node view of the six phases summarized in Section 3.2.2. At A4 size its labels are too small to read in print; it is included as a technical overview, and the full-resolution PNG and the editable Draw.io file (RL_ADPath_Overall_Architecture_v4) are delivered with the report.

![Figure 9.?ov: Detailed end-to-end logical architecture of RL-ADPath, from SharpHound input and dataset-wide structural survey to per-pair deep analysis, exact choke verification, evidence storage, and report output](fig:arch_overall)

# APPENDIX B - POLICY DEVELOPMENT HISTORY

All rounds in this appendix are development evidence: they were used to choose a policy and cannot confirm it. The technical-closure round found no implementation bug behind the C5 instability (for example, the C5 job on Demo2 returned 13.8781 while DP was 27.3943); its diagnosis pointed to estimation variance under 0.5/√n with terminal rewards far apart (+99 / −1 / −51), without isolating the step size from other factors. Four candidates were then pre-registered on 21 development tasks × 5 seeds (K0 = C5, K1 with 0.1/√n, and both with 200,000 episodes as K2 and K3), followed by the K4 hybrid family and T2 (Table 41).

{tbl('Table 41:')}

Figure 9.?sc compares the step-size schedules of the development candidates.

![Figure 9.?sc: Step-size schedules compared during development (C5, K1, K4-B, T2)](fig:figB_schedules_full)

T2 was pre-registered with its own plan; in 105 new runs its checkpoint at episode 50,000 had the C5-50k Q SHA in 105/105 runs, and no run had Q > DP, an initial STOP, a crash or a timeout. It nevertheless failed gate G5 by about 0.012 on the median task, so the recorded outcome was “no staged promotion”. Over K1 its improvement is small and mixed, and it costs four times more episodes. The per-task T2 development results are {EV[0].lower() + EV[1:-1]}.

Before any Demo use, T2 was run unchanged on 49 further tasks of the same graph × 3 seeds (Table 43). The check is within-dataset, not external.

{tbl('Table 43:')}

The validation gate failed V1 (no fresh external holdout, by construction) and V7 (median Q − Myopic = 0, because 34 of the 49 tasks are single-route tasks on which Myopic Greedy equals DP). A locked Demo-readiness plan then ran T2 once on each Demo with seven conditions (Table 46); VerifiedChoke v2 is used only for its recorded gate outcome, because its construction record is not available.

{tbl('Table 46:')}

Table 9.?fg collects every locked gate that a candidate failed; none was changed after its result was known. The later release of T2 for new Demo jobs was a recorded, post-hoc engineering decision and does not turn any failed gate into a pass.

{tbl('Table 9.?fg:')}

# APPENDIX C - DETAILED STATISTICAL RESULTS

Table 9.?tt lists the stored results of the three comparison families of the paired T2 evaluation (procedure in Table 3.?st). The exact Wilcoxon p-values are supplementary statistics only; the decisions use the Holm-adjusted permutation p-values. The C5 tests are given in full in Table 59 and Table 5.?d (Section 4.8). The task-level means of the 41 tasks for every method are {EV[0].lower() + EV[1:-1]}.

{tbl('Table 9.?tt:')}

# APPENDIX D - CHOKE AND REMEDIATION DETAILS

{tbl('Table 9.?du:')}

Table 9.?dc lists the verified minimal two-edge cut sets of the two Demo3 representatives (Section 4.12.3); each set makes Domain Admins unreachable within H = 8 when both edges are removed, while neither edge alone does, and every set is proven by the full-model fixed point. “GPO” is the GPO RLAD-DEMO3-KG-3X2. The MemberOf relations to Domain Admins, and the membership that gives DUNG.USER its AdminTo rights, are supporting relations and never action chokes.

{tbl('Table 9.?dc:')}

# APPENDIX E - DEMO3 PROVENANCE

The two Demo3 deep-analysis jobs were originally created under a planner-v1 snapshot. After the planner-v2 correction, planner v2 independently selected the same two task identities with the same representative roles. No retraining was required because the full deep-analysis identities remained valid. Table 9.?eo and Table 9.?ej give the identifiers, and Table 9.?d gives the records of the Demo1 and Demo2 jobs reported in Section 4.12.1.

{tbl('Table 9.?eo:', drop_rows=('Overview record',))}

{tbl('Table 9.?ej:', drop_rows=('Cache key', 'Result record'))}

{tbl('Table 9.?d:')}
'''
OUT.write_text(md, encoding='utf8', newline='\n')
print('words', len(md.split()))
