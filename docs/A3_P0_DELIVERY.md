# A3 P0 delivery

Scope: targeted intake/readiness/export and approved A3 authenticated-user semantics. No Phase 2–7 architecture rewrite. No frontend source or dataset edits. Leader has not approved the scenario inventory.

## Implemented

- Shared config admission accepts A3 with matching manifest identity/stage; pending template/missing fields/unsupported stage/model mismatch fail. CLI, readiness and API model load share policy. A3 remains pending collection review unless explicitly reviewed.
- New action model a3-domain-auth-v1: directly controlled enabled user with matching known domain SID may Kerberoast enabled same-domain SPN accounts, conditional on usable credentials and recovery assumptions. A1/KAP retain default legacy actions. Graph metadata carries version through remediation clones; pipeline/artifact/export check matching version.
- Readiness schema2 reports config validity separately from expectation_met/mismatch/inconclusive and planner no-path-within-horizon. Successful paths are replayed against expected action instances. Independent data/scenario/R1/risk gates; no risk needed for R1. Risk readiness requires reviewed collection/profile and at least two discovered paths to the same target. Legacy research_ready is retained as the risk gate.
- Export requires explicit ui_export:true for old/new configs equally. ToyGraph opts in; test workspaces opt in explicitly. Existing private frontend JSON is not overwritten. Public packaging remains sanitized ToyGraph only.
- Session evidence now explicitly says observed session does not establish usable credentials. No measured probabilities fabricated.

## Validation

| Check | Exit |
|---|---|
| python_tests | 0 |
| typecheck | 0 |
| lint | 0 |
| test | 0 |
| build | 0 |
| toy | 0 |
| kap | 0 |
| e1 | 0 |

```text
........................................................................ [ 31%]
........................................................................ [ 63%]
........................................................................ [ 95%]
..........                                                               [100%]
226 passed in 36.72s

```

```text

> rl-adpath-frontend@0.1.0 test
> vitest run


 RUN  v5.0.3 C:/Users/NguyenNhan/Desktop/A1/frontend


 Test Files  8 passed (8)
      Tests  55 passed (55)
   Start at  22:16:27
   Duration  1.98s (environment 50%, tests 23%, setup 12%, transform 11%, import 4%)


```

Full commands/stdout/stderr: outputs/refactor_phase01/a3_p0_final/checks.json. Before checks are retained in a3_p0_before; first red intake suite: nine failures, then focused suite passed.

Historical parity: 24/24 artifact comparisons against the original Phase 0 baseline. Same seed42/100 episodes/horizon20 for Toy/KAP/E1. Only Q-table metadata run_id/timestamp excluded. Dataset/raw checksum changes: []. Config changes: ['configs/datasets/toy.yaml', 'configs/templates/lab_final.dataset.pending.yaml'].

## Limits and next gate

A3 tests use existing synthetic fixture bytes in temporary directories and in-memory graph assertions, not new lab data or empirical evidence. New semantics are intentionally restricted to the same known domain; no cross-domain trust inference. GPO abuse remains unsupported. Actual low-privilege status, Tier-0 identity, session conditions and BloodHound confirmation require leader/lab evidence. No superiority/convergence claim. Run preflight with --require-r1-ready before training; existing training commands are not globally reworked into an enforcing workflow.

E1 public/primary metadata and previously exported private lab JSON are not changed in this P0; they must not be presented as final A3 or shared as public data. Public-demo package remains the separate safe share path. Existing API is local/private.

Documents: A3_STATUS.md is current status, A3_INTAKE_CONTRACT.md is the ground-truth checklist. ROADMAP_TO_A3.md now links to current documents; the outdated original is archived.
