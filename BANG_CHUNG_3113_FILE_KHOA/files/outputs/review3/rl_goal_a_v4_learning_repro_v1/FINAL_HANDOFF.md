# FINAL_HANDOFF — Goal A V4 supplementary reproduction + learning curves (2026-11-08)

**Status: DONE_WITH_LIMITATIONS.**
- The planned 15 runs are complete and checked. The descriptive table and the supplementary UI section are in place.
- This does **not** complete the whole project: real SharpHound data and the final documents are separate scopes (see Q10).
- Label used everywhere: "Chẩn đoán học bổ sung — 15 lượt, không thuộc bộ 615 lượt gốc."

## Before starting (A)
- **R5 start-failure fix:** present in source (`_abort_spawn`, `WorkerSpawnFailed`).
- **Workers and processes:** the runner used the operational supervisor `rladpath.runtime.supervisor.run_supervised`, not the historical V3 worker. No duplicate runner, user job, app or port was running.
- **Integrity:** `integrity_before.json` equals the final-fixes R5 snapshot (36 keys; 615 rows and 615 markers).
- **Environment:** Python 3.14.8, Node 24.21.0, npm 11.19.0, package versions and source SHAs are in `logs/environment.txt`. `model_source_digest` is 158786681e…, the registered value.
- **Dirty worktree:** preserved. Compared with the start (`logs/git_status_*.txt`), the only differences are the new files of this round.

## 1. Which 15 runs, by which rule?
Rule (`PLAN.json`, written before any run and not based on any result):
- per profile, the smallest `task_index` in TASK_PLAN_V4 → tasks 0 (ACL), 10 (KERBEROS), 20 (GPO), 30 (MIXED), 40 (FULL);
- all 3 registered manifests (20261104/05/06);
- the smallest official Q seed (101).

That gives 5 × 3 × 1 = 15 runs, and the plan's structure check matched. `PLAN.json` states that this check was planned after the 615 results existed, is not a pre-registration, and is not added to the 615.

`PLAN.sha256` = `a794e0dd…`. A first plan (v0) was discarded **before any run**, when the gate found a `gzip.open(mtime=)` bug in the new script. The sample and rules are unchanged; the plan was regenerated only because it pins the script's SHA. Evidence: `logs/discarded_plan_v0/`.

## 2. Completed, Q SHA match, metric match

| | Result |
|---|---|
| Runs complete (atomic folder + `RUN_DONE.json` file SHAs) | **15/15** |
| Q SHA equal to the original 615 row | **15/15** |
| All 24 metrics (return, value, P(goal), P(detected), P(stop), expected actions × Q/DP/Dijkstra/Greedy) within the declared tolerance 1e-9 | **15/15**, largest absolute difference **0.0** |
| Whole result row canonically identical to the original row | **15/15** (reported separately) |

The three states are reported separately in `reproduction_comparison.csv`.
- **Tolerance:** 1e-9, declared in the plan before running. It is taken from the evaluator's own Q ≤ DP invariant.
- **Run times:** 9.4–118.4 s each, 434 s in total. Peak tree memory ≤ 60 MB, 1 worker, under the plan's guard: timeout 1800 s, 3 GiB, unchanged.
- **Order:** the first run (task0_m20261104_q101) was run alone and checked before the other 14.

## 3. Did recording checkpoints change training? Evidence
**No, within the tests below.**

Method (no locked file edited; everything is inside the job process):
- `goal_a_v3.training.TrainView` is replaced by a subclass whose `initial_state()` returns the parent's value and, when called by `train_counted` at an episode boundary, **reads** the trainer frame (`q_table`, `epsilon`, `totals`, returns, RNG `getstate()` digests).
- `training.train` is wrapped to keep the table and telemetry it already returns.

Nothing draws from an RNG, updates Q, chooses an action, or changes the call order.

Evidence:
- **Gate** (`GATE_REPORT.json`, real task 0, 3,000 episodes):
  - hooks on vs off give a byte-identical result row;
  - the unpatched path after undo gives the same row;
  - every snapshot reloads and re-serialises to its recorded SHA;
  - the final snapshot's greedy policy evaluates exactly to the result's Q metrics;
  - block reward sums read from the frame equal the trainer telemetry.
