# RL-ADPath — Current State Handoff

Audit time: 2026-10-24 (Asia/Bangkok)  
Workspace: `C:\Users\NguyenNhan\Desktop\A1`  
Mode: read-only audit. No test, import, training, benchmark, cleanup, move, or dataset mutation was run for this handoff.

## 1. Workspace and structure

### Version control and runtimes

- No `.git/` directory exists at the workspace root, and `git` is not available on `PATH`. A branch or `git status` therefore cannot be reported.
- Python dependencies are pinned in `requirements.txt`: NetworkX 3.7, PyYAML 6.0.3, pytest 9.1.1, FastAPI 0.128.8, Uvicorn 0.30.6.
- Frontend packages and commands are declared in `frontend/package.json`; the lockfile is `frontend/package-lock.json`. The declared runtime is Vite/React/TypeScript with npm scripts `dev`, `build`, `lint`, `preview`, `typecheck`, `test`, `test:legacy`, and `test:watch`.
- `frontend/node_modules/` exists. `frontend/dist/` does not exist. `.runtime/` exists and is the configured pytest/cache area (`pytest.ini:1-5`, `tests/conftest.py:15-33`).

### Directory tree, depth at most three

Large data contents, caches, `node_modules`, and the two ACL-blocked directories are collapsed.

```text
A1/
├─ A3/
│  └─ A3_REAL_V2_COMPLETE_20261023/
│     ├─ evidence/
│     ├─ manifests/
│     ├─ scenarios/
│     └─ SHA256.csv
├─ configs/
│  ├─ archive/
│  ├─ costs/
│  ├─ datasets/                 # 6 A3 configs + 7 UP_* configs
│  ├─ evaluation/
│  ├─ risk/
│  ├─ scenarios/
│  ├─ templates/
│  ├─ adsynth_task_protocol.yaml
│  └─ research_matrix.yaml
├─ datasets/
│  ├─ 2026-10-23_14-13-33-683.json
│  └─ 2026-10-23_14-14-25-886.json
├─ docs/
│  └─ CURRENT_RUN_INDEX.json    # paths under outputs are currently dangling
├─ evidence/                    # empty on disk
├─ frontend/
│  ├─ integration/
│  ├─ public/data/
│  ├─ src/{adapters,components,pages,services,state,test}/
│  ├─ node_modules/             # exists; omitted
│  └─ package*.json, vite/ts/eslint configs
├─ outputs/
│  ├─ p1_snapshot_20261017/
│  │  └─ historical_A1_intake/  # ACL-blocked; not inspected
│  └─ persistence_performance/
│     └─ 20261022T151937630616Z/synthetic-source/ # ACL-blocked; not inspected
├─ scripts/                     # CLI/research runners
├─ src/rladpath/
│  ├─ actions/, agents/, api/, data/, domain/, env/
│  ├─ evaluation/, graph/, policies/, training/
│  └─ analysis.py, planning.py, security.py, pipeline.py
├─ tests/                       # current and delegated historical tests
├─ RESET_NOTE.md
├─ requirements.txt
├─ run_app.py
└─ run_pipeline.py
```

### Declared entry points

| Entry point | Role | Declared command |
|---|---|---|
| `run_app.py:20-49` | Launch FastAPI and Vite together | `python run_app.py --check`, `python run_app.py --open` |
| `src/rladpath/api/main.py:1-2` | ASGI entry | `python -m uvicorn rladpath.api.main:app --app-dir src --host 127.0.0.1 --port 8000` |
| `run_pipeline.py:13-64` | Main CLI (`validate`, `build`, `check-scenarios`, `baseline`, `train`, `collect-paths`, `all`, `analyze`) | `python run_pipeline.py COMMAND --dataset-config ...` |
| `scripts/import_snapshot.py` | ZIP snapshot importer CLI | `python scripts/import_snapshot.py --help` |
| `scripts/convert_adsynth_to_sharphound.py` | ADSynth JSON to SharpHound ZIP | `python scripts/convert_adsynth_to_sharphound.py ...` |
| `scripts/train_adsynth_qlearning.py` | ADSynth study runner | `python scripts/train_adsynth_qlearning.py --study ...` |
| `scripts/run_choke_point_predictor.py` | Choke predictor runner | manual CLI; its referenced protocol artifacts are missing |
| `scripts/run_sealed_choke_test.py` | Frozen sealed-test runner | requires `--frozen-config`; its protocol/requalification backing is missing |
| `frontend/package.json` | Frontend | `npm.cmd run dev`, `typecheck`, `lint`, `test`, `build` |

