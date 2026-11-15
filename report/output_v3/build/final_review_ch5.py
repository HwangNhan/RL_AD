"""Final review: edits of CHAPTER_5_DRAFT.md and CHAPTER_6_DRAFT.md. No result number is changed."""
import re

SRC = ' (Source: Authors\u2019 experimental results)'


def run(path, R, post=None):
    s = open(path, encoding='utf8').read()
    s = re.sub(r',?\s*\[A\d+\](?:,?\s*\[A\d+\])*', '', s)
    miss = []
    for a, b in R:
        if a not in s:
            miss.append(a[:100])
            continue
        s = s.replace(a, b)
    if post:
        s = post(s)
    open(path, 'w', encoding='utf8').write(s)
    print(path.split('\\')[-1], 'missing', len(miss))
    for m in miss:
        print('   ', m)
    left = [x for x in re.findall(r'`[^`\n]+`', s)]
    print('   backticks left:', left[:40])


T39 = '''Table 39: Task sets and their roles (Source: Authors\u2019 experimental design)

| Set | Tasks | Runs | Policy | Role |
|---|---|---|---|---|
| Registered study | 41 (ACL 10, KERBEROS 10, GPO 10, MIXED 10, FULL 1) | 41 × 3 manifests × 5 Q seeds = 615 | C5, 50,000 episodes | scientific |
| Development | 21 (D01–D21), disjoint from the 41 | 5 seeds per task per candidate (K round 420 runs; K4 525; T2 105 new runs) | K0–K3, K4-A/B/C, T2 | selection (non-confirmatory) |
| OOS (within-dataset) | 49 (O01–O49) | 49 × 3 seeds = 147 per policy | T2, C5-50k, K1-50k | descriptive validation |
| Demo datasets | Demo1, Demo2, VerifiedChoke v2 | 1 job each (Q seed 1) | T2 (production), C5/K1 references | engineering illustration |'''

T51 = '''Table 51: Pre-registered rounds and their recorded outcomes (Source: Authors\u2019 experimental results)

| Round | Runs | Recorded outcome |
|---|---|---|
| K round (K0–K3) | 21 tasks × 5 seeds × 4 candidates = 420 | K1 frozen, development only; K2 and K3 failed the runtime gate G9 |
| K4 hybrid (A, B, C) | 525 (incl. controls) | NO_HYBRID_PROMOTION: G1, G2, G4, G5, G6, G8 failed |
| T2 Staged | 105 new runs (controls reused) | NO_STAGED_PROMOTION: G5 failed (13.2802 < 13.2923) |
| T2 OOS validation | 49 tasks × 3 seeds = 147 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT: V1, V7 failed |
| Demo readiness | 3 Demo jobs | T2_DEMO_DEPLOYMENT_FAILED: D4 failed on VerifiedChoke v2 |
| Release decision (post-hoc, not pre-registered) | regression only (3 Demo jobs, Q digest locked) | T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION |'''

T57 = '''Table 57: Demo2, Q return by policy contract (same task, H, manifest and Q seed)''' + SRC + '''

| Policy | Episodes | Q return | DP − Q | Unseen fallback |
|---|---|---|---|---|
| C5 | 50,000 | 13.8781 | 13.5162 | 7/49 = 0.143 |
| K1 | 50,000 | 24.3299 (= Dijkstra) | 3.0644 | 0/6 |
| T2 (checkpoint 50,000) | 50,000 | 13.8781 | 13.5162 | 7/49 |
| T2 (final) | 200,000 | 27.2155 | 0.1787 | 0/13 |

The T2 checkpoint at 50,000 episodes has the same Q digest as the C5 job; all four Q digests are recorded in Appendix A.'''

