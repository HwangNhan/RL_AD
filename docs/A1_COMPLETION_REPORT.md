# A1 completion and verification report

Scope: A1 Preliminary Functional Validation. All observations below come from local code, pytest and real CLI runs.

Modified source/config/document files: **37**. Created source/config/document files: **16**. No existing user files were deleted.

## Modified files

- README.md
- configs/scenarios/A1.yaml
- configs/scenarios/A2.yaml
- configs/scenarios/asrep.yaml
- configs/scenarios/kerberoast.yaml
- configs/scenarios/local_admin.yaml
- configs/scenarios/toy.yaml
- datasets/A1/README.md
- datasets/A1/V1_ASREP/manifest.yaml
- datasets/A1/V2_KERBEROAST/manifest.yaml
- datasets/A1/V3_LOCAL_ADMIN/manifest.yaml
- datasets/A1/registry.yaml
- docs/JSON_TO_ATTACK_GRAPH.md
- docs/json_to_rl_pipeline.txt
- docs/schema_report.md
- gen_mocks.py
- requirements.txt
- run_pipeline.py
- scripts/generate_quality_report.py
- scripts/organize_a1_dataset.py
- smoke_train.py
- src/rladpath/agents/qlearning.py
- src/rladpath/baselines/bfs.py
- src/rladpath/data/dataset_loader.py
- src/rladpath/data/manifest.py
- src/rladpath/data/validator.py
- src/rladpath/env/attack_path_env.py
- src/rladpath/graph/capability_graph.py
- tests/test_rl_metrics.py
- ui/js/components/Layout.js
- ui/js/mock/data.js
- ui/js/pages/ADGraph.js
- ui/js/pages/AttackPath.js
- ui/js/pages/ChokePoints.js
- ui/js/pages/Dashboard.js
- ui/js/pages/QLearning.js
- ui/js/pages/Settings.js

Also updated the requested outputs/A1/dataset_quality.json and dataset_quality.csv with structured V3 quality fields. Earlier user output files were retained.

## Created files

- .gitignore
- configs/datasets/mock_negative.yaml
- configs/datasets/toy.yaml
- docs/A1_COMPLETION_REPORT.md
- pytest.ini
- scripts/create_manifest.py
- scripts/package_a1.py
- src/rladpath/data/quality.py
- src/rladpath/data/semantic_diff.py
- src/rladpath/pipeline.py
- src/rladpath/scenarios.py
- tests/test_bfs_agent.py
- tests/test_cli_integration.py
- tests/test_data_validation.py
- tests/test_graph_semantic_diff.py
- tests/test_hygiene_ui_quality.py
- outputs/.gitkeep
- outputs/A1/acceptance_results.json
- outputs/A1/integrity_verification.json
- outputs/A1/verification_summary.json
- outputs/A1/<snapshot>/semantic_diff.json (actual latest snapshot comparison)
- Unique per-run artifact files listed below
- outputs/releases/RL-ADPath-A1_verified_20261008_33ded55c_final.zip

## Bugs fixed and short per-file diffs

