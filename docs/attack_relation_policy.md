# Phase 4B: ADSynth attack relation policy v1.0

This is a local **MVP based on a direct-edge policy**, not a full BloodHound
simulation or proof that a path can be executed. Policy is stored in
[`config/attack_relations_v1.json`](../config/attack_relations_v1.json).
Official documentation was checked on 2026-09-30. No live directory actions,
RL training, cost, risk or detection-probability assignment are performed.

## Why relation names are insufficient

The same name can describe different capabilities on different target objects.
For example, account reset and group membership changes require different
targets. Direction matters as well. Rules match the exact tuple
`(relation, source.node_type, target.node_type)`, not just the relation name.
See SpecterOps' [edge overview](https://bloodhound.specterops.io/resources/edges/overview).

Node types remain `labels[-1]` as loaded in Phase 4A. In this policy,
`principal` explicitly means `User`, `Computer`, `Group` or ADSynth's
`Compromised`. The last is a local modeling allowance; it is not a new
BloodHound schema type. It is accepted as a source principal, but is not silently
converted into `User` when matching target types or selecting start candidates.

## Classification and precedence

Each rule declares source types, target types, classification, rationale and
an official SpecterOps `source_url`. There are no wildcard endpoint rules.
Overlapping combinations and invalid policy fields are rejected at load time.

1. An exact relation-and-endpoint match determines classification.
2. Only `direct` edges are retained.
3. `structural`, `conditional` and explicit `unsupported` rules are excluded.
4. A known relation without an endpoint match is `endpoint_mismatch`.
5. An unknown relation is `unsupported` and never admitted by default.

The four excluded categories partition excluded edges without double counting.
The report lists every endpoint mismatch, including edge ID, original direction,
relation, types and raw properties. It also groups all excluded edges by reason,
relation and endpoint pair. Nothing is reversed or expanded automatically.

## Structural relations and scope permissions

`Contains` describes hierarchy; `GpLink` is ADSynth's spelling of BloodHound's
`GPLink` and connects GPOs to their scope. This MVP excludes both. It does not
implement inheritance, affected-child expansion, policy enforcement or scope
filtering. ADSynth's Domain containment and Container-to-GPO containment are
accepted for structural accounting, not as exact schema parity.

