# Future algorithm interfaces — design only

Implemented algorithms remain BFS and tabular Q-learning R1. No Dijkstra,
R2/R3, Gymnasium or ADSynth benchmark result is created by this document.

## Shared transition and goal protocol

All search/learning implementations consume the same graph/action version,
`available_actions(state)`, pure `transition(state, action_id, step_count)` and
`is_goal(state)`. State stores directly controlled nodes; effective membership
closure is derived. Algorithms must honor max_steps and distinguish terminated
from truncated. Results carry algorithm/version, input/config digests, goal mode,
source/target IDs, ordered action IDs, success/termination and applicable metrics.

## Weighted model contract

Define an immutable `ActionCostModel(version, units, action_costs,
modeled_detection_risk, aggregation_rule)` before implementing Dijkstra/R2/R3.
Action costs must be finite and nonnegative for Dijkstra. Costs attach to modeled
actions/state transitions, not arbitrary graph edges or MemberOf. Non-additive
risk requires an explicit state augmentation or a different search formulation.

Dijkstra minimizes exactly the cost specified by this shared model; RL rewards,
UI metrics and reports must reference the same units/configuration version. State
nodes in the search are controlled-state sets, rather than bare AD object IDs.
R2: terminal goal reward and step/action cost; R3 adds modeled detection risk.
Specify whether cost is charged on terminal steps and verify identical path
scoring across algorithms. Do not claim risk is measured IDS/EDR behavior.

Future config shape (null values must be supplied/validated before execution):

```yaml
status: design_only
reward_configuration_version: REQUIRED
R1:
  goal_reward: 100
  step_penalty: -1
  dead_end_penalty: -10
  invalid_action_penalty: -5
R2:
  goal_reward: null
  step_penalty: null
  action_costs: null
R3:
  goal_reward: null
  step_penalty: null
  action_costs: null
  modeled_detection_risk: null
```

R1 above describes the current mutually exclusive reward precedence. It is not a
change to the implemented constants. Future profile loading rejects incomplete
configuration and records the full configuration and version in every experiment.

## Gymnasium migration boundary

Plan a tested wrapper/subclass exposing `gymnasium.Env`, action_space,
observation_space, reset(seed=...), step(), terminated/truncated and documented
action masks. Decide how a variable action catalog and controlled-state set map
to spaces, preserving ID mapping and pure core semantics. Test seeding/reset,
illegal action behavior, masks and library environment checks. Current
AttackPathEnv remains a custom environment, not Gymnasium-compliant.

## ADSynth/large graph experiment gate

Create a dataset adapter preserving identifiers, provenance, integrity and the
same capability semantics. Review the adapter against declared fixtures before
training. Measure graph import/runtime memory, actions, reachable controlled-state
growth, Q-table entries, training/evaluation time and peak memory with declared
hardware/software and multiple seeds. Add resource budgets and a state-space
growth stop condition; sparse Q storage alone does not prevent exponential growth.

Define a train/validation split meaningful to the task (e.g. disjoint scenarios,
entry-target pairs or independently generated graphs), rather than treating repeated
episodes on one known graph as generalization. Use BFS/Dijkstra reference coverage
within measured resource limits; report censored/timeout cases separately.

React already provides relation/type filters, path-only view, labels at hover/
selection/path/zoom, lazy graph module and a 500-node rendering limit. Server-side
pagination/neighborhood expansion and memory metrics are future work. The current
rendering limit is not an ADSynth scalability benchmark.

## Choke points and remediation gate

Require a meaningful path set, versioned sampling policy and affected source-target
pairs before ranking. Report path frequency, justified centrality, removal impact,
reachability reduction and high-value target impact; never call frequency attack
success probability. Simulations clone graph, apply a versioned change set,
rebuild the action catalog, rerun the unchanged seed/config suite and compare
before/after. Test that source graph/data bytes never change. A security posture
score waits for a defined versioned formula and sensitivity tests.
