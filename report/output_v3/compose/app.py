import csv
from common import body as _body, read, remap, apply, write

A = 'APPENDIX_DRAFT.md'
src = read(A)
appA = src[:src.index('# APPENDIX B')].strip()
appA = remap(appA)
appA = apply(appA, [('Appendix A - Reproducibility record'.upper()[:0] + '# APPENDIX A - REPRODUCIBILITY RECORD',
                     '# APPENDIX A - REPRODUCIBILITY RECORD\n\n## A.1. Code versions, digests and plans')], 'appA')
CMDS = r'''## A.2. Evidence folders and reproduction commands

The evidence of the 2026-11-14 runs is stored in the project workspace under `outputs/review3/`. These folders are excluded from version control by the repository’s `.gitignore`, so they are not part of the release commit. They are identified here by path and by the digests recorded in their summary files. All commands are run from the repository root with Python 3.14.8 on Windows.

| Evidence | Folder | Commands |
|---|---|---|
| Re-run of the 615 C5 runs | `outputs/review3/v4_full_rerun_20261114` | `python -B -X utf8 outputs/review3/v4_full_rerun_20261114/rerun615.py run K 8` for K = 0…7, then `… rerun615.py finalize` |
| Choke verification of the 41 tasks | `outputs/review3/v4_full_rerun_20261114/choke` | `python -B -X utf8 scripts/r3_probes/v4_verified_choke_run.py --out outputs/review3/v4_full_rerun_20261114/choke --tasks 0-40`, then `scripts/r3_probes/v4_verified_choke_report.py --out` (same folder) |
| Sensitivity analyses | `…/v4_full_rerun_20261114/pfpd`, `…/reward` | `v4_pfpd_sensitivity_rerun.py gate`, `run`, `finalize`; the same for `v4_reward_sensitivity_rerun.py` |
| Number audit | `outputs/review3/v4_full_rerun_20261114` | `audit_tables.py rerun`, `audit_dev_tables.py`, `test_q_vs_dijkstra.py`, `choke_unique.py` |
| T2 on the 615 identities | `outputs/review3/v4_t2_registered_tasks_20261114` | `python -B -X utf8 outputs/review3/v4_t2_registered_tasks_20261114/run_t2_615.py run K 8` for K = 0…7, then `… run_t2_615.py finalize`; `seed_variance.py` |

The C5 re-run, the choke recomputation and the sensitivity runs reuse the project’s locked scripts unchanged except for their output folder. The T2 runner uses the production T2 contract of the analysis service and the registered task builder and evaluator.'''

# Appendix B with softened wording
appB = src[src.index('# APPENDIX B'):].strip()
appB = remap(appB)
appB = apply(appB, [
    ('## B.1. Root cause of instability', '## B.1. Diagnosis of the C5 instability'),
    ('The cause is estimation variance under the step size 0.5/√n. This step size violates the second Robbins–Monro condition required for convergence of tabular Q-learning [10], [12] (Section 3.7.5), and the terminal rewards (+99 / −1 / −51) are far apart. On Demo2:',
     'The diagnosis points to estimation variance under the step size 0.5/√n. This schedule does not satisfy the square-summability condition of the classical convergence theorem for tabular Q-learning [10], [12] (Section 3.7.5), and the terminal rewards (+99 / −1 / −51) are far apart. The diagnosis identifies the step size as an important factor; it does not isolate it from other factors such as exploration coverage. On Demo2:'),
    ('consistent with the root-cause analysis of Section B.1.', 'consistent with the diagnosis of Section B.1.')], 'appB')

# Appendix C: per-task results (generated from the stored result files)
rows = list(csv.DictReader(open(r'C:\Users\NguyenNhan\Desktop\A1\outputs\review3\v4_t2_registered_tasks_20261114\T2_TASKS.csv', encoding='utf8')))
short = {'ACL_PROFILE': 'ACL', 'KERBEROS_PROFILE': 'KERBEROS', 'GPO_PROFILE': 'GPO', 'MIXED_PROFILE': 'MIXED', 'FULL_PROFILE': 'FULL'}
f = lambda v: f'{float(v):.3f}'.replace('-', '−')
lines = ['| Task | Profile | C5 | T2 | Dijkstra | Topology Greedy | DP | T2 − C5 | DP − T2 |', '|---|---|---|---|---|---|---|---|---|']
for r in rows:
    lines.append(f"| {int(r['task_index']):02d} | {short[r['profile']]} | {f(r['c5'])} | {f(r['t2'])} | {f(r['dij'])} | {f(r['tg'])} | {f(r['dp'])} | "
                 f"{f(float(r['t2']) - float(r['c5']))} | {f(float(r['dp']) - float(r['t2']))} |")
appC = '''# APPENDIX C - PER-TASK RESULTS

Table 9.?c lists the task means of C5, T2 and the reference methods for the 41 registered tasks. Each mean is over the 15 runs of a task (3 manifests × 5 Q seeds) for C5 and T2, and over the 3 manifests for the deterministic methods. The per-run rows (615 per configuration) are stored in `outputs/review3/v4_t2_registered_tasks_20261114/T2_ROWS.csv` and in the registered result rows (Appendix A).

Table 9.?c: Task-level mean expected return of C5, T2 and the reference methods on the 41 registered tasks

''' + '\n'.join(lines)

appD = '''# APPENDIX D - TESTING AND DEMO EVIDENCE

Table 9.?d lists the identifiers of the two Demo jobs that are reported in Section 4.12. Section 3.12.4 describes the test suite, and the validation table of Section 4.12 reports the release tests, browser tests and clean-room results. The values in Table 9.?d are taken from the stored readiness record `outputs/review3/rl_goal_a_v4_t2_demo_readiness_v1/DEMO_READINESS.json`; the fallback row of Demo2 under C5 in the same record is 7 of 49 decisions.

Table 9.?d: Demo job records of the T2 release

| Item | Demo1 | Demo2 |
|---|---|---|
| ZIP SHA-256 (prefix…suffix) | ffd4c550…b480 | 0cd16471…7232 |
| Entry → target | RLD1.ENTRY → Domain Admins | RLD2.ENTRY → Domain Admins |
| Q-policy contract | T2 Staged (200,000 episodes) | T2 Staged (200,000 episodes) |
| Job identifier (readiness run) | d4108c4808fc0f456bb0d91371ff0aaa | 0ad1dc9560e18245efa1ecb6c43a159b |
| Q digest (T2 final, prefix) | 378576bca5fe47ea… | 4f9f4e7501d907e2… |
| Run time (readiness run) | 222.3 s | 60.9 s |
| T2 / Dijkstra / DP return | 56.4938 / 50.3272 / 56.4938 | 27.2155 / 24.3299 / 27.3943 |
| Unseen-state fallback | 0 of 13 decisions | 0 of 13 decisions |'''

write('APPENDIX_DRAFT.md', '\n\n'.join([appA, CMDS, appB, appC, appD]))
