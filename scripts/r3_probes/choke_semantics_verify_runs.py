"""Re-checks the ALICE and WS01 runs from their stored artifacts and the cached Q-tables. It never trains: a cache miss is reported as UNKNOWN.

    PYTHONPATH=src python scripts/r3_probes/choke_semantics_verify_runs.py > run_verification.json
"""
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.env import grounded_exact_eval_v2 as ev  # noqa: E402
from rladpath.env import grounded_transition_v2 as gt2  # noqa: E402
from rladpath.env import membership_index  # noqa: E402
from rladpath.experiment_v2 import choke_ranking_v1 as cr  # noqa: E402
from rladpath.experiment_v2 import choke_semantics_v1 as cs  # noqa: E402
from rladpath.experiment_v2 import grounded_analysis_v1 as ga  # noqa: E402
from rladpath.experiment_v2 import grounded_q_cache_v1 as cache  # noqa: E402
from rladpath.experiment_v2 import traditional_baselines_v1 as tb  # noqa: E402

DATASET = 'UP_3a49da3c51324d4a'
ZIP_SHA = '15adf94e6eb809e0f46e5571276fb4f8e5a39b3cf06f2b8aa2c69ade41012ddc'
CACHE = ROOT / 'outputs/grounded_v2/q_cache'
EVIDENCE_HORIZON = 8


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_run(kind):
    if kind == 'ALICE':
        folder = ROOT / 'outputs/analysis_runs/8a055eeb16b440d2ae5eed656970759e'
        result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
        ds, c5 = result['dataset'], result['grounded_c5']
        return {'analysis_id': folder.name, 'entry': ds['entry'], 'target': ds['target'], 'goal': ds['goal_mode'], 'key': c5['cache']['key'], 'seed': c5['seed'], 'stored_top3': [s['actionId'] for s in c5['choke']['top3']],
                'stored_return': c5['expected_return'], 'stored_route': [s['actionId'] for s in c5['route']['steps']], 'schema': result['contract_version'], 'state': result['analysis_level'] + ' / ' + result['ground_truth_status'], 'stored_choke': c5['choke'], 'choke_points': result['choke_points'], 'horizon_main': ds['horizon'], 'result_sha256': sha(folder / 'result.json')}
    folder = ROOT / 'outputs/grounded_v2/analyses/57fe36b846b342f1a2c6fa88eefead53'
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    task, q = result['metadata']['task'], result['methods']['q_learning']
    return {'analysis_id': folder.name, 'entry': task['entry'], 'target': task['target'], 'goal': task['goal_mode'], 'key': q['cache']['key'], 'seed': result['metadata']['seed'], 'stored_top3': [s['actionId'] for s in result['choke_points']['methods']['q_learning']['top3']],
            'stored_return': q['expected_return'], 'stored_route': [s['actionId'] for s in q['route']['steps']], 'schema': result['contract_version'], 'state': result['choke_points']['status'], 'stored_choke': result['choke_points']['methods']['q_learning'], 'choke_points': None, 'horizon_main': None, 'result_sha256': sha(folder / 'result.json')}


def edge_row(env, graph, action, occupancy, order, attempts, top3):
    p, act = env.get_action_params(action), env.actions_dict[action]
    name = lambda n: graph.nodes[n].get('name', n)  # noqa: E731
    return {'action_id': action, 'edge_key': p.edge_key, 'type': act.get('type'), 'capability': act.get('capability'), 'source': name(act['source']), 'target': name(act['target']),
            'occupancy_expected_attempts': occupancy.get(action, 0.0), 'attempt_probability': attempts['edges'].get(action, {}).get('attempt_probability', 0.0), 'occupancy_rank': order.index(action) + 1 if action in order else None,
            'in_top3': action in top3, 'ps': p.success_probability, 'pf': p.failure_probability, 'pd': p.detection_probability}


