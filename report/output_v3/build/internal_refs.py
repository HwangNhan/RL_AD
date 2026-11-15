"""Internal project evidence cited as IEEE references (provisional keys 101+; renumbered by first citation)."""
T = 'RL-ADPath project team'
E = 'internal evidence archive of the RL-ADPath project'
INTERNAL = {
    101: (f'{T}, "RL-ADPath source code (backend, frontend and tests)," Git repository, branch tago, commit d333dd2, Nov. 2026.', ['src/rladpath/', 'frontend/src/', 'grounded_v4_', 'goal_a_v4_verified_choke', 'q_trainer_', 'env/goal_a_', 'env/grounded_transition', 'env/reward_grounded', 'run_app.py', 'configs/']),
    102: (f'{T}, "Goal A V4 correction: corrected 615-run results and task-level statistical review," {E}, outputs/review3/rl_goal_a_v4_correction_v1, Nov. 2026.', ['rl_goal_a_v4_correction_v1', 'corrected_results/', 'PROFILE_DESCRIPTIVE', 'STATISTICAL_TESTS_CORRECTED', 'REMEDIATION_SUMMARY', 'TASK_TABLE']),
    103: (f'{T}, "Goal A V4 completion: dataset build, registered plan and 615 research runs," {E}, outputs/review3/rl_goal_a_v4_completion_v1, Nov. 2026.', ['rl_goal_a_v4_completion_v1', 'ad_final_adsynth_v2', 'build_ad_final_adsynth_v2']),
    104: (f'{T}, "Final technical closure: root-cause analysis, K-round development and 615-run reproduction," {E}, outputs/review3/rl_goal_a_v4_final_technical_closure_v1, Nov. 2026.', ['final_technical_closure', 'ROOT_CAUSE_REPORT', 'FRESH_HOLDOUT_REQUIRED', 'HOLDOUT_PLAN']),
    105: (f'{T}, "K4 hybrid learning-rate development round," {E}, outputs/review3/rl_goal_a_v4_k4_hybrid_v1, Nov. 2026.', ['k4_hybrid_v1']),
    106: (f'{T}, "T2 Staged development round (pre-registered)," {E}, outputs/review3/rl_goal_a_v4_t2_staged_v1, Nov. 2026.', ['t2_staged_v1', 'DEVELOPMENT_RESULTS']),
    107: (f'{T}, "T2 out-of-sample validation (pre-registered)," {E}, outputs/review3/rl_goal_a_v4_t2_oos_eval_v1, Nov. 2026.', ['t2_oos_eval_v1', 'OOS_RESULTS', 'OOS_EVALUATION']),
    108: (f'{T}, "T2 Demo deployment readiness check," {E}, outputs/review3/rl_goal_a_v4_t2_demo_readiness_v1, Nov. 2026.', ['t2_demo_readiness', 'DEMO_READINESS']),
    109: (f'{T}, "T2 Demo engineering release: decision record, Demo exports and clean-room report," {E}, outputs/review3/rl_goal_a_v4_t2_engineering_release_v1, Nov. 2026.', ['t2_engineering_release', 'RELEASE_DECISION', 'C5_new_', 'CLEAN_ROOM_REPORT', 'exports/']),
    110: (f'{T}, "Verified security choke points: contract, 41-task verification and Demo validation," {E}, outputs/review3/rl_goal_a_v4_verified_choke_v1, Nov. 2026.', ['verified_choke_v1', 'TASK_VERIFICATION', 'ADSYNTH_41_TASK_REPORT', 'CHOKE_DEFINITION', 'REMEDIATION_SETS']),
    111: (f'{T}, "Failure/detection probability sensitivity check," {E}, outputs/review3/rl_goal_a_v4_pfpd_sensitivity_v1, Nov. 2026.', ['pfpd_sensitivity']),
    112: (f'{T}, "Reward-weight sensitivity check," {E}, outputs/review3/rl_goal_a_v4_reward_sensitivity_v1, Nov. 2026.', ['reward_sensitivity']),
    113: (f'{T}, "Supplementary learning reproduction (15 runs)," {E}, outputs/review3/rl_goal_a_v4_learning_repro_v1, Nov. 2026.', ['learning_repro_v1']),
    114: (f'{T}, "Source-review cleanup and integrity report," {E}, outputs/maintenance/source_review_cleanup_v1, Nov. 2026.', ['source_review_cleanup', 'INTEGRITY_AFTER']),
}