The active application path is `run_app.py` → `rladpath.api.main:app`/Vite. The API launches `run_pipeline.py` for jobs (`src/rladpath/api/service.py:641-668`). Research scripts are manual entry points; no current API route calls them.

## 2. Data currently on disk

### Source and artifact inventory

| File/dataset | Raw or derived | Bytes | SHA-256 | Config/reference | Backing exists? | Declared role |
|---|---:|---:|---|---|---|---|
| `datasets/2026-10-23_14-13-33-683.json` | raw ADSynth JSON | 1,912,576 | `1EE87DE97772A90E6CDE2C97D959EA90D397AF5522090E04E59F68753ADEACCB` | draft proposal config maps it to `UP_efa823a54f6f4e44` | raw yes; registered snapshot no | draft `train`; not an active registered dataset |
| `datasets/2026-10-23_14-14-25-886.json` | raw ADSynth JSON | 1,532,618 | `041641348B41D5EFFE2BA262F7BF028F77795F1227F74120B7C08FCE67187B50` | draft proposal config maps it to `UP_8124cd85d630496b` | raw yes; registered snapshot no | draft `development`; not an active registered dataset |
| `A3/A3_REAL_V2_COMPLETE_20261023/` | retained A3 source/evidence bundle | 885,675 total, 131 files including index | directory has no single content hash; `SHA256.csv` hash is `37100CB42C4225B92FDCDA40B48739A7A39A056D92E3A42FB53D65BFFEF6F734` | six `A3_REAL_V2_*.yaml` configs cite this bundle | source bundle yes; normalized `outputs/a3_real_v2/...` no | real-lab evidence source, configs say `empirical_validation` |
| `frontend/public/data/dataset_results.json` | derived static UI export | 2,400,538 | `A72545427BD1BACD4D3DC432E9E6D66C553E6C0F308351D002401F359AD06285` | `frontend/src/services/artifact-data-provider.ts:62` | file yes; all four `outputs/A3_current/...` backing paths no | saved A3 preview |
| `docs/CURRENT_RUN_INDEX.json` | derived pointer/index | 7,678 | `F89C2C03F535B4F01248BEEBE4FC8029CD34257AB2A189C4E66BF9AE9D980C0F` | README and exporter flow | pointer yes; referenced `outputs/A3_current` and `outputs/maintenance` no | old published-run index |
| `configs/evaluation/choke_point_predictor_frozen_v1.json` | frozen config | 5,148 | not recomputed for this report | hashes two protocol artifacts under `outputs/` | no | old frozen test configuration |
| `configs/evaluation/proposal_aligned_path_benchmark_v1.yaml` | draft config | 2,432 | `1D55C07D491422D32F55083BE93CBEFE6A948EB32A96AD3C779633C1DFA45822` | accompanied by a runner and test file | no preflight output exists | `draft_preflight`; its `test_opened:false` claim conflicts with reset history for the chosen holdout ID |

All 13 files in `configs/datasets/` exist, but every `dataset_dir`, `manifest`, and `upload_record` they declare is under the deleted accessible part of `outputs/`; therefore all 13 registered dataset configs are currently dangling. This includes the six A3 normalized snapshots and seven `UP_*` uploads. The API resolves a dataset from these YAMLs (`src/rladpath/api/service.py:85-93`) and will then fail when model/manifest loading reaches the missing backing.

### Reset and retention facts

