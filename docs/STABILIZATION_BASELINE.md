# Stabilization baseline ? 2026-10-09

Baseline completed before stabilization source edits. Existing interrupted UI work is included.

Python: 3.14.8 (tags/v3.14.8:8e6e75d, Sep 30 2026, 18:19:33) [MSC v.1944 64 bit (AMD64)]

Git: no .git directory and git not on PATH; git status unavailable.

AGENTS.md: none found in workspace.

KAP filename matches: [] (also inspect collection metadata before final verdict).

Dataset/config/scenario inventory:
- configs/datasets/a1_asrep.yaml
- configs/datasets/a1_b0.yaml
- configs/datasets/a1_kerberoast.yaml
- configs/datasets/a1_local_admin.yaml
- configs/datasets/mock_negative.yaml
- configs/datasets/toy.yaml
- configs/scenarios/A1.yaml
- configs/scenarios/A2.yaml
- configs/scenarios/asrep.yaml
- configs/scenarios/kerberoast.yaml
- configs/scenarios/local_admin.yaml
- configs/scenarios/toy.yaml

Integrity: 149 existing data/provenance files hashed; exact SHA-256 inventory in STABILIZATION_CHECKSUMS_BEFORE.json. Source inventory in STABILIZATION_INVENTORY.json.

Initial sandbox pytest: 36 passed, 1 failed, 43 errors; errors caused by sandbox access to existing .pytest_tmp. Unsandboxed repeat: 79 passed, 1 failed (obsolete Vanilla UI assertions).

### node --version
Exit: 0
```text
v24.21.0

```

### npm.cmd --version
Exit: 0
```text
11.19.0

```

