"""v3 final-review patch, round 2: Appendix A.2 (evidence package, complete commands). Single-match replacements."""
import os
import re
import sys

MD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = os.path.join(MD, 'APPENDIX_DRAFT.md')
s = open(p, encoding='utf-8').read()
m = re.search(r'## A\.2\. Evidence folders and reproduction commands\n.*?(?=\n# APPENDIX B)', s, re.S)
if not m or s.count('## A.2. Evidence folders and reproduction commands') != 1:
    sys.exit('A.2 not found exactly once')
NEW = '''## A.2. Evidence package and reproduction commands

The result files of the runs of 2026-11-14, the 615 locked C5 result rows, the plans and the analysis scripts are stored under `outputs/review3/` in the project workspace. The repository's `.gitignore` excludes this folder, so the release commit alone is not enough to check these numbers. They are therefore delivered as a separate evidence package, `RL_ADPath_Evidence_Package_v3.zip` (1,945 files). Its files keep their repository paths, its `SHA256SUMS.txt` lists the digest of every file, and its README lists what is excluded and why. The code, the configuration and the research dataset are not in the package because they are in the release commit (d333dd2, branch tago).

The package contains a checker, `tools/verify_report_numbers.py`, which uses only the Python standard library. It recomputes the key numbers of Chapter 4 and Appendices C and D from the stored files: the C5 and T2 means, the task-level counts, the C5 − Dijkstra test, the fallback maxima, the seed variability, the choke counts and the Demo values. On the delivered package all 64 checks agree with the report. Table 9.?a lists the commands to re-run the experiments, run from the root of a checkout of the release commit with the package extracted into it, in PowerShell, with Python 3.14.8 and the packages of `requirements.txt`. The runners skip results that already exist, so a run from scratch first moves the stored results away (README of the package). This from-scratch procedure was not tested on the extracted package.

Table 9.?a: Commands to re-run the experiments of 2026-11-14 (repository root; `py` = `.venv\\Scripts\\python.exe -B -X utf8`)

| Evidence | Commands |
|---|---|
| Check the stored results (no training) | `python tools/verify_report_numbers.py` |
| C5 re-run of the 615 runs (8 shards) | `py outputs/review3/v4_full_rerun_20261114/rerun615.py run K 8` for K = 0, 1, 2, 3, 4, 5, 6, 7; then `py outputs/review3/v4_full_rerun_20261114/rerun615.py finalize` |
| T2 on the 615 identities (8 shards) | `py outputs/review3/v4_t2_registered_tasks_20261114/run_t2_615.py run K 8` for K = 0, 1, 2, 3, 4, 5, 6, 7; then `py outputs/review3/v4_t2_registered_tasks_20261114/run_t2_615.py finalize` and `py outputs/review3/v4_t2_registered_tasks_20261114/seed_variance.py` |
| Choke verification of the 41 tasks | `py scripts/r3_probes/v4_verified_choke_run.py --out outputs/review3/choke_check --tasks 0-40`; then `py scripts/r3_probes/v4_verified_choke_report.py --out outputs/review3/choke_check` |
| p_f/p_d sensitivity (C5) | `py outputs/review3/v4_full_rerun_20261114/pfpd/v4_pfpd_sensitivity_rerun.py gate`, then the same command with `run` and with `finalize` |
| Reward sensitivity (C5) | `py outputs/review3/v4_full_rerun_20261114/reward/v4_reward_sensitivity_rerun.py gate`, then the same command with `run` and with `finalize` |
| Tests and counts | `py outputs/review3/v4_full_rerun_20261114/test_q_vs_dijkstra.py`; `py outputs/review3/v4_full_rerun_20261114/choke_unique.py` |

The measured run times were 15,340.9 s for the C5 re-run and 62,819.3 s for the T2 evaluation (sums of per-run times, 8 parallel workers), and 738.7 s and 1,051.1 s for the two sensitivity analyses (one worker). The C5 re-run, the choke recomputation and the sensitivity runs reuse the project's locked scripts unchanged except for their output folder. The T2 runner uses the production T2 contract of the analysis service and the registered task builder and evaluator.'''
s = s[:m.start()] + NEW + s[m.end():]
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('A.2 replaced')