- `RESET_NOTE.md:5-8` says accessible `outputs/` and `evidence/` were permanently deleted. Direct inspection agrees: `evidence/` is empty and `outputs/` contains only the two blocked branches named below.
- The exact blocked directories are `outputs/p1_snapshot_20261017/historical_A1_intake` and `outputs/persistence_performance/20261022T151937630616Z/synthetic-source` (`RESET_NOTE.md:35-37`). They were not entered or inspected during this audit.
- `datasets/retained_sources/` is **absent**, despite `RESET_NOTE.md:23-28` saying it was kept. The four retained upload sources listed only in that note cannot be verified on disk.
- `outputs/uploads/registry.json`, `outputs/current.json`, `outputs/OFFICIAL_RUN.json`, all registered snapshots, Q-tables, protocol runs, official evidence runs, and `evidence/REVIEW2_20261029/` are absent.
- Files present after the reset include `configs/evaluation/proposal_aligned_path_benchmark_v1.yaml`, `scripts/preflight_proposal_aligned_path_benchmark.py`, and `tests/test_proposal_aligned_path_preflight.py`. No corresponding `outputs/proposal_aligned_path_benchmark_v1/...` artifact exists. Chronology beyond file timestamps and `RESET_NOTE.md` cannot be independently established without version control.
- IDE tabs that name `evidence/REVIEW2_20261029/*` do not correspond to files currently on disk.

No train/development/test role is assigned here beyond what a current config explicitly declares. In particular, the two raw JSON files themselves do not contain a split role.

## 3. Pipeline implemented in code

| Stage | Main code | Input → output/storage | Next consumer |
|---|---|---|---|
| ADSynth conversion | `scripts/convert_adsynth_to_sharphound.py` | ADSynth JSON → SharpHound-like ZIP + conversion report | snapshot importer |
| ZIP upload/admission | `src/rladpath/api/service.py:68-119`, `src/rladpath/api/intake.py:23-94` | HTTP ZIP → staging snapshot → dataset YAML; duplicate hash rejected | dataset registry/API |
| ZIP validation/import | `src/rladpath/data/snapshot_importer.py:72-159,228-290` | ZIP → `snapshot/{source,json,metadata,manifest.yaml}`; staging verified before publish | loader |
| Dataset loading | `src/rladpath/data/loader.py` via `dataset_loader.py:2-4` | normalized JSON + manifest → typed loaded dataset | graph builder |
| NetworkX graph | `src/rladpath/graph/capability_graph.py:5` | loaded objects/relations → `MultiDiGraph` | action builder/environment |
| Action catalog | `src/rladpath/actions/action_model.py:15-179` | graph evidence → stable action IDs and modeled actions | environment/planners/RL |
| Environment | `src/rladpath/env/attack_path_env.py:8-520` | graph, actions, entry, target, goal, horizon → finite state MDP | BFS/Dijkstra/Q-learning/replay |
| Q-learning | `src/rladpath/agents/qlearning.py:11-238` | task environment + hyperparameters → in-memory Q-table/history | evaluation/checkpoint |
| Checkpoint | `src/rladpath/pipeline.py:51-198`, `src/rladpath/domain/state.py:40-100` | canonical ADState/Q entries + immutable context → JSON model | collect-paths/evaluation |
| Inference/replay | `QLearningAgent.evaluate` at `qlearning.py:198-238`; `planning.replay` at `planning.py:68-92` | greedy policy or action IDs → terminal/status/reward/path | comparison/choke evidence |
| Choke ranking/remediation | `security.py:9-125`, `analysis.py:182-236` | replay-valid surveyed paths → ranking; semantic change on graph clone → replanning/replay | analysis report |
| Job API/history | `api/service.py:453-710,719-793` | task/request → queued subprocess → result manifest/artifact files | live UI/history/evidence |
| UI | `frontend/src/App.tsx:20-48` | live API and static saved export → pages | user |

The importer/graph/environment/pipeline path is implemented. It is not currently executable for any registered YAML because its backing snapshots were deleted. The converter remains callable from the two raw ADSynth files, but no conversion/import was run in this audit.

## 4. Q-learning implementation

