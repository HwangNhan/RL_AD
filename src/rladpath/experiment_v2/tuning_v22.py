"""V2.2 Q-learning tuning / confirmation tools: locked amendment and plan files, per-seed exact metrics, gate, selection.

The pilot gate of the first run (`failed_under_original_gate`) is never re-evaluated here. The amendment applies to later runs only.
"""
from __future__ import annotations

import hashlib
import json
import statistics
from pathlib import Path
from time import perf_counter

import yaml

from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.training.q_trainer import train_q_learning

ROOT = Path(__file__).resolve().parents[3]


# ------------------------------------------------------------------------------------------------ locked yaml files
def content_hash(record: dict) -> str:
    body = {k: v for k, v in record.items() if k != 'sha256'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def lock_file(path, record: dict):
    """Write a yaml record carrying its own content hash; refuses to overwrite."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f'{path} already exists; locked files are never rewritten')
    record = {**record, 'sha256': content_hash(record)}
    path.write_text(yaml.safe_dump(record, sort_keys=False), encoding='utf-8')
    return record['sha256']


def load_locked(path) -> dict:
    record = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if content_hash(record) != record.get('sha256'):
        raise ValueError(f'{path} does not match its recorded hash')
    return record


# ------------------------------------------------------------------------------------------------ one seed, exact
def train(env, seed, hp):
    started = perf_counter()
    q_table, trace = train_q_learning(
        env, [seed], episodes_per_seed=hp['episodes'], alpha=hp['alpha'], gamma=hp['gamma'], epsilon_start=hp['epsilon_start'],
        epsilon_min=hp['epsilon_min'], epsilon_decay=hp['epsilon_decay'], rng_protocol='split-v1',
        alpha_schedule=hp['alpha_schedule'], state_representation='decision-v3', exploration=hp['exploration'],
        reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'])
    successes = trace['episode_successes']
    return q_table, {'training_seconds': perf_counter() - started, 'episodes': len(successes),
                     'first_success_episode': next((i + 1 for i, s in enumerate(successes) if s), None),
                     'training_success_rate': sum(successes) / len(successes), 'q_table_size': trace['q_table_size']}


class Reference:
    """Exact quantities of one task that do not depend on the Q-table."""

    def __init__(self, env, dp, ag):
        self.env, self.dp = env, dp
        self.dp_choose = pilot.dp_chooser(env, dp)
        self.v_dp, self.g_dp = pilot.exact_policy_value(env, self.dp_choose)
        self.v_static, _ = pilot.static_value(env)
        self.v_bfs, _ = pilot.bfs_value(env)
        self.v_replan, _ = pilot.replan_value(env)
        self.switches = pilot.switch_states(env, dp)
        self.total_mass = sum(self.switches.values())


def evaluate_seed(ref: Reference, q_table, training: dict, seed: int) -> dict:
    env, dp = ref.env, ref.dp
    counter = {'fallback_states': set()}
    base = pilot.q_chooser(env, q_table, counter)       # fallback = first legal action by id: deterministic, no oracle
    invalid = 0

    def choose(state):
        nonlocal invalid
        action_id = base(state)
        if action_id is not None and action_id not in env.legal_actions(state):
            invalid += 1
        return action_id

    started = perf_counter()
    v_q, g_q = pilot.exact_policy_value(env, choose)
    replay = pilot.nominal_replay(env, choose)
    occ = pilot.occupancy_of(env, choose)
    fallback_mass = sum(occ.get(k, 0.0) for k in counter['fallback_states'])
    fallback_keys = counter['fallback_states']
    with_oracle = lambda s: ref.dp_choose(s) if env.decision_key(s) in fallback_keys else base(s)  # noqa: E731  diagnostic only
    v_oracle, _ = pilot.exact_policy_value(env, with_oracle)
    correct = {}
    for key in ref.switches:
        row = q_table.get(key, {})
        known = [a for a in dp[key]['values'] if a in row]
        action = sorted(a for a in known if row[a] == max(row[b] for b in known))[0] if known else None
        correct[key] = action is not None and dp[key]['values'].get(action, -1e18) >= dp[key]['value'] - 1e-9
    weighted = sum(ref.switches[k] for k, ok in correct.items() if ok) / ref.total_mass if ref.total_mass else 0.0
    unweighted = sum(correct.values()) / len(correct) if correct else 0.0
    wrong_mass = [ref.switches[k] for k, ok in correct.items() if not ok]
    return {'seed': seed, 'exact_q_value': v_q, 'q_over_dp': v_q / ref.v_dp, 'dp_regret': ref.v_dp - v_q,
            'q_minus_static': v_q - ref.v_static, 'q_minus_bfs': v_q - ref.v_bfs, 'q_minus_replan': v_q - ref.v_replan,
            'goal_probability_q': g_q, 'nominal_replay': replay,
            'switch_accuracy_weighted': weighted, 'switch_accuracy_unweighted': unweighted,
            'switch_states_checked': len(correct), 'max_wrong_switch_occupancy': max(wrong_mass, default=0.0),
            'invalid_actions': invalid, 'fallback_state_count': len(fallback_keys), 'fallback_occupancy_mass': fallback_mass,
            'fallback_value_impact': v_oracle - v_q, 'fallback_impact_over_abs_dp': abs(v_oracle - v_q) / abs(ref.v_dp),
            'evaluation_seconds': perf_counter() - started, **training}


# ------------------------------------------------------------------------------------------------ gate and selection
def cluster_gate(seeds: list, amendment: dict) -> dict:
    g = amendment['gate']
    mean = lambda k: statistics.fmean(s[k] for s in seeds)  # noqa: E731
    count = lambda f: sum(1 for s in seeds if f(s))  # noqa: E731
    need = g['min_seeds_passing']
    checks = {
        'replay_validity': all(s['nominal_replay']['valid'] for s in seeds),
        'successful_seeds': count(lambda s: s['nominal_replay']['goal'] and s['goal_probability_q'] > 0) >= need,
        'mean_q_over_dp': mean('q_over_dp') >= g['min_q_over_dp'],
        'seeds_q_over_dp': count(lambda s: s['q_over_dp'] >= g['min_q_over_dp']) >= need,
        'seeds_q_minus_static_positive': count(lambda s: s['q_minus_static'] > 0) >= need,
        'occupancy_weighted_switch_accuracy': mean('switch_accuracy_weighted') >= g['min_weighted_switch_accuracy']
        and count(lambda s: s['switch_accuracy_weighted'] >= g['min_weighted_switch_accuracy']) >= need,
        'no_wrong_switch_with_occupancy': all(s['max_wrong_switch_occupancy'] < g['max_wrong_switch_occupancy'] for s in seeds),
        'invalid_actions': all(s['invalid_actions'] == g['max_invalid_actions'] for s in seeds),
        'fallback_occupancy_mass': all(s['fallback_occupancy_mass'] <= g['max_fallback_occupancy_mass'] for s in seeds),
        'fallback_value_impact': all(s['fallback_impact_over_abs_dp'] <= g['max_fallback_value_impact_ratio'] for s in seeds)}
    return {'checks': checks, 'pass': all(checks.values()),
            'means': {k: mean(k) for k in ('q_over_dp', 'q_minus_static', 'q_minus_bfs', 'q_minus_replan', 'dp_regret',
                                          'switch_accuracy_weighted', 'switch_accuracy_unweighted', 'fallback_occupancy_mass',
                                          'fallback_state_count')},
            'worst_q_over_dp': min(s['q_over_dp'] for s in seeds)}


def candidate_score(clusters: list, episodes: int):
    """Selection key, maximised: (1) minimum cluster mean Q/DP, (2) weighted switch accuracy, (3) -fallback mass, (4) -episodes.
    Deliberately ignores Q - Dijkstra and win counts."""
    return (min(c['gate']['means']['q_over_dp'] for c in clusters),
            statistics.fmean(c['gate']['means']['switch_accuracy_weighted'] for c in clusters),
            -statistics.fmean(c['gate']['means']['fallback_occupancy_mass'] for c in clusters),
            -episodes)


def select(candidates: dict):
    """candidates: name -> {'clusters': [...], 'episodes': n}. Returns (winner name, scores). No tolerance, no other criterion."""
    scores = {name: candidate_score(c['clusters'], c['episodes']) for name, c in candidates.items()}
    return max(scores, key=lambda name: scores[name]), scores
