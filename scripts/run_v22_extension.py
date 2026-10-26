"""V2.2 structural extension: new templates t4-t6, gate without Q, then ONE Q validation with the frozen Candidate C, then choke validation.

Order and stopping rules (all fixed before running):
  1. verify the risk freeze, the Q freeze and the extension plan;
  2. generate the one development-extension graph, apply the overlay, convert and import;
  3. gate (no Q-learning). If any template fails: stop and report, no Q-learning;
  4. Q validation: Candidate C unchanged, one canonical task per template, training seeds 31-35, amended gate, exact values of
     Q / BFS / static Dijkstra / replanning Dijkstra / DP; a Q failure is reported, never tuned away;
  5. choke validation: exact counterfactual ground truth, rankings from successful policy rollouts.
No holdout, no official run.
"""
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

from audit_adsynth_source import DEFAULT_SOURCE  # noqa: E402
from generate_adsynth_candidate import generate, source_fingerprint  # noqa: E402
from rladpath.env.attack_path_env import AttackPathEnv  # noqa: E402
from rladpath.evaluation import choke_point_ground_truth as gt  # noqa: E402
from rladpath.experiment_v2 import (adaptive_gate as ag, choke as ck, freeze_v22, overlay_v22_ext as ext, pilot_v22 as pilot,  # noqa: E402
                                    qfreeze_v22, structural_v22 as st, tuning_v22 as tu, v21_plan, v22)
from rladpath.experiment_v2 import policies as pol  # noqa: E402
from rladpath.experiment_v2.data import load_model, prepare_snapshot  # noqa: E402

PLAN = ROOT / 'configs/v2_2_structural_extension_plan_v1.yaml'


class ChooserPolicy(pol.Policy):
    """Frozen greedy Q-policy with the deterministic fallback, as a simulator policy."""
    name = 'q_learning'

    def __init__(self, env, q_table):
        self.choose = pilot.q_chooser(env, q_table)

    def act(self, state):
        return self.choose(state)


# ------------------------------------------------------------------------------------------------ stages
def gate_stage(cfg, table, p_max, graph, actions, receipt, dataset_id):
    rows = []
    for t in receipt['tasks']:
        task = {'entry': t['entry'], 'target': t['target'], 'horizon': t['horizon'], 'goal_mode': t['goal_mode'],
                'task_id': t['template']}
        row = st.audit_extension_task(cfg, table, p_max, graph, actions, task, dataset_id)
        verdict = st.extension_gate(row, t['template'])
        rows.append({'template': t['template'], 'target_kind': t['target_kind'], 'entry_name': t['entry_name'],
                     'target_name': t['target_name'], 'task': task, 'audit': row, 'gate': verdict})
    return rows


def q_stage(cfg, table, p_max, graph, actions, tasks, hp, seeds, amendment):
    clusters = []
    for task in tasks:
        env = v22.make_env22(cfg, table, p_max, graph, actions, task)
        ref = tu.Reference(env, ag.solve_with_action_values(env), ag)
        rows = []
        for seed in seeds:
            q_table, training = tu.train(env, seed, hp)
            rows.append(tu.evaluate_seed(ref, q_table, training, seed))
        clusters.append({'cluster': task['task_id'], 'exact_values': {'dp': ref.v_dp, 'static_dijkstra': ref.v_static, 'bfs': ref.v_bfs,
                                                                         'replanning_dijkstra': ref.v_replan},
                         'seeds': rows, 'gate': tu.cluster_gate(rows, amendment)})
    return clusters


def _non_entry(ranking, entry, target):
    kept = [r for r in ranking if r['identity']['target'] != target and r['identity']['source'] != entry]
    return [{**r, 'rank': i} for i, r in enumerate(kept, 1)]


