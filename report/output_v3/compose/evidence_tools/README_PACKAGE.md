# RL-ADPath evidence package (report v3)

This package contains the result files, plans and scripts behind the numbers of the report
`RL_ADPath_Capstone_Report_v3_Final_Review.docx` that are **not** part of the release commit, because the
repository's `.gitignore` excludes `outputs/`. File paths inside the package are the paths in the repository, so the
package is used by extracting it into the root of a checkout of the release commit.

Built on 2026-11-14. Integrity: `SHA256SUMS.txt` lists the SHA-256 digest of every file. A digest proves that a file is
unchanged; it does not prove when the file was written.

## 1. What is included

| Folder (repository-relative) | Content | Report section |
|---|---|---|
| `outputs/review3/rl_goal_a_v4_completion_v1/` | V4 plan (`FULL_PLAN_V4.json`), statistics plan, source lock, task plan (`codex_patch/TASK_PLAN_V4.json`, 41 task identities), protocol and risk-model notes, topology amendment, the **615 locked C5 result rows** (`full_runs_v4/rows`) | 3.3, 3.11, 4.5, Appendix A |
| `outputs/review3/rl_goal_a_v4_final_technical_closure_v1/` | reproduction plan of the 615 runs, development plan and results (C5-50k, K1, K2, K3), diagnosis report | 4.4, 4.7.2, Appendix B |
| `outputs/review3/rl_goal_a_v4_k4_hybrid_v1/`, `rl_goal_a_v4_t2_staged_v1/` | pre-registered plans, development and out-of-sample results, task locks, T2 design | 4.7.2, Appendix B |
| `outputs/review3/rl_goal_a_v4_t2_demo_readiness_v1/` | Demo-readiness plan, result (`DEMO_READINESS.json`) and scripts | 4.12, Appendix B.5, Appendix D |
| `outputs/review3/rl_goal_a_v4_learning_repro_v1/` | `PLAN.json` of the 15 sensitivity identities (read by the sensitivity scripts) | 4.11 |
| `outputs/review3/v4_full_rerun_20261114/` | full re-run of the 615 C5 runs (`REPRODUCTION_615.csv`, per-shard JSONL, summary), choke verification of the 41 tasks (`choke/`), p_f/p_d and reward sensitivity runs (`pfpd/`, `reward/`), C5 − Dijkstra test, choke uniqueness, audit scripts | 4.4, 4.8.2, 4.9, 4.11 |
| `outputs/review3/v4_t2_registered_tasks_20261114/` | T2 plan (`PLAN.md`, `PLAN.sha256`), runner, per-shard JSONL, `T2_ROWS.csv`, `T2_TASKS.csv`, `SUMMARY.json` (gate and tests), seed variability | 4.6, 4.7.1, 4.8.3, Appendix C |
| `tools/verify_report_numbers.py` | recomputes the key report numbers from the stored files (standard library only) | — |
| `SECRET_SCAN.txt` | result of a pattern scan for passwords, tokens and keys over all text files of the package. The matches are the AD permission name `ForceChangePassword` in task and result data, and the field `token` of the sensitivity attempts: a one-time value generated with `secrets.token_hex(16)` by `src/rladpath/runtime/supervisor.py` to match a process's exit record to the process; it grants no access. No password, key or access token was found. | — |

## 2. What is not included, and why

| Item | Reason | Where it is |
|---|---|---|
| Source code (`src/`), configuration (`configs/`), probe scripts (`scripts/r3_probes/`), the research dataset `datasets/ad_final_adsynth_v2.jsonl` (SHA-256 `5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7`) and its manifest, parameters and provenance | already in the release commit | repository, commit `d333dd26b1578be86f27e889faf38d8003fbb9a3` (branch `tago`) |
| Demo1 and Demo2 SharpHound ZIP archives | collections of the team's lab directory; not needed to check the numbers of the report (the Demo results are in `DEMO_READINESS.json`); their SHA-256 digests are listed in Appendix A and D of the report | held by the project team |
| Process logs (`*.log`), worker logs, Q-tables of individual runs | not needed to check or re-run the results; logs contain local machine paths | project workspace |
| The application's job store of the Demo runs | runtime state of the application | project workspace |

Some JSON files and the Demo-readiness script contain absolute paths of the project workstation (a Windows user
directory). They are kept unchanged because the files are hashed evidence; the paths are not needed to use the package.

## 3. Software requirements

- Windows 11 (all results were produced on Windows; other platforms were not tested).
- Python 3.14.8 and the packages of `requirements.txt` of the release commit: networkx 3.7, PyYAML 6.0.3, FastAPI 0.128.8, uvicorn 0.30.6, psutil 7.2.2.
- Checking the stored results (Section 4) needs only Python 3 and its standard library.

## 4. Check the report numbers from the stored results (no training)

