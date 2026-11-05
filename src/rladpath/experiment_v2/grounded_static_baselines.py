"""Baselines of reward_profile_rigaki_goel_v1, on the same GroundedEnv (same graph, manifest, horizon, reward, terminals).

* Dijkstra (main): static maximum-success path. Weight w(e) = -ln ps(e) from the manifest, planned ONCE from the initial
  state by `static_baselines.plan_static_path` (unchanged: successors by successor_ad, sorted actions, strict improvement,
  first goal popped, horizon through remaining_steps), never re-planned. Evaluated exactly by
  grounded_exact_eval_v2.static_path_evaluate: on_break 'stop' (main: a failed path edge is masked, the path aborts) and
  'fallback' (secondary, smallest legal id; reported separately). Knows: graph, ps of every edge; not pf/pd separately,
  not the failure state after planning.
* Greedy: `static_baselines.greedy_chooser` unchanged (registered definition): among the actions the goal-reachability filter
  offers, highest ps; ties -> smallest id. Knows: ps of the offered edges, graph reachability within the remaining steps.
"""
from __future__ import annotations

import math

from rladpath.env.grounded_exact_eval_v2 import check_env
from rladpath.env.reward_reference_fast_eval import FastGoalFilter
from rladpath.experiment_v2 import static_baselines as sb


def max_success_weight(env):
    return lambda action_id: -math.log(env.get_action_params(action_id).success_probability)


def plan_max_success_path(env, deadline=None, expected_manifest_sha256=None):
    check_env(env, expected_manifest_sha256)
    return sb.plan_static_path(env, max_success_weight(env), deadline=deadline)


def goal_filter(env):
    return FastGoalFilter(env)


def greedy_chooser(env, expected_manifest_sha256=None):
    check_env(env, expected_manifest_sha256)
    return sb.greedy_chooser(env, goal_filter(env))
