# Source audit — Phase 0

Repository tree and static cycle analysis: [SOURCE_TREE_AND_CYCLES.md](SOURCE_TREE_AND_CYCLES.md). Migration scope: [REFACTOR_PLAN.md](REFACTOR_PLAN.md).

Scope: current repository, 2026-10-16. Static import evidence is not measured line coverage. No file is declared dead merely because no import is found.

## Current modules, responsibilities and import graph

### src/rladpath/actions/action_model.py

Responsibility evidenced by the definitions below.

Definitions: get_stable_action_id, build_action_candidates.

Imports: (none).

### src/rladpath/actions/evidence.py

Observed prerequisites and explicitly conditional modeled effects.

Definitions: action_evidence.

Imports: (none).

### src/rladpath/agents/qlearning.py

Seeded tabular Q-learning and separate, read-only greedy evaluation.

Definitions: QLearningAgent.

Imports: (none).

### src/rladpath/analysis.py

Analysis stages sharing the production model, learner and transition semantics.

Definitions: evaluate, collection_equivalence, analyze.

Imports: collections, copy, rladpath.actions.evidence, rladpath.agents.qlearning, rladpath.env.attack_path_env, rladpath.planning, rladpath.security, time.

### src/rladpath/api/main.py

ASGI entry point; shared implementation in service.py.

Definitions: (none).

Imports: rladpath.api.service.

### src/rladpath/api/service.py

Local/private research API using registered inputs and persisted worker jobs.

Definitions: get_dataset_config, model, scenarios, health_check, risk_profiles, get_risk_readiness, list_datasets, get_dataset_summary, get_dataset_graph, get_scenarios, get_dataset_sources, get_dataset_targets, TrainingRequest, selected, save_job, utc, execute_job, start_training, job_directory, get_job, get_job_result, download_artifact, PathRequest, path_analysis.

Imports: concurrent.futures, datetime, fastapi, fastapi.middleware.cors, fastapi.responses, pathlib, pydantic, rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.analysis, rladpath.data.dataset_loader, rladpath.data.manifest, rladpath.data.quality, rladpath.env.attack_path_env, rladpath.graph.capability_graph, rladpath.planning, rladpath.readiness, rladpath.scenarios, threading, typing.

### src/rladpath/baselines/bfs.py

Reference shortest action-count search, respecting env.max_steps.

Definitions: check_reachability_bfs.

Imports: collections.

### src/rladpath/data/dataset_loader.py

Read-only SharpHound import. Sites are validated but not modeled in A1.

Definitions: LoadedDataset, load_dataset.

Imports: pathlib, rladpath.data.manifest, rladpath.data.validator.

### src/rladpath/data/manifest.py

Explicit manifest creation and read-only integrity verification.

Definitions: compute_sha256, generate_manifest, resolve_manifest, read_manifest, verify_manifest.

Imports: pathlib.

### src/rladpath/data/quality.py

A1 collection limitations shared by organizer, pipeline and reports.

Definitions: dataset_quality.

Imports: (none).

### src/rladpath/data/semantic_diff.py

Observed graph/action/property differences; limited collections remain visible.

Definitions: properties, edges, compare_snapshots.

Imports: collections, rladpath.analysis, rladpath.data.quality, rladpath.data.validator.

### src/rladpath/data/validator.py

Schema checks: success returns True; invalid data raises ValueError.

Definitions: is_builtin_placeholder, validate_dataset_schema.

Imports: (none).

### src/rladpath/env/attack_path_env.py

Custom RL Environment for modeled capabilities; no exploit execution.

Definitions: AttackPathEnv.

Imports: collections.

### src/rladpath/graph/capability_graph.py

Responsibility evidenced by the definitions below.

Definitions: build_multigraph.

Imports: collections, rladpath.data.validator.

### src/rladpath/neo4j_bridge.py

Lossless offline Neo4j CSV bridge and read-only HTTP verification, no driver.

Definitions: canonical_graph, digest, export_bundle, read_bundle, read_http.

Imports: pathlib, urllib.parse, urllib.request.

### src/rladpath/pipeline.py

A1 command orchestration and truthful, isolated output artifacts.

Definitions: read_yaml, artifact_id, config_for, save_json, commit_for, describe_action, run.

