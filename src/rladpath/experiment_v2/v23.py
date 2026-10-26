"""V2.3 adaptive-capacity Q-learning: the MDP, tasks and baselines are exactly those of V2.2; only the training budget and the
exploration strategy may change.

Development clusters t1-t6 are the canonical V2.2 tasks (t1-t3 on the V2.2 development graph, t4-t6 on the structural-extension
graph). The training budget may depend on the exact number of reachable decision states (computed by the exact DP, never from
Q-learning). Nothing here trains with DP actions or ground-truth labels.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path
from time import perf_counter

from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import v22
from rladpath.experiment_v2.data import load_model, prepare_snapshot
from rladpath.training.q_trainer import train_q_learning

ROOT = Path(__file__).resolve().parents[3]
EXT_SEED = 2026102701


def load_development_clusters(cfg, root=ROOT):
    """[(graph, actions, task)] for t1..t6 in that order (one canonical task per structural cluster)."""
    graph, actions, tasks = pilot.load_canonical(cfg, root)
    clusters = [(graph, actions, {**t, 'task_id': t['cluster']}) for t in tasks]
    seed_dir = Path(root) / 'outputs/v2_2/graphs' / f'ext_seed{EXT_SEED}'
    receipt = json.loads((seed_dir / 'overlay' / f'overlay_receipt_seed{EXT_SEED}.json').read_text(encoding='utf-8'))
    info = prepare_snapshot(seed_dir / 'overlay' / f'overlay_raw_seed{EXT_SEED}.json', f'v22_ext_{EXT_SEED}', seed_dir)
    graph2, actions2, _ = load_model(info)
    for t in receipt['tasks']:
        clusters.append((graph2, actions2, {'cluster': t['template'], 'task_id': t['template'], 'entry': t['entry'],
                                            'target': t['target'], 'entry_name': t['entry_name'], 'target_name': t['target_name'],
                                            'horizon': t['horizon'], 'goal_mode': t['goal_mode']}))
    return clusters


def scaled_episodes(rule: dict, reachable_states: int) -> int:
    """episodes = clip(per_state * N, minimum, maximum); a fixed budget when per_state is absent."""
    if 'episodes' in rule:
        return int(rule['episodes'])
    return int(min(rule['maximum'], max(rule['minimum'], rule['per_state'] * reachable_states)))


class CountingEnv:
    """Transparent proxy that counts which (decision state, action) pairs training actually tries. Changes nothing."""

    def __init__(self, env):
        self._env = env
        self.tried = {}

    def __getattr__(self, name):
        return getattr(self._env, name)

    def sampled_transition(self, state, action_id, rng):
        key = (self._env.decision_key(state), action_id)
        self.tried[key] = self.tried.get(key, 0) + 1
        return self._env.sampled_transition(state, action_id, rng)


def train(env, seed, hp, episodes, checkpoints=(), on_checkpoint=None):
    counting = CountingEnv(env)
    started = perf_counter()
    kwargs = {}
    if checkpoints:
        kwargs = {'checkpoint_episodes': [c for c in checkpoints if c <= episodes], 'checkpoint_observer': on_checkpoint}
    q_table, trace = train_q_learning(
        counting, [seed], episodes_per_seed=episodes, alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
        epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], rng_protocol='split-v1',
        alpha_schedule=hp['alpha_schedule'], state_representation='decision-v3', exploration=hp['exploration'],
        reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'], **kwargs)
    successes = trace['episode_successes']
    return q_table, counting.tried, {'training_seconds': perf_counter() - started, 'episodes': len(successes),
                                     'first_success_episode': next((i + 1 for i, s in enumerate(successes) if s), None),
                                     'training_success_rate': sum(successes) / len(successes), 'q_table_size': trace['q_table_size']}


def capacity(env, dp, q_table, tried, switch_keys):
    """Coverage of the exact reachable decision space by the Q-table and by the pairs training actually tried."""
    pairs = sum(len(row['values']) for row in dp.values())
    decision = [k for k, row in dp.items() if row['values']]
    tried_states = {k for k, _ in tried}
    switch_visits = [sum(n for (k, _), n in tried.items() if k == s) for s in switch_keys]
    return {'reachable_states': len(dp), 'decision_states': len(decision), 'state_action_pairs': pairs,
            'mean_branching_factor': statistics.fmean(len(dp[k]['values']) for k in decision) if decision else 0.0,
            'q_table_states': len(q_table), 'state_coverage_q_table': sum(1 for k in decision if k in q_table) / len(decision),
            'state_coverage_tried': sum(1 for k in decision if k in tried_states) / len(decision),
            'state_action_coverage_tried': sum(1 for k in decision for a in dp[k]['values'] if (k, a) in tried) / pairs,
            'switch_states': len(switch_keys), 'switch_visits_min': min(switch_visits, default=0),
            'switch_visits_median': statistics.median(switch_visits) if switch_visits else 0,
            'switch_states_never_tried': sum(1 for v in switch_visits if v == 0)}


def solve(env):
    return ag.solve_with_action_values(env)


def make_env(cfg, table, p_max, graph, actions, task):
    return v22.make_env22(cfg, table, p_max, graph, actions, task)


# ------------------------------------------------------------------------------------------------ V2.3 selection
def candidate_score(clusters: list, total_episodes: int):
    """Selection key, maximised lexicographically:
    (1) minimum cluster mean Q/DP; (2) number of clusters with >= 4/5 seeds at Q/DP >= 0.95;
    (3) mean occupancy-weighted switch accuracy; (4) -mean fallback occupancy mass; (5) -total training episodes.
    Win counts against BFS / Dijkstra are deliberately not used."""
    return (min(c['mean_q_over_dp'] for c in clusters),
            sum(1 for c in clusters if c['seeds_q_over_dp_at_least_095'] >= 4),
            statistics.fmean(c['mean_switch_accuracy_weighted'] for c in clusters),
            -statistics.fmean(c['mean_fallback_occupancy'] for c in clusters),
            -total_episodes)


def select(candidates: dict):
    """candidates: name -> {'clusters': [...], 'total_episodes': n}. Exact comparison, no tolerance."""
    scores = {name: candidate_score(c['clusters'], c['total_episodes']) for name, c in candidates.items()}
    return max(scores, key=lambda name: scores[name]), scores