| File | Change |
|---|---|
| .gitignore | New cache/venv/scratch/output exclusion rules and outputs/.gitkeep exception. |
| README.md | Synchronized scope, CLI, verified counts, custom control-set environment, real artifacts and limitations; removed unsupported completed-feature and optimality claims. |
| configs/datasets/mock_negative.yaml | New synthetic negative fixture config; no A2/A3 dataset created. |
| configs/datasets/toy.yaml | New explicitly labeled ToyGraph dataset identity, manifest and output configuration. |
| configs/scenarios/A1.yaml | Scenario fields now include explicit dataset identity, status, expected action and expected_reachable; V3 includes structured bias, A2.yaml is labeled a synthetic negative fixture. |
| configs/scenarios/A2.yaml | Scenario fields now include explicit dataset identity, status, expected action and expected_reachable; V3 includes structured bias, A2.yaml is labeled a synthetic negative fixture. |
| configs/scenarios/asrep.yaml | Scenario fields now include explicit dataset identity, status, expected action and expected_reachable; V3 includes structured bias, A2.yaml is labeled a synthetic negative fixture. |
| configs/scenarios/kerberoast.yaml | Scenario fields now include explicit dataset identity, status, expected action and expected_reachable; V3 includes structured bias, A2.yaml is labeled a synthetic negative fixture. |
| configs/scenarios/local_admin.yaml | Scenario fields now include explicit dataset identity, status, expected action and expected_reachable; V3 includes structured bias, A2.yaml is labeled a synthetic negative fixture. |
| configs/scenarios/toy.yaml | Scenario fields now include explicit dataset identity, status, expected action and expected_reachable; V3 includes structured bias, A2.yaml is labeled a synthetic negative fixture. |
| datasets/A1/README.md | Synchronized scope, CLI, verified counts, custom control-set environment, real artifacts and limitations; removed unsupported completed-feature and optimality claims. |
| datasets/A1/V1_ASREP/manifest.yaml | Added explicit expected semantic rules for actual changed properties/actions/relations; V3 adds structured bias fields. Existing JSON checksums unchanged. |
| datasets/A1/V2_KERBEROAST/manifest.yaml | Added explicit expected semantic rules for actual changed properties/actions/relations; V3 adds structured bias fields. Existing JSON checksums unchanged. |
| datasets/A1/V3_LOCAL_ADMIN/manifest.yaml | Added explicit expected semantic rules for actual changed properties/actions/relations; V3 adds structured bias fields. Existing JSON checksums unchanged. |
| datasets/A1/registry.yaml | V3 now records biased_collection, limited comparison, limitations and allowed/disallowed claims. |
| docs/A1_COMPLETION_REPORT.md | Synchronized scope, CLI, verified counts, custom control-set environment, real artifacts and limitations; removed unsupported completed-feature and optimality claims. |
| docs/JSON_TO_ATTACK_GRAPH.md | Synchronized scope, CLI, verified counts, custom control-set environment, real artifacts and limitations; removed unsupported completed-feature and optimality claims. |
| docs/json_to_rl_pipeline.txt | Synchronized scope, CLI, verified counts, custom control-set environment, real artifacts and limitations; removed unsupported completed-feature and optimality claims. |
| docs/schema_report.md | Synchronized scope, CLI, verified counts, custom control-set environment, real artifacts and limitations; removed unsupported completed-feature and optimality claims. |
| gen_mocks.py | Would generate datasets/A2 -> only labeled synthetic fixtures; refuses to overwrite existing fixture files. |
| pytest.ini | New tests-only discovery, src import paths, cache-provider disabled and warnings treated as errors. |
| requirements.txt | Unpinned NetworkX/numpy/Gymnasium/PyYAML/pytest -> locally verified NetworkX 3.7, PyYAML 6.0.3, pytest 9.1.1 pins. |
| run_pipeline.py | Required dataset/scenario/output arguments and fake commands -> dataset-config CLI, seven implemented commands, R1-only, explicit nonzero errors. |
| scripts/create_manifest.py | New explicit manifest creation command, separated from loading. |
| scripts/generate_quality_report.py | Unstructured warnings -> deterministic warnings plus quality_status, comparison_validity, limitations and permitted claims. |
| scripts/organize_a1_dataset.py | Verify-only previously exited before verifying -> checks manifests and source/copy hashes; generated V3 quality preserved and expected declarations retained. |
| scripts/package_a1.py | New exclusive ZIP creation, retains source/data/evidence/legacy and excludes caches, scratch, virtualenvs and previous outputs. |
| smoke_train.py | Broken old imports -> tested modular ToyGraph CLI. |
| src/rladpath/agents/qlearning.py | Global randomness, training-only interface -> private RNG, seeded train, isolated epsilon=0 evaluation with loop/step limits. |
| src/rladpath/baselines/bfs.py | Shared mutable environment/step count -> independent state/path/depth queue, pure transitions and max_steps enforcement. |
| src/rladpath/data/dataset_loader.py | Implicit manifest creation and default empty data -> read-only inventory verification and contextual schema checks, including optional sites. |
| src/rladpath/data/manifest.py | Only checked declared hashes -> checks missing/unlisted JSON and hashes, supports provenance YAML; explicit creation refuses overwrite. |
| src/rladpath/data/quality.py | New shared V3 provenance fields, allowed/disallowed claims; bias cannot be downgraded by caller metadata. |
| src/rladpath/data/semantic_diff.py | New actual graph/action/property comparisons, parallel-edge multiplicity, expected rules, volatile changes and limited machine comparisons. |
| src/rladpath/data/validator.py | Presence-only validation -> typed data/objects/identifiers/Properties and duplicate checks with narrowly documented BUILTIN exception. |
| src/rladpath/env/attack_path_env.py | Mutable transition with inconsistent invalid-action timeout -> pure transition, consistent info/history and distinct termination/truncation. |
| src/rladpath/graph/capability_graph.py | Empty BUILTIN stubs overwrote full node attributes -> preserve the full record. |
| src/rladpath/pipeline.py | New orchestration: strict dataset identity, stage-specific execution, isolated run directories, metadata, saved models and real artifacts. |
| src/rladpath/scenarios.py | New identity/status/reachability/action checks and unambiguous name/SID resolution. |
| tests/test_bfs_agent.py | New branching, dead-end, shortest/longer routes, step budget, unreachable/initial goal, invalid action and production Q-update checks. |
| tests/test_cli_integration.py | New real subprocess tests for valid/invalid inputs, all scenarios/artifacts, unsupported features, saved models, immutable data and run isolation. |
| tests/test_data_validation.py | New read-only loader, malformed schema, known/abnormal duplicates, inventory and checksum checks. |
| tests/test_graph_semantic_diff.py | New exact graph counts/stable IDs, roasting preconditions, real expected semantic deltas, V3 retention and scenario resolution checks. |
| tests/test_hygiene_ui_quality.py | New requested UI label checks, package inclusion/exclusion and structured quality/organizer subprocess checks. |
| tests/test_rl_metrics.py | Manually reimplemented Q-update -> production train/evaluate assertions, reproducibility and evaluation immutability. |
| ui/js/components/Layout.js | Connected status -> Demo Mode; prototype banner retained; choke points labeled roadmap. |
| ui/js/mock/data.js | Old graph counts/Q matrix/random charts/fake choke results -> small labeled deterministic samples and roadmap placeholder. |
| ui/js/pages/ADGraph.js | Unqualified graph/details -> mock graph and example details; backend controls disabled. |
| ui/js/pages/AttackPath.js | Unproven optimal-path wording -> clearly labeled example modeled path; backend controls disabled. |
| ui/js/pages/ChokePoints.js | Fake rankings/remediation metrics -> Not implemented in A1 placeholder. |
| ui/js/pages/Dashboard.js | Graph Live and unqualified statistics -> Mock Graph Preview and Example values. |
| ui/js/pages/QLearning.js | Unqualified completed/learned status -> sample chart/metrics/mock policy; backend controls disabled. |
| ui/js/pages/Settings.js | NetworkX/Gymnasium/live BloodHound settings -> explicit mock source, no backend, custom Python environment and JSON import only. |

