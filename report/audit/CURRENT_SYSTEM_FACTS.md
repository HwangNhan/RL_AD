# CURRENT_SYSTEM_FACTS — RL-ADPath at HEAD `d333dd2` (branch `tago`, clean, equal to `origin/tago`)

These facts were checked against the source code (trust level 1) and the locked evidence (level 2). Paths are relative to `A1/`.

## A. Release snapshot
- **Commits:**

  | Commit | Content |
  |---|---|
  | `941c611` | fixed-H8 demo, MemberOf provenance |
  | `a291716` | task graph, verified-choke frontend |
  | `5ed3f6c` | selector v2, resource gate, Q-policy contract |
  | `53f4390` | T2 release |
  | `4b2308c` | progress bar |
  | `32fff87` | Overlay Only button removed |
  | `d333dd2` | separate result view |

- **Toolchain:** Python 3.14.8; FastAPI 0.128.8; uvicorn 0.30.6; networkx 3.7. Node 24.21.0; React 18.3; Vite 8.3.4; Vitest 5.0.3; TypeScript 5.5; Cytoscape 3.30.
- **Entry points:**
  - `run_app.py` launches uvicorn `rladpath.api.main:app` and Vite;
  - `src/rladpath/api/grounded_v4_api.py` holds the router;
  - `grounded_v4_worker.py` runs jobs;
  - `grounded_v4_demo_analysis.py::analyze_demo` runs the analysis;
  - `frontend/src/pages/GroundedV4Page.tsx` is the UI.

## B. Contracts (source of truth)

| Contract | Value | File |
|---|---|---|
| Model | `a3-capabilities-v4-goal-a-gpo` | `env/goal_a_v4/model.py` |
| Reward | `reward_profile_rigaki_goel_v1`, step −1, goal +100, detection −50 ("C5 Frozen") | `env/reward_grounded_v2.py:14–20` |
| Demo contract | `goal-a-v4-demo-h8-four-methods-v2`, `DEMO_HORIZON = 8` | `api/grounded_v4_demo_analysis.py:39–43` |
| Method set | `goal-a-v4-demo-four-method-v1`, `METHOD_KEYS = ('q','dijkstra','greedy','dp')` | same file, `:47–48` |
| Greedy | `myopic-greedy-v1` | same file, `:44` |
| Production Q policy | `goal-a-v4-demo-q-policy-t2-staged-v1` (T2 Staged) | `grounded_v4_demo_analysis.py:54`; `api/grounded_v4_q_policy.py:142` |
| T2 formula | c(e)/√n; c = 0.5 for episodes 1–50,000, 0.1 for 50,001–200,000 | `grounded_v4_q_policy.py:116`; `training/q_trainer_staged.py:30–45` |
| Selector | `goal-a-v4-topology-selector-v2`, `MAX_GATE_CHECKS = 8` | `api/grounded_v4_recommender.py:25–27` |
| Resource gate | `goal-a-v4-resource-gate-v1`; budget `demo-operational-budget-v1`: ≤ 2,000 universe states, ≤ 200 actions, 20 s, 512 MiB | `api/grounded_v4_resource_gate.py:30–45` |
| Verified choke | `goal-a-v4-verified-choke-v1`, H = 8, EPS 1e-9, FULL_MODEL_STATE_LIMIT 20,000, PAIR_SEARCH_LIMIT 60 | `api/goal_a_v4_verified_choke.py:34–39` |
| Task graph | `grounded-v4-task-graph-v1` | `api/grounded_v4_task_graph.py` |
| Worker guard | 3 GiB tree memory, 1,800 s | `api/grounded_v4_api.py:562–563` |
| C5 config | `configs/grounded_v2_c5_freeze.yaml`, SHA-256 `e499e2b5…a0af` | — |

## C. MDP (code facts)
- **State:** `GroundedState(ad_state, failed_actions, detected)`, where `ad_state` = V4State: accounts, admin_hosts, members_added, granted, owned, controlled_gpos, modified_gpos, remaining_steps.
- **Decision key:** `(canonical_sort_key incl. remaining_steps, sorted failed_actions, detected)`.
- **Initial state:** accounts = {entry}, remaining_steps = 8.
- **Goal A:** some enabled in-domain User whose MemberOf closure (snapshot plus `members_added`) reaches the RID-512 group.
- **Horizon:** H = 8 is hard-coded in `build_research_task` (`env/goal_a_v4/mdp.py:70–86`), and `analyze_demo` raises if H ≠ 8. The legacy `build_task` (H = d* + 1) still exists but is not used by Demo jobs.
- **Actions:** 12 types. ADD_MEMBER, CONTROL_OBJECT (User; Computer via LAPS), KEY_CREDENTIAL_ACCESS, GRANT_RIGHT, TAKE_OWNERSHIP, ADMIN_ACCESS, HOST_IDENTITY, SESSION_CREDENTIAL_ACCESS, KERBEROAST, CONTROL_GPO, MODIFY_GPO, GPO_APPLY_HOST.
- **Action IDs:** the ID is SHA-1 of `source|target|type|capability[|extra]`.
- **STOP:** `__GOAL_A_V3_VOLUNTARY_STOP__`. Allowed only when not detected, steps remain and the goal is not met; reward 0; terminal. It is never an edge.
- **Transition:**
  - one uniform draw u: success if u < ps, failure if u < ps + pf, otherwise detection;
  - failure keeps the AD state, uses a step and adds the edge to `failed_actions` (no retry);
  - detection is terminal.
