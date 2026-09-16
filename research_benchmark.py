"""Evaluate PPO, random, Dijkstra and Greedy Stealth; verify cuts in the full reachable MDP.

Dijkstra uses unit costs in a state graph, preserving prerequisites. A static
node-only baseline is also reported but may be infeasible in the environment.
Greedy Stealth picks the locally minimum-p_d valid action at each step (no lookahead);
it demonstrates that RL long-horizon optimization differs from myopic risk avoidance.
Ref: Zeng et al. 2019 (Survey of Attack Graph Analysis); Tianfield attack graph risk.
Exploration is bounded; exceeding the state cap raises instead of claiming a cut.
"""
from __future__ import annotations
import argparse
import copy
import csv
import hashlib
import json
import math
from collections import deque
from pathlib import Path

import networkx as nx
import numpy as np
import torch
from sb3_contrib import MaskablePPO
from ad_attack_env import ADAttackEnv, ADActionManager, ADState, Privilege, load_graph_from_json


def state_key(state: ADState) -> tuple:
    """Canonical hashable representation of all attacker state."""
    return (state.current_node, tuple(sorted(state.controlled_nodes)),
            tuple(sorted(state.node_privileges.items())),
            tuple(sorted(c.value for c in state.credentials_held)))


def goal(state: ADState, target: str) -> bool:
    return target in state.controlled_nodes


def state_graph(manager: ADActionManager, max_states: int = 50000) -> tuple[nx.DiGraph, tuple, list]:
    """Enumerate successful effects; detection failures are absorbing losses.

    Only transitions with nonzero survival are included. The environment's
    prerequisite/progress checker is reused. Unit-cost paths count techniques.
    """
    env = ADAttackEnv(manager)
    state = copy.deepcopy(env.state)
    state.node_privileges = {node: 0 for node in env.nodes}
    start = state_key(state)
    graph = nx.DiGraph()
    graph.add_node(start)
    queue = deque([state])
    goals = []
    while queue:
        state = queue.popleft()
        key = state_key(state)
        if goal(state, manager.target_node):
            goals.append(key)
            continue
        for i, action in enumerate(manager.actions):
            if action.detection_prob + action.failure_prob >= 1 or not manager.check_prerequisite(state, action):
                continue
            new = copy.deepcopy(state)
            new.current_node = action.target_node
            new.controlled_nodes.add(action.target_node)
            new.node_privileges[action.target_node] = max(new.node_privileges[action.target_node], int(action.granted_privilege))
            new.credentials_held.update(action.granted_credentials)
            nxt = state_key(new)
            if nxt not in graph:
                if len(graph) >= max_states:
                    raise RuntimeError("State cap exceeded; cut/reachability result is unknown")
                graph.add_node(nxt)
                queue.append(new)
            # Preserve parallel techniques for edge-removal analysis by rebuilding
            # from the manager. For minimum hops, first action is the tie-breaker.
            if not graph.has_edge(key, nxt):
                graph.add_edge(key, nxt, weight=1, action=i)
    return graph, start, goals


def shortest_actions(manager: ADActionManager) -> tuple[list[int] | None, int]:
    graph, start, goals = state_graph(manager)
    if not goals:
        return None, len(graph)
    lengths, paths = nx.single_source_dijkstra(graph, start, weight="weight")
    end = min(goals, key=lambda g: lengths[g])
    nodes = paths[end]
    return [graph[a][b]["action"] for a, b in zip(nodes, nodes[1:])], len(graph)


def wilson(successes: int, n: int) -> list[float]:
    """95% Wilson binomial interval, including zero observed successes."""
    z = 1.96
    p = successes / n
    denominator = 1 + z*z/n
    center = (p + z*z/(2*n)) / denominator
    radius = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / denominator
    return [max(0., center-radius), min(1., center+radius)]


