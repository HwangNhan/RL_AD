"""Adaptive-opportunity gate for V2.1 task selection.

A task has adaptive value only when the optimal action depends on what the attacker has observed, and that
dependence is worth something against a static plan. Everything here is exact (enumeration of minimal paths, finite
horizon DP of the V3 MDP, exact expectation of the static Dijkstra plan, exact occupancy of the optimal policy). No
Q-table, Q-learning result or sampled return is read, and tasks are never chosen by who wins.

Switch types (a switch is a pair of decision states with the same attacker-controlled AD state):
* alert_switch            both optimal actions are legal in both states, failed actions are equal, the alert differs;
* failure_value_switch    both optimal actions are legal in both states, the failed actions differ;
* failure_recovery_switch the optimal action of one state is no longer legal in the other because it failed
                          (non-retryable), so the optimal policy has to move to another route.
Primary eligibility needs an alert or failure-value switch; recovery-only tasks are secondary.
"""
from __future__ import annotations

from time import perf_counter

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2.context import build_env
from rladpath.experiment_v2.policies import TooLarge, static_dijkstra_path
from rladpath.experiment_v2.tasks import branching_points, route_groups
from rladpath.planning import replay

MIN_ROUTE_GROUPS = 2
MIN_REGRET = 0.1              # expected-return units; removes numerical ties
MIN_ADAPTIVE_VALUE_GAP = 1.0  # V_DP(s0) - V_static_dijkstra(s0), exact
MIN_SWITCH_DEPTH = 1          # the switch happens after at least one action
MIN_SWITCH_WITNESS_PATH_LENGTH = 4
PRIMARY_TYPES = ('alert_switch', 'failure_value_switch')

AUDIT_FIELDS = ('task_id', 'dataset_id', 'entry', 'target', 'minimal_paths', 'route_groups', 'branching_states',
                'reachable_alert_levels', 'policy_switch_states', 'actions_selected_by_dp', 'internal_candidates',
                'dp_expected_return', 'static_dijkstra_expected_return', 'adaptive_value_gap', 'switch_type',
                'switch_depth', 'switch_witness_length', 'switch_state_occupancy', 'both_actions_legal',
                'eligible_primary', 'eligible_secondary', 'rejection_reason')

GATE_PARAMETERS = {'min_route_groups': MIN_ROUTE_GROUPS, 'min_regret': MIN_REGRET,
                   'min_adaptive_value_gap': MIN_ADAPTIVE_VALUE_GAP, 'min_switch_depth': MIN_SWITCH_DEPTH,
                   'min_switch_witness_path_length': MIN_SWITCH_WITNESS_PATH_LENGTH}


def solve_with_action_values(env, max_states=300000, deadline=None):
    """Exact backward induction that keeps the value of every legal action in every reachable decision state."""
    memo, table = {}, {}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        if len(memo) >= max_states:
            raise TooLarge(f'more than {max_states} states')
        if deadline is not None and len(memo) % 256 == 0 and perf_counter() > deadline:
            raise TooLarge('deadline reached while solving the exact DP')
        values = {}
        for action_id in sorted(env.legal_actions(state)):
            total = 0.0
            for probability, success, detected in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                nxt, reward, done, _ = env.outcome(state, action_id, success, detected)
                total += probability * (reward + (0.0 if done else value(nxt)))
            values[action_id] = total
        if values:
            best = max(values.values())
            best_action = next(a for a in sorted(values) if values[a] == best)  # same tie-break as policies.exact_dp
        else:
            best, best_action = env.abandon(state)[0], None
        memo[key] = best
        table[key] = {'best': best_action, 'value': best, 'values': values}
        return best

    value(env.initial_state())
    return table


def optimal_occupancy(env, table):
    """Exact probability that the optimal DP policy visits each decision state (acyclic: every action costs a step)."""
    layers = {env.max_steps: {}}
    start = env.initial_state()
    layers[env.max_steps][env.decision_key(start)] = (start, 1.0)
    occupancy = {}
    for remaining in range(env.max_steps, -1, -1):
        for key, (state, mass) in layers.get(remaining, {}).items():
            occupancy[key] = occupancy.get(key, 0.0) + mass
            action_id = table[key]['best']
            if action_id is None:
                continue
            for probability, success, detected in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action_id, success, detected)
                if done:
                    continue
                layer = layers.setdefault(nxt.ad_state.remaining_steps, {})
                nkey = env.decision_key(nxt)
                previous = layer.get(nkey, (nxt, 0.0))[1]
                layer[nkey] = (nxt, previous + mass * probability)
    return occupancy


