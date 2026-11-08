# PROJECT MAP — RL-ADPath (Goal A V4)

A reinforcement-learning study that predicts/ranks choke points on Active Directory attack graphs. This map says where everything is and how to run it. It does not restate the thesis.

## Where things are
| What | Where |
|---|---|
| App launcher (backend + frontend together) | `run_app.py` |
| Pipeline entry / report entry | `run_pipeline.py`, `generate_report.py` |
| Backend (FastAPI) | `src/rladpath/api/` (`service.py` wires routers; `grounded_v4_api.py` = V4 upload + research-results endpoints) |
| Frontend (React/Vite) | `frontend/src/` (pages `GroundedV4Page.tsx` = `/grounded`, `ResearchV4ResultsPage.tsx` = `/rl-final-results`) |
| Goal A V4 model (RL core) | `src/rladpath/env/goal_a_v4/` (`model.py`, `mdp.py`, `slice.py`, `facts.py`, `task_profiles.py`, `analysis.py`, `research_runner.py`, `research_smoke.py`) |
| Official research dataset | `datasets/ad_final_adsynth_v2.jsonl` (SHA `5859eabe…6898b7`; ADSynth-derived synthetic, built by `scripts/build_ad_final_adsynth_v2.py`) |
| 615-run orchestrator / single-case / aggregate | `scripts/r3_probes/v4_full_runner.py`, `v4_single_case.py`, `v4_aggregate.py` |
| Tests | `tests/` (V4: `tests/test_goal_a_v4_*.py`, results API: `tests/test_goal_a_v4_results_api.py`) |
| 615-run results (the thesis numbers) | `outputs/review3/rl_goal_a_v4_completion_v1/results_v4/` + raw rows in `.../full_runs_v4/rows/` |
| Browser UAT evidence | `outputs/review3/rl_goal_a_v4_ui_amendment_v1/` (`BROWSER_UAT.json`, `uat*/`) |
| Evidence index + outputs guide | `outputs/OFFICIAL_EVIDENCE_INDEX.md`, `outputs/README.md` |

## Commands
```
# backend gates
python scripts/run_rl_goal_a_v4_release_tests.py          # 135 pass
pytest tests/test_goal_a_v4_results_api.py                # 6 pass

# frontend (install first — node_modules is not shipped)
npm ci --prefix frontend
npm run typecheck --prefix frontend
npm run lint --prefix frontend
npm run test --prefix frontend -- --run                   # 420 pass
npm run build --prefix frontend

# run the app (needs frontend deps installed)
python run_app.py
#   /rl-final-results  -> locked research results (615 runs, 5 profiles)
#   /grounded          -> upload a SharpHound-shaped ZIP (demo, not research)
```

## Which numbers are what
- **Research results** (thesis): `outputs/.../rl_goal_a_v4_completion_v1/results_v4/`, served read-only (SHA-verified) at `/rl-final-results`. 615 runs = 41 tasks × 3 manifest seeds × 5 Q seeds.
- **Demo uploaded result** (`/grounded`): a single task from an uploaded ZIP, labelled "Uploaded dataset result" — **not** part of the registered research.
- **Historical evidence** (V1–V3): under `outputs/` (see `outputs/README.md`), kept in place.
- **Runtime cache**: `outputs/app_sessions/`, `frontend/node_modules`, `frontend/dist`, `__pycache__` — regenerable.

## Caveats (unchanged)
DP exact only within the registered experiment slice; Uniform(0,0.2) edge pf/pd are simulation coefficients (not MITRE probabilities); `REAL_SHARPHOUND_EXTERNAL_NOT_TESTED`; no A3.