Imports: collections, datetime, pathlib, rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.analysis, rladpath.baselines.bfs, rladpath.data.dataset_loader, rladpath.data.manifest, rladpath.data.quality, rladpath.data.semantic_diff, rladpath.data.validator, rladpath.env.attack_path_env, rladpath.graph.capability_graph, rladpath.neo4j_bridge, rladpath.planning, rladpath.reporting, rladpath.risk, rladpath.risk_analysis, rladpath.scenarios, time.

### src/rladpath/planning.py

Resource-bounded planners over the production controlled-state transition.

Definitions: checked_costs, plan, replay, survey.

Imports: collections, time.

### src/rladpath/readiness.py

Read-only gates for replacing provisional lab extracts with reviewed inputs.

Definitions: load_snapshot, risk_readiness, preflight, pending_profile.

Imports: pathlib, rladpath.actions.action_model, rladpath.data.dataset_loader, rladpath.data.manifest, rladpath.env.attack_path_env, rladpath.graph.capability_graph, rladpath.planning, rladpath.risk, rladpath.scenarios.

### src/rladpath/reporting.py

Portable experiment tables and an offline HTML summary, no extra dependencies.

Definitions: write_csv, write_research_tables.

Imports: html, pathlib.

### src/rladpath/risk.py

Versioned modeled risk scoring; delegates all legal actions/effects to R1's env.

Probabilities are valuation inputs, not observed outcomes or stochastic exploits.
Products assume stationary independent action outcomes; correlated risk is unsupported.

Definitions: number, RiskProfile, RiskState, RiskEnv, score_path, model_context, restore_q_table.

Imports: copy, dataclasses, rladpath.env.attack_path_env, rladpath.planning.

### src/rladpath/risk_analysis.py

Bounded, reproducible experiments for the nonlinear modeled-risk objective.

Definitions: exact_reference, posture_change, evaluate_risk, summary, risk_benchmark.

Imports: collections, copy, rladpath.agents.qlearning, rladpath.env.attack_path_env, rladpath.planning, rladpath.risk, rladpath.security, time.

### src/rladpath/scenarios.py

Strict scenario identity and node resolution.

Definitions: expected_actions, action_matches, validate_returned_path, resolve_node, validate_scenario.

Imports: (none).

### src/rladpath/security.py

Explainable sampled path coverage and simulated graph-clone remediation.

Definitions: rank_choke_points, remediate.

Imports: collections, copy, rladpath.actions.action_model, rladpath.actions.evidence, rladpath.planning.

### scripts/create_manifest.py

Explicit hash-only manifest creation for synthetic/organized datasets.

Definitions: main.

Imports: pathlib, rladpath.data.manifest.

### scripts/export_ui_results.py

Export verified, completed pipeline artifacts for the read-only A1 UI.

Definitions: read_json, configured_exports, export_results, main.

Imports: datetime, pathlib, rladpath.actions.action_model, rladpath.data.dataset_loader, rladpath.data.manifest, rladpath.graph.capability_graph, rladpath.pipeline.

### scripts/generate_quality_report.py

generate_quality_report.py

Reads the A1 dataset registry and manifests, and outputs a summary dataset quality report.

Definitions: main.

Imports: collections, datetime, pathlib, rladpath.data.quality.

### scripts/import_kap_dataset.py

Import KAP by verified byte copies; source collections are always read-only.

Definitions: sha, canonical_inventory, compare_inventory, source_records, inventory, members, source_candidates, check_duplicates, decoded, plan, import_dataset, main.

Imports: pathlib, rladpath.actions.action_model, rladpath.baselines.bfs, rladpath.data.dataset_loader, rladpath.data.validator, rladpath.env.attack_path_env, rladpath.graph.capability_graph, rladpath.scenarios.

### scripts/neo4j_bridge.py

Export graph CSV/Cypher or verify a manually imported Neo4j snapshot read-only.

Definitions: main.

Imports: datetime, pathlib, rladpath.neo4j_bridge, rladpath.readiness.

### scripts/organize_a1_dataset.py

organize_a1_dataset.py

Organizes raw SharpHound lab snapshots from datasets/A1/lab/ (or datasets/A1/source/lab_original/)
into the standardized RL-ADPath dataset structure.