CH5 = [
    ('Every number in this chapter is copied from a locked evidence file, named with each table (paths relative to `outputs/review3/`). All returns',
     'Every number in this chapter is copied from the locked experimental records of the project (Appendix A). All returns'),
    ('| Code version of the Demo results | release commit `53f4390`, re-verified at HEAD `d333dd2` |',
     '| Code version of the Demo results | the T2 engineering-release version, re-verified on the final code version (Appendix A) |'),
    ('The research dataset, generated with ADSynth [11], is `datasets/ad_final_adsynth_v2.jsonl` (SHA-256 `5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7`) was built by `scripts/build_ad_final_adsynth_v2.py` from a frozen raw ADSynth graph with seed 20261107. It has:',
     'The research dataset (ADSynth V2) was generated with ADSynth [11] from a frozen raw ADSynth graph with seed 20261107; its digest is listed in Appendix A. It has:'),
    ('- 80 labeled augmentation edges, added so that Kerberos and GPO techniques occur in the tasks (`rl_goal_a_v4_completion_v1/FINAL_HANDOFF.md`).',
     '- 80 labeled augmentation edges, added so that Kerberos and GPO techniques occur in the tasks.'),
    ('The Demo datasets are SharpHound-format ZIPs of a small synthetic AD lab (domain `AD.RLADPATH.COM`). Their SHA-256 values are:\n- Demo1: `ffd4c550…b480`;\n- Demo2: `0cd16471…7232`;\n- VerifiedChoke v2: `89a29495…5198`.',
     'The Demo datasets are SharpHound-format ZIPs of a small synthetic AD lab (domain AD.RLADPATH.COM); their SHA-256 digests are listed in Appendix A.'),
    ('The corrected results (`rl_goal_a_v4_correction_v1`) differ from the first publication', 'The corrected results differ from the first publication'),
    ('Table 41: Mean expected return per profile, 615 C5 runs (`corrected_results/PROFILE_DESCRIPTIVE.csv`)', 'Table 41: Mean expected return per profile, 615 C5 runs' + SRC),
    ('![Figure 7: Mean expected return per profile in the 615-run C5 study (Q, DP, Dijkstra, Topology Greedy)](fig:fig5_1_profile_returns)',
     '![Figure 7: Mean expected return per profile in the registered 615-run C5 study (Q, DP, Dijkstra, Topology Greedy). This is the historical registered study; Topology Greedy is not part of the current four-method Demo contract' + SRC + '](fig:fig5_1_profile_returns)'),
    ('Table 42: Probabilities of reaching the goal and of detection (det.) per profile (same source)', 'Table 42: Probabilities of reaching the goal and of detection (det.) per profile' + SRC),
    ('Table 43: Task-level win/draw/loss of Q (mean of 15 runs per task; tolerance 10⁻⁹; computed from `corrected_results/TASK_TABLE.csv`)',
     'Table 43: Task-level win/draw/loss of Q; mean of 15 runs per task, tolerance 10⁻⁹' + SRC),
    ('![Figure 8: Task-level Q − Dijkstra in the 615-run C5 study, sorted, colored by profile](fig:fig5_2_task_q_minus_dijkstra)',
     '![Figure 8: Task-level Q − Dijkstra in the 615-run C5 study, sorted, colored by profile; C5, 3 manifests × 5 Q seeds per task' + SRC + '](fig:fig5_2_task_q_minus_dijkstra)'),
    ('under the 3 manifests and Q seed 101 (`rl_goal_a_v4_learning_repro_v1`). Results:', 'under the 3 manifests and Q seed 101. Results:'),
    ('- the error originates at a depth-2 state with only 316 trials (error −16.4) (`ROOT_CAUSE_REPORT.md`).', '- the error originates at a depth-2 state with only 316 trials (error −16.4).'),
    ('Four candidates were pre-registered (plan SHA `1a57b4ca…`) on 21 development tasks × 5 seeds (Table 44).', 'Four candidates were pre-registered on 21 development tasks × 5 seeds (Table 44); the plan digests of all rounds are listed in Appendix A.'),
    ('The K4 round (plan SHA `8a24155a…`) then tested', 'The pre-registered K4 round then tested'),
    ('Table 45: Development results, 21 tasks × 5 seeds, task level, non-confirmatory (`…k4_hybrid_v1/FINAL_HANDOFF.md`, `…t2_staged_v1/FINAL_HANDOFF.md`)',
     'Table 45: Development results, 21 tasks × 5 seeds, task level, non-confirmatory' + SRC),
    ('T2 was pre-registered with plan SHA `73a476d7…`.', 'T2 was pre-registered with its own locked plan.'),
    ('- **Status.** The round’s status is `NO_STAGED_PROMOTION`, and production remained C5 at that point.', '- **Status.** The recorded outcome of the round was “no staged promotion”, and production remained C5 at that point.'),
    ('![Figure 9: T2 checkpoints on the 21 development tasks (mean DP − Q, median seed std, median unseen fallback; phase boundary at 50,000). Reproduced from `rl_goal_a_v4_t2_staged_v1/figures/t2_checkpoint_curve.png`](fig:fig5_3_t2_checkpoints)',
     'The checkpoint curves of T2 on the development tasks (mean DP − Q, median seed standard deviation and median unseen fallback) are shown in Figure 9 in Appendix B.'),
    ('Table 46 gives the T2 result on each development task, as the mean over 5 seeds (`rl_goal_a_v4_t2_staged_v1/DEVELOPMENT_RESULTS.csv`).', 'Table 46 gives the T2 result on each development task, as the mean over 5 seeds.'),
    ('Table 46: T2 development results per task (mean over 5 seeds; stratum = technique families, representative routes, d*)', 'Table 46: T2 development results per task; mean over 5 seeds; stratum = technique families, representative routes, d*' + SRC),
    ('49 ADSynth tasks × 3 seeds (plan SHA `fe45b335…`).', '49 ADSynth tasks × 3 seeds, under a locked plan.'),
    ('Table 47: T2 OOS check, 49 tasks, task level (`rl_goal_a_v4_t2_oos_eval_v1/FINAL_HANDOFF.md`)', 'Table 47: T2 OOS check, 49 tasks, task level' + SRC),
    ('It is computed from `OOS_RESULTS.csv`, with seed means per task.', 'It is computed from the locked OOS results, with seed means per task.'),
    ('Table 48: T2 OOS results by stratum (49 tasks; task means over 3 seeds)', 'Table 48: T2 OOS results by stratum; 49 tasks, task means over 3 seeds' + SRC),
    ('The status is `T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT`.', 'The recorded status is “validation not passed, no deployment”.'),
    ('A Demo-readiness plan (SHA `8e80d6b7…`) was written after', 'A locked Demo-readiness plan was written after'),
    ('Table 49: Demo-readiness conditions D1–D7 (fixed before the runs)', 'Table 49: Demo-readiness conditions D1–D7, fixed before the runs (Source: Authors\u2019 experimental design)'),
    ('Table 50: Demo-readiness results (`rl_goal_a_v4_t2_demo_readiness_v1/DEMO_READINESS.json`)', 'Table 50: Demo-readiness results' + SRC),
    ('The status was `T2_DEMO_DEPLOYMENT_FAILED`, and the condition was not changed after the result.', 'The recorded status was “Demo deployment failed”, and the condition was not changed after the result.'),
    ('the project owner decided to release T2 for new Demo jobs (`RELEASE_DECISION.json`). The stated reasons were:', 'the project owner decided to release T2 for new Demo jobs, in a recorded decision. The stated reasons were:'),
    ('Table 52: Status of T2 after each step', 'Table 52: Status of T2 after each step' + SRC),
    ('Demo1 is the domain `AD.RLADPATH.COM` with entry `RLD1.ENTRY` and target Domain Admins.', 'Demo1 is the domain AD.RLADPATH.COM with entry RLD1.ENTRY and target Domain Admins.'),
    ('- profile FULL_PROFILE, H = 8, manifest seed 20261104, q_seed 1.', '- profile FULL_PROFILE, H = 8, manifest seed 20261104, Q seed 1.'),
    ('Table 53: Demo1, exact metrics of the four methods (T2 job; `exports/C5_new_Demo1.json`)', 'Table 53: Demo1, exact metrics of the four methods in the T2 job' + SRC),
    ('It also equals the C5 result: the T2 checkpoint at 50,000 episodes has the C5 Q SHA `5f8ab2de…`, and the final Q SHA is `378576bc…`.',
     'It also equals the C5 result: the T2 checkpoint at 50,000 episodes has the same Q digest as the C5 job (digests in Appendix A).'),
    ('Table 54: Demo1, decisions of the T2 policy (reach probability = probability that the policy reaches the state; `q_diagnostics.decisionPoints`)',
     'Table 54: Demo1, decisions of the T2 policy; reach probability = probability that the policy reaches the state' + SRC),
    ('Table 55: Demo1, verification of all 5 candidate edges (`exports/C5_new_Demo1.json`, `choke_verification`)', 'Table 55: Demo1, verification of all 5 candidate edges' + SRC),
    ('It is reported as a supporting bottleneck relation, never as an action choke.',
     'It is reported as a supporting bottleneck relation, never as an action choke.\n\n'
     'Figure 5.?b illustrates the two kinds of verdict on the Demo1 graph. Blocking the AdminTo choke alone in a fresh copy of the model makes Domain Admins unreachable within H = 8, whereas blocking the most-used edge leaves the replayed bypass.\n\n'
     '![Figure 5.?b: Single-edge counterfactuals on Demo1: (A) the original task, (B) the verified AdminTo choke removed alone, (C) the most-used GenericAll edge (a policy hotspot) removed alone, with the replayed bypass. Values from Table 55' + SRC + '](fig:fig5_6_counterfactual|5.6)'),
    ('Demo2 has entry `RLD2.ENTRY`, d* = 3,', 'Demo2 has entry RLD2.ENTRY, d* = 3,'),
    ('Table 56: Demo2, exact metrics of the four methods (T2 job; `exports/C5_new_Demo2.json`)', 'Table 56: Demo2, exact metrics of the four methods in the T2 job' + SRC),
    ('Table 58: Demo2, T2 checkpoint returns', 'Table 58: Demo2, T2 checkpoint returns' + SRC),
    ('![Figure 10: Q-learning checkpoint returns of the T2 jobs on the three Demos, with DP and Dijkstra as horizontal references; the phase boundary is at 50,000 episodes](fig:fig5_4_demo_checkpoints)',
     '![Figure 10: Q-learning checkpoint returns of the T2 jobs on the three Demos, with DP and Dijkstra as horizontal references; the phase boundary is at 50,000 episodes' + SRC + '](fig:fig5_4_demo_checkpoints)'),
    ('Table 59: Demo2, remediation sets (top-3 by occupancy) of the T2 job', 'Table 59: Demo2, remediation sets (top-3 by occupancy) of the T2 job' + SRC),
    ('`Demo2_MultiRoute_VerifiedChoke_v2` was built to contain several routes and one designed choke.', 'The VerifiedChoke v2 dataset was built to contain several routes and one designed choke.'),
    ('one further candidate was excluded with reason `INVALID_ENDPOINT` (its source is the synthetic `ATTACKER_GRANT` holder).',
     'one further candidate was excluded as an invalid endpoint (its source is the synthetic holder of attacker-granted rights).'),
    ('Table 60: VerifiedChoke v2, exact metrics of the four methods (T2 job; `exports/C5_new_VC.json`)', 'Table 60: VerifiedChoke v2, exact metrics of the four methods in the T2 job' + SRC),
    ('Table 61: VerifiedChoke v2, remediation sets (top-3 by occupancy; `remediationSets`)', 'Table 61: VerifiedChoke v2, remediation sets (top-3 by occupancy)' + SRC),
    ('Table 62: VerifiedChoke v2, the six edges used most by the T2 policy and their verified class (`policyHotspotsByMethod.q`, `edges`)', 'Table 62: VerifiedChoke v2, the six edges used most by the T2 policy and their verified class' + SRC),
    ('![Figure 11: Expected return of the four methods on the three Demo datasets (T2 jobs)](fig:fig5_5_demo_methods)',
     '![Figure 11: Expected return of the four methods on the three Demo datasets (T2 jobs)' + SRC + '](fig:fig5_5_demo_methods)'),
    ('Table 63: Q − best baseline per profile, task level (`corrected_results/STATISTICAL_TESTS_CORRECTED.csv`)', 'Table 63: Q − best baseline per profile, task level' + SRC),
    ('- the **pf/pd range**, narrow [0, 0.1] and wide [0, 0.3];', '- the **p_f/p_d range**, narrow [0, 0.1] and wide [0, 0.3];'),
    ('Table 64: Sign of Q − Dijkstra per profile across regimes (`…pfpd_sensitivity_v1/sign_stability.csv`, `…reward_sensitivity_v1/sign_stability.csv`; one task per profile, descriptive)',
     'Table 64: Sign of Q − Dijkstra per profile across regimes; one task per profile, descriptive' + SRC),
    ('| Profile | pf/pd base / narrow / wide | Reward base / det −25 / det −100 / step −5 | Stable? |', '| Profile | p_f/p_d base / narrow / wide | Reward base / det −25 / det −100 / step −5 | Stable? |'),
    ('| KERBEROS | 0 / 0 / + | 0 / 0 / 0 / 0 | pf/pd: no (0 → + in wide); reward: yes |', '| KERBEROS | 0 / 0 / + | 0 / 0 / 0 / 0 | p_f/p_d: no (0 → + in wide); reward: yes |'),
    ('Table 65: Q − Dijkstra / DP − Q per regime for the 15 sensitivity identities (mean over 3 manifests; `sensitivity_by_profile.csv`)', 'Table 65: Q − Dijkstra / DP − Q per regime for the 15 sensitivity identities; mean over 3 manifests' + SRC),
    ('| Profile | Base | pf/pd narrow | pf/pd wide | Detection −25 | Detection −100 | Step −5 |', '| Profile | Base | p_f/p_d narrow | p_f/p_d wide | Detection −25 | Detection −100 | Step −5 |'),
    ('the registered Q remediation sets were taken from the rows with seeds 101–105 (`rl_goal_a_v4_verified_choke_v1/ADSYNTH_41_TASK_REPORT.json`).', 'the registered Q remediation sets were taken from the rows with seeds 101–105.'),
    ('Table 66: Verified-choke results on the 41 registered tasks (`TASK_VERIFICATION.csv`)', 'Table 66: Verified-choke results on the 41 registered tasks' + SRC),
    ('Table 67 summarizes the coverage of the verification in each job (field `choke_verification.coverage` of the exports).', 'Table 67 summarizes the coverage of the verification in each job, as recorded in the exports.'),
    ('Table 67: Verification coverage in the three T2 Demo jobs', 'Table 67: Verification coverage in the three T2 Demo jobs' + SRC),
    ('| Registry actions / eligible candidates / excluded | 5 / 5 / 0 | 7 / 7 / 0 | 17 / 16 / 1 (INVALID_ENDPOINT) |', '| Registry actions / eligible candidates / excluded | 5 / 5 / 0 | 7 / 7 / 0 | 17 / 16 / 1 (invalid endpoint) |'),
    ('Table 68: Mean effect of removing each method’s top-3 edges, 615 runs (`corrected_results/REMEDIATION_SUMMARY.csv`)', 'Table 68: Mean effect of removing each method’s top-3 edges, 615 runs' + SRC),
    ('Table 69: Validation results of the release (`rl_goal_a_v4_t2_engineering_release_v1/FINAL_HANDOFF.md`, `commit_clean_room/CLEAN_ROOM_REPORT.md`, `outputs/maintenance/source_review_cleanup_v1/INTEGRITY_AFTER.json`)',
     'Table 69: Validation results of the release' + SRC),
    ('| T2 release tests (backend, `test_goal_a_v4_t2_release.py`) | written failing first; 16/16 pass |', '| T2 release tests (backend) | written failing first; 16/16 pass |'),
    ('| Clean-room (fresh clone of `53f4390`) | `verify_release` True (615); targeted backend 248/249; Vitest 558/559; smoke: Demo1 cache miss 175.5 s → Q 56.4938, Q SHA `378576bc…` = locked, checkpoint 50,000 `5f8ab2de…` = C5; second request cache hit; exports JSON/CSV/MD 200 |',
     '| Clean-room (fresh clone of the release version) | release verification passed (615 rows); targeted backend 248/249; Vitest 558/559; smoke: Demo1 cache miss 175.5 s → Q 56.4938, Q digest equal to the locked digest, checkpoint 50,000 equal to the C5 digest; second request cache hit; JSON, CSV and Markdown exports returned |'),
    ('| Clean-room failures | 2 tests read gitignored files absent from a clone (`final_candidate_3_metadata.json`, `dataset_results.json`); both pass in the workspace |',
     '| Clean-room failures | 2 tests read files excluded from version control that are absent from a clone; both pass in the workspace |'),
    ('| Integrity (2026-11-12) | 3,113 locked files unchanged; reward digest `c448313652aebc2a`; model digest `158786…f719`; dataset and Demo ZIPs equal; `verify_release` 615 |',
     '| Integrity (2026-11-12) | 3,113 locked files unchanged; reward and model digests unchanged; dataset and Demo ZIPs equal; release verification 615 rows |'),
    ('The remaining test failures are environmental: gitignored fixtures and load-sensitive timeouts.', 'The remaining test failures are environmental: fixtures excluded from version control and load-sensitive timeouts.'),
    ('Table 70: Threats to validity', 'Table 70: Threats to validity (Source: Authors\u2019 analysis)'),
    ('| Stated everywhere; real holdout listed as future work (`FRESH_HOLDOUT_REQUIRED.md`) |', '| Stated everywhere; real holdout listed as future work |'),
    ('| pf/pd sensitivity (narrow / wide); sign-only comparison |', '| p_f/p_d sensitivity (narrow / wide); sign-only comparison |'),
    ('| Stated in `coverage.largerCutSets` |', '| Stated in the verification output |'),
    ('| Reproducibility | All measurements on Windows; two tests need gitignored files |', '| Reproducibility | All measurements on Windows; two tests need files excluded from version control |'),
    ('Table 38: Experimental environment', 'Table 38: Experimental environment (Source: Authors\u2019 experimental setup)'),
    ('Table 37: Research questions, sections and admissible evidence', 'Table 37: Research questions, sections and admissible evidence'),
    ('Table 44: Candidates of the K round', 'Table 44: Candidates of the K round (Source: Authors\u2019 experimental design)'),
]


