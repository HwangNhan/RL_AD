"""V2.2: per-action alert sensitivity.

Detection at alert level l is clip(base_detection(a) * (1 + s(a) * l), 0, p_max). The V3 environment (used by V2 and V2.1) is
not touched: this subclass only replaces `detection_probability`, so the outcome model, the exact DP, the simulator, the
static / replanning Dijkstra weights and Q-learning all use the new model through the same method.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import adaptive_gate
from rladpath.experiment_v2.action_table import load_table, resolve_all
from rladpath.experiment_v2.env_v3 import SecurityAwareEnvV3

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / 'configs/v2_2.yaml'


def read_config(path=CONFIG):
    return yaml.safe_load(Path(path).read_text(encoding='utf-8'))


def load_table22(path):
    """(table, p_max): the V2 loader plus the V2.2 requirements (explicit sensitivity on every row, uncalibrated)."""
    table = load_table(path)
    meta = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    p_max = float(meta['p_max'])
    if not 0.0 < p_max <= 1.0:
        raise ValueError('p_max must be in (0, 1]')
    for key, row in table['rows'].items():
        if 'alert_sensitivity' not in row or float(row['alert_sensitivity']) < 0:
            raise ValueError(f'row {key} needs a non-negative alert_sensitivity')
    return table, p_max


def detection_probability(base, sensitivity, alert_level, p_max):
    return min(p_max, max(0.0, base * (1.0 + sensitivity * alert_level)))


class SecurityAwareEnvV22(SecurityAwareEnvV3):
    is_v22 = True

    def __init__(self, G, actions_dict, entry_node, target_node, max_steps, action_security_params, sensitivity, p_max,
                 goal_mode='OBJECT_CONTROL', goal_spec=None, v3=None, reward_config=None):
        super().__init__(G, actions_dict, entry_node, target_node, max_steps, action_security_params, goal_mode, goal_spec,
                         v3={**(v3 or {}), 'k_alert': 0.0}, reward_config=reward_config)
        missing = set(actions_dict) - set(sensitivity)
        if missing:
            raise ValueError(f'{len(missing)} actions have no alert sensitivity')
        self.sensitivity, self.p_max = dict(sensitivity), float(p_max)

    def detection_probability(self, action_id: str, alert_level: int) -> float:
        return detection_probability(self.get_action_params(action_id).detection_probability,
                                     self.sensitivity[action_id], alert_level, self.p_max)

    def clone(self, **kwargs):  # pragma: no cover - counterfactual clones are not used by the V2.2 gate
        raise NotImplementedError('V2.2 environments are not cloned')


def resolve22(table, actions):
    security = resolve_all(table, actions)
    sensitivity = {a: float(table['rows'][(actions[a]['type'], actions[a]['capability'])]['alert_sensitivity']) for a in actions}
    return security, sensitivity


def make_env22(cfg, table, p_max, graph, actions, task):
    """Environment on the target-derived dependency slice (same slice for every method)."""
    mode = task.get('goal_mode', 'OBJECT_CONTROL')
    sliced = gt.dependency_slice(graph, actions, task['target'], mode)
    security, sensitivity = resolve22(table, sliced)
    v3 = {k: cfg['env'][k] for k in ('alert_threshold', 'soc_block_penalty', 'abandon_uses_dead_end_penalty')}
    return SecurityAwareEnvV22(graph, sliced, task['entry'], task['target'], task['horizon'], security, sensitivity, p_max,
                               goal_mode=mode, v3=v3, reward_config=dict(cfg['reward']))


def fixture_report(cfg, table, p_max, fixture):
    """Everything the fixture tests assert, from exact computations only (no Q-learning, no sampling)."""
    from rladpath.env.attack_path_env import AttackPathEnv
    from rladpath.experiment_v2.policies import dijkstra_weight, static_bfs_path, static_dijkstra_path
    from rladpath.planning import replay

    task = {'entry': fixture['entry'], 'target': fixture['target'], 'horizon': fixture['horizon']}
    env = make_env22(cfg, table, p_max, fixture['graph'], fixture['actions'], task)
    plain = AttackPathEnv(fixture['graph'], env.actions_dict, task['entry'], task['target'], task['horizon'],
                          'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    paths = gt.enumerate_minimal_paths(plain, {'max_states': 30000, 'max_seconds': 30, 'max_raw_paths': 30000})['paths']
    dp = adaptive_gate.solve_with_action_values(env)
    occupancy = adaptive_gate.optimal_occupancy(env, dp)
    switches = adaptive_gate.policy_switch_states(dp, adaptive_gate.MIN_REGRET, occupancy, env.max_steps)
    for switch in switches:
        switch['witness_length'] = adaptive_gate.witness_length(plain, paths, switch['ad_identity'])
        switch['valid'] = (switch['occupancy'] > 0 and switch['depth'] >= adaptive_gate.MIN_SWITCH_DEPTH
                           and switch['witness_length'] >= adaptive_gate.MIN_SWITCH_WITNESS_PATH_LENGTH)
    static = static_dijkstra_path(env)
    bfs = static_bfs_path(env)
    dp_value = dp[env.decision_key(env.initial_state())]['value']
    static_value = adaptive_gate.static_path_value(env, static.get('path'))
    cost = lambda path: sum(dijkstra_weight(env, a, 0) for a in path)  # noqa: E731
    return {'env': env, 'paths': paths, 'replay_ok': all(replay(plain, p['actions'])['success'] for p in paths),
            'switches': switches, 'valid_by_type': {t: sum(1 for s in switches if s['valid'] and s['type'] == t)
                                                    for t in ('alert_switch', 'failure_value_switch', 'failure_recovery_switch')},
            'dp_value': dp_value, 'static_value': static_value, 'gap': dp_value - static_value,
            'bfs_path': bfs.get('path'), 'static_path': static.get('path'),
            'min_hops': min(len(p['actions']) for p in paths),
            'static_is_min_cost': static.get('path') is not None and cost(static['path']) <= min(cost(p['actions']) for p in paths) + 1e-9}


MIN_MEANINGFUL_OCCUPANCY = 0.01  # reported next to the required occupancy > 0; see the V2.2 hand-over


def structural_signature(actions, paths) -> str:
    """Node-independent description of a task's routes: the set of (type, capability) sequences of its minimal paths."""
    import hashlib
    sequences = sorted({tuple((actions[a]['type'], actions[a]['capability']) for a in p['actions']) for p in paths})
    return hashlib.sha256(repr(sequences).encode()).hexdigest()[:12]