Usage:
    python scripts/organize_a1_dataset.py                # execute
    python scripts/organize_a1_dataset.py --dry-run      # preview only
    python scripts/organize_a1_dataset.py --verify-only  # verify existing structure

Definitions: sha256_file, find_source_dir, discover_snapshots, find_bloodhound_dir, classify_files, count_json_objects, read_collection_json, parse_compstatus, build_manifest, build_registry, represent_ordereddict, main.

Imports: collections, pathlib, rladpath.data.manifest, rladpath.data.quality.

### scripts/package_a1.py

Build a reviewable source/data ZIP while excluding generated caches and outputs.

Definitions: excluded_file, public_export, public_source, source_files, package, main.

Imports: copy, datetime, pathlib.

### scripts/preflight_dataset.py

Read-only dataset/scenario/risk gate; optional null-valued template in outputs.

Definitions: main.

Imports: datetime, pathlib, rladpath.readiness.

### scripts/run_multiseed.py

Run existing CLI independently for each seed and summarize real artifacts.

Definitions: summarize, main.

Imports: datetime, pathlib.

### scripts/run_research_matrix.py

Run a configured list of pairs through the shared production analysis pipeline.

Definitions: main.

Imports: datetime, pathlib.

### scripts/update_ui_data.py

Deprecated command alias; export only the official React data contract.

Definitions: (none).

Imports: export_ui_results.

### scripts/verify_policy_choice.py

Synthetic functional experiment; never presented as an AD lab collection.

Definitions: fixture, main.

Imports: datetime, pathlib, rladpath.actions.action_model, rladpath.analysis, rladpath.env.attack_path_env.

### scripts/verify_stealth_tradeoff.py

Synthetic sensitivity and negative controls using production risk/transition code.

Definitions: main.

Imports: copy, datetime, pathlib, rladpath.actions.action_model, rladpath.env.attack_path_env, rladpath.readiness, rladpath.reporting, rladpath.risk_analysis.

### tests/test_a1_datasets.py

Test that the dataset loader can successfully load all four A1 snapshots.
Validates file counts, object counts, and no cross-contamination with A2/A3.

Definitions: test_loader.

Imports: rladpath.data.dataset_loader.

### tests/test_a1_semantic.py

test_a1_semantic.py

Performs semantic diffing between A1 B0_BASELINE and the vulnerability snapshots (V1, V2, V3).
Verifies that expected security findings (actions) emerge precisely due to the snapshot changes,
and that unverified actions (like PASS_THE_HASH) remain absent.

Definitions: load_graph_and_actions, test_semantic_diff.

Imports: rladpath.actions.action_model, rladpath.data.dataset_loader, rladpath.graph.capability_graph.

### tests/test_api_research.py

Responsibility evidenced by the definitions below.

Definitions: test_api_counts_and_candidates_are_from_actual_kap, test_api_refuses_mismatched_scenario_or_endpoints, test_actual_job_honors_dataset_scenario_seed_and_hyperparameters, test_job_failure_is_persisted_and_capacity_released, test_limited_path_analysis_reports_inconclusive, test_risk_jobs_require_matching_scoped_parameters_and_gamma_one, test_actual_risk_job_saves_parameter_fingerprint_and_report.

Imports: fastapi, pathlib, rladpath.api, threading.

### tests/test_artifact_contract.py

Responsibility evidenced by the definitions below.

Definitions: test_missing_model_marks_created_run_failed, test_saved_model_compatibility, test_corrupted_q_entry_and_versioned_artifacts, test_null_relationship_collections_rejected_before_graph.

Imports: rladpath.data.validator, test_cli_integration.

### tests/test_attack_path_env.py

Responsibility evidenced by the definitions below.

Definitions: test_attack_path_env.

Imports: rladpath.actions.action_model, rladpath.data.dataset_loader, rladpath.env.attack_path_env, rladpath.graph.capability_graph.

### tests/test_baseline_golden.py

Golden baseline tests establishing reproducibility before refactor.

Definitions: canonical_hash, load_baseline_spec, test_golden_baseline_checksums.

Imports: pathlib.

### tests/test_bfs_agent.py

Responsibility evidenced by the definitions below.

