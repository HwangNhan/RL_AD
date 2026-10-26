# SharpHound JSON – Capability Graph – Modeled Actions

The modular implementation is src/rladpath, invoked by run_pipeline.py.
A1 uses NetworkX MultiDiGraph and a Custom RL Environment. It does not use the
historical legacy graph builders, Gymnasium, Neo4j, or a live BloodHound backend.

The loader verifies an existing manifest against every JSON filename and SHA-256,
then checks data is a list and each record has a nonempty ObjectIdentifier and a
Properties dictionary. It checks duplicates before graph construction. A narrowly
identified empty BUILTIN reconciliation record can accompany its matching full
group record. Other duplicates fail with snapshot/file context. No inputs are written.

ObjectIdentifier is a SID for principals/domains and usually a GUID for other
objects. Names are display attributes; ambiguous scenario names require an ID.
Seven SharpHound types enter the graph; sites/siteservers are validated separately.
Two virtual nodes represent EXTERNAL_ATTACKER and AUTHENTICATED_ATTACKER.

| Graph input | Relation/model |
|---|---|
| Groups.Members and PrimaryGroupSID | MemberOf |
| Computer LocalGroups administrators | AdminTo |
| Selected ACE rights, aggregated by source/target | ACLCapability |
| Domain GetChanges plus GetChangesAll | DCSyncCapability |
| Enabled user with dontreqpreauth | ASREP_ROAST modeled action |
| Enabled user with hasspn or SPNs | KERBEROAST modeled action |

MemberOf is transitive privilege propagation, never an attack action.
Parallel relation types are preserved. Repeated ACL rights are aggregated;
semantic edge diff preserves multiplicity while ignoring allocation keys.

| Capability | Action |
|---|---|
| AdminTo on a computer | ADMIN_ACCESS |
| GetChanges + GetChangesAll on a domain | DIRECTORY_REPLICATION_ACCESS |
| GenericAll/GenericWrite/WriteDacl/WriteOwner/Owns on user/group/computer | CONTROL_OBJECT |
| AddKeyCredentialLink on user/computer | KEY_CREDENTIAL_ACCESS |

These are coarse modeled effects, not exploit verification. Treating a roasting
action as target control assumes successful credential recovery; AD attributes
alone cannot verify that outcome. Other modeled rights also abstract away
operational prerequisites. Pass-the-Hash is not implemented or verified.

The state is frozenset(controlled_nodes). Effective privileges extend the state
through MemberOf; available actions require a source in those privileges and a
target not already controlled. The sparse Q-table stores visited (state, action ID)
pairs rather than a fixed node-by-action matrix. The state space can still grow
exponentially. max_steps is the R1 finite task horizon: return ends at its
budget cutoff. For valid-only actions from one fixed entry, elapsed steps equal
the direct-control set size minus one. Invalid actions break that invariant;
pure transitions require the actual elapsed count. See T1_TIME_STATE_CONTRACT.md.
No theoretical convergence or scalability claim is made.

Pure transition(state, action_id, depth) serves BFS and greedy evaluation without
mutating the environment. step delegates to it and records history.
Invalid actions preserve control but consume a step. R1 uses goal +100, step -1,
dead end -10 and invalid action -5. Goal/dead end terminate; a budget cutoff
truncates an otherwise active episode. BFS tracks state/path/depth per queue item,
respects max_steps and returns the shortest action-count path. Goal at the exact
budget boundary succeeds. Truncated/dead-end transitions are not expanded.

Q-learning uses a private seeded RNG. Evaluation is separate, epsilon=0,
with deterministic tie breaking, no Q-updates, bounded steps and loop detection.
A path is optimal_against_bfs only when successful and equal in length to BFS.

| Snapshot | Nodes | Edges | Actions |
|---|---:|---:|---:|
| B0 | 316 | 908 | 666 |
| V1 | 316 | 908 | 667 |
| V2 | 316 | 909 | 667 |
| V3 | 320 | 932 | 674 |

V1/V2 are isolated functional scenarios; their learned paths have one action.
ToyGraph demonstrates two actions. V3 is biased_collection and its baseline
comparison is limited. Its 24 observed added graph edges are retained, including
edges outside declared changes. Machine-scoped comparisons restrict availability
to the common observed machine set and also record collector equivalence.

A1 is controlled lab data, not enterprise data. Automated tests verify the
implemented functional behavior on the current A1 scenarios.
Explore modeled attack paths and compare the learned path with a reference solver.
Choke points, remediation, weighted Dijkstra, Gymnasium, Neo4j, A2/A3 and R2/R3
are roadmap features with no generated A1 results.
