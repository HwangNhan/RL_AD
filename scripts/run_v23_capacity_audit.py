"""V2.3 capacity audit on t1-t6 (diagnostic only): Candidate C as frozen in V2.2, fresh diagnostic seeds 36-40.

These seeds are used by nothing else (V2.2 used 11-15, 21-25, 31-35; V2.3 tuning uses 41-45, confirmation 51-55, holdout 61-65).
"""
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import freeze_v22, pilot_v22 as pilot, qfreeze_v22, v23  # noqa: E402

SEEDS = [36, 37, 38, 39, 40]
CHECKPOINTS = (1000, 2500, 5000, 7500, 10000)


def main():
    freeze_v22.verify_freeze()
    hp = qfreeze_v22.verify_q_freeze()['q_learning']
    cfg = v23.v22.read_config()
    table, p_max = v23.v22.load_table22(ROOT / cfg['data']['action_table'])
    rows = []
    for graph, actions, task in v23.load_development_clusters(cfg):
        env = v23.make_env(cfg, table, p_max, graph, actions, task)
        dp = v23.solve(env)
        v_dp = dp[env.decision_key(env.initial_state())]['value']
        switch_keys = list(pilot.switch_states(env, dp))
        seeds = []
        for seed in SEEDS:
            curve = {}

            def on_checkpoint(episode, q_table, meta):
                if episode:
                    curve[episode] = pilot.exact_policy_value(env, pilot.q_chooser(env, q_table))[0] / v_dp

            q_table, tried, training = v23.train(env, seed, hp, hp['episodes'], CHECKPOINTS, on_checkpoint)
            counter = {'fallback_states': set()}
            choose = pilot.q_chooser(env, q_table, counter)
            v_q, _ = pilot.exact_policy_value(env, choose)
            occ = pilot.occupancy_of(env, choose)
            seeds.append({'seed': seed, 'q_over_dp': v_q / v_dp, 'learning_curve_q_over_dp': curve,
                          'fallback_occupancy_mass': sum(occ.get(k, 0.0) for k in counter['fallback_states']),
                          **v23.capacity(env, dp, q_table, tried, switch_keys), **training})
        summary = {k: statistics.fmean(s[k] for s in seeds) for k in (
            'q_over_dp', 'q_table_states', 'state_coverage_q_table', 'state_coverage_tried', 'state_action_coverage_tried',
            'fallback_occupancy_mass', 'switch_visits_min', 'switch_states_never_tried', 'first_success_episode', 'training_seconds')}
        summary['learning_curve_mean'] = {c: statistics.fmean(s['learning_curve_q_over_dp'][c] for s in seeds) for c in CHECKPOINTS}
        rows.append({'cluster': task['cluster'], 'horizon': task['horizon'], 'reachable_states': len(dp),
                     'decision_states': seeds[0]['decision_states'], 'state_action_pairs': seeds[0]['state_action_pairs'],
                     'mean_branching_factor': seeds[0]['mean_branching_factor'], 'switch_states': len(switch_keys),
                     'summary': summary, 'seeds': seeds})
        print(task['cluster'], 'N', len(dp), 'pairs', seeds[0]['state_action_pairs'], 'branch', round(seeds[0]['mean_branching_factor'], 2),
              {k: (round(v, 3) if isinstance(v, float) else v) for k, v in summary.items() if k != 'learning_curve_mean'},
              {c: round(v, 3) for c, v in summary['learning_curve_mean'].items()}, flush=True)
    out = ROOT / 'outputs/v2_3/capacity_audit' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    (out / 'capacity_audit.json').write_text(json.dumps({'seeds': SEEDS, 'hyperparameters': hp, 'clusters': rows}, indent=1,
                                                       default=str), encoding='utf-8')
    print(out)


if __name__ == '__main__':
    main()
