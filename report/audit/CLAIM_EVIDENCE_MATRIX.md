# CLAIM_EVIDENCE_MATRIX — Chapters 3–6

**Abbreviations:**
- `R3/` = `outputs/review3/`; code paths are relative to `src/rladpath/`.
- **Status:** VERIFIED = checked in code/evidence (and, where cited, the academic source verified per SOURCE_AUDIT); PARTIAL = internally verified but the external source is only partly supporting, metadata-only, or the claim is bounded; MISSING = no evidence.

| # | Claim | Code/module | Evidence | Academic source | Chapter | Status |
|---|---|---|---|---|---|---|
| 1 | The reward is C5 Frozen: −1 step, +100 goal, −50 detection; nets +99 / −51 | `env/reward_grounded_v2.py:14–30` | `R3/rl_goal_a_v4_t2_engineering_release_v1/INTEGRITY_AFTER.json` (reward digest `c448313652aebc2a`) | [13] printed p. 776 | 3.5, 4.6 | VERIFIED |
| 2 | The reward contract is separate from the Q-training contract | `api/grounded_v4_q_policy.py:62` (`REWARD_CONTRACT`) vs `T2_PRODUCTION_CONTRACT` | export field `reward_contract: C5 Frozen` together with `q_policy_contract` | – | 3.7, 4.7 | VERIFIED |
| 3 | T2 Staged is the default for new Demo jobs | `api/grounded_v4_demo_analysis.py:54` | `R3/…t2_engineering_release_v1/RELEASE_DECISION.json`; clean-room `verify.log` | – | 3.7, 4.7, 5.8 | VERIFIED |
| 4 | T2 = 200,000 episodes, phase boundary 50,000, c = 0.5 then 0.1, no reset | `training/q_trainer_staged.py:30–52` | `RELEASE_DECISION.json` `frozen_t2` | – (internal) | 3.7 | VERIFIED |
| 5 | The T2 checkpoint at 50,000 reproduces the C5 Q SHA | `q_trainer_staged.py` (single loop) | `R3/rl_goal_a_v4_t2_staged_v1/FINAL_HANDOFF.md` G18 105/105; clean-room `5f8ab2de…` | – | 5.7, 5.14 | VERIFIED |
| 6 | The 615 runs are C5, not T2, and were not retrained | `env/goal_a_v4/analysis.py`; `configs/grounded_v2_c5_freeze.yaml` | `R3/rl_goal_a_v4_final_technical_closure_v1/REPRODUCTION_615.csv` 615/615 identical | – | 5.6 | VERIFIED |
| 7 | Demo jobs use exactly Q, Dijkstra, Myopic Greedy and DP | `grounded_v4_demo_analysis.py:47–48`; `_cached` | export `methods` = [q, dijkstra, greedy, dp] | – | 3.8, 4.8 | VERIFIED |
| 8 | Topology Greedy belongs only to the 615 study and historical jobs | `env/goal_a_v4/analysis.py:43–58` | `PROFILE_DESCRIPTIVE.csv` column `greedy_*` | – | 3.8, 5.6 | VERIFIED |
| 9 | All four methods are evaluated in the same H = 8 environment | `env/goal_a_v4/mdp.py:70–86`; `analyze_demo` | export `horizon: 8`, `method_environment` | – | 3.4 | VERIFIED |
| 10 | MemberOf is a supporting relation, not an RL action | `env/goal_a_v3/model.py` (closure); `goal_a_v4_verified_choke.py` (`SUPPORTING_RELATION_NOT_ACTION`) | `DEMO_READINESS.json` `memberOfIsAction: false` | [14] (semantics) | 3.3, 4.4 | VERIFIED |
| 11 | High occupancy is only a policy hotspot | `goal_a_v4_verified_choke.py` (`HOTSPOT_WARNING`) | Demo1: the Dijkstra rank-1 hotspot (occupancy 1.0) is HIGH_IMPACT, not a choke | [10] Sec. 9 (on-policy distribution; partial) | 3.10, 5.13 | VERIFIED (source PARTIAL) |
| 12 | A verified choke = single-edge removal from the original model with proven unreachability within H = 8 | `goal_a_v4_verified_choke.py` (`counterfactual`, `_full_model_check`) | `R3/rl_goal_a_v4_verified_choke_v1/CHOKE_DEFINITION.md`; 67/67 chokes full-model proven | – | 3.10, 4.11 | VERIFIED |
| 13 | A single-edge choke differs from a minimal cut set | `verifiedMinimalCutSets`, `PAIR_SEARCH_LIMIT` | 41 tasks: 67 chokes, 18 cut sets; 14 tasks without a single-edge choke | [3], [5] (edge blocking context) | 3.10, 5.13 | VERIFIED |
| 14 | Dijkstra is a fixed unit-cost shortest-path baseline that stops at the first failure | `goal_a_v3/baselines.py::shortest_path`; `traditional_baselines_v1.fewest_hop_path` | technical closure handoff Q7 | [19] | 3.8 | VERIFIED |
| 15 | Myopic Greedy uses only the one-step expected reward | `grounded_v4_demo_analysis.py::MyopicGreedyV1` | `R3/rl_goal_a_v4_fixed_h8_myopic_v1/FINAL_HANDOFF.md` (AST/spy tests) | [10] Ch. 2 (greedy) | 3.8 | VERIFIED |
| 16 | DP is the exact optimum and upper bound in the evaluated model/slice | `goal_a_v3/exact.py` | 0 runs with Q > DP (615 + 420 dev + 294 OOS + Demos) | [10] Ch. 4 (DP) | 3.8, 5.15 | VERIFIED |
| 17 | Q never exceeds DP (no "Q beats DP" claim) | `analyze_demo` guard | technical closure Q25 | – | 5 | VERIFIED |
| 18 | T2 is a post-hoc engineering release, development-frozen, with no fresh holdout | `T2_PRODUCTION_CONTRACT` fields | `RELEASE_DECISION.json`; `FRESH_HOLDOUT_REQUIRED.md` | – | 3.7, 5.8, 6.5 | VERIFIED |
| 19 | VerifiedChoke v2 fallback 6/56 = 10.7 % (C5 3/42) | `knownLimitation` in the contract | `DEMO_READINESS.json`; export `q_diagnostics.fallback` | – | 5.11, 6.5 | VERIFIED |
| 20 | 615: Q 47.5577, DP 48.7066, Dijkstra 41.3340, Topology Greedy 45.5877 | – | `R3/rl_goal_a_v4_correction_v1/corrected_results/PROFILE_DESCRIPTIVE.csv` | – | 5.6 | VERIFIED |
| 21 | No Holm-adjusted p < 0.05 for Q vs the best baseline per profile | – | `STATISTICAL_TESTS_CORRECTED.csv` (ACL 0.0859, MIXED 0.105, KERBEROS 0.25, GPO 0.260) | [20], [21] (method origin) | 5.12 | VERIFIED (sources metadata-only) |
| 22 | 615 remediation: Q top-3 ΔP(goal) 0.4809 vs DP 0.4854, Dijkstra 0.4084, Topology Greedy 0.4658 | – | `REMEDIATION_SUMMARY.csv` | – | 5.13 | VERIFIED |
| 23 | K1 frozen as development-only; K2/K3 failed the runtime gate G9 | `grounded_v4_q_policy.py` (K1) | technical closure handoff Q14–15 | – | 5.7 | VERIFIED |
| 24 | K4: no promotion (G1, G2, G4, G5, G6, G8 failed) | `training/q_trainer_hybrid.py` | `R3/rl_goal_a_v4_k4_hybrid_v1/FINAL_HANDOFF.md` | – | 5.7 | VERIFIED |
| 25 | T2 development: G5 failed, median 13.2802 < 13.2923 | – | `R3/rl_goal_a_v4_t2_staged_v1/FINAL_HANDOFF.md` | – | 5.7 | VERIFIED |
| 26 | T2 OOS: 49/0/0, mean 9.012, CI [6.808, 11.400]; V1 and V7 failed | – | `R3/rl_goal_a_v4_t2_oos_eval_v1/FINAL_HANDOFF.md`, `OOS_EVALUATION.json` | [22] (bootstrap origin) | 5.8, 5.12 | VERIFIED |
| 27 | Demo readiness: VerifiedChoke failed D4 | – | `R3/rl_goal_a_v4_t2_demo_readiness_v1/FINAL_HANDOFF.md` | – | 5.8 | VERIFIED |
| 28 | Demo1/Demo2/VerifiedChoke metrics for the four methods | – | `R3/…t2_engineering_release_v1/exports/C5_new_{Demo1,Demo2,VC}.json` (T2 contract inside) | – | 5.9–5.11 | VERIFIED |
| 29 | VerifiedChoke: the Q top-3 remediation set is not effective (bypass exists); the Dijkstra/DP sets are effective | `remediationSets` | `C5_new_VC.json` | – | 5.11, 5.13 | VERIFIED |
| 30 | pf/pd ~ U(0, 0.2) is a simulation assumption | `env/grounded_transition_v2.py` | – | [18] PDF p. 9 | 3.4 | VERIFIED |
| 31 | Three-way edge outcome (detection terminal, failure non-terminal) | `grounded_transition_v2.py` (`outcome`) | – | [18] PDF p. 4 | 3.4 | VERIFIED |
| 32 | The optimal attacker problem with pf/pd is #P-hard (motivation for approximation) | – | – | [18] abstract | 3.1, 3.6 | VERIFIED |
| 33 | Probability-aware Dijkstra with −ln(ps) exists in the literature but is not in the V4 Demo | – | not computed in V4 (historical Goal B only: `R3/rl_final_integration_v1/FINAL_EVIDENCE_README.md`) | [3] PDF p. 4 | 3.8, 5.16 | VERIFIED (as a limitation) |
| 34 | Q-learning update and off-policy property | `q_trainer_counted.py` | – | [10] Sec. 6.5; [12] | 3.6 | VERIFIED (source sections) |
| 35 | α = c/√n violates the second Robbins–Monro condition | trainer `visit` schedule | `ROOT_CAUSE_REPORT.md` | [10] Ch. 2, eq. (2.7) | 3.6, 5.15 | VERIFIED |
| 36 | ADSynth produces tiered synthetic AD graphs loadable in BloodHound | `scripts/build_ad_final_adsynth_v2.py` | dataset SHA `5859eabe…98b7`; 387 nodes, 1,702 edges, 80 augmentation edges | [11] | 3.3, 5.4 | VERIFIED |
| 37 | SharpHound output = JSON collections ingested by BloodHound | `api/grounded_v4_intake.py`; `data/snapshot_importer.py` | – | [15]; [11] PDF p. 5 | 4.3 | PARTIAL (web URL missing) |
| 38 | Kerberoasting semantics (SPN service tickets, offline cracking) | `env/goal_a_v4/model.py` (KERBEROAST) | – | [16] | 3.3 | PARTIAL (URL access date) |
| 39 | Event 4769 is telemetry, not a detection probability; ML detection was evaluated on only 3 malicious test events | – | – | [23] PDF p. 5; [24] PDF p. 3, 5 | 5.16, 6.6 | VERIFIED |
| 40 | MDP is a standard model class for attack-graph analysis | – | – | [17] PDF p. 7 | 3.4 | VERIFIED |
| 41 | Clean-room: backend 248/249, Vitest 558/559, Demo1 Q SHA reproduced, 175.5 s | – | `R3/…t2_engineering_release_v1/commit_clean_room/CLEAN_ROOM_REPORT.md` | – | 5.14 | VERIFIED |
| 42 | Integrity: 3,113 locked files unchanged; model digest `158786…f719` | `api/goal_a_v4_integrity.py` | `outputs/maintenance/source_review_cleanup_v1/INTEGRITY_AFTER.json` | – | 4.16, 5.14 | VERIFIED |
| 43 | Sensitivity: the Q − Dijkstra sign is stable for ACL, MIXED and FULL under pf/pd narrow/wide and the reward regimes; the GPO sign flips | – | `R3/rl_goal_a_v4_pfpd_sensitivity_v1/sign_stability.csv`; `…reward_sensitivity_v1/sign_stability.csv` | – | 5.12, 5.16 | VERIFIED |
| 44 | Learning reproduction: 15/15 Q SHA and row identical | – | `R3/rl_goal_a_v4_learning_repro_v1/FINAL_HANDOFF.md` | – | 5.14 | VERIFIED |
| 45 | RL generalises to unseen enterprise topologies (claim from Ch. 2 literature) | – | – | [9] (unverified quotes) | – | **MISSING for RL-ADPath** — not claimed for this project |
| 46 | Real AD lab / real SharpHound holdout evaluation | – | none | – | 6.6 | **MISSING** (future work) |
| 47 | Measured pd values from SOC telemetry | – | none | – | 5.16 | **MISSING** (stated as a limitation) |
