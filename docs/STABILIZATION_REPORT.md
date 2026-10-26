# RL-ADPath stabilization report

Historical report from the stabilization before KAP source was supplied. The
subsequent 2026-10-09 KAP integration is documented in
[KAP_INTEGRATION_REPORT.md](KAP_INTEGRATION_REPORT.md); its current source inventory,
six-dataset export and 128/31 test counts supersede KAP availability and test
counts in this historical report. Original stabilization evidence is retained.

**Status: Stabilization completed.** Review date: 2026-10-09 (Asia/Bangkok).
This status applies to the existing A1/ToyGraph Python pipeline and saved-artifact
React interface. It does not mean API, A2, A3, KAP collection, or future algorithms
have been implemented. All acceptance checks below passed before packaging.

## Scope and baseline

Baseline was recorded before this stabilization's source edits in
[STABILIZATION_BASELINE.md](STABILIZATION_BASELINE.md). The workspace has no Git
metadata; no applicable AGENTS.md was found. The source/document inventory is
[STABILIZATION_INVENTORY.json](STABILIZATION_INVENTORY.json).
Python 3.14.8, Node 24.21.0, npm 11.19.0 were used.

The baseline had 79 passing Python tests and one obsolete Vanilla UI test failure
when rerun outside the fixed-temp sandbox issue. Typecheck incorrectly skipped
the app project; build failed on fCoSE declarations; lint lacked ESLint; there
were no frontend tests. npm audit reported 6 high and 5 moderate affected package
entries. Initial permission errors came from a shared `.pytest_tmp` directory,
not from dataset validation. The baseline records both attempts.

## Bugs fixed and their causes

| Problem | Root cause | Resulting behavior |
|---|---|---|
| Group privilege targets unreachable | Direct control and effective membership were conflated in goal checks | Separate direct control and privilege closure; one `is_goal` predicate for OBJECT_CONTROL/PRIVILEGE_REACHED across reset, transitions, solvers and path validation |
| Unrelated action could satisfy scenario | Validation checked only action type somewhere in catalog | Match exact source, target, type and optional capability, then replay and validate the returned path and goal mode |
| Run left permanently running | Failures after creating the run directory bypassed final metadata | Persist `failed` and structured error for ordinary exceptions; missing model is covered |
| Stale model accepted | Compatibility omitted identity and graph/reward semantics | Validate dataset/scenario/seed/reward/goal/catalog/checksums/step limit and reject malformed Q entries |
| Ambiguous Q metadata | Mutable runtime status embedded in saved model | Immutable training metadata separated from runtime status and provenance |
| Malformed SharpHound collection crashed builder | Null/list shape was not checked at input boundary | Clear validation errors before graph construction |
| Unstable action/edge identity | Categories originated from unordered sets | Sort categories; exporter retains stable ID per MultiDiGraph edge |
| Shared summaries silently overwritten | Summary had no explicit latest/history convention | Per-run semantic diff plus `latest_semantic_diff.json`; unique quality-report history plus explicit latest files |
| Two competing UI exports | Vanilla updater remained the default | React is official; old updater preserved, deprecated alias exports only to React |
| False positive typecheck and build/lint failures | Root-only tsc, missing extension types/tooling | Project build typecheck, specific fCoSE types, official Lucide types, complete ESLint setup |
| Dropdowns did not select actual results | Provider ignored source/target and supplied fallbacks | Exact dataset/source/target/algorithm query; explicit missing-result state; virtual sources supported |
| Path highlight changed between pages | Route-local state and name matching | Shared persisted selection and IDs; changing a query clears its previous path |
| Misleading counts, target and warnings | Hard-coded paths, missing-to-zero coercion, wrong warning field | Real saved-result counts; distinguish zero/missing/null; N/A target; metadata warnings and limitations displayed |
| Empty high-value and ineffective graph controls | Export omitted metadata and controls lacked behavior | Config-sourced high-value reasons, explicit empty state; functioning zoom/fit/reset/search/type/relation/path controls |
| B0 missing and ToyGraph duplicated | Export required training for every dataset; fixture appended twice | Valid graph-only B0 export; exactly one record per dataset |
| Dirty releases | Packaging traversed dependencies, caches, outputs and old ZIPs | Pruned traversal and separate internal/public modes; input SharpHound archive preserved only internally |
| Dependency advisories | Vulnerable legacy dependency chains | Audited Vite/router/tooling upgrade and Tailwind 4 migration; remove unused packages instead of invalid overrides |