Definitions: toy_env, test_bfs_branches_limits_and_environment_preserved, test_pure_transition_and_invalid_action_timeout, test_known_but_unavailable_action_is_invalid, test_goal_is_termination_and_dead_end_recorded, test_membership_is_transitive_propagation_only, test_production_q_update_terminal_and_bootstrap, test_initial_goal_and_dead_end_are_in_training_history, test_evaluation_limit_and_loop_detection.

Imports: copy, rladpath.agents.qlearning, rladpath.baselines.bfs, rladpath.env.attack_path_env.

### tests/test_cli_integration.py

Real subprocess acceptance tests; all artifacts go to pytest temporary paths.

Definitions: cli, artifacts, read, checksums, test_validate_cli, test_validate_invalid_schema_cli, test_all_cli_artifacts_and_integrity, test_dataset_scenario_mismatch_blocks_training, test_unreachable_scenario_expectation, test_unsupported_reward_and_conflicting_inputs, test_unsupported_command, test_intermediate_commands_do_not_train, test_train_then_collect_saved_model, test_collect_requires_model, test_repeated_runs_and_seeds_never_overwrite, test_output_cannot_write_to_dataset, test_explicit_negative_mock_fixture, test_positive_unreachable_all_stops_before_training, test_missing_manifest_cli_cannot_create_it.

Imports: pathlib, rladpath.data.manifest.

### tests/test_data_validation.py

Responsibility evidenced by the definitions below.

Definitions: dataset, inventory, test_missing_manifest_is_read_only, test_loading_is_read_only, test_schema_error_names_snapshot_and_file, test_validator_contract, test_builtin_duplicates_only, test_manifest_completeness, test_yaml_manifest_and_ignore_manifest_json, test_duplicate_file_and_missing_type, test_optional_sites_are_validated, test_manifest_path_traversal.

Imports: pathlib, rladpath.data.dataset_loader, rladpath.data.manifest, rladpath.data.validator.

### tests/test_enterprise_integration.py

Regression tests for Enterprise dataset integration, HasSession graph edges, and SESSION_CREDENTIAL_ACCESS actions.

Definitions: test_session_edge_creation_and_deduplication, test_session_credential_access_action_model, test_enterprise_scenario_end_to_end_bfs.

Imports: pathlib, rladpath.actions.action_model, rladpath.baselines.bfs, rladpath.data.dataset_loader, rladpath.env.attack_path_env, rladpath.graph.capability_graph, rladpath.scenarios.

### tests/test_experiment_readiness.py

Responsibility evidenced by the definitions below.

Definitions: test_provisional_kap_is_integration_only_without_fabricated_risk, test_synthetic_complete_profile_is_ready_and_pending_template_is_not, test_neo4j_csv_roundtrip_preserves_parallel_edges_and_all_properties, test_neo4j_http_uses_parameters_and_rejects_partial_graph.

Imports: pathlib, rladpath, rladpath.neo4j_bridge, rladpath.readiness.

### tests/test_goal_semantics.py

Responsibility evidenced by the definitions below.

Definitions: membership_graph, test_membership_goal_at_reset_is_shared_by_bfs_training_evaluation, test_object_control_does_not_accept_membership, test_transition_reaches_inherited_privilege_only_in_privilege_mode, test_unknown_goal_mode_rejected.

Imports: rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.baselines.bfs, rladpath.env.attack_path_env.

### tests/test_graph_semantic_diff.py

Responsibility evidenced by the definitions below.

Definitions: snapshot, test_graph_counts_and_stable_action_identity, test_isolated_semantic_diff, test_v3_semantic_diff_retains_uncontrolled_changes, test_ambiguous_name_requires_identifier, test_scenario_expected_action_and_status_are_enforced, test_roasting_requires_enabled_and_security_properties.

Imports: pathlib, rladpath.actions.action_model, rladpath.data.dataset_loader, rladpath.data.manifest, rladpath.data.semantic_diff, rladpath.graph.capability_graph, rladpath.scenarios.

### tests/test_hygiene_ui_quality.py

Check requested UI labels, quality provenance and cache-free packaging.

Definitions: test_react_is_the_only_runtime_ui, test_package_retains_data_and_legacy_excludes_cache, test_quality_report_and_read_only_organizer.