def audit_task22(cfg, table, p_max, graph, actions, task, dataset_id, limits=None, min_regret=adaptive_gate.MIN_REGRET,
                 deadline_seconds=120, enumeration=None, deadline=None):
    """V2.2 adaptive audit of one task. Exact enumeration, exact DP, exact static Dijkstra value, exact occupancy.

    Amendment A1_reliability_v1 (reliability/performance only; thresholds and semantics unchanged):
      enumeration -- a COMPLETE result of gt.enumerate_minimal_paths for this exact task, already computed by the
                     caller; used instead of enumerating again. Anything else is ignored and recomputed.
      deadline    -- absolute perf_counter shared by enumeration, DP and post-DP steps; running out leaves the
                     row rejected with 'deadline_reached' (incomplete, not 'not eligible').
    Both default to None, which is the previous behaviour."""
    from time import perf_counter
    from rladpath.env.attack_path_env import AttackPathEnv
    from rladpath.experiment_v2.policies import TooLarge, static_dijkstra_path
    from rladpath.experiment_v2.tasks import branching_points, route_groups
    from rladpath.planning import replay

    row = {k: None for k in adaptive_gate.AUDIT_FIELDS}
    row.update(task_id=task.get('task_id'), dataset_id=dataset_id, entry=task['entry'], target=task['target'],
               eligible_primary=False, eligible_secondary=False)
    failed = []
    env = make_env22(cfg, table, p_max, graph, actions, task)
    plain = AttackPathEnv(graph, env.actions_dict, task['entry'], task['target'], task['horizon'],
                          task.get('goal_mode', 'OBJECT_CONTROL'), action_model_version='a3-capabilities-v2')
    limits = limits or {'max_states': cfg['tasks']['screen_max_states'], 'max_seconds': 30,
                        'max_raw_paths': cfg['tasks']['screen_max_states']}
    expected = {'graph_fingerprint': gt.graph_fingerprint(plain.G),
                'catalog_fingerprint': gt.catalog_fingerprint(plain.actions_dict),
                'entry': task['entry'], 'target': task['target'], 'horizon': int(task['horizon']),
                'goal_mode': task.get('goal_mode', 'OBJECT_CONTROL')}
    if (enumeration is not None and enumeration.get('status') == 'complete_reachable'
            and isinstance(enumeration.get('paths'), list) and enumeration['paths']
            and enumeration.get('identity') == expected):
        result = enumeration
        row['enumeration_reused'] = True
    else:
        if deadline is None:
            result = gt.enumerate_minimal_paths(plain, limits)
        else:
            # Enumeration is bounded by BOTH its own operational cap and the shared absolute deadline.
            enum_deadline = min(deadline, perf_counter() + float(limits['max_seconds']))
            result = gt.enumerate_minimal_paths(plain, limits, deadline=enum_deadline)
        row['enumeration_reused'] = False
    row['enumeration_status'] = result['status']
    if result['status'] != 'complete_reachable':
        row['rejection_reason'] = f"enumeration_{result['status']}"
        return row
    paths = result['paths']
    groups = route_groups(paths, task['target'])
    points = branching_points(plain, paths)
    candidates = [r for r in gt._candidate_rows(paths, task['target'])
                  if r['scope'] == gt.INTERNAL and r['identity']['source'] != task['entry']]
    row.update(minimal_paths=len(paths), route_groups=len(groups), branching_states=len(points),
               internal_candidates=len(candidates), negative_candidates=sum(1 for r in candidates if r['coverage'] < 1.0),
               minimum_path_length=min(len(p['actions']) for p in paths), maximum_path_length=max(len(p['actions']) for p in paths),
               structural_cluster=structural_signature(env.actions_dict, paths))
    if len(groups) < adaptive_gate.MIN_ROUTE_GROUPS:
        failed.append('fewer_than_2_route_groups')
    if not points:
        failed.append('no_shared_branching_state')
    if not candidates:
        failed.append('no_internal_non_entry_non_terminal_candidate')
    if not all(replay(plain, p['actions'])['success'] for p in paths):
        failed.append('witness_replay_failed')
    # The DP starts from NOW, so whatever enumeration consumed is already gone from the shared deadline; it never
    # gets its operational cap re-granted on top of a budget that is already spent.
    dp_deadline = perf_counter() + deadline_seconds
    if deadline is not None:
        if perf_counter() >= deadline:
            row['rejection_reason'] = 'deadline_reached: before exact DP'
            return row
        dp_deadline = min(dp_deadline, deadline)
    row['dp_budget_seconds'] = round(dp_deadline - perf_counter(), 3)
    try:
        dp = adaptive_gate.solve_with_action_values(env, deadline=dp_deadline)
    except TooLarge as error:
        row['rejection_reason'] = 'dp_too_large: ' + str(error)
        return row
    if deadline is not None and perf_counter() >= deadline:
        row['rejection_reason'] = 'deadline_reached: after exact DP'
        return row
    occupancy = adaptive_gate.optimal_occupancy(env, dp)
    static = static_dijkstra_path(env)
    static_value = adaptive_gate.static_path_value(env, static.get('path') if static.get('status') == 'found' else None)
    dp_value = dp[env.decision_key(env.initial_state())]['value']
    gap = dp_value - static_value
    switches = adaptive_gate.policy_switch_states(dp, min_regret, occupancy, env.max_steps)
    if deadline is not None and perf_counter() >= deadline:
        row['rejection_reason'] = 'deadline_reached: during switch analysis'
        return row
    for switch in switches:
        switch['witness_length'] = adaptive_gate.witness_length(plain, paths, switch['ad_identity'])
        switch['valid'] = (switch['occupancy'] > 0 and switch['depth'] >= adaptive_gate.MIN_SWITCH_DEPTH
                           and switch['witness_length'] >= adaptive_gate.MIN_SWITCH_WITNESS_PATH_LENGTH)
        switch['ad_identity'] = [len(part) for part in switch['ad_identity']]
    valid = [s for s in switches if s['valid']]
    primary = [s for s in valid if s['type'] in adaptive_gate.PRIMARY_TYPES]
    secondary = [s for s in valid if s['type'] == 'failure_recovery_switch']
    by_occupancy = lambda s: (s['occupancy'], s['regret'] or 0.0)  # noqa: E731
    shown = max(primary, key=by_occupancy) if primary else max(secondary, key=by_occupancy) if secondary else None
    row.update(dp_expected_return=dp_value, static_dijkstra_expected_return=static_value, adaptive_value_gap=gap,
               reachable_alert_levels=sorted({key[1] for key in dp}), policy_switch_states=len(switches),
               valid_primary_switches=len(primary), valid_secondary_switches=len(secondary),
               valid_switches_by_type={t: sum(1 for s in valid if s['type'] == t)
                                       for t in ('alert_switch', 'failure_value_switch', 'failure_recovery_switch')},
               actions_selected_by_dp=len({r['best'] for r in dp.values() if r['best'] is not None}),
               decision_states=len(dp), switch_examples=sorted(valid, key=by_occupancy, reverse=True)[:3])
    if shown:
        row.update(switch_type=shown['type'], switch_depth=shown['depth'], switch_witness_length=shown['witness_length'],
                   switch_state_occupancy=shown['occupancy'], both_actions_legal=shown['both_actions_legal'],
                   meaningful_occupancy=shown['occupancy'] >= MIN_MEANINGFUL_OCCUPANCY)
    if gap < adaptive_gate.MIN_ADAPTIVE_VALUE_GAP:
        failed.append(f'adaptive_value_gap_{gap:.3f}_below_{adaptive_gate.MIN_ADAPTIVE_VALUE_GAP}')
    if not switches:
        failed.append('dp_action_never_changes_with_alert_or_failure')
    elif not valid:
        failed.append('no_switch_with_occupancy_depth_and_witness')
    row['failed_checks'] = failed
    row['eligible_primary'] = not failed and bool(primary)
    row['eligible_secondary'] = not failed and not primary and bool(secondary)
    row['rejection_reason'] = None if (row['eligible_primary'] or row['eligible_secondary']) else '; '.join(failed)
    return row