def choke_stage(cfg, table, p_max, graph, actions, task, hp, seeds, rollout_episodes):
    env = v22.make_env22(cfg, table, p_max, graph, actions, task)
    plain = AttackPathEnv(graph, env.actions_dict, task['entry'], task['target'], task['horizon'], task['goal_mode'],
                          action_model_version='a3-capabilities-v2')
    label = gt.label_task(plain, max_states=30000, max_seconds=30, max_raw_paths=30000)
    positives = {k for k in ck.positives_from_label(label)
                 if next(c for c in label['candidates'] if c['identity']['key'] == k)['identity']['source'] != task['entry']}
    universe = {c['identity']['key'] for c in label['candidates'] if c['scope'] == gt.INTERNAL
                and c['identity']['subtype'] == 'permission_dependency' and c['identity']['source'] != task['entry']}
    episode_seeds = [cfg['tasks']['selection_seed'] * 100 + i for i in range(rollout_episodes)]
    per_seed, parts = [], []
    for seed in seeds:
        q_table, _ = tu.train(env, seed, hp)
        evidence = ck.rollout_evidence(env, ChooserPolicy(env, q_table), episode_seeds)
        parts.append(evidence)
        ranking = _non_entry(ck.ranking_from_evidence(env.base_env, evidence), task['entry'], task['target'])
        per_seed.append({'seed': seed, 'ranking': ranking[:5], 'metrics': ck.score_ranking(ranking, positives),
                         'top1': ranking[0]['key'] if ranking else None, 'successful_rollout_paths': len(evidence)})
    merged = {}
    for part in parts:
        for item in part:
            merged[tuple(item['actions'])] = merged.get(tuple(item['actions']), 0) + item['weight']
    merged = [{'actions': list(p), 'weight': w} for p, w in sorted(merged.items())]
    rankings = {'q_learning': _non_entry(ck.ranking_from_evidence(env.base_env, merged), task['entry'], task['target'])}
    dp = pol.exact_dp(env, 300000)
    rankings['dp_policy'] = _non_entry(ck.ranking_from_evidence(
        env.base_env, ck.rollout_evidence(env, pol.TablePolicy(env, dp['table']), episode_seeds)), task['entry'], task['target'])
    for name, path in (('bfs', pol.static_bfs_path(env).get('path')), ('static_dijkstra', pol.static_dijkstra_path(env).get('path'))):
        rankings[name] = _non_entry(ck.ranking_from_evidence(env.base_env, [{'actions': path, 'weight': 1}] if path else []),
                                    task['entry'], task['target'])
    metrics = {name: ck.score_ranking(rank, positives) for name, rank in rankings.items()}
    top1 = [s['top1'] for s in per_seed]
    modal = max(set(top1), key=top1.count) if top1 else None
    return {'task_id': task['task_id'], 'ground_truth_status': label['ground_truth_status'],
            'positives': sorted(positives), 'universe_size': len(universe),
            'negatives': len(universe) - len(positives & universe),
            'rankings': {k: [{'rank': r['rank'], 'key': r['key'], 'score': r['score']} for r in v[:5]] for k, v in rankings.items()},
            'ranking_sizes': {k: len(v) for k, v in rankings.items()}, 'metrics': metrics, 'per_seed': per_seed,
            'seed_stability': {'top1_agreement': top1.count(modal) / len(top1) if top1 else None,
                               'mean_hit_at_3': statistics.fmean(s['metrics'].get('hit_at_3', 0.0) for s in per_seed),
                               'mean_recall_at_3': statistics.fmean(s['metrics'].get('recall_at_3', 0.0) for s in per_seed)}}