- **State:** A3 uses immutable `ADState(controlled_principals, added_memberships, obtained_tickets, remaining_steps)` (`domain/state.py:6-11`). A1 compatibility uses a `frozenset` of directly controlled IDs (`attack_path_env.py:115-124`). Membership closure is derived, not inserted into direct control.
- **Q key:** the main agent stores `q_table[(state, action_id)]` (`agents/qlearning.py:78,91-100`). `ADState` is frozen/hashable. Persistent serialization is canonical and versioned (`domain/state.py:40-100`, `pipeline.py:51-198`).
- **Actions:** `ADMIN_ACCESS`, `DIRECTORY_REPLICATION_ACCESS`, `SESSION_CREDENTIAL_ACCESS`, `CONTROL_OBJECT`, `KEY_CREDENTIAL_ACCESS`, `ADD_MEMBER`, `ASREP_ROAST`, and `KERBEROAST` are generated from graph relations/properties (`action_model.py:31-178`).
- **Availability/prerequisites:** `AttackPathEnv.get_available_actions` uses effective privilege/membership closure, direct actor control, AddMember permission holder, target type, ticket status, and node semantics (`attack_path_env.py:277-334`).
- **Transition:** deterministic in `AttackPathEnv.transition` (`attack_path_env.py:430-509`): AddMember adds a dynamic membership, roast obtains a ticket, other valid actions add direct control, and each transition decrements `remaining_steps`.
- **Goal/terminal:** supported goals are declared at `attack_path_env.py:21-22`; `is_goal` implements goal-specific checks (`attack_path_env.py:170-195`). Goal, dead-end, invalid action, or horizon terminates/truncates a rollout.
- **Baseline reward R1:** goal `+100`, valid nonterminal step `-1`, dead end `-10`, invalid action `-5` (`attack_path_env.py:16-19,399-417`). The contract identifies these as designed parameters, not calibrated measurements (`rewards.py:113-172` and the R1 branch below it).
- **Update:** `Q(s,a) ← Q(s,a) + α[r + γ max Q(s',a') − Q(s,a)]`; terminal/truncated transitions do not bootstrap (`qlearning.py:91-104`). Optional reverse episode replay performs exactly one reverse pass over experienced transitions (`qlearning.py:106-109,173-176`).
- **Exploration:** epsilon-greedy is the agent default; count-based and type-balanced are optional (`qlearning.py:22-34`; `policies/epsilon_greedy.py:10-148`). `run_pipeline.py` and the API currently default to type-balanced plus reverse replay (`run_pipeline.py:52-53`, `api/service.py:472-473`).
- **Hyperparameter defaults:** core agent α=0.1, γ=0.9, ε 1.0→0.05 with decay 0.995 (`qlearning.py:12-20`). CLI defaults are 500 episodes/horizon 100 (`run_pipeline.py:34-41`); API defaults match and cap episodes at 10,000 (`api/service.py:461-469`). A frozen choke config separately declares 300 episodes, α=0.2, γ=0.9, decay 0.985 and five seeds; it lacks backing protocol artifacts.
- **Initialization/reuse:** each agent starts with `{}` (`qlearning.py:78`). `analysis.analyze` creates a fresh agent per seed (`analysis.py:72-107`). The API creates a fresh subprocess per job. There is no cross-task transferred policy in the active API. `collect-paths` can explicitly load a compatible model (`pipeline.py:589`).
- **Evaluation mutation:** `evaluate` uses epsilon 0 and pure `transition`, not `step`, and does not update the Q-table (`qlearning.py:198-238`).
- **Fallback:** the main `QLearningAgent.evaluate` has no fallback. Separate research policies and amortized/fallback benchmarks exist in `policies/baseline_policies.py` and scripts; they are not invoked by the live job path unless a dedicated research runner is called.
- **Stochasticity:** `AttackPathEnv` transitions are deterministic. `SecurityAwareEnv` has modeled success/detection sampling and risk/alert state; that is separate from baseline R1. The API explicitly rejects legacy `RISK_UTILITY_V1` on A3 (`api/service.py:605-613`) and allows `R3_SECURITY_AWARE_V1` only for A3 analysis after readiness checks (`api/service.py:614-624`). R3 weights/probabilities are implemented assumptions and marked uncalibrated (`rewards.py:58-101,117-172`); they are not empirical event-derived probabilities.

## 5. BFS and Dijkstra