def greedy_stealth_policy(env: ADAttackEnv, mask: np.ndarray) -> int:
    """Select the valid action with the minimum detection probability.

    Ties are broken by action index (stable, deterministic). This agent has no
    lookahead: it cannot see that a low-p_d step may lead to a high-p_d trap
    later. Baseline for Zeng 2019 / Tianfield myopic risk-minimisation.
    """
    valid = np.flatnonzero(mask)
    p_d_values = [env.get_action_p_d(int(a)) for a in valid]
    return int(valid[np.argmin(p_d_values)])


def evaluate(manager: ADActionManager, policy: str, model, path, episodes: int, seed: int) -> tuple[dict, list]:
    env = ADAttackEnv(manager)
    rows = []
    for episode in range(episodes):
        obs, info = env.reset(seed=seed+episode)
        rng = np.random.default_rng(seed+episode)
        ids, total = [], 0.
        first_branch = None
        done = truncated = False
        while not (done or truncated):
            mask = env.action_masks()
            if policy == "ppo":
                action = int(np.asarray(model.predict(obs, action_masks=mask, deterministic=True)[0]).item())
            elif policy == "dijkstra":
                action = path[len(ids)]
            elif policy == "greedy_stealth":
                action = greedy_stealth_policy(env, mask)
            else:
                action = int(rng.choice(np.flatnonzero(mask)))
            if not mask[action]:
                raise AssertionError(f"{policy} selected invalid action {action}")
            # Record the policy decision BEFORE step samples the SOC outcome.
            # A multi-action decision is not necessarily a distinct route.
            if first_branch is None and np.count_nonzero(mask) > 1:
                first_branch = {
                    "step": len(ids) + 1,
                    "context": json.dumps([state_key(env.state), env.max_steps-len(ids),
                                           np.flatnonzero(mask).tolist()]),
                    "available_actions": np.flatnonzero(mask).tolist(),
                    "selected_action": action,
                }
            ids.append(action)
            obs, reward, done, truncated, info = env.step(action)
            total += reward
        cumulative_pd = round(1.0 - env.cumulative_survival(ids), 6)
        rows.append({"policy": policy, "seed": seed+episode, "steps": len(ids),
                     "return": total, "success": info['is_success'],
                     "detected": info['detected'], "truncated": truncated,
                     "phishing_count": sum(manager.actions[i].technique_name == 'Phishing' for i in ids),
                     "cumulative_pd": cumulative_pd,
                     "actions": ids, "first_branch": first_branch})
    env.close()
    successes = sum(r['success'] for r in rows)
    successful_steps = [r['steps'] for r in rows if r['success']]
    branches = {}
    for row in rows:
        branch = row['first_branch']
        if branch is None:
            continue
        group = branches.setdefault(branch['context'], {
            "context": branch['context'], "step": branch['step'], "episodes": 0,
            "action_counts": {str(a): 0 for a in branch['available_actions']}})
        group['episodes'] += 1
        group['action_counts'][str(branch['selected_action'])] += 1
    for group in branches.values():
        group['action_rates'] = {a: n/group['episodes'] for a, n in group['action_counts'].items()}
        group['action_ci95'] = {a: wilson(n, group['episodes']) for a, n in group['action_counts'].items()}
    reached = sum(group['episodes'] for group in branches.values())
    return {"episodes": episodes, "success_rate": successes/episodes,
            "first_branch_reached": reached, "no_branch_observed": episodes-reached,
            "first_branch_choices": list(branches.values()),
            "success_ci95": wilson(successes, episodes),
            "mean_return": float(np.mean([r['return'] for r in rows])),
            "mean_steps": float(np.mean([r['steps'] for r in rows])),
            "mean_successful_steps": float(np.mean(successful_steps)) if successful_steps else None,
            "detection_rate": sum(r['detected'] for r in rows)/episodes,
            "timeout_rate": sum(r['truncated'] for r in rows)/episodes,
            "max_phishing_count": max(r['phishing_count'] for r in rows),
            "mean_cumulative_pd": float(np.mean([r['cumulative_pd'] for r in rows]))}, rows


