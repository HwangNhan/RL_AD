# Root cause: why Q-learning does not beat the baselines consistently

**Conclusion (measured).** The main cause is **estimation variance under the frozen C5 step-size schedule**, not an implementation bug.

- With `alpha_schedule: visit`, the step is `0.5/√n`. The square of this step does not sum to a finite value, so the Robbins–Monro condition does not hold. The standard deviation of a Q estimate therefore falls only as about n^−¼, not n^−½.
- Terminal outcomes have a large spread: in the C5 reward, goal = +99, failure = −1 per step, detected = −51.
- So Q values at decision states stay noisy by several points even after hundreds or thousands of visits. That noise is about the same size as the gap between competing actions.
- Bootstrapping carries the error from rarely visited deep states up to the root.
- The greedy choice at the root is then close to random among near-equal actions, and the policy changes from checkpoint to checkpoint. That is why the learning curve is not monotone.

Evidence is in `logs/` (scripts in `logs/scripts/`): `root_cause_probe.json`, `bias_trace_demo2.json`, `bias_trace_d19.json`, `stepsize_sim.json`. Demo1, Demo2 and D04/D19/D20 were used for **diagnosis only**. Nothing was selected on them.

## 1. Regret of the final policy, by cause
`root_cause_probe.py` trains C5 with seed 1 for 50,000 episodes. At every decision state the final policy reaches, it compares the chosen action with the DP-optimal action and computes regret = Q\*(best) − Q\*(chosen), weighted by the exact reach probability.

| Task | DP | Q (50k) | Regret from noisy estimates of tried actions | From untried actions | From unseen states |
|---|---|---|---|---|---|
| Demo1 | 56.494 | 56.494 | 0 | 0 | 0 |
| Demo2 | 27.394 | 13.878 | **13.516** | 0 | 0 |
| D04 | 64.429 | 59.535 | **4.894** | 0 | 0 |
| D19 | 59.296 | 54.221 | **5.009** | 0.030 | 0.036 |
| D20 | 51.173 | 49.415 | **1.692** | 0.014 | 0.052 |

At 50,000 episodes, practically all of the regret comes from actions that **were tried**, often thousands of times, but whose estimates are ranked wrongly. The intermediate checkpoints of the probe have no per-checkpoint trial counts, so their split between "untried" and "noisy" is **not reliable** and is not used. Only their returns are used: Demo2 26.0 → 17.5 → 21.5 → 17.5 → 20.5 → 18.9 → 22.9 → 13.9 over 1k…50k episodes.

## 2. Where the error starts (Demo2, along the DP-optimal path, `bias_trace_demo2.json`)
| Reach P | Steps left | Learned Q(s,a\*) | Q\*(s,a\*) | Learned Bellman target | Trials | Local error | Propagated error |
|---|---|---|---|---|---|---|---|
| 1.000 | 8 | 15.374 | 27.394 | 15.511 | 10,063 | −0.14 | **−11.88** |
| 0.813 | 7 | 18.892 | 34.321 | 21.926 | 1,900 | −3.03 | **−12.39** |
| 0.651 | 6 | 39.710 | 56.142 | 56.142 | 316 | **−16.43** | 0.00 |
| 0.136 | 7 (1 failed edge) | 25.108 | 22.466 | 27.029 | 676 | −1.92 | +4.56 |
| 0.109 | 5 (1 failed edge) | 41.981 | 34.321 | 47.358 | 364 | −5.38 | +13.04 |

- Local error = learned Q − learned target. Propagated error = learned target − Q\*.
- The depth-2 state was tried 316 times and is 16.4 below its own target, which here is exact because its children are terminal.
- That error passes almost unchanged to the root: the root's own target is 15.51, while its estimate is 15.37.
- On the failure branches the errors are **positive** (+4.6, +13.0). So this is variance, not a one-directional bias.
- D19 shows the same pattern (`bias_trace_d19.json`).

## 3. Check of the size of the effect (`stepsize_sim.json`)
At that depth-2 state, the target of the optimal action has three outcomes: +99 with p = 0.651, −1 with 0.190, −51 with 0.159. Mean 56.14, standard deviation **60.34**. 20,000 simulated replications of the C5 update from Q = 0 give:

| Samples n | Std of estimate, C5 (0.5/√n) | Std of estimate, sample mean (1/n) | P(estimate < truth − 16), C5 |
|---|---|---|---|
| 316 | **7.32** | 3.38 | 1.7% |
| 1,000 | 5.44 | 1.92 | 0.2% |
| 5,000 | 3.62 | 0.86 | 0% |

The −16.4 observed is about 2.2σ. That is plausible among the many decision states of a task. Under C5, 4× more samples cut the standard deviation by only about 1.4×.

## 4. Candidate causes ruled out (code and test)
| Hypothesis | Verdict | Evidence |
|---|---|---|
| Checkpoints share the live table | no | `q_trainer.observe` passes `copy.deepcopy(q_table)` |
| `failed_actions` missing from the state key | no | `decision_key = (ad_state.canonical_sort_key(), sorted(failed_actions), detected)` |
| Bootstrap after a terminal transition | no | trainer: `done` → target = r |
| Q reading the goal filter wrongly | no | the optimal action is in the training view at every traced state (`optimal_action_in_trainview: true`) |
| STOP chosen by a bug | no | STOP is chosen only where every learned real-action value is < 0 (row default 0), for example D04/D19/D20 at reach p ≤ 0.016. This is a consequence of noisy negative estimates. |
| Fallback picks an illegal action, or fallbacks counted twice | fixed earlier (F14) / no | `make_policy` picks from the legal view; counters tested |
| Seed lost across the worker subprocess | no | `q_seed = 1` is set in the worker; Q SHA is stable across jobs (UAT miss and hit) |
| Result digest unstable over JSON | fixed earlier (F13) | round-trip test |
| Unseen successor bootstraps to 0 | real, but minor | only on branches with reach p ≈ 0.01 (Demo2 failed-edge states); weighted regret ≤ 0.05 per task |

## 5. What follows for the candidates
The frozen trainer offers these settings: alpha (fixed/visit), epsilon schedule, exploration type, replay passes and episodes. Its `q_trainer.py` is byte-locked, so a true 1/n step cannot be added without editing a locked file. Two levers act directly on the measured cause:
- a smaller step constant (alpha 0.5 → 0.1 under the same `visit` schedule), which lowers the variance at equal budget;
- more episodes (50k → 200k), which raise n at every state.

Both are pre-registered as candidates in `PREREGISTERED_PLAN.json`, together with their combination and the C5 control. Earlier rounds (td_repair_v1, r5–r7, UCB, Q-policy v2) changed exploration, replay or the policy contract and are not repeated.