- `planning.plan` searches the **environment state graph**, not the raw NetworkX object graph. Successors come from `env.get_available_actions(state)` and `env.transition`, so prerequisites, goal semantics, and horizon match Q-learning.
- BFS uses queue order and minimizes number of actions. Dijkstra uses accumulated nonnegative action cost. With no explicit cost config, `checked_costs` supplies the versioned unit-action cost, making its objective equal to hop count; an optional modeled cost file can change weights (`planning.py:8-67,95-151`).
- Neither baseline dynamically replans during one call. `analysis` reruns a planner after remediation on a cloned graph; that is counterfactual validation, not a dynamic baseline policy.
- The main planner does not use the choke ground-truth dependency slice. The ground-truth enumerator uses its own target-derived slice (`evaluation/choke_point_ground_truth.py:142-165`).
- Planner results distinguish `found`, `unreachable`, and `inconclusive`; resource exhaustion is inconclusive. A found path is replayed before use by analysis. Single BFS/Dijkstra paths are explicitly named single-path rankings in `choke_point_benchmarks.py:198-203`.

## 6. Choke-point implementation

- Primary candidate identity is a normalized **transition dependency**, with subtypes `permission_dependency`, `observed_relation`, and `capability_dependency` (`choke_point_ground_truth.py:45-54,82-115`). Runtime ranking can also show diagnostic node/action/membership records, but remediation only supports source permission, action property/dependency, or graph membership; node deletion is refused (`security.py:94-124`).
- Runtime ranking first deduplicates action paths, requires successful replay, records candidate/path frequency, and sorts by `paths_affected` then ID (`security.py:15-72`). This is surveyed-path coverage, not global necessity.
- Canonical ground-truth paths are subsequence-minimal, replay-valid, and deduplicated by normalized dependency sequence (`choke_point_ground_truth.py:210-237`).
- Hard internal choke point: before is completely reachable, candidate coverage is 1.0, and exact counterfactual enumeration becomes completely unreachable. High-impact dependency: completed counterfactual search produces path reduction ≥0.5 after the candidate passed the 0.8 coverage gate (`choke_point_ground_truth.py:27-30,291-329`).
- Ground truth is generated by exact bounded action-state enumeration and semantic remediation on a cloned graph (`choke_point_ground_truth.py:167-254,269-330`). It does not read Q-values or predictor outputs.
- The dependency slice traces target-relevant actions and includes principal fields `source`, `actor`, `member`, and `permission_holder` (`choke_point_ground_truth.py:142-165`).
- `found/complete_reachable`, `complete_unreachable`, timeout/state-limit inconclusive, and replay failure remain distinct. Nullable reachability is preserved (`choke_point_ground_truth.py:297-304`). Metrics use explicit per-path or per-task denominators; not-applicable records are represented by `ground_truth_status: not_applicable` (`choke_point_ground_truth.py:333-335`).
- The comparative benchmark creates one normalized source revocation per candidate, gives methods the same top-k and oracle limits, applies cumulative selections to a clone, and reports no-op/error/inconclusive (`choke_point_benchmarks.py:128-188,235-374`). No current official result artifact survives the reset.

## 7. Training and split state

| Config/protocol | Declared split/use | Current backing state |
|---|---|---|
| `configs/evaluation/adsynth_task_protocol.yaml` | `UP_43e...`, 8/4/4 train/dev/test | artifact and registered snapshot missing |
| `configs/evaluation/adsynth_generation_plan_choke_v2.yaml` | seeds 2026102401-04 train/dev; 2026102411-14 holdout | source run, generated candidates, protocol, registry missing |
| `configs/evaluation/choke_point_predictor_frozen_v1.json` | four locked test tasks, frozen before test | both hashed protocol/requalification artifacts missing |
| `configs/evaluation/proposal_aligned_path_benchmark_v1.yaml` | draft: `UP_efa` train, `UP_812` development, `UP_276` holdout | raw train/dev files exist; all three registered snapshots and preflight artifact missing |

Important current conclusions:

