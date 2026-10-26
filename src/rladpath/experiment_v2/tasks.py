"""Structure-only task qualification for experiment V2.

A task (entry -> target) qualifies when exact minimal-path enumeration is complete, finds at least two route groups
that differ in their dependencies, and the groups differ in modeled risk. The risk measure is the probability that the
defence blocks the operation along the route under the V3 response (state-dependent detection, alert threshold),
so it depends on the locked environment parameters. A second structural gate requires a real branching point inside
the enumerated minimal paths. No DP, RL, planner or sampled outcome is used, and the pair order is a seeded schedule.
"""
from __future__ import annotations

from time import perf_counter

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.evaluation.adsynth_discovery import scheduled_pairs, stable_digest
from rladpath.evaluation.choke_point_targets import entry_eligibility, target_eligibility


def block_probability(actions_on_path, params_by_id, k_alert, alert_threshold) -> float:
    """P(blocked before the goal) when every action succeeds at its first attempt (exact, over alert levels)."""
    distribution = {0: 1.0}
    blocked = 0.0
    last = len(actions_on_path) - 1
    for index, action_id in enumerate(actions_on_path):
        p = params_by_id[action_id]
        next_distribution = {}
        for alert, mass in distribution.items():
            p_detect = min(1.0, p.detection_probability * (1.0 + k_alert * alert))
            for detected, probability in ((True, p_detect), (False, 1.0 - p_detect)):
                if probability <= 0.0:
                    continue
                level = alert + (p.alert_increment if detected else 0)
                if index != last and level >= alert_threshold:
                    blocked += mass * probability
                else:
                    next_distribution[level] = next_distribution.get(level, 0.0) + mass * probability
        distribution = next_distribution
    return blocked


def path_exposure(actions_on_path, params_by_id, env_params) -> dict:
    """Modeled exposure of one action sequence (assumption-level numbers, not measurements)."""
    keep, effort = 1.0, 0.0
    for action_id in actions_on_path:
        p = params_by_id[action_id]
        keep *= (1.0 - p.detection_probability)
        effort += p.effort_cost
    return {'detection': 1.0 - keep, 'effort': effort, 'hops': len(actions_on_path),
            'block': block_probability(actions_on_path, params_by_id, env_params['k_alert'], env_params['alert_threshold'])}


def route_groups(paths, target) -> dict:
    """Group canonical minimal paths by their dependency set (terminal transitions excluded)."""
    groups = {}
    for path in paths:
        keys = frozenset(k for step in path['dependency_steps'] for k in step if k.split('|')[3] != target)
        groups.setdefault(keys, []).append(path)
    return groups


def branching_points(env, paths) -> list:
    """Real decision points inside the enumerated minimal paths.

    A branching point is an intermediate state (reached after at least one action, not the initial entry state, and
    not a goal state) from which at least two different next actions occur among the minimal paths. States are
    identified by what the attacker controls (principals, added memberships, tickets), so different action orders
    that reach the same state are the same point. Uses only the enumerated paths; no DP, planner or RL output.
    """
    nexts = {}
    for path in paths:
        state = env.initial_state()
        actions = path['actions']
        for index, action_id in enumerate(actions):
            if index > 0:  # state after `index` actions; index 0 is the entry state and is excluded
                key = (state.controlled_principals, state.added_memberships, state.obtained_tickets)
                nexts.setdefault(key, set()).add(action_id)
            state = env.transition(state, action_id, index)[0]
    return [{'next_actions': sorted(actions), 'controlled': len(key[0])} for key, actions in nexts.items()
            if len(actions) >= 2]


def screen_pair(graph, actions, params_by_id, entry, target, horizon, limits, min_groups, min_spread, env_params,
                require_branching=True, goal_mode='OBJECT_CONTROL', goal_spec=None):
    env = AttackPathEnv(graph, actions, entry, target, horizon, goal_mode, goal_spec=goal_spec,
                        action_model_version='a3-capabilities-v2')
    if env.is_goal(env.initial_state()):
        return {'decision': 'rejected_entry_at_goal'}
    result = gt.enumerate_minimal_paths(env, limits)
    row = {'status': result['status'], 'minimal_paths': len(result['paths'])}
    if result['status'].startswith('inconclusive'):
        return {**row, 'decision': 'rejected_inconclusive'}
    if result['status'] != 'complete_reachable' or len(result['paths']) < 2:
        return {**row, 'decision': 'rejected_fewer_than_two_paths'}
    groups = route_groups(result['paths'], target)
    row['route_groups'] = len(groups)
    if len(groups) < min_groups:
        return {**row, 'decision': 'rejected_single_route_group'}
    best = [min((path_exposure(p['actions'], params_by_id, env_params) for p in members), key=lambda e: e['block'])
            for members in groups.values()]
    blocks, legacy = [e['block'] for e in best], [e['detection'] for e in best]
    row.update(group_block_min=min(blocks), group_block_max=max(blocks), block_spread=max(blocks) - min(blocks),
               detection_spread_legacy=max(legacy) - min(legacy))
    if row['block_spread'] < min_spread:
        return {**row, 'decision': 'rejected_groups_not_distinct_in_risk'}
    points = branching_points(env, result['paths'])
    row['branching_points'] = len(points)
    row['max_branching_factor'] = max((len(p['next_actions']) for p in points), default=1)
    if require_branching and not points:
        return {**row, 'decision': 'rejected_no_branching_point'}
    return {**row, 'decision': 'qualified'}


