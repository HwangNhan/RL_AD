"""V2.3 offline tuning on the synthetic development clusters t1-t6 (seeds 41-45). Stops after tuning: no confirmation.

Every Q-table starts empty; training never reads DP actions or ground-truth labels. The exact DP is used only after training,
to evaluate the frozen greedy policy. All candidates are written out, including failing ones.
"""
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import adaptive_gate as ag, freeze_v22, qfreeze_v22, tuning_v22 as tu, v21_plan, v23  # noqa: E402

PLAN = ROOT / 'configs/v2_3_tuning_plan_v1.yaml'


def verify_all():
    freeze = freeze_v22.verify_freeze()
    qfreeze_v22.verify_q_freeze()
    for name in ('v2_2_generation_plan', 'v2_2_structural_extension_plan_v1'):
        v21_plan.verify_plan(ROOT / f'configs/{name}.yaml')
    plan = tu.load_locked(PLAN)
    for name, row in plan['locked_files'].items():
        if freeze_v22.sha256_file(ROOT / row['path']) != row['sha256']:
            raise SystemExit(f'locked file changed: {name}')
    if plan['risk_freeze_sha256'] != freeze['freeze_sha256']:
        raise SystemExit('risk freeze differs from the plan')
    return plan


def main():
    plan = verify_all()
    amendment = tu.load_locked(ROOT / 'configs/v2_2_pilot_gate_amendment_v1.yaml')
    cfg = v23.v22.read_config()
    table, p_max = v23.v22.load_table22(ROOT / cfg['data']['action_table'])
    clusters = v23.load_development_clusters(cfg)
    refs = []
    for graph, actions, task in clusters:
        env = v23.make_env(cfg, table, p_max, graph, actions, task)
        dp = v23.solve(env)
        if len(dp) != plan['exact_reachable_states'][task['cluster']]:
            raise SystemExit(f"{task['cluster']}: reachable state count differs from the locked plan")
        refs.append((task, tu.Reference(env, dp, ag)))
    base_hp = plan['shared_hyperparameters']
    results = {}
    for name, candidate in plan['candidates'].items():
        hp = {**base_hp, 'exploration': candidate['exploration']}
        per_cluster, total = [], 0
        for task, ref in refs:
            episodes = plan['episodes_per_cluster'][name][task['cluster']]
            rows = []
            for seed in plan['tuning_training_seeds']:
                q_table, tried, training = v23.train(ref.env, seed, hp, episodes)
                row = tu.evaluate_seed(ref, q_table, training, seed)
                row.update(v23.capacity(ref.env, ref.dp, q_table, tried, list(ref.switches)))
                rows.append(row)
                total += episodes
            gate = tu.cluster_gate(rows, amendment)
            per_cluster.append({'cluster': task['cluster'], 'episodes': episodes, 'seeds': rows, 'amended_gate_v2_2': gate,
                                'mean_q_over_dp': gate['means']['q_over_dp'],
                                'seeds_q_over_dp_at_least_095': sum(1 for r in rows if r['q_over_dp'] >= 0.95),
                                'mean_switch_accuracy_weighted': gate['means']['switch_accuracy_weighted'],
                                'mean_fallback_occupancy': gate['means']['fallback_occupancy_mass'],
                                'mean_state_action_coverage': statistics.fmean(r['state_action_coverage_tried'] for r in rows)})
        results[name] = {'hyperparameters': hp, 'clusters': per_cluster, 'total_episodes': total}
        print(name, candidate['exploration'], 'total episodes', total,
              [(c['cluster'][:3], round(c['mean_q_over_dp'], 3), c['seeds_q_over_dp_at_least_095']) for c in per_cluster], flush=True)
    winner, scores = v23.select(results)
    out = ROOT / 'outputs/v2_3/tuning' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    (out / 'tuning_result.json').write_text(json.dumps(
        {'plan_sha256': plan['sha256'], 'candidates': results, 'selection_scores': {k: list(v) for k, v in scores.items()},
         'selected': winner, 'selection_order': plan['selection_order'], 'confirmation_run': False}, indent=1, default=str),
        encoding='utf-8')
    print('selected', winner, scores[winner], out)


if __name__ == '__main__':
    main()