## Test verification

`python -m pytest -q` returned **exit code 0**: **80 passed in 7.83s**, no warnings, no skipped tests.
pytest.ini restricts discovery to the current modular tests; legacy scripts remain archival. The cache provider is disabled because the pre-existing workspace cache was unwritable; warnings are treated as errors.

The suite includes actual subprocess CLI integration tests, six requested BFS graph cases plus the exact budget boundary, production Q-update/evaluation checks, immutable input checks, and repeat-seed reproducibility checks.

## Acceptance commands and scenario results

| Command | Exit code | BFS / greedy length | Expected action |
|---|---:|---|---|
| `python run_pipeline.py validate --dataset-config configs/datasets/a1_b0.yaml` | 0 | Validation passed | - |
| `python run_pipeline.py all --dataset-config configs/datasets/a1_asrep.yaml --scenario-file configs/scenarios/asrep.yaml --seed 42` | 0 | 1 / 1 | ASREP_ROAST |
| `python run_pipeline.py all --dataset-config configs/datasets/a1_kerberoast.yaml --scenario-file configs/scenarios/kerberoast.yaml --seed 42` | 0 | 1 / 1 | KERBEROAST |
| `python run_pipeline.py all --dataset-config configs/datasets/a1_local_admin.yaml --scenario-file configs/scenarios/local_admin.yaml --seed 42` | 0 | 1 / 1 | ADMIN_ACCESS |
| `python run_pipeline.py all --dataset-config configs/datasets/toy.yaml --scenario-file configs/scenarios/toy.yaml --seed 42` | 0 | 2 / 2 | ADMIN_ACCESS, DIRECTORY_REPLICATION_ACCESS |

Each learned principal path reached the modeled target. optimal_against_bfs is true only because the length equals BFS; this does not establish superiority or real exploitation.

Failure cases exercised by subprocess tests: malformed/missing-manifest input returns 1; V2/AS-REP mismatch returns 1 before training; positive unreachable scenario returns 1 before training; unsupported R2/R3, fake commands and conflicting dataset sources return 2. An expected-unreachable synthetic negative fixture returns 0.

## Output artifacts