- `RESET_NOTE.md:10-18` states the prior graphs/tasks, including seed 2026102411, were already seen. Therefore `UP_276...` cannot currently be described as independently unopened/sealed merely because the new draft says `test_opened:false`.
- The sealed runner predicts on each locked test task. `run_sealed_choke_test.py:55-70` invokes the predictor before scoring; `run_choke_point_predictor.py:87-116` constructs a fresh agent and calls `agent.train(...)` for each configured training seed on that task's environment. Training on the evaluation task therefore occurs in that runner; it evaluates per-task learning, not transfer to an unseen task.
- Evaluation units differ by artifact: live analysis records runs/seeds; the frozen choke comparison declares per-task metrics after averaging Q-learning seeds; protocol selection is per entry-target task. No surviving output permits a current numerical comparison.
- Every protocol/frozen config that references `outputs/...` is dangling after reset. `docs/CURRENT_RUN_INDEX.json` and the static frontend export also point to deleted output paths.
- The draft proposal preflight has code/config only. Its runner output is absent, so it is not evidence that qualification passed. No split is endorsed by this handoff.

## 8. UI and API

### Routes/pages

`frontend/src/App.tsx:23-46` declares `/overview`, `/data`, `/analysis`, `/results`, `/history`, `/evidence`, `/data-sources`, `/attack-graph`, `/path-analysis`, `/rl-training`, `/choke-points`, `/remediation`, `/benchmark`, `/reports`, `/verified-research`, `/architecture`, and `/settings`; `/graph` redirects to `/attack-graph`.

### Real artifacts, static data, and unavailable handling

- Live dataset/task/job/history pages call the API: `AnalysisWorkspacePage.tsx:65-170`, `UploadWorkspace.tsx:38-125`, `EvidencePage.tsx:23-96`.
- Saved preview data is loaded from `frontend/public/data/dataset_results.json` (`artifact-data-provider.ts:62`). It contains four embedded A3 run records, but its backing paths are deleted. It is historical static data, not a live registered dataset.
- Research/Review pages call `/api/benchmark/latest`, `/api/checkpoint-c/latest`, `/api/review2/*`, `/api/research/verified/current`, and `/api/paper-evidence/latest`. All expected output roots are absent. Service endpoints generally return 404/unavailable when no artifact exists (`api/service.py:825-1089`); UI components render unavailable/“Không có dữ liệu” states, for example `Review2Readiness.tsx:11-16`, `ResultsPage.tsx:29`, and `EvidencePage.tsx:96`.
- No production `STATIC_BENCHMARK_DATA` identifier or non-test hardcoded benchmark metric was found in `frontend/src`. Frontend tests contain mocks, as expected. `CheckpointCSection.tsx` contains narrative conclusion text, but its API artifact is absent, so the section cannot be substantiated by current outputs.
- Upload is triggered by `UploadWorkspace.tsx:98` → `POST /api/datasets/upload`. Analysis/training is triggered by `AnalysisWorkspacePage.tsx:166` or `UploadWorkspace.tsx:125` → `POST /api/training`.
- History supports list, result, rerun and delete (`api/service.py:719-791`). Dataset deletion is also implemented (`api/service.py:368-400`).
- Remediation is simulation only on a cloned NetworkX graph (`security.py:94-125`, `analysis.py:200-236`). No API route applies PowerShell or changes AD. A repository script may ingest operational evidence, but the live UI has no apply-fix endpoint.
- With the current dangling dataset YAMLs, `/api/datasets` may enumerate config identities, but opening graph/task/training will fail on missing manifests/backing. A new upload can recreate an independent registered snapshot through the staging importer.

## 9. Tests and processes

No test was run for this handoff.

- `pytest.ini` sets `tests/`, disables pytest's cache plugin, uses `.runtime/pytest`, and treats warnings as errors.
- The default workspace profile excludes 15 historical-data/config modules and deselects one historical importer case; `--profile all` requires restored historical data (`tests/conftest.py:5-33`). These excluded cases are not counted as passed.
- Current groups cover A3 intake/model/goal/planners, action semantics, importer/manifests, graph cache, API/history/upload, Q-learning/exploration/reverse replay, rewards/risk, choke ground truth/predictor/sealed evaluation, benchmarks, UI export, evidence, and regression contracts.
- At least 20 test modules contain literal `outputs/` references, including A3 validation/intake/registry, ADSynth registration, choke protocol/ground truth/sealed, paper evidence, verified API, and snapshot manifest tests. Given the reset, many artifact-dependent tests are expected to fail or require generated temporary data; this was not executed or inferred as a pass/fail count.
- `evidence/` has no test summary. `.runtime/pytest` has a modification timestamp of 2026-10-24 03:30:34 UTC, but there is no durable result log establishing command, scope, or outcome. It is not reported as a current test result.
- Windows denied the audit's read-only `Win32_Process` command-line query. A basic process list showed only Codex/OpenAI Node runtimes and no visible `python`/`uvicorn` project process. Because command lines were unavailable, the absence of a hidden project job cannot be proven. No process was started or stopped after the audit-only scope was established.