Imports: pathlib, rladpath.data.manifest, rladpath.data.quality, scripts.package_a1.

### tests/test_inventory_contract.py

Responsibility evidenced by the definitions below.

Definitions: records, test_order_and_windows_separators_are_not_source_changes, test_real_inventory_changes_are_classified, test_colliding_paths_after_normalization_are_rejected, test_size_changes_are_not_ignored.

Imports: scripts.import_kap_dataset.

### tests/test_kap_dataset.py

KAP source immutability, binary import and modeled integration regressions.

Definitions: model, test_source_before_after_inventories_are_identical, test_binary_import_is_idempotent_and_verify_only_writes_nothing, test_import_refuses_to_overwrite_conflicting_or_extra_data, test_nine_types_recognized_and_all_copies_match_original_bytes, test_duplicate_source_copies_are_retained_and_conflicts_stop, test_zip_traversal_is_rejected_without_extraction, test_manifest_has_actual_provenance_and_experimental_limits, test_graph_and_action_counts_are_recomputed_from_loader, test_required_findings_derive_from_actual_properties_and_relations, test_bfs_and_training_use_exact_two_action_win02_scenario, test_semantic_diff_retains_all_deltas_but_excludes_unmatched_machine_edges, test_old_sources_and_other_stages_preserved_and_no_dataset_training_outputs, test_cli_verify_only_changes_no_normalized_or_audit_files, test_multiseed_summary_distinguishes_failed_and_successful_rollouts.

Imports: collections, pathlib, rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.baselines.bfs, rladpath.data.dataset_loader, rladpath.data.manifest, rladpath.data.semantic_diff, rladpath.env.attack_path_env, rladpath.graph.capability_graph, rladpath.scenarios, scripts.import_kap_dataset, scripts.run_multiseed.

### tests/test_package_modes.py

Responsibility evidenced by the definitions below.

Definitions: test_internal_package_excludes_all_build_and_cache_artifacts, test_public_demo_contains_no_lab_payload_or_original_sid.

Imports: pathlib, scripts.package_a1.

### tests/test_research_core.py

Responsibility evidenced by the definitions below.

Definitions: test_genericwrite_user_or_computer_is_not_unconditional_object_control, test_scenario_names_do_not_generate_roasting_actions, aid, test_bounded_planner_uses_shared_control_state, test_dijkstra_can_prefer_longer_lower_cost_path_and_reject_negative_cost, test_resource_limit_never_means_unreachable, test_hand_returns_and_detour_do_not_require_learning, test_choke_coverage_deduplicates_and_remediation_retains_alternative, test_real_seeds_keep_expected_failures_and_evaluation_does_not_train, test_missing_collection_evidence_is_inconclusive, test_replication_goal_does_not_imply_group_membership.

Imports: rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.analysis, rladpath.env.attack_path_env, rladpath.planning, rladpath.security, scripts.verify_policy_choice.

### tests/test_risk_experiments.py

Responsibility evidenced by the definitions below.

Definitions: example, test_hand_calculated_risk_and_nonlinear_utility, test_placeholders_and_synthetic_scope_cannot_be_used_as_lab_measurements, test_invalid_probabilities_fail_closed, test_risk_state_distinguishes_same_control_with_different_techniques, test_reward_telescopes_and_reference_has_matching_objective, test_posture_percent_requires_complete_search_and_nonzero_baseline, test_benchmark_retains_all_seeds_and_records_preregistered_diagnostics, test_model_state_roundtrip_rejects_changed_parameters_or_dataset, test_exact_reference_includes_failure_when_declared_weights_favor_it, test_boundary_probability_blocks_only_finite_log_baseline_not_risk_model.

Imports: copy, rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.env.attack_path_env, rladpath.risk, rladpath.risk_analysis.

### tests/test_rl_metrics.py

Exercise production training/evaluation rather than duplicating the Q-update.

Definitions: test_rl_metrics.

Imports: copy, pathlib, rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.baselines.bfs, rladpath.data.dataset_loader, rladpath.env.attack_path_env, rladpath.graph.capability_graph.

### tests/test_scenario_contract.py

Responsibility evidenced by the definitions below.

