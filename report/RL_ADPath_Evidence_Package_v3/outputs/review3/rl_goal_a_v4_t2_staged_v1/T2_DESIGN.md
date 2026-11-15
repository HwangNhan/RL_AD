# T2_DESIGN: T2 Staged C5 → K1 (rl_goal_a_v4_t2_staged_v1, 2026-11-11)

Written before any T2 run. Status of every result produced under this design: development only, no confirmatory holdout.

## 1. Candidate (the only one)
T2 trains one tabular Q-table for 200,000 episodes. The step-size coefficient depends only on the episode number:

| Phase | Episodes | Coefficient c | Effective step at the n-th update of (s, a) |
|---|---|---|---|
| 1, C5 warm-up | 1 – 50,000 | 0.5 | 0.5 / √n |
| 2, K1 stabilisation | 50,001 – 200,000 | 0.1 | 0.1 / √n |

- **n** is the shared update count `lr_counts[(s, a)]` of the C5 configuration (counter mode c5_shared). It is raised by every online and every reverse-replay update, before that update's step is computed, and it is also the counter used by count-based exploration.
- **Schedule name:** `staged-c5-50k-k1-150k-v1`.
- **Pure function:** `alpha_coefficient_for_episode(completed_episode)` returns 0.5 for episodes 1–50,000 and 0.1 for episodes 50,001–200,000. Any other value (≤ 0, > 200,000, non-integer, bool) raises `ValueError`.
- "Episode" means the 1-based number of the episode being trained. Every update inside episode e, online and replay, uses c(e).

## 2. What crosses the phase boundary unchanged
There is one training loop. At the boundary only the coefficient changes. Kept as the same objects:
- the Q-table, `lr_counts`, the exploration counter and the action trials;
- the three split-v1 RNG streams (selection, outcome, exploration), with no re-seeding and no new `Random`;
- epsilon (C5 decay 0.9999389158169231 per episode, floor 0.4; it reaches the floor near episode 15,000 and stays there);
- the replay buffer semantics (reverse replay of the episode just played, 1 pass);
- telemetry, state visits and coverage.

There is no serialisation or reload, and tie-break and action order are unchanged.

Everything else is the C5 configuration:
- reward C5 Frozen, γ = 1.0, count-based exploration, Q init 0, state representation decision-v3;
- training filter c5-fast-goal-filter, failed_actions and STOP semantics;
- inference contract goal-a-v4-demo-q-policy-c5-v1 (fallback, ties);
- H = 8, probabilities, environment, exact evaluator.

## 3. Implementation
- **Locked trainers:** `q_trainer.py` and `q_trainer_counted.py` are byte-locked and not edited.
- **New module `src/rladpath/training/q_trainer_staged.py`:**
  - It copies the c5_shared path of the locked trainer (already re-implemented and proven bit-identical in `q_trainer_hybrid`) into one loop.
  - The step is `alpha_coefficient_for_episode(episode) / sqrt(n)`.
  - The checkpoint observer receives a deep copy of the table plus measurement-only counters; instrumentation does not touch the RNG or the table.
- **Consequence:** episodes 1–50,000 of T2 are exactly C5-50k. The T2 checkpoint at 50,000 must have the C5-50k Q SHA of the same task and seed (gate G18, all 105 runs).
- **Experimental contract:** `goal-a-v4-demo-q-policy-exp-t2-staged` in `grounded_v4_q_policy.py`. Its cache identity is schedule + phase boundary + coefficients + total episodes, distinct from C5, K1 and K4. The production contract `goal-a-v4-demo-q-policy-t2-staged-v1` is created only if every gate (development, OOS, Demo) passes.

## 4. Controls (not re-run; locked in CONTROL_EVIDENCE_LOCK.json)
| Control | Evidence | Mean DP − Q | Median seed std |
|---|---|---|---|
| C5-50k | closure K0 (= K4 C5, Q SHA 105/105) | 1.523 | 0.319 |
| K1-50k | closure K1 (= K4 K1, Q SHA 105/105) | 0.691 | 0.076 |
| C5-200k | closure K2 | 1.279 | 0.164 |
| K1-200k / K3 | closure K3 | 0.447 | 0.040 |

Spot reproduction before the T2 runs:
- C5-50k and K1-50k: D09, seed 2.
- C5-200k and K1-200k: D20, seed 2 (the cheapest 200k task in the closure).

Every Q SHA must equal the locked one, otherwise nothing runs.

## 5. Why this candidate could fail (stated before results)
- At episode 50,001 most visited pairs already have large n. Phase 2 therefore takes small steps (0.1/√n with n large).
- Noise accumulated in phase 1 decays only slowly. T2 may end between C5-200k and K1-200k.
- G8 (mean DP − Q ≤ K1-200k) is the hardest gate.

## 6. Gates, OOS, Demo regression, final states
See `PREREGISTERED_PLAN.json` (G1–G19, then OOS descriptive, then Demo regression, then the production contract). Any failure means no candidate change, no new phase boundary and no new schedule.