## 10. Handoff conclusions

### A. Definitely implemented

- ZIP validation/staging import, dataset YAML discovery, NetworkX MultiDiGraph build, A3 action catalog, ADState environment, tabular Q-learning, canonical checkpoint serialization, BFS/Dijkstra state-space planning, replay, choke ranking, semantic clone remediation, persistent job/history API, and React UI routes all exist in code.
- Baseline R1 and optional modeled R2/R3 reward contracts are implemented and distinguish designed assumptions from calibration.
- Raw ADSynth 14-13 and 14-14 bytes and the retained A3 source/evidence bundle are present with the hashes recorded above.

### B. Config/documentation without current artifact/backing

- All registered dataset YAMLs, all old protocol/frozen configs, Review 2 research endpoints, `CURRENT_RUN_INDEX.json`, and the static export's original artifact paths lack backing under `outputs/`.
- The proposal-aligned benchmark has a draft config, runner, and tests, but no current preflight bundle, qualified task list, checkpoint, or benchmark result.

### C. Broken by reset

- Registered snapshots/manifests/upload records, graph caches, task/job history, Q-tables, protocol and ground-truth runs, official choke ledger/results, A3 normalized snapshots/validation, paper evidence, and the Review 2 evidence bundle are absent.
- `datasets/retained_sources/` is also absent, contrary to the reset note's retention list.

### D. Current contradictions

- Dataset configs claim registered/verified identities while every backing path is missing.
- README describes an active four-snapshot registry and saved current artifacts, while the registry and outputs no longer exist.
- `docs/CURRENT_RUN_INDEX.json` and `frontend/public/data/dataset_results.json` present old run records whose artifact directories no longer exist.
- The new draft labels seed 2026102411 holdout as sealed/unopened, while `RESET_NOTE.md` records that this graph/task was used in the prior official test.
- Old frozen configuration remains hash-locked to files that were deleted, so it cannot currently be verified or rerun from workspace backing alone.

### E. Files to read before deciding the next step

1. `RESET_NOTE.md`
2. `CURRENT_STATE_HANDOFF.md`
3. `requirements.txt`, `frontend/package.json`, `pytest.ini`, `tests/conftest.py`
4. `run_app.py`, `run_pipeline.py`, `src/rladpath/pipeline.py`
5. `src/rladpath/api/service.py`, `src/rladpath/api/intake.py`
6. `src/rladpath/data/snapshot_importer.py`, `src/rladpath/data/loader.py`, `src/rladpath/graph/capability_graph.py`
7. `src/rladpath/actions/action_model.py`, `src/rladpath/domain/state.py`, `src/rladpath/env/attack_path_env.py`
8. `src/rladpath/agents/qlearning.py`, `src/rladpath/planning.py`, `src/rladpath/analysis.py`, `src/rladpath/security.py`
9. `src/rladpath/evaluation/choke_point_ground_truth.py`, `src/rladpath/choke_point_benchmarks.py`
10. `configs/datasets/*.yaml`, `configs/evaluation/*.yaml`, `configs/evaluation/choke_point_predictor_frozen_v1.json`
11. `configs/evaluation/proposal_aligned_path_benchmark_v1.yaml`, `scripts/preflight_proposal_aligned_path_benchmark.py`
12. `docs/CURRENT_RUN_INDEX.json`, `frontend/public/data/dataset_results.json`, `frontend/src/App.tsx`

This report does not assert that the workspace is ready to train. The source pipeline exists, but registered backing data and reproducible current artifacts must first be reconciled with the retained raw sources and reset history.