def static_path_value(env, path):
    """Exact expected return of a precomputed action list under StaticPath semantics (retry retryable, stop otherwise)."""
    memo = {}

    def value(state, index, stopped):
        action_id = path[index] if (not stopped and path and index < len(path)) else None
        if action_id is None or action_id not in env.legal_actions(state):
            return env.abandon(state)[0]
        key = (env.decision_key(state), index)
        if key in memo:
            return memo[key]
        total = 0.0
        for probability, success, detected in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, _ = env.outcome(state, action_id, success, detected)
            if success:
                follow = 0.0 if done else value(nxt, index + 1, False)
            else:
                follow = 0.0 if done else value(nxt, index, not env.get_action_params(action_id).retryable)
            total += probability * (reward + follow)
        memo[key] = total
        return total

    return value(env.initial_state(), 0, not path)


def _ad_identity(ad_key):
    return ad_key[1:]  # controlled, memberships, tickets (without remaining steps)


def policy_switch_states(table, min_regret=MIN_REGRET, occupancy=None, horizon=None):
    """All switches. `occupancy` (decision key -> probability under the optimal policy) adds exercised probability."""
    groups, by_identity = {}, {}
    for key, row in table.items():
        if row['best'] is None:
            continue
        ad_key, alert, failed = key
        groups.setdefault(ad_key, []).append((key, alert, failed, row))
        by_identity.setdefault(_ad_identity(ad_key), []).append((key, alert, failed, row))

    def occ(key):
        return None if occupancy is None else occupancy.get(key, 0.0)

    def depth(key):
        return None if horizon is None else horizon - key[0][0]

    switches = []
    for members in groups.values():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                (ka, alert_a, failed_a, a), (kb, alert_b, failed_b, b) = members[i], members[j]
                if a['best'] == b['best'] or (alert_a, failed_a) == (alert_b, failed_b):
                    continue
                if a['best'] not in b['values'] or b['best'] not in a['values']:
                    continue  # the other optimum is not legal there: handled as a recovery switch below
                regret = min(a['value'] - a['values'][b['best']], b['value'] - b['values'][a['best']])
                if regret < min_regret:
                    continue
                kind = 'alert_switch' if (failed_a == failed_b) else 'failure_value_switch'
                switches.append({'type': kind, 'both_actions_legal': True, 'regret': regret,
                                 'remaining_steps': ka[0][0], 'ad_identity': _ad_identity(ka[0]),
                                 'alert_also_differs': alert_a != alert_b,
                                 'states': [{'alert': alert_a, 'failed': list(failed_a), 'action': a['best'], 'occupancy': occ(ka)},
                                            {'alert': alert_b, 'failed': list(failed_b), 'action': b['best'], 'occupancy': occ(kb)}],
                                 'occupancy': None if occupancy is None else min(occ(ka), occ(kb)),
                                 'depth': None if horizon is None else min(depth(ka), depth(kb))})
    for members in by_identity.values():
        for ka, alert_a, failed_a, a in members:
            for kb, alert_b, failed_b, b in members:
                if ka == kb or not failed_b or a['best'] not in failed_b or b['best'] == a['best']:
                    continue
                if a['best'] in b['values']:
                    continue
                switches.append({'type': 'failure_recovery_switch', 'both_actions_legal': False, 'regret': None,
                                 'remaining_steps': kb[0][0], 'ad_identity': _ad_identity(ka[0]),
                                 'alert_also_differs': alert_a != alert_b,
                                 'states': [{'alert': alert_a, 'failed': list(failed_a), 'action': a['best'], 'occupancy': occ(ka)},
                                            {'alert': alert_b, 'failed': list(failed_b), 'action': b['best'], 'occupancy': occ(kb)}],
                                 'occupancy': None if occupancy is None else min(occ(ka), occ(kb)),
                                 'depth': None if horizon is None else min(depth(ka), depth(kb))})
    return sorted(switches, key=lambda s: (-(s['regret'] if s['regret'] is not None else -1.0), s['type']))


def witness_length(plain, paths, ad_identity):
    """Longest enumerated minimal path (replay-valid) whose prefix reaches the switch's AD state at depth >= 1."""
    best = 0
    for path in paths:
        state = plain.initial_state()
        for index, action_id in enumerate(path['actions']):
            state = plain.transition(state, action_id, index)[0]
            identity = (tuple(sorted(state.controlled_principals)), tuple(sorted(state.added_memberships)),
                        tuple(sorted(state.obtained_tickets)))
            if identity == tuple(ad_identity):
                best = max(best, len(path['actions']))
                break
    return best