Membership remains privilege propagation, never an attack action. V3 remains
Excessive Local Admin / biased collection; no verified Pass-the-Hash claim.

## Phase validation log

| Phase | Work and verification |
|---|---|
| 0 | Inventory, versions, baseline pytest/typecheck/build/lint/audit, KAP searches, 149 input checksums recorded before source changes |
| 1 | Shared goal semantics; focused suite 24 passed |
| 2 | Exact scenario action/path validation; focused suite 29 passed, combined CLI/data/goal/scenario suite 63 passed |
| 3 | Versioned artifacts, failure status and model validation; combined artifact/CLI/goal/scenario suite 53 passed |
| 4 | React primary, deprecated Vanilla retained; hygiene suite 3 passed |
| 5 | Clean npm install, actual project typecheck, ESLint, initial frontend suite 12 passed and build passed |
| 6–10 | Typed raw contract, exact provider, shared state, real graph controls, overview/provenance; final frontend suite 27 passed; real Chrome smoke passed |
| 11 | B0 graph-only plus four seeded full runs; verified five-record export; independent exporter tests passed |
| 12 | KAP Missing; conditional integration not applicable without source files; no fabricated collection or A3 designation |
| 13 | Packaging mode and hygiene tests; final related suite 5 passed; ZIP contents and all 149 protected input byte hashes checked |
| 14 | Final npm ci/typecheck/lint/test/build/audit passed; known vulnerability count zero |
| 15–18 | API/schema/algorithm/remediation/A2/A3 contracts reviewed against current implementation; documented planned work and data/experiment gates, without fake implementations |

## Final checks and reproducibility

| Command | Result |
|---|---|
| `python -m pytest -q` | **113 passed, 0 failed**, 14.43s |
| `cd frontend` then `npm.cmd ci` | Pass: 266 packages installed, 267 audited |
| `npm.cmd run typecheck` | Pass: `tsc -b`, app and config projects checked |
| `npm.cmd run lint` | Pass, no disabled rules used to bypass failures |
| `npm.cmd run test` | **27 passed, 0 failed**, four test files |
| `npm.cmd run build` | Pass: TypeScript and production Vite build, graph route split into separate chunks |
| `npm.cmd audit --json` | Pass: 0 known vulnerabilities |
| `npm.cmd audit --omit=dev --json` | Pass: 0 known production vulnerabilities |
| `python scratch/stabilization_browser_smoke.py` | Pass in local headless Chrome, no runtime exceptions |

On Windows `npm.cmd` avoids PowerShell's policy-blocked npm.ps1 shim; no execution
policy was changed. An external `NODE_TLS_REJECT_UNAUTHORIZED=0` environment
setting generated npm warnings. It was not introduced or changed by this task;
details and audit limitations are in [DEPENDENCY_SECURITY.md](DEPENDENCY_SECURITY.md).

Exact stdout, stderr and exit codes are retained in:

- `outputs/stabilization/python_final.json`
- `outputs/stabilization/final_checks.json`
- `outputs/stabilization/refreshed_export_checks.json` (27 tests and build rerun after refreshing real export)
- `outputs/stabilization/final_real_runs.json`
- `outputs/stabilization/browser_smoke.json`
- `outputs/stabilization/browser_data_sources.png`
- `outputs/stabilization/package_preflight.json` and `release_audit.json`

Frontend coverage includes missing versus zero, warnings, virtual source, exact
pair filtering, duplicate-name ID highlights, B0 empty results, unique ToyGraph,
high-value empty state, errors, planned routes and persisted cross-route state.
One test validates the actual five-dataset export; public package includes the
26 synthetic unit/interaction tests and excludes that private integration test.
Chrome smoke exercises B0, V1 source/path selection, path graph overlay, zoom,
fit/reset, node filtering and Data Sources. This is not a scalability benchmark.

Fresh commands also completed successfully:

```text
python run_pipeline.py build --dataset-config configs/datasets/a1_b0.yaml
python run_pipeline.py all --dataset-config configs/datasets/a1_asrep.yaml --scenario-file configs/scenarios/asrep.yaml --seed 42
python run_pipeline.py all --dataset-config configs/datasets/a1_kerberoast.yaml --scenario-file configs/scenarios/kerberoast.yaml --seed 42
python run_pipeline.py all --dataset-config configs/datasets/a1_local_admin.yaml --scenario-file configs/scenarios/local_admin.yaml --seed 42
python run_pipeline.py all --dataset-config configs/datasets/toy.yaml --scenario-file configs/scenarios/toy.yaml --seed 42
python scripts/export_ui_results.py
```

The export has five verified records and no missing configured snapshot:

| Dataset | Nodes | Edges | Actions | Saved results |
|---|---:|---:|---:|---|
| B0 | 316 | 908 | 666 | Graph-only, no invented scenario path |
| V1 | 316 | 908 | 667 | BFS and Q-learning, one modeled action |
| V2 | 316 | 909 | 667 | BFS and Q-learning, one modeled action |
| V3 | 320 | 932 | 674 | BFS and Q-learning, one modeled action; biased collection |
| ToyGraph | 7 | 5 | 3 | BFS and Q-learning, two modeled actions |

These are functional checks, not evidence of Q-learning superiority, actual
attack execution, enterprise scalability, or measured IDS/EDR detection risk.

## Dataset integrity and packaging

All **149 protected files** in datasets/, raw/ and root json/ retained exactly
the same SHA-256. Individual before/after values are in
[STABILIZATION_CHECKSUMS_BEFORE.json](STABILIZATION_CHECKSUMS_BEFORE.json) and
[STABILIZATION_CHECKSUMS_AFTER.json](STABILIZATION_CHECKSUMS_AFTER.json).
Canonical sorted checksum-inventory SHA-256, before and after:

```text
c200e206a39e76923d662137412ef341ff92ea45f5f8bb21415b078d6ca0b5fd
```

No SharpHound source, manifest, registry, provenance or old output was deleted
or rewritten. New runtime artifacts use unique directories under outputs/.
Official generated UI data uses frontend/public/data/, never datasets/ or raw/.

Final release destinations:

- `outputs/releases/RL-ADPath_stabilized_internal_20261009.zip`
- `outputs/releases/RL-ADPath_stabilized_public_20261009.zip`

Internal research mode includes original data and its original SharpHound ZIP,
sources, docs, legacy and the private React export. Public demo mode is an
allowlist containing frontend source/build configuration and the existing
synthetic ToyGraph export with remapped node/action IDs. It excludes lab JSON,
config, documentation with lab identifiers, private integration fixture,
screenshots and legacy. Neither mode contains node_modules, dist, Python/test
caches, compiled files, tsbuildinfo, outputs or previous generated release ZIPs.
Archives use exclusive creation and never overwrite older releases. Final
archive counts and SHA-256 are recorded in `release_audit.json` outside the ZIP
to avoid a self-referential package checksum.

## Files changed and reasons

This is the stabilization file manifest, not a Git diff (Git is unavailable).
Existing legacy frontend source was retained as found in the baseline.