# ------------------------------------------------------------------------------------------------ main
def main():
    freeze_v22.verify_freeze()
    qf = qfreeze_v22.verify_q_freeze()
    plan = v21_plan.verify_plan(PLAN, adsynth_fingerprint=source_fingerprint(DEFAULT_SOURCE))
    amendment = tu.load_locked(ROOT / 'configs/v2_2_pilot_gate_amendment_v1.yaml')
    cfg = v22.read_config()
    table, p_max = v22.load_table22(ROOT / cfg['data']['action_table'])
    seed = plan['development_seeds'][0]
    v21_plan.verify_plan(PLAN, seed=seed, phase='development')
    out = ROOT / 'outputs/v2_2/extension' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)

    seed_dir = ROOT / 'outputs/v2_2/graphs' / f'ext_seed{seed}'
    receipt_path = seed_dir / f'generation_receipt_seed{seed}.json'
    base_receipt = json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.is_file() else generate(
        DEFAULT_SOURCE, DEFAULT_SOURCE / 'adsynth/experiment_params/vul_1k.json', seed, seed_dir)
    base_raw = seed_dir / 'source' / base_receipt['raw_json']
    base_lines = base_raw.read_text(encoding='utf-8').splitlines()
    names = list(ext.TEMPLATES)
    new_lines, overlay_receipt = ext.build_extension_overlay(base_lines, seed, names, {'templates': names})
    overlay_dir = seed_dir / 'overlay'
    overlay_dir.mkdir(exist_ok=True)
    overlay_raw = overlay_dir / f'overlay_raw_seed{seed}.json'
    overlay_raw.write_text('\n'.join(base_lines + new_lines) + '\n', encoding='utf-8')
    overlay_receipt.update(base_raw_json=base_receipt['raw_json'], base_raw_json_sha256=freeze_v22.sha256_file(base_raw),
                           overlay_raw_sha256=freeze_v22.sha256_file(overlay_raw))
    (overlay_dir / f'overlay_receipt_seed{seed}.json').write_text(json.dumps(overlay_receipt, indent=1), encoding='utf-8')
    info = prepare_snapshot(overlay_raw, f'v22_ext_{seed}', seed_dir)
    graph, actions, _ = load_model(info)

    gate = gate_stage(cfg, table, p_max, graph, actions, overlay_receipt, f'v22_ext_{seed}')
    result = {'plan_sha256': plan['plan_sha256'], 'q_freeze_sha256': qf['sha256'],
              'graph': {'seed': seed, 'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'actions': len(actions),
                        'overlay_counts': overlay_receipt['counts'], 'zip_sha256': info['zip_sha256'],
                        'base_raw_json_sha256': overlay_receipt['base_raw_json_sha256'],
                        'overlay_raw_sha256': overlay_receipt['overlay_raw_sha256'],
                        'dataset_class': overlay_receipt['dataset_class']},
              'gate': gate, 'gate_pass': all(g['gate']['pass'] for g in gate)}
    (out / 'extension_result.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    for g in gate:
        print(g['template'], g['gate']['pass'], {k: v for k, v in g['gate']['checks'].items() if not v}, flush=True)
    if not result['gate_pass']:
        print('GATE FAILED: stopping before any Q-learning', out)
        return 1

    tasks = [g['task'] for g in gate]
    hp = qf['q_learning']
    seeds = plan['q_validation_training_seeds']
    result['q_validation'] = q_stage(cfg, table, p_max, graph, actions, tasks, hp, seeds, amendment)
    result['q_validation_pass'] = all(c['gate']['pass'] for c in result['q_validation'])
    (out / 'extension_result.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    for c in result['q_validation']:
        print('Q', c['cluster'], c['gate']['pass'], {k: v for k, v in c['gate']['checks'].items() if not v},
              {k: round(v, 3) for k, v in c['gate']['means'].items()}, flush=True)
    result['choke_validation'] = [choke_stage(cfg, table, p_max, graph, actions, task, hp, seeds, plan['choke_rollout_episodes'])
                                  for task in tasks]
    (out / 'extension_result.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
    for c in result['choke_validation']:
        print('choke', c['task_id'], 'positives', len(c['positives']), 'universe', c['universe_size'],
              {n: (m.get('hit_at_3'), m.get('recall_at_3'), m.get('first_positive_rank')) for n, m in c['metrics'].items()},
              c['seed_stability'], flush=True)
    print('done', out)
    return 0 if result['q_validation_pass'] else 2


if __name__ == '__main__':
    sys.exit(main())