def cuts(manager: ADActionManager, baseline_reachable: bool) -> list[dict]:
    """Test all edge-pair and intermediate-node removals, allowing rerouting."""
    candidates = [("edge", list(e), {e}) for e in sorted(manager.active_edges)]
    nodes = {n for edge in manager.active_edges for n in edge} - {manager.entry_node, manager.target_node}
    candidates += [("node", n, {e for e in manager.active_edges if n in e}) for n in sorted(nodes)]
    results = []
    for kind, item, removed in candidates:
        repaired = ADActionManager(list(manager.actions), manager.active_edges-removed,
                                   entry_node=manager.entry_node, target_node=manager.target_node, nodes=list(manager.nodes), reward_config=manager.reward_config)
        path, count = shortest_actions(repaired)
        # A single entry/goal scenario: 100% here is scenario reachability loss,
        # not a percentage improvement for a real enterprise.
        results.append({"kind": kind, "item": item, "goal_reachable_after": path is not None,
                        "verified_cut": baseline_reachable and path is None,
                        "scenario_reachability_reduction_pct": (100. if path is None else 0.) if baseline_reachable else None,
                        "states_examined": count})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--episodes', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=10000)
    args = parser.parse_args()
    if args.episodes < 1:
        parser.error('episodes must be positive')
    torch.set_num_threads(1)
    manager = load_graph_from_json(str(args.dataset))
    if any(a.failure_prob for a in manager.actions):
        raise ValueError('This fixed-path benchmark requires failure_prob=0; retry-aware baseline is not implemented')
    provenance_path = args.model.parent.parent / 'artifacts' / 'evaluation.json'
    provenance = json.loads(provenance_path.read_text())
    digest = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if provenance['dataset_sha256'] != digest:
        raise ValueError('Model training dataset hash does not match benchmark input')
    model = MaskablePPO.load(str(args.model), device='cpu')
    path, states = shortest_actions(manager)
    static = nx.DiGraph()
    static.add_edges_from(manager.active_edges)
    try:
        static_path = nx.dijkstra_path(static, manager.entry_node, manager.target_node, weight=lambda u,v,d: 1)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        static_path = None
    report = {"dataset_sha256": digest, "training_seed": provenance['seed'],
              "evaluation_seed_start": args.seed, "state_count": states,
              "static_node_path_not_prerequisite_validated": static_path,
              "feasible_dijkstra_actions": path, "policies": {},
              "limitations": ["One training seed; evaluation seeds do not measure training stability.",
                              "Unit-cost Dijkstra over MDP states is prerequisite-aware; static node path is diagnostic only.",
                              "Cut percentage is reachability reduction for one modeled entry/goal, not enterprise security improvement.",
                              "Greedy Stealth is deterministic; its mean_cumulative_pd reflects a fixed route, not a distribution."]}
    all_rows = []
    for policy in ['random', 'ppo', 'greedy_stealth'] + (['dijkstra'] if path is not None else []):
        report['policies'][policy], rows = evaluate(manager, policy, model, path, args.episodes, args.seed)
        all_rows.extend(rows)
    if path is not None:
        report['dijkstra_route_survival_probability'] = math.prod(1-manager.actions[i].detection_prob for i in path)
    # Greedy Stealth deterministic path: run one episode to capture its fixed trajectory.
    greedy_env = ADAttackEnv(manager)
    greedy_env.reset(seed=args.seed)
    greedy_ids = []
    greedy_done = greedy_trunc = False
    while not (greedy_done or greedy_trunc):
        gm = greedy_env.action_masks()
        ga = greedy_stealth_policy(greedy_env, gm)
        greedy_ids.append(ga)
        _, _, greedy_done, greedy_trunc, _ = greedy_env.step(ga)
    greedy_env.close()
    report['greedy_stealth_route_survival_probability'] = math.prod(
        1-manager.actions[i].detection_prob for i in greedy_ids)
    report['greedy_stealth_deterministic_path'] = greedy_ids
    report['remediation'] = cuts(manager, path is not None)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir/'benchmark.json').write_text(json.dumps(report, indent=2))
    with (args.output_dir/'episodes.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    print(json.dumps(report['policies'], indent=2))


if __name__ == '__main__':
    main()