| File | Reason |
|---|---|
| `src/rladpath/env/attack_path_env.py` | Direct control versus effective privilege and shared goal mode |
| `src/rladpath/baselines/bfs.py` | Use environment goal semantics |
| `src/rladpath/agents/qlearning.py` | Evaluation uses the same goal predicate |
| `src/rladpath/scenarios.py` | Exact action instances and returned-path replay, legacy deprecation |
| `src/rladpath/pipeline.py` | Schema 2, immutable model metadata, compatibility and failed status, CSV version, latest semantics |
| `src/rladpath/data/validator.py` | Collection shape validation before builder |
| `src/rladpath/graph/capability_graph.py` | Deterministic category ordering |
| `configs/datasets/a1_b0.yaml` | Explicit high-value targets and reasons |
| `configs/datasets/a1_asrep.yaml` | Explicit high-value targets and reasons |
| `configs/datasets/a1_kerberoast.yaml` | Explicit high-value targets and reasons |
| `configs/datasets/a1_local_admin.yaml` | Explicit high-value targets and reasons |
| `configs/scenarios/asrep.yaml` | Exact expected action and goal mode |
| `configs/scenarios/kerberoast.yaml` | Exact expected action and goal mode |
| `configs/scenarios/local_admin.yaml` | Exact inherited group action source and goal mode |
| `configs/scenarios/toy.yaml` | Exact fixture action and goal mode |
| `configs/scenarios/A1.yaml` | Explicit goal mode and action contract |
| `configs/scenarios/A2.yaml` | Explicit mock scenario goal/action contract; does not establish real A2 |
| `scripts/export_ui_results.py` | Single verified schema-2 export, B0, IDs, provenance and input protection |
| `scripts/update_ui_data.py` | Deprecated compatibility alias to official exporter |
| `legacy/scripts/update_ui_data_pre_stabilization.py` | Preserve old updater before replacing it; original-to-backup mapping |
| `scripts/generate_quality_report.py` | Versioned report and unique history with explicit latest files |
| `scripts/package_a1.py` | Pruned packaging, protected source archives, internal/public modes |
| `pytest.ini` | Isolated pytest temp directory instead of shared fixed temp |
| `.gitignore` | Exclude generated caches/build/private export |
| `tests/test_cli_integration.py` | Read official schema-2 collection envelopes |
| `tests/test_hygiene_ui_quality.py` | React-primary and explicit latest quality report assertions |
| `tests/test_goal_semantics.py` | Direct/nested membership and solver goal regressions |
| `tests/test_scenario_contract.py` | Wrong source/target/capability/path and deprecation regressions |
| `tests/test_scenario_goal_mode.py` | Returned path must agree with scenario goal mode |
| `tests/test_artifact_contract.py` | Failed status, corruption, model compatibility, CSV schema and null collection regressions |
| `tests/test_ui_export.py` | Self-contained real-run B0/export verification |
| `tests/test_package_modes.py` | Pruned caches, original raw ZIP preservation and synthetic public mode |
| `ui/README.md` | Mark preserved Vanilla UI deprecated |
| `README.md` | Official React entry, supported behavior and contracts |
| `frontend/README.md` | Install/run/check instructions and honest saved-artifact scope |
| `frontend/DATA_MAPPING.md` | Exact schema/domain mapping |
| `frontend/API_REQUIREMENTS.md` | Point historical sketch to authoritative planned contract |
| `frontend/package.json` | Compatible dependency migration and real check/test scripts |
| `frontend/package-lock.json` | Reproducible audited dependency resolution |
| `frontend/eslint.config.js` | TypeScript, React hooks and refresh lint configuration |
| `frontend/postcss.config.js` | Tailwind 4 PostCSS plugin |
| `frontend/vite.config.ts` | Lazy graph chunk splitting |
| `frontend/vitest.config.ts` | jsdom frontend and private export integration tests |
| `frontend/tsconfig.app.json` | Strict app plus integration test project |
| `frontend/tsconfig.node.json` | Check build/test/Tailwind config projects |
| `frontend/src/index.css` | Tailwind 4 import and existing theme configuration |
| `frontend/src/cytoscape-fcose.d.ts` | Specific extension/options types |
| `frontend/src/lucide.d.ts` | Remove untyped module override; use package types |
| `frontend/src/vite-env.d.ts` | Vite client types |
| `frontend/src/types/raw.ts` | Raw export/artifact interfaces |
| `frontend/src/types/index.ts` | Domain optional values, action/path IDs and exact query |
| `frontend/src/adapters/validate-export.ts` | Runtime schema and identifier validation |
| `frontend/src/adapters/a1-results-adapter.ts` | Typed mapping, correct warnings and missing values |
| `frontend/src/services/artifact-data-provider.ts` | Actual artifact provider, exact filters and propagated errors |
| `frontend/src/services/mock-data-provider.ts` | Historical filename compatibility export |
| `frontend/src/state/analysis-context.ts` | Typed shared context contract |
| `frontend/src/state/AnalysisProvider.tsx` | Persisted dataset/query/path selection and clearing stale results |
| `frontend/src/App.tsx` | Shared provider, lazy graph route and honest planned routes |
| `frontend/src/components/layout/Layout.tsx` | Actual dataset state, load failure/retry, saved-artifact/API status |
| `frontend/src/components/QualityNotice.tsx` | Quality limitations and prohibited claims |
| `frontend/src/components/ResultStatus.tsx` | Loading, error and empty states |
| `frontend/src/pages/OverviewPage.tsx` | Actual measured counts, B0 and missing results |
| `frontend/src/pages/DataSourcesPage.tsx` | Unique records, provenance and missing ADSynth/KAP |
| `frontend/src/pages/PathAnalysisPage.tsx` | Exact queries, explicit result selection and goal/action details |
| `frontend/src/pages/AttackGraphPage.tsx` | Native Cytoscape lifecycle and working graph controls |
| `frontend/src/pages/PlannedFeaturePage.tsx` | No invented current results for future features |
| `frontend/src/utils/graph-elements.ts` | ID-based path overlays and configured high-value filtering |
| `frontend/src/test/setup.ts` | Testing Library/jsdom setup |
| `frontend/src/test/fixtures.ts` | Synthetic contract fixture |
| `frontend/src/test/contract.test.ts` | Adapter/schema/ID regression tests |
| `frontend/src/test/interactions.test.tsx` | Selection/state/page interaction tests |
| `frontend/src/test/provider-errors.test.ts` | Fetch/validation/missing result handling |
| `frontend/integration/export-fixture.test.ts` | Validate actual private five-dataset export |
| `frontend/public/data/a1_results.json` | Refreshed verified private artifact export (generated/ignored) |
| `docs/STABILIZATION_BASELINE.md` | Pre-edit findings and exact command results |
| `docs/STABILIZATION_INVENTORY.json` | Source/document read inventory |
| `docs/STABILIZATION_CHECKSUMS_BEFORE.json` | Individual original input hashes |
| `docs/STABILIZATION_CHECKSUMS_AFTER.json` | Individual unchanged final hashes |
| `docs/STABILIZATION_REPORT.md` | This acceptance, change and evidence report |
| `docs/ROADMAP_TO_A3.md` | Status map, collection consistency and A2/A3 release gates |
| `docs/API_CONTRACT.md` | Planned backend endpoints/errors/jobs/domain boundary |
| `docs/EXPERIMENT_SCHEMA.md` | Current schema 2 and future experiment requirements |
| `docs/ALGORITHM_ROADMAP.md` | Dijkstra/R2/R3/Gymnasium/ADSynth/chokepoint/remediation interfaces and gates |
| `docs/DEPENDENCY_SECURITY.md` | Advisory triage, migration and final audit evidence |

