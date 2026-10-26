# Historical roadmap — superseded by docs/A3_STATUS.md

Preserved for provenance; not current instructions.

# Roadmap to A3 — no A2/A3 release is delivered

## Current state

Implemented: A1/ToyGraph imports with read-only integrity validation, capability
graph/action catalog, explicit goal modes, exact scenario actions, BFS, seeded
tabular Q-learning R1, separate greedy evaluation, versioned artifacts, React
artifact viewer, graph filters and ID-based selected-path overlays, controlled
packaging. A1 validates functional modeled behavior, not exploit success.

Partially implemented: collection completeness remains `not_reviewed`; A1's
one-action isolated scenarios, the two-action KAP scenario and ToyGraph are insufficient for algorithm superiority or
enterprise generalization. The React export is a snapshot of saved runs, not
dynamic analysis. Large graph rendering is bounded to 500 nodes, but no ADSynth
memory/state-growth experiment has been run.

## Architecture and ownership

```mermaid
flowchart LR
  S[Read-only SharpHound / synthetic files] --> V[Manifest + schema + provenance validation]
  V --> G[Immutable capability graph + action catalog]
  G --> E[Shared state transition + goal semantics]
  E --> B[BFS reference]
  E --> Q[Q-learning R1]
  B --> R[Versioned per-run artifacts]
  Q --> R
  R --> X[Verified React export]
  X --> U[React artifact viewer]
  API[Future authenticated API + job workers] -.-> E
  U -. Future requests .-> API
  G -. Future clone only .-> C[Simulated remediation]
  C -.-> E
```

The graph builder owns observed relations; the action model owns modeled effects;
the environment owns direct control, membership closure and goal semantics.
All algorithms share these semantics. Export adapters own serialization and UI
domain mapping, not Python core behavior. Future API workers call the same
validated orchestration and persist lifecycle status.

## A2 collection gate — blocked by new controlled collection

Before declaring A2, establish stable collection with the same collector account,
collector host/version and collection methods. Control and record host availability
for baseline and variants. Review data completeness, validate checksums, explain
isolated semantic diffs, record expected object/edge/action changes and repeat the
collection/run to establish reproducibility. The pipeline/test suite must remain
stable. Do not create an A2 release by renaming the existing fixture or folder.

The historical `configs/scenarios/A2.yaml` is a labeled negative synthetic test;
its filename is not a maturity claim.

## KAP candidate integrated into A1 (2026-10-09)

Real KAP collection is imported by byte-preserving copies into
`datasets/A1/combined_demo/KAP_DEMO_01/`. Stage is **A1**, quality is
`experimental`, role is `combined_demo_candidate`, comparison is `limited`, and
`eligible_for_a3: false`. KAP is not an A2/A3 release. See
[KAP_INTEGRATION_REPORT.md](KAP_INTEGRATION_REPORT.md) for inventory, provenance,
counts, real pipeline execution and training-seed results.

The graph supports the two-action WIN02 scenario: authenticated attacker,
Kerberoast LAB.SVC01, effective membership in GG_RLAD_WIN02_ADMINS and Admin
Access to WIN02. ASREP_ROAST of LAB.ASREP01 is a separate finding. Membership
is not an action; modeled credential recovery and exploit success remain
unverified. The isolated snapshots still serve independent action tests.

Global old-B0 deltas cannot isolate vulnerabilities because WIN01/WIN02
availability changed. The next real collection is **B0_KAP_MATCHED** with all
three misconfigurations disabled, collector AD\dung.user on RLAD-WIN03,
SharpHound 2.17.0, identical Default/resolved methods, identical DC/WIN01/WIN02/
WIN03 availability and nearby collection time. Completeness must be reviewed.
Do not generate that baseline from KAP or historical B0. A matched baseline is
necessary but insufficient for A3; matched isolated variants and the gates
below are also required.

## A3 release gate — requires a matched dataset release

Release members: matched B0 baseline, isolated ASREP, isolated Kerberoast,
isolated Excessive Local Admin, and combined KAP. All must share controlled
collection conditions. Do not promote the current V3 or a standalone KAP file.

```text
integrity_pass
AND collection_consistency_pass
AND isolated_diff_pass
AND combined_union_pass
AND target_path_pass
AND reproducibility_pass
```

Each gate needs a versioned report and reproducible test. `combined_union_pass`
compares declared component semantic changes against matched isolated snapshots,
retaining and explaining extra/missing changes. `target_path_pass` uses exact
action instances and the correct goal mode. Promotion is a dataset release decision,
not a UI badge. Publish only authorized/sanitized artifacts.

## Algorithm and product work

Planned / requires new experiment: shared weighted cost model for Dijkstra and
R2/R3; modeled risk config; Gymnasium wrapper; ADSynth adapter, resource metrics,
state/action growth and repeated-seed evaluation. See ALGORITHM_ROADMAP.md.

Planned / blocked by meaningful path corpus: choke-point analysis, removal impact,
source-target reachability reduction and high-value impact. Path frequency is not
probability. Remediation clones graph, applies a declared simulation, re-runs the
same evaluation suite, then compares before/after without modifying AD or the
original graph. Posture scores require a versioned tested formula.

Blocked by backend: dynamic path selection, training jobs, saved experiment
querying and simulation APIs. Contracts are documented; FastAPI is not implemented.

Priority sequence: controlled A2 collection → matched release/experiment protocol
→ shared weighted model and measured scalability → meaningful multi-path corpus
→ simulated remediation evidence → A3 acceptance gates and reproducible release.