def task_id(dataset, entry, target, horizon, goal_mode='OBJECT_CONTROL') -> str:
    return 'v2_' + stable_digest({'dataset': dataset, 'entry': entry, 'target': target, 'horizon': horizon,
                                  'goal_mode': goal_mode})[:14]


GOAL_MODES = ('OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'MEMBERSHIP_REACHED', 'REPLICATION_REACHED', 'TGS_ACQUIRED')


def target_pool(graph, actions, meta, goal_mode) -> list:
    """Eligible targets (same locked eligibility gate) that make sense for the goal mode."""
    acted_on = {a['target'] for a in actions.values()}
    eligible = [n for n, m in meta.items() if m['eligible'] and n in acted_on]
    kind = lambda n: graph.nodes[n].get('type')  # noqa: E731
    if goal_mode == 'OBJECT_CONTROL':
        return sorted(eligible)
    if goal_mode in ('PRIVILEGE_REACHED', 'MEMBERSHIP_REACHED'):
        return sorted(n for n in eligible if kind(n) == 'Group')
    if goal_mode == 'REPLICATION_REACHED':
        replicable = {a['target'] for a in actions.values() if a['type'] == 'DIRECTORY_REPLICATION_ACCESS'}
        return sorted(n for n in eligible if kind(n) == 'Domain' and n in replicable)
    if goal_mode == 'TGS_ACQUIRED':
        roastable = {a['target'] for a in actions.values() if a['type'] in ('KERBEROAST', 'ASREP_ROAST')}
        return sorted(n for n in eligible if n in roastable)
    raise ValueError(f'unsupported goal mode {goal_mode}')


def screen_graph(name, graph, actions, highvalue, params_by_id, cfg, log, wanted, env_params, require_branching=True,
                 goal_mode='OBJECT_CONTROL'):
    """Seeded schedule of pairs; stops when `wanted` entry-disjoint tasks qualify or the budget ends."""
    meta = {n: target_eligibility(n, d, highvalue.get(n, False)) for n, d in graph.nodes(data=True)}
    targets = target_pool(graph, actions, meta, goal_mode)
    pairs, scheduling = scheduled_pairs(graph, actions, targets, [], seed=cfg['selection_seed'],
                                        max_pairs=cfg['max_pairs'], min_distance=1, max_distance=cfg['horizon'])
    names = {n: d.get('name') for n, d in graph.nodes(data=True)}
    qualified, started, entries, per_target = [], perf_counter(), set(), {}
    limits = {'max_states': cfg['screen_max_states'], 'max_seconds': cfg['screen_pair_seconds'],
              'max_raw_paths': cfg['screen_max_states']}
    for index, (entry, target, tier, distance) in enumerate(pairs, 1):
        if perf_counter() - started > cfg['screen_seconds'] or len(qualified) >= wanted:
            break
        if entry in entries or per_target.get(target, 0) >= cfg['max_per_target']:
            continue
        gate = entry_eligibility(graph, entry, highvalue.get(entry, False), target)
        if not gate['eligible']:
            continue
        outcome = screen_pair(graph, actions, params_by_id, entry, target, cfg['horizon'], limits, cfg['min_route_groups'],
                              cfg['min_risk_spread'], env_params, require_branching, goal_mode)
        log.append({'dataset': name, 'goal_mode': goal_mode, 'sequence': index, 'entry': entry, 'target': target,
                    'target_name': names[target], **outcome})
        if outcome['decision'] != 'qualified':
            continue
        entries.add(entry)
        per_target[target] = per_target.get(target, 0) + 1
        qualified.append({'task_id': task_id(name, entry, target, cfg['horizon'], goal_mode), 'dataset': name,
                          'entry': entry, 'target': target, 'entry_name': names[entry], 'target_name': names[target],
                          'target_class': meta[target]['target_security_class'], 'horizon': cfg['horizon'],
                          'goal_mode': goal_mode,
                          **{k: outcome[k] for k in ('minimal_paths', 'route_groups', 'block_spread')}})
    return qualified, {'scheduling': scheduling, 'pairs_scheduled': len(pairs), 'seconds': perf_counter() - started}