Each all run has run_metadata.json, validation_report.json, graph_summary.json, action_catalog.json, scenario_validation.json, bfs_result.json, training_history.json, training_history.csv, learned_path.json, semantic_diff.json, and q_table.json.
Validate/build/check-scenarios/baseline/train/collect-paths emit only stages actually performed. collect-paths requires the saved q_table.json and never trains.
Metadata includes seed, alpha/gamma/epsilon schedule, episodes, reward profile and values, max_steps, dataset/scenario IDs, timestamp, checksums, quality warnings and Git commit when available. Git is unavailable in this environment, so git_commit is null.

Verified artifact directories:

- C:\Users\NguyenNhan\Desktop\A1\outputs\A1\B0_BASELINE\A1_B0_BASELINE\NO_SCENARIO\seed_42\20261008T123208861160Z_2cb19596
- C:\Users\NguyenNhan\Desktop\A1\outputs\A1\V1_ASREP\A1_V1_ASREP\ASREP-01\seed_42\20261008T123209097539Z_12408954
- C:\Users\NguyenNhan\Desktop\A1\outputs\A1\V2_KERBEROAST\A1_V2_KERBEROAST\KERBEROAST-01\seed_42\20261008T123209442819Z_38012b3d
- C:\Users\NguyenNhan\Desktop\A1\outputs\A1\V3_LOCAL_ADMIN\A1_V3_LOCAL_ADMIN\LOCAL-ADMIN-01\seed_42\20261008T123209809467Z_3c430bfb
- C:\Users\NguyenNhan\Desktop\A1\outputs\ToyGraph\TOYGRAPH\Toy_Positive\seed_42\20261008T123210182517Z_d8f8e5df

All snapshot semantic diff summaries are under outputs/A1/V1_ASREP, V2_KERBEROAST and V3_LOCAL_ADMIN. Per-run copies are retained.

## Semantic diff and V3 quality

| Snapshot | Nodes added | Edges added | Actions added | Unexpected changes | Validity |
|---|---:|---:|---:|---:|---|
| V1_ASREP | 0 | 0 | 1 | 0 | valid |
| V2_KERBEROAST | 0 | 1 | 1 | 0 | valid |
| V3_LOCAL_ADMIN | 4 | 24 | 8 | 34 | limited |

V1 adds exactly ASREP_ROAST and no graph edge. V2 adds exactly KERBEROAST and the declared MemberOf relation. V3 keeps all 24 added edges and 8 added actions as observations, not a controlled global comparison. Its 34 unexpected changes include edges/actions/nodes outside the explicit declarations; they are not hidden.
V3 is biased_collection in registry, manifest, scenario, quality report, console and run metadata; comparison_validity is limited. Eight observed machine AdminTo deltas are excluded from controlled machine comparison because WIN01/WIN02 were not equivalently available in B0. Collector difference remains disclosed even for common available machines.

## Data integrity and packaging

The before/after check verified **36 original SharpHound JSON files and 36 normalized copies unchanged**. All **110 JSON files under datasets/** are unchanged, including existing manifests, metadata and fixtures. Source/copy hashes also match manifest.yaml. Detailed SHA-256 entries are recorded in outputs/A1/integrity_verification.json.
No raw/normalized data, evidence, metadata or legacy source was deleted. No A1 JSON was written into A2/A3. Legacy source hashes are unchanged.
The ZIP excludes __pycache__, .pytest_cache, .pyc/.pyo, scratch, virtual environments, .git and previous output directories. Workspace caches and previous outputs remain on disk. New verified artifacts are available separately under outputs/.

## Intentionally unimplemented and remaining limits

- A2/A3, ADSynth large training, weighted Dijkstra, Neo4j, Gymnasium, choke points, remediation, before/after evaluation, R2/R3, dashboard backend and live BloodHound integration.
- Pass-the-Hash, exploit execution and changes to a real AD environment.
- A1 is controlled lab data with not_reviewed collection completeness; no enterprise representativeness or large-graph validation.
- Principal A1 scenarios have one-action paths; ToyGraph validates two actions and synthetic branches, not large state-space performance.
- Capability effects abstract away operational prerequisites. Roasting-to-control assumes credential recovery; exploit success is not verified.
- The sparse control-set state can grow exponentially; finite step budget is external to the tabular state. No mathematical convergence claim.
- UI remains a prototype with static samples and disabled backend controls. Source labels are tested; browser rendering was not exercised because Node/browser runtime is unavailable.
- Existing legacy results remain preserved historical data, unvalidated and outside the modular pipeline.

Automated tests verify the implemented functional behavior on the current A1 scenarios.
Explore modeled attack paths and compare the learned path with a reference solver.