def post5(s):
    s = re.sub(r'Table 39: Task sets and their roles\n\n\|.*?\n(?:\|.*\n)+', T39 + '\n', s)
    s = re.sub(r'Table 51: Pre-registered rounds and their recorded outcomes\n\n\|.*?\n(?:\|.*\n)+', T51 + '\n', s)
    s = re.sub(r'Table 57: Demo2, Q return by policy contract.*?\n\n\|.*?\n(?:\|.*\n)+', T57 + '\n', s)
    # AD object names and edges were set in code font; they are data, shown as plain text
    s = re.sub(r'`((?:RLD|RLAD|GG_|ENTRY|DOMAIN)[^`]*)`', r'\1', s)
    s = s.replace('`NO_STAGED_PROMOTION`', 'NO_STAGED_PROMOTION').replace('`T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT`', 'T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT')
    s = s.replace('`T2_DEMO_DEPLOYMENT_FAILED`', 'T2_DEMO_DEPLOYMENT_FAILED').replace('`T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION`', 'T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION')
    s = s.replace('`DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT`', 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT')
    return s


CH6 = [
    ('| Ch. 3.3–3.5, 4.4–4.6 | `env/goal_a_v4/`, `env/grounded_transition_v2.py`, `env/reward_grounded_v2.py` |', '| Ch. 3.3–3.5, 4.4–4.6 | MDP environment, transition model and reward of the implementation |'),
    ('| Ch. 3.8, 4.8 | `exact.py`; 0 violations in all runs |', '| Ch. 3.8, 4.8 | exact evaluator; 0 violations in all runs |'),
    ('| Ch. 5.6, 5.12 | `rl_goal_a_v4_correction_v1/corrected_results/` |', '| Ch. 5.6, 5.12 | corrected task-level results of the registered study |'),
    ('| Ch. 3.6–3.7, 5.7–5.8 | `ROOT_CAUSE_REPORT.md`; `rl_goal_a_v4_t2_*` |', '| Ch. 3.6–3.7, 5.7–5.8 | root-cause analysis; pre-registered development, OOS and readiness rounds |'),
    ('| Ch. 3.10, 4.11, 5.13 | `goal_a_v4_verified_choke.py`; 67 chokes and 18 cut sets proven |', '| Ch. 3.10, 4.11, 5.13 | Choke-Point Verifier; 67 chokes and 18 cut sets proven |'),
    ('| Ch. 4 | `grounded_v4_api.py`; clean-room report |', '| Ch. 4 | analysis service and job system; clean-room replication |'),
    ('T2 (or C5) is run unchanged, exactly once, through the locked promotion gate (`HOLDOUT_PLAN.json`). |', 'T2 (or C5) is run unchanged, exactly once, through a locked promotion gate. |'),
]

run(r'C:\Users\NguyenNhan\Desktop\A1\report\output\CHAPTER_5_DRAFT.md', CH5, post5)
run(r'C:\Users\NguyenNhan\Desktop\A1\report\output\CHAPTER_6_DRAFT.md', CH6)