From the package root:

```
python tools/verify_report_numbers.py
```

The script recomputes from the stored files: the C5 per-profile means (Table "Mean expected return per profile,
original C5 study"), the C5 − Dijkstra exact permutation test with Holm adjustment, the re-run identity counts, the T2
per-profile means and task-level counts (30 wins / 11 draws / 0 losses against C5; 19 tasks with T2 = DP), the T2
fallback maxima, the initial-STOP runs, the seed variability, the choke counts (67 per-task chokes, 14 distinct edges,
18 cut sets) and the Demo-readiness values. It prints `OK` or `MISMATCH` per check and ends with `ALL CHECKS OK` and
exit code 0 when every check agrees. It writes nothing.

The scripts `audit_tables.py` and `audit_dev_tables.py` in `outputs/review3/v4_full_rerun_20261114/` are the project's
internal audits; they compare against report drafts that are not part of this package and are kept for completeness.

## 5. Re-run the experiments (optional; long)

### 5.1. Prepare a checkout

```
git clone <repository URL> RL-ADPath
cd RL-ADPath
git checkout d333dd26b1578be86f27e889faf38d8003fbb9a3
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Then extract this package into the checkout root, so that `outputs/review3/...` is created next to `src/`. Check the
files with `SHA256SUMS.txt` before running anything.

### 5.2. Commands

All commands are run in PowerShell from the checkout root. The runners are resumable: a run whose result row already
exists is skipped. Because the package contains the completed results, re-executing a runner **from scratch** requires
moving its result files away first (listed per item below). This from-scratch procedure on an extracted package was not
tested by the project team.

**C5 re-run of the 615 registered runs** (stored: 615/615 rows and Q-table SHA-256 identical to the locked rows).
Move `outputs/review3/v4_full_rerun_20261114/logs/runs` away first, then start the 8 shards in parallel and finalize:

```
foreach ($k in 0..7) { Start-Process -NoNewWindow -FilePath .venv\Scripts\python.exe -ArgumentList '-B','-X','utf8','outputs/review3/v4_full_rerun_20261114/rerun615.py','run',"$k",'8' }
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/rerun615.py finalize
```

**T2 on the 615 identities.** Move `outputs/review3/v4_t2_registered_tasks_20261114/runs` away first:

```
foreach ($k in 0..7) { Start-Process -NoNewWindow -FilePath .venv\Scripts\python.exe -ArgumentList '-B','-X','utf8','outputs/review3/v4_t2_registered_tasks_20261114/run_t2_615.py','run',"$k",'8' }
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_t2_registered_tasks_20261114/run_t2_615.py finalize
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_t2_registered_tasks_20261114/seed_variance.py
```

**Choke verification of the 41 tasks** (writes into a new folder, so nothing needs to be moved):

```
.venv\Scripts\python.exe -B -X utf8 scripts/r3_probes/v4_verified_choke_run.py --out outputs/review3/choke_check --tasks 0-40
.venv\Scripts\python.exe -B -X utf8 scripts/r3_probes/v4_verified_choke_report.py --out outputs/review3/choke_check
```

Compare `outputs/review3/choke_check/VERIFIED_CHOKES.csv` with `outputs/review3/v4_full_rerun_20261114/choke/VERIFIED_CHOKES.csv`.

**Sensitivity analyses (C5 only).** Move `runs`, `attempts` and `RUN_STATE.json` of the folder away first; keep
`PLAN.json` and `PLAN.sha256`:

```
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/pfpd/v4_pfpd_sensitivity_rerun.py gate
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/pfpd/v4_pfpd_sensitivity_rerun.py run
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/pfpd/v4_pfpd_sensitivity_rerun.py finalize
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/reward/v4_reward_sensitivity_rerun.py gate
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/reward/v4_reward_sensitivity_rerun.py run
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/reward/v4_reward_sensitivity_rerun.py finalize
```

**Statistics and counts from the results:**

```
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/test_q_vs_dijkstra.py
.venv\Scripts\python.exe -B -X utf8 outputs/review3/v4_full_rerun_20261114/choke_unique.py
```

### 5.3. Measured run times (reference only)

Measured on the project's Windows 11 workstation; other machines will differ. "Run time" is the sum of the per-run times;
the runs were executed by 8 parallel workers.

| Job | Runs | Sum of per-run times | Slowest run |
|---|---|---|---|
| C5 re-run | 615 | 15,340.9 s | 64.0 s |
| T2 on the 615 identities | 615 | 62,819.3 s | 437.9 s |
| p_f/p_d sensitivity (sequential, 1 worker) | 30 | 738.7 s | 36.7 s |
| Reward sensitivity (sequential, 1 worker) | 45 | 1,051.1 s | 67.6 s |

The choke verification has no recorded total time.