def main():
    config, graph, actions = ga.load_graph(ROOT / f'configs/datasets/{DATASET}.yaml', ROOT)
    report = {'dataset_id': DATASET, 'zip_sha256': ZIP_SHA, 'trained': False, 'runs': {}}
    for kind in ('ALICE', 'WS01'):
        run = load_run(kind)
        with membership_index.fast_membership():
            manifest_seed = ga.derive_seed('grounded-v2-manifest', ZIP_SHA)
            env, manifest, sliced, d_star = ga.build_env(graph, actions, run['entry'], run['target'], run['goal'], manifest_seed)
            row = {k: run[k] for k in ('analysis_id', 'entry', 'target', 'goal', 'seed', 'schema', 'state', 'result_sha256')}
            row.update(d_star=d_star, c5_horizon=env.max_steps, main_flow_horizon=run['horizon_main'], manifest_seed=manifest_seed, manifest_sha256=manifest['sha256'], slice_actions=len(sliced), full_actions=len(actions), cache_key=run['key'])
            loaded = cache.load(CACHE, run['key'])
            if loaded is None:
                row['q_table'] = 'UNKNOWN: MISSING_ARTIFACT (not retrained)'
                report['runs'][kind] = row
                continue
            q, meta = loaded
            choose = ga.q_chooser(env, q)
            row['q_table'] = {'status': 'loaded_from_cache', 'states': meta.get('states'), 'created': meta.get('created')}
            evaluated = ev.evaluate(env, ga.q_chooser(env, q), expected_manifest_sha256=env.manifest_sha256)
            row['recomputed_return'], row['stored_return'] = evaluated['return'], run['stored_return']
            row['p_goal'], row['p_detected'] = evaluated['p_goal'], evaluated['p_detected']
            occupancy = cr.policy_occupancy(env, ga.q_chooser(env, q))
            edge_key = lambda a: env.get_action_params(a).edge_key  # noqa: E731
            order = sorted((a for a, v in occupancy.items() if v > 0), key=lambda a: (-occupancy[a], edge_key(a)))
            top3, padded = cr.rank_edges(occupancy, sorted(env.actions_dict), 3, edge_key)
            attempts = cs.edge_attempt_statistics(env, ga.q_chooser(env, q))
            row['top3_recomputed_equals_stored'] = top3 == run['stored_top3']
            row['repeat_attempt_possible_under_policy'] = attempts['repeat_possible']
            row['ranking'] = [edge_row(env, graph, a, occupancy, order, attempts, top3) for a in order]
            row['top3'] = top3
            route = ga.success_route(env, ga.q_chooser(env, q), graph)
            row['displayed_route_definition'] = 'success_route: the branch where every attempted action succeeds; one branch of the policy, not the whole policy and not a sampled rollout'
            row['route_equals_stored'] = [s['actionId'] for s in route['steps']] == run['stored_route']
            walk, steps = env.initial_state(), []
            name = lambda n: graph.nodes[n].get('name', n)  # noqa: E731
            for step in route['steps']:
                after = env.next_state(walk, step['actionId'], 'success')
                steps.append({'action_id': step['actionId'], 'edge_key': step['edgeKey'], 'type': step['type'], 'capability': env.actions_dict[step['actionId']].get('capability'), 'source': step['sourceName'], 'target': step['targetName'],
                              'remaining_before': walk.ad_state.remaining_steps, 'remaining_after': after.ad_state.remaining_steps,
                              'controlled_before': sorted(name(p) for p in walk.ad_state.controlled_principals), 'controlled_after': sorted(name(p) for p in after.ad_state.controlled_principals),
                              'memberships_after': len(after.ad_state.added_memberships), 'tickets_after': len(after.ad_state.obtained_tickets),
                              'occupancy_expected_attempts': occupancy.get(step['actionId'], 0.0), 'occupancy_rank': order.index(step['actionId']) + 1 if step['actionId'] in order else None})
                walk = after
            row['route_steps'] = steps
            # Parallel edges into the goal
            terminal = [a for a, v in actions.items() if v.get('target') == run['target']]
            row['actions_into_goal_full_catalog'] = [{'action_id': a, 'type': actions[a].get('type'), 'capability': actions[a].get('capability'), 'source': name(actions[a]['source']), 'in_slice': a in sliced} for a in terminal]
            last = route['steps'][-1]['actionId']
            pair = [a for a, v in actions.items() if v.get('source') == actions[last]['source'] and v.get('target') == actions[last]['target']]
            row['last_edge'] = {'action_id': last, 'edge_key': edge_key(last), 'same_source_target_actions': pair, 'occupancy': occupancy.get(last, 0.0), 'attempt_probability': attempts['edges'].get(last, {}).get('attempt_probability', 0.0), 'rank': order.index(last) + 1 if last in order else None}
            # D: reachability, always with its horizon
            full_manifest = gt2.build_manifest(actions, manifest_seed, scope={'app': ga.ANALYSIS_VERSION})
            full_env = gt2.GroundedEnv(graph, actions, run['entry'], run['target'], env.max_steps, full_manifest, run['goal'])
            sets = {'none': [], 'last_edge': [last], 'all_same_pair_as_last_edge': pair, 'q_top3': top3}
            row['reachability'] = {}
            for label, removed in sets.items():
                semantics = cs.removal_semantics(env, graph, sliced, manifest, removed, (EVIDENCE_HORIZON,))
                row['reachability'][label] = [{'horizon': s['horizon'], 'structural': s['structural']['status'], 'witness': s['structural']['witness_actions'], 'explored': s['structural']['explored_state_count'], 'positive_probability': s['positive_probability']['status']} for s in semantics]
                row['reachability'][label + '__full_catalog'] = [{'horizon': s['horizon'], 'structural': s['structural']['status'], 'positive_probability': s['positive_probability']['status']} for s in cs.removal_semantics(full_env, graph, actions, full_manifest, removed, (EVIDENCE_HORIZON,))]
            row['required_edges'] = {str(h): cs.required_edges(env if h == env.max_steps else cs.with_horizon(env, graph, sliced, manifest, h)) for h in (env.max_steps, EVIDENCE_HORIZON)}
            # Can a succeeded action stay legal? Scan every AD state reachable with successes; a failed one is masked by the model.
            start_ad, seen, queue, repeatable = env.initial_state().ad_state, set(), [env.initial_state().ad_state], []
            while queue:
                ad = queue.pop()
                identity = (ad.controlled_principals, ad.added_memberships, ad.obtained_tickets)
                if identity in seen or ad.remaining_steps <= 0:
                    continue
                seen.add(identity)
                for action in env.available(ad):
                    after_success = env.next_state(gt2.GroundedState(ad), action, 'success').ad_state
                    if action in env.available(after_success):
                        repeatable.append(action)
                    queue.append(after_success)
            row['repeat_scan'] = {'ad_states_scanned': len(seen), 'actions_still_legal_after_own_success': sorted(set(repeatable))}
            # The goal definition decides the verdict: the same removal under the other goal modes the target type allows.
            row['goal_mode_scope'] = {}
            for mode in ('OBJECT_CONTROL', 'MEMBERSHIP_REACHED', 'PRIVILEGE_REACHED'):
                try:
                    copy = gt2.GroundedEnv(graph, actions, run['entry'], run['target'], EVIDENCE_HORIZON, full_manifest, mode)
                except ValueError as error:
                    row['goal_mode_scope'][mode] = f'not_applicable: {str(error)[:120]}'
                    continue
                base = cs.goal_reachability(copy)
                row['goal_mode_scope'][mode] = {'baseline': base['status'], 'witness_length': len(base['witness_actions']) if base['witness_actions'] is not None else None, 'after_removing_last_edge': cs.goal_reachability(copy, [last])['status']}
            # C and E: the DP attacker before and after
            sha_m = manifest['sha256']
            dp = ev.solve(env, deadline=perf_counter() + 120, expected_manifest_sha256=sha_m)
            dp_eval = ev.evaluate(env, dp['choose'], expected_manifest_sha256=sha_m)
            row['dp'] = {'value': dp['value'], 'p_goal': dp_eval['p_goal'], 'first_action': dp['choose'](env.initial_state()), 'occupancy': cr.policy_occupancy(env, dp['choose'])}
            removed_env = cr.remove_edges(env, graph, sliced, [last], manifest)
            dp_after = ev.solve(removed_env, deadline=perf_counter() + 120, expected_manifest_sha256=sha_m)
            after_eval = ev.evaluate(removed_env, dp_after['choose'], expected_manifest_sha256=sha_m)
            row['removal_of_last_edge'] = {'dp_value_after': dp_after['value'], 'delta_V': dp['value'] - dp_after['value'], 'dp_p_goal_after': after_eval['p_goal'], 'occupancy_coverage_under_dp': row['dp']['occupancy'].get(last, 0.0) / sum(row['dp']['occupancy'].values())}
            removed_top3 = cr.remove_edges(env, graph, sliced, top3, manifest)
            dp_top3 = ev.solve(removed_top3, deadline=perf_counter() + 120, expected_manifest_sha256=sha_m)
            top3_eval = ev.evaluate(removed_top3, dp_top3['choose'], expected_manifest_sha256=sha_m)
            row['removal_of_q_top3'] = {'delta_V': dp['value'] - dp_top3['value'], 'delta_P_goal': dp_eval['p_goal'] - top3_eval['p_goal'], 'dp_p_goal_after': top3_eval['p_goal'], 'coverage': sum(row['dp']['occupancy'].get(a, 0.0) for a in top3) / sum(row['dp']['occupancy'].values()), 'stored': {k: run['stored_choke'].get(k) for k in ('delta_V', 'delta_P_goal', 'alternative_edge_coverage', 'goal_unreachable_after')}}
            # Is the first displayed step harmful? Same state, same horizon, same model: override only the first decision.
            first = route['steps'][0]['actionId']
            options = []
            start = env.initial_state()
            for option in env.legal_actions(start):
                base = ga.q_chooser(env, q)
                override = (lambda o, b: lambda s: o if env.decision_key(s) == env.decision_key(start) else b(s))(option, base)
                value = ev.evaluate(env, override, expected_manifest_sha256=sha_m)
                options.append({'first_action': option, 'target': name(env.actions_dict[option]['target']), 'source': name(env.actions_dict[option]['source']), 'return': value['return'], 'p_goal': value['p_goal'], 'p_detected': value['p_detected'], 'is_q_choice': option == first, 'is_dp_choice': option == row['dp']['first_action']})
            row['first_decision_alternatives_rest_of_policy_fixed'] = sorted(options, key=lambda r: -r['return'])
            # Is the short route legal and how does it score as a static path?
            short = tb.fewest_hop_path(env)
            row['fewest_hop_path'] = [{'action_id': a, 'source': name(env.actions_dict[a]['source']), 'target': name(env.actions_dict[a]['target'])} for a in short]
            static = ev.static_path_evaluate(env, short, 'stop', expected_manifest_sha256=sha_m)
            row['fewest_hop_static_abort'] = {'return': static['return'], 'p_goal': static['p_goal']}
            report['runs'][kind] = row
    print(json.dumps(report, indent=1, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