This exclusion is **our MVP choice**: SpecterOps lists Contains and GPLink as
traversable in BloodHound. Do not interpret `structural` as a universal claim
about those relations. Sources: [Contains](https://bloodhound.specterops.io/resources/edges/contains),
[GPLink](https://bloodhound.specterops.io/resources/edges/gp-link),
[traversable edges](https://bloodhound.specterops.io/resources/edges/traversable-edges).

For permission relations in the table below, targets `OU`, `Domain`, `Container`
and `GPO` have explicit **conditional quarantine rules**. Such a row is not a
direct transition to each child account. More context or expansion would be
needed. This includes synthesized `AdminTo -> OU`, `AddMember -> OU` and
`ForceChangePassword -> OU` records: quarantine does not claim those endpoints
are valid BloodHound operations. Unknown source types still cause endpoint
mismatches. `MemberOf` and `HasSession` are not granted scope exceptions.
Sources for object-dependent rights:
[GenericAll](https://bloodhound.specterops.io/resources/edges/generic-all),
[GenericWrite](https://bloodhound.specterops.io/resources/edges/generic-write),
[WriteDacl](https://bloodhound.specterops.io/resources/edges/write-dacl).

## Direct rules and official sources

These are the requested local MVP endpoint allowances, not a verbatim copy of
every current BloodHound edge schema. A `direct` label means admission to this
graph projection; operational prerequisites are not verified.

| Relation / official source | MVP endpoints | Interpretation or limitation |
| --- | --- | --- |
| [MemberOf](https://bloodhound.specterops.io/resources/edges/member-of) | principal -> Group | Group privilege inheritance; retain nested groups and self-loops. |
| [AdminTo](https://bloodhound.specterops.io/resources/edges/admin-to) | principal -> Computer | Local administrative capability. |
| [CanRDP](https://bloodhound.specterops.io/resources/edges/can-rdp) | principal -> Computer | Interactive access does not imply administrator execution. |
| [CanPSRemote](https://bloodhound.specterops.io/resources/edges/can-ps-remote) | principal -> Computer | Remote session access does not guarantee privileged execution. |
| [ExecuteDCOM](https://bloodhound.specterops.io/resources/edges/execute-dcom) | principal -> Computer | Execution depends on host and COM prerequisites. |
| [SQLAdmin](https://bloodhound.specterops.io/resources/edges/sql-admin) | principal -> Computer | Service account and SQL instance conditions are abstracted. |
| [ReadLAPSPassword](https://bloodhound.specterops.io/resources/edges/read-laps-password) | principal -> Computer | LAPS availability, expiration and decryption conditions are abstracted. |
| [AllowedToAct](https://bloodhound.specterops.io/resources/edges/allowed-to-act) | principal -> Computer | Resource-based constrained delegation; SPN and user restrictions are not checked. |
| [AllowedToDelegate](https://bloodhound.specterops.io/resources/edges/allowed-to-delegate) | principal -> Computer | Constrained delegation; service and protected-user restrictions are not checked. |
| [HasSession](https://bloodhound.specterops.io/resources/edges/has-session) | Computer -> User only | Host control and usable session material are assumed, not established. |
| [GenericAll](https://bloodhound.specterops.io/resources/edges/generic-all) | principal -> User/Group/Computer | Object control abstracted into a transition. |
| [GenericWrite](https://bloodhound.specterops.io/resources/edges/generic-write) | principal -> User/Group/Computer | Attribute-dependent account or membership capability. |
| [WriteDacl](https://bloodhound.specterops.io/resources/edges/write-dacl) | principal -> User/Group/Computer | Permission changes abstracted into a transition. |
| [WriteOwner](https://bloodhound.specterops.io/resources/edges/write-owner) | principal -> User/Group/Computer | Owner restrictions and effective permission changes are not checked. |
| [Owns](https://bloodhound.specterops.io/resources/edges/owns) | principal -> User/Group/Computer | Ownership-based permission changes are abstracted. |
| [AllExtendedRights](https://bloodhound.specterops.io/resources/edges/all-extended-rights) | principal -> User/Group/Computer | Effects depend on target; Group is a requested MVP allowance, not a documented generic group takeover guarantee. |
| [ForceChangePassword](https://bloodhound.specterops.io/resources/edges/force-change-password) | principal -> User | Password reset; no direct transition to a scope object. |
| [AddMember](https://bloodhound.specterops.io/resources/edges/add-member) | principal -> Group | Group membership modification. |
| [AddSelf](https://bloodhound.specterops.io/resources/edges/add-self) | principal -> Group | Self-membership modification. |

## HasSession direction and state limitations

SpecterOps documents `Computer -> User`. A reversed ADSynth `User -> Computer`
record is reported as `endpoint_mismatch`; the builder never flips it. Sessions
may expire and may not expose usable credentials. Host access through CanRDP or
CanPSRemote is not necessarily sufficient to use a session transition. The MVP
has no state tracking for these prerequisites, so combinations of retained edges
can overestimate feasibility. See [HasSession](https://bloodhound.specterops.io/resources/edges/has-session).

## Replication permissions require composition

`GetChanges` and `GetChangesAll` are conditional, including when both appear in
the same input. Neither is independently treated as DCSync. BloodHound can derive
a DCSync transition by combining appropriate rights; that post-processing is not
implemented here. Their documented target is Domain; the other scope-target
quarantine rules only ensure exclusion, not validity on those other scopes.
Sources: [GetChanges](https://bloodhound.specterops.io/resources/edges/get-changes),
[GetChangesAll](https://bloodhound.specterops.io/resources/edges/get-changes-all),
[edge composition](https://bloodhound.specterops.io/resources/edges/traversable-edges).

## Graph integrity and report definitions

- `build_attack_graph(full_graph, policy)` returns a new `MultiDiGraph`. It
  deep-copies attributes, keeps node IDs and edge keys, and preserves direction,
  parallel edges and self-loops. Source `properties` are also exposed as
  `raw_properties`; an existing `raw_properties` value is preserved. No synthetic
  cost, risk or detection probability is added.
- Retained edges receive `policy_classification="direct"` and
  `policy_rule_version="1.0"`. `validate_attack_graph(attack_graph, full_graph,
  policy)` checks exact edge/node sets, source attributes and policy metadata.
- Only endpoints of retained edges and Domain Admin targets remain. A target is
  a Group with string `objectid` ending exactly in `-512`; no fixed ID or name is
  used. Unusual target names warn. Missing targets raise `ValueError`.
- Reachability is the union of directed ancestors of all targets. Counts exclude
  targets unless explicitly labeled as including them.
- Candidate counts use the **full graph**, so pruned users are still counted as
  not reaching a target. Phase 4A semantics are retained: `node_type == "User"`,
  `enabled is True`, `owned is not True`; low-privilege additionally requires
  `highvalue is not True` and `admincount is not True`. Missing flags are not
  proof of low privilege. List-valued `enabled` is never coerced to bool.
- Candidate IDs use numeric ordering for digit strings and lexical ordering for
  other IDs. BFS explores sorted neighbors and chooses the lexical minimum edge
  key for parallel edges. At most 10 starts are sampled; each path goes to the
  nearest target by **edge count**, not by cost or risk. JSON is deterministic for
  the same inputs and CLI paths and contains dataset/policy SHA-256 hashes.

Removing structural/conditional edges can underestimate reachability; treating
retained relations as unconditional transitions can overestimate executability.
No complete BloodHound equivalence is claimed, and this phase does not modify
ADPathEnv, Q-learning or raw ADSynth files.