- **Probabilities:** pf, pd ~ U(0, 0.2) per stable edge, sampled once per manifest (`sha256-uniform53-v1`). Demo manifest seed 20261104.
- **Reward:** net per transition: step −1, goal +99, detection −51 (detection wins). STOP = 0; dead end and horizon add 0; γ = 1.0.
- **MemberOf:** a supporting relation (closure). Never an action, never in d*, the Q-table or the choke candidates (`SUPPORTING_RELATION_NOT_ACTION`).

## D. Learning (code facts)
- **Trainer:** `training/q_trainer_counted.py::train_counted`.
  - Count-based exploration: with probability ε choose the least-updated action, otherwise argmax Q with ties broken by least count.
  - Q starts at 0; ε goes from 1.0 to 0.4 with decay 0.9999389158169231 per episode.
  - α = c/√n, where n counts online and replay updates of (s, a); one reverse-replay pass per episode; γ = 1.
- **C5:** c = 0.5, 50,000 episodes. **K1:** c = 0.1, 50,000. **K4:** (0.1 + 0.4/(1 + n/N0))/√n, N0 ∈ {100, 500, 2000}. **T2:** `q_trainer_staged.py`, one loop, PHASE_BOUNDARY 50,000, TOTAL_EPISODES 200,000; Q, n, ε and RNG are not reset.
- **Inference (`make_policy`):** candidates are the goal-filtered legal actions plus STOP; an untried action has Q = 0; ties go to the smallest action ID; an unseen state falls back to the smallest action ID.
- **Worker episodes:** `demo_episodes()` = the contract episodes (T2: 200,000). Checkpoints 1k, 5k, 10k, 25k, 50k and the final one.

## E. Baselines and evaluation
- **Dijkstra:** `goal_a_v3.baselines.shortest_path` → fewest-hop fixed plan (unit cost). Stops (STOP) at the first failure.
- **Myopic Greedy v1:** `MyopicGreedyV1` takes argmax of the expected immediate reward Σ P(o)·r(o). It uses no future value, Q, DP or reachability; ties go to the smallest edge key.
- **DP:** `goal_a_v3.exact.solve`, a memoised finite-horizon exact evaluation with STOP, max_states 3,000,000. It is the exact optimum in the registered slice/environment. `analyze_demo` raises if Q or Greedy exceeds DP + 1e-9.
- **Evaluation:** `exact.evaluate` gives exact expected return, P(goal), P(detected), expected real actions and P(stop).
- **Topology Greedy:** `baselines.Greedy`. Used only in the 615 research analysis (`env/goal_a_v4/analysis.py`) and in historical jobs.

## F. Choke methodology
- **Policy hotspot:** occupancy > 0 under `choke.exact_policy_occupancy`.
- **High-impact edge:** still reachable after removal, but ΔP(goal) > 1e-9, ΔV > 1e-9 or d* increases.
- **Verified structural action choke:** the task is reachable within H = 8, and blocking that edge alone on a fresh copy of the original environment makes Goal A unreachable within H = 8. Proven on the unsliced full model (least fixed point, or bounded BFS H = 8).
- **Minimal cut sets:** from effective remediation sets, plus an exhaustive pair search when there are ≤ 60 non-choke candidates. Sets larger than 2 edges are not searched exhaustively.

## G. Engineering pipeline
- **Intake:** ZIP limits are 128 MiB archive, 512 entries, 64 MiB per member, 128 MiB uncompressed; JSON members only; no encryption, duplicates or name collisions.
- **Dataset identity:** datasetSha256 = SHA-256 of the ZIP; loadedSha256 = digest of the parsed JSON.
- **Survey:** statuses reachable / no_path_within_horizon / goal_already_satisfied / inconclusive; limits max_pairs 10,000, max_states 50,000, H = 8.
- **Automatic selection:** lexicographic topology key A–I; the first candidate that passes the resource gate is recommended; it reads no Q/DP/return.
- **Job submission:** preflight (409) → resource gate (409) → cache identity → cache hit/miss → one worker at a time (429).
- **Cache identity:** includes dataset, pair, H, profile, config SHA, source digest, demo contract identity and the Q-training key. It does **not** include the selection mode, so Automatic and Manual share the cache.
- **Stale caches:** `_cached` fails closed (409 `cache_corrupt`) on a contract mismatch.
- **Graph:** rebuilt from the verified snapshot; any mismatch → `GRAPH_PROVENANCE_UNAVAILABLE`. Views are focus / path / all; the Overlay Only button was removed in `32fff87`.

## H. Measured results (trust level 2)
See `CLAIM_EVIDENCE_MATRIX.md`. Headline values:

| Study | Q | DP | Dijkstra | Other |
|---|---|---|---|---|
| 615 C5 (all profiles) | 47.5577 | 48.7066 | 41.3340 | Topology Greedy 45.5877 |
| T2 Demo1 | 56.4938 | 56.4938 | 50.3272 | Myopic 56.4031 |
| T2 Demo2 | 27.2155 | 27.3943 | 24.3299 | Myopic 10.4185 |
| T2 VerifiedChoke v2 | 14.8896 | 19.1671 | 9.9586 | Myopic −33.3909; fallback 6/56 = 10.7 % |
| T2 OOS (49 tasks × 3 seeds) | — | — | — | W/D/L 49/0/0; mean Q − Dijkstra 9.012, CI [6.808, 11.400]; V1 and V7 failed |
| T2 development (105 runs) | — | — | — | G5 failed (13.2802 < 13.2923) |

**Fresh confirmatory holdout:** none.
