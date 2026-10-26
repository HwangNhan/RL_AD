# Choke-point ground-truth contract (v1)

Status: contract and red tests only. No labels have been generated, and no test task has been run.
Machine-readable form: [configs/evaluation/choke_point_ground_truth_contract.yaml](../configs/evaluation/choke_point_ground_truth_contract.yaml).

## Scope

The project predicts and ranks choke points on Active Directory attack paths. It does not recommend or execute any change on a real directory. Removing a dependency on a graph clone is a counterfactual check of a prediction, not a remediation step.

## Independence

Labels come only from exact action-state enumeration in the original environment. BFS, Dijkstra and Q-learning outputs are never a label source. Every removal runs on a clone, so the source graph never changes.

## Candidate identity

| Field | Rule |
|---|---|
| `kind` | `permission_dependency`, `observed_relation` or `capability_dependency` |
| `source`, `target` | Stable object identifiers (SID or `DOMAIN-SID`), not display names |
| `relation` | Normalized relation, for example `ACLCapability`, `MemberOf`, `DCSyncCapability` |
| `capability` | Optional, for example `AddMember` |
| `object_type`, `property_guid` | Optional |

The primary metric uses `permission_dependency` only. The other kinds form separate secondary levels. Nodes, relations and capabilities are never mixed in one Top-K, and nodes are display-only.

## Successful path set

For each task with entry, target, goal, horizon and action model locked:

1. Enumerate every minimal successful action path within the horizon (no proper subsequence also succeeds).
2. Require the enumeration to finish. Time limit, state budget, an unfinished state space or a replay failure make the task `inconclusive`.
3. Replay every path in the original environment.

## Labels

**Hard choke point.** A candidate that satisfies all of these:

- the task is reachable before removal;
- the candidate appears in every successful path;
- the task is unreachable after the candidate is removed on a clone;
- the search is complete both before and after removal.

**High-impact dependency.** A secondary label for a candidate that is not a hard choke point but has path coverage at least 0.8000 and cuts the number of successful paths by at least 50%. It is not used for Precision@K or Recall@K.

## Scopes

| Scope | Content | Role |
|---|---|---|
| `internal_dependency` | Everything except the target node and the terminal transition into the target | Primary |
| `all_dependency` | Everything | Secondary |

The terminal transition is on every path, so counting it would make hard choke points trivial. An official task needs at least one hard internal dependency.

## Inconclusive tasks

An `inconclusive` task is excluded from the Precision, Recall and Hit denominators and is reported separately with its reason. A task with no ground-truth role carries `not_applicable`.

## Comparison scorer

Q-learning, BFS and Dijkstra each produce a set of paths, and one shared scorer ranks candidates from those paths. Shared inputs: graph, entry, target, horizon, action model, Top-K, ground truth, maximum number of paths and replay contract.

- Features: coverage, visit frequency, centrality.
- Initial weights 0.60, 0.25 and 0.15 are proposals. They may be tuned on train and development only, then frozen before the test tasks.
- The Q-value margin is an RL diagnostic and is not part of the comparison score.
- A method that supplies a single path reports `evidence_scope = single_path`.

## Acceptance criteria

These are criteria for the project, not achieved results. Nothing has been measured yet.

| Metric | Criterion |
|---|---|
| Replay validity | 100% |
| Hit@3 | at least 90% |
| Mean Precision@3 | at least 80% |
| Median rank of ground truth | at most 2 |
| Seed stability | at least 90% |

## A3 Real V2 labels

- **ACL replication.** The reference internal dependency is `AddMember` from `nhan2.user` to `GG_A3_ACL_Target`. The membership link to `GG_RLAD_Replication` and the replication capability are stored as evidence. The claim is limited to a modeled replication-capable state. No replication or DCSync was executed.
- **Kerberoast.** `choke_point_ground_truth_status = not_applicable` and `validation_role = action_and_event_corroboration`. Event 4769 shows a successful TGS request. It does not show credential recovery or privilege escalation.

## Implementation interface expected by the red tests

Module `rladpath.evaluation.choke_point_ground_truth`:

- `candidate_identity(kind, source, target, relation, capability=None, object_type=None, property_guid=None)` returns a normalized dict with a stable `key`.
- `label_task(env, max_states, max_seconds)` returns `ground_truth_status`, `reachable_before`, `successful_path_count`, `replay_all_passed`, and `candidates` (each with `identity`, `scope`, `coverage`, `label`).
