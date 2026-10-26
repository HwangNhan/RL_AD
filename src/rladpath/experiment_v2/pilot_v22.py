"""V2.2 exact tools for the pre-training risk sensitivity check and the Q-learning pilot.

Everything that decides a result is exact: the DP value, the static / BFS / replanning Dijkstra values and the value of a
frozen greedy Q-policy are expectations over the same transition model (no sampling). Monte Carlo is only a side check.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import v22
from rladpath.experiment_v2.data import load_model, prepare_snapshot
from rladpath.experiment_v2.policies import dijkstra_first_action, static_bfs_path, static_dijkstra_path

ROOT = v22.ROOT
GRAPH_SEED = 2026102601          # canonical graph: the first locked development seed
CANONICAL_MODULES = (0, 1, 2)    # one module per structural cluster (t1, t2, t3)


def load_canonical(cfg, root=ROOT):
    """(graph, actions, tasks): the overlay graph of the first development seed and one task per cluster."""
    seed_dir = Path(root) / 'outputs/v2_2/graphs' / f'seed{GRAPH_SEED}'
    receipt = json.loads((seed_dir / 'overlay' / f'overlay_receipt_seed{GRAPH_SEED}.json').read_text(encoding='utf-8'))
    info = prepare_snapshot(seed_dir / 'overlay' / f'overlay_raw_seed{GRAPH_SEED}.json', f'v22_dev_{GRAPH_SEED}', seed_dir)
    graph, actions, _ = load_model(info)
    tasks = []
    for module in CANONICAL_MODULES:
        t = next(x for x in receipt['tasks'] if x['module'] == module)
        tasks.append({'cluster': t['template'], 'module': module, 'entry': t['entry'], 'target': t['target'],
                      'entry_name': t['entry_name'], 'target_name': t['target_name'], 'horizon': cfg['tasks']['horizon'],
                      'goal_mode': 'OBJECT_CONTROL', 'task_id': f"v22_{t['template']}_m{module}"})
    return graph, actions, tasks


def scale_table(table, p_max, factor):
    """Copy of the table with every base detection and every alert sensitivity multiplied by `factor` (p0 capped at p_max)."""
    scaled = copy.deepcopy(table)
    for row in scaled['rows'].values():
        row['detection_probability'] = min(p_max, float(row['detection_probability']) * factor)
        row['alert_sensitivity'] = float(row['alert_sensitivity']) * factor
    return scaled


# ------------------------------------------------------------------------------------------------ exact policy values
def exact_policy_value(env, choose):
    """Expected return of a memoryless policy `choose(state) -> action id or None` (None = stop and abandon).

    Returns (value, goal_probability).
    """
    memo = {}

    def value(state):
        key = env.decision_key(state)
        if key in memo:
            return memo[key]
        action_id = choose(state)
        if action_id is None or action_id not in env.legal_actions(state):
            memo[key] = (env.abandon(state)[0], 0.0)
            return memo[key]
        total, goal = 0.0, 0.0
        for probability, success, detected in env.outcome_distribution(state, action_id):
            if probability == 0.0:
                continue
            nxt, reward, done, info = env.outcome(state, action_id, success, detected)
            if done:
                total += probability * reward
                goal += probability * (1.0 if info['is_goal'] else 0.0)
            else:
                v, g = value(nxt)
                total += probability * (reward + v)
                goal += probability * g
        memo[key] = (total, goal)
        return memo[key]

    v0, g0 = value(env.initial_state())
    return v0, g0


def occupancy_of(env, choose):
    """Exact probability of reaching each decision state under `choose` (acyclic: every action costs a step)."""
    layers = {env.max_steps: {}}
    start = env.initial_state()
    layers[env.max_steps][env.decision_key(start)] = (start, 1.0)
    out = {}
    for remaining in range(env.max_steps, -1, -1):
        for key, (state, mass) in layers.get(remaining, {}).items():
            out[key] = out.get(key, 0.0) + mass
            action_id = choose(state)
            if action_id is None or action_id not in env.legal_actions(state):
                continue
            for probability, success, detected in env.outcome_distribution(state, action_id):
                if probability == 0.0:
                    continue
                nxt, _, done, _ = env.outcome(state, action_id, success, detected)
                if done:
                    continue
                layer = layers.setdefault(nxt.ad_state.remaining_steps, {})
                nkey = env.decision_key(nxt)
                layer[nkey] = (nxt, layer.get(nkey, (nxt, 0.0))[1] + mass * probability)
    return out


def q_chooser(env, q_table, counter=None):
    """Greedy over the frozen Q-table, deterministic tie-break by action id. A state the table does not cover is a fallback."""
    def choose(state):
        legal = env.legal_actions(state)
        if not legal:
            return None
        row = q_table.get(env.decision_key(state), {})
        known = [a for a in legal if a in row]
        if not known:
            if counter is not None:
                counter['fallback_states'].add(env.decision_key(state))
            return sorted(legal)[0]
        best = max(row[a] for a in known)
        return sorted(a for a in known if row[a] == best)[0]
    return choose


def dp_chooser(env, dp):
    return lambda state: dp[env.decision_key(state)]['best']


def nominal_replay(env, choose):
    """Follow the policy with every action succeeding and nothing detected: valid iff every action is legal and the goal is reached."""
    state = env.initial_state()
    steps = 0
    for _ in range(env.max_steps):
        action_id = choose(state)
        if action_id is None or action_id not in env.legal_actions(state):
            return {'valid': False, 'goal': False, 'steps': steps}
        state, _, done, info = env.outcome(state, action_id, True, False)
        steps += 1
        if done:
            return {'valid': True, 'goal': bool(info['is_goal']), 'steps': steps}
    return {'valid': False, 'goal': False, 'steps': steps}


def replan_value(env):
    """Exact value of the replanning Dijkstra (observes the alert, re-plans every decision)."""
    cache = {}

    def choose(state):
        key = (env.decision_key(state), state.alert_level)
        if key not in cache:
            cache[key] = dijkstra_first_action(env, state, 1.0, 1.0, True)
        return cache[key]
    return exact_policy_value(env, choose)


def bfs_value(env):
    path = static_bfs_path(env).get('path')
    return ag.static_path_value(env, path), path


def static_value(env):
    result = static_dijkstra_path(env)
    path = result.get('path') if result.get('status') == 'found' else None
    return ag.static_path_value(env, path), path


# ------------------------------------------------------------------------------------------------ switch states
def switch_states(env, dp, min_regret=ag.MIN_REGRET):
    """Decision keys of the valid alert switches of the DP (both states, occupancy > 0 under the optimal policy)."""
    occ = ag.optimal_occupancy(env, dp)
    groups = {}
    for key, row in dp.items():
        if row['best'] is not None:
            groups.setdefault(key[0], []).append((key, row))
    keys = {}
    for members in groups.values():
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                (ka, a), (kb, b) = members[i], members[j]
                if a['best'] == b['best'] or ka[2] != kb[2] or ka[1] == kb[1]:
                    continue
                if a['best'] not in b['values'] or b['best'] not in a['values']:
                    continue
                regret = min(a['value'] - a['values'][b['best']], b['value'] - b['values'][a['best']])
                if regret >= min_regret and occ.get(ka, 0) > 0 and occ.get(kb, 0) > 0:
                    keys[ka], keys[kb] = occ[ka], occ[kb]
    return keys
