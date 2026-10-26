"""V2.3 development confirmation: Candidate B exactly as locked, fresh seeds 51-55, t1-t6, run once. No tuning.

Offline study on synthetic ADSynth-derived graphs in the local workspace only.
"""
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

from rladpath.experiment_v2 import adaptive_gate as ag, freeze_v22, tuning_v22 as tu, v23  # noqa: E402
import run_v22_extension as ext  # noqa: E402  (unchanged choke-point evaluator used in V2.2)
import run_v23_tuning as tuning  # noqa: E402

TUNING_RESULT = ROOT / 'outputs/v2_3/tuning/20261024T103025Z/tuning_result.json'
SEEDS = [51, 52, 53, 54, 55]
CHOKE_ROLLOUTS = 3000
OUT_ROOT = ROOT / 'outputs/v2_3/confirmation'


def verdict(clusters):
    passed = {c['cluster']: c['gate']['pass'] for c in clusters}
    if all(passed.values()):
        return 'v2_3_confirmation_passed'
    t6 = next(c for c in clusters if c['cluster'] == 't6_nested_switch')
    others_pass = all(v for k, v in passed.items() if k != 't6_nested_switch')
    seeds = t6['seeds']
    partial = (others_pass and t6['gate']['means']['q_over_dp'] >= 0.90
               and sum(s['q_minus_bfs'] > 0 for s in seeds) >= 4 and sum(s['q_minus_static'] > 0 for s in seeds) >= 4
               and sum(s['q_minus_replan'] > 0 for s in seeds) >= 4)
    return 'capacity_improved_partial_gate' if partial else 'v2_3_confirmation_failed'


def main():
    if OUT_ROOT.exists() and any(OUT_ROOT.iterdir()):
        raise SystemExit('a confirmation already exists; it is run exactly once')
    plan = tuning.verify_all()
    result = json.loads(TUNING_RESULT.read_text(encoding='utf-8'))
    if result['plan_sha256'] != plan['sha256']:
        raise SystemExit('tuning result does not belong to the locked plan')
    winner, _ = v23.select(result['candidates'])
    if winner != 'B' or result['selected'] != 'B':
        raise SystemExit('the locked selection rule does not give Candidate B')
    amendment = tu.load_locked(ROOT / 'configs/v2_2_pilot_gate_amendment_v1.yaml')
    hp = {**plan['shared_hyperparameters'], 'exploration': plan['candidates']['B']['exploration']}
    cfg = v23.v22.read_config()
    table, p_max = v23.v22.load_table22(ROOT / cfg['data']['action_table'])
    clusters, choke = [], []
    for graph, actions, task in v23.load_development_clusters(cfg):
        env = v23.make_env(cfg, table, p_max, graph, actions, task)
        dp = v23.solve(env)
        if len(dp) != plan['exact_reachable_states'][task['cluster']]:
            raise SystemExit(f"{task['cluster']}: reachable state count differs from the locked plan")
        ref = tu.Reference(env, dp, ag)
        episodes = plan['episodes_per_cluster']['B'][task['cluster']]
        rows = []
        for seed in SEEDS:
            q_table, tried, training = v23.train(env, seed, hp, episodes)
            row = tu.evaluate_seed(ref, q_table, training, seed)
            row.update(v23.capacity(env, dp, q_table, tried, list(ref.switches)))
            rows.append(row)
        gate = tu.cluster_gate(rows, amendment)
        clusters.append({'cluster': task['cluster'], 'episodes': episodes,
                         'exact_values': {'dp': ref.v_dp, 'bfs': ref.v_bfs, 'static_dijkstra': ref.v_static,
                                          'replanning_dijkstra': ref.v_replan},
                         'seeds': rows, 'gate': gate})
        print(task['cluster'], gate['pass'], [k for k, v in gate['checks'].items() if not v],
              round(gate['means']['q_over_dp'], 3), flush=True)
        choke.append(ext.choke_stage(cfg, table, p_max, graph, actions, {**task, 'task_id': task['cluster']},
                                     {**hp, 'episodes': episodes}, SEEDS, CHOKE_ROLLOUTS))
    status = verdict(clusters)
    v22 = json.loads((ROOT / 'outputs/v2_2/V2_2_VERDICT.json').read_text(encoding='utf-8'))['policy_value']
    comparison = {c['cluster']: {'v2_2_candidate_C_mean_q_over_dp': v22[c['cluster']]['mean_q_over_dp'],
                                 'v2_2_source': v22[c['cluster']]['source'],
                                 'v2_3_candidate_B_mean_q_over_dp': c['gate']['means']['q_over_dp']} for c in clusters}
    out = OUT_ROOT / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    record = {'status': status, 'candidate': 'B', 'hyperparameters': hp, 'seeds': SEEDS, 'plan_sha256': plan['sha256'],
              'tuning_result_sha256': freeze_v22.sha256_file(TUNING_RESULT), 'clusters': clusters,
              'choke_diagnostics': choke, 'choke_used_for_verdict': False, 'comparison_with_v2_2': comparison,
              'scope': 'offline, synthetic graphs, local workspace'}
    path = out / 'confirmation_result.json'
    path.write_text(json.dumps(record, indent=1, default=str), encoding='utf-8')
    print(status, freeze_v22.sha256_file(path), out)


if __name__ == '__main__':
    main()