def evaluate_task(cfg, table, graph, actions, task, dataset_id, limits=None, min_regret=MIN_REGRET, deadline_seconds=120):
    """Audit row for one task. Uses the same dependency slice as the benchmark for enumeration and for the MDP."""
    row = {k: None for k in AUDIT_FIELDS}
    row.update(task_id=task.get('task_id'), dataset_id=dataset_id, entry=task['entry'], target=task['target'],
               eligible_primary=False, eligible_secondary=False)
    failed = []
    env_v3 = build_env(cfg, table, graph, actions, task)
    mode = task.get('goal_mode', 'OBJECT_CONTROL')
    plain = AttackPathEnv(graph, env_v3.actions_dict, task['entry'], task['target'], task['horizon'], mode,
                          action_model_version='a3-capabilities-v2')
    limits = limits or {'max_states': 30000, 'max_seconds': 30, 'max_raw_paths': 30000}
    result = gt.enumerate_minimal_paths(plain, limits)
    row['enumeration_status'] = result['status']
    if result['status'] != 'complete_reachable':
        row['rejection_reason'] = f"enumeration_{result['status']}"
        return row
    paths = result['paths']
    groups = route_groups(paths, task['target'])
    points = branching_points(plain, paths)
    row.update(minimal_paths=len(paths), route_groups=len(groups), branching_states=len(points),
               minimum_path_length=min(len(p['actions']) for p in paths),
               maximum_path_length=max(len(p['actions']) for p in paths))
    replays_ok = all(replay(plain, p['actions'])['success'] for p in paths)
    candidates = [r for r in gt._candidate_rows(paths, task['target'])
                  if r['scope'] == gt.INTERNAL and r['identity']['source'] != task['entry']]
    row['internal_candidates'] = len(candidates)
    row['negative_candidates'] = sum(1 for r in candidates if r['coverage'] < 1.0)
    if len(groups) < MIN_ROUTE_GROUPS:
        failed.append('fewer_than_2_route_groups')
    if not points:
        failed.append('no_shared_branching_state')
    if not candidates:
        failed.append('no_internal_non_entry_non_terminal_candidate')
    if not replays_ok:
        failed.append('witness_replay_failed')
    try:
        dp = solve_with_action_values(env_v3, deadline=perf_counter() + deadline_seconds)
    except TooLarge as error:
        row['rejection_reason'] = 'dp_too_large: ' + str(error)
        return row
    occupancy = optimal_occupancy(env_v3, dp)
    static = static_dijkstra_path(env_v3)
    static_value = static_path_value(env_v3, static.get('path') if static.get('status') == 'found' else None)
    dp_value = dp[env_v3.decision_key(env_v3.initial_state())]['value']
    gap = dp_value - static_value
    switches = policy_switch_states(dp, min_regret, occupancy, env_v3.max_steps)
    for switch in switches:
        switch['witness_length'] = witness_length(plain, paths, switch['ad_identity'])
        switch['valid'] = (switch['occupancy'] > 0 and switch['depth'] >= MIN_SWITCH_DEPTH
                           and switch['witness_length'] >= MIN_SWITCH_WITNESS_PATH_LENGTH)
        switch['ad_identity'] = [len(part) for part in switch['ad_identity']]  # sizes only, keeps the audit readable
    valid = [s for s in switches if s['valid']]
    primary = [s for s in valid if s['type'] in PRIMARY_TYPES]
    secondary = [s for s in valid if s['type'] == 'failure_recovery_switch']
    shown = (primary or secondary or switches or [None])[0]
    row.update(dp_expected_return=dp_value, static_dijkstra_expected_return=static_value, adaptive_value_gap=gap,
               reachable_alert_levels=sorted({key[1] for key in dp}), policy_switch_states=len(switches),
               valid_primary_switches=len(primary), valid_secondary_switches=len(secondary),
               actions_selected_by_dp=len({r['best'] for r in dp.values() if r['best'] is not None}),
               decision_states=len(dp), min_regret=min_regret, switch_examples=switches[:3])
    if shown:
        row.update(switch_type=shown['type'], switch_depth=shown['depth'], switch_witness_length=shown['witness_length'],
                   switch_state_occupancy=shown['occupancy'], both_actions_legal=shown['both_actions_legal'])
    if gap < MIN_ADAPTIVE_VALUE_GAP:
        failed.append(f'adaptive_value_gap_{gap:.3f}_below_{MIN_ADAPTIVE_VALUE_GAP}')
    if not switches:
        failed.append('dp_action_never_changes_with_alert_or_failure')
    elif not valid:
        failed.append('no_switch_with_occupancy_depth_and_witness')
    elif not primary and not secondary:
        failed.append('no_usable_switch')
    row['failed_checks'] = failed
    row['eligible_primary'] = not failed and bool(primary)
    row['eligible_secondary'] = not failed and not primary and bool(secondary)
    row['rejection_reason'] = None if (row['eligible_primary'] or row['eligible_secondary']) else '; '.join(failed)
    return row
