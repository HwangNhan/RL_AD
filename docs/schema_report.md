# A1 SharpHound schema and validation report

The current A1 collections use SharpHound 2.17.0 and schema v6.
The pipeline imports JSON files, not a live BloodHound CE service.
Source provenance is recorded in each datasets/A1/<snapshot>/manifest.yaml.

Each JSON document must have a data list. Each data record requires a nonempty
string ObjectIdentifier and a Properties dictionary. Validation checks all
manifest-listed SharpHound types. The graph models users, groups, computers,
domains, gpos, ous and containers; sites/siteservers are validated but not modeled.
Missing/malformed records and duplicate object-type files fail with file context.

Identifiers are SIDs for principals/domains and GUIDs for other objects.
Names are not identity keys; ambiguous names in scenarios must be replaced by IDs.
Ordinary duplicate ObjectIdentifiers within a type are rejected. Current A1 has
28 expected full/empty BUILTIN group pairs. Only a domain-scoped S-1-5-32 identifier,
matching name/domain/domainsid, reconcile=false, empty relationships and the known
minimal placeholder property set allow that exception. Full attributes are
preserved in the graph and the placeholder count appears in validation_report.json.

MemberOf comes from Members and PrimaryGroupSID. AdminTo comes from collected
local administrator membership. Selected ACEs become aggregated ACLCapability.
GetChanges together with GetChangesAll produces modeled DCSyncCapability.
Enabled/dontreqpreauth and enabled/SPN properties generate modeled roasting
actions. MemberOf only propagates privileges. Capabilities do not prove exploits.

The loader never synthesizes a manifest or modifies input. Configured provenance
manifest.yaml provides integrity.json_sha256; hash-only manifest.json is supported
for explicit synthetic fixtures. Every declared file must exist with its recorded
SHA-256; undeclared JSON is rejected. manifest.json itself is excluded.
Semantic diffs identify actual node/edge/action changes and nonvolatile property
changes. Last-logon fields, logoncount and collection timestamps are reported
separately as volatile changes, not hidden.

| Snapshot | Raw objects | Seven-type loader records | Graph nodes | Edges | Actions |
|---|---:|---:|---:|---:|---:|
| B0 | 344 | 342 | 316 | 908 | 666 |
| V1 | 344 | 342 | 316 | 908 | 667 |
| V2 | 344 | 342 | 316 | 909 | 667 |
| V3 | 348 | 346 | 320 | 932 | 674 |

V1 adds ASREP_ROAST without graph-edge changes.
V2 adds KERBEROAST plus the declared LAB.SVC01 MemberOf edge.
V3 reports biased_collection and comparison_validity limited: the collector and
WIN01/WIN02 availability differ. Direct global B0 edge/action-count comparison
cannot establish a controlled security change. Additional observed edges remain
reported. AdminTo capability and LAB.PTH01 group membership are observable;
verified Pass-the-Hash and exploit success are disallowed claims.
All collection completeness flags remain not_reviewed.

A1 principal scenarios have one-action paths; ToyGraph has two actions.
State is frozenset(controlled_nodes), stored in a sparse Q-table; the environment
is Custom RL Environment. Automated tests verify the implemented functional
behavior on the current A1 scenarios. This does not establish mathematical
convergence, enterprise validity, or Q-learning superiority.
Gymnasium, Neo4j, weighted Dijkstra, choke points and remediation remain roadmap.
