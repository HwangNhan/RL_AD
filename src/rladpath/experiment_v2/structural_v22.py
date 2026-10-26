"""Gate for the structural-extension templates (t4-t6). Exact only: enumeration, DP, static values and counterfactual labels.
No Q-learning result is read."""
from __future__ import annotations

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import v22
from rladpath.experiment_v2.tasks import branching_points, route_groups

KNOWN_CLUSTERS = {'05445c505e48', 'c0affcdcb780', '8a3d1150facd'}   # t1, t2, t3 (outputs/v2_2/dev/20261024T090427Z)
MIN_SWITCH_OCCUPANCY = 0.05
MIN_ROUTE_MASS = 0.05
GATE = {'min_witness': 6, 'min_gap': 1.0, 'min_alert_switch_occupancy': MIN_SWITCH_OCCUPANCY, 'min_hard_internal_choke': 1,
        'min_negative_candidates': 2, 'min_routes': {'t4_three_routes': 3, 't6_nested_switch': 3},
        'min_branch_depth': {'t5_late_branch': 3}, 'min_decision_states': {'t6_nested_switch': 2},
        'min_routes_with_optimal_mass': {'t4_three_routes': 2, 't6_nested_switch': 2}}


def optimal_route_masses(env, dp):
    """Probability that the optimal policy completes the goal through each sequence of successful actions."""
    memo = {}

    def routes(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        action_id = dp[key]['best']
        out = {}
        if action_id is not None:
            for probability, success, detected in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                nxt, _, done, info = env.outcome(state, action_id, success, detected)
                head = (action_id,) if success else ()
                if done:
                    if info['is_goal']:
                        out[head] = out.get(head, 0.0) + probability
                else:
                    for tail, mass in routes(nxt).items():
                        out[head + tail] = out.get(head + tail, 0.0) + probability * mass
        memo[key] = out
        return out

    return routes(env.initial_state())


def audit_extension_task(cfg, table, p_max, graph, actions, task, dataset_id):
    row = v22.audit_task22(cfg, table, p_max, graph, actions, task, dataset_id)
    env = v22.make_env22(cfg, table, p_max, graph, actions, task)
    mode = task.get('goal_mode', 'OBJECT_CONTROL')
    plain = AttackPathEnv(graph, env.actions_dict, task['entry'], task['target'], task['horizon'], mode,
                          action_model_version='a3-capabilities-v2')
    enumeration = gt.enumerate_minimal_paths(plain, {'max_states': 30000, 'max_seconds': 30, 'max_raw_paths': 30000})
    paths = enumeration['paths']
    points = branching_points(plain, paths) if paths else []
    row['branch_depth'] = min((p['controlled'] for p in points), default=None)
    if row['branch_depth'] is not None:
        row['branch_depth'] -= 1                  # every control action adds one principal; the entry is already controlled
    row['route_count'] = len(route_groups(paths, task['target'])) if paths else 0
    dp = ag.solve_with_action_values(env)
    occupancy = ag.optimal_occupancy(env, dp)
    switches = ag.policy_switch_states(dp, ag.MIN_REGRET, occupancy, env.max_steps)
    for s in switches:
        s['witness_length'] = ag.witness_length(plain, paths, s['ad_identity'])
    alert = [s for s in switches if s['type'] == 'alert_switch' and s['occupancy'] > 0 and s['depth'] >= ag.MIN_SWITCH_DEPTH
             and s['witness_length'] >= ag.MIN_SWITCH_WITNESS_PATH_LENGTH]
    meaningful = [s for s in alert if s['occupancy'] >= MIN_SWITCH_OCCUPANCY]
    row['alert_switch_max_occupancy'] = max((s['occupancy'] for s in alert), default=0.0)
    row['alert_switch_decision_states'] = len({s['ad_identity'] for s in meaningful})
    masses = optimal_route_masses(env, dp)
    row['optimal_routes'] = sorted(((len(r), round(m, 4)) for r, m in masses.items() if m >= MIN_ROUTE_MASS), reverse=True)
    row['routes_with_optimal_mass'] = len(row['optimal_routes'])
    label = gt.label_task(plain, max_states=30000, max_seconds=30, max_raw_paths=30000)
    internal = [c for c in label['candidates'] if c['scope'] == gt.INTERNAL and c['identity']['source'] != task['entry']]
    row['ground_truth_status'] = label['ground_truth_status']
    row['hard_internal_choke_points'] = sum(1 for c in internal if c['label'] == 'hard_internal_choke_point')
    row['negative_candidates_gt'] = sum(1 for c in internal if c['label'] == 'not_choke_point')
    row['clone_isolation_ok'] = label['clone_isolation']['source_unchanged']
    row['replay_validity'] = 'witness_replay_failed' not in (row.get('failed_checks') or [])
    return row


def extension_gate(row, name):
    checks = {
        'structural_fingerprint_new': row['structural_cluster'] not in KNOWN_CLUSTERS,
        'route_count': row['route_count'] >= GATE['min_routes'].get(name, 2),
        'branch_depth': row['branch_depth'] is not None and row['branch_depth'] >= GATE['min_branch_depth'].get(name, 1),
        'alert_switch_occupancy': row['alert_switch_max_occupancy'] >= GATE['min_alert_switch_occupancy'],
        'decision_states': row['alert_switch_decision_states'] >= GATE['min_decision_states'].get(name, 1),
        'no_dominant_route': row['routes_with_optimal_mass'] >= GATE['min_routes_with_optimal_mass'].get(name, 1),
        'witness_length': (row['switch_witness_length'] or 0) >= GATE['min_witness'],
        'adaptive_gap': (row['adaptive_value_gap'] or 0) >= GATE['min_gap'],
        'hard_internal_choke': row['hard_internal_choke_points'] >= GATE['min_hard_internal_choke'],
        'negative_candidates': row['negative_candidates_gt'] >= GATE['min_negative_candidates'],
        'ground_truth_complete_and_clones_isolated': row['ground_truth_status'] == 'complete' and row['clone_isolation_ok'],
        'replay_validity': row['replay_validity'],
        'primary_eligible': bool(row['eligible_primary'])}
    return {'checks': checks, 'pass': all(checks.values())}