- **Real runs:** all 15 full 50,000-episode runs **with** hooks reproduce the original Q SHA and the whole row (Q2).
- **Test:** `tests/test_goal_a_v4_learning_repro.py` checks hooks on vs off on 2,000 episodes, and that the observer ignores calls not made by the trainer.
- **RNG:** an unhooked run exposes no RNG state, so on/off RNG equality is shown through identical results. The hooked runs record RNG digests at every checkpoint.

## 4. Data behind the charts
- `checkpoint_metrics.csv`: 765 rows (15 runs × 51 checkpoints). Columns: run_id, profile, task, manifest, q_seed, episode, Q SHA, expected return, P(goal), P(detected), expected actions, DP return, DP − Q, training block reward sum / episodes / mean / successes, epsilon, checkpoint file.
- Each point references its snapshot `runs/<run>/checkpoints/ep_NNNNN.pkl.gz` (gzip of pickle protocol 4; sha256 of the pickle = the project's `q_sha256`), indexed in `runs/<run>/checkpoint_index.json`.
- Policy values come from `runs/<run>/checkpoint_eval.json`: `exact.evaluate` on the same task/manifest env after training, greedy policy `min(legal, key=(-Q default 0.0, action_id))` as in `analysis._analyze_task`, no learning and no trainer RNG.
- **Checks** (recomputed by the API on every load): 0 NaN/Inf, 0 probabilities outside [0, 1], 0 cases of Q > DP + 1e-9, and the final checkpoint equals each run's result in all 15 runs.
- **Charts:** Research page section "Bằng chứng bổ sung", one profile at a time, 3 manifest lines plus a dashed mean labelled "mean over the 3 manifests (same Q seed), not a variation over Q seeds":
  1. training reward per 1,000-episode block (exploration);
  2. checkpoint expected return;
  3. P(goal);
  4. DP − Q.
- **Variation shown:** `max − min` of the checkpoint expected return over episodes 40,000–50,000 (11 checkpoints) per run. Values range from 0.0 to 17.56 (task40_m20261105). No "converged" or "optimal" label is used.

## 5. Number of checkpoints and episode range
- **51 per run:** episode 0, 1,000, 2,000, …, 50,000; 765 in total, about 7.2 MB on disk.
- **Episode 0** is the empty table before training, evaluated with the implementation's own tie-break. Its expected return ranges from −16.21 to 23.05 across runs.
- **Episode N** is the state after N completed episodes, including the replay and epsilon decay of episode N.
- **Training blocks:** 50 blocks of 1,000 episodes.

## 6. Are the 615 runs and the corrected statistics intact?
**Yes.** `integrity_before.json` == `integrity_after.json`: 36/36 keys, 0 differences.
- Covered: dataset, model digest, plan, locks, 615 rows and 615 markers, `results_v4`, `corrected_results`, registry, historical trees.
- The API checks that every sampled original row still has the SHA recorded in the plan.
- The served version is still `goal-a-v4-correction-1`. The post-hoc test records are kept and still shown in their own section; nothing was removed.

## 7. Does the UI show the right source and scope?
- **Research page, new main table "Thống kê mô tả":**
  - **Contents:** task, job and run counts; mean · median · min · max of expected return (reward points) and of P(goal) (probability) for Q, Dijkstra, Greedy and DP; Q − Dijkstra and Q − Greedy with the count of positive / zero / negative tasks (|difference| ≤ 1e-9 counts as zero); source, dataset SHA, config SHA and manifest; "Kết quả trên mô hình mô phỏng".
  - **Sources and checks:** computed by the API from the verified served `RUN_TABLE.csv` (`goal_a_v4_descriptive.py`), not typed in. Cross-check: the task-level means equal the existing per-profile means, and the sign counts equal those of the correction-1 table.
  - No p-value or CI is shown in this table.
- **Separate supplementary section** (its own API `/api/research/goal-a-v4/learning-repro`, pinned manifest `560946cc…`, own 503):
  - label and sample rule;
  - "15/15 lượt khớp Q SHA · 15/15 … trong dung sai 1e-9 · 15/15 row …", computed from the rows;
  - the full identity table and the charts;
  - the note that the 615 runs stored no checkpoint history.
  - If the supplement is missing or tampered, it shows "Không có dữ liệu (code · reason)" and the research tables still render (tested).
- **Presentation:** 10 slides (2 added: descriptive table, supplementary summary plus an ACL chart), all built from the same APIs.
- **Browser** (headless Edge, `screenshots/browser_check.json`):
  - Research at 1440 px and 390 px: 5 profiles, 15 rows, 4 charts with 4 series each, traceable points, no horizontal overflow.
  - 0 JS errors, 0 win/loss words, 0 speculative words ("hội tụ / tối ưu / ước tính / có lẽ / chắc chắn / 615/615 tái lập").
  - The presentation shows 10/10 slides with no verdict words.
  - A saved demo result opened with its graph; no demo training.

**Tests:**

| Test set | Result |
|---|---|
| New backend tests | 12/12 |
| Current ops gate (base Python) | 237 passed, 4 skipped (real symlinks; OS refused) |
| Historical gate (base Python) | 135/135 |
| Frontend typecheck, lint, build | pass |
| Vitest, serial | 438/438 (61 files) |

Notes:
- The gates were **not** run in a clean venv in this round. Earlier rounds showed the current gate passing there.
- `tests/v4-ui-modes.test.tsx` now finds slides by title instead of a fixed position, because two slides were inserted. Its intent is unchanged, and a check of a descriptive-slide number was added.

## 8. Remaining errors and limits
- **Sample size:** 15 runs, all with one Q seed (101). They show reproduction of those runs, not of all 615, and no Q-seed variation.
- **Scope:** curves describe these runs on a synthetic simulated model only.
- **RNG:** on/off RNG state equality cannot be read from an unhooked run (Q3); identical results are the evidence.
- **Snapshots** are Python pickles: read them only from this trusted folder.
- **Clean venv:** not repeated in this round.

## 9. Which items of the outline now have evidence
- Reproducibility of official training runs: 15/15 exact Q SHA and whole-row reproduction for the planned sample.
- Learning behaviour: real per-checkpoint Q snapshots, training reward per block, and exactly evaluated policy value, P(goal) and DP gap over 0–50,000 episodes.
- Descriptive statistics: a traceable main table computed from the verified 615-run release.

## 10. Outside this scope, not done
- Real external SharpHound data: `REAL_SHARPHOUND_EXTERNAL_NOT_TESTED`.
- Thesis text, Word, PDF or slides; ZIP packaging; commit or push.
- Re-execution of the other 600 registered runs; additional Q seeds.

## Files (`outputs/review3/rl_goal_a_v4_learning_repro_v1/`)
- **Plan and report:** `PLAN.json` + `PLAN.sha256`, `GATE_REPORT.json`, `RUN_STATE.json`, `reproduction_comparison.csv`, `checkpoint_metrics.csv`, `MANIFEST.json`, `AMENDMENT.json`.
- **Runs:** `runs/<run>/` (result, checkpoint index, evaluation, 51 snapshots, `RUN_DONE.json`); `attempts/` (supervisor logs, heartbeats, `process_exit` per run); `gate/` (gate snapshots).
- **Logs and checks:** `logs/` (environment, gate, run logs, npm/frontend logs, git status, cleanup, discarded plan v0); `screenshots/`; `integrity_before.json` / `integrity_after.json`.

**Cleanup:** 123.1 MB of this round's temp folders (`%TEMP%\a1lr_t1`, `a1g_*`, `rl_goal_a_v4_release_*`) and 11 untracked `__pycache__` folders (0.61 MB) written during this round, listed in `logs/cleanup.json`. All servers and the browser were stopped; no lock is left. `frontend/node_modules` and `dist` were reinstalled with `npm ci` and built, and are kept for using the UI.