### C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe -m pytest --collect-only -q
Exit: 0
```text
tests/test_a1_datasets.py::test_loader
tests/test_a1_semantic.py::test_semantic_diff
tests/test_attack_path_env.py::test_attack_path_env
tests/test_bfs_agent.py::test_bfs_branches_limits_and_environment_preserved[edges0-T-10-True-2]
tests/test_bfs_agent.py::test_bfs_branches_limits_and_environment_preserved[edges1-T-10-True-2]
tests/test_bfs_agent.py::test_bfs_branches_limits_and_environment_preserved[edges2-T-10-True-2]
tests/test_bfs_agent.py::test_bfs_branches_limits_and_environment_preserved[edges3-T-2-False-0]
tests/test_bfs_agent.py::test_bfs_branches_limits_and_environment_preserved[edges4-T-10-False-0]
tests/test_bfs_agent.py::test_bfs_branches_limits_and_environment_preserved[edges5-S-10-True-0]
tests/test_bfs_agent.py::test_bfs_branches_limits_and_environment_preserved[edges6-T-2-True-2]
tests/test_bfs_agent.py::test_pure_transition_and_invalid_action_timeout
tests/test_bfs_agent.py::test_known_but_unavailable_action_is_invalid
tests/test_bfs_agent.py::test_goal_is_termination_and_dead_end_recorded
tests/test_bfs_agent.py::test_membership_is_transitive_propagation_only
tests/test_bfs_agent.py::test_production_q_update_terminal_and_bootstrap
tests/test_bfs_agent.py::test_initial_goal_and_dead_end_are_in_training_history
tests/test_bfs_agent.py::test_evaluation_limit_and_loop_detection
tests/test_cli_integration.py::test_validate_cli
tests/test_cli_integration.py::test_validate_invalid_schema_cli
tests/test_cli_integration.py::test_all_cli_artifacts_and_integrity[a1_asrep-asrep-1-counts0-ASREP_ROAST]
tests/test_cli_integration.py::test_all_cli_artifacts_and_integrity[a1_kerberoast-kerberoast-1-counts1-KERBEROAST]
tests/test_cli_integration.py::test_all_cli_artifacts_and_integrity[a1_local_admin-local_admin-1-counts2-ADMIN_ACCESS]
tests/test_cli_integration.py::test_all_cli_artifacts_and_integrity[toy-toy-2-counts3-DIRECTORY_REPLICATION_ACCESS]
tests/test_cli_integration.py::test_dataset_scenario_mismatch_blocks_training
tests/test_cli_integration.py::test_unreachable_scenario_expectation[True-1]
tests/test_cli_integration.py::test_unreachable_scenario_expectation[False-0]
tests/test_cli_integration.py::test_unsupported_reward_and_conflicting_inputs[extra0]
tests/test_cli_integration.py::test_unsupported_reward_and_conflicting_inputs[extra1]
tests/test_cli_integration.py::test_unsupported_reward_and_conflicting_inputs[extra2]
tests/test_cli_integration.py::test_unsupported_command[choke-points]
tests/test_cli_integration.py::test_unsupported_command[remediate]
tests/test_cli_integration.py::test_unsupported_command[bogus]
tests/test_cli_integration.py::test_intermediate_commands_do_not_train[build]
tests/test_cli_integration.py::test_intermediate_commands_do_not_train[check-scenarios]
tests/test_cli_integration.py::test_intermediate_commands_do_not_train[baseline]
tests/test_cli_integration.py::test_train_then_collect_saved_model
tests/test_cli_integration.py::test_collect_requires_model
tests/test_cli_integration.py::test_repeated_runs_and_seeds_never_overwrite
tests/test_cli_integration.py::test_output_cannot_write_to_dataset
tests/test_cli_integration.py::test_explicit_negative_mock_fixture
tests/test_cli_integration.py::test_positive_unreachable_all_stops_before_training
tests/test_cli_integration.py::test_missing_manifest_cli_cannot_create_it
tests/test_data_validation.py::test_missing_manifest_is_read_only
tests/test_data_validation.py::test_loading_is_read_only
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document0]
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document1]
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document2]
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document3]
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document4]
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document5]
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document6]
tests/test_data_validation.py::test_schema_error_names_snapshot_and_file[document7]
tests/test_data_validation.py::test_validator_contract[None]
tests/test_data_validation.py::test_validator_contract[objects1]
tests/test_data_validation.py::test_validator_contract[objects2]
tests/test_data_validation.py::test_validator_contract[objects3]
tests/test_data_validation.py::test_validator_contract[objects4]
tests/test_data_validation.py::test_validator_contract[objects5]
tests/test_data_validation.py::test_builtin_duplicates_only
tests/test_data_validation.py::test_manifest_completeness[missing-Missing files]
tests/test_data_validation.py::test_manifest_completeness[extra-Unlisted JSON]
tests/test_data_validation.py::test_manifest_completeness[hash-Hash mismatch]
tests/test_data_validation.py::test_yaml_manifest_and_ignore_manifest_json
tests/test_data_validation.py::test_duplicate_file_and_missing_type
tests/test_data_validation.py::test_optional_sites_are_validated
tests/test_data_validation.py::test_manifest_path_traversal
tests/test_graph_semantic_diff.py::test_graph_counts_and_stable_action_identity[B0_BASELINE-316-908-666]
tests/test_graph_semantic_diff.py::test_graph_counts_and_stable_action_identity[V1_ASREP-316-908-667]
tests/test_graph_semantic_diff.py::test_graph_counts_and_stable_action_identity[V2_KERBEROAST-316-909-667]
tests/test_graph_semantic_diff.py::test_graph_counts_and_stable_action_identity[V3_LOCAL_ADMIN-320-932-674]
tests/test_graph_semantic_diff.py::test_isolated_semantic_diff[V1_ASREP-ASREP_ROAST-0]
tests/test_graph_semantic_diff.py::test_isolated_semantic_diff[V2_KERBEROAST-KERBEROAST-1]
tests/test_graph_semantic_diff.py::test_v3_semantic_diff_retains_uncontrolled_changes
tests/test_graph_semantic_diff.py::test_ambiguous_name_requires_identifier
tests/test_graph_semantic_diff.py::test_scenario_expected_action_and_status_are_enforced
tests/test_graph_semantic_diff.py::test_roasting_requires_enabled_and_security_properties
tests/test_hygiene_ui_quality.py::test_ui_clearly_labels_mock_data_and_roadmap
tests/test_hygiene_ui_quality.py::test_package_retains_data_and_legacy_excludes_cache
tests/test_hygiene_ui_quality.py::test_quality_report_and_read_only_organizer
tests/test_rl_metrics.py::test_rl_metrics

80 tests collected in 0.13s

```

### npm.cmd run typecheck
Exit: 0
```text

> rl-adpath-frontend@0.1.0 typecheck
> tsc --noEmit


```

### npm.cmd run build
Exit: 2
```text

> rl-adpath-frontend@0.1.0 build
> tsc -b && vite build

src/pages/AttackGraphPage.tsx(8,19): error TS7016: Could not find a declaration file for module 'cytoscape-fcose'. 'C:/Users/NguyenNhan/Desktop/A1/frontend/node_modules/cytoscape-fcose/cytoscape-fcose.js' implicitly has an 'any' type.
  Try `npm i --save-dev @types/cytoscape-fcose` if it exists or add a new declaration (.d.ts) file containing `declare module 'cytoscape-fcose';`

```

### npm.cmd run lint
Exit: 1
```text

> rl-adpath-frontend@0.1.0 lint
> eslint .

'eslint' is not recognized as an internal or external command,
operable program or batch file.

```