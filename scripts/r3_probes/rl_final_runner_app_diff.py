"""Runner against application on one registered task: same environment, trainer, cache path and evaluator?

    python scripts/r3_probes/rl_final_runner_app_diff.py

It trains once, into a temporary cache. The run is written to its registration file before it starts and is not one of the 615 runs.
The task is the first entry of the fixed set, chosen before this comparison: entry 1047, manifest 20261111, seed 101.
It calls the application's functions directly, because the application refuses seeds 101-105 at its request boundary.
"""
import hashlib
import json
from pathlib import Path
import pickle
import shutil
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
MANIFEST, TAIL, SEED = 20261111, '1047', 101


def main():
    registration = {'purpose': 'Runner against application difference check', 'manifest': MANIFEST, 'entry': TAIL, 'seed': SEED, 'runs': 1, 'counted_in_615': False,
                    'cache': 'temporary folder, removed afterwards', 'registered_at': time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    (OUT / 'runner_app_diff_registration.json').write_text(json.dumps(registration, indent=1), encoding='utf-8')
    import reward_grounded_v2_final as F
    from rladpath.env import grounded_eval_contract_v1 as ev
    from rladpath.env import grounded_transition_v2 as gt2
    from rladpath.env import membership_index
    from rladpath.experiment_v2 import grounded_analysis_v1 as app
    from rladpath.experiment_v2 import traditional_baselines_v1 as tb
    from rladpath.experiment_v2.pilot_v22 import q_chooser
    row = json.loads((OUT / f'run_rows/full_{MANIFEST}_{TAIL}.json').read_text(encoding='utf-8'))
    runner = row['seeds'][str(SEED)]
    final_plan, pilot_plan, _ = F.load_plan()
    cfg = app.frozen_config(ROOT)
    plan_hp = final_plan['phase4_holdout'].get('hyper_parameters') if isinstance(final_plan.get('phase4_holdout'), dict) else None
    temp = Path(tempfile.mkdtemp(prefix='rlad'))
    try:
        with membership_index.fast_membership():
            env, manifest, graph, sliced = F.build_env(final_plan, pilot_plan, MANIFEST, TAIL, True)
            # 1. The application's own environment builder on the same graph and action set.
            app_env, app_manifest, app_sliced, d_star = app.build_env(graph, sliced, env.entry_node, env.target_node, 'OBJECT_CONTROL', MANIFEST)
            same_actions = sorted(app_env.actions_dict) == sorted(env.actions_dict)
            same_probabilities = all(repr(app_env.get_action_params(a)) == repr(env.get_action_params(a)) for a in env.actions_dict) if same_actions else False
            # 2. The application's cache and training path, on the registered environment.
            key = hashlib.sha256(b'runner-app-diff').hexdigest()
            provenance = {'purpose': 'runner_app_diff', 'seed': SEED}
            q, info = app.train_or_load(env, cfg, key, SEED, temp, provenance, lambda *a, **k: None, root=ROOT)
            reloaded, info2 = app.train_or_load(env, cfg, key, SEED, temp, provenance, lambda *a, **k: None, root=ROOT)
            # 3. The application's evaluator and the deterministic baselines.
            evaluated = ev.evaluate(env, q_chooser(env, q), expected_manifest_sha256=manifest['sha256'])
            path = tb.fewest_hop_path(env)
            dijkstra = ev.static_path_evaluate(env, path, 'stop', expected_manifest_sha256=manifest['sha256'])
            greedy = ev.evaluate(env, tb.TopologyGreedy(env), expected_manifest_sha256=manifest['sha256'])
        q_sha = hashlib.sha256(pickle.dumps(q, protocol=4)).hexdigest()
        reloaded_same_values = set(reloaded) == set(q) and all(reloaded[s] == q[s] for s in q)
        result = {
            **registration,
            'horizon': {'runner': env.max_steps, 'application': app_env.max_steps, 'd_star_application': d_star, 'same': env.max_steps == app_env.max_steps},
            'actions': {'runner': len(env.actions_dict), 'application': len(app_env.actions_dict), 'same_ids': same_actions, 'same_parameters': same_probabilities},
            'manifest_sha256': {'runner': manifest['sha256'], 'application': app_manifest['sha256'], 'same': manifest['sha256'] == app_manifest['sha256'],
                                'same_rows': {k: v for k, v in manifest.items() if k not in ('sha256', 'scope')} == {k: v for k, v in app_manifest.items() if k not in ('sha256', 'scope')},
                                'scope_runner': manifest.get('scope'), 'scope_application': app_manifest.get('scope')},
            'hyper_parameters': {'application': cfg['hp'], 'episodes': cfg['episodes'], 'plan_c5_same': None if plan_hp is None else plan_hp == cfg['hp']},
            'q': {'sha_runner': runner['q_sha256'], 'sha_application_path': q_sha, 'same': runner['q_sha256'] == q_sha, 'cache_first': info['status'], 'cache_second': info2['status'], 'reloaded_same_values': reloaded_same_values},
            'return': {'runner': runner['return'], 'application_path': evaluated['return'], 'same': runner['return'] == evaluated['return']},
            'p_goal': {'runner': runner['p_goal'], 'application_path': evaluated['p_goal'], 'same': runner['p_goal'] == evaluated['p_goal']},
            'dijkstra_return': {'runner': row['dijkstra']['return'], 'application_path': dijkstra['return'], 'same': row['dijkstra']['return'] == dijkstra['return']},
            'greedy_return': {'runner': row['greedy']['return'], 'application_path': greedy['return'], 'same': row['greedy']['return'] == greedy['return']},
            'finished_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        }
        (OUT / 'runner_app_diff.json').write_text(json.dumps(result, indent=1, default=str), encoding='utf-8')
        print(json.dumps(result, indent=1, default=str))
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == '__main__':
    main()