Definitions: fixture, test_exact_action_catalog_rejects_wrong_instance, test_exact_instance_required_on_returned_path, test_wrong_path_endpoint_rejected, test_legacy_scenario_emits_deprecation, test_goal_mode_validation.

Imports: rladpath.env.attack_path_env, rladpath.scenarios.

### tests/test_scenario_goal_mode.py

Responsibility evidenced by the definitions below.

Definitions: test_scenario_goal_mode_cannot_differ_from_environment.

Imports: rladpath.env.attack_path_env, rladpath.scenarios, test_scenario_contract.

### tests/test_t1_time_state_contract.py

R1 finite-horizon contract; no reward, catalog or Q-key migration.

Definitions: environment, action, snapshot, test_production_q_update_distinguishes_continuation_from_all_episode_endings, test_all_episode_endings_reject_further_steps_without_side_effects, test_reset_completed_states_have_compatible_returns_and_no_q_updates, test_boundary_precedence_preserves_r1_without_an_extra_timeout_penalty, test_invalid_actions_consume_budget_without_changing_the_control_state, test_production_trainer_preserves_the_valid_action_state_time_invariant, test_valid_histories_with_same_control_set_have_same_time_and_future_actions, test_training_greedy_and_bfs_agree_on_the_same_finite_horizon, test_reported_return_is_undiscounted_and_evaluation_override_is_a_shorter_observation.

Imports: copy, rladpath.actions.action_model, rladpath.agents.qlearning, rladpath.baselines.bfs, rladpath.env.attack_path_env.

### tests/test_ui_export.py

Responsibility evidenced by the definitions below.

Definitions: test_new_reviewed_dataset_can_opt_into_export_without_code_changes, export_workspace, test_b0_is_exported_as_valid_graph_only_and_edge_ids_are_stable, test_export_does_not_modify_data, test_kap_export_selects_only_the_completed_combined_win02_scenario.

Imports: pathlib, rladpath.data.manifest, scripts.export_ui_results.

## Findings and boundaries

- pipeline.py combines config loading, orchestration, serialization and execution. Extract configuration first, retain aliases.
- data/semantic_diff.py imports analysis.collection_equivalence inside a function: upward layer dependency, not proof of a circular import crash.
- API service builds models and launches CLI subprocesses; a single application service is a later migration, not achieved in Phase 1.
- BFS exists in baselines/bfs.py and planning.plan. Different budget/result contracts require parity tests before consolidation; neither is dead.
- risk.py mixes profile validation, augmented environment and scoring. Split in later phases with behavior tests.
- KAP inventory helper normalizes ordering/separators, but test_source_before_after_inventories_are_identical still compares raw lists.
- configs/datasets/a1_enterprise.yaml is public/primary/ui_export=true and its scenario uses the collector entry. Historical baseline only; not an approved future default.
- Internal packaging is denylist-based; public_source is allowlisted. Internal allowlist work remains Phase 6.
- No source file is proven safe to delete in Phase 1. Keep every script until command/config/document consumers are mapped for its migration.
- No new circular dependency is introduced by the planned data extraction. Dynamic imports are included in the inventory; dynamic runtime coverage is not measured.

## Entrypoints and frontend consumers

CLI: run_pipeline.py; run_app.py; scripts/* main functions listed above. ASGI: rladpath.api.main:app re-exports service.app.
Frontend RunAnalysisForm consumes datasets/{id}/scenarios and risk-readiness. ResearchProvider uses POST training and GET jobs/{id}, jobs/{id}/result. ArtifactDataProvider consumes exported JSON from scripts/export_ui_results.py.
API additionally provides health, datasets, graph, sources, targets, path-analysis and allowlisted artifact downloads. These contracts are retained.

## Verified test coverage scope

Inventory lists direct imports per test module: loader/manifest/schema in test_data_validation; R1 golden artifacts in test_baseline_golden; KAP immutability/import in test_kap_dataset; inventory ordering in test_inventory_contract; E1/session integration in test_enterprise_integration; API jobs in test_api_research; risk in test_risk_experiments; environment in test_t1_time_state_contract and test_attack_path_env. This is a static test-to-module map, not a line/branch coverage percentage.

Full machine-readable before inventory and checks: outputs/refactor_phase01/before/. Data, config and raw SHA-256 inventories are retained there. Existing outputs are not cleanup targets.

