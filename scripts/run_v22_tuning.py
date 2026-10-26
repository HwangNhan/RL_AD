"""V2.2 tuning (candidates A-D, seeds 11-15) followed by one confirmation (selected candidate, fresh seeds 21-25). Then stop."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import adaptive_gate as ag, freeze_v22, pilot_v22 as pilot, tuning_v22 as tu, v22  # noqa: E402


def run_candidate(refs, tasks, hp, seeds, amendment):
    clusters = []
    for task, ref in zip(tasks, refs):
        rows = []
        for seed in seeds:
            q_table, training = tu.train(ref.env, seed, hp)
            rows.append(tu.evaluate_seed(ref, q_table, training, seed))
        clusters.append({'cluster': task['cluster'], 'task_id': task['task_id'], 'seeds': rows,
                         'gate': tu.cluster_gate(rows, amendment)})
    return clusters


def main():
    freeze = freeze_v22.verify_freeze()
    amendment = tu.load_locked(ROOT / 'configs/v2_2_pilot_gate_amendment_v1.yaml')
    plan = tu.load_locked(ROOT / 'configs/v2_2_tuning_plan_v1.yaml')
    if plan['amendment_sha256'] != amendment['sha256'] or plan['risk_freeze_sha256'] != freeze['freeze_sha256']:
        raise SystemExit('plan, amendment and freeze do not belong together')
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    graph, actions, tasks = pilot.load_canonical(cfg)
    refs = []
    for task in tasks:
        env = v22.make_env22(cfg, table, p_max, graph, actions, task)
        refs.append(tu.Reference(env, ag.solve_with_action_values(env), ag))
    out = ROOT / 'outputs/v2_2/tuning' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    candidates = {}
    for name, hp in plan['candidates'].items():
        clusters = run_candidate(refs, tasks, hp, plan['tuning_training_seeds'], amendment)
        candidates[name] = {'hyperparameters': hp, 'episodes': hp['episodes'], 'clusters': clusters,
                            'amended_gate_pass': all(c['gate']['pass'] for c in clusters)}
        print(name, hp['episodes'], hp['exploration'], 'gate', candidates[name]['amended_gate_pass'],
              [round(c['gate']['means']['q_over_dp'], 4) for c in clusters],
              [round(c['gate']['means']['switch_accuracy_weighted'], 3) for c in clusters],
              [round(c['gate']['means']['fallback_occupancy_mass'], 4) for c in clusters], flush=True)
    winner, scores = tu.select(candidates)
    tuning = {'plan_sha256': plan['sha256'], 'amendment_sha256': amendment['sha256'], 'freeze_sha256': freeze['freeze_sha256'],
              'candidates': candidates, 'selection_scores': {k: list(v) for k, v in scores.items()}, 'selected': winner,
              'selection_basis': plan['selection_order']}
    (out / 'tuning_result.json').write_text(json.dumps(tuning, indent=1, default=str), encoding='utf-8')
    print('selected', winner, scores[winner], flush=True)

    clusters = run_candidate(refs, tasks, plan['candidates'][winner], plan['confirmation_training_seeds'], amendment)
    confirmation = {'plan_sha256': plan['sha256'], 'amendment_sha256': amendment['sha256'], 'selected_candidate': winner,
                    'hyperparameters': plan['candidates'][winner], 'training_seeds': plan['confirmation_training_seeds'],
                    'exact_values': [{'cluster': t['cluster'], 'dp': r.v_dp, 'static_dijkstra': r.v_static, 'bfs': r.v_bfs,
                                      'replanning_dijkstra': r.v_replan} for t, r in zip(tasks, refs)],
                    'clusters': clusters, 'pass': all(c['gate']['pass'] for c in clusters)}
    (out / 'confirmation_result.json').write_text(json.dumps(confirmation, indent=1, default=str), encoding='utf-8')
    for c in clusters:
        print('confirmation', c['cluster'], c['gate']['pass'], {k: v for k, v in c['gate']['checks'].items() if not v},
              {k: round(v, 3) for k, v in c['gate']['means'].items()})
    print('confirmation pass', confirmation['pass'], out)
    return 0 if confirmation['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
