"""V2.2 Q-learning pilot: one canonical task per cluster x 5 training seeds, exact policy evaluation. No holdout, no tuning."""
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import adaptive_gate as ag, freeze_v22, pilot_v22 as pilot, v22  # noqa: E402
from rladpath.training.q_trainer import train_q_learning  # noqa: E402

PILOT = ROOT / 'configs/v2_2_pilot.yaml'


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
                     'training_success_rate': sum(successes) / len(successes),
                     'success_rate_final_100': trace['success_rate_final_100'], 'q_table_size': trace['q_table_size']}


def main():
    freeze_v22.verify_freeze()                      # the MDP must be the frozen one
    pilot_cfg = yaml.safe_load(PILOT.read_text(encoding='utf-8'))
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    graph, actions, tasks = pilot.load_canonical(cfg)
    gate = pilot_cfg['gate']
    clusters = []
    for task in tasks:
        env = v22.make_env22(cfg, table, p_max, graph, actions, task)
        dp = ag.solve_with_action_values(env)
        dp_choose = pilot.dp_chooser(env, dp)
        v_dp, g_dp = pilot.exact_policy_value(env, dp_choose)
        v_static, static_path = pilot.static_value(env)
        v_bfs, bfs_path = pilot.bfs_value(env)
        v_replan, g_replan = pilot.replan_value(env)
        switches = pilot.switch_states(env, dp)
        total_mass = sum(switches.values())
        seeds = []
        for seed in pilot_cfg['training_seeds']:
            q_table, training = train(env, seed, pilot_cfg['q_learning'])
            counter = {'fallback_states': set()}
            started = perf_counter()
            invalid = 0
            base_choose = pilot.q_chooser(env, q_table, counter)

            def choose(state):
                nonlocal invalid
                action_id = base_choose(state)
                if action_id is not None and action_id not in env.legal_actions(state):
                    invalid += 1
                return action_id

            v_q, g_q = pilot.exact_policy_value(env, choose)
            replay = pilot.nominal_replay(env, choose)
            # Diagnostics only (the gate above is unchanged): how likely are the uncovered states, and what do they cost?
            occ = pilot.occupancy_of(env, choose)
            fallback_mass = sum(occ.get(k, 0.0) for k in counter['fallback_states'])
            covered = lambda s: dp_choose(s) if env.decision_key(s) in counter['fallback_states'] else base_choose(s)  # noqa: E731
            v_covered, _ = pilot.exact_policy_value(env, covered)
            correct = {}
            for key in switches:
                row = q_table.get(key, {})
                legal = [a for a in dp[key]['values'] if a in row]
                action = sorted(a for a in legal if row[a] == max(row[b] for b in legal))[0] if legal else None
                correct[key] = action is not None and dp[key]['values'].get(action, -1e18) >= dp[key]['value'] - 1e-9
            unweighted = sum(correct.values()) / len(correct) if correct else 0.0
            weighted = sum(switches[k] for k, ok in correct.items() if ok) / total_mass if total_mass else 0.0
            seeds.append({'seed': seed, 'exact_q_value': v_q, 'q_over_dp': v_q / v_dp, 'q_minus_static_dijkstra': v_q - v_static,
                          'q_minus_bfs': v_q - v_bfs, 'goal_probability_q': g_q, 'nominal_replay': replay,
                          'switch_action_accuracy': min(unweighted, weighted), 'switch_accuracy_unweighted': unweighted,
                          'switch_accuracy_occupancy_weighted': weighted, 'switch_states_checked': len(correct),
                          'invalid_actions': invalid, 'fallback_states': len(counter['fallback_states']), 'fallback_probability_mass': fallback_mass,
                          'value_if_fallback_states_used_the_dp_action': v_covered, 'fallback_value_cost': v_covered - v_q,
                          'evaluation_seconds': perf_counter() - started, **training})
        mean = lambda k: statistics.fmean(s[k] for s in seeds)  # noqa: E731
        count = lambda f: sum(1 for s in seeds if f(s))  # noqa: E731
        checks = {
            'replay_validity_100pct': all(s['nominal_replay']['valid'] for s in seeds),
            'seeds_reaching_goal': count(lambda s: s['nominal_replay']['goal'] and s['goal_probability_q'] > 0),
            'goal_gate': count(lambda s: s['nominal_replay']['goal'] and s['goal_probability_q'] > 0) >= gate['min_seeds_reaching_goal'],
            'q_over_dp_gate': mean('q_over_dp') >= gate['min_q_over_dp'] and count(lambda s: s['q_over_dp'] >= gate['min_q_over_dp']) >= 4,
            'q_minus_static_gate': mean('q_minus_static_dijkstra') > 0 and count(lambda s: s['q_minus_static_dijkstra'] > 0) >= 4,
            'switch_accuracy_gate': mean('switch_action_accuracy') >= gate['min_switch_action_accuracy']
            and count(lambda s: s['switch_action_accuracy'] >= gate['min_switch_action_accuracy']) >= 4,
            'invalid_zero': all(s['invalid_actions'] == 0 for s in seeds),
            'fallback_zero': all(s['fallback_states'] == 0 for s in seeds)}
        clusters.append({'cluster': task['cluster'], 'task_id': task['task_id'], 'entry_name': task['entry_name'],
                         'target_name': task['target_name'],
                         'exact_values': {'dp': v_dp, 'static_dijkstra': v_static, 'bfs': v_bfs, 'replanning_dijkstra': v_replan},
                         'goal_probability': {'dp': g_dp, 'replanning_dijkstra': g_replan},
                         'static_path_len': len(static_path or []), 'bfs_path_len': len(bfs_path or []),
                         'dp_switch_states': len(switches), 'seeds': seeds, 'checks': checks, 'pass': all(
                             v for k, v in checks.items() if isinstance(v, bool))})
        print(task['cluster'], {k: round(v, 3) for k, v in clusters[-1]['exact_values'].items()}, checks, flush=True)
    result = {'pilot_status': 'development_hyperparameters', 'freeze_sha256': freeze_v22.verify_freeze()['freeze_sha256'],
              'pilot_config_sha256': freeze_v22.sha256_file(PILOT), 'clusters': clusters, 'pass': all(c['pass'] for c in clusters)}
    out = ROOT / 'outputs/v2_2/pilot' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    (out / 'pilot_result.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    print('pass', result['pass'], out)
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
