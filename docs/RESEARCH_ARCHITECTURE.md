# Verified local research architecture

Current extension: [experiment-ready risk framework](EXPERIMENT_READY_REPORT.md).
R1 remains the compatibility baseline. Optional RISK_UTILITY_V1 adds an augmented
state and modeled risk valuation; lab probabilities and final dataset are pending.

The active entry point is `run_pipeline.py` and `src/rladpath/`. Legacy files are
retained but are not imported as an alternative simulation engine. React uses
validated saved exports for graphs and explicitly selected local API jobs for
research. Nothing was deployed or published.

```mermaid
flowchart TD
  A[Read-only SharpHound JSON and manifest] --> B[Load, hash and schema validation]
  B --> C[NetworkX capability multigraph]
  C --> D[Versioned executable action catalog]
  D --> E[Production controlled-set environment and R1]
  E --> F[BFS and nonnegative-cost Dijkstra]
  E --> G[Seeded Q-learning training]
  G --> H[Independent greedy evaluation and replay]
  E --> I[Bounded state and path survey]
  F --> J[Unique validated evaluation paths]
  H --> J
  I --> J
  J --> K[Sampled choke point coverage]
  K --> L[Clone graph, remove modeled privilege, rebuild catalog]
  L --> M[Replan and evaluate masked old policy]
  M --> N[Versioned report with failures and limits]
  N --> O[Verified static export and React research views]
  P[Local FastAPI bounded job queue] --> G
  P --> N
```

State is `frozenset` of **directly controlled object IDs**, with derived transitive
MemberOf privileges. Membership does not itself add direct control or consume an
action. Action IDs and serialized state ordering remain stable. With valid actions
only, each step adds exactly one new object, so depth is `len(state)-1`; invalid
actions consume budget and are outside the tabular learning action mask. See T1.

Action model `a1-capabilities-v2` retains GenericWrite as graph evidence but only
models its CONTROL_OBJECT effect for Group targets. On User/Computer the necessary
credential or operational prerequisites are not established, so those executable
actions are excluded. GenericAll/WriteDacl/WriteOwner/Owns and key credential effects
remain conditional abstractions, explicitly labeled in action evidence. Roasting
assumes successful credential recovery; no password was recovered by this program.
Domain replication means replication capability, not Domain Admin membership.
`REPLICATION_REACHED` explicitly targets Domain; legacy ToyGraph OBJECT_CONTROL on
Domain remains compatible and is interpreted as replication capability in reports.

R1 is unchanged. Recorded return sums rewards; discounted return uses the configured
gamma. BFS minimizes count, Dijkstra modeled additive effort, Q-learning discounted
R1. Default cost is one modeled action, not measured seconds, detection risk or
success probability. Different nonnegative costs must be declared in versioned YAML.
No R2/R3 profile or convergence stopping criterion has been invented.

The one-worker API permits one active and one queued request, persists job status,
caps request episodes/horizon/state/time and terminates a child after 120 seconds.
The frontend sends validated scenario IDs, seed and episodes; reports display their
own source/target/goal. Job completion means the requested computation finished,
not that every policy succeeded. Jobs are local/private and are not an authenticated
multi-user deployment. Start one API process; job capacity is process-local.

Remediation operates on graph copies and removes the actual granting relation or
property, including MemberOf links. It rebuilds legal actions and searches for
alternate paths. Existing-Q evaluation is labeled **without retraining**. No claim
about policy transfer or physical remediation is made. Rankings are per configured
pair, over unique sampled paths, excluding common entry/target nodes from node
priorities. Matrix runs keep pairs separate; they do not infer global probabilities.

KAP lab topology is described by the preserved source manifests; these describe
collection evidence, not a newly verified deployment or hardware specification.
ADSynth scale, matched lab comparisons and physically observed remediation remain
pending. Architecture and settings pages may still be documentation placeholders;
the algorithm/research views are implemented.