Scratch CDP helper and verification logs/screenshots are retained locally for
review and excluded from releases. No ui/ or legacy/ directory was moved or
deleted; only the updater copy mapping above was created.

## KAP and remaining roadmap

**KAP: Missing.** Searches of dataset/raw/root-json names and contents found no
KAP collection. No KAP config, derived graph or research result was manufactured.
UI displays Not loaded / Missing real collection files / Not an A3 release.
There is consequently no KAP comparison or validated combined union. A future
collection may be labeled a candidate only after provenance review; matched
baseline and isolated snapshots are required to establish A3.

| Status | Scope |
|---|---|
| Implemented | A1/ToyGraph validation, graph/action catalog, BFS, tabular Q-learning R1, exact goal/scenarios, schema-2 artifacts, saved-result React UI and clean packaging |
| Partially implemented | Backend boundary/domain contract documented; runtime remains static export; quality/completeness limited by existing collection metadata |
| Planned | FastAPI/jobs, weighted Dijkstra, R2/R3, Gymnasium wrapper, ADSynth scaling, multiple-path choke point, graph-clone remediation and versioned posture score |
| Blocked by data | KAP; controlled recollection for A2; matched B0/isolated/combined A3 release |
| Blocked by backend | Dynamic source-target execution, training jobs and live analysis from the UI |
| Requires new experiment | Multi-seed/generalization/scalability comparisons, modeled risk calibration, multi-path/removal-impact benchmarks and all superiority claims |

See [ROADMAP_TO_A3.md](ROADMAP_TO_A3.md), [API_CONTRACT.md](API_CONTRACT.md),
[EXPERIMENT_SCHEMA.md](EXPERIMENT_SCHEMA.md) and
[ALGORITHM_ROADMAP.md](ALGORITHM_ROADMAP.md) for explicit interfaces and gates.
Future remediation changes only a graph clone, never live AD or original data.
