# T1 — R1 time-limit and state contract

Approved direction: **finite-horizon task**, preserving R1, the controlled-set
Q-key, action catalog and golden artifact schemas. Implementation date:
2026-10-15 (Asia/Bangkok). This is a custom environment contract, not a claim
of Gymnasium compliance.

## Episode horizon and completion

`--max-steps H` (default 100) sets the task horizon. Every attempted action,
including an invalid action, consumes one step. Default training, greedy
evaluation and BFS use the same H. Reaching the goal exactly at H succeeds.

For a transition from elapsed count t:

- Goal reached or no available action after the transition: `terminated=true`.
- Otherwise, if t+1 >= H: `truncated=true`.
- Otherwise both flags are false.

Goal and dead end take precedence over budget exhaustion. The flags are mutually
exclusive. Return ends at either flag. Here `truncated` denotes exhaustion of the
finite task budget, not just interruption of data collection for a continuing task.

`step()` rejects another action after goal, dead end or budget exhaustion, with
no state/count/history mutation. A reset that already reaches goal or has no
available action is also complete. `reset()` begins a new episode.

The pure `transition(state, action_id, elapsed_steps)` applies completion to its
supplied state/time, without a mutable done latch. It may replay an earlier
nonterminal state even when the live environment is currently complete. This
preserves BFS/greedy evaluation independence from mutable training state.

## Reward, Bellman target and recorded return

R1 precedence remains unchanged:

| Condition | Reward |
|---|---:|
| Invalid action | -5 |
| Valid action reaches goal | +100 |
| Valid action leaves no available action without reaching goal | -10 |
| Other valid action, including the last active budget step | -1 |

No additional timeout penalty is added. With alpha learning rate and gamma
discount, update Q(s,a) toward:

```text
y = r                                      if terminated OR truncated
y = r + gamma * max_legal_a' Q(next_s, a')  otherwise
Q(s,a) = Q(s,a) + alpha * (y - Q(s,a))
```

At alpha=1, gamma=.9, reward=-1 and successor Q=20, an ordinary transition
updates to 17; a task-budget cutoff updates to -1. A goal updates to 100 even
if successor-state entries are nonzero. A dead-end terminal updates to -10;
unavailable-action Q entries must never contribute to a legal-action maximum.

The training objective is discounted R1. Existing `episode_return` and
`total_reward` artifacts store the **undiscounted sum** of observed rewards.
For a two-action successful path, that sum is 99. Its discounted return at
gamma=.9 is 89. These quantities are not interchangeable.

Compatibility conventions at reset remain:

- Already at goal: success=true, length=0, recorded return=0, no Q-update.
- Initial dead end: success=false, length=0, recorded return=-10, no Q-update.

The initial-dead-end return is an explicit existing convention, rather than an
action reward from a transition that did not occur.

## State sufficiency and its limits

State C contains **directly controlled** node IDs. Effective privileges are
MemberOf closure over a fixed graph; closure does not add direct control or
consume action steps. The unchanged Q-key is `(frozenset(C), stable_action_id)`.

For one fixed nonempty entry, fixed graph/catalog/goal/H and valid actions only:

1. C at reset has size 1.
2. A valid action targets a node outside C and adds exactly that node.
3. No action removes controlled nodes.
4. Therefore after t valid actions: `t = len(C)-1`.
5. Remaining budget is `H-(len(C)-1)`.

Consequently, histories with the same C have the same elapsed time, effective
privileges, available actions and future transition rules. The production
trainer selects from available actions and stays within this invariant. This
justifies retaining the current encoding for the supported learner; it is not
a universal proof for arbitrary environment histories.

An invalid action leaves C unchanged while incrementing t. Thus identical C can
occur at different remaining budgets through the public environment API. The
pure transition requires the actual elapsed_steps; callers must not infer it
from C after invalid actions. No training from arbitrary resumed invalid-action
histories is claimed by this contract.

Revisit state augmentation/model compatibility before supporting stochastic
no-op actions, variable durations, control loss, arbitrary resumed states or
shared policies across different horizons/goals. No migration is introduced by T1.

## Evaluation and BFS interpretation

Default greedy evaluation uses epsilon=0 and the same H as training/BFS. It does
not mutate Q, training RNG, epsilon or the live environment. BFS remains a
bounded shortest-action-count reference with identical goal/transition rules.
`optimal_against_bfs` keeps its existing action-length meaning.

`evaluate(max_steps=h)` with h < H explicitly requests a shorter observation.
Its `max_steps` termination reason and recorded reward describe that shortened
rollout; failure to reach goal within h does not prove unreachability within H.
It does not change the trained task horizon, model or BFS reference. Default
pipeline comparisons use H, not such an override.

## Test-first verification and scope

`tests/test_t1_time_state_contract.py` verifies the production trainer/transition:
nonzero successor Q, alpha=1/.25 updates, all completion boundaries, invalid
actions, initial completion conventions, reset recovery, pure replay, valid
history/state invariants, fixed-horizon train/eval/BFS agreement, and discounted
versus recorded returns. Fixtures are in-memory synthetic tests; no dataset is
added or modified.

Before the fix, three tests failed: post-dead-end `step`, post-dead-end pure
transition, and step from an initial dead end. The runtime fix adds the missing
no-available-actions guard and reuses the checked action list. The existing
finite-horizon Q-update formula needs no change.

T1 does not establish policy choice learning or convergence. That requires T2's
controlled branching experiments. Failure artifact persistence, cost profiles,
Dijkstra, benchmarking, API, UI and remediation remain separate tasks.

See [T1_WALKTHROUGH.md](T1_WALKTHROUGH.md) for the exact red/green regression
evidence and source/dataset integrity checks from this implementation.
